"""Exercise explicit result collection and recoverable publication through the CLI."""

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
import result_collection
import superai


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='superai collection ')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.store = self.root / 'host.db'
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        self.output = self.root / 'portable' / 'receipt.json'
        superai.register(self.store, 'demo', self.workspace, 'personal')
        superai.note(self.store, 'demo', 'rule', '合成上下文')

        def external(command, **kwargs):
            Path(command[command.index('-o') + 1]).write_text('COLLECT_OK 中文', encoding='utf-8')
            return subprocess.CompletedProcess(command, 0)

        with patch.object(superai.shutil, 'which', return_value='codex'), \
                patch.object(superai.subprocess, 'run', side_effect=external):
            self.record = superai.run(self.store, 'demo', 'original', 'Synthetic task')

    def cli(self, *arguments):
        stream = io.StringIO()
        with redirect_stdout(stream):
            status = superai.main(['--database', str(self.store), *arguments])
        return status, json.loads(stream.getvalue())

    def request(self, *entries):
        arguments = ['collect', '--attempt', 'original', '--output', str(self.output), '--boundary', 'personal']
        for entry in entries:
            arguments.extend(['--entry', entry])
        return self.cli(*arguments)

    def test_collect_copies_only_selected_text_and_keeps_execution_as_reference(self):
        status, result = self.request('answer', 'execution', 'answer')
        self.assertEqual(status, 0)
        receipt = result['receipt']
        self.assertEqual(receipt['selection'], ['answer', 'execution'])
        self.assertEqual(receipt['attempt'], 'original')
        self.assertEqual(receipt['resultVersion'], 1)
        answer, execution = receipt['entries']
        self.assertEqual(answer['kind'], 'copy')
        self.assertEqual(answer['text'], 'COLLECT_OK 中文')
        self.assertEqual(answer['sha256'], hashlib.sha256(answer['text'].encode()).hexdigest())
        self.assertEqual(execution['kind'], 'reference')
        self.assertEqual(execution['digestScope'], 'reference-text')
        self.assertTrue(Path(execution['reference']).is_file())
        self.assertNotIn('text', execution)
        self.assertNotIn('prompt', receipt)
        self.assertEqual(json.loads(self.output.read_text(encoding='utf-8')), receipt)
        self.assertEqual(self.request('execution', 'answer'), (0, result))
        self.assertEqual(superai.inspect(self.store, 'original'), self.record)

    def test_collection_publishes_without_filesystem_hard_link_support(self):
        with patch.object(result_collection.os, 'link', side_effect=OSError('hard links unsupported')) as link:
            status, result = self.request('answer')
            self.assertEqual(status, 0)
            self.assertEqual(self.request('answer'), (0, result))
            link.assert_not_called()
        self.assertTrue(self.output.with_name(self.output.name + '.lock').is_file())

    def test_output_normalization_does_not_resolve_a_changing_destination(self):
        original_resolve = Path.resolve

        def resolve_existing_parent(path, *args, **kwargs):
            self.assertNotEqual(path, self.output)
            return original_resolve(path, *args, **kwargs)

        with patch.object(Path, 'resolve', resolve_existing_parent):
            first = self.request('answer')
            self.assertEqual(first[0], 0)
            self.assertEqual(self.request('answer'), first)
        self.assertEqual(first[1]['output'], str(self.output.parent.resolve() / self.output.name))

    def test_collector_can_resume_after_own_lock_holder_is_terminated(self):
        self.output.parent.mkdir()
        script = (
            "import sys\nfrom pathlib import Path\n"
            "from result_collection import collection_lock\n"
            "with collection_lock(Path(sys.argv[1])):\n"
            "    print('LOCKED', flush=True)\n"
            "    sys.stdin.read()\n"
        )
        holder = subprocess.Popen([sys.executable, '-c', script, str(self.output)],
                                  cwd=Path(superai.__file__).parent, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
        try:
            self.assertEqual(holder.stdout.readline().strip(), 'LOCKED')
            holder.terminate()
            holder.communicate(timeout=10)
            self.assertEqual(self.request('answer')[0], 0)
        finally:
            if holder.poll() is None:
                holder.terminate()
                holder.communicate(timeout=10)

    def test_result_manifest_is_stable_and_collect_links_the_same_version(self):
        status, manifest = self.cli('result', '--attempt', 'original')
        self.assertEqual(status, 0)
        self.assertEqual(manifest['format'], 'superai-result-v1')
        self.assertEqual(manifest['resultVersion'], 1)
        payload = {key: value for key, value in manifest.items() if key != 'manifestHash'}
        self.assertEqual(manifest['manifestHash'], hashlib.sha256(superai.encode(payload).encode()).hexdigest())
        self.assertEqual(self.cli('result', '--attempt', 'original'), (0, manifest))
        archive = self.root / 'manifest history.db'
        superai.backup_history(self.store, archive)
        self.assertEqual(result_collection.result_manifest(archive, 'original'), manifest)
        status, collected = self.request('answer')
        self.assertEqual(status, 0)
        self.assertEqual(collected['receipt']['manifestHash'], manifest['manifestHash'])
        answer = 'Conflicting second answer'
        with self.assertRaisesRegex(superai.UserError, '终态'):
            superai.finish_run(self.store, 'original', {
                'attempt': 'original', 'promptHash': self.record['prompt_hash'],
                'state': 'completed', 'answer': answer,
                'answerHash': hashlib.sha256(answer.encode()).hexdigest(), 'diagnostic': 'conflict',
            })
        self.assertEqual(self.cli('result', '--attempt', 'original'), (0, manifest))

    def test_failed_result_without_answer_lists_only_available_entries(self):
        with patch.object(superai.shutil, 'which', return_value='codex'):
            superai.prepare_run(self.store, 'demo', 'failed', 'Synthetic failed task')
        record = superai.inspect(self.store, 'failed')
        superai.finish_run(self.store, 'failed', {
            'attempt': 'failed', 'promptHash': record['prompt_hash'], 'state': 'failed',
            'answer': None, 'answerHash': hashlib.sha256(b'').hexdigest(), 'diagnostic': 'synthetic failure',
        })
        status, manifest = self.cli('result', '--attempt', 'failed')
        self.assertEqual(status, 0)
        self.assertEqual(manifest['state'], 'failed')
        self.assertEqual(manifest['selection'], ['execution', 'prompt'])
        status, error = self.cli('collect', '--attempt', 'failed', '--entry', 'answer',
                                 '--output', str(self.output), '--boundary', 'personal')
        self.assertEqual(status, 2)
        self.assertIn('条目不存在', error['error'])
        self.assertFalse(self.output.exists())
        status, result = self.cli('collect', '--attempt', 'failed', '--entry', 'prompt',
                                  '--output', str(self.output), '--boundary', 'personal')
        self.assertEqual(status, 0)
        self.assertEqual(result['receipt']['entries'][0]['text'], record['prompt'])

    def test_legacy_collection_without_manifest_hash_keeps_original_receipt_on_replay(self):
        self.assertEqual(self.request('answer')[0], 0)
        receipt = json.loads(self.output.read_text(encoding='utf-8'))
        receipt.pop('manifestHash')
        payload = {key: value for key, value in receipt.items() if key not in ('payloadHash', 'collectedAt')}
        receipt['payloadHash'] = hashlib.sha256(superai.encode(payload).encode()).hexdigest()
        self.output.write_text(superai.encode(receipt), encoding='utf-8')
        original_bytes = self.output.read_bytes()
        status, result = self.request('answer')
        self.assertEqual(status, 0)
        self.assertEqual(result['receipt'], receipt)
        self.assertEqual(self.output.read_bytes(), original_bytes)

    def test_prepublish_failure_leaves_old_receipt_and_source_intact_then_retry_succeeds(self):
        previous = self.root / 'previous.json'
        previous.write_text('previous complete collection', encoding='utf-8')
        with patch.object(result_collection.os, 'replace', side_effect=OSError('synthetic disk full')):
            status, result = self.request('answer')
        self.assertEqual(status, 2)
        self.assertIn('disk full', result['error'])
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.output.parent.glob('*.tmp')), [])
        self.assertEqual(previous.read_text(), 'previous complete collection')
        self.assertEqual(superai.inspect(self.store, 'original'), self.record)
        self.assertEqual(self.request('answer')[0], 0)

    def test_file_sync_failure_publishes_nothing_and_retry_succeeds(self):
        with patch.object(result_collection.os, 'fsync', side_effect=OSError('synthetic disk full during write')):
            status, result = self.request('answer', 'prompt')
        self.assertEqual(status, 2)
        self.assertIn('disk full', result['error'])
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.output.parent.glob('*.tmp')), [])
        self.assertEqual(superai.inspect(self.store, 'original'), self.record)
        status, result = self.request('answer', 'prompt')
        self.assertEqual(status, 0)
        entries = {entry['name']: entry for entry in result['receipt']['entries']}
        self.assertEqual(entries['prompt']['text'], self.record['prompt'])

    def test_lost_response_after_publication_retries_with_same_receipt(self):
        with patch.object(result_collection, 'sync_directory', side_effect=OSError('synthetic disconnect')):
            status, result = self.request('answer')
        self.assertEqual(status, 2)
        self.assertIn('disconnect', result['error'])
        saved = self.output.read_bytes()
        self.assertEqual(list(self.output.parent.glob('*.tmp')), [])
        status, result = self.request('answer')
        self.assertEqual(status, 0)
        self.assertEqual(result['receipt'], json.loads(saved))
        self.assertEqual(self.output.read_bytes(), saved)

    def test_existing_receipt_rejects_changed_selection_or_tampered_content(self):
        self.assertEqual(self.request('answer')[0], 0)
        saved = self.output.read_bytes()
        self.assertEqual(self.request('answer', 'prompt')[0], 2)
        self.assertEqual(self.output.read_bytes(), saved)
        receipt = json.loads(saved)
        receipt['entries'][0]['text'] = 'altered'
        self.output.write_text(json.dumps(receipt), encoding='utf-8')
        altered = self.output.read_bytes()
        self.assertEqual(self.request('answer')[0], 2)
        self.assertEqual(self.output.read_bytes(), altered)

    def test_unknown_execution_and_boundary_mismatch_publish_nothing(self):
        with patch.object(superai.shutil, 'which', return_value='codex'):
            superai.prepare_run(self.store, 'demo', 'pending', 'Unfinished synthetic task')
        status, result = self.cli('collect', '--attempt', 'pending', '--output', str(self.output),
                                  '--boundary', 'personal', '--entry', 'answer')
        self.assertEqual(status, 2)
        self.assertIn('终态', result['error'])
        status, result = self.cli('collect', '--attempt', 'original', '--output', str(self.output),
                                  '--boundary', 'company', '--entry', 'answer')
        self.assertEqual(status, 2)
        self.assertIn('归属', result['error'])
        self.assertFalse(self.output.exists())

    def test_two_cli_processes_collect_same_result_with_one_stable_receipt(self):
        command = [sys.executable, str(Path(superai.__file__)), '--database', str(self.store),
                   'collect', '--attempt', 'original', '--output', str(self.output),
                   '--boundary', 'personal', '--entry', 'answer']
        callers = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
                   for _ in range(2)]
        responses = []
        for caller in callers:
            stdout, stderr = caller.communicate(timeout=15)
            self.assertEqual(caller.returncode, 0, stdout + stderr)
            responses.append(json.loads(stdout))
        self.assertEqual(responses[0], responses[1])
        self.assertEqual(json.loads(self.output.read_text(encoding='utf-8')), responses[0]['receipt'])
        self.assertEqual(list(self.output.parent.glob('*.tmp')), [])


if __name__ == '__main__':
    unittest.main()
