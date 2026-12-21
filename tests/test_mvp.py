"""Exercise the MVP from its CLI boundary, faking only the external executor."""

from contextlib import closing, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superai


class MvpTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai mvp ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.store = self.root / "private" / "context.db"
        self.workspace = self.root / "project with spaces"
        self.workspace.mkdir()
        (self.workspace / "values.json").write_text('[7,14]\n', encoding="utf-8")
        self.source = self.root / "session.jsonl"
        self.write_session()
        self.assertEqual(self.cli("project", "--project", "demo", "--workspace", str(self.workspace),
                                  "--boundary", "personal")[0], 0)

    def cli(self, *arguments):
        output = io.StringIO()
        with redirect_stdout(output):
            status = superai.main(["--database", str(self.store), *arguments])
        return status, json.loads(output.getvalue())

    def write_session(self, session_id="synthetic-session"):
        rows = [
            {"type": "session_meta", "payload": {"id": session_id}},
            {"timestamp": "2026-12-18T10:00:00Z", "type": "response_item", "payload": {
                "type": "message", "role": "user", "content": [{"type": "input_text",
                "text": "约定结果使用 DEMO= 前缀。"}]}},
            {"timestamp": "2026-12-18T10:00:01Z", "type": "response_item", "payload": {
                "type": "message", "role": "assistant", "phase": "final_answer", "content": [
                    {"type": "output_text", "text": "已记录这一项目约定。"}]}},
        ]
        self.source.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
                               encoding="utf-8")

    def import_source(self):
        return self.cli("import-codex", "--project", "demo", "--file", str(self.source))

    def execute(self, attempt, task):
        return self.cli("run", "--project", "demo", "--attempt", attempt, "--task", task)

    def test_complete_flow_context_followup_replay_and_reopen(self):
        self.assertEqual(self.import_source()[1]["imported"], 2)
        self.assertEqual(self.import_source()[1]["imported"], 0)
        prompts = []

        def codex(command, **kwargs):
            prompt = json.loads(kwargs["input"].split("\n", 1)[1])
            prompts.append(prompt)
            self.assertEqual(Path(kwargs["cwd"]), self.workspace)
            self.assertIn("--ephemeral", command)
            self.assertIn('approval_policy="never"', command)
            self.assertEqual(command[command.index("--model") + 1], "gpt-6.2-sol")
            self.assertIn('model_reasoning_effort="low"', command)
            self.assertEqual(command[command.index("--sandbox") + 1], "read-only")
            if len(prompts) == 1:
                self.assertIn("DEMO=", prompt["history"][0]["text"])
                answer = "DEMO=21"
            else:
                self.assertTrue(any(message["text"] == "DEMO=21" for message in prompt["history"]))
                answer = "DEMO=22"
            Path(command[command.index("-o") + 1]).write_text(answer, encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)

        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=codex) as runner:
            first = self.execute("first", "Sum values using the historical prefix")
            self.assertEqual(first[0], 0)
            self.assertEqual(first[1]["answer"], "DEMO=21")
            self.assertEqual(self.execute("first", "Sum values using the historical prefix"), first)
            self.assertEqual(self.execute("first", "Changed task")[0], 2)
            self.assertEqual(self.cli("run", "--project", "demo", "--attempt", "first", "--task",
                                      "Sum values using the historical prefix", "--context-limit", "1000")[0], 2)
            self.assertEqual(self.execute("second", "Add one to the previous answer")[1]["answer"], "DEMO=22")
            self.assertEqual(runner.call_count, 2)
        # Reopen through a separate interpreter and the real command line.
        result = subprocess.run([sys.executable, str(Path(superai.__file__)), "--database", str(self.store),
                                 "history", "--project", "demo", "--contains", "DEMO="],
                                check=True, capture_output=True, encoding="utf-8")
        messages = json.loads(result.stdout)["messages"]
        self.assertEqual([row["text"] for row in messages][-2:], ["DEMO=21", "DEMO=22"])
        self.assertEqual(messages[0]["source_file"], str(self.source))
        self.assertEqual(messages[0]["source_line"], 2)
        record = self.cli("inspect", "--attempt", "first")[1]
        self.assertEqual(len(record["context_ids"]), 2)
        self.assertIn("DEMO=", record["prompt"])

    def test_import_failure_is_atomic_and_live_tail_can_be_retried(self):
        with self.source.open("a", encoding="utf-8") as stream:
            stream.write('{"type":')
        self.assertEqual(self.import_source()[1]["incompleteTails"], 1)
        with self.source.open("a", encoding="utf-8") as stream:
            stream.write('"event_msg","timestamp":"2026-12-18T10:00:02Z",'
                         '"payload":{"type":"user_message","message":"追加消息"}}\n')
        # Mixed event/response records still preserve both roles.
        result = self.import_source()
        self.assertEqual(result[0], 0)
        self.assertEqual(result[1]["imported"], 1)
        before = self.cli("history", "--project", "demo")[1]
        bad = self.root / "bad.jsonl"
        bad.write_text('{broken}\n', encoding="utf-8")
        status, error = self.cli("import-codex", "--project", "demo", "--file", str(self.source),
                                 "--file", str(bad))
        self.assertEqual(status, 2)
        self.assertIn("error", error)
        self.assertEqual(before, self.cli("history", "--project", "demo")[1])

    def test_mixed_formats_preserve_unpaired_messages_and_dedupe_late_events(self):
        self.assertEqual(self.import_source()[1]["imported"], 2)
        events = [
            {"timestamp": "2026-12-18T10:00:03Z", "type": "event_msg", "payload": {
                "type": "user_message", "message": "约定结果使用 DEMO= 前缀。"}},
            {"timestamp": "2026-12-18T10:00:04Z", "type": "event_msg", "payload": {
                "type": "user_message", "message": "新的独立要求"}},
        ]
        with self.source.open("a", encoding="utf-8") as stream:
            stream.write("".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events))
        self.assertEqual(self.import_source()[1]["imported"], 1)
        first_history = self.cli("history", "--project", "demo")[1]["messages"]
        self.assertEqual(len(first_history), 3)
        # A fresh import of the same mixed log yields the same transcript.
        other_store = self.root / "fresh.db"
        superai.register(other_store, "demo", self.workspace, "personal")
        superai.import_codex(other_store, "demo", [self.source])
        second_history = superai.history(other_store, "demo")["messages"]
        self.assertEqual([row["text"] for row in first_history], [row["text"] for row in second_history])

    def test_mixed_sessions_and_wrong_project_are_rejected(self):
        self.import_source()
        self.cli("project", "--project", "other", "--workspace", str(self.workspace), "--boundary", "personal")
        self.assertEqual(self.cli("import-codex", "--project", "other", "--file", str(self.source))[0], 2)
        second = self.root / "second.jsonl"
        second.write_text(self.source.read_text(encoding="utf-8").replace("synthetic-session", "other-session"), encoding="utf-8")
        self.assertEqual(self.cli("import-codex", "--project", "demo", "--file", str(self.source),
                                  "--file", str(second))[0], 2)
        self.assertEqual(self.cli("project", "--project", "company", "--workspace", str(self.workspace),
                                  "--boundary", "company")[0], 2)

    def test_unknown_execution_is_not_relaunched_and_blocks_same_project(self):
        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=subprocess.TimeoutExpired("codex", 120)) as runner:
            first = self.execute("timed-out", "Read only")
            self.assertEqual(first[1]["state"], "unknown")
            self.assertEqual(self.execute("timed-out", "Read only"), first)
            self.assertEqual(self.execute("conflict", "New task")[0], 2)
            self.assertEqual(runner.call_count, 1)
            self.cli("project", "--project", "alias", "--workspace", str(self.workspace), "--boundary", "personal")
            self.assertEqual(self.cli("run", "--project", "alias", "--attempt", "overlap", "--task", "Read")[0], 2)
        self.assertTrue(Path(first[1]["output_dir"]).is_dir())

    def test_failed_executor_is_preserved_and_missing_tool_does_not_reserve(self):
        with patch.object(superai.shutil, "which", return_value=None):
            self.assertEqual(self.execute("missing-tool", "Read")[0], 2)
        self.assertEqual(self.cli("inspect", "--attempt", "missing-tool")[0], 2)
        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", return_value=subprocess.CompletedProcess("codex", 1)):
            status, result = self.execute("failed", "Read")
            self.assertEqual(status, 1)
            self.assertEqual(result["state"], "failed")
        self.assertEqual(self.cli("inspect", "--attempt", "failed")[1]["state"], "failed")

    @unittest.skipUnless(os.name == "posix", "POSIX private storage modes")
    def test_private_database_creation_and_existing_mode_tightening(self):
        self.assertEqual(self.store.stat().st_mode & 0o777, 0o600)
        loose = self.root / "loose.db"
        loose.touch(mode=0o666)
        loose.chmod(0o644)
        with closing(sqlite3.connect(loose)) as db, db:
            db.execute("CREATE TABLE unrelated(value)")
        with self.assertRaises(superai.UserError):
            superai.register(loose, "demo", self.workspace, "personal")
        self.assertEqual(loose.stat().st_mode & 0o777, 0o600)

    def test_unrelated_database_is_preserved(self):
        path = self.root / "unrelated.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE important(value)")
            db.execute("INSERT INTO important VALUES ('keep')")
        with self.assertRaises(superai.UserError):
            superai.register(path, "demo", self.workspace, "personal")
        with closing(sqlite3.connect(path)) as db, db:
            self.assertEqual(db.execute("SELECT value FROM important").fetchone()[0], "keep")


if __name__ == "__main__":
    unittest.main()
