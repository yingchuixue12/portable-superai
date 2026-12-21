"""Agent execution and recovery from durable completion receipts."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from superai_store import UserError, atomic_json, database, encode, inspect, now

BACKGROUND_CHILDREN = []


def finish_run(path, attempt, receipt):
    """Apply a durable completion receipt, including the assistant message, in one transaction."""
    if not isinstance(receipt, dict):
        raise UserError("完成回执应为对象")
    with database(path) as db:
        row = db.execute("SELECT * FROM runs WHERE id=?", (attempt,)).fetchone()
        if not row or receipt.get("attempt") != attempt or receipt.get("promptHash") != row["prompt_hash"]:
            raise UserError("完成回执与原尝试不匹配")
        expected_execution = json.loads(row["context_selection"] or "{}").get("intent", {}).get("executionId")
        if receipt.get("executionId") is not None and receipt["executionId"] != expected_execution:
            raise UserError("完成回执与原执行标识不匹配")
        if receipt.get("state") not in ("completed", "failed", "unknown"):
            raise UserError("完成回执状态无效")
        answer = receipt.get("answer")
        if answer is not None and not isinstance(answer, str):
            raise UserError("完成回执回答格式无效")
        if receipt["state"] == "completed" and not answer:
            raise UserError("完成回执缺少回答")
        if not isinstance(receipt.get("diagnostic"), str) or not receipt["diagnostic"]:
            raise UserError("完成回执缺少执行诊断")
        if receipt.get("answerHash") != hashlib.sha256((answer or "").encode()).hexdigest():
            raise UserError("完成回执校验失败")
        if row["state"] == "stopped":
            raise UserError("已停止尝试拒绝迟到完成回执")
        if row["state"] != "unknown":
            if row["state"] != receipt["state"] or row["answer"] != answer:
                raise UserError("终态回执冲突")
            return
        if (row["state"] == receipt["state"] and row["answer"] == answer
                and row["diagnostic"] == receipt.get("diagnostic")):
            return
        db.execute("UPDATE runs SET state=?,answer=?,diagnostic=?,updated_at=? WHERE id=?",
                   (receipt["state"], answer, receipt.get("diagnostic"), now(), attempt))
        if receipt["state"] == "completed":
            db.execute("INSERT OR IGNORE INTO messages(project,role,text,source,observed_at) VALUES(?,?,?,?,?)",
                       (row["project"], "assistant", answer, f"run:{attempt}:assistant", now()))



def codex_native_ref(events_file):
    for line in events_file.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "thread.started" and isinstance(event.get("thread_id"), str):
            return {"threadId": event["thread_id"]}
    return None


def execute_run(path, attempt):
    """Execute only a pre-reserved run. A nonblocking OS lock prevents duplicate workers."""
    record = inspect(path, attempt)
    if record["state"] != "unknown":
        return record
    output_dir = Path(record["output_dir"])
    output_dir.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    output_dir.mkdir(mode=0o700, exist_ok=True)
    lock_file = output_dir / "worker.lock"
    with lock_file.open("a+b") as lock:
        if os.name == "posix":
            import fcntl
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return inspect(path, attempt)
        else:
            # Background operation is Ubuntu-only until Windows execution locking is verified.
            import msvcrt
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return inspect(path, attempt)
        record = inspect(path, attempt)
        if record["state"] != "unknown":
            return record
        completion = output_dir / "completion.json"
        if completion.exists():
            finish_run(path, attempt, json.loads(completion.read_text(encoding="utf-8")))
            return inspect(path, attempt)
        if (output_dir / "execution.json").exists():
            # A prior worker may have started Codex before losing its durable completion.
            return record
        selection = record.get("context_selection") or {}
        agent = selection.get("agent", "codex")
        executable = selection.get("executable") or selection.get("codexPath") or shutil.which("codex")
        adapter_version = selection.get("adapterVersion")
        if agent == "codex" and executable and Path(executable).is_file():
            try:
                version_result = subprocess.run([executable, "--version"], capture_output=True, text=True,
                                                encoding="utf-8", timeout=10)
                if version_result.returncode == 0 and version_result.stdout.strip():
                    adapter_version = version_result.stdout.strip().splitlines()[0]
            except (OSError, subprocess.TimeoutExpired):
                pass
        execution = {"executionId": selection.get("intent", {}).get("executionId"), "workerPid": os.getpid(), "startedAt": now(), "agent": agent,
                     "adapterId": selection.get("adapterId", "codex-cli"),
                     "executable": executable, "adapterVersion": adapter_version,
                     "platform": sys.platform}
        if agent == "codex":
            policy = {"approvalPolicy": "never", "sandbox": "read-only",
                      "model": "gpt-6.2-sol", "reasoningEffort": "low"}
            if sys.platform == "win32":
                policy["windowsSandbox"] = "unelevated"
            policy.update(selection.get("executionPolicy", {}))
            execution["executionPolicy"] = policy
        atomic_json(output_dir / "execution.json", execution)
        with database(path) as db:
            db.execute("UPDATE runs SET execution=?,updated_at=? WHERE id=?", (encode(execution), now(), attempt))
        state = "unknown"
        answer = None
        diagnostic = "执行启动状态待核对"
        try:
            if agent == "zcode":
                from zcode_executor import execute_zcode
                state, answer, diagnostic, adapter_details = execute_zcode(record, output_dir)
                execution.update(adapter_details)
                atomic_json(output_dir / "execution.json", execution)
                with database(path) as db:
                    db.execute("UPDATE runs SET execution=?,updated_at=? WHERE id=?",
                               (encode(execution), now(), attempt))
            else:
                if not executable:
                    raise FileNotFoundError("Codex CLI unavailable")
                answer_file = output_dir / "answer.txt"
                command = [executable, "exec", "--json", "--model", policy["model"],
                           "-c", "model_reasoning_effort=" + encode(policy["reasoningEffort"]),
                           "-c", "approval_policy=" + encode(policy["approvalPolicy"]),
                           "--disable", "hooks", "--disable", "plugins", "-c", "mcp_servers={}",
                           "--ephemeral", "--skip-git-repo-check", "--sandbox", policy["sandbox"], "-o", str(answer_file), "-"]
                if "windowsSandbox" in policy:
                    command[2:2] = ["-c", "windows.sandbox=" + encode(policy["windowsSandbox"])]
                if "responseSchema" in policy:
                    schema_path = output_dir / "response-schema.json"
                    atomic_json(schema_path, policy["responseSchema"])
                    command.extend(["--output-schema", str(schema_path)])
                events_file = output_dir / "codex-events.jsonl"
                with events_file.open("x", encoding="utf-8") as events, \
                        (output_dir / "execution.log").open("x", encoding="utf-8") as log:
                    response = subprocess.run(command, cwd=record["workspace"], input=record["prompt"],
                                              encoding="utf-8", stdout=events, stderr=log, timeout=120)
                answer = answer_file.read_text(encoding="utf-8").strip() if answer_file.is_file() else ""
                state = "completed" if response.returncode == 0 and answer else "failed"
                diagnostic = f"Codex exit={response.returncode}, answerPresent={bool(answer)}"
                native_ref = codex_native_ref(events_file)
                if native_ref:
                    execution["nativeRef"] = native_ref
                atomic_json(output_dir / "execution.json", execution)
                with database(path) as db:
                    db.execute("UPDATE runs SET execution=?,updated_at=? WHERE id=?",
                               (encode(execution), now(), attempt))
        except (subprocess.TimeoutExpired, OSError, KeyboardInterrupt) as error:
            diagnostic = f"执行未确认完成，保留 unknown 及日志。{type(error).__name__}"
        receipt = {"executionId": execution.get("executionId"), "attempt": attempt, "promptHash": record["prompt_hash"], "state": state,
                   "answer": answer, "answerHash": hashlib.sha256((answer or "").encode()).hexdigest(),
                   "diagnostic": diagnostic, "finishedAt": now()}
        atomic_json(completion, receipt)
        finish_run(path, attempt, receipt)
    return inspect(path, attempt)



def reconcile(path, attempt, resume_unstarted=False):
    record = inspect(path, attempt)
    completion = Path(record["output_dir"]) / "completion.json"
    if completion.exists():
        try:
            receipt = json.loads(completion.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            raise UserError("完成回执格式错误，请保留原件") from None
        finish_run(path, attempt, receipt)
    elif resume_unstarted:
        return execute_run(path, attempt)
    return inspect(path, attempt)


def request_stop(path, attempt, reason):
    if not reason.strip():
        raise UserError("停止原因不能为空")
    record = inspect(path, attempt)
    if record["state"] in ("completed", "failed", "stopped"):
        raise UserError("终态尝试不能请求停止")
    requested = record.get("stop_requested")
    if requested and record.get("stop_reason") != reason:
        raise UserError("该尝试已有不同的停止原因")
    execution = record.get("execution") or {}
    pid = execution.get("workerPid")
    method = "none"
    requested_at = requested or now()
    if isinstance(pid, int) and pid > 0:
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(pid), "/T"], check=False, capture_output=True, timeout=10)
                method = "taskkill"
            else:
                os.kill(pid, 15)
                method = "SIGTERM"
        except (OSError, subprocess.TimeoutExpired):
            method = "unavailable"
    with database(path) as db:
        db.execute("UPDATE runs SET stop_requested=?,stop_reason=?,updated_at=? WHERE id=?",
                   (requested_at, reason, now(), attempt))
    return {"attempt": attempt, "state": record["state"], "stopRequested": requested_at,
            "reason": reason, "cancelCapability": "process-stop", "stopMethod": method,
            "resources": "retained-until-confirmed"}


def confirm_stopped(path, attempt, evidence):
    if not evidence.strip():
        raise UserError("停止确认证据不能为空")
    record = inspect(path, attempt)
    if not record.get("stop_requested"):
        raise UserError("该尝试没有停止请求")
    if record["state"] in ("completed", "failed"):
        raise UserError("尝试已有终态，不能改写为 stopped")
    execution = record.get("execution") or {}
    pid = execution.get("workerPid")
    if isinstance(pid, int) and pid > 0:
        try:
            if os.name == "nt":
                probe = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=10)
                alive = str(pid) in probe.stdout
            else:
                os.kill(pid, 0)
                alive = True
        except (OSError, subprocess.TimeoutExpired):
            alive = False
        if alive:
            raise UserError("仍能观察到执行进程，暂不能确认停止")
    output_dir = Path(record["output_dir"])
    if (output_dir / "completion.json").exists():
        raise UserError("已存在完成回执，请先对账原尝试")
    confirmed_at = now()
    with database(path) as db:
        db.execute("UPDATE runs SET state='stopped',stop_confirmation=?,stop_evidence=?,updated_at=? WHERE id=?",
                   (confirmed_at, evidence, confirmed_at, attempt))
    return {"attempt": attempt, "state": "stopped", "stopRequested": record["stop_requested"],
            "stopConfirmed": confirmed_at, "evidence": evidence, "resources": "released"}



def launch_background(path, attempt, entrypoint):
    # Only the attempt ID and database location cross this process boundary; the task is already frozen.
    record = inspect(path, attempt)
    output_dir = Path(record["output_dir"])
    output_dir.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    output_dir.mkdir(mode=0o700, exist_ok=False)
    with (output_dir / "worker.log").open("x", encoding="utf-8") as log:
        child = subprocess.Popen([sys.executable, str(Path(entrypoint).resolve()), "--database", str(Path(path).resolve()),
                                  "_worker", "--attempt", attempt], stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=log, start_new_session=True, close_fds=True)
        BACKGROUND_CHILDREN[:] = [process for process in BACKGROUND_CHILDREN if process.poll() is None]
        BACKGROUND_CHILDREN.append(child)
    return inspect(path, attempt)

