"""Verify that unclassified session history remains searchable but cannot reach an executor."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superai


class HistoryOnlyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai archive ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.store = self.root / "unclassified.db"
        self.archive = self.root / "missing source workspace"
        self.project = superai.register(self.store, "old-project", None, "unclassified", history_only=True)
        superai.note(self.store, "old-project", "record", "Historical discussion stays searchable")

    def test_archived_history_is_searchable_but_dispatch_is_rejected_before_codex(self):
        self.assertEqual(self.project["mode"], "history-only")
        self.assertTrue(Path(self.project["workspace"]).is_dir())
        self.assertEqual(superai.history(self.store, "old-project")["messages"][0]["text"],
                         "Historical discussion stays searchable")
        with patch.object(superai.shutil, "which") as lookup:
            with self.assertRaises(superai.UserError):
                superai.run(self.store, "old-project", "should-not-run", "Read")
            lookup.assert_not_called()

    def test_history_can_be_activated_only_after_explicit_relocation(self):
        real_workspace = self.root / "restored source workspace"
        real_workspace.mkdir()
        with self.assertRaises(superai.UserError):
            superai.register(self.store, "old-project", real_workspace, "unclassified")
        active = superai.register(self.store, "old-project", real_workspace, "unclassified", relocate=True)
        self.assertEqual(active["mode"], "active")
        self.assertEqual(len(superai.history(self.store, "old-project")["messages"]), 1)
        self.assertEqual(superai.projects(self.store)["projects"][0]["mode"], "active")

    def test_wrong_boundary_and_nonempty_unrelated_database_do_not_import(self):
        with self.assertRaises(superai.UserError):
            superai.register(self.store, "other", self.root, "personal")
        unrelated = self.root / "other.db"
        with subprocess.Popen([sys.executable, "-c", "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]);"
                              "c.execute('create table x(a)');c.close()", str(unrelated)]) as process:
            process.wait(timeout=10)
        with self.assertRaises(superai.UserError):
            superai.register(unrelated, "lost", self.root, "unclassified", history_only=True)
        self.assertEqual(len(superai.history(self.store, "old-project")["messages"]), 1)


if __name__ == "__main__":
    unittest.main()
