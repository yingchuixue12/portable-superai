"""Verify that explicit context changes affect future runs while preserving previous evidence."""

from contextlib import redirect_stdout
import hashlib
import io
import json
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

    def test_cli_snapshot_freezes_truncated_text_and_survives_withdrawal_and_backup(self):
        def cli(*arguments, store=None):
            output = io.StringIO()
            with redirect_stdout(output):
                status = superai.main(["--database", str(store or self.store), *arguments])
            return status, json.loads(output.getvalue())

        original_text = "历史材料" * 900 + "SNAPSHOT_TARGET" + "后续细节" * 900
        status, note = cli("note", "--project", "demo", "--id", "long-note", "--text", original_text)
        self.assertEqual(status, 0)
        sent_prompts = []

        def external(command, **kwargs):
            sent_prompts.append(kwargs["input"])
            Path(command[command.index("-o") + 1]).write_text("SNAPSHOT_OK", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)

        arguments = ("run", "--project", "demo", "--attempt", "snapshot", "--task", "Find SNAPSHOT_TARGET",
                     "--context-limit", "1000")
        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=external):
            status, frozen = cli(*arguments)
        self.assertEqual(status, 0)
        self.assertEqual(sent_prompts, [frozen["prompt"]])
        self.assertEqual(hashlib.sha256(frozen["prompt"].encode()).hexdigest(), frozen["prompt_hash"])
        payload = json.loads(frozen["prompt"].split("\n", 1)[1])
        self.assertEqual([item["id"] for item in payload["history"]], frozen["context_ids"])
        self.assertEqual(frozen["context_ids"], [note["id"]])
        included_range = frozen["context_selection"]["truncated"][0]["includedRange"]
        start, end = included_range
        self.assertGreater(start, 0)
        self.assertLess(end, len(original_text))
        self.assertEqual(payload["history"][0]["text"], original_text[start:end])
        self.assertEqual(payload["history"][0]["source"], "note:demo:long-note")

        status, _ = cli("revoke", "--project", "demo", "--message", str(note["id"]),
                        "--reason", "Synthetic rule superseded")
        self.assertEqual(status, 0)
        cli("note", "--project", "demo", "--id", "new-note", "--text", "Replacement context")
        with patch.object(superai.subprocess, "run") as executor:
            self.assertEqual(cli(*arguments), (0, frozen))
            executor.assert_not_called()
        self.assertEqual(cli("inspect", "--attempt", "snapshot"), (0, frozen))
        with patch.object(superai.shutil, "which", return_value="codex"):
            status, rejected = cli("run", "--project", "demo", "--attempt", "revoked-selection",
                                   "--task", "Read", "--context-id", str(note["id"]))
        self.assertEqual(status, 2)
        self.assertIn("撤回", rejected["error"])
        self.assertEqual(len(superai.history(self.store, "demo")["runs"]), 1)
        backup = self.root / "snapshot history.db"
        self.assertEqual(cli("backup", "--output", str(backup))[0], 0)
        self.assertEqual(cli("inspect", "--attempt", "snapshot", store=backup), (0, frozen))
        status, history = cli("history", "--project", "demo", store=backup)
        self.assertEqual(status, 0)
        self.assertEqual(history["messages"][0]["text"], original_text)
        self.assertIsNotNone(history["messages"][0]["revocation"])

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
