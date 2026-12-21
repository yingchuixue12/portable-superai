"""Exercise old-store migration failures and retries through the public CLI."""

from contextlib import closing, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superai
import superai_store


class MigrationTests(unittest.TestCase):
    def create_v1_store(self, store, workspace):
        with closing(sqlite3.connect(store)) as db, db:
            db.execute(f"PRAGMA application_id={superai.APPLICATION_ID}")
            db.execute("PRAGMA user_version=1")
            db.execute("CREATE TABLE projects(id TEXT PRIMARY KEY,workspace TEXT NOT NULL,boundary TEXT NOT NULL)")
            db.execute("CREATE TABLE sessions(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id))")
            db.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),"
                       "role TEXT NOT NULL,text TEXT NOT NULL,source TEXT NOT NULL UNIQUE,observed_at TEXT NOT NULL,"
                       "source_file TEXT,source_line INTEGER)")
            db.execute("CREATE TABLE runs(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),"
                       "task TEXT NOT NULL,workspace TEXT NOT NULL,context_ids TEXT NOT NULL,prompt TEXT NOT NULL,"
                       "prompt_hash TEXT NOT NULL,state TEXT NOT NULL,answer TEXT,diagnostic TEXT,"
                       "output_dir TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)")
            db.execute("CREATE UNIQUE INDEX active_project ON runs(project) WHERE state='unknown'")
            db.execute("INSERT INTO projects VALUES(?,?,?)", ("demo", str(workspace), "personal"))
            db.execute("INSERT INTO messages VALUES(1,'demo','user','保留旧会话原文','synthetic:original',"
                       "'2026-12-19',NULL,NULL)")

    def snapshot(self, store):
        with closing(sqlite3.connect(store)) as db:
            return {
                "version": db.execute("PRAGMA user_version").fetchone()[0],
                "schema": db.execute("SELECT type,name,sql FROM sqlite_master ORDER BY type,name").fetchall(),
                "messages": db.execute("SELECT * FROM messages ORDER BY id").fetchall(),
                "projects": db.execute("SELECT * FROM projects ORDER BY id").fetchall(),
            }

    def history_cli(self, store):
        output = io.StringIO()
        with redirect_stdout(output):
            status = superai.main(["--database", str(store), "history", "--project", "demo"])
        return status, json.loads(output.getvalue())

    def test_partial_migration_rolls_back_and_cli_retry_preserves_original_history(self):
        connect = sqlite3.connect
        for fault in ("disk-full", "permission-denied"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory(prefix="superai migration ") as folder:
                root = Path(folder)
                store = root / "old.db"
                self.create_v1_store(store, root)
                before = self.snapshot(store)
                reached_versions = []

                class FaultConnection(sqlite3.Connection):
                    def execute(self, sql, parameters=()):
                        if sql.startswith("ALTER TABLE projects"):
                            reached_versions.append(super().execute("PRAGMA user_version").fetchone()[0])
                            if fault == "disk-full":
                                raise sqlite3.OperationalError("database or disk is full")
                        return super().execute(sql, parameters)

                def failing_connect(*args, **kwargs):
                    db = connect(*args, **kwargs, factory=FaultConnection)
                    if fault == "permission-denied":
                        db.set_authorizer(lambda action, first, second, name, trigger:
                                          sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_ALTER_TABLE
                                          and second == "projects" else sqlite3.SQLITE_OK)
                    return db

                with patch.object(superai_store.sqlite3, "connect", side_effect=failing_connect):
                    status, result = self.history_cli(store)
                self.assertEqual(status, 2)
                self.assertIn("error", result)
                self.assertEqual(reached_versions, [4])
                self.assertEqual(self.snapshot(store), before)

                status, result = self.history_cli(store)
                self.assertEqual(status, 0)
                self.assertEqual(result["messages"][0]["text"], "保留旧会话原文")
                after = self.snapshot(store)
                self.assertEqual(after["version"], 10)
                self.assertEqual(after["messages"], before["messages"])
                with closing(sqlite3.connect(store)) as db:
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertEqual(self.history_cli(store), (status, result))
                self.assertEqual(self.snapshot(store), after)


if __name__ == "__main__":
    unittest.main()
