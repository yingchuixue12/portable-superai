"""Source-backed project briefs, explicit goals and missing-resource reporting."""

from contextlib import redirect_stdout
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


class ProjectBriefTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='superai brief ')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        self.database = self.root / 'context.db'
        superai.register(self.database, 'demo', self.workspace, 'personal')
        self.source = self.root / 'session.jsonl'
        rows = [{'type': 'session_meta', 'payload': {'id': 'brief-session'}},
                {'type': 'event_msg', 'timestamp': '2026-12-21T00:00:00Z',
                 'payload': {'type': 'user_message', 'message': '当前目标是先完成最小闭环'}},
                {'type': 'event_msg', 'timestamp': '2026-12-21T00:00:01Z',
                 'payload': {'type': 'agent_message', 'message': '先实现可验证入口'}}]
        self.source.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
        superai.import_codex(self.database, 'demo', [self.source])
        self.goal = superai.history(self.database, 'demo')['messages'][0]['id']

    def call(self, *extra, database=None, project='demo'):
        output = io.StringIO()
        with redirect_stdout(output):
            code = superai.main(['--database', str(database or self.database), 'brief', '--project', project, *extra])
        return code, json.loads(output.getvalue())

    def test_explicit_goal_history_and_sources_reopen_without_model_call(self):
        with patch.object(superai.subprocess, 'run') as model:
            code, result = self.call('--goal-message', str(self.goal))
        self.assertEqual(code, 0)
        model.assert_not_called()
        self.assertEqual(result['currentGoal']['text'], '当前目标是先完成最小闭环')
        self.assertEqual(result['currentGoal']['source_file'], str(self.source))
        self.assertEqual(result['currentGoal']['source_line'], 2)
        self.assertEqual(result['sessions'], ['brief-session'])
        self.assertEqual(result['messageCount'], 2)
        self.assertEqual(result['missingResources'], [])
        self.assertEqual(result['pendingChecks'], [])
        process = subprocess.run([sys.executable, str(Path(superai.__file__)), '--database', str(self.database),
                                  'brief', '--project', 'demo', '--goal-message', str(self.goal)],
                                 capture_output=True, encoding='utf-8', check=True)
        self.assertEqual(json.loads(process.stdout), result)

    def test_unspecified_goal_keeps_latest_request_and_requires_confirmation(self):
        code, result = self.call()
        self.assertEqual(code, 0)
        self.assertIsNone(result['currentGoal'])
        self.assertEqual(result['latestRequest']['id'], self.goal)
        self.assertEqual(result['pendingChecks'][0]['kind'], 'goal')

    def test_wrong_project_assistant_and_revoked_goal_rejected(self):
        superai.register(self.database, 'other', self.workspace, 'personal')
        superai.note(self.database, 'other', 'goal', '其他项目要求')
        other_id = superai.history(self.database, 'other')['messages'][0]['id']
        assistant = superai.history(self.database, 'demo')['messages'][1]['id']
        for message_id in (other_id, assistant):
            self.assertEqual(self.call('--goal-message', str(message_id))[0], 2)
        superai.revoke(self.database, 'demo', self.goal, '合成撤回')
        self.assertEqual(self.call('--goal-message', str(self.goal))[0], 2)
        result = self.call()[1]
        self.assertIsNone(result['latestRequest'])
        self.assertTrue(result['recentMessages'][0]['revocation'])

    def test_unknown_execution_and_missing_source_survive_backup_query(self):
        with patch.object(superai.shutil, 'which', return_value='codex'):
            superai.prepare_run(self.database, 'demo', 'pending', 'Synthetic pending task')
        self.source.unlink()
        archive = self.root / 'history.db'
        superai.backup_history(self.database, archive)
        code, result = self.call('--goal-message', str(self.goal), database=archive)
        self.assertEqual(code, 0)
        self.assertTrue(any(item.get('attempt') == 'pending' for item in result['pendingChecks']))
        missing = {item['kind']: item for item in result['missingResources']}
        self.assertEqual(missing['import-source']['path'], str(self.source))
        self.assertIn(self.goal, missing['import-source']['messageIds'])
        self.assertEqual(missing['execution-directory']['attempt'], 'pending')
        self.assertEqual(result['currentGoal']['text'], '当前目标是先完成最小闭环')

    def test_history_only_reports_unrestored_workspace(self):
        superai.register(self.database, 'archive', None, 'personal', history_only=True)
        code, result = self.call(project='archive')
        self.assertEqual(code, 0)
        self.assertEqual(result['missingResources'][0]['kind'], 'workspace')
        self.assertEqual(result['project']['mode'], 'history-only')
        self.assertEqual(result['recentMessages'], [])


if __name__ == '__main__':
    unittest.main()
