"""Export selected result text and assess local Git dependencies without a source database."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from result_collection import collection_payload, publish_record
from superai_store import UserError, encode, inspect, now


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def relative_file(value):
    if (not isinstance(value, str) or not value or '\\' in value or ':' in value
            or any(ord(character) < 32 for character in value)
            or any(part in ('', '.', '..') for part in value.split('/')) or value.startswith('/')):
        raise UserError('必需文件须为项目内普通相对路径')
    return value


def git(workspace, *arguments):
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    environment['GIT_NO_LAZY_FETCH'] = '1'
    environment['GIT_TERMINAL_PROMPT'] = '0'
    try:
        result = subprocess.run(
            ['git', '--no-optional-locks', '--no-replace-objects', '--literal-pathspecs', '-c', 'core.fsmonitor=false', '-C', str(workspace), *arguments],
            capture_output=True, env=environment, timeout=30,
        )
    except subprocess.TimeoutExpired:
        raise UserError('Git 证据查询超时，请按原请求重试') from None
    if result.returncode:
        raise UserError('Git 证据无法核对，' + ' '.join(arguments[:2]))
    return result.stdout


def text_git(workspace, *arguments):
    return git(workspace, *arguments).decode('utf-8').strip()


def file_evidence(workspace, commit, name):
    relative_file(name)
    listing = text_git(workspace, 'ls-tree', commit, '--', name)
    if not listing:
        raise UserError('提交缺少必需文件，' + name)
    metadata = listing.split('\t', 1)[0].split()
    if len(metadata) != 3 or metadata[0] not in ('100644', '100755') or metadata[1] != 'blob':
        raise UserError('必需文件须为普通 Git 文件，' + name)
    content = git(workspace, 'cat-file', 'blob', metadata[2])
    return {'blob': metadata[2], 'sha256': hashlib.sha256(content).hexdigest()}


def check_workspace(workspace, project, commit, target_ref, files):
    workspace = Path(workspace).expanduser().resolve()
    missing = []
    evidence = {}
    try:
        if Path(text_git(workspace, 'rev-parse', '--show-toplevel')).resolve() != workspace:
            raise UserError('请指定 Git 工作区根目录')
        head = text_git(workspace, 'rev-parse', '--verify', 'HEAD^{commit}')
        target = text_git(workspace, 'rev-parse', '--verify', '--end-of-options', target_ref + '^{commit}')
        text_git(workspace, 'rev-parse', '--verify', '--end-of-options', commit + '^{commit}')
        evidence.update(head=head, targetCommit=target, targetRef=target_ref)
        if text_git(workspace, 'symbolic-ref', '-q', 'HEAD') != target_ref:
            missing.append('当前检出分支与目标分支不符')
        for revision in sorted({commit, head, target}):
            if text_git(workspace, 'show', revision + ':.superai-project-id') != project:
                missing.append('项目标记与交接项目不符')
            git(workspace, 'merge-base', '--is-ancestor', commit, revision)
        if git(workspace, 'status', '--porcelain', '--untracked-files=all').strip():
            missing.append('工作区存在本地改动')
        checked_files = {}
        for name, expected in files.items():
            relative_file(name)
            for revision in sorted({commit, head, target}):
                if file_evidence(workspace, revision, name) != expected:
                    missing.append('提交中的必需文件已改变，' + name)
            file = workspace / name
            if (not file.is_file() or file.is_symlink()
                    or not file.resolve().is_relative_to(workspace)):
                missing.append('工作区缺少范围内普通文件，' + name)
            else:
                actual = hashlib.sha256(file.read_bytes()).hexdigest()
                checked_files[name] = actual
                if actual != expected['sha256']:
                    missing.append('工作文件字节与依赖不符，' + name)
        evidence['files'] = checked_files
    except (UserError, OSError, UnicodeError) as error:
        missing.append(str(error))
    return {'status': 'blocked' if missing else 'ready', 'missing': list(dict.fromkeys(missing)),
            'evidence': evidence, 'observedAt': now()}


def export_handoff(path, attempt, collection, output, boundary, commit, target_ref,
                   next_step, files, required_entries):
    if not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', commit):
        raise UserError('请指定完整 Git commit ID')
    if not target_ref.startswith('refs/heads/') or any(c.isspace() for c in target_ref):
        raise UserError('目标分支须使用 refs/heads/ 完整名称')
    record = inspect(path, attempt)
    intent = (record.get('context_selection') or {}).get('intent')
    if record['state'] != 'completed' or not intent:
        raise UserError('交接要求已完成且具有任务关联的尝试')
    collection = Path(collection).expanduser().resolve()
    try:
        receipt = json.loads(collection.read_text(encoding='utf-8'))
    except (json.JSONDecodeError, UnicodeError):
        raise UserError('收取回执无法读取') from None
    if not isinstance(receipt, dict) or not isinstance(receipt.get('selection'), list):
        raise UserError('收取回执格式不符')
    if any(item not in ('answer', 'prompt', 'execution') for item in receipt['selection']):
        raise UserError('收取回执条目不符')
    expected = collection_payload(path, attempt, receipt['selection'], boundary)
    actual = {key: value for key, value in receipt.items() if key not in ('payloadHash', 'collectedAt')}
    if actual != expected or receipt.get('payloadHash') != digest(actual):
        raise UserError('收取回执与来源结果不符')
    workspace = Path(record['workspace']).resolve()
    output = Path(output).expanduser()
    resolved_output = output.resolve()
    if resolved_output.is_relative_to(workspace) or resolved_output in (collection, Path(path).expanduser().resolve()):
        raise UserError('交接目标须位于源码之外且与来源资料分开')
    required_files = {relative_file(name): file_evidence(workspace, commit, name) for name in sorted(set(files))}
    check = check_workspace(workspace, record['project'], commit, target_ref, required_files)
    if check['status'] != 'ready':
        raise UserError('交接源码证据不满足，' + '，'.join(check['missing']))
    payload = {'format': 'superai-handoff-v1', 'project': record['project'], 'boundary': boundary,
               'upstreamAttempt': attempt, 'resultVersion': 1, 'manifestHash': expected['manifestHash'],
               'taskId': intent['taskId'], 'planVersion': intent['planVersion'], 'nextStep': next_step,
               'snapshotId': intent['snapshotId'], 'executionId': intent['executionId'],
               'delivery': {'source': 'local-git', 'externalStatus': 'unknown', 'commit': commit,
                            'targetRef': target_ref}, 'requiredFiles': required_files,
               'requiredEntries': sorted(set(required_entries)),
               'entries': [entry for entry in expected['entries'] if entry['kind'] == 'copy']}
    return publish_record(payload, output, path)


def assess_handoff(handoff, workspace, plan_version, step_id):
    try:
        receipt = json.loads(Path(handoff).read_text(encoding='utf-8'))
        if not isinstance(receipt, dict):
            raise UserError('交接包须为 JSON 对象')
        payload = {key: value for key, value in receipt.items() if key not in ('payloadHash', 'collectedAt')}
        if receipt.get('payloadHash') != digest(payload) or payload.get('format') != 'superai-handoff-v1':
            raise UserError('交接包格式或摘要不符')
        delivery = payload['delivery']
        if (delivery['source'] != 'local-git' or delivery['externalStatus'] != 'unknown'
                or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', delivery['commit'])
                or not delivery['targetRef'].startswith('refs/heads/')
                or not isinstance(payload['requiredFiles'], dict) or not payload['requiredFiles']):
            raise UserError('交接源码依赖格式不符')
        for name, evidence in payload['requiredFiles'].items():
            relative_file(name)
            if (not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', evidence['blob'])
                    or not re.fullmatch(r'[0-9a-f]{64}', evidence['sha256'])):
                raise UserError('文件证据格式不符')
        entries = {}
        for entry in payload['entries']:
            if (entry['name'] not in ('answer', 'prompt') or entry['kind'] != 'copy'
                    or entry['name'] in entries or entry['digestScope'] != 'utf8-content'
                    or hashlib.sha256(entry['text'].encode()).hexdigest() != entry['sha256']):
                raise UserError('交接文本副本格式或摘要不符')
            entries[entry['name']] = entry
        required = payload['requiredEntries']
        if not isinstance(required, list) or not required or any(name not in ('answer', 'prompt') for name in required):
            raise UserError('必需文本声明格式不符')
        check = check_workspace(workspace, payload['project'], delivery['commit'], delivery['targetRef'],
                                payload['requiredFiles'])
        missing = check['missing']
        if payload['planVersion'] != plan_version:
            missing.append('计划版本与交接不符')
        if payload['nextStep'] != step_id:
            missing.append('下游步骤与交接不符')
        missing.extend('缺少已收取的必需文本，' + name for name in required if name not in entries)
        check.update(status='blocked' if missing else 'ready', upstreamAttempt=payload['upstreamAttempt'],
                     taskId=payload['taskId'], planVersion=payload['planVersion'], nextStep=payload['nextStep'],
                     handoffHash=receipt['payloadHash'], entries=list(entries.values()),
                     delivery=delivery, project=payload['project'], boundary=payload['boundary'])
        if not missing:
            check['assessmentHash'] = digest({
                'handoffHash': check['handoffHash'], 'evidence': check['evidence'],
                'workspace': str(Path(workspace).expanduser().resolve()),
            })
        return check
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError, UnicodeError) as error:
        raise UserError('交接包结构或编码不符') from error
