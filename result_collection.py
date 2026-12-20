"""Publish selected immutable result copies and references with one collection receipt."""

import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

from superai_store import UserError, database, encode, inspect, now, project_record, sync_directory


def collection_payload(path, attempt, selection, boundary):
    record = inspect(path, attempt)
    with database(path, allow_archive=True) as db:
        project = project_record(db, record['project'])
    if project['boundary'] != boundary:
        raise UserError('收取归属与来源项目不符')
    if record['state'] not in ('completed', 'failed'):
        raise UserError('执行尚未发布终态结果，请核对原尝试')
    if hashlib.sha256(record['prompt'].encode()).hexdigest() != record['prompt_hash']:
        raise UserError('来源提示词摘要不匹配')
    selected = sorted(set(selection))
    if not selected or set(selected) - {'answer', 'prompt', 'execution'}:
        raise UserError('请选择 answer、prompt 或 execution 收取条目')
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
    return {'format': 'superai-collection-v1', 'project': record['project'], 'boundary': boundary,
            'sourceDatabase': str(Path(path).expanduser().resolve()), 'attempt': attempt,
            'resultVersion': 1, 'state': record['state'], 'promptHash': record['prompt_hash'],
            'selection': selected, 'entries': entries}


def collect(path, attempt, output, selection, boundary):
    payload = collection_payload(path, attempt, selection, boundary)
    output = Path(output).expanduser().resolve()
    if output == Path(path).expanduser().resolve():
        raise UserError('收取目标必须与来源资料库分开')
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    expected = hashlib.sha256(encode(payload).encode()).hexdigest()
    receipt = {**payload, 'payloadHash': expected, 'collectedAt': now()}
    temporary = output.with_name(output.name + '.' + uuid4().hex + '.tmp')
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            stream.write(encode(receipt))
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, output)
        except FileExistsError:
            try:
                existing = json.loads(output.read_text(encoding='utf-8'))
            except (json.JSONDecodeError, UnicodeError):
                raise UserError('收取目标内容无法核对，请保留原件') from None
            if not isinstance(existing, dict):
                raise UserError('收取目标内容无法核对，请保留原件')
            original_payload = {key: value for key, value in existing.items()
                                if key not in ('payloadHash', 'collectedAt')}
            if (original_payload != payload or existing.get('payloadHash') != expected
                    or not isinstance(existing.get('collectedAt'), str)):
                raise UserError('收取目标已绑定另一来源、选择或内容')
            receipt = existing
        with output.open('r+b') as stream:
            os.fsync(stream.fileno())
        sync_directory(output.parent)
    finally:
        temporary.unlink(missing_ok=True)
    return {'output': str(output), 'receipt': receipt}
