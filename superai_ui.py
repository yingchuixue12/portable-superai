"""Local graphical dashboard for SuperAI's existing application use cases."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import argparse

import superai
from superai_store import UserError, encode

HTML = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SuperAI</title><style>
:root{color-scheme:dark;--bg:#0d1117;--panel:#151b24;--line:#293241;--muted:#94a3b8;--text:#f8fafc;--accent:#8b5cf6;--good:#34d399;--warn:#fbbf24}
*{box-sizing:border-box}body{margin:0;background:linear-gradient(135deg,#0d1117,#171226);color:var(--text);font:15px Inter,system-ui,sans-serif}main{max-width:1180px;margin:auto;padding:34px 24px}.top{display:flex;justify-content:space-between;align-items:end;margin-bottom:24px}.eyebrow{color:#c4b5fd;font-size:12px;letter-spacing:.16em;text-transform:uppercase}.title{font-size:34px;font-weight:750;margin-top:6px}.subtitle{color:var(--muted);margin-top:8px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:16px}.card{background:rgba(21,27,36,.92);border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:0 16px 50px #0003}.card h2{font-size:17px;margin:0 0 15px}.meta{color:var(--muted);font-size:13px}.pill{display:inline-flex;border:1px solid var(--line);border-radius:999px;padding:5px 10px;margin:4px 4px 0 0;font-size:12px}.good{color:var(--good)}.warn{color:var(--warn)}.empty{color:var(--muted);padding:16px 0}.row{display:flex;justify-content:space-between;gap:12px;padding:11px 0;border-bottom:1px solid var(--line)}.row:last-child{border:0}.button{background:var(--accent);color:white;border:0;border-radius:10px;padding:9px 13px;cursor:pointer;font-weight:650}.button.secondary{background:#252d3a}.toolbar{display:flex;gap:10px;align-items:center}.select{background:#111827;color:var(--text);border:1px solid var(--line);border-radius:10px;padding:9px}.error{color:#fda4af}.loading{color:var(--muted)}code{color:#ddd6fe}small{color:var(--muted)}
</style></head><body><main><div class="top"><div><div class="eyebrow">Personal workspace</div><div class="title">SuperAI</div><div class="subtitle">上下文、任务和接手状态在一个窗口里</div></div><div class="toolbar"><select id="project" class="select"></select><button class="button secondary" onclick="refresh()">刷新</button></div></div><section id="app" class="loading">正在读取项目总览…</section></main><script>
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path){const r=await fetch(path);const d=await r.json();if(!r.ok)throw Error(d.error||'读取失败');return d}
function projectCard(p){const x=p.project;return `<article class="card"><h2>${esc(x.id)} <span class="pill">${esc(x.boundary)}</span></h2><div class="meta">${esc(x.workspace)}</div><div class="row"><span>消息</span><b>${x.messageCount}</b></div><div class="row"><span>任务</span><b>${x.runCount}</b></div><div class="row"><span>当前目标</span><span>${p.currentGoal?esc(p.currentGoal.text):'<small>尚未显式确认</small>'}</span></div>${p.pendingChecks.map(i=>`<div class="pill warn">待核查 ${esc(i.reason)}</div>`).join('')}${p.missingResources.map(i=>`<div class="pill error">缺少 ${esc(i.path)}</div>`).join('')}</article>`}
function resources(rows){return `<article class="card"><h2>执行资源</h2>${rows.length?rows.map(r=>`<div class="row"><span><b>${esc(r.attempt)}</b><br><small>${esc(r.outputDir)}</small></span><span class="${r.state==='completed'?'good':'warn'}">${esc(r.state)}${r.workerAlive?' · 运行中':''}</span></div>`).join(''):'<div class="empty">当前没有执行记录</div>'}</article>`}
async function refresh(){const app=document.querySelector('#app');app.innerHTML='<div class="loading">正在读取…</div>';try{const [overview,projects]=await Promise.all([api('/api/overview'),api('/api/projects')]);const select=document.querySelector('#project');select.innerHTML=projects.projects.map(p=>`<option value="${esc(p.id)}">${esc(p.id)}</option>`).join('');app.innerHTML=`<div class="grid">${overview.projects.map(projectCard).join('')}${resources(overview.resources)}<article class="card"><h2>下一步</h2><div class="meta">选择项目后可以打开接手摘要，核对原文来源、缺失资料和未知执行。</div><br><button class="button" onclick="brief()">打开接手摘要</button></article></div>`}catch(e){app.innerHTML=`<div class="card error">${esc(e.message)}</div>`}}
async function brief(){const p=document.querySelector('#project').value;const d=await api('/api/brief?project='+encodeURIComponent(p));const app=document.querySelector('#app');app.innerHTML=`<div class="grid"><article class="card"><h2>${esc(d.project.id)} · 接手摘要</h2><div class="meta">${esc(d.project.workspace)}</div><div class="row"><span>最近要求</span><span>${d.latestRequest?esc(d.latestRequest.text):'暂无'}</span></div><div class="row"><span>当前目标</span><span>${d.currentGoal?esc(d.currentGoal.text):'尚未显式确认'}</span></div><h2>待核查</h2>${d.pendingChecks.length?d.pendingChecks.map(x=>`<div class="pill warn">${esc(x.reason)}</div>`).join(''):'<div class="good">没有待核查项</div>'}</article><article class="card"><h2>缺失资料</h2>${d.missingResources.length?d.missingResources.map(x=>`<div class="row"><span>${esc(x.kind)}</span><code>${esc(x.path)}</code></div>`).join(''):'<div class="good">没有缺失资料</div>'}<br><button class="button secondary" onclick="refresh()">返回总览</button></article></div>`}
refresh();
</script></body></html>'''

class Handler(BaseHTTPRequestHandler):
    database = None
    def log_message(self, *_):
        pass
    def send_json(self, value, status=200):
        data = encode(value).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        parsed=urlparse(self.path)
        try:
            if parsed.path == '/':
                data=HTML.encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
            if parsed.path == '/api/projects': return self.send_json(superai.projects(self.database))
            if parsed.path == '/api/overview': return self.send_json(superai.overview(self.database))
            if parsed.path == '/api/brief':
                project=parse_qs(parsed.query).get('project',[None])[0]
                if not project: raise UserError('project 参数必填')
                return self.send_json(superai.project_brief(self.database,project))
            raise UserError('路径不存在')
        except (UserError, OSError, ValueError) as error:self.send_json({'error':str(error)},404)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--database',type=Path,required=True);parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--port',type=int,default=8765);args=parser.parse_args();Handler.database=args.database.expanduser().resolve();server=ThreadingHTTPServer((args.host,args.port),Handler);print(f'http://{args.host}:{args.port}',flush=True);server.serve_forever()
if __name__=='__main__':main()
