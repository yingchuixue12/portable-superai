"""Run the synthetic SuperAI handoff from an extracted acceptance package."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def command(*arguments):
    result = subprocess.run(
        [sys.executable, str(ROOT / "superai.py"), *map(str, arguments)],
        check=True, capture_output=True, text=True, encoding="utf-8",
    )
    return json.loads(result.stdout)


def main():
    for executable in ("git", "codex"):
        if not shutil.which(executable):
            raise SystemExit(f"Install {executable} and make it available on PATH before running this demo.")

    workspace = ROOT / "receiver"
    if not workspace.exists():
        subprocess.run(
            ["git", "clone", "--branch", "main", str(ROOT / "project.bundle"), str(workspace)],
            check=True,
        )
    inputs = ("--handoff", ROOT / "handoff.json", "--workspace", workspace)
    assessment = command("assess-handoff", *inputs)
    print(json.dumps(assessment, indent=2))
    if assessment["status"] != "ready":
        raise SystemExit("Handoff blocked. See the missing evidence above.")

    databases = ("--host", ROOT / "receiver.db", "--portable", ROOT / "results.db", "--attempt", "B")
    task = (ROOT / "task-B.txt").read_text(encoding="utf-8").strip()
    execution = command("run-handoff", *inputs, *databases, "--task", task)
    print(json.dumps(execution, indent=2))
    if execution["status"] != "completed":
        if execution["status"] == "failed":
            print(json.dumps(command("host-result", "--host", ROOT / "receiver.db", "--attempt", "B")))
        raise SystemExit("B did not complete. The attempt is preserved for inspection.")
    receipt = command("collect", *databases, "--entry", "answer")
    print(json.dumps(receipt, indent=2))
    if receipt[0]["text"] != "TOTAL=21":
        raise SystemExit("B returned an unexpected result. Expected TOTAL=21.")
    print("PASS: B completed and its result was collected.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr or str(error)) from None
