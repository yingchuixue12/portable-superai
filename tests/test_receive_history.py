"""Verify the complete history backup/receive/new-task flow across separate databases."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superai
from test_codex_history import write_session


class ReceiveHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai receive ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.original = self.root / "original.db"
        self.target = self.root / "target.db"
        self.source_workspace = self.root / "source project"
        self.target_workspace = self.root / "target project"
        self.source_workspace.mkdir()
        self.target_workspace.mkdir()
        superai.register(self.original, "demo", self.source_workspace, "personal")
        source = self.root / "original.jsonl"
        write_session(source, "original-session", ["约定项目答案前缀为 MOVED="])
        superai.import_codex(self.original, "demo", [source])
        self.backup = self.root / "history.db"

    def test_receive_new_workspace_query_and_actual_task_boundary(self):
        def external(command, **kwargs):
            body = json.loads(kwargs["input"].split("\n", 1)[1])
            self.assertIn("MOVED=", body["history"][0]["text"])
            self.assertEqual(kwargs["cwd"], str(self.target_workspace))
            Path(command[command.index("-o") + 1]).write_text("MOVED=21", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)
        superai.backup_history(self.original, self.backup)
        receipt = superai.receive_history(self.target, self.backup, "demo", self.target_workspace)
        self.assertEqual(receipt["imported"], 1)
        self.assertEqual(superai.receive_history(self.target, self.backup, "demo", self.target_workspace)["imported"], 0)
        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=external):
            result = superai.run(self.target, "demo", "new-host-task", "Compute the answer")
        self.assertEqual(result["answer"], "MOVED=21")
        self.assertEqual(len(superai.history(self.original, "demo")["messages"]), 1)
        self.assertEqual(len(superai.history(self.target, "demo")["messages"]), 3)

    def test_unknown_source_prevents_receiving_and_original_is_preserved(self):
        with patch.object(superai.shutil, "which", return_value="codex"):
            superai.prepare_run(self.original, "demo", "uncertain", "Read")
        superai.backup_history(self.original, self.backup)
        with self.assertRaises(superai.UserError):
            superai.receive_history(self.target, self.backup, "demo", self.target_workspace)
        self.assertFalse(self.target.exists())
        self.assertEqual(superai.inspect(self.original, "uncertain")["state"], "unknown")

    def test_boundary_conflicts_and_unrelated_files_are_rejected(self):
        superai.backup_history(self.original, self.backup)
        superai.register(self.target, "company", self.target_workspace, "company")
        with self.assertRaises(superai.UserError):
            superai.receive_history(self.target, self.backup, "demo", self.target_workspace)
        with self.assertRaises(superai.UserError):
            superai.receive_history(self.target, self.original, "demo", self.target_workspace)
        self.assertEqual(len(superai.projects(self.target)["projects"]), 1)

    def test_imported_attempt_identifier_cannot_be_reused_for_a_new_execution(self):
        def external(command, **kwargs):
            Path(command[command.index("-o") + 1]).write_text("ORIGINAL", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)
        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=external):
            superai.run(self.original, "demo", "original-task", "Read")
        superai.backup_history(self.original, self.backup)
        superai.receive_history(self.target, self.backup, "demo", self.target_workspace)
        with self.assertRaises(superai.UserError):
            superai.run(self.target, "demo", "original-task", "Changed")
        self.assertEqual(len(superai.history(self.target, "demo")["messages"]), 3)


if __name__ == "__main__":
    unittest.main()
