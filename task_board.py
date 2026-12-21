"""Session-indexed task conversations and durable dispatch events."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from uuid import uuid4

from superai_store import UserError, database, encode, now

_WORKERS = ThreadPoolExecutor(max_workers=4, thread_name_prefix='superai-task')


def _event(db, task_id, kind, actor, body, agent=None, reference=None):
    observed = now()
    db.execute("INSERT INTO task_events(task_id,kind,actor,agent,body,reference,observed_at) VALUES(?,?,?,?,?,?,?)",
               (task_id, kind, actor, agent, body, reference, observed))
    db.execute("UPDATE tasks SET updated_at=? WHERE id=?", (observed, task_id))


def create_session(path, project, title, request):
    with database(path) as db:
        return _create_session(db, project, title, request)


def _create_session(db, project, title, request):
    if not title.strip() or not request.strip():
        raise UserError('会话标题和首条消息不能为空')
    session_id = 'session-' + uuid4().hex[:16]
    if not db.execute('SELECT 1 FROM projects WHERE id=?', (project,)).fetchone():
        raise UserError('项目尚未登记')
    timestamp = now()
    db.execute('INSERT INTO tasks(id,project,title,request,status,plan_version,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',
               (session_id, project, title.strip(), request.strip(), 'planned', 1, timestamp, timestamp))
    _event(db, session_id, 'user-message', 'user', request.strip())
    return session(db, session_id)


def session(db, session_id):
    row = db.execute('SELECT * FROM tasks WHERE id=?', (session_id,)).fetchone()
    if not row:
        raise UserError('会话不存在')
    return {**dict(row), 'events': [dict(event) for event in db.execute(
        'SELECT * FROM task_events WHERE task_id=? ORDER BY id', (session_id,))]}


def list_sessions(path, project=None):
    with database(path) as db:
        if project:
            rows = db.execute('SELECT id FROM tasks WHERE project=? ORDER BY updated_at DESC', (project,)).fetchall()
        else:
            rows = db.execute('SELECT id FROM tasks ORDER BY updated_at DESC').fetchall()
        items = [session(db, row[0]) for row in rows]
        query = "SELECT id,project FROM sessions ORDER BY id DESC" if project is None else \
                "SELECT id,project FROM sessions WHERE project=? ORDER BY id DESC"
        imported = db.execute(query, () if project is None else (project,)).fetchall()
        imported_ids = {item['id'] for item in items}
        for source in imported:
            if 'history-' + source['id'] not in imported_ids:
                items.append(_history_session(db, source['id'], source['project']))
        return {'sessions': sorted(items, key=lambda item: item['updated_at'], reverse=True)}


def _history_session(db, source_id, project):
    rows = db.execute("SELECT * FROM messages WHERE project=? AND source LIKE ? ORDER BY id",
                      (project, f'codex:{source_id}:%')).fetchall()
    events = [{'id': row['id'], 'kind': 'imported-message', 'actor': row['role'], 'agent': 'Codex',
               'body': row['text'], 'reference': f"{row['source_file']}:{row['source_line']}"
               if row['source_file'] else row['source'], 'observed_at': row['observed_at']}
              for row in rows]
    first = next((row['text'] for row in rows if row['role'] == 'user'), source_id)
    title = first[:42] + ('…' if len(first) > 42 else '')
    return {'id': 'history-' + source_id, 'project': project, 'title': title, 'request': first,
            'status': 'history', 'plan_version': 1, 'dispatched_plan_version': None,
            'created_at': events[0]['observed_at'] if events else '',
            'updated_at': events[-1]['observed_at'] if events else '', 'events': events}


def get_session(path, session_id):
    with database(path) as db:
        if session_id.startswith('history-'):
            source_id = session_id[len('history-'):]
            row = db.execute('SELECT project FROM sessions WHERE id=?', (source_id,)).fetchone()
            if not row:
                raise UserError('导入会话不存在')
            return _history_session(db, source_id, row['project'])
        return session(db, session_id)


def add_message(path, session_id, text):
    if not text.strip():
        raise UserError('消息不能为空')
    with database(path) as db:
        current = session(db, session_id)
        if current['status'] == 'running':
            raise UserError('任务执行期间请等待当前回执，再发送下一条消息')
        _event(db, session_id, 'user-message', 'user', text.strip())
        db.execute("UPDATE tasks SET request=?,status='planned',plan_version=plan_version+1 WHERE id=?",
                   (text.strip(), session_id))
        return session(db, session_id)


def _select_agent(request, requested):
    if requested in ('codex', 'zcode'):
        return requested, f'本次派单使用 {requested}。'
    if requested != 'auto':
        raise UserError('执行端选择无效')
    if 'zcode' in request.casefold():
        return 'zcode', 'SuperAI 按本次要求选择 ZCode。'
    import shutil
    if shutil.which('codex'):
        return 'codex', 'SuperAI 选择当前可用的 Codex。'
    if shutil.which('zcode'):
        return 'zcode', '本机没有 Codex，SuperAI 选择当前可用的 ZCode。'
    return 'codex', '本机尚未发现 Codex 或 ZCode，先记录为等待执行器。'


def dispatch(path, session_id, agent='auto', workspace=None):
    with database(path) as db:
        current = session(db, session_id)
        if current['status'] == 'running':
            raise UserError('该会话已有执行中的派单')
        if current['status'] == 'completed' and current['plan_version'] == current['dispatched_plan_version']:
            raise UserError('当前会话已有完成结果，请先补充消息再派单')
        selected_agent, decision = _select_agent(current['request'], agent)
        attempt = session_id.replace('session-', 'run-', 1) + '-' + str(current['plan_version'])
        _event(db, session_id, 'superai-plan', 'superai', decision + f' 计划版本 {current["plan_version"]}。', selected_agent)
        _event(db, session_id, 'dispatch-requested', 'superai',
               f"派给 {selected_agent}，执行计划版本 {current['plan_version']}。", selected_agent, attempt)
        db.execute("UPDATE tasks SET status='running',dispatched_plan_version=? WHERE id=?",
                   (current['plan_version'], session_id))
    future = _WORKERS.submit(_execute, Path(path).expanduser().resolve(), session_id, attempt,
                             current['project'], current['request'], selected_agent, workspace,
                             current['plan_version'])
    return {'sessionId': session_id, 'attempt': attempt, 'status': 'running', 'agent': selected_agent,
            'planVersion': current['plan_version'], 'future': future}


def _execute(path, session_id, attempt, project, request, agent, workspace, plan_version):
    import superai
    try:
        with database(path) as db:
            history_chat = db.execute('SELECT mode FROM projects WHERE id=?', (project,)).fetchone()[0] == 'history-only'
        task = (f"You are the {agent} execution assistant called by SuperAI. Your final answer appears "
                "as an assistant execution result in the user's conversation. SuperAI's routing, dispatch, "
                "execution failure and collection notices appear separately as system messages. "
                "Those UI system notices are outside the imported Codex chat history. "
                "Answer the current user request in the user's language.\n\n" + request)
        result = superai.run(path, project, attempt, task, agent=agent, workspace=workspace,
                             task_id=session_id, step_id='execute', plan_version=str(plan_version),
                             original_request=request, history_chat=history_chat)
        if result['state'] == 'completed':
            kind = 'agent-result'
            body = result['answer']
            status = 'completed'
        elif result['state'] == 'failed':
            kind = 'agent-failure'
            body = result.get('diagnostic') or '执行失败'
            status = 'failed'
        else:
            kind = 'execution-unknown'
            body = result.get('diagnostic') or '执行状态待核对'
            status = 'blocked'
        with database(path) as db:
            _event(db, session_id, kind, agent, body, agent, attempt)
            db.execute('UPDATE tasks SET status=? WHERE id=?', (status, session_id))
    except Exception as error:
        with database(path) as db:
            _event(db, session_id, 'executor-unavailable', 'superai', str(error), agent, attempt)
            db.execute("UPDATE tasks SET status='blocked' WHERE id=?", (session_id,))
        return
    if result['state'] == 'completed':
        try:
            receipt_path = path.parent / (path.name + '.collected') / (attempt + '.json')
            project_record = next(item for item in superai.projects(path)['projects'] if item['id'] == project)
            receipt = superai.collect(path, attempt, receipt_path, ['answer', 'execution'], project_record['boundary'])
            with database(path) as db:
                _event(db, session_id, 'collection-receipt', 'superai',
                       f"已收取 answer 和 execution。manifest {receipt['receipt']['manifestHash']}。", agent,
                       str(receipt_path))
        except Exception as error:
            with database(path) as db:
                _event(db, session_id, 'collection-failure', 'superai', str(error), agent, attempt)
