"""Explicit project mapping, source identity, partial retry and boundary acceptance."""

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


class ImportMapTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='superai import map ')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.database = self.root / 'context.db'
        self.mapping = self.root / 'mapping.json'
        (self.root / 'alpha').mkdir()
        (self.root / 'beta').mkdir()
        self.source('one.jsonl', 'one', ['合成项目一的约定'])
        self.source('two.jsonl', 'two', ['合成项目二的约定'])
        self.document = {'format': 'superai-import-map-v1', 'boundary': 'personal', 'projects': [
            {'project': 'alpha', 'workspace': './alpha', 'sessions': [
                {'sessionId': 'one', 'files': ['./one.jsonl']}]},
            {'project': 'beta', 'workspace': './beta', 'sessions': [
                {'sessionId': 'two', 'files': ['./two.jsonl']}]}]}

    def source(self, name, session, texts):
        rows = [{'type': 'session_meta', 'payload': {'id': session}}]
        rows.extend({'type': 'event_msg', 'timestamp': f'2026-12-21T00:00:{index:02d}Z',
                     'payload': {'type': 'user_message', 'message': text}} for index, text in enumerate(texts))
        (self.root / name).write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows),
                                      encoding='utf-8')

    def call(self):
        self.mapping.write_text(json.dumps(self.document), encoding='utf-8')
        output = io.StringIO()
        with redirect_stdout(output):
            code = superai.main(['--database', str(self.database), 'import-map', '--mapping', str(self.mapping)])
        return code, json.loads(output.getvalue())

    def test_mult_project_import_sources_and_replay_through_new_cli_process(self):
        code, result = self.call()
        self.assertEqual(code, 0, result)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['boundary'], 'personal')
        self.assertEqual(len(result['mappingHash']), 64)
        self.assertIn('attachment binaries', result['scope']['retainedAtSource'])
        for project, expected in [('alpha', '合成项目一的约定'), ('beta', '合成项目二的约定')]:
            message, = superai.history(self.database, project)['messages']
            self.assertEqual(message['text'], expected)
            self.assertEqual(Path(message['source_file']).parent, self.root)
        process = subprocess.run([sys.executable, str(Path(superai.__file__)), '--database', str(self.database),
                                  'import-map', '--mapping', str(self.mapping)],
                                 capture_output=True, encoding='utf-8', check=True, cwd=self.root)
        replay = json.loads(process.stdout)
        self.assertEqual(replay['mappingHash'], result['mappingHash'])
        self.assertTrue(all(item['sessions'][0]['status'] == 'existing' for item in replay['results']))

    def test_partial_failure_retries_only_missing_source(self):
        (self.root / 'two.jsonl').write_text('{broken}\n', encoding='utf-8')
        code, result = self.call()
        self.assertEqual(code, 1)
        self.assertEqual(result['results'][0]['sessions'][0]['status'], 'imported')
        self.assertEqual(result['results'][1]['sessions'][0]['status'], 'failed')
        self.assertEqual(superai.history(self.database, 'beta')['messages'], [])
        self.source('two.jsonl', 'two', ['修复后继续'])
        code, result = self.call()
        self.assertEqual(code, 0)
        self.assertEqual(result['results'][0]['sessions'][0]['status'], 'existing')
        self.assertEqual(result['results'][1]['sessions'][0]['imported'], 1)

    def test_session_identity_mismatch_never_imports_wrong_history(self):
        self.document['projects'][0]['sessions'][0]['sessionId'] = 'wrong'
        code, result = self.call()
        self.assertEqual(code, 1)
        self.assertIn('ID', result['results'][0]['sessions'][0]['error'])
        self.assertEqual(superai.history(self.database, 'alpha')['messages'], [])
        self.assertEqual(len(superai.history(self.database, 'beta')['messages']), 1)

    def test_malformed_and_duplicate_mappings_fail_before_registration(self):
        invalids = [[], {}, {**self.document, 'projects': []},
                    {**self.document, 'projects': [self.document['projects'][0]] * 2},
                    {**self.document, 'projects': [{'project': 'alpha', 'workspace': './alpha',
                      'sessions': [{'sessionId': 'one', 'files': []}]}]}]
        for document in invalids:
            with self.subTest(document=document):
                self.document = document
                self.assertEqual(self.call()[0], 2)
                self.assertFalse(self.database.exists())

    def test_cross_boundary_mapping_rejected_before_source_read(self):
        superai.register(self.database, 'known', self.root / 'alpha', 'company')
        with patch.object(superai, 'read_session') as reader:
            code, result = self.call()
        self.assertEqual(code, 2)
        self.assertIn('归属', result['error'])
        reader.assert_not_called()
        self.assertEqual([project['id'] for project in superai.projects(self.database)['projects']], ['known'])

    def test_mixed_boundary_rejected_before_creating_database(self):
        self.document['projects'][1]['boundary'] = 'company'
        self.assertEqual(self.call()[0], 2)
        self.assertFalse(self.database.exists())

    def test_history_only_empty_session_and_tool_output_scope(self):
        self.source('empty.jsonl', 'empty', [])
        with (self.root / 'empty.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'type': 'response_item', 'payload': {
                'type': 'function_call_output', 'output': 'SYNTHETIC_TOOL_ONLY'}}) + '\n')
        self.document['projects'] = [{'project': 'archive', 'historyOnly': True,
                                      'sessions': [{'sessionId': 'empty', 'files': ['empty.jsonl']}]}]
        code, result = self.call()
        self.assertEqual(code, 0, result)
        self.assertEqual(result['results'][0]['sessions'][0]['status'], 'empty')
        self.assertEqual(superai.projects(self.database)['projects'][0]['mode'], 'history-only')
        self.assertEqual(superai.history(self.database, 'archive')['messages'], [])
        self.assertEqual(self.call()[0], 0)

    def test_project_registration_conflict_preserves_existing_and_continues(self):
        superai.register(self.database, 'alpha', self.root / 'beta', 'personal')
        code, result = self.call()
        self.assertEqual(code, 1)
        self.assertEqual(result['results'][0]['status'], 'failed')
        self.assertEqual(result['results'][1]['status'], 'completed')
        self.assertEqual(superai.history(self.database, 'alpha')['messages'], [])


if __name__ == '__main__':
    unittest.main()
