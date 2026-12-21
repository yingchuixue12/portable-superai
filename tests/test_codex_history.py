"""Regression coverage for local rollout formats and bounded task context."""

from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_history
import superai


def write_session(file, session, texts):
    rows = [{"type": "session_meta", "payload": {"id": session, "cwd": "/synthetic/project"}}]
    rows.extend({"timestamp": f"2026-12-19T01:00:{index:02d}Z", "type": "event_msg", "payload": {
        "type": "user_message", "message": text}} for index, text in enumerate(texts))
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai history ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.file = self.root / "sessions" / "2026" / "rollout-01.jsonl"
        write_session(self.file, "synthetic", ["独立项目历史", "下一步做接口验证"])

    def test_inventory_groups_archived_and_segmented_rollouts_and_reports_errors(self):
        second = self.root / "archived_sessions" / "rollout-02.jsonl"
        write_session(second, "synthetic", ["later"])
        bad = self.root / "sessions" / "bad.jsonl"
        bad.write_text('{broken}\n')
        result = codex_history.discover(self.root)
        self.assertEqual(result["fileCount"], 3)
        self.assertEqual(result["sessionCount"], 1)
        self.assertEqual(len(result["sessions"][0]["files"]), 2)
        self.assertFalse(result["sessions"][0]["archived"])
        self.assertEqual(len(result["failures"]), 1)

    def test_utf8_cut_tail_is_reported_and_retry_retains_chinese_text(self):
        original = self.file.read_bytes()
        record = json.dumps({"type": "event_msg", "timestamp": "2026-12-19T01:00:03Z", "payload": {
            "type": "user_message", "message": "中文尾部"}}, ensure_ascii=False).encode()
        cut = record.index("文".encode()) + 1
        self.file.write_bytes(original + record[:cut])
        self.assertEqual(codex_history.read_session([self.file])[2], 1)
        self.file.write_bytes(original + record + b"\n")
        self.assertEqual(codex_history.read_session([self.file])[1][-1]["text"], "中文尾部")

    def test_identical_text_in_different_turns_is_not_dropped_as_duplicate_format(self):
        rows = [{"type": "session_meta", "payload": {"id": "synthetic"}},
                {"timestamp": "2026-12-19T01:00:00Z", "type": "response_item", "payload": {
                    "type": "message", "role": "user", "content": [{"type": "input_text", "text": "继续"}]}},
                {"timestamp": "2026-12-19T01:05:00Z", "type": "event_msg", "payload": {
                    "type": "user_message", "message": "继续"}}]
        self.file.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        self.assertEqual(len(codex_history.read_session([self.file])[1]), 2)

    def test_compressed_equivalent_and_corruption(self):
        if not shutil.which("zstd"):
            self.skipTest("zstd CLI unavailable")
        compressed = self.file.with_suffix(".jsonl.zst")
        subprocess.run(["zstd", "--quiet", str(self.file), "-o", str(compressed)], check=True)
        plain = codex_history.read_session([self.file])
        packed = codex_history.read_session([compressed])
        self.assertEqual([message["source"] for message in plain[1]], [message["source"] for message in packed[1]])
        with patch.dict(sys.modules, {"compression": None}):
            fallback = codex_history.read_session([compressed])
        self.assertEqual([message["source"] for message in packed[1]], [message["source"] for message in fallback[1]])
        compressed.write_bytes(compressed.read_bytes()[:-8])
        with self.assertRaises(codex_history.HistoryError):
            codex_history.read_session([compressed])

    def test_duplicate_files_and_separate_identical_messages(self):
        # Same timestamp/text can legitimately occur twice in the same representation.
        with self.file.open("a", encoding="utf-8") as stream:
            line = json.dumps({"timestamp": "2026-12-19T01:00:03Z", "type": "event_msg", "payload": {
                "type": "user_message", "message": "重复要求"}}, ensure_ascii=False) + "\n"
            stream.write(line * 2)
        _, messages, _ = codex_history.read_session([self.file, self.file])
        self.assertEqual(len(messages), 4)
        self.assertNotEqual(messages[-1]["source"], messages[-2]["source"])

    def test_selective_batch_resumes_after_partial_failure(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        store = self.root / "history.db"
        superai.register(store, "demo", workspace, "personal")
        first = superai.import_sessions(store, "demo", ["synthetic", "missing"], self.root)
        self.assertEqual(first["status"], "partial")
        self.assertEqual(first["results"][0]["imported"], 2)
        later = self.root / "sessions" / "later.jsonl"
        write_session(later, "missing", ["recovered source"])
        second = superai.import_sessions(store, "demo", ["synthetic", "missing"], self.root)
        self.assertEqual(second["status"], "completed")
        self.assertEqual(second["results"][0]["imported"], 0)
        self.assertEqual(second["results"][1]["imported"], 1)

    def test_search_stays_in_project_and_returns_sources_from_multiple_sessions(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        store = self.root / "search.db"
        superai.register(store, "first", workspace, "personal")
        superai.register(store, "second", workspace, "personal")
        other_file = self.root / "other.jsonl"
        write_session(other_file, "other-session", ["接口检查二", "unrelated"])
        superai.import_codex(store, "first", [self.file])
        superai.import_codex(store, "first", [other_file])
        third_file = self.root / "third.jsonl"
        write_session(third_file, "third-session", ["接口检查属于另一个项目"])
        superai.import_codex(store, "second", [third_file])
        result = superai.history(store, "first", "接口")
        self.assertEqual(len(result["messages"]), 2)
        self.assertTrue(all(row["project"] == "first" for row in result["messages"]))
        self.assertEqual({row["source_file"] for row in result["messages"]}, {str(self.file), str(other_file)})
        self.assertEqual(len(superai.history(store, "second", "接口")["messages"]), 1)

    def test_long_context_is_bounded_auditable_and_explicit_selection_validated(self):
        messages = [{"id": index, "role": "user", "text": "历史资料" * 2000,
                     "source": f"synthetic:{index}"} for index in range(20)]
        messages[2]["text"] = "database migration 决定使用 SQLite"
        selected, manifest = superai.choose_context(messages, "database migration", 5000)
        self.assertLessEqual(len(superai.encode(selected)), 5002)
        self.assertTrue(manifest["truncated"])
        self.assertTrue(manifest["omittedIds"])
        explicit, audit = superai.choose_context(messages, "database", 5000, [2])
        self.assertEqual([message["id"] for message in explicit], [2])
        self.assertEqual(audit["policy"], "explicit")
        with self.assertRaises(superai.UserError):
            superai.choose_context(messages, "task", 5000, [999])

    def test_context_escaping_cannot_break_budget_or_make_negative_ranges(self):
        messages = [{"id": 1, "role": "user", "text": "\x00" * 20000, "source": "synthetic"}]
        chosen, manifest = superai.choose_context(messages, "task", 1000)
        self.assertLessEqual(len(superai.encode(chosen)), 1000)
        start, end = manifest["truncated"][0]["includedRange"]
        self.assertGreaterEqual(start, 0)
        self.assertGreater(end, start)
        self.assertEqual(chosen[0]["text"], messages[0]["text"][start:end])

    def test_explicit_context_is_complete_or_rejected_before_dispatch(self):
        messages = [{"id": 1, "role": "user", "text": "x" * 15000, "source": "synthetic"}]
        with self.assertRaises(superai.UserError):
            superai.choose_context(messages, "task", 1000, [1])
        chosen, manifest = superai.choose_context(messages, "task", 20000, [1])
        self.assertEqual(chosen[0]["text"], messages[0]["text"])
        self.assertFalse(manifest["truncated"])

    def test_existing_v1_database_migrates_without_losing_history(self):
        store = self.root / "original.db"
        with closing(sqlite3.connect(store)) as db, db:
            db.execute(f"PRAGMA application_id={superai.APPLICATION_ID}")
            db.execute("PRAGMA user_version=1")
            db.execute("CREATE TABLE runs(id TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY)")
            db.execute("CREATE TABLE projects(id TEXT PRIMARY KEY,workspace TEXT NOT NULL,boundary TEXT NOT NULL)")
            db.execute("INSERT INTO runs VALUES('old-run')")
        with superai.database(store) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 10)
            self.assertEqual(db.execute("SELECT id FROM runs").fetchone()[0], "old-run")
            self.assertIsNone(db.execute("SELECT context_selection FROM runs").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
