"""Local graphical dashboard for SuperAI's existing application use cases."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import argparse

import superai
from superai_store import UserError, encode

HTML = r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SuperAI 工作台</title><style>
:root{color-scheme:dark;--bg:#111318;--side:#17191f;--panel:#1b1e25;--line:#2b2f38;--text:#f4f4f5;--muted:#9ca3af;--accent:#a78bfa;--green:#86efac}*{box-sizing:border-box}body{margin:0;height:100vh;background:var(--bg);color:var(--text);font:14px Inter,system-ui,sans-serif;overflow:hidden}.shell{display:grid;grid-template-columns:250px 1fr 280px;height:100vh}.side{background:var(--side);padding:18px 12px;border-right:1px solid var(--line)}.brand{font-size:18px;font-weight:750;padding:8px 10px 24px}.brand b{color:var(--accent)}.label{font-size:11px;color:var(--muted);letter-spacing:.1em;padding:10px}.project{padding:10px;border-radius:9px;cursor:pointer}.project:hover,.project.active{background:#292331}.project small{display:block;color:var(--muted);margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.main{display:flex;flex-direction:column}.head{height:62px;border-bottom:1px solid var(--line);padding:0 25px;display:flex;justify-content:space-between;align-items:center}.status{color:var(--green);font-size:12px}.head-actions{display:flex;align-items:center;gap:12px}.model{border:1px solid var(--line);border-radius:7px;padding:6px 9px;color:#d4d4d8;font-size:12px}.new-chat{background:#292331;color:#ddd6fe;border:1px solid #403652;border-radius:7px;padding:7px 10px;font-size:12px}.messages{flex:1;overflow:auto;max-width:820px;width:100%;margin:auto;padding:30px 25px}.message{display:flex;gap:12px;margin:0 0 24px;line-height:1.65}.message:not(.assistant) .body{background:#252934;border-radius:12px;padding:10px 14px}.message.assistant .body{padding-top:2px}.avatar{width:28px;height:28px;border-radius:8px;background:#2e2645;display:grid;place-items:center;flex:none;color:#ddd6fe}.assistant .avatar{background:#173127;color:var(--green)}.body{white-space:pre-wrap}.role{color:var(--muted);font-size:12px;margin-bottom:3px}.empty{height:100%;display:grid;place-items:center;text-align:center;color:var(--muted)}.compose{border-top:1px solid var(--line);padding:14px max(25px,calc((100% - 820px)/2)) 22px}textarea{width:100%;min-height:62px;background:#20242c;color:var(--text);border:1px solid #3a3f4b;border-radius:12px;padding:13px;font:inherit;resize:vertical;outline:0}.bar{display:flex;justify-content:space-between;align-items:center;margin-top:8px;color:var(--muted);font-size:12px}.tools{display:flex;gap:8px;align-items:center}.tool{border:1px solid var(--line);background:#1b1e25;color:#c4b5fd;border-radius:7px;padding:5px 8px;font-size:12px}.button{background:var(--accent);border:0;border-radius:8px;padding:8px 15px;font-weight:700}.right{background:var(--side);border-left:1px solid var(--line);padding:20px 15px}.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;margin-bottom:12px}.row{display:flex;justify-content:space-between;gap:8px;padding:8px 0;border-bottom:1px solid var(--line);font-size:12px}.row:last-child{border:0}.muted{color:var(--muted)}.warn{color:#fcd34d}@media(max-width:900px){.shell{grid-template-columns:210px 1fr}.right{display:none}}@media(max-width:650px){.shell{display:block}.side{height:auto}.side .label,.project{display:none}.messages,.compose{padding-left:16px;padding-right:16px}}
</style></head><body><div class="shell"><aside class="side"><div class="brand">Super<b>AI</b></div><div class="label">项目</div><div id="projects">读取中…</div><div class="label">工作方式</div><div class="project active">对话工作台</div><div class="project">历史上下文</div><div class="project">任务记录</div></aside><section class="main"><header class="head"><b id="title">工作区</b><div class="head-actions"><span class="model">gpt-6.2-sol · low</span><span class="status">● 本机资料库</span><button class="new-chat" onclick="document.querySelector('#input').focus()">新任务</button></div></header><div id="messages" class="messages"><div class="empty">正在读取历史…</div></div><div class="compose"><textarea id="input" placeholder="输入你的任务或问题…"></textarea><div class="bar"><div class="tools"><span class="tool">＋ 上下文</span><span class="tool">只读</span><span>消息会保存到当前项目上下文</span></div><button class="button" onclick="saveMessage()">保存消息</button></div></div></section><aside class="right"><h3>项目状态</h3><div id="info" class="card">选择项目</div><h3>任务</h3><div id="runs" class="card muted">暂无任务</div></aside></div><script>
let current='';const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));async function api(p,o){let r=await fetch(p,o),d=await r.json();if(!r.ok)throw Error(d.error||'请求失败');return d}
async function projects(){let d=await api('/api/projects');document.querySelector('#projects').innerHTML=d.projects.map(p=>`<div class="project ${p.id===current?'active':''}" onclick="selectProject('${esc(p.id)}')">${esc(p.id)}<small>${esc(p.boundary)} · ${p.messageCount} 条消息</small></div>`).join('');if(!current&&d.projects.length)selectProject(d.projects[0].id)}
async function selectProject(id){current=id;document.querySelector('#title').textContent=id;await projects();let [h,b]=await Promise.all([api('/api/history?project='+encodeURIComponent(id)),api('/api/brief?project='+encodeURIComponent(id))]);let box=document.querySelector('#messages');box.innerHTML=h.messages.length?h.messages.map(m=>`<div class="message ${m.role==='assistant'?'assistant':''}"><div class="avatar">${m.role==='assistant'?'AI':'你'}</div><div class="body"><div class="role">${m.role==='assistant'?'SuperAI':'你'} · ${m.source?.startsWith('note:')?'上下文':'历史'}</div>${esc(m.text)}</div></div>`).join(''):'<div class="empty">这个项目还没有消息<br>从下面输入第一条内容</div>';box.scrollTop=box.scrollHeight;document.querySelector('#info').innerHTML=`<div class="row"><span class="muted">归属</span><span>${esc(b.project.boundary)}</span></div><div class="row"><span class="muted">消息</span><span>${b.messageCount}</span></div><div class="row"><span class="muted">目标</span><span>${b.currentGoal?esc(b.currentGoal.text):'<span class="warn">未确认</span>'}</span></div>${b.pendingChecks.map(x=>`<div class="warn" style="padding-top:8px">待核查 · ${esc(x.reason)}</div>`).join('')}`;document.querySelector('#runs').innerHTML=h.runs.length?h.runs.map(r=>`<div class="row"><span>${esc(r.id)}</span><span>${esc(r.state)}</span></div>`).join(''):'暂无任务'}
async function saveMessage(){let box=document.querySelector('#input'),text=box.value.trim();if(!text||!current)return;await api('/api/note',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project:current,text})});box.value='';selectProject(current)}projects();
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
            if parsed.path != '/api/note': raise UserError('路径不存在')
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
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--database',type=Path,required=True);parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--port',type=int,default=8765);args=parser.parse_args();Handler.database=args.database.expanduser().resolve();server=ThreadingHTTPServer((args.host,args.port),Handler);print(f'http://{args.host}:{args.port}',flush=True);server.serve_forever()
if __name__=='__main__':main()
