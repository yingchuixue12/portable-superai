"""Run an explicit, self-contained two-turn acceptance with the receiving machine's Codex."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--real-model", action="store_true", required=True,
                        help="Explicitly permit two calls using this machine's Codex configuration")
    parser.add_argument("--background", action="store_true")
    args = parser.parse_args()
    directory = args.directory.expanduser().resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    workspace = directory / "demo project"
    workspace.mkdir(mode=0o700)
    values = workspace / "values.json"
    values.write_text('[7, 14]\n', encoding="utf-8")
    source = directory / "synthetic-session.jsonl"
    rows = [{"type": "session_meta", "payload": {"id": "synthetic-acceptance"}},
            {"timestamp": "2026-12-19T00:00:00Z", "type": "event_msg", "payload": {
                "type": "user_message", "message": "For this project all numerical results use the prefix MVP=."}},
            {"timestamp": "2026-12-19T00:00:01Z", "type": "event_msg", "payload": {
                "type": "agent_message", "message": "Recorded the project prefix."}}]
    source.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    command = [sys.executable, str(ROOT / "superai.py"), "--database", str(directory / "context.db")]

    def call(*arguments):
        result = subprocess.run([*command, *arguments], capture_output=True, text=True, encoding="utf-8", timeout=180)
        if result.returncode:
            raise RuntimeError(result.stdout or result.stderr)
        return json.loads(result.stdout)

    call("project", "--project", "demo", "--workspace", str(workspace), "--boundary", "personal")
    imported = call("import-codex", "--project", "demo", "--file", str(source))
    replay = call("import-codex", "--project", "demo", "--file", str(source))
    if imported["imported"] != 2 or replay["imported"] != 0:
        raise RuntimeError("Import replay did not preserve exactly two messages")
    tasks = [
        ("first", "Read values.json. Sum the numbers using the prefix agreed in the imported history. "
         "Reply with exactly the prefixed number on one line. Keep files unchanged.", "MVP=21"),
        ("second", "Use the previous completed result in the history. Add one to its numeric value, "
         "keep its prefix, and reply with exactly the new result on one line. Keep files unchanged.", "MVP=22"),
    ]
    receipts = []
    for attempt, task, expected in tasks:
        arguments = ["run", "--project", "demo", "--attempt", attempt, "--task", task]
        if args.background:
            arguments.append("--background")
        record = call(*arguments)
        deadline = time.monotonic() + 150
        while record["state"] == "unknown" and args.background and time.monotonic() < deadline:
            time.sleep(0.25)
            record = call("reconcile", "--attempt", attempt)
        if record["state"] != "completed" or record["answer"] != expected:
            raise RuntimeError(f"Attempt {attempt} failed expected result: {record['state']}")
        repeated = call(*arguments)
        if repeated != record:
            raise RuntimeError("Completed attempt replay changed the original record")
        receipts.append({"attempt": attempt, "state": record["state"], "answer": record["answer"],
                         "promptHash": record["prompt_hash"], "contextIds": record["context_ids"]})
        print(f"{attempt}: {record['answer']}", flush=True)
    if values.read_text(encoding="utf-8") != '[7, 14]\n':
        raise RuntimeError("Synthetic project changed")
    backup = call("backup", "--output", str(directory / "history-backup.db"))
    report = {"status": "passed", "background": args.background, "python": sys.version,
              "database": str(directory / "context.db"), "runs": receipts, "backup": backup}
    (directory / "acceptance.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"PASS: {directory / 'acceptance.json'}")


if __name__ == "__main__":
    main()
