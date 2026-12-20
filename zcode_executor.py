"""Ubuntu ZCode CLI invocation inside an isolated, read-only workspace."""

import json
import os
from pathlib import Path
import subprocess
import sys


DISALLOWED_TOOLS = (
    "Agent,AskUserQuestion,Bash,Edit,EnterPlanMode,ExitPlanMode,Glob,Grep,Read,SendMessage,Skill,TaskStop,"
    "TodoRead,TodoWrite,WebFetch,Write,ListSessions,ReadSession,CreateSession,ForkSession,"
    "SendToSession,WaitSessions,InterruptSession,RenameSession,ListModels"
)


def _sandbox_command(record, cli_arguments):
    selection = record["context_selection"]
    executable = Path(selection["executable"]).resolve()
    workspace = Path(record["workspace"]).resolve()
    home = Path(selection["zcodeHome"]).resolve()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(home, 0o700)

    command = [selection["bubblewrapPath"], "--die-with-parent", "--ro-bind", "/", "/",
               "--dev", "/dev", "--unshare-pid", "--proc", "/proc", "--tmpfs", "/tmp",
               "--dir", "/tmp/workspace", "--ro-bind", str(workspace), "/tmp/workspace",
               "--dir", "/tmp/agent-home", "--bind", str(home), "/tmp/agent-home"]
    if executable.suffix == ".cjs":
        command.extend(["--dir", "/tmp/zcode", "--ro-bind", str(executable.parent), "/tmp/zcode",
                        "--ro-bind", selection["nodePath"], "/tmp/node"])
        cli_command = ["/tmp/node", "/tmp/zcode/zcode.cjs"]
    else:
        command.extend(["--ro-bind", str(executable), "/tmp/zcode-entry"])
        cli_command = ["/tmp/zcode-entry"]
    command.extend(["--tmpfs", "/home", "--tmpfs", "/root", "--tmpfs", "/media",
                    "--tmpfs", "/mnt", "--tmpfs", "/run/media", "--tmpfs", "/run/user",
                    "--tmpfs", "/srv", "--tmpfs", "/var/tmp", "--tmpfs", "/etc/ssh",
                    "--tmpfs", "/etc/ssl/private", "--chdir", "/tmp/workspace", "--clearenv",
                    "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp/agent-home",
                    "--setenv", "USERPROFILE", "/tmp/agent-home", "--setenv", "ZCODE_DATA_BASE_DIR",
                    "/tmp/agent-home", "--setenv", "ZCODE_STORAGE_DIR", "/tmp/agent-home/.zcode/storage",
                    "--setenv", "TMPDIR", "/tmp", "--setenv", "NO_COLOR", "1",
                    "--setenv", "LANG", "C.UTF-8", "--", *cli_command, *cli_arguments])
    return command


def execute_zcode(record, output_dir):
    """Run one fixed prompt and retain ZCode's native reference and version."""
    selection = record["context_selection"]
    execution = {"agent": "zcode", "adapterId": "zcode-cli", "executable": selection["executable"],
                 "platform": sys.platform}
    try:
        version = subprocess.run(_sandbox_command(record, ["--version"]), cwd="/", capture_output=True,
                                text=True, encoding="utf-8", timeout=15)
    except (OSError, subprocess.TimeoutExpired) as error:
        return "failed", None, f"ZCode 版本检查失败，{type(error).__name__}", execution
    if version.returncode != 0 or not version.stdout.strip():
        return "failed", None, f"ZCode 版本检查失败，exit={version.returncode}", execution
    execution["adapterVersion"] = version.stdout.strip().splitlines()[0]

    command = _sandbox_command(record, [
        "--prompt", record["prompt"], "--cwd", "/tmp/workspace", "--mode", "plan",
        "--output-format", "json", "--no-color", "--toolsearch-mode", "off",
        "--workflow-mode", "disabled", "--agent-always-background", "off",
        "--disallowed-tools", DISALLOWED_TOOLS,
    ])
    try:
        response = subprocess.run(command, cwd="/", capture_output=True, text=True,
                                  encoding="utf-8", timeout=120)
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout or ""
        stderr = error.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="replace")
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        (output_dir / "zcode-stdout.txt").write_text(stdout, encoding="utf-8")
        (output_dir / "zcode-stderr.txt").write_text(stderr, encoding="utf-8")
        return "unknown", None, "ZCode 调用超时，保留原尝试及运行目录", execution
    except OSError as error:
        return "unknown", None, f"ZCode 启动状态待核对，{type(error).__name__}", execution

    (output_dir / "zcode-stdout.txt").write_text(response.stdout, encoding="utf-8")
    (output_dir / "zcode-stderr.txt").write_text(response.stderr, encoding="utf-8")
    try:
        result = json.loads(response.stdout)
    except json.JSONDecodeError:
        return "unknown", None, "ZCode 未返回可核对的 JSON 结果，保留原尝试", execution
    session_id = result.get("sessionId") if isinstance(result, dict) else None
    answer = result.get("response") if isinstance(result, dict) else None
    if not isinstance(session_id, str) or not session_id or not isinstance(answer, str) or not answer.strip():
        return "unknown", None, "ZCode 结果缺少会话引用或回答，保留原尝试", execution
    execution["nativeRef"] = {"sessionId": session_id}
    if isinstance(result.get("traceId"), str):
        execution["nativeRef"]["traceId"] = result["traceId"]
    state = "completed" if response.returncode == 0 else "failed"
    diagnostic = f"ZCode exit={response.returncode}, sessionIdPresent=true, answerPresent=true"
    return state, answer, diagnostic, execution
