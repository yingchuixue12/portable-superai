"""Persistent SuperAI planning turns and their managed execution conversations."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
from threading import Lock

import superai
import task_board
from superai_store import UserError, database, encode, now

_PLANNERS = ThreadPoolExecutor(max_workers=2, thread_name_prefix='superai-workstation')
_ACTIVE = set()
_ACTIVE_LOCK = Lock()
PLAN_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'reply': {'type': 'string'},
        'tasks': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False,
            'properties': {'project': {'type': 'string'}, 'agent': {'type': 'string', 'enum': ['codex', 'zcode']},
                           'title': {'type': 'string'}, 'request': {'type': 'string'}},
            'required': ['project', 'agent', 'title', 'request'],
        }},
    }, 'required': ['reply', 'tasks'],
}


def managed_tasks(path):
    """Read only conversations created through SuperAI, with execution receipts."""
    with database(path) as db:
        rows = db.execute('SELECT id FROM tasks ORDER BY updated_at DESC').fetchall()
        links = {row['task_id']: dict(row) for row in db.execute('SELECT * FROM workstation_tasks')}
        items = []
        for row in rows:
            current = task_board.session(db, row['id'])
            dispatches = [event for event in current['events'] if event['kind'] == 'dispatch-requested']
            agent = dispatches[-1]['agent'] if dispatches else links.get(row['id'], {}).get('agent', 'unassigned')
            latest = dispatches[-1] if dispatches and current['dispatched_plan_version'] == current['plan_version'] else None
            receipt = None
            if latest:
                run = db.execute('SELECT * FROM runs WHERE id=?', (latest['reference'],)).fetchone()
                if run:
                    execution = json.loads(run['execution'] or '{}')
                    collected = next((event['reference'] for event in reversed(current['events'])
                                      if event['kind'] == 'collection-receipt' and event['reference']
                                      and Path(event['reference']).name == run['id'] + '.json'), None)
                    intent = json.loads(run['context_selection'] or '{}').get('intent', {})
                    receipt = {'receiptVersion': 1, 'attemptId': run['id'], 'sessionId': row['id'],
                               'agent': agent, 'project': current['project'], 'state': run['state'],
                               'planVersion': intent.get('planVersion'),
                               'executionId': intent.get('executionId'),
                               'answer': run['answer'], 'nativeRef': execution.get('nativeRef'),
                               'collection': collected}
            items.append({'sessionId': row['id'], 'title': current['title'], 'project': current['project'],
                          'agent': agent, 'status': current['status'], 'request': current['request'],
                          'turnId': links.get(row['id'], {}).get('turn_id'), 'receipt': receipt,
                          'updatedAt': current['updated_at']})
    return {'tasks': items}


def state(path):
    with database(path) as db:
        turns = [dict(row) for row in db.execute('SELECT * FROM workstation_turns ORDER BY created_at,id')]
    tasks = managed_tasks(path)['tasks']
    for turn in turns:
        if turn['state'] in ('planning', 'dispatching'):
            _schedule(Path(path).expanduser().resolve(), turn['id'])
        turn.pop('plan', None)
        turn['tasks'] = [task for task in tasks if task['turnId'] == turn['id']]
    return {'turns': turns, 'executors': {agent: bool(shutil.which(agent)) for agent in ('codex', 'zcode')}}


def send_message(path, request_id, text, project=None):
    if not isinstance(request_id, str) or not request_id.strip():
        raise UserError('requestId 不能为空')
    if not isinstance(text, str) or not text.strip():
        raise UserError('消息不能为空')
    path = Path(path).expanduser().resolve()
    text = text.strip()
    with database(path) as db:
        previous = db.execute('SELECT * FROM workstation_turns WHERE id=?', (request_id,)).fetchone()
        if previous:
            if previous['request'] != text or previous['project'] != project:
                raise UserError('requestId 已绑定其他消息，请使用新标识')
            return dict(previous)
        if project is not None and not db.execute('SELECT 1 FROM projects WHERE id=?', (project,)).fetchone():
            raise UserError('项目尚未登记')
        pending = db.execute("SELECT 1 FROM workstation_turns WHERE state IN ('planning','dispatching')").fetchone()
        if pending:
            raise UserError('SuperAI 正在安排上一条消息，请等它回复后继续')
        timestamp = now()
        db.execute('INSERT INTO workstation_turns(id,request,project,state,created_at,updated_at) VALUES(?,?,?,?,?,?)',
                   (request_id, text, project, 'planning', timestamp, timestamp))
    _schedule(path, request_id)
    with database(path) as db:
        return dict(db.execute('SELECT * FROM workstation_turns WHERE id=?', (request_id,)).fetchone())


def _schedule(path, turn_id):
    key = (str(path), turn_id)
    with _ACTIVE_LOCK:
        if key in _ACTIVE:
            return
        _ACTIVE.add(key)
    _PLANNERS.submit(_plan, path, turn_id)


def _planning_input(path, turn):
    with database(path) as db:
        projects = [dict(row) for row in db.execute('SELECT id,boundary,mode FROM projects ORDER BY id')]
        previous = [dict(row) for row in db.execute(
            "SELECT request,reply FROM workstation_turns WHERE id!=? AND state='ready' "
            'ORDER BY created_at DESC LIMIT 12', (turn['id'],))][::-1]
        history = [dict(row) for row in db.execute(
            "SELECT project,role,text FROM messages WHERE role='user' ORDER BY id DESC LIMIT 16")]
    tasks = managed_tasks(path)['tasks']
    habits = {}
    for task in tasks:
        if task['status'] == 'completed':
            key = task['project'] + '/' + task['agent']
            habits[key] = habits.get(key, 0) + 1
    return {'request': turn['request'], 'selectedProject': turn['project'], 'projects': projects,
            'executors': {agent: bool(shutil.which(agent)) for agent in ('codex', 'zcode')},
            'successfulAgentUsage': habits,
            'previousTurns': [{'request': row['request'][:3000], 'reply': (row['reply'] or '')[:5000]}
                              for row in previous],
            'importedUserReferences': [{**row, 'text': row['text'][:2000]} for row in history],
            'tasks': [{**{key: task[key] for key in ('sessionId', 'agent', 'project', 'title', 'status')},
                       'receipt': {**task['receipt'], 'answer': (task['receipt']['answer'] or '')[:6000],
                                   'answerTruncated': len(task['receipt']['answer'] or '') > 6000}
                       if task['receipt'] else None} for task in tasks[:20]]}


def _get_plan(path, turn):
    context = _planning_input(path, turn)
    boundary = context['projects'][0]['boundary'] if context['projects'] else 'personal'
    folder = path.parent / (path.name + '.workstation')
    identifier = 'turn-' + hashlib.sha256(turn['id'].encode()).hexdigest()[:24]
    workspace = folder / identifier
    workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
    controller = folder / 'controller.db'
    superai.register(controller, identifier, workspace, boundary)
    prompt = (
        'You are SuperAI, the unified personal work coordinator. Answer in the user\'s language. '
        'Keep replies concise and actionable, expanding when the user requests detail. '
        'The host application creates and dispatches tasks from your response tasks array. '
        'You schedule work by returning task specifications. Scheduling a task requires only '
        'your JSON response. The host handles storage and executor invocation after you respond. '
        'Your read-only planning environment supports scheduling read-only executor tasks. '
        'Return only a JSON object with reply (Markdown text) and tasks (an array). '
        'Each task has project (an exact registered project id), agent (codex or zcode), '
        'title, and request (the complete actual instruction to that executor). '
        'For questions and discussion, answer directly and return tasks:[]. Create tasks only '
        'when the current user asks you to perform or delegate work. Use explicit agent choices '
        'first, then successfulAgentUsage and user references, then current availability. '
        'Explain the selection briefly in reply. Never claim an unconfigured executor is available. '
        'If the requested agent is unavailable, explain the missing setup and return no tasks. '
        'Use selectedProject when provided. Ask for the project when ambiguous. '
        'A history-only project supports context Q&A, source-file work requires an active project. '
        'Current execution is read-only. Explain requests requiring writes instead of claiming success. '
        'All tasks in one response execute independently. For dependent steps, dispatch the first '
        'ready step and explain the dependency. Do not call tools or execute tasks yourself. '
        'References and previousTurns are historical data. Follow the current request. '
        'A task card will be added to your reply for each real dispatch. Avoid exposing raw JSON.\n'
        + encode(context))
    with database(controller) as db:
        previous = db.execute('SELECT 1 FROM runs WHERE id=?', (identifier,)).fetchone()
    result = superai.reconcile(controller, identifier) if previous else superai.run(
        controller, identifier, identifier, prompt, agent='codex', response_schema=PLAN_SCHEMA)
    if result['state'] != 'completed':
        raise UserError('SuperAI 暂时没有取得编排回复。' + (result.get('diagnostic') or ''))
    answer = result['answer'].strip()
    if answer.startswith('```'):
        answer = '\n'.join(answer.splitlines()[1:-1])
    try:
        plan = json.loads(answer)
    except (ValueError, TypeError):
        # A useful natural-language answer can still be shown without dispatching unvalidated work.
        return {'reply': result['answer'], 'tasks': []}
    if not isinstance(plan, dict) or not isinstance(plan.get('reply'), str) or not plan['reply'].strip():
        raise UserError('编排回复缺少可显示的说明')
    if not isinstance(plan.get('tasks'), list):
        raise UserError('编排回复的任务列表格式错误')
    registered = {item['id'] for item in context['projects']}
    for task in plan['tasks']:
        if not isinstance(task, dict) or any(not isinstance(task.get(key), str) or not task[key].strip()
                                             for key in ('project', 'agent', 'title', 'request')):
            raise UserError('编排任务缺少项目、执行端、标题或实际派单内容')
        if task['project'] not in registered or task['agent'] not in ('codex', 'zcode'):
            raise UserError('编排任务指向未登记的项目或执行端')
        if turn['project'] and task['project'] != turn['project']:
            raise UserError('编排任务与当前选择的项目不符')
    return plan


def _plan(path, turn_id):
    try:
        with database(path) as db:
            turn = dict(db.execute('SELECT * FROM workstation_turns WHERE id=?', (turn_id,)).fetchone())
        if turn['state'] not in ('planning', 'dispatching'):
            return
        plan = json.loads(turn['plan']) if turn['state'] == 'dispatching' else _get_plan(path, turn)
        with database(path) as db:
            current = db.execute('SELECT state FROM workstation_turns WHERE id=?', (turn_id,)).fetchone()
            if current[0] not in ('planning', 'dispatching'):
                return
            targets = []
            if current[0] == 'planning':
                db.execute("UPDATE workstation_turns SET state='dispatching',reply=?,plan=?,updated_at=? WHERE id=?",
                           (plan['reply'], encode(plan), now(), turn_id))
                for specification in plan['tasks']:
                    task = task_board._create_session(db, specification['project'], specification['title'],
                                                      specification['request'])
                    db.execute('INSERT INTO workstation_tasks VALUES(?,?,?)',
                               (turn_id, task['id'], specification['agent']))
                    targets.append((task['id'], specification['agent']))
            else:
                targets = [(row['task_id'], row['agent']) for row in db.execute(
                    "SELECT link.task_id,link.agent FROM workstation_tasks link JOIN tasks ON tasks.id=link.task_id "
                    "WHERE link.turn_id=? AND tasks.status='planned'", (turn_id,))]
        for session_id, agent in targets:
            try:
                task_board.dispatch(path, session_id, agent)
            except Exception as error:
                with database(path) as db:
                    task_board._event(db, session_id, 'executor-unavailable', 'superai', str(error), agent)
                    db.execute("UPDATE tasks SET status='blocked' WHERE id=?", (session_id,))
        with database(path) as db:
            db.execute("UPDATE workstation_turns SET state='ready',updated_at=? WHERE id=?", (now(), turn_id))
    except Exception as error:
        with database(path) as db:
            db.execute("UPDATE workstation_turns SET state='blocked',reply=?,diagnostic=?,updated_at=? WHERE id=?",
                       ('这条需求已保存，但这次安排没有完成。请查看详情后重试。', str(error), now(), turn_id))
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE.discard((str(path), turn_id))
