"""Exercise coordinator turns, managed tasks and the MCP boundary."""
import json
from pathlib import Path
import subprocess
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import mcp_server
import superai
from superai_store import database, UserError
import task_board
import workstation
from superai_ui import rich_values


class WorkstationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='superai workstation ')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / 'personal.db'
        self.workspace = self.root / 'source'
        self.workspace.mkdir()
        superai.register(self.path, 'demo', self.workspace, 'personal')
        schedule = patch.object(workstation, '_schedule')
        schedule.start()
        self.addCleanup(schedule.stop)

    def send(self, identifier='request-1', text='Inspect the synthetic file'):
        with patch.object(workstation, '_schedule'):
            return workstation.send_message(self.path, identifier, text, 'demo')

    def test_discussion_returns_reply_without_creating_a_task(self):
        self.send(text='先讨论一下方案')
        with patch.object(workstation, '_get_plan', return_value={'reply': '**可以先讨论。**', 'tasks': []}):
            workstation._plan(self.path, 'request-1')
        state = workstation.state(self.path)
        self.assertEqual(state['turns'][0]['state'], 'ready')
        self.assertEqual(state['turns'][0]['reply'], '**可以先讨论。**')
        self.assertEqual(state['turns'][0]['tasks'], [])
        self.assertEqual(workstation.managed_tasks(self.path)['tasks'], [])

    def test_request_replay_reuses_tasks_and_changed_content_conflicts(self):
        self.send()
        plan = {'reply': '交给 Codex 检查。', 'tasks': [
            {'project': 'demo', 'agent': 'codex', 'title': '检查文件', 'request': 'Read TARGET.txt'}]}
        with patch.object(workstation, '_get_plan', return_value=plan), patch.object(task_board, 'dispatch') as dispatch:
            workstation._plan(self.path, 'request-1')
            workstation._plan(self.path, 'request-1')
            dispatch.assert_called_once()
        before = workstation.managed_tasks(self.path)
        with patch.object(workstation, '_schedule') as schedule:
            replay = workstation.send_message(self.path, 'request-1', 'Inspect the synthetic file', 'demo')
            schedule.assert_not_called()
        self.assertEqual(replay['state'], 'ready')
        self.assertEqual(workstation.managed_tasks(self.path), before)
        with self.assertRaisesRegex(UserError, '已绑定'):
            workstation.send_message(self.path, 'request-1', 'Changed task', 'demo')

    def test_real_dispatch_entry_returns_linked_structured_receipt(self):
        with database(self.path) as db:
            db.execute("INSERT INTO sessions VALUES('native-import','demo')")
        self.assertEqual(workstation.managed_tasks(self.path)['tasks'], [])
        self.send()
        plan = {'reply': '安排一次检查。', 'tasks': [
            {'project': 'demo', 'agent': 'codex', 'title': '合成检查', 'request': 'Read TARGET.txt'}]}

        def external(command, **kwargs):
            Path(command[command.index('-o') + 1]).write_text('VERIFIED', encoding='utf-8')
            return subprocess.CompletedProcess(command, 0)

        with patch.object(workstation, '_get_plan', return_value=plan), \
                patch.object(superai.shutil, 'which', return_value='codex'), \
                patch.object(superai.subprocess, 'run', side_effect=external):
            workstation._plan(self.path, 'request-1')
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                task = workstation.managed_tasks(self.path)['tasks'][0]
                if task['receipt'] and task['receipt']['collection']:
                    break
                time.sleep(.02)
        self.assertEqual(task['status'], 'completed')
        self.assertEqual(task['agent'], 'codex')
        self.assertEqual(task['receipt']['answer'], 'VERIFIED')
        self.assertEqual(task['receipt']['sessionId'], task['sessionId'])
        self.assertEqual(task['receipt']['project'], 'demo')
        self.assertEqual(task['turnId'], 'request-1')
        self.assertEqual(workstation.state(self.path)['turns'][0]['tasks'][0]['sessionId'], task['sessionId'])
        self.assertEqual(len(task_board.list_sessions(self.path)['sessions']), 2)
        next_turn = self.send('follow-up', 'What did the previous task return?')
        context = workstation._planning_input(self.path, next_turn)
        self.assertEqual(context['tasks'][0]['receipt']['answer'], 'VERIFIED')
        self.assertEqual(context['successfulAgentUsage']['demo/codex'], 1)

    def test_one_unavailable_agent_keeps_the_other_agents_receipt(self):
        self.send()
        plan = {'reply': '分别派单。', 'tasks': [
            {'project': 'demo', 'agent': 'codex', 'title': 'Available', 'request': 'Return VERIFIED'},
            {'project': 'demo', 'agent': 'zcode', 'title': 'Unavailable', 'request': 'Inspect context'}]}

        def external(command, **kwargs):
            Path(command[command.index('-o') + 1]).write_text('VERIFIED', encoding='utf-8')
            return subprocess.CompletedProcess(command, 0)

        with patch.object(workstation, '_get_plan', return_value=plan), \
                patch.object(superai.shutil, 'which', side_effect=lambda name: 'codex' if name == 'codex' else None), \
                patch.object(superai.subprocess, 'run', side_effect=external):
            workstation._plan(self.path, 'request-1')
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                tasks = {task['agent']: task for task in workstation.managed_tasks(self.path)['tasks']}
                receipt = tasks['codex']['receipt']
                if receipt and receipt['collection'] and tasks['zcode']['status'] == 'blocked':
                    break
                time.sleep(.02)
        self.assertEqual(tasks['codex']['receipt']['answer'], 'VERIFIED')
        self.assertEqual(tasks['zcode']['status'], 'blocked')
        self.assertEqual(len(workstation.state(self.path)['turns'][0]['tasks']), 2)

    def test_v9_migration_failure_rolls_back_and_preserves_existing_tasks(self):
        current = task_board.create_session(self.path, 'demo', 'Existing task', 'Original request')
        with database(self.path) as db:
            db.execute('DROP TABLE workstation_tasks')
            db.execute('DROP TABLE workstation_turns')
            db.execute('PRAGMA user_version=9')
        connect = sqlite3.connect

        class FailingConnection(sqlite3.Connection):
            def execute(self, sql, parameters=()):
                if sql.startswith('CREATE TABLE workstation_tasks'):
                    raise sqlite3.OperationalError('synthetic disk full')
                return super().execute(sql, parameters)

        with patch.object(sqlite3, 'connect', side_effect=lambda *args, **kwargs: connect(
                *args, **kwargs, factory=FailingConnection)):
            with self.assertRaises(sqlite3.OperationalError):
                workstation.state(self.path)
        db = connect(self.path)
        try:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 9)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='workstation_turns'").fetchone())
        finally:
            db.close()
        self.assertEqual(workstation.state(self.path)['turns'], [])
        self.assertEqual(task_board.get_session(self.path, current['id'])['request'], 'Original request')

    def test_model_plan_validation_rejects_unknown_projects_before_dispatch(self):
        turn = self.send()
        invalid = {'reply': '安排了任务', 'tasks': [
            {'project': 'unregistered', 'agent': 'codex', 'title': 'Invalid', 'request': 'Read'}]}
        with patch.object(superai, 'run', return_value={'state': 'completed', 'answer': json.dumps(invalid)}):
            with self.assertRaisesRegex(UserError, '未登记'):
                workstation._get_plan(self.path, turn)
        self.assertEqual(workstation.managed_tasks(self.path)['tasks'], [])

    def test_planner_output_schema_is_frozen_and_passed_to_codex(self):
        plan = {'reply': '讨论方案。', 'tasks': []}
        commands = []

        def external(command, **kwargs):
            commands.append(command)
            schema = Path(command[command.index('--output-schema') + 1])
            self.assertEqual(json.loads(schema.read_text()), workstation.PLAN_SCHEMA)
            Path(command[command.index('-o') + 1]).write_text(json.dumps(plan), encoding='utf-8')
            return subprocess.CompletedProcess(command, 0)

        with patch.object(superai.shutil, 'which', return_value='codex'), \
                patch.object(superai.subprocess, 'run', side_effect=external):
            result = superai.run(self.path, 'demo', 'schema-plan', 'Plan the next step',
                                 response_schema=workstation.PLAN_SCHEMA)
        self.assertEqual(result['state'], 'completed')
        self.assertEqual(result['context_selection']['executionPolicy']['responseSchema'], workstation.PLAN_SCHEMA)
        self.assertIn('--output-schema', commands[0])

    def test_planner_uses_prior_superai_turns_and_successful_agent_statistics(self):
        self.send(text='以后检查优先使用 Codex')
        with patch.object(workstation, '_get_plan', return_value={'reply': '已记录。', 'tasks': []}):
            workstation._plan(self.path, 'request-1')
        current = self.send('request-2', '现在检查一下')
        prompt = workstation._planning_input(self.path, current)
        self.assertEqual(prompt['previousTurns'][0]['request'], '以后检查优先使用 Codex')
        self.assertEqual(prompt['selectedProject'], 'demo')
        self.assertIn('successfulAgentUsage', prompt)

    def test_mcp_uses_the_same_workstation_and_managed_task_records(self):
        with patch.object(workstation, '_schedule'):
            turn = mcp_server.call('workstation_message', {'requestId':'mcp-1','text':'讨论方案','project':'demo'}, self.path)
        self.assertEqual(turn['id'], 'mcp-1')
        self.assertEqual(mcp_server.call('workstation', {}, self.path)['turns'][0]['request'], '讨论方案')
        self.assertEqual(mcp_server.call('managed_tasks', {}, self.path), {'tasks': []})
        self.assertEqual(mcp_server.WORKSTATION_SCHEMAS['workstation_message']['required'], ['requestId','text'])

    def test_markdown_renders_tables_code_and_links_without_executable_html(self):
        text = '# Heading\n\n**bold**\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```python\nprint(1)\n```\n\n[web](https://example.com)\n\n<script>alert(1)</script>\n\n[x](javascript:alert(1))'
        result = rich_values({'reply': text})['replyHtml']
        self.assertIn('<h1>', result)
        self.assertIn('<strong>bold</strong>', result)
        self.assertIn('<table>', result)
        self.assertIn('language-python', result)
        self.assertIn('href="https://example.com"', result)
        self.assertNotIn('<script>', result)
        self.assertNotIn('href="javascript:', result)


if __name__ == '__main__':
    unittest.main()
