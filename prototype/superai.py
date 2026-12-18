"""First local dispatch and collection interface for SuperAI."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from uuid import uuid4

FIELDS = {
    "Intent": {
        "attemptId": ("id", "Stable identifier reused when retrying a dispatch."),
        "scope": ("id", "Shared identifier for a resource that execution may modify."),
        "task": ("text", "Task description saved with the intent."),
    },
    "Acceptance": {
        "attemptId": ("id", "Accepted attempt."),
        "host": ("text", "Path to the host database used for inspection."),
        "hostId": ("id", "Identity of that host database."),
        "acceptedAt": ("text", "UTC time of durable acceptance."),
    },
    "Entry": {
        "kind": ("copy or reference", "Permitted portable representation."),
        "text": ("text", "Host result text. Only copied entries include it on the drive."),
    },
    "Handoff": {
        "version": ("integer", "Handoff format version, currently 1."),
        "projectId": ("id", "Stable ID from the tracked .superai-project-id marker."),
        "attemptId": ("id", "Completed upstream attempt."),
        "resultVersion": ("integer", "Version of the upstream result."),
        "targetRef": ("text", "Locally observed target tracking ref."),
        "mergeCommit": ("oid", "Full commit ID of the delivered result."),
        "requiredFiles": ("files", "Repository-relative paths and expected blob IDs."),
        "decisions": ("decisions", "Selected copied decision receipts and text."),
        "observedAt": ("text", "UTC time at which the handoff was exported."),
    },
    "Delivery": {
        "repository": ("text", "Canonical repository identity from the delivery source."),
        "targetRef": ("text", "Branch or ref the delivery is expected on."),
        "mergeCommit": ("text", "Commit recorded as the delivery result."),
    },
}

SCHEMAS = {
    "host": """
        CREATE TABLE IF NOT EXISTS identity (id TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts (
            id TEXT PRIMARY KEY, scope TEXT NOT NULL, intent TEXT NOT NULL,
            acceptance TEXT NOT NULL, status TEXT NOT NULL, execution_ref TEXT,
            result TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS active_scope ON attempts(scope)
            WHERE status IN ('accepted', 'unknown');
    """,
    "portable": """
        CREATE TABLE IF NOT EXISTS intents (
            id TEXT PRIMARY KEY, intent TEXT NOT NULL, host TEXT NOT NULL,
            host_id TEXT NOT NULL, acceptance TEXT
        );
        CREATE TABLE IF NOT EXISTS receipts (
            attempt TEXT NOT NULL, version INTEGER NOT NULL, entry TEXT NOT NULL,
            record TEXT NOT NULL, PRIMARY KEY (attempt, version, entry)
        );
    """,
}


class ContractError(ValueError):
    pass


def validate(record_type, record):
    fields = FIELDS[record_type]
    if not isinstance(record, dict) or record.keys() != fields.keys():
        raise ContractError(f"Invalid fields for {record_type}")
    for key, (kind, _) in fields.items():
        value = record[key]
        if kind == "integer":
            if type(value) is not int or value != 1:
                raise ContractError(f"Unsupported {record_type}.{key}")
            continue
        if kind == "files":
            if not isinstance(value, dict) or not value or any(
                not path or any(part in ("", ".", "..") for part in path.split("/"))
                or any(character in path for character in "\\\0:")
                or not object_id(blob) for path, blob in value.items()
            ):
                raise ContractError("Expected relative paths and full Git blob IDs")
            continue
        if kind == "decisions":
            if not isinstance(value, dict) or not value:
                raise ContractError("At least one copied decision is required")
            for entry, receipt in value.items():
                if (not isinstance(receipt, dict) or set(receipt) !=
                        {"attemptId", "resultVersion", "entry", "kind", "text"}
                        or receipt["attemptId"] != record["attemptId"]
                        or type(receipt["resultVersion"]) is not int
                        or receipt["resultVersion"] != record["resultVersion"]
                        or receipt["entry"] != entry or not entry
                        or receipt["kind"] != "copy" or not isinstance(receipt["text"], str)
                        or not receipt["text"].strip()):
                    raise ContractError(f"Invalid copied decision receipt: {entry}")
            continue
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            raise ContractError(f"Invalid {record_type}.{key}")
        if kind == "oid" and not object_id(value):
            raise ContractError(f"Invalid Git object ID: {key}")
        if kind == "id" and not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", value):
            raise ContractError(f"Invalid identifier {key}")
        if kind == "copy or reference" and value not in ("copy", "reference"):
            raise ContractError(f"Invalid representation {value}")
    return record


def object_id(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", value) is not None


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


@contextmanager
def database(location, role):
    path = Path(location).resolve()
    connection = sqlite3.connect(path, isolation_level=None, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("BEGIN IMMEDIATE")
        try:
            application_id = 0x53555000 + list(SCHEMAS).index(role) + 1
            current_id = connection.execute("PRAGMA application_id").fetchone()[0]
            if not current_id:
                if connection.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise ContractError("Database already contains unrelated data")
                connection.execute(f"PRAGMA application_id={application_id}")
                connection.execute("PRAGMA user_version=1")
                for statement in SCHEMAS[role].split(";"):
                    if statement.strip():
                        connection.execute(statement)
                if role == "host":
                    connection.execute("INSERT INTO identity VALUES (?)", (uuid4().hex,))
            elif current_id != application_id:
                raise ContractError(f"Database is not a SuperAI {role} database")
            elif connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ContractError("Unsupported database version")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
    finally:
        connection.close()


def _attempt(db, attempt_id):
    row = db.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)).fetchone()
    if row is None:
        raise ContractError(f"Unknown attempt {attempt_id}")
    return row


def submit(host, intent, expected_host_id, recorded_acceptance=None):
    validate("Intent", intent)
    attempt_id = intent["attemptId"]
    with database(host, "host") as db:
        host_id = db.execute("SELECT id FROM identity").fetchone()[0]
        if host_id != expected_host_id:
            raise ContractError("Host database changed; the original attempt needs verification")
        previous = db.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)).fetchone()
        if previous:
            if previous["intent"] != encode(intent):
                raise ContractError("Attempt ID already belongs to a different intent")
            if recorded_acceptance and recorded_acceptance != previous["acceptance"]:
                raise ContractError("Host acceptance disagrees with the portable receipt")
            return json.loads(previous["acceptance"])
        if recorded_acceptance:
            raise ContractError("Host no longer has the accepted attempt; verify the original execution")
        blocker = db.execute(
            "SELECT id, status FROM attempts WHERE scope=? AND status IN ('accepted', 'unknown')",
            (intent["scope"],),
        ).fetchone()
        if blocker:
            raise ContractError(f"Scope held by {blocker['id']} ({blocker['status']})")
        acceptance = validate("Acceptance", {
            "attemptId": attempt_id,
            "host": str(Path(host).resolve()),
            "hostId": host_id,
            "acceptedAt": datetime.now(timezone.utc).isoformat(),
        })
        db.execute(
            "INSERT INTO attempts (id, scope, intent, acceptance, status) VALUES (?, ?, ?, ?, 'accepted')",
            (attempt_id, intent["scope"], encode(intent), encode(acceptance)),
        )
        return acceptance


def dispatch(host, portable, intent):
    validate("Intent", intent)
    attempt_id = intent["attemptId"]
    host_identity = str(Path(host).resolve())
    with database(host, "host") as db:
        host_id = db.execute("SELECT id FROM identity").fetchone()[0]
    with database(portable, "portable") as db:
        row = db.execute("SELECT * FROM intents WHERE id=?", (attempt_id,)).fetchone()
        if row and (row["intent"] != encode(intent) or row["host"] != host_identity
                    or row["host_id"] != host_id):
            raise ContractError("Portable intent already refers to a different request or host")
        if row is None:
            db.execute("INSERT INTO intents VALUES (?, ?, ?, ?, NULL)",
                       (attempt_id, encode(intent), host_identity, host_id))
    acceptance = submit(host, intent, host_id, row["acceptance"] if row else None)
    with database(portable, "portable") as db:
        db.execute("UPDATE intents SET acceptance=? WHERE id=?", (encode(acceptance), attempt_id))
    return acceptance


def inspect(host, attempt_id):
    with database(host, "host") as db:
        row = _attempt(db, attempt_id)
        return {
            "acceptance": json.loads(row["acceptance"]),
            "status": row["status"],
            "executionRef": row["execution_ref"],
            "resultVersion": 1 if row["result"] is not None else None,
        }


def start(host, attempt_id, adapter, launch):
    identity = f"{Path(host).resolve()}:{attempt_id}".encode()
    reference = f"superai-{hashlib.sha256(identity).hexdigest()[:24]}"
    with database(host, "host") as db:
        row = _attempt(db, attempt_id)
        if row["status"] != "accepted":
            return False
        db.execute("UPDATE attempts SET status='unknown', execution_ref=? WHERE id=?",
                   (f"{adapter}:{reference}", attempt_id))
    launch(reference)
    return True


def publish(host, attempt_id, entries, *, success, delivery=None):
    for entry in entries.values():
        validate("Entry", entry)
    if not entries:
        raise ContractError("Result must contain at least one entry")
    if delivery is not None:
        validate("Delivery", delivery)
    result = encode({"entries": entries, "delivery": delivery})
    status = "completed" if success else "failed"
    with database(host, "host") as db:
        row = _attempt(db, attempt_id)
        if row["result"] == result and row["status"] == status:
            return
        if row["status"] != "unknown":
            raise ContractError("Result is immutable and requires an active execution")
        db.execute("UPDATE attempts SET status=?, result=? WHERE id=?", (status, result, attempt_id))


def host_result(host, attempt_id):
    with database(host, "host") as db:
        row = _attempt(db, attempt_id)
        if row["result"] is None:
            raise ContractError(f"No published result for {attempt_id} ({row['status']})")
        published = json.loads(row["result"])
        if set(published) != {"entries", "delivery"}:
            published = {"entries": published, "delivery": None}
        return {"attemptId": attempt_id, "resultVersion": 1, "status": row["status"],
                "entries": published["entries"], "delivery": published["delivery"],
                "acceptance": json.loads(row["acceptance"])}


def collect(host, portable, attempt_id, selection):
    if not selection:
        raise ContractError("Select at least one result entry")
    result = host_result(host, attempt_id)
    records = []
    with database(portable, "portable") as db:
        intent = db.execute("SELECT * FROM intents WHERE id=?", (attempt_id,)).fetchone()
        if not intent or intent["acceptance"] != encode(result["acceptance"]):
            raise ContractError("No matching acceptance on the portable workspace")
        for name in dict.fromkeys(selection):
            if name not in result["entries"]:
                raise ContractError(f"Unknown entry {name}")
            entry = validate("Entry", result["entries"][name])
            key = (attempt_id, result["resultVersion"], name)
            record = {"attemptId": key[0], "resultVersion": key[1], "entry": name,
                      "kind": entry["kind"]}
            if entry["kind"] == "copy":
                record["text"] = entry["text"]
            else:
                record["host"] = intent["host"]
            previous = db.execute(
                "SELECT record FROM receipts WHERE attempt=? AND version=? AND entry=?", key
            ).fetchone()
            if previous is None:
                db.execute("INSERT INTO receipts VALUES (?, ?, ?, ?)", (*key, encode(record)))
            elif json.loads(previous["record"]) != record:
                raise ContractError("Existing receipt disagrees with published result")
            records.append(record)
    return records



def git_run(workspace, *arguments):
    environment = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        environment.pop(key, None)
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(Path(workspace).resolve()), *arguments],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=environment,
    )


def git_read(workspace, *arguments):
    result = git_run(workspace, *arguments)
    result.check_returncode()
    return result.stdout.strip()


def check_checkout(workspace, target_ref, delivery, required_files, *, project_id=None):
    def git(*arguments):
        return git_read(workspace, *arguments)

    try:
        repository = git("remote", "get-url", "origin") if project_id is None else project_id
        current_ref = git("rev-parse", "--verify", "--end-of-options", target_ref + "^{commit}")
        workspace_head = git("rev-parse", "HEAD")
        merge_commit = git("rev-parse", "--verify", "--end-of-options", f"{delivery['mergeCommit']}^{{commit}}")
    except (subprocess.CalledProcessError, OSError):
        return {"status": "blocked", "missing": ["repository, target ref, or delivery commit cannot be verified"],
                "evidence": [], "observedAt": datetime.now(timezone.utc).isoformat()}

    ancestry = git_run(workspace, "merge-base", "--is-ancestor", merge_commit, current_ref).returncode
    workspace_ancestry = git_run(workspace, "merge-base", "--is-ancestor", merge_commit, workspace_head).returncode

    evidence = [
        {"kind": "repository", "value": repository},
        {"kind": "targetRef", "value": target_ref},
        {"kind": "currentCommit", "value": current_ref},
        {"kind": "workspaceHead", "value": workspace_head},
        {"kind": "deliveryCommit", "value": merge_commit},
    ]
    missing = []
    if project_id is None:
        if repository != delivery["repository"]:
            missing.append("repository identity does not match the delivery")
    else:
        for commit in {merge_commit, current_ref, workspace_head}:
            actual = git_run(workspace, "show", f"{commit}:.superai-project-id")
            if actual.returncode or actual.stdout.strip() != project_id:
                missing.append("project ID does not match the delivery")
                break
    if ancestry == 1:
        missing.append("delivery commit is not present in the target ref")
    elif ancestry:
        missing.append("delivery ancestry cannot be verified")
    if workspace_ancestry == 1:
        missing.append("workspace HEAD does not contain the delivery commit")
    elif workspace_ancestry:
        missing.append("workspace delivery ancestry cannot be verified")
    for path, expected_blob in required_files.items():
        try:
            delivered_blob = git("rev-parse", f"{merge_commit}:{path}")
            current_blob = git("rev-parse", f"{current_ref}:{path}")
            workspace_blob = git("rev-parse", f"{workspace_head}:{path}")
            evidence.append({"kind": "file", "path": path, "targetBlob": current_blob,
                             "workspaceBlob": workspace_blob})
            if (delivered_blob != expected_blob or current_blob != expected_blob
                    or workspace_blob != expected_blob):
                missing.append(f"required code is unavailable or changed: {path}")
        except subprocess.CalledProcessError:
            missing.append(f"required code is unavailable: {path}")

    dirty = git("status", "--porcelain")
    if dirty:
        missing.append("workspace has local changes")
    if project_id is not None:
        root = Path(workspace).resolve()
        for path in required_files:
            file = root / path
            if not file.is_file() or not file.resolve().is_relative_to(root):
                missing.append(f"required file is absent from checkout: {path}")
    return {
        "status": "ready" if not missing else "blocked",
        "missing": missing, "evidence": evidence,
        "workspaceCommit": current_ref, "workspaceHead": workspace_head,
        "workspaceClean": not bool(dirty),
        "observedAt": datetime.now(timezone.utc).isoformat(),
    }


def assess_resume(host, portable, attempt_id, workspace, target_ref, delivery, required_files, required_entries):
    """Read-only check of a proposed next step against the actual Git workspace."""
    required = {
        "repository": delivery.get("repository"),
        "targetRef": target_ref,
        "mergeCommit": delivery.get("mergeCommit"),
    }
    if not all(isinstance(value, str) and value.strip() for value in required.values()):
        return {"status": "blocked", "missing": ["delivery identity or merge commit"], "evidence": []}

    assessment = check_checkout(workspace, target_ref, delivery, required_files)
    if "workspaceHead" not in assessment:
        return assessment
    missing = assessment["missing"]
    evidence = assessment["evidence"]

    with database(host, "host") as db:
        attempt = db.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)).fetchone()
    if not attempt or not attempt["result"]:
        missing.append("A has no published host result")
    else:
        result = json.loads(attempt["result"])
        if attempt["status"] != "completed":
            missing.append(f"A is not complete ({attempt['status']})")
        for key, value in required.items():
            if (result.get("delivery") or {}).get(key) != value:
                missing.append(f"A result does not confirm {key}")

    with database(portable, "portable") as db:
        intent = db.execute("SELECT * FROM intents WHERE id=?", (attempt_id,)).fetchone()
        rows = db.execute(
            "SELECT entry, record FROM receipts WHERE attempt=? ORDER BY entry", (attempt_id,)
        ).fetchall()
    if (not intent or not attempt
            or intent["acceptance"] != encode(json.loads(attempt["acceptance"]))):
        missing.append("portable result is not linked to this host acceptance")
    receipts = {row["entry"]: json.loads(row["record"]) for row in rows}
    for entry in required_entries:
        receipt = receipts.get(entry)
        if receipt is None or receipt.get("kind") != "copy":
            missing.append(f"required decision is not collected: {entry}")
        else:
            evidence.append({"kind": "decision", "entry": entry, "resultVersion": receipt["resultVersion"]})

    assessment["status"] = "blocked" if missing else "ready"
    return assessment


def export_handoff(host, portable, attempt, workspace, files, entries):
    result = host_result(host, attempt)
    delivery = result["delivery"]
    if result["status"] != "completed" or not delivery:
        raise ContractError("A needs a completed result with delivery evidence")
    commit = delivery["mergeCommit"]
    if not object_id(commit):
        raise ContractError("Delivery requires a full Git commit ID")
    if git_read(workspace, "remote", "get-url", "origin") != delivery["repository"]:
        raise ContractError("Export workspace does not match the delivery repository")
    marker = git_read(workspace, "show", f"{commit}:.superai-project-id")
    blobs = {path: git_read(workspace, "rev-parse", "--verify", f"{commit}:{path}")
             for path in files}
    with database(portable, "portable") as db:
        acceptance = db.execute("SELECT acceptance FROM intents WHERE id=?", (attempt,)).fetchone()
        if not acceptance or acceptance[0] != encode(result["acceptance"]):
            raise ContractError("Portable acceptance does not match A")
        decisions = {}
        for entry in entries:
            row = db.execute(
                "SELECT record FROM receipts WHERE attempt=? AND version=? AND entry=?",
                (attempt, result["resultVersion"], entry),
            ).fetchone()
            expected = result["entries"].get(entry)
            if not row or not expected or expected["kind"] != "copy":
                raise ContractError(f"Required decision is not collected as a copy: {entry}")
            receipt = json.loads(row[0])
            if receipt.get("text") != expected["text"]:
                raise ContractError(f"Decision receipt disagrees with A: {entry}")
            decisions[entry] = receipt
    return validate("Handoff", {
        "version": 1, "projectId": marker, "attemptId": attempt,
        "resultVersion": result["resultVersion"], "targetRef": delivery["targetRef"],
        "mergeCommit": commit, "requiredFiles": blobs, "decisions": decisions,
        "observedAt": datetime.now(timezone.utc).isoformat(),
    })


def assess_handoff(handoff, workspace):
    validate("Handoff", handoff)
    assessment = check_checkout(workspace, handoff["targetRef"], handoff,
                                handoff["requiredFiles"], project_id=handoff["projectId"])
    assessment["handoffObservedAt"] = handoff["observedAt"]
    assessment["upstreamAttempt"] = handoff["attemptId"]
    assessment["evidence"].extend(
        {"kind": "decision", "entry": entry, "resultVersion": receipt["resultVersion"]}
        for entry, receipt in handoff["decisions"].items()
    )
    return assessment


def run_handoff(host, portable, attempt, workspace, handoff, task):
    workspace = Path(workspace).resolve()
    if any(Path(path).resolve().is_relative_to(workspace) for path in (host, portable)):
        raise ContractError("Place SuperAI databases outside the receiving checkout")
    if not task.strip():
        raise ContractError("A downstream task is required")
    check = assess_handoff(handoff, workspace)
    if check["status"] != "ready":
        return check
    codex = shutil.which("codex")
    if not codex:
        raise ContractError("Codex CLI is unavailable on the receiving host")
    digest = hashlib.sha256(encode(handoff).encode()).hexdigest()
    decisions = {entry: receipt["text"] for entry, receipt in handoff["decisions"].items()}
    prompt = f"{task}\n\nCollected decisions: {encode(decisions)}\nHandoff SHA-256: {digest}"
    dispatch(host, portable, {"attemptId": attempt, "scope": handoff["projectId"], "task": prompt})

    def launch(_reference):
        latest = assess_handoff(handoff, workspace)
        if latest["status"] != "ready" or any(
            latest[key] != check[key] for key in ("workspaceCommit", "workspaceHead")
        ):
            diagnostic = "; ".join(latest["missing"]) or "Checkout changed before launch."
            publish(host, attempt, {"execution": {"kind": "reference",
                    "text": diagnostic}}, success=False)
            return
        with tempfile.TemporaryDirectory(prefix="superai-handoff-") as output_dir:
            output = Path(output_dir) / "response.txt"
            command = [
                codex, "exec", "--disable", "hooks", "--disable", "plugins",
                "-c", "mcp_servers={}", "--ephemeral", "--sandbox", "read-only",
                "-o", str(output), "-",
            ]
            try:
                response = subprocess.run(
                    command, cwd=workspace, input=prompt, encoding="utf-8",
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=110,
                )
                answer = output.read_text(encoding="utf-8").strip() if output.is_file() else ""
                success = response.returncode == 0 and bool(answer)
                diagnostic = f"Codex exited with status {response.returncode}."
            except (subprocess.TimeoutExpired, OSError):
                success = False
                diagnostic = "Codex could not complete the request."
            entries = {"execution": {"kind": "reference", "text": diagnostic}}
            if success:
                entries["answer"] = {"kind": "copy", "text": answer}
            publish(host, attempt, entries, success=success)

    start(host, attempt, "codex-read-only", launch)
    return inspect(host, attempt)


def run_probe(host, attempt_id, codex):
    # This adapter runs a fixed, read-only probe using the host's existing identity.
    command = [
        codex, "exec", "--disable", "hooks", "--disable", "plugins", "-c", "mcp_servers={}",
        "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
        "For a synthetic local connectivity test, reply with exactly SUPERAI_V03_OK. Do not use tools or read files.",
    ]
    with tempfile.TemporaryDirectory(prefix="superai-probe-", dir=Path(host).parent) as work:
        output = Path(work) / "result.txt"
        command[2:2] = ["-o", str(output)]
        try:
            execution = subprocess.run(command, cwd=work, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       timeout=90)
            text = output.read_text(encoding="utf-8").strip() if output.is_file() else ""
            success = execution.returncode == 0 and text == "SUPERAI_V03_OK"
            diagnostic = f"Codex exited with status {execution.returncode}."
        except subprocess.TimeoutExpired:
            success = False
            diagnostic = "Codex timed out."
        entries = {"execution": {"kind": "reference", "text": diagnostic}}
        if success:
            entries["decision"] = {"kind": "copy", "text": text}
        publish(host, attempt_id, entries, success=success)


def start_probe(host, attempt_id):
    systemd = shutil.which("systemd-run")
    codex = shutil.which("codex")
    if not systemd or not codex:
        raise ContractError("The probe requires systemd-run and Codex CLI on the host")

    def launch(unit):
        subprocess.run([
            systemd, "--user", "--quiet", "--collect", f"--unit={unit}",
            "--property=RuntimeMaxSec=120", sys.executable, str(Path(__file__).resolve()),
            "_probe", "--host", str(Path(host).resolve()), "--attempt", attempt_id,
            "--codex", codex,
        ], check=True)

    start(host, attempt_id, "systemd", launch)
    return inspect(host, attempt_id)


def field_reference():
    lines = [
        "# 派单与收取字段参考", "",
        "由 `python superai.py fields` 从运行时定义生成。", "",
    ]
    for name, fields in FIELDS.items():
        lines.extend([f"## {name}", "", "| Field | Type | Meaning |", "| --- | --- | --- |"])
        lines.extend(f"| `{field}` | {kind} | {meaning} |"
                     for field, (kind, meaning) in fields.items())
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("fields")
    for action in ("dispatch", "inspect", "start-probe", "host-result", "collect", "assess", "_probe"):
        command = actions.add_parser(action)
        command.add_argument("--host", type=Path, required=True)
        command.add_argument("--attempt", required=True)
        if action in ("dispatch", "collect"):
            command.add_argument("--portable", type=Path, required=True)
        if action == "dispatch":
            command.add_argument("--scope", required=True)
            command.add_argument("--task", required=True)
        if action == "collect":
            command.add_argument("--entry", action="append", required=True)
        if action == "assess":
            command.add_argument("--portable", type=Path, required=True)
            command.add_argument("--workspace", type=Path, required=True)
            command.add_argument("--target-ref", required=True)
            command.add_argument("--delivery", type=Path, required=True)
            command.add_argument("--required-file", action="append", default=[], metavar="PATH=BLOB")
            command.add_argument("--required-entry", action="append", default=[])
        if action == "_probe":
            command.add_argument("--codex", required=True)
    for action in ("export-handoff", "assess-handoff", "run-handoff"):
        command = actions.add_parser(action)
        command.add_argument("--workspace", type=Path, required=True)
        if action != "assess-handoff":
            command.add_argument("--host", type=Path, required=True)
            command.add_argument("--portable", type=Path, required=True)
            command.add_argument("--attempt", required=True)
        if action == "export-handoff":
            command.add_argument("--file", action="append", required=True)
            command.add_argument("--entry", action="append", required=True)
            command.add_argument("--output", type=Path, required=True)
        else:
            command.add_argument("--handoff", type=Path, required=True)
        if action == "run-handoff":
            command.add_argument("--task", required=True)
    args = parser.parse_args()
    try:
        match args.action:
            case "fields":
                sys.stdout.buffer.write(field_reference().encode("utf-8"))
                return
            case "dispatch":
                result = dispatch(args.host, args.portable, {
                    "attemptId": args.attempt, "scope": args.scope, "task": args.task,
                })
            case "inspect":
                result = inspect(args.host, args.attempt)
            case "start-probe":
                result = start_probe(args.host, args.attempt)
            case "host-result":
                result = host_result(args.host, args.attempt)
            case "collect":
                result = collect(args.host, args.portable, args.attempt, args.entry)
            case "assess":
                delivery = json.loads(args.delivery.read_text(encoding="utf-8"))
                required_files = {}
                for item in args.required_file:
                    path, separator, blob = item.partition("=")
                    if not separator or not path or not blob:
                        raise ContractError("--required-file must be PATH=BLOB")
                    required_files[path] = blob
                result = assess_resume(args.host, args.portable, args.attempt, args.workspace,
                                       args.target_ref, delivery, required_files, args.required_entry)
            case "export-handoff":
                result = export_handoff(args.host, args.portable, args.attempt,
                                        args.workspace, args.file, args.entry)
                with args.output.open("x", encoding="utf-8") as output:
                    output.write(encode(result) + "\n")
            case "assess-handoff" | "run-handoff":
                handoff = json.loads(args.handoff.read_text(encoding="utf-8"))
                if args.action == "assess-handoff":
                    result = assess_handoff(handoff, args.workspace)
                else:
                    result = run_handoff(args.host, args.portable, args.attempt,
                                         args.workspace, handoff, args.task)
            case "_probe":
                run_probe(args.host, args.attempt, args.codex)
                return
        print(json.dumps(result))
    except (ContractError, json.JSONDecodeError, OSError, sqlite3.Error, subprocess.CalledProcessError) as error:
        parser.exit(1, f"superai: {error}\n")


if __name__ == "__main__":
    main()
