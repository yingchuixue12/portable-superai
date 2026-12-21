"""Publish selected immutable result copies and references with one collection receipt."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

from superai_store import UserError, database, encode, inspect, now, project_record, sync_directory


def result_manifest(path, attempt):
    record = inspect(path, attempt)
    with database(path, allow_archive=True) as db:
        project = project_record(db, record['project'])
    if record['state'] not in ('completed', 'failed'):
        raise UserError('执行尚未发布终态结果，请核对原尝试')
    if hashlib.sha256(record['prompt'].encode()).hexdigest() != record['prompt_hash']:
        raise UserError('来源提示词摘要不匹配')
    if record['state'] == 'completed' and not record['answer']:
        raise UserError('完成结果缺少回答')
    selected = ['prompt', 'execution']
    if record['answer'] is not None:
        selected.append('answer')
    selected.sort()
    entries = []
    for name in selected:
        if name == 'execution':
            reference = str(Path(record['output_dir']) / 'execution.json')
            entries.append({'name': name, 'kind': 'reference', 'reference': reference,
                            'sha256': hashlib.sha256(reference.encode()).hexdigest(),
                            'digestScope': 'reference-text'})
        else:
            content = record[name]
            if not isinstance(content, str):
                raise UserError(f'来源缺少可收取的 {name} 文本')
            entries.append({'name': name, 'kind': 'copy', 'text': content,
                            'sha256': hashlib.sha256(content.encode()).hexdigest(),
                            'digestScope': 'utf8-content'})
    payload = {'format': 'superai-result-v1', 'project': record['project'], 'boundary': project['boundary'],
            'attempt': attempt,
            'resultVersion': 1, 'state': record['state'], 'promptHash': record['prompt_hash'],
            'selection': selected, 'entries': entries}
    intent = (record.get('context_selection') or {}).get('intent')
    if intent is not None:
        payload['intent'] = intent
    payload['manifestHash'] = hashlib.sha256(encode(payload).encode()).hexdigest()
    return payload


def collection_payload(path, attempt, selection, boundary):
    manifest = result_manifest(path, attempt)
    if manifest['boundary'] != boundary:
        raise UserError('收取归属与来源项目不符')
    selected = sorted(set(selection))
    entries = {entry['name']: entry for entry in manifest['entries']}
    if not selected or set(selected) - entries.keys():
        raise UserError('收取条目不存在于已发布结果，请查询 result')
    return {**manifest, 'format': 'superai-collection-v1',
            'sourceDatabase': str(Path(path).expanduser().resolve()), 'selection': selected,
            'entries': [entries[name] for name in selected]}


@contextmanager
def collection_lock(output):
    """Keep one stable lock inode so independent collectors serialize publication."""
    lock_path = output.with_name(output.name + '.lock')
    descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(descriptor, 'r+b') as stream:
        if os.name == 'posix':
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        else:
            import msvcrt
            if stream.seek(0, os.SEEK_END) == 0:
                stream.write(b'0')
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            if os.name == 'posix':
                fcntl.flock(stream, fcntl.LOCK_UN)
            else:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def collect(path, attempt, output, selection, boundary):
    payload = collection_payload(path, attempt, selection, boundary)
    return publish_record(payload, output, path)


def publish_record(payload, output, protected_path):
    """Publish an immutable JSON receipt, returning the original receipt on retry."""
    output = Path(output).expanduser()
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Resolve the existing parent so Windows uses the same spelling before and after publication.
    output = output.parent.resolve() / output.name
    if output == Path(protected_path).expanduser().resolve():
        raise UserError('收取目标必须与来源资料库分开')
    expected = hashlib.sha256(encode(payload).encode()).hexdigest()
    receipt = {**payload, 'payloadHash': expected, 'collectedAt': now()}
    temporary = output.with_name(output.name + '.' + uuid4().hex + '.tmp')
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            stream.write(encode(receipt))
            stream.flush()
            os.fsync(stream.fileno())
        with collection_lock(output):
            if output.exists():
                try:
                    existing = json.loads(output.read_text(encoding='utf-8'))
                except (json.JSONDecodeError, UnicodeError):
                    raise UserError('收取目标内容无法核对，请保留原件') from None
                if not isinstance(existing, dict):
                    raise UserError('收取目标内容无法核对，请保留原件')
                original_payload = {key: value for key, value in existing.items()
                                    if key not in ('payloadHash', 'collectedAt')}
                compatible_payload = dict(payload)
                if 'manifestHash' not in original_payload:
                    compatible_payload.pop('manifestHash')
                original_hash = hashlib.sha256(encode(original_payload).encode()).hexdigest()
                if (original_payload != compatible_payload or existing.get('payloadHash') != original_hash
                        or not isinstance(existing.get('collectedAt'), str)):
                    raise UserError('收取目标已绑定另一来源、选择或内容')
                receipt = existing
            else:
                os.replace(temporary, output)
            with output.open('r+b') as stream:
                os.fsync(stream.fileno())
            sync_directory(output.parent)
    finally:
        temporary.unlink(missing_ok=True)
    return {'output': str(output), 'receipt': receipt}
