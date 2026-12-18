"""Verify that explicit context changes affect future runs while preserving previous evidence."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superai


class ContextChangeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai context changes ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.store = self.root / "context.db"
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        superai.register(self.store, "demo", self.workspace, "personal")

    def execute(self, attempt):
        def external(command, **kwargs):
            Path(command[command.index("-o") + 1]).write_text("OK", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)
        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=external):
            return superai.run(self.store, "demo", attempt, "Use project context")

    def test_note_replay_withdrawal_future_snapshot_and_previous_prompt(self):
        original = superai.note(self.store, "demo", "prefix-v1", "Use OLD_PREFIX= for output")
        self.assertEqual(superai.note(self.store, "demo", "prefix-v1", "Use OLD_PREFIX= for output"), original)
        with self.assertRaises(superai.UserError):
            superai.note(self.store, "demo", "prefix-v1", "Use NEW_PREFIX=")
        first = self.execute("first")
        self.assertIn("OLD_PREFIX", first["prompt"])
        withdrawn = superai.revoke(self.store, "demo", original["id"], "Replaced by new project convention")
        self.assertEqual(superai.revoke(self.store, "demo", original["id"],
                                       "Replaced by new project convention"), withdrawn)
        replacement = superai.note(self.store, "demo", "prefix-v2", "Use NEW_PREFIX= for output")
        second = self.execute("second")
        self.assertNotIn("OLD_PREFIX", second["prompt"])
        self.assertIn("NEW_PREFIX", second["prompt"])
        self.assertIn(original["id"], second["context_selection"]["revokedIds"])
        self.assertIn(replacement["id"], second["context_ids"])
        self.assertIn("OLD_PREFIX", superai.inspect(self.store, "first")["prompt"])
        with patch.object(superai.shutil, "which", return_value="codex"):
            with self.assertRaises(superai.UserError):
                superai.run(self.store, "demo", "invalid", "Read", context_ids=[original["id"]])
        messages = superai.history(self.store, "demo")["messages"]
        self.assertIsNotNone(messages[0]["revocation"])

    def test_withdrawal_survives_backup_and_incremental_receive(self):
        original = superai.note(self.store, "demo", "rule", "Old rule")
        first_backup = self.root / "first.db"
        superai.backup_history(self.store, first_backup)
        receiver = self.root / "receiver.db"
        superai.receive_history(receiver, first_backup, "demo", self.workspace)
        superai.revoke(self.store, "demo", original["id"], "Old rule withdrawn")
        second_backup = self.root / "second.db"
        superai.backup_history(self.store, second_backup)
        receipt = superai.receive_history(receiver, second_backup, "demo", self.workspace)
        self.assertEqual(receipt["imported"], 0)
        messages = superai.history(receiver, "demo")["messages"]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["revocation"]["reason"], "Old rule withdrawn")

    def test_cross_project_revoke_and_empty_note_are_rejected(self):
        original = superai.note(self.store, "demo", "rule", "Project rule")
        superai.register(self.store, "other", self.workspace, "personal")
        with self.assertRaises(superai.UserError):
            superai.revoke(self.store, "other", original["id"], "No access")
        with self.assertRaises(superai.UserError):
            superai.note(self.store, "demo", "empty", " ")
        self.assertIsNone(superai.history(self.store, "demo")["messages"][0]["revocation"])


if __name__ == "__main__":
    unittest.main()
