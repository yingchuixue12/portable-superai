"""Exercise crash recovery and detached execution through normal CLI requests."""

from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superai
import codex_executor


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai execution ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.store = self.root / "context.db"
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        superai.register(self.store, "demo", self.workspace, "personal")

    def cli(self, *arguments):
        output = io.StringIO()
        with redirect_stdout(output):
            code = superai.main(["--database", str(self.store), *arguments])
        return code, json.loads(output.getvalue())

    def reserve(self, attempt="A"):
        with patch.object(superai.shutil, "which", return_value="codex"):
            self.assertTrue(superai.prepare_run(self.store, "demo", attempt, "Read synthetic input"))
        return superai.inspect(self.store, attempt)

    def test_windows_policy_is_frozen_and_used_by_normal_run(self):
        commands = []

        def external(command, **kwargs):
            commands.append(command)
            Path(command[command.index("-o") + 1]).write_text("POLICY_OK", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)

        with patch.object(superai.sys, "platform", "win32"), \
                patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=external):
            status, record = self.cli("run", "--project", "demo", "--attempt", "windows-policy",
                                      "--task", "Read synthetic input")
        self.assertEqual(status, 0)
        expected = {"approvalPolicy": "never", "sandbox": "read-only", "windowsSandbox": "unelevated",
                    "model": "gpt-6.2-sol", "reasoningEffort": "low"}
        self.assertEqual(record["context_selection"]["executionPolicy"], expected)
        self.assertEqual(record["execution"]["executionPolicy"], expected)
        self.assertIn('approval_policy="never"', commands[0])
        self.assertEqual(commands[0][commands[0].index("--model") + 1], "gpt-6.2-sol")
        self.assertIn('model_reasoning_effort="low"', commands[0])
        self.assertIn('windows.sandbox="unelevated"', commands[0])
        self.assertEqual(commands[0][commands[0].index("--sandbox") + 1], "read-only")
        self.assertEqual(self.cli("run", "--project", "demo", "--attempt", "windows-policy",
                                  "--task", "Read synthetic input"), (status, record))

    def test_legacy_windows_reservation_uses_observable_policy_defaults(self):
        self.reserve("legacy-policy")
        with superai.database(self.store) as db:
            row = db.execute("SELECT context_selection FROM runs WHERE id='legacy-policy'").fetchone()
            selection = json.loads(row[0])
            selection.pop("executionPolicy", None)
            db.execute("UPDATE runs SET context_selection=? WHERE id='legacy-policy'", (json.dumps(selection),))

        def external(command, **kwargs):
            self.assertIn('windows.sandbox="unelevated"', command)
            self.assertIn('approval_policy="never"', command)
            Path(command[command.index("-o") + 1]).write_text("LEGACY_OK", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)

        with patch.object(codex_executor.sys, "platform", "win32"), \
                patch.object(superai.subprocess, "run", side_effect=external):
            record = superai.execute_run(self.store, "legacy-policy")
        self.assertEqual(record["state"], "completed")
        self.assertNotIn("executionPolicy", record["context_selection"])
        self.assertEqual(record["execution"]["executionPolicy"]["windowsSandbox"], "unelevated")

    def test_cli_task_intent_and_execution_identity_survive_replay_and_collection(self):
        def external(command, **kwargs):
            Path(command[command.index("-o") + 1]).write_text("INTENT_OK", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)

        arguments = ("run", "--project", "demo", "--attempt", "intent-attempt", "--task", "Actual task",
                     "--task-id", "goal", "--step-id", "step-a", "--plan-version", "revision-2",
                     "--request", "User original request")
        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=external):
            status, record = self.cli(*arguments)
        self.assertEqual(status, 0)
        intent = record["context_selection"]["intent"]
        self.assertEqual(intent["taskId"], "goal")
        self.assertEqual(intent["stepId"], "step-a")
        self.assertEqual(intent["planVersion"], "revision-2")
        self.assertEqual(intent["originalRequest"], "User original request")
        self.assertEqual(intent["originalRequestRef"], "run:intent-attempt:user")
        self.assertTrue(intent["snapshotId"].startswith("snapshot-"))
        self.assertEqual(record["execution"]["executionId"], intent["executionId"])
        receipt_file = Path(record["output_dir"]) / "completion.json"
        self.assertEqual(json.loads(receipt_file.read_text())["executionId"], intent["executionId"])
        messages = superai.history(self.store, "demo")["messages"]
        self.assertEqual(messages[0]["text"], "User original request")
        self.assertEqual(record["task"], "Actual task")
        with patch.object(superai.subprocess, "run") as executor:
            self.assertEqual(self.cli(*arguments), (0, record))
            self.assertEqual(self.cli("run", "--project", "demo", "--attempt", "intent-attempt",
                                      "--task", "Actual task"), (0, record))
            changed = list(arguments)
            changed[changed.index("revision-2")] = "revision-3"
            self.assertEqual(self.cli(*changed)[0], 2)
            executor.assert_not_called()
        collected = self.root / "intent collection.json"
        status, result = self.cli("collect", "--attempt", "intent-attempt", "--entry", "answer",
                                  "--boundary", "personal", "--output", str(collected))
        self.assertEqual(status, 0)
        self.assertEqual(result["receipt"]["intent"], intent)
        backup = self.root / "intent history.db"
        superai.backup_history(self.store, backup)
        self.assertEqual(superai.inspect(backup, "intent-attempt"), record)

    def test_execution_identity_is_reserved_before_launch_and_wrong_identity_is_rejected(self):
        record = self.reserve()
        execution_id = record["context_selection"]["intent"]["executionId"]
        self.assertTrue(execution_id.startswith("execution-"))
        self.assertIsNone(record["execution"])
        self.assertEqual(superai.inspect(self.store, "A")["context_selection"]["intent"]["executionId"], execution_id)
        answer = "Result for another execution"
        with self.assertRaisesRegex(superai.UserError, "执行标识"):
            superai.finish_run(self.store, "A", {
                "attempt": "A", "executionId": "execution-wrong", "promptHash": record["prompt_hash"],
                "state": "completed", "answer": answer,
                "answerHash": hashlib.sha256(answer.encode()).hexdigest(), "diagnostic": "synthetic mismatch",
            })
        self.assertEqual(superai.inspect(self.store, "A")["state"], "unknown")

    def test_legacy_attempt_without_intent_replays_without_inventing_associations(self):
        record = self.reserve()
        selection = dict(record["context_selection"])
        selection.pop("intent")
        with superai.database(self.store) as db:
            db.execute("UPDATE runs SET context_selection=? WHERE id='A'", (json.dumps(selection),))
        with patch.object(superai.subprocess, "run") as executor:
            status, replay = self.cli("run", "--project", "demo", "--attempt", "A",
                                      "--task", "Read synthetic input")
            self.assertEqual(status, 1)
            self.assertNotIn("intent", replay["context_selection"])
            status, error = self.cli("run", "--project", "demo", "--attempt", "A",
                                     "--task", "Read synthetic input", "--task-id", "new-association")
            self.assertEqual(status, 2)
            self.assertIn("已绑定", error["error"])
            executor.assert_not_called()

    def test_completion_receipt_recovers_database_failure_without_rerunning(self):
        self.reserve()

        def external(command, **kwargs):
            Path(command[command.index("-o") + 1]).write_text("RECOVERED", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)

        with patch.object(superai.shutil, "which", return_value="codex"), \
                patch.object(superai.subprocess, "run", side_effect=external) as runner, \
                patch.object(codex_executor, "finish_run", side_effect=OSError("simulated disk-full commit")):
            with self.assertRaises(OSError):
                superai.execute_run(self.store, "A")
            self.assertEqual(runner.call_count, 1)
        self.assertEqual(superai.inspect(self.store, "A")["state"], "unknown")
        code, recovered = self.cli("reconcile", "--attempt", "A")
        self.assertEqual(code, 0)
        self.assertEqual(recovered["answer"], "RECOVERED")
        self.assertEqual(superai.reconcile(self.store, "A"), recovered)
        messages = superai.history(self.store, "demo")["messages"]
        self.assertEqual(sum(row["role"] == "assistant" for row in messages), 1)

    def test_real_sqlite_abort_rolls_back_state_and_answer_then_receipt_recovers(self):
        self.reserve()
        with superai.database(self.store) as db:
            db.execute("CREATE TRIGGER abort_answer BEFORE INSERT ON messages "
                       "WHEN NEW.role='assistant' BEGIN SELECT RAISE(ABORT,'synthetic storage failure'); END")

        def external(command, **kwargs):
            Path(command[command.index("-o") + 1]).write_text("TRANSACTION_OK", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)

        with patch.object(superai.shutil, "which", return_value="codex"),                 patch.object(superai.subprocess, "run", side_effect=external):
            with self.assertRaises(superai.sqlite3.IntegrityError):
                superai.execute_run(self.store, "A")
        self.assertEqual(superai.inspect(self.store, "A")["state"], "unknown")
        self.assertEqual(len(superai.history(self.store, "demo")["messages"]), 1)
        with superai.database(self.store) as db:
            db.execute("DROP TRIGGER abort_answer")
        self.assertEqual(superai.reconcile(self.store, "A")["answer"], "TRANSACTION_OK")
        self.assertEqual(len(superai.history(self.store, "demo")["messages"]), 2)

    def test_explicit_recovery_can_start_reserved_but_unlaunched_snapshot(self):
        original = self.reserve()
        with patch.object(superai.subprocess, "run") as runner:
            unchanged = superai.reconcile(self.store, "A")
            runner.assert_not_called()
        self.assertEqual(unchanged["prompt"], original["prompt"])

        def external(command, **kwargs):
            self.assertEqual(kwargs["input"], original["prompt"])
            Path(command[command.index("-o") + 1]).write_text("STARTED_ONCE", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0)

        with patch.object(superai.subprocess, "run", side_effect=external) as runner:
            code, result = self.cli("reconcile", "--attempt", "A", "--resume-unstarted")
            self.assertEqual(code, 0)
            self.assertEqual(result["answer"], "STARTED_ONCE")
            self.assertEqual(runner.call_count, 1)
            self.assertEqual(superai.reconcile(self.store, "A", resume_unstarted=True), result)
            self.assertEqual(runner.call_count, 1)

    def test_worker_start_without_completion_cannot_be_restarted(self):
        record = self.reserve()
        directory = Path(record["output_dir"])
        directory.mkdir(parents=True)
        (directory / "execution.json").write_text('{"workerPid":12345}', encoding="utf-8")
        with patch.object(superai.subprocess, "run") as runner:
            self.assertEqual(superai.execute_run(self.store, "A")["state"], "unknown")
            runner.assert_not_called()

    def test_doctor_reports_missing_tool_without_creating_database_or_claiming_connection(self):
        missing = self.root / "not-created.db"
        with patch.object(superai.shutil, "which", return_value=None):
            result = superai.doctor(missing)
        self.assertFalse(missing.exists())
        self.assertIsNone(result["codex"]["executable"])
        self.assertEqual(result["codex"]["modelConnection"], "not-checked")
        self.assertEqual(result["zcode"]["adapter"], "dependencies-missing")

    def test_chat_uses_same_project_history_and_reports_task_reference(self):
        with patch("builtins.input", side_effect=["Read synthetic input", "/history", "/quit"]),                 patch.object(superai, "run", return_value={"state": "completed", "answer": "CHAT_OK"}) as runner:
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(superai.chat(self.store, "demo"), 0)
        self.assertIn("CHAT_OK", output.getvalue())
        self.assertIn("chat-", output.getvalue())
        self.assertEqual(runner.call_args.args[1], "demo")

    def test_wrong_receipt_hash_is_rejected_and_unknown_preserved(self):
        record = self.reserve()
        receipt = {"attempt": "A", "promptHash": record["prompt_hash"], "state": "completed",
                   "answer": "tampered", "answerHash": "a" * 64, "diagnostic": "synthetic"}
        with self.assertRaises(superai.UserError):
            superai.finish_run(self.store, "A", receipt)
        self.assertEqual(superai.inspect(self.store, "A")["state"], "unknown")

    def test_history_backup_reopens_and_cannot_dispatch_or_overwrite(self):
        with patch.object(superai.shutil, "which", return_value="codex"):
            self.reserve()
        backup = self.root / "backup.db"
        result = superai.backup_history(self.store, backup)
        self.assertEqual(result["mode"], "history-only")
        self.assertEqual(len(result["sha256"]), 64)
        self.assertEqual(superai.inspect(backup, "A")["state"], "unknown")
        self.assertEqual(len(superai.history(backup, "demo")["messages"]), 1)
        with self.assertRaises(superai.UserError):
            superai.run(backup, "demo", "new", "Read")
        original = backup.read_bytes()
        with self.assertRaises(superai.UserError):
            superai.backup_history(self.store, backup)
        self.assertEqual(backup.read_bytes(), original)
        with self.assertRaises(superai.UserError):
            superai.backup_history(self.root / "missing.db", self.root / "missing-backup.db")
        self.assertFalse((self.root / "missing.db").exists())

    def test_backup_sync_failure_cleans_partial_target_and_allows_retry(self):
        superai.note(self.store, "demo", "retained", "Synthetic original memory")
        previous = self.root / "previous.db"
        superai.backup_history(self.store, previous)
        previous_bytes = previous.read_bytes()
        original_history = superai.history(self.store, "demo")
        target = self.root / "new backup.db"
        for failure in ("file-sync", "directory-sync"):
            with self.subTest(failure=failure):
                attribute = "fsync" if failure == "file-sync" else "sync_directory"
                owner = superai.os if failure == "file-sync" else superai
                with patch.object(owner, attribute, side_effect=OSError("synthetic backup sync failure")):
                    status, result = self.cli("backup", "--output", str(target))
                self.assertEqual(status, 2)
                self.assertIn("sync failure", result["error"])
                self.assertFalse(target.exists())
                self.assertEqual(previous.read_bytes(), previous_bytes)
                self.assertEqual(superai.history(self.store, "demo"), original_history)
        status, receipt = self.cli("backup", "--output", str(target))
        self.assertEqual(status, 0)
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), receipt["sha256"])
        self.assertEqual(superai.history(target, "demo"), original_history)

    def test_corrupt_history_backup_cannot_change_existing_receiver(self):
        superai.note(self.store, "demo", "source", "Source memory")
        archive = self.root / "damaged.db"
        superai.backup_history(self.store, archive)
        content = archive.read_bytes()
        archive.write_bytes(content[:100])
        receiver = self.root / "receiver.db"
        superai.register(receiver, "demo", self.workspace, "personal")
        superai.note(receiver, "demo", "local", "Existing receiver memory")
        before = receiver.read_bytes()
        with self.assertRaises(superai.sqlite3.DatabaseError):
            superai.receive_history(receiver, archive, "demo", self.workspace)
        self.assertEqual(receiver.read_bytes(), before)
        self.assertEqual(superai.history(receiver, "demo")["messages"][0]["text"], "Existing receiver memory")

    def test_relocation_preserves_history_and_requires_no_unknown_execution(self):
        destination = self.root / "relocated"
        destination.mkdir()
        with self.assertRaises(superai.UserError):
            superai.register(self.store, "demo", destination, "personal")
        result = superai.register(self.store, "demo", destination, "personal", relocate=True)
        self.assertEqual(result["workspace"], str(destination))
        self.reserve()
        with self.assertRaises(superai.UserError):
            superai.register(self.store, "demo", self.workspace, "personal", relocate=True)

    @unittest.skipUnless(sys.platform == "linux", "Ubuntu process concurrency")
    def test_two_cli_processes_reserve_only_one_executor(self):
        bin_dir = self.root / "race-bin"
        bin_dir.mkdir()
        counter = self.root / "calls.txt"
        codex = bin_dir / "codex"
        codex.write_text(f"#!{sys.executable}\n"
                         "import pathlib, sys, time\n"
                         "if '--version' in sys.argv:\n"
                         "    print('codex-cli race-test')\n"
                         "else:\n"
                         "    sys.stdin.read()\n"
                         f"    with open({str(counter)!r}, 'a') as f: f.write('call\\n')\n"
                         "    time.sleep(0.4)\n"
                         "    pathlib.Path(sys.argv[sys.argv.index('-o')+1]).write_text('RACE_OK')\n",
                         encoding="utf-8")
        codex.chmod(0o700)
        environment = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
        command = [sys.executable, str(Path(superai.__file__)), "--database", str(self.store), "run",
                   "--project", "demo", "--attempt", "race", "--task", "Read synthetic input", "--background"]
        callers = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, env=environment) for _ in range(2)]
        for caller in callers:
            stdout, stderr = caller.communicate(timeout=10)
            self.assertEqual(caller.returncode, 0, stdout + stderr)
            self.assertEqual(json.loads(stdout)["id"], "race")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            record = superai.reconcile(self.store, "race")
            if record["state"] != "unknown":
                break
            time.sleep(0.05)
        self.assertEqual(record["state"], "completed", record)
        self.assertEqual(counter.read_text(), "call\n")
        messages = superai.history(self.store, "demo")["messages"]
        self.assertEqual(len(messages), 2)

    @unittest.skipUnless(sys.platform == "linux", "Ubuntu process reservation integration")
    def test_different_attempts_racing_for_shared_workspace_reserve_only_one(self):
        bin_dir = self.root / "conflict-bin"
        bin_dir.mkdir()
        codex = bin_dir / "codex"
        counter = self.root / "conflict-calls.txt"
        release = self.root / "release-worker"
        codex.write_text(
            f"#!{sys.executable}\n"
            "import pathlib, sys, time\n"
            "if '--version' in sys.argv:\n"
            "    print('codex-cli conflict-test')\n"
            "else:\n"
            "    sys.stdin.read()\n"
            f"    with open({str(counter)!r}, 'a') as stream: stream.write('call\\n')\n"
            "    deadline = time.monotonic() + 10\n"
            f"    while not pathlib.Path({str(release)!r}).exists() and time.monotonic() < deadline:\n"
            "        time.sleep(0.02)\n"
            "    pathlib.Path(sys.argv[sys.argv.index('-o') + 1]).write_text('CONFLICT_OK')\n",
            encoding="utf-8")
        codex.chmod(0o700)
        environment = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
        base = [sys.executable, str(Path(superai.__file__)), "--database", str(self.store), "run",
                "--project", "demo", "--task", "Read synthetic input", "--background"]
        callers = []
        try:
            callers = [subprocess.Popen([*base, "--attempt", attempt], stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, env=environment)
                       for attempt in ("race-first", "race-second")]
            responses = []
            for caller in callers:
                stdout, stderr = caller.communicate(timeout=15)
                self.assertFalse(stderr, stderr)
                responses.append((caller.returncode, json.loads(stdout)))
            self.assertCountEqual([status for status, result in responses], [0, 2])
            accepted = next(result for status, result in responses if status == 0)
            rejected = next(result for status, result in responses if status == 2)
            self.assertIn(accepted["id"], rejected["error"])
        finally:
            release.touch()
            for caller in callers:
                if caller.poll() is None:
                    caller.communicate(timeout=15)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            record = superai.reconcile(self.store, accepted["id"])
            if record["state"] != "unknown":
                break
            time.sleep(0.05)
        self.assertEqual(record["state"], "completed", record)
        self.assertEqual(counter.read_text(), "call\n")
        self.assertEqual(len(superai.history(self.store, "demo")["runs"]), 1)

    @unittest.skipUnless(sys.platform == "linux", "Ubuntu background integration")
    def test_detached_worker_survives_cli_exit_and_replay_uses_original(self):
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        codex = bin_dir / "codex"
        codex.write_text(f'''#!{sys.executable}
import json, pathlib, sys, time
if '--version' in sys.argv:
    print('codex-cli detached-test')
else:
    prompt = sys.stdin.read()
    assert 'Read synthetic input' in prompt
    time.sleep(0.15)
    args = sys.argv
    pathlib.Path(args[args.index('-o') + 1]).write_text('DETACHED_OK', encoding='utf-8')
''', encoding="utf-8")
        codex.chmod(0o700)
        environment = {**os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")}
        command = [sys.executable, str(Path(superai.__file__)), "--database", str(self.store), "run",
                   "--project", "demo", "--attempt", "background", "--task", "Read synthetic input", "--background"]
        original = subprocess.run(command, check=True, capture_output=True, text=True, env=environment)
        self.assertEqual(json.loads(original.stdout)["id"], "background")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            result = superai.reconcile(self.store, "background")
            if result["state"] != "unknown":
                break
            time.sleep(0.05)
        self.assertEqual(result["state"], "completed", result)
        self.assertEqual(result["answer"], "DETACHED_OK")
        replay = subprocess.run(command, check=True, capture_output=True, text=True, env=environment)
        self.assertEqual(json.loads(replay.stdout), result)


if __name__ == "__main__":
    unittest.main()
