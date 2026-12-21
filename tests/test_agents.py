"""Check the explicit multi-agent interface through the normal SuperAI CLI."""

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
import zcode_executor


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="superai agents ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.store = self.root / "private" / "context.db"
        self.project = self.root / "project"
        self.project.mkdir()
        superai.register(self.store, "demo", self.project, "personal")

    def cli(self, *arguments):
        output = io.StringIO()
        with redirect_stdout(output):
            status = superai.main(["--database", str(self.store), *arguments])
        return status, json.loads(output.getvalue())

    def test_zcode_result_keeps_native_reference_and_workspace_in_history(self):
        workspace = self.root / "zcode workspace"
        workspace.mkdir()
        (workspace / "values.txt").write_text("ZCODE_VALUE=19\n", encoding="utf-8")
        executable = self.root / "zcode.cjs"
        executable.write_text("// synthetic executable entry\n", encoding="utf-8")
        node = self.root / "node"
        node.touch()
        bwrap = self.root / "bwrap"
        bwrap.touch()
        zcode_home = self.root / "isolated zcode home"
        version = subprocess.CompletedProcess("zcode", 0, stdout="zcode 0.18.4\n", stderr="")
        response = subprocess.CompletedProcess(
            "zcode", 0, stdout=json.dumps({"sessionId": "sess_synthetic", "response": "ZCODE_OK"}), stderr="")
        with patch.object(superai.sys, "platform", "linux"), \
                patch.object(superai.shutil, "which", side_effect=lambda name: {
                "zcode": str(executable), "node": str(node), "bwrap": str(bwrap)}.get(name)), \
                patch.object(zcode_executor.subprocess, "run", side_effect=[version, response]) as runner:
            status, result = self.cli("run", "--project", "demo", "--attempt", "zcode-task",
                                      "--agent", "zcode", "--workspace", str(workspace),
                                      "--zcode-home", str(zcode_home),
                                      "--task", "Use the provided context and reply with the requested marker")

        self.assertEqual(status, 0)
        self.assertEqual(result["state"], "completed")
        self.assertEqual(result["answer"], "ZCODE_OK")
        self.assertEqual(result["workspace"], str(workspace))
        self.assertEqual(result["execution"]["nativeRef"], {"sessionId": "sess_synthetic"})
        self.assertEqual(result["execution"]["adapterVersion"], "zcode 0.18.4")
        self.assertEqual(runner.call_count, 2)
        command = runner.call_args.args[0]
        self.assertIn("--ro-bind", command)
        self.assertIn(str(workspace), command)
        self.assertIn("--mode", command)
        self.assertEqual(command[command.index("--mode") + 1], "plan")
        denied = command[command.index("--disallowed-tools") + 1].split(",")
        self.assertIn("Read", denied)
        self.assertIn("Glob", denied)
        self.assertIn("Grep", denied)
        self.assertIn("Write", denied)
        self.assertIn("Bash", denied)
        self.assertEqual(self.cli("history", "--project", "demo")[1]["runs"], [{
            "id": "zcode-task", "task": "Use the provided context and reply with the requested marker",
            "workspace": str(workspace),
            "agent": "zcode", "state": "completed", "answer": "ZCODE_OK",
            "nativeRef": {"sessionId": "sess_synthetic"}, "adapterVersion": "zcode 0.18.4",
            "updated_at": result["updated_at"],
        }])

    def test_codex_json_events_record_cli_version_and_native_thread(self):
        workspace = self.root / "codex workspace"
        workspace.mkdir()
        executable = self.root / "bin" / "codex"
        executable.parent.mkdir()
        executable.write_text(
            f"#!{sys.executable}\n"
            "import json, pathlib, sys\n"
            "if '--version' in sys.argv:\n"
            "    print('codex-cli 0.177.3')\n"
            "else:\n"
            "    assert '--json' in sys.argv\n"
            "    prompt = sys.stdin.read()\n"
            "    assert 'Synthetic Codex task' in prompt\n"
            "    pathlib.Path(sys.argv[sys.argv.index('-o') + 1]).write_text('CODEX_OK', encoding='utf-8')\n"
            "    print(json.dumps({'type': 'thread.started', 'thread_id': 'thread_synthetic'}))\n",
            encoding="utf-8")
        executable.chmod(0o700)
        actual_run = subprocess.run

        def portable_cli(command, **kwargs):
            return actual_run([sys.executable, *command], **kwargs)

        with patch.object(superai.shutil, "which", return_value=str(executable)), \
                patch.object(superai.subprocess, "run", side_effect=portable_cli):
            status, result = self.cli("run", "--project", "demo", "--attempt", "codex-task",
                                      "--agent", "codex", "--workspace", str(workspace),
                                      "--task", "Synthetic Codex task")

        self.assertEqual(status, 0)
        self.assertEqual(result["answer"], "CODEX_OK")
        self.assertEqual(result["execution"]["nativeRef"], {"threadId": "thread_synthetic"})
        self.assertEqual(result["execution"]["adapterVersion"], "codex-cli 0.177.3")
        history_run = self.cli("history", "--project", "demo")[1]["runs"][0]
        self.assertEqual(history_run["agent"], "codex")
        self.assertEqual(history_run["nativeRef"], {"threadId": "thread_synthetic"})

    def test_independent_directories_can_run_in_parallel_and_pending_tasks_do_not_cross_context(self):
        first_workspace = self.root / "codex workspace"
        second_workspace = self.root / "zcode workspace"
        first_workspace.mkdir()
        second_workspace.mkdir()
        with patch.object(superai.shutil, "which", return_value="codex"):
            first = superai.prepare_run(self.store, "demo", "codex-task", "Task for Codex",
                                        agent="codex", workspace=first_workspace)
            second = superai.prepare_run(self.store, "demo", "zcode-task", "Task for ZCode",
                                         agent="codex", workspace=second_workspace)
        self.assertTrue(first)
        self.assertTrue(second)
        second_record = superai.inspect(self.store, "zcode-task")
        self.assertNotIn("Task for Codex", second_record["prompt"])
        self.assertEqual(second_record["context_selection"]["excludedActiveAttempts"], ["codex-task"])
        conflict_workspace = first_workspace / "nested"
        conflict_workspace.mkdir()
        with patch.object(superai.shutil, "which", return_value="codex"):
            with self.assertRaisesRegex(superai.UserError, "工作目录存在待核对执行"):
                superai.prepare_run(self.store, "demo", "conflict", "Overlap", workspace=conflict_workspace)

    def test_cross_project_overlapping_paths_block_until_original_completion(self):
        parent = self.root / "shared checkout"
        nested = parent / "nested"
        nested.mkdir(parents=True)
        independent = self.root / "independent checkout"
        independent.mkdir()
        superai.register(self.store, "other", parent, "personal")
        with patch.object(superai.shutil, "which", return_value="codex"):
            self.assertTrue(superai.prepare_run(self.store, "demo", "occupied", "Original task", workspace=nested))
            for number, workspace in enumerate((parent, nested)):
                with self.subTest(workspace=workspace):
                    status, result = self.cli("run", "--project", "other", "--attempt", f"overlap-{number}",
                                              "--workspace", str(workspace), "--task", "Conflicting task")
                    self.assertEqual(status, 2)
                    self.assertIn("occupied", result["error"])
            self.assertTrue(superai.prepare_run(self.store, "other", "independent", "Independent task",
                                                workspace=independent))
        occupied = superai.inspect(self.store, "occupied")
        answer = "Original task complete"
        superai.finish_run(self.store, "occupied", {
            "attempt": "occupied", "promptHash": occupied["prompt_hash"], "state": "completed",
            "answer": answer, "answerHash": hashlib.sha256(answer.encode()).hexdigest(),
            "diagnostic": "synthetic completion releases only the original directory",
        })
        with patch.object(superai.shutil, "which", return_value="codex"):
            self.assertTrue(superai.prepare_run(self.store, "other", "after-completion", "Next task",
                                                workspace=parent))
        self.assertEqual(superai.inspect(self.store, "independent")["state"], "unknown")
        self.assertEqual(len(superai.history(self.store, "other")["runs"]), 2)

    @unittest.skipUnless(sys.platform == "linux", "Linux symbolic-link workspace acceptance")
    def test_workspace_symlink_alias_cannot_bypass_cross_project_reservation(self):
        workspace = self.root / "real checkout"
        workspace.mkdir()
        alias = self.root / "aliased checkout"
        alias.symlink_to(workspace, target_is_directory=True)
        superai.register(self.store, "alias-project", alias, "personal")
        with patch.object(superai.shutil, "which", return_value="codex"):
            self.assertTrue(superai.prepare_run(self.store, "demo", "real-path", "Original task", workspace=workspace))
            status, result = self.cli("run", "--project", "alias-project", "--attempt", "alias-path",
                                      "--workspace", str(alias), "--task", "Conflicting alias task")
        self.assertEqual(status, 2)
        self.assertIn("real-path", result["error"])
        self.assertEqual(superai.history(self.store, "alias-project")["runs"], [])

    def test_schema_v5_migration_removes_project_wide_unknown_lock(self):
        first_workspace = self.root / "first"
        second_workspace = self.root / "second"
        first_workspace.mkdir()
        second_workspace.mkdir()
        with patch.object(superai.shutil, "which", return_value="codex"):
            superai.prepare_run(self.store, "demo", "first", "Pending task", workspace=first_workspace)
        with superai.database(self.store) as db:
            db.execute("DROP TABLE workstation_tasks")
            db.execute("DROP TABLE workstation_turns")
            db.execute("DROP TABLE task_events")
            db.execute("DROP TABLE tasks")
            db.execute("DROP INDEX active_workspace")
            db.execute("CREATE UNIQUE INDEX active_project ON runs(project) WHERE state='unknown'")
            db.execute("PRAGMA user_version=5")
        with patch.object(superai.shutil, "which", return_value="codex"):
            self.assertTrue(superai.prepare_run(self.store, "demo", "second", "Independent task",
                                                workspace=second_workspace))
        with superai.database(self.store) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 10)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name='active_project'").fetchone())

    def test_old_attempt_defaults_to_codex_but_rejects_agent_switch(self):
        workspace = self.root / "legacy"
        workspace.mkdir()
        with patch.object(superai.shutil, "which", return_value="codex"):
            superai.prepare_run(self.store, "demo", "legacy", "Old task", workspace=workspace)
        with patch.object(superai.shutil, "which", return_value="codex"):
            self.assertFalse(superai.prepare_run(self.store, "demo", "legacy", "Old task"))
            with self.assertRaisesRegex(superai.UserError, "另一 Agent"):
                superai.prepare_run(self.store, "demo", "legacy", "Old task", agent="zcode")

    def test_dispatch_reserves_both_agents_and_writes_both_results_from_one_cli_call(self):
        codex_workspace = self.root / "Codex checkout"
        zcode_workspace = self.root / "ZCode checkout"
        codex_workspace.mkdir()
        zcode_workspace.mkdir()
        codex = self.root / "bin/codex"
        codex.parent.mkdir()
        codex.touch()
        zcode = self.root / "zcode.cjs"
        zcode.write_text("// synthetic CLI entry\n", encoding="utf-8")
        node = self.root / "node"
        node.touch()
        bwrap = self.root / "bwrap"
        bwrap.touch()
        zcode_home = self.root / "zcode home"
        executables = {"codex": codex, "zcode": zcode, "node": node, "bwrap": bwrap}

        def complete_synthetically(path, attempt):
            record = superai.inspect(path, attempt)
            agent = record["context_selection"]["agent"]
            answer = f"{agent.upper()}_SYNTHETIC_OK"
            superai.finish_run(path, attempt, {
                "attempt": attempt,
                "promptHash": record["prompt_hash"],
                "state": "completed",
                "answer": answer,
                "answerHash": hashlib.sha256(answer.encode()).hexdigest(),
                "diagnostic": "synthetic dispatch test completed",
            })
            return superai.inspect(path, attempt)

        with patch.object(superai.sys, "platform", "linux"), \
                patch.object(superai.shutil, "which",
                          side_effect=lambda name: str(executables[name]) if name in executables else None), \
                patch.object(superai, "execute_run", side_effect=complete_synthetically) as executor:
            arguments = (
                "dispatch", "--project", "demo",
                "--codex-attempt", "pair-codex", "--codex-task", "Read the Codex fixture",
                "--codex-workspace", str(codex_workspace),
                "--zcode-attempt", "pair-zcode", "--zcode-task", "Read the ZCode fixture",
                "--zcode-workspace", str(zcode_workspace), "--zcode-home", str(zcode_home))
            status, result = self.cli(*arguments)
            replay_status, replay = self.cli(*arguments)

        self.assertEqual(status, 0)
        self.assertEqual(replay_status, 0)
        self.assertEqual(replay["dispatchId"], result["dispatchId"])
        self.assertEqual(executor.call_count, 2)
        self.assertEqual(len(result["dispatchId"]), 16)
        self.assertEqual([item["id"] for item in result["results"]], ["pair-codex", "pair-zcode"])
        self.assertEqual([item["state"] for item in result["results"]], ["completed", "completed"])
        self.assertEqual([item["answer"] for item in result["results"]],
                         ["CODEX_SYNTHETIC_OK", "ZCODE_SYNTHETIC_OK"])
        for attempt, other_task in (("pair-codex", "Read the ZCode fixture"),
                                    ("pair-zcode", "Read the Codex fixture")):
            self.assertNotIn(other_task, superai.inspect(self.store, attempt)["prompt"])
        history = superai.history(self.store, "demo")
        self.assertEqual(len(history["runs"]), 2)
        self.assertCountEqual([item["agent"] for item in history["runs"]], ["codex", "zcode"])
        self.assertCountEqual([item["answer"] for item in history["runs"]],
                              ["CODEX_SYNTHETIC_OK", "ZCODE_SYNTHETIC_OK"])

    def test_dispatch_rolls_back_first_reservation_when_second_agent_is_unavailable(self):
        codex_workspace = self.root / "Codex checkout"
        zcode_workspace = self.root / "ZCode checkout"
        codex_workspace.mkdir()
        zcode_workspace.mkdir()
        codex = self.root / "bin/codex"
        codex.parent.mkdir()
        codex.touch()
        with patch.object(superai.shutil, "which",
                          side_effect=lambda name: str(codex) if name == "codex" else None):
            status, result = self.cli(
                "dispatch", "--project", "demo",
                "--codex-attempt", "rollback-codex", "--codex-task", "Codex request",
                "--codex-workspace", str(codex_workspace),
                "--zcode-attempt", "rollback-zcode", "--zcode-task", "ZCode request",
                "--zcode-workspace", str(zcode_workspace))

        self.assertEqual(status, 2)
        self.assertIn("zcode CLI", result["error"])
        with superai.database(self.store) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM messages").fetchone()[0], 0)

    def test_dispatch_returns_successful_agent_result_when_other_agent_stays_unknown(self):
        codex_workspace = self.root / "Codex checkout"
        zcode_workspace = self.root / "ZCode checkout"
        codex_workspace.mkdir()
        zcode_workspace.mkdir()
        codex = self.root / "bin/codex"
        codex.parent.mkdir()
        codex.touch()
        zcode = self.root / "zcode.cjs"
        zcode.write_text("// synthetic CLI entry\n", encoding="utf-8")
        node = self.root / "node"
        node.touch()
        bwrap = self.root / "bwrap"
        bwrap.touch()
        executables = {"codex": codex, "zcode": zcode, "node": node, "bwrap": bwrap}

        def finish_codex_only(path, attempt):
            record = superai.inspect(path, attempt)
            if record["context_selection"]["agent"] == "zcode":
                raise OSError("synthetic ZCode launch uncertainty")
            answer = "CODEX_SURVIVED_ZCODE_FAILURE"
            superai.finish_run(path, attempt, {
                "attempt": attempt,
                "promptHash": record["prompt_hash"],
                "state": "completed",
                "answer": answer,
                "answerHash": hashlib.sha256(answer.encode()).hexdigest(),
                "diagnostic": "synthetic Codex completion",
            })
            return superai.inspect(path, attempt)

        with patch.object(superai.sys, "platform", "linux"), \
                patch.object(superai.shutil, "which",
                              side_effect=lambda name: str(executables[name]) if name in executables else None), \
                patch.object(superai, "execute_run", side_effect=finish_codex_only) as executor:
            arguments = (
                "dispatch", "--project", "demo",
                "--codex-attempt", "survive-codex", "--codex-task", "Keep Codex result",
                "--codex-workspace", str(codex_workspace),
                "--zcode-attempt", "survive-zcode", "--zcode-task", "May remain unknown",
                "--zcode-workspace", str(zcode_workspace))
            status, result = self.cli(*arguments)
            replay_status, replay = self.cli(*arguments)

        self.assertEqual(status, 1)
        self.assertEqual(replay_status, 1)
        self.assertEqual(executor.call_count, 2)
        self.assertEqual(replay["results"][1]["state"], "unknown")
        self.assertEqual([item["state"] for item in result["results"]], ["completed", "unknown"])
        self.assertEqual(result["results"][0]["answer"], "CODEX_SURVIVED_ZCODE_FAILURE")
        self.assertIn("synthetic ZCode launch uncertainty", result["results"][1]["dispatchError"])
        history = superai.history(self.store, "demo")
        self.assertEqual(len(history["runs"]), 2)
        self.assertEqual(sum(item["role"] == "assistant" for item in history["messages"]), 1)

    def test_chat_dispatch_collects_both_tasks_and_separate_workspaces(self):
        responses = iter(("/dispatch", "Summarize module A", "Review module C",
                          "/tmp/codex checkout", "/tmp/zcode checkout", "/quit"))
        calls = []

        def record_dispatch(*arguments):
            calls.append(arguments)
            return {"dispatchId": "synthetic-pair", "results": []}

        output = io.StringIO()
        with patch("builtins.input", side_effect=lambda prompt: next(responses)), \
                patch.object(superai, "dispatch", side_effect=record_dispatch), \
                redirect_stdout(output):
            status = superai.chat(self.store, "demo")

        self.assertEqual(status, 0)
        self.assertEqual(len(calls), 1)
        arguments = calls[0]
        self.assertEqual(arguments[0:2], (self.store, "demo"))
        self.assertTrue(arguments[2].endswith("-codex"))
        self.assertTrue(arguments[5].endswith("-zcode"))
        self.assertNotEqual(arguments[2], arguments[5])
        self.assertEqual(arguments[3:5], ("Summarize module A", "/tmp/codex checkout"))
        self.assertEqual(arguments[6:8], ("Review module C", "/tmp/zcode checkout"))
        self.assertEqual(output.getvalue().count("synthetic-pair"), 1)

    def test_chat_parses_explicit_codex_and_zcode_request_then_collects_directories(self):
        codex_workspace = self.root / "Codex checkout"
        zcode_workspace = self.root / "ZCode checkout"
        codex_workspace.mkdir()
        zcode_workspace.mkdir()
        codex = self.root / "bin/codex"
        codex.parent.mkdir()
        codex.touch()
        zcode = self.root / "zcode.cjs"
        zcode.write_text("// synthetic CLI entry\n", encoding="utf-8")
        node = self.root / "node"
        node.touch()
        bwrap = self.root / "bwrap"
        bwrap.touch()
        home = self.root / "isolated home"
        executables = {"codex": codex, "zcode": zcode, "node": node, "bwrap": bwrap}
        responses = iter(("让 Codex 做接口盘点，让 ZCode 做风险复核",
                          str(codex_workspace), str(zcode_workspace), "/quit"))

        def complete_synthetically(path, attempt):
            record = superai.inspect(path, attempt)
            agent = record["context_selection"]["agent"]
            answer = f"{agent.upper()}_CHAT_OK"
            superai.finish_run(path, attempt, {
                "attempt": attempt,
                "promptHash": record["prompt_hash"],
                "state": "completed",
                "answer": answer,
                "answerHash": hashlib.sha256(answer.encode()).hexdigest(),
                "diagnostic": "synthetic chat dispatch completed",
            })
            return superai.inspect(path, attempt)

        output = io.StringIO()
        with patch("builtins.input", side_effect=lambda prompt: next(responses)), \
                patch.object(Path, "home", return_value=home), \
                patch.object(superai.sys, "platform", "linux"), \
                patch.object(superai.shutil, "which",
                             side_effect=lambda name: str(executables[name]) if name in executables else None), \
                patch.object(superai, "execute_run", side_effect=complete_synthetically), \
                redirect_stdout(output):
            status = superai.chat(self.store, "demo")

        self.assertEqual(status, 0)
        history = superai.history(self.store, "demo")
        self.assertCountEqual([item["task"] for item in history["runs"]], ["接口盘点", "风险复核"])
        self.assertCountEqual([item["agent"] for item in history["runs"]], ["codex", "zcode"])
        self.assertIn("CODEX_CHAT_OK", output.getvalue())
        self.assertIn("ZCODE_CHAT_OK", output.getvalue())


if __name__ == "__main__":
    unittest.main()
