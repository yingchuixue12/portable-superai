"""Offline regression checks for the preserved USB prototype."""

import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("prototype_superai", ROOT / "prototype/superai.py")
superai = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(superai)


class DispatchCollectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai acceptance ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.host = self.root / "host.db"
        self.portable = self.root / "portable.db"
        self.intent = {"attemptId": "A", "scope": "synthetic", "task": "Read synthetic input"}

    def test_acceptance_replay_and_changed_request(self):
        first = superai.dispatch(self.host, self.portable, self.intent)
        self.assertEqual(first, superai.dispatch(self.host, self.portable, self.intent))
        with self.assertRaises(superai.ContractError):
            superai.dispatch(self.host, self.portable, {**self.intent, "task": "Changed task"})

    def test_lost_launch_response_blocks_conflict_and_keeps_independent_task(self):
        superai.dispatch(self.host, self.portable, self.intent)
        calls = []
        self.assertTrue(superai.start(self.host, "A", "synthetic", calls.append))
        self.assertFalse(superai.start(self.host, "A", "synthetic", calls.append))
        self.assertEqual(len(calls), 1)
        self.assertEqual(superai.inspect(self.host, "A")["status"], "unknown")
        with self.assertRaises(superai.ContractError):
            superai.dispatch(self.host, self.portable, {**self.intent, "attemptId": "A2"})
        independent = {**self.intent, "attemptId": "C", "scope": "independent"}
        self.assertEqual(superai.dispatch(self.host, self.portable, independent)["attemptId"], "C")

    def test_collection_rolls_back_partial_selection_and_retries(self):
        superai.dispatch(self.host, self.portable, self.intent)
        superai.start(self.host, "A", "synthetic", lambda reference: None)
        entries = {"answer": {"kind": "copy", "text": "TOTAL=21"},
                   "log": {"kind": "reference", "text": "host-only synthetic log"}}
        superai.publish(self.host, "A", entries, success=True)
        with self.assertRaises(superai.ContractError):
            superai.collect(self.host, self.portable, "A", ["answer", "missing"])
        with superai.database(self.portable, "portable") as db:
            self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone()[0], 0)
        first = superai.collect(self.host, self.portable, "A", ["answer", "log"])
        self.assertEqual(first, superai.collect(self.host, self.portable, "A", ["answer", "log"]))
        self.assertEqual(first[0]["text"], "TOTAL=21")
        self.assertNotIn("text", first[1])
        with self.assertRaises(superai.ContractError):
            superai.publish(self.host, "A", {"answer": {"kind": "copy", "text": "changed"}}, success=True)


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai handoff ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.workspace = self.root / "receiver with spaces"
        subprocess.run(["git", "clone", "--branch", "main", str(ROOT / "prototype/project.bundle"),
                        str(self.workspace)], check=True, capture_output=True)
        self.handoff = json.loads((ROOT / "prototype/handoff.json").read_text(encoding="utf-8"))

    def test_packaged_handoff_ready_without_original_host(self):
        self.assertEqual(superai.assess_handoff(self.handoff, self.workspace)["status"], "ready")

    def test_dirty_checkout_blocks_dispatch_and_creates_no_databases(self):
        (self.workspace / "config.json").write_text('{"version": 1}\n', encoding="utf-8")
        host = self.root / "host.db"
        portable = self.root / "portable.db"
        result = superai.run_handoff(host, portable, "B", self.workspace, self.handoff, "Synthetic task")
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(host.exists())
        self.assertFalse(portable.exists())

    def test_wrong_project_identity_is_blocked(self):
        result = superai.assess_handoff({**self.handoff, "projectId": "unrelated"}, self.workspace)
        self.assertEqual(result["status"], "blocked")

    def test_committed_regression_is_blocked(self):
        subprocess.run(["git", "-C", str(self.workspace), "-c", "user.name=Synthetic",
                        "-c", "user.email=synthetic@example.invalid", "revert", "--no-edit", "HEAD"],
                       check=True, capture_output=True)
        result = superai.assess_handoff(self.handoff, self.workspace)
        self.assertEqual(result["status"], "blocked")
        self.assertTrue(any("required code" in value for value in result["missing"]))


if __name__ == "__main__":
    unittest.main()
