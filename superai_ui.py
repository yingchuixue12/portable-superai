"""Local graphical dashboard for SuperAI's existing application use cases."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import argparse
import webbrowser

import superai
import task_board
from superai_store import UserError, encode
from codex_executor import shutil as _tools

HTML = r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SuperAI</title><style>
:root{color-scheme:dark;--bg:#111318;--side:#17191f;--panel:#1b1e25;--line:#2b2f38;--text:#f4f4f5;--muted:#9ca3af;--accent:#a78bfa;--green:#86efac;--yellow:#fcd34d;--red:#fda4af}*{box-sizing:border-box}body{margin:0;height:100vh;background:var(--bg);color:var(--text);font:14px Inter,system-ui,sans-serif;overflow:hidden}.shell{display:grid;grid-template-columns:270px 1fr 285px;height:100vh}.left,.right{background:var(--side);padding:16px 12px;overflow:auto}.left{border-right:1px solid var(--line)}.right{border-left:1px solid var(--line)}.brand{font-size:18px;font-weight:750;padding:8px 10px 22px}.brand b{color:var(--accent)}.label{font-size:11px;color:var(--muted);letter-spacing:.1em;padding:12px 10px 7px;text-transform:uppercase}.project,.session{padding:9px 10px;border-radius:8px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.project:hover,.project.active,.session:hover,.session.active{background:#292331}.project small{color:var(--muted);margin-left:8px}.session{font-size:13px;color:#ddd}.session small{display:block;color:var(--muted);font-size:11px;margin-top:4px}.new{margin:0 5px 10px;width:calc(100% - 10px);text-align:left;background:transparent;color:#ddd;border:1px solid var(--line);border-radius:8px;padding:9px;cursor:pointer}.center{display:flex;flex-direction:column;min-width:0}.head{height:60px;border-bottom:1px solid var(--line);padding:0 22px;display:flex;align-items:center;justify-content:space-between}.model{border:1px solid var(--line);padding:6px 9px;border-radius:7px;color:#ddd;font-size:12px}.content{flex:1;overflow:auto;max-width:850px;width:100%;margin:auto;padding:26px 24px}.hero{padding:14px 0 22px;color:var(--muted);text-align:center}.hero h1{font-size:24px;color:var(--text);margin:8px}.event{display:flex;gap:12px;margin:0 0 21px;line-height:1.65}.avatar{width:28px;height:28px;flex:none;display:grid;place-items:center;border-radius:8px;background:#2e2645;color:#ddd6fe}.event.agent .avatar{background:#173127;color:var(--green)}.event.system .avatar{background:#392d18;color:var(--yellow)}.event-body{white-space:pre-wrap;min-width:0}.event-title{font-size:12px;color:var(--muted);margin-bottom:3px}.composer{border-top:1px solid var(--line);padding:13px max(24px,calc((100% - 850px)/2)) 19px}.inputbox{background:#20242c;border:1px solid #3a3f4b;border-radius:13px;padding:11px}.inputbox textarea{width:100%;min-height:58px;max-height:180px;resize:vertical;background:transparent;color:var(--text);border:0;outline:0;font:inherit}.controls{display:flex;align-items:center;justify-content:space-between}.select,.tool{background:#252a34;color:#ddd;border:1px solid var(--line);border-radius:7px;padding:6px 9px;font-size:12px}.send{background:var(--accent);color:#17121f;border:0;border-radius:8px;padding:8px 13px;font-weight:700;cursor:pointer}.dispatch{background:#282d38;color:#eee;border:1px solid #3b4150;border-radius:8px;padding:8px 11px;cursor:pointer}.dispatch:disabled,.send:disabled{opacity:.5}.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;margin-bottom:10px}.row{display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-bottom:1px solid var(--line);font-size:12px}.row:last-child{border:0}.muted{color:var(--muted)}.state{color:var(--yellow)}.completed{color:var(--green)}.blocked,.failed{color:var(--red)}.tabs{display:flex;gap:6px}.tabs button{background:#20242c;color:#bbb;border:1px solid var(--line);border-radius:7px;padding:6px 8px;font-size:11px}.tabs button.on{color:#e9d5ff;border-color:var(--accent)}
.shell{grid-template-columns:auto minmax(0,1fr) auto}
.left{width:270px;grid-column:1;grid-row:1}.right{width:285px;grid-column:3;grid-row:1}.center{grid-column:2;grid-row:1}
[hidden]{display:none!important}
.center{height:100dvh;min-height:0}.content{min-height:0}
.head{gap:12px;flex-shrink:0;padding:0 14px}
.head-title{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.panel-toggle{flex-shrink:0;background:transparent;border:1px solid var(--line);border-radius:7px;color:var(--muted);padding:7px 9px;cursor:pointer;font:inherit;font-size:12px}
.panel-toggle:hover,.panel-toggle[aria-expanded="true"]{background:var(--panel);color:var(--text)}
button:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.event-body{overflow-wrap:anywhere;flex:1}.event.system{font-size:13px;color:var(--muted)}.event details{margin-top:6px;font-size:12px;color:var(--muted)}.event summary{cursor:pointer}.event details pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}.input-hint{color:var(--muted);font-size:11px;margin:7px 2px 0}.row{overflow-wrap:anywhere}.composer{flex-shrink:0}
.panel-backdrop{display:none}
@media(max-width:1000px){
 .shell{grid-template-columns:minmax(0,1fr)}
 .center{grid-column:1}
 .left,.right{position:fixed;top:60px;bottom:0;z-index:3;max-width:calc(100vw - 40px);box-shadow:0 12px 40px #0008}
 .left{left:0}.right{right:0}
 .panel-backdrop:not([hidden]){display:block;position:fixed;inset:60px 0 0;border:0;background:#0007;z-index:2;cursor:pointer}
}
@media(max-width:650px){
 .content,.composer{padding-left:14px;padding-right:14px}
 .head{gap:8px}.model{display:none}.controls{gap:8px;flex-wrap:wrap}.tabs{flex-wrap:wrap}.tool{font-size:11px}.send{margin-left:auto}
}

</style></head><body><div class="shell"><aside class="left" id="left-panel" aria-label="项目与会话"><div class="brand">Super<b>AI</b></div><div class="label">项目</div><div id="projects"></div><div class="label">会话</div><button class="new" onclick="newSession()">＋ 新建会话</button><div id="sessions"></div><div class="label" style="margin-top:18px">系统</div><div class="project" onclick="openSettings()">设置</div></aside><section class="center"><header class="head"><button class="panel-toggle" id="left-toggle" type="button" aria-controls="left-panel" aria-expanded="true" onclick="togglePanel('left')">左侧栏</button><b class="head-title" id="title">任务工作台</b><span class="model" id="model">统一 Agent</span><button class="panel-toggle" id="right-toggle" type="button" aria-controls="right-panel" aria-expanded="true" onclick="togglePanel('right')">右侧栏</button></header><div class="content" id="content"><div class="hero"><h1>今天要推进什么？</h1>新建一个会话，SuperAI 会记录规划、派单、过程和回执。</div></div><div class="composer"><div class="inputbox"><textarea id="input" placeholder="描述你要完成的工作…" aria-label="消息"></textarea><div class="controls"><div class="tabs"><span class="tool">SuperAI 规划并选择可用执行端</span><span class="tool">只读执行</span></div><button id="send" class="send" onclick="submitText()">开始任务</button></div><div class="input-hint">Enter 发送 · Shift+Enter 换行</div><div id="send-error" role="alert" class="blocked"></div></div></div></section><aside class="right" id="right-panel" aria-label="任务进度"><div class="label">全局进度</div><div id="overview"></div><div class="label">当前会话</div><div id="details" class="card muted">选择一个会话</div></aside><button class="panel-backdrop" id="panel-backdrop" type="button" aria-label="关闭侧栏" hidden onclick="closePanels()"></button></div><script>
const narrowLayout = window.matchMedia('(max-width: 1000px)');
const panelVisibility = {left: !narrowLayout.matches, right: !narrowLayout.matches};
try {
    const saved = JSON.parse(localStorage.getItem('superai.panels'));
    if (saved && !narrowLayout.matches) {
        for (const side of ['left', 'right']) {
            if (typeof saved[side] === 'boolean') panelVisibility[side] = saved[side];
        }
    }
} catch {}
function renderPanels() {
    for (const side of ['left', 'right']) {
        document.getElementById(side + '-panel').hidden = !panelVisibility[side];
        const button = document.getElementById(side + '-toggle');
        button.setAttribute('aria-expanded', String(panelVisibility[side]));
        button.title = (panelVisibility[side] ? '收起' : '展开') + (side === 'left' ? '项目与会话' : '任务进度');
    }
    document.getElementById('panel-backdrop').hidden = !narrowLayout.matches || !(panelVisibility.left || panelVisibility.right);
}
function togglePanel(side) {
    panelVisibility[side] = !panelVisibility[side];
    if (narrowLayout.matches && panelVisibility[side]) {
        panelVisibility[side === 'left' ? 'right' : 'left'] = false;
    }
    if (!narrowLayout.matches) {
        try { localStorage.setItem('superai.panels', JSON.stringify(panelVisibility)); } catch {}
    }
    renderPanels();
}
function closePanels() {
    panelVisibility.left = false;
    panelVisibility.right = false;
    renderPanels();
}
narrowLayout.addEventListener('change', () => {
    if (narrowLayout.matches) closePanels();
    else renderPanels();
});
document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && narrowLayout.matches) closePanels();
});
renderPanels();
let project='',session='',timer=null,sending=false;const states={planned:'待规划',running:'执行中',blocked:'需要处理',completed:'已完成',failed:'失败',history:'导入的 Codex 会话'};const kinds={'user-message':'你的要求','superai-plan':'SuperAI 的安排','dispatch-requested':'已派发','agent-result':'执行结果','agent-failure':'执行失败','execution-unknown':'状态待核对','executor-unavailable':'执行器不可用','collection-receipt':'收取回执','collection-failure':'收取失败','imported-message':'历史消息'};const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));async function api(path,options){let r=await fetch(path,options),d=await r.json();if(!r.ok)throw Error(d.error||'请求失败');return d}async function load(){let d=await api('/api/projects');document.querySelector('#projects').innerHTML=d.projects.map(p=>`<div class="project ${project===p.id?'active':''}" onclick="setProject('${esc(p.id)}')">${esc(p.id)}<small>${esc(p.boundary)}</small></div>`).join('');if(!project&&d.projects.length)project=(d.projects.find(p=>p.mode==='active')||d.projects[0]).id;await loadSessions();await loadOverview()}
async function setProject(id){if(timer)clearInterval(timer);project=id;session='';document.querySelector('#send').disabled=false;document.querySelector('#send').textContent='发送';await load()}
async function loadSessions(){let d=await api('/api/sessions?project='+encodeURIComponent(project));document.querySelector('#sessions').innerHTML=d.sessions.map(x=>`<div class="session ${session===x.id?'active':''}" onclick="openSession('${esc(x.id)}')">${esc(x.title)}<small><span class="${esc(states[x.status]||x.status)}">${esc(states[x.status]||x.status)}</span> · ${x.events.length} 条记录</small></div>`).join('')}
function renderEvent(event) {
    const isUser = event.actor === 'user';
    const isReply = event.kind === 'agent-result' || (event.kind === 'imported-message' && !isUser);
    const speaker = isUser ? '你' : isReply ? (event.agent || '助手') : 'SuperAI · 系统消息';
    const summaries = {
        'agent-failure': '这次执行失败，暂时没有取得正常回复。可展开详情查看原因。',
        'execution-unknown': '暂时无法确认执行是否完成，正在保留原任务记录。',
        'executor-unavailable': '这条消息已保存，但暂时无法交给执行端处理。可展开详情查看原因。',
        'collection-receipt': '回复和执行记录已保存。',
        'collection-failure': '回复已返回，但结果收取失败。可展开详情查看原因。'
    };
    const body = summaries[event.kind] || event.body;
    const technical = summaries[event.kind] ? event.body : '';
    const details = [technical, event.reference ? '记录位置或任务编号\n' + event.reference : ''].filter(Boolean).join('\n\n');
    return `<div class="event ${isUser ? '' : isReply ? 'agent' : 'system'}"><div class="avatar">${isUser ? '你' : isReply ? 'A' : 'S'}</div><div class="event-body"><div class="event-title">${esc(speaker)} · ${esc(kinds[event.kind] || event.kind)}</div>${esc(body)}${details ? `<details><summary>技术详情</summary><pre>${esc(details)}</pre></details>` : ''}</div></div>`;
}
async function openSession(id) {
    if (timer) clearInterval(timer);
    session = id;
    const current = await api('/api/sessions/' + encodeURIComponent(id));
    if (session !== id) return;
    project = current.project;
    await loadSessions();
    document.querySelector('#title').textContent = current.title;
    document.querySelector('#model').textContent = states[current.status] || current.status;
    document.querySelector('#input').placeholder = current.status === 'history' ? '继续这个主题…' : '在当前会话里补充要求…';
    document.querySelector('#send').textContent = current.status === 'running' ? '正在回复…' : '发送';
    document.querySelector('#send').disabled = sending || current.status === 'running';
    document.querySelector('#content').innerHTML = current.events.map(renderEvent).join('');
    document.querySelector('#details').innerHTML = `<div class="row"><span class="muted">阶段</span><span>${esc(states[current.status] || current.status)}</span></div><div class="row"><span class="muted">项目</span><span>${esc(current.project)}</span></div>`;
    timer = setInterval(async () => {
        if (session !== id) return;
        const updated = await api('/api/sessions/' + encodeURIComponent(id));
        if (session !== id) return;
        if (updated.events.length !== current.events.length || updated.status !== current.status) {
            await openSession(id);
            await loadOverview();
        }
    }, 1500);
}
async function loadOverview(){let [d,s]=await Promise.all([api('/api/overview'),api('/api/sessions')]);document.querySelector('#overview').innerHTML=`<div class="card"><div class="row"><span>项目</span><b>${d.projects.length}</b></div><div class="row"><span>全部会话</span><b>${s.sessions.length}</b></div><div class="row"><span>规划/执行中</span><b>${s.sessions.filter(x=>['planned','running'].includes(x.status)).length}</b></div><div class="row"><span>等待处理</span><b>${s.sessions.filter(x=>x.status==='blocked'||x.status==='failed').length}</b></div></div>`}
async function newSession(){if(!project){alert('先选项目');return}let request=document.querySelector('#input').value.trim();if(!request){document.querySelector('#input').focus();return}let title=request.length>38?request.slice(0,38)+'…':request;let s=await api('/api/sessions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project,title,request})});document.querySelector('#input').value='';await openSession(s.id);await dispatch(s.id)}
async function submitText() {
    const input = document.querySelector('#input');
    const text = input.value.trim();
    if (!text || sending || document.querySelector('#send').disabled) return;
    sending = true;
    document.querySelector('#send').disabled = true;
    document.querySelector('#send-error').textContent = '';
    try {
        if (!project) throw Error('请先选择项目。');
        let target = session;
        if (!target || target.startsWith('history-')) {
            const title = text.length > 38 ? text.slice(0, 38) + '…' : text;
            const created = await api('/api/sessions', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({project,title,request:text})});
            target = created.id;
        } else {
            await api('/api/sessions/' + encodeURIComponent(target) + '/messages', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({text})});
        }
        input.value = '';
        await openSession(target);
        await dispatch(target);
    } catch (error) {
        document.querySelector('#send-error').textContent = error.message;
    } finally {
        sending = false;
        if (session && !session.startsWith('history-')) await openSession(session);
        else document.querySelector('#send').disabled = false;
    }
}
async function dispatch(id) {
    await api('/api/sessions/' + encodeURIComponent(id) + '/dispatch', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({agent:'auto'})});
    await openSession(id);
}
document.querySelector('#input').addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
        event.preventDefault();
        submitText();
    }
});
async function openSettings(){if(timer)clearInterval(timer);session='';document.querySelector('#title').textContent='设置';let d=await api('/api/settings');document.querySelector('#content').innerHTML=`<h2>设置</h2><div class="event"><div class="event-body"><div class="event-title">随身资料库</div>${esc(d.database)}</div></div><div class="event"><div class="event-body"><div class="event-title">可用执行器</div>Codex：${d.codex?'已发现':'未发现'} · ZCode：${d.zcode?'已发现':'未发现'}</div></div><h3>项目与资料边界</h3>${d.projects.map(p=>`<div class="event"><div class="event-body"><b>${esc(p.id)}</b> · ${esc(p.boundary)}<div class="event-title">${esc(p.workspace)}</div></div></div>`).join('')}<h3>导入历史</h3><p>把已选择会话的映射文件放在 U 盘，输入路径后导入。映射会逐项目记录来源和归属。</p><input id="mapping" placeholder="U 盘上的映射 JSON 路径"><button class="send" onclick="importMapping()">导入映射</button><pre id="importResult"></pre>`}
async function importMapping(){let mapping=document.querySelector('#mapping').value;let r=await api('/api/import-map',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mapping})});document.querySelector('#importResult').textContent=JSON.stringify(r,null,2);await load()}
load();
</script></body></html>
'''

class Handler(BaseHTTPRequestHandler):
    database = None
    def log_message(self, *_):
        pass
    def send_json(self, value, status=200):
        data = encode(value).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_POST(self):
        parsed=urlparse(self.path)
        try:
            if parsed.path == '/api/import-map':
                payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                return self.send_json(superai.import_map(self.database,payload['mapping']))
            if parsed.path == '/api/sessions':
                payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                return self.send_json(task_board.create_session(self.database,payload['project'],payload['title'],payload['request']))
            if parsed.path.startswith('/api/sessions/') and parsed.path.endswith('/messages'):
                session_id=parsed.path.split('/')[3];payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                return self.send_json(task_board.add_message(self.database,session_id,payload['text']))
            if parsed.path.startswith('/api/sessions/') and parsed.path.endswith('/dispatch'):
                session_id=parsed.path.split('/')[3];payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                result=task_board.dispatch(self.database,session_id,payload['agent'],payload.get('workspace'))
                result.pop('future',None);return self.send_json(result,202)
            raise UserError('路径不存在')
            length=int(self.headers.get('Content-Length','0'));payload=json.loads(self.rfile.read(length))
            result=superai.note(self.database,payload['project'],'ui-'+__import__('uuid').uuid4().hex,payload['text'])
            return self.send_json(result)
        except (UserError,OSError,ValueError,KeyError,json.JSONDecodeError) as error:self.send_json({'error':str(error)},400)
    def do_GET(self):
        parsed=urlparse(self.path)
        try:
            if parsed.path == '/':
                data=HTML.encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
            if parsed.path == '/api/projects': return self.send_json(superai.projects(self.database))
            if parsed.path == '/api/settings':
                return self.send_json({'database':str(self.database),'projects':superai.projects(self.database)['projects'],'codex':_tools.which('codex'),'zcode':_tools.which('zcode')})
            if parsed.path == '/api/sessions':
                project=parse_qs(parsed.query).get('project',[None])[0]
                return self.send_json(task_board.list_sessions(self.database,project))
            if parsed.path.startswith('/api/sessions/'):
                session_id=parsed.path.split('/')[3]
                return self.send_json(task_board.get_session(self.database,session_id))
            if parsed.path == '/api/overview': return self.send_json(superai.overview(self.database))
            if parsed.path == '/api/history':
                project=parse_qs(parsed.query).get('project',[None])[0]
                if not project: raise UserError('project 参数必填')
                return self.send_json(superai.history(self.database,project))
            if parsed.path == '/api/brief':
                project=parse_qs(parsed.query).get('project',[None])[0]
                if not project: raise UserError('project 参数必填')
                return self.send_json(superai.project_brief(self.database,project))
            raise UserError('路径不存在')
        except (UserError, OSError, ValueError) as error:self.send_json({'error':str(error)},404)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--open-browser', action='store_true')
    parser.add_argument('--mode', choices=('ui', 'mcp', 'cli'), default='ui')
    args, remaining = parser.parse_known_args()
    if args.mode == 'mcp':
        import mcp_server
        sys.argv = [sys.argv[0], str(args.database.expanduser().resolve())]
        mcp_server.main()
        return
    if args.mode == 'cli':
        import superai
        superai.main(['--database', str(args.database.expanduser().resolve()), *remaining])
        return
    Handler.database = args.database.expanduser().resolve()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f'http://{args.host}:{args.port}'
    print(url, flush=True)
    if args.open_browser:
        webbrowser.open(url)
    server.serve_forever()
if __name__=='__main__':main()
