"""Verify source-independent handoff and observable dependency failures with synthetic Git repos."""

from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import handoff
import superai


class HandoffTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='superai handoff ')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / 'source with spaces'
        self.workspace.mkdir()
        self.git('init', '-b', 'main')
        self.git('config', 'core.autocrlf', 'false')
        (self.workspace / '.superai-project-id').write_bytes(b'demo\n')
        (self.workspace / 'values.txt').write_bytes(b'COUNT=21\n')
        self.git('add', '.')
        self.commit('Synthetic input')
        self.commit_id = self.git('rev-parse', 'HEAD')
        self.store = self.root / 'source.db'
        superai.register(self.store, 'demo', self.workspace, 'personal')
        with patch.object(superai.shutil, 'which', return_value='codex'):
            superai.prepare_run(self.store, 'demo', 'A', 'Read synthetic file',
                                         intent={'taskId': 'task', 'stepId': 'first', 'planVersion': 'plan1'})
        record = superai.inspect(self.store, 'A')
        answer = '下一步使用 COUNT=21'
        superai.finish_run(self.store, 'A', {
            'attempt': 'A', 'promptHash': record['prompt_hash'], 'state': 'completed',
            'answer': answer, 'answerHash': hashlib.sha256(answer.encode()).hexdigest(),
            'diagnostic': 'synthetic completion',
        })
        self.collection = self.root / 'collected.json'
        superai.collect(self.store, 'A', self.collection, ['answer', 'execution'], 'personal')
        self.package = self.root / 'portable' / 'handoff.json'

    def git(self, *arguments, workspace=None):
        result = subprocess.run(['git', '-C', str(workspace or self.workspace), *arguments],
                                check=True, capture_output=True, encoding='utf-8')
        return result.stdout.strip()

    def commit(self, message, workspace=None):
        return self.git('-c', 'user.name=Synthetic', '-c', 'user.email=synthetic@example.invalid',
                        'commit', '-am', message, workspace=workspace)

    def cli(self, *arguments, database=None):
        output = io.StringIO()
        with redirect_stdout(output):
            code = superai.main(['--database', str(database or self.store), *arguments])
        return code, json.loads(output.getvalue())

    def export(self, *extra):
        return self.cli('handoff-export', '--attempt', 'A', '--collection', str(self.collection),
                        '--output', str(self.package), '--boundary', 'personal', '--commit', self.commit_id,
                        '--target-ref', 'refs/heads/main', '--next-step', 'B', '--file', 'values.txt',
                        '--required-entry', 'answer', *extra)

    def assess(self, workspace=None, plan='plan1', step='B'):
        unused_database = self.root / 'absent.db'
        result = self.cli('handoff-assess', '--handoff', str(self.package),
                          '--workspace', str(workspace or self.workspace), '--plan-version', plan,
                          '--step-id', step, database=unused_database)
        self.assertFalse(unused_database.exists())
        return result

    def clone(self):
        receiver = self.root / 'receiver with spaces'
        subprocess.run(['git', '-c', 'core.autocrlf=false', 'clone', '--branch', 'main',
                        str(self.workspace), str(receiver)], check=True, capture_output=True)
        self.git('config', 'core.autocrlf', 'false', workspace=receiver)
        return receiver

    def test_export_replay_and_independent_receiver_without_source(self):
        status, exported = self.export()
        self.assertEqual(status, 0, exported)
        self.assertEqual(self.export(), (status, exported))
        package = exported['receipt']
        self.assertEqual([entry['name'] for entry in package['entries']], ['answer'])
        self.assertEqual(package['delivery']['externalStatus'], 'unknown')
        self.assertEqual(package['planVersion'], 'plan1')
        serialized = self.package.read_text(encoding='utf-8')
        self.assertNotIn(str(self.store), serialized)
        self.assertNotIn(str(self.workspace), serialized)
        receiver = self.clone()
        self.store.unlink()
        self.collection.unlink()
        (self.workspace / 'values.txt').unlink()
        status, result = self.assess(receiver)
        self.assertEqual(status, 0, result)
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['upstreamAttempt'], 'A')
        self.assertEqual(result['entries'][0]['text'], '下一步使用 COUNT=21')
        self.assertEqual(result['handoffHash'], package['payloadHash'])

    def test_run_rechecks_assessment_and_collects_downstream_result(self):
        self.assertEqual(self.export()[0], 0)
        receiver = self.clone()
        target = self.root / 'receiver.db'
        superai.register(target, 'demo', receiver, 'personal')
        assessment = self.assess(receiver)[1]

        def run(check):
            return self.cli('handoff-run', '--handoff', str(self.package), '--workspace', str(receiver),
                            '--plan-version', 'plan1', '--step-id', 'B', '--attempt', 'B',
                            '--assessment-hash', check['assessmentHash'], '--task', 'Apply the prior result',
                            database=target)

        (receiver / 'values.txt').write_bytes(b'COUNT=0\n')
        self.assertEqual(run(assessment)[0], 1)
        self.assertEqual(superai.history(target, 'demo')['runs'], [])
        (receiver / 'values.txt').write_bytes(b'COUNT=21\n')
        self.git('-c', 'user.name=Synthetic', '-c', 'user.email=synthetic@example.invalid',
                 'commit', '--allow-empty', '-m', 'Changed HEAD', workspace=receiver)
        self.assertIn('交接证据已变化，请重新评估', run(assessment)[1]['missing'])
        current = self.assess(receiver)[1]

        def external(command, **kwargs):
            self.assertIn('下一步使用 COUNT=21', superai.inspect(target, 'B')['prompt'])
            Path(command[command.index('-o') + 1]).write_text('DOWNSTREAM_OK', encoding='utf-8')
            return subprocess.CompletedProcess(command, 0)

        real_run = subprocess.run

        def route(command, **kwargs):
            if command[0] == 'git':
                return real_run(command, **kwargs)
            if '--version' in command:
                return subprocess.CompletedProcess(command, 0, stdout='codex synthetic')
            return external(command, **kwargs)

        with patch.object(superai.shutil, 'which', return_value='codex'), \
                patch.object(superai.subprocess, 'run', side_effect=route):
            status, result = run(current)
            self.assertEqual(status, 0, result)
            self.assertEqual(run(current), (0, result))
        self.assertEqual(result['context_selection']['intent']['assessmentHash'], current['assessmentHash'])
        receipt = superai.collect(target, 'B', self.root / 'B.json', ['answer'], 'personal')['receipt']
        self.assertEqual(receipt['entries'][0]['text'], 'DOWNSTREAM_OK')

    def test_required_text_is_independent_of_collected_copies(self):
        self.assertEqual(self.export('--required-entry', 'prompt')[0], 0)
        status, result = self.assess()
        self.assertEqual(status, 1)
        self.assertIn('缺少已收取的必需文本，prompt', result['missing'])
        self.assertNotIn('prompt', [entry['name'] for entry in result['entries']])

    def test_changed_plan_step_dirty_checkout_and_wrong_branch_block(self):
        self.assertEqual(self.export()[0], 0)
        self.assertIn('计划版本与交接不符', self.assess(plan='plan2')[1]['missing'])
        self.assertIn('下游步骤与交接不符', self.assess(step='C')[1]['missing'])
        (self.workspace / 'untracked.txt').write_bytes(b'local work')
        self.assertIn('工作区存在本地改动', self.assess()[1]['missing'])
        (self.workspace / 'untracked.txt').unlink()
        self.git('checkout', '-b', 'other')
        self.assertIn('当前检出分支与目标分支不符', self.assess()[1]['missing'])

    def test_committed_regression_and_wrong_identity_block(self):
        self.assertEqual(self.export()[0], 0)
        receiver = self.clone()
        (receiver / 'values.txt').write_bytes(b'COUNT=0\n')
        self.commit('Synthetic regression', workspace=receiver)
        status, result = self.assess(receiver)
        self.assertEqual(status, 1)
        self.assertIn('提交中的必需文件已改变，values.txt', result['missing'])
        (receiver / '.superai-project-id').write_bytes(b'wrong-project\n')
        self.commit('Wrong project marker', workspace=receiver)
        self.assertIn('项目标记与交接项目不符', self.assess(receiver)[1]['missing'])

    def test_skipped_worktree_file_and_sparse_absence_are_detected(self):
        self.assertEqual(self.export()[0], 0)
        self.git('update-index', '--skip-worktree', 'values.txt')
        (self.workspace / 'values.txt').write_bytes(b'COUNT=0\n')
        self.assertIn('工作文件字节与依赖不符，values.txt', self.assess()[1]['missing'])
        (self.workspace / 'values.txt').unlink()
        self.assertIn('工作区缺少范围内普通文件，values.txt', self.assess()[1]['missing'])

    def test_export_rejects_collection_tamper_changed_selection_and_scope(self):
        original = self.collection.read_bytes()
        receipt = json.loads(original)
        receipt['entries'][0]['text'] = 'altered'
        self.collection.write_text(json.dumps(receipt), encoding='utf-8')
        status, result = self.export()
        self.assertEqual(status, 2)
        self.assertIn('收取回执与来源结果不符', result['error'])
        self.assertFalse(self.package.exists())
        self.collection.write_bytes(original)
        self.assertEqual(self.export()[0], 0)
        saved = self.package.read_bytes()
        self.assertEqual(self.export('--required-entry', 'prompt')[0], 2)
        self.assertEqual(self.package.read_bytes(), saved)

    def test_malformed_handoff_and_text_hash_are_rejected(self):
        self.assertEqual(self.export()[0], 0)
        original = json.loads(self.package.read_bytes())
        for malformed in ([], {'format': 'superai-handoff-v1'}, {**original, 'entries': 'invalid'}):
            self.package.write_text(json.dumps(malformed), encoding='utf-8')
            self.assertEqual(self.assess()[0], 2)
        original['entries'][0]['text'] = 'changed'
        payload = {key: value for key, value in original.items() if key not in ('payloadHash', 'collectedAt')}
        original['payloadHash'] = handoff.digest(payload)
        self.package.write_text(json.dumps(original), encoding='utf-8')
        self.assertEqual(self.assess()[0], 2)

    def test_unsafe_paths_and_non_root_workspace_are_rejected(self):
        for name in ('../outside', '/absolute', 'C:/file', 'a\\b', './file', 'a//b', 'a/../b', 'a\nfile'):
            with self.subTest(name=name):
                with self.assertRaises(superai.UserError):
                    handoff.relative_file(name)
        self.assertEqual(self.export()[0], 0)
        subdirectory = self.workspace / 'child'
        subdirectory.mkdir()
        status, result = self.assess(subdirectory)
        self.assertEqual(status, 1)
        self.assertIn('请指定 Git 工作区根目录', result['missing'])

    def test_git_environment_does_not_redirect_assessment(self):
        self.assertEqual(self.export()[0], 0)
        with patch.dict(os.environ, {'GIT_DIR': str(self.root / 'wrong.git'),
                                    'GIT_WORK_TREE': str(self.root), 'GIT_INDEX_FILE': 'missing-index'}):
            self.assertEqual(self.assess()[0], 0)


if __name__ == '__main__':
    unittest.main()
