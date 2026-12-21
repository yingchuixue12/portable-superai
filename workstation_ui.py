"""Self-contained UI embedded in the portable application."""

HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SuperAI 工作站</title>
<style>
:root{color-scheme:dark;--bg:#14161b;--side:#191c22;--panel:#21252d;--line:#30353e;--text:#eceef1;--muted:#9ba3af;--accent:#b5a1ec;--good:#9bd4b2;--warn:#e9bd7c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px Inter,system-ui,sans-serif}
button,textarea,select,input{font:inherit}
button{cursor:pointer;color:inherit}
button:disabled{opacity:.5;cursor:default}
button:focus-visible,a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
[hidden]{display:none!important}
.shell{display:grid;grid-template-columns:auto minmax(0,1fr) auto;height:100dvh;overflow:hidden}
.nav{grid-column:1;grid-row:1;width:255px;background:var(--side);border-right:1px solid var(--line);overflow:auto;padding:18px 12px}
.brand{font-size:19px;font-weight:700;padding:4px 10px 22px}
.brand span{color:var(--accent)}
.nav-button,.task-link{display:block;width:100%;text-align:left;background:transparent;border:0;border-radius:8px;padding:10px;color:var(--text)}
.nav-button:hover,.task-link:hover,.task-link.active{background:#2b2935}
.nav-button.primary{background:#302b3f;margin-bottom:20px}
.label{font-size:12px;color:var(--muted);padding:16px 10px 8px}
.group{margin-bottom:9px}
.group>summary{padding:9px 6px;font-weight:600;cursor:pointer}
.project-group{margin:2px 0 4px 10px}
.project-group>summary{padding:8px 4px;color:var(--muted);cursor:pointer;overflow-wrap:anywhere}
.task-link{font-size:13px;padding:9px 10px 9px 18px;overflow-wrap:anywhere}
.task-link small{display:block;color:var(--muted);font-size:11px;margin-top:5px}
.center{grid-column:2;grid-row:1;display:flex;flex-direction:column;min-width:0;min-height:0}
.head{height:62px;flex-shrink:0;display:flex;align-items:center;gap:12px;padding:0 18px;border-bottom:1px solid var(--line)}
.head-title{flex:1;min-width:0;text-overflow:ellipsis;overflow:hidden;white-space:nowrap;font-weight:600}
.icon-button{background:transparent;border:1px solid var(--line);border-radius:7px;padding:7px 9px;font-size:12px;color:var(--muted);flex-shrink:0}
.icon-button:hover,.icon-button[aria-expanded="true"]{background:var(--panel);color:var(--text)}
.content{flex:1;min-height:0;overflow:auto;padding:28px clamp(18px,4vw,56px)}
.empty{max-width:520px;margin:15vh auto;color:var(--muted);line-height:1.8}
.empty h1{font-size:24px;font-weight:600;color:var(--text);margin-bottom:10px}
.task-meta{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:26px;color:var(--muted);font-size:12px}
.tag{border:1px solid var(--line);border-radius:6px;padding:5px 8px}
.event{margin:0 0 26px;line-height:1.7;overflow-wrap:anywhere}
.event-title{color:var(--muted);font-size:12px;margin:0 0 9px}
.event.user .text{background:var(--panel);border-radius:13px;padding:13px 16px;white-space:pre-wrap}
.event.system{color:var(--muted);font-size:13px;padding-left:12px;border-left:2px solid var(--line)}
.text{line-height:1.75;overflow-wrap:anywhere}
.text>:first-child{margin-top:0}.text>:last-child{margin-bottom:0}
.text h1{font-size:22px}.text h2{font-size:19px}.text h3{font-size:16px}
.text p{margin:0 0 14px}.text ul,.text ol{padding-left:23px}.text li{margin:5px 0}
.text a{color:#c6b8f0;text-decoration:underline;text-underline-offset:3px}
.text pre{background:#101216;border:1px solid var(--line);border-radius:9px;padding:14px;overflow:auto;max-width:100%}
.text code{font:12px 'IBM Plex Mono',monospace;background:#282b34;padding:2px 5px;border-radius:4px}
.text pre code{background:transparent;padding:0;line-height:1.7}
.text table{border-collapse:collapse;display:block;overflow:auto;max-width:100%;margin:16px 0;font-size:13px}
.text th,.text td{border:1px solid var(--line);padding:9px 12px;text-align:left;min-width:90px}
.text th{background:var(--panel)}
.text blockquote{margin-left:0;padding-left:14px;border-left:3px solid var(--accent);color:var(--muted)}
.text hr{border:0;border-top:1px solid var(--line);margin:20px 0}
details.technical{font-size:12px;color:var(--muted);margin-top:9px}
details.technical summary{cursor:pointer}
details.technical pre{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6;font:inherit}
.right{grid-column:3;grid-row:1;width:clamp(350px,36vw,550px);display:flex;flex-direction:column;min-height:0;min-width:0;background:#181b21;border-left:1px solid var(--line)}
.right .head{justify-content:space-between}
.station-feed{flex:1;min-height:0;overflow:auto;padding:24px 22px}
.station-welcome{color:var(--muted);line-height:1.8;margin:6vh 0 28px}
.station-welcome h2{color:var(--text);font-size:22px;font-weight:600}
.composer{flex-shrink:0;border-top:1px solid var(--line);padding:14px 18px}
.inputbox{border:1px solid #414754;border-radius:12px;background:var(--panel);padding:12px}
textarea{width:100%;min-height:72px;max-height:200px;resize:vertical;border:0;outline:0;background:transparent;color:var(--text);line-height:1.6}
.controls{display:flex;gap:10px;align-items:center;justify-content:space-between;margin-top:9px;flex-wrap:wrap}
select,input{background:#1a1d24;border:1px solid var(--line);border-radius:6px;padding:7px;color:var(--text);max-width:100%;min-width:0}
select{max-width:65%;font-size:12px}
.send{background:var(--accent);border:0;border-radius:7px;color:#20192e;padding:8px 13px;font-weight:600}
.hint{font-size:11px;color:var(--muted);padding-top:8px}
.error{color:#f2a6ae;font-size:12px;line-height:1.6;margin-top:7px;overflow-wrap:anywhere}
.task-card{display:block;text-decoration:none;color:var(--text);border:1px solid #454052;background:#24232e;border-radius:10px;padding:13px;margin:12px 0;cursor:pointer}
.task-card:hover{border-color:var(--accent)}
.task-card>a{display:block;color:inherit;text-decoration:none}.receipt-details{margin-top:10px;font-size:12px}.receipt-details>summary{cursor:pointer;color:var(--good)}.receipt-details>.text{padding-top:12px}
.task-card strong{display:block;font-size:13px;line-height:1.6}
.task-card small{display:block;color:var(--muted);font-size:11px;margin-top:6px;line-height:1.6}
.task-card .receipt{color:var(--good);margin-top:9px;font-size:12px}
.card{border:1px solid var(--line);border-radius:9px;padding:16px;margin:14px 0;line-height:1.8;overflow-wrap:anywhere}
.panel-backdrop{display:none}
@media(max-width:1100px){
 .nav{width:220px}
 .right{width:360px}
 .content{padding:24px 20px}
}
@media(max-width:950px){
 .shell{grid-template-columns:auto minmax(0,1fr)}
 .right{position:fixed;z-index:4;right:0;top:62px;bottom:0;width:min(460px,100vw);box-shadow:0 10px 40px #0008}
 .panel-backdrop:not([hidden]){display:block;position:fixed;inset:62px 0 0;background:#0007;z-index:2;border:0}
}
@media(max-width:650px){
 .shell{grid-template-columns:minmax(0,1fr)}
 .center{grid-column:1}
 .nav{position:fixed;top:62px;bottom:0;left:0;z-index:4;width:min(290px,85vw);box-shadow:0 10px 40px #0008}
 .head{padding:0 12px;gap:8px}
 .right{width:100vw}
 .station-feed{padding:20px 16px}
 .content{padding:20px 16px}
}
</style>
</head>
<body>
<div class="shell">
 <aside class="nav" id="left-panel" aria-label="执行端、项目与任务">
  <div class="brand">Super<span>AI</span></div>
  <button class="nav-button primary" id="open-station">统一工作站</button>
  <div class="label">任务</div>
  <div id="task-navigation"></div>
  <div class="label">全局进度</div>
  <div id="overview" class="hint" style="padding:0 10px"></div>
  <button class="nav-button" id="settings-button" style="margin-top:20px">设置</button>
 </aside>
 <section class="center">
  <header class="head">
   <button class="icon-button" id="left-toggle" aria-controls="left-panel" aria-expanded="true">左侧栏</button>
   <div class="head-title" id="title">任务</div>
   <button class="icon-button" id="right-toggle" aria-controls="right-panel" aria-expanded="true">SuperAI 工作站</button>
  </header>
  <main class="content" id="content">
   <div class="empty"><h1>你的任务工作区</h1>在右侧和 SuperAI 讨论需求。派出的任务会显示在左侧，点击任务卡片即可查看进展和回执。</div>
  </main>
  <div class="composer" id="task-composer" hidden>
   <div class="inputbox">
    <textarea id="task-input" aria-label="补充受管任务要求" placeholder="通过 SuperAI 补充这个任务的要求…"></textarea>
    <div class="controls"><span class="hint">消息会作为 SuperAI 的下一次派单</span><button class="send" id="task-send">发送</button></div>
    <div class="hint">Enter 发送 · Shift+Enter 换行</div><div id="task-error" class="error" role="alert"></div>
   </div>
  </div>
 </section>
 <aside class="right" id="right-panel" aria-label="SuperAI 统一工作站">
  <header class="head"><strong>SuperAI</strong><span class="hint" id="station-status">统一工作站</span></header>
  <div class="station-feed" id="station-feed"></div>
  <div class="composer">
   <div class="inputbox">
    <textarea id="station-input" aria-label="给 SuperAI 的消息" placeholder="告诉 SuperAI 你想做什么…"></textarea>
    <div class="controls"><select id="project-select" aria-label="任务项目"><option value="">自动选择项目</option></select><button class="send" id="station-send">发送</button></div>
    <div class="hint">Enter 发送 · Shift+Enter 换行</div><div class="error" id="station-error" role="alert"></div>
   </div>
  </div>
 </aside>
 <button class="panel-backdrop" id="panel-backdrop" aria-label="关闭侧栏" hidden></button>
</div>
<script>
const $ = selector => document.querySelector(selector);
const states = {planned:'待派发',running:'执行中',blocked:'需要处理',completed:'已完成',failed:'执行失败',history:'导入历史',planning:'正在安排',dispatching:'正在派单',ready:'已回复'};
const agents = {codex:'Codex',zcode:'ZCode',unassigned:'待选择执行端'};
const kinds = {'user-message':'SuperAI 派单','superai-plan':'执行安排','dispatch-requested':'已派发','agent-result':'执行回执','agent-failure':'执行失败','execution-unknown':'状态待核对','executor-unavailable':'执行端暂不可用','collection-receipt':'结果已收取','collection-failure':'收取失败','imported-message':'导入历史'};
const esc = value => String(value ?? '').replace(/[&<>"']/g, character => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[character]));
let tasks = [], projects = [], station = {turns:[]}, selected = '', taskBusy = false, stationBusy = false;
let requestToken = null, requestText = '', requestProject = null;
let stationSignature = '', taskSignature = '', refreshing = false;
const compact = window.matchMedia('(max-width: 950px)');
const mobile = window.matchMedia('(max-width: 650px)');
const panels = {left:!mobile.matches,right:!compact.matches};
try {
 const saved = JSON.parse(localStorage.getItem('superai.panels'));
 if (saved && !compact.matches) for (const side of ['left','right']) if (typeof saved[side] === 'boolean') panels[side] = saved[side];
} catch {}
function renderPanels() {
 for (const side of ['left','right']) {
  $('#' + side + '-panel').hidden = !panels[side];
  $('#' + side + '-toggle').setAttribute('aria-expanded', String(panels[side]));
 }
 $('#panel-backdrop').hidden = !(compact.matches && panels.right || mobile.matches && panels.left);
}
function togglePanel(side) {
 panels[side] = !panels[side];
 if (mobile.matches && panels[side]) panels[side === 'left' ? 'right' : 'left'] = false;
 if (!compact.matches) try {localStorage.setItem('superai.panels', JSON.stringify(panels));} catch {}
 renderPanels();
}
function closeOverlays() {
 if (compact.matches) panels.right = false;
 if (mobile.matches) panels.left = false;
 renderPanels();
}
async function api(path, payload) {
 const options = payload === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)};
 const response = await fetch(path, options);
 const data = await response.json();
 if (!response.ok) throw Error(data.error || '请求未完成');
 return data;
}
function technical(text) {
 return text ? `<details class="technical"><summary>技术详情</summary><pre>${esc(text)}</pre></details>` : '';
}
function renderEvent(event, executor) {
 const user = event.kind === 'user-message' || event.kind === 'imported-message' && event.actor === 'user';
 const reply = event.kind === 'agent-result' || event.kind === 'imported-message' && !user;
 const summaries = {'agent-failure':'执行端没有正常完成这次任务。','execution-unknown':'执行状态待核对，原任务记录已保留。','executor-unavailable':'任务已记录，暂时无法启动执行端。','collection-receipt':'执行结果和引用已保存。','collection-failure':'执行回复已返回，结果收取需要处理。'};
 const label = user ? 'SuperAI → ' + (agents[event.agent || executor] || '执行端') : reply ? (agents[event.agent?.toLowerCase()] || event.agent || '执行端') + ' → SuperAI' : 'SuperAI · 系统消息';
 const body = summaries[event.kind] || event.body;
 const rendered = reply && event.bodyHtml ? event.bodyHtml : esc(body);
 const details = [summaries[event.kind] ? event.body : '', event.reference].filter(Boolean).join('\n\n');
 return `<article class="event ${user?'user':reply?'agent':'system'}"><div class="event-title">${esc(label)} · ${esc(kinds[event.kind] || event.kind)}</div><div class="text">${rendered}</div>${technical(details)}</article>`;
}
function taskCard(task) {
 const receipt = task.receipt?.state === 'completed' ? `<details class="receipt-details"><summary>执行回执已返回${task.receipt.collection ? ' · 已收取' : ''}</summary><div class="text">${task.receipt.answerHtml || esc(task.receipt.answer)}</div></details>` : '';
 return `<div class="task-card"><a href="#task=${encodeURIComponent(task.sessionId)}" data-task-id="${esc(task.sessionId)}"><strong>${esc(task.title)} ↗</strong><small>${esc(agents[task.agent] || task.agent)} · ${esc(task.project)} · ${esc(states[task.status] || task.status)}</small></a>${receipt}</div>`;
}
function renderNavigation() {
 const groups = new Map();
 for (const task of tasks) {
  if (!groups.has(task.agent)) groups.set(task.agent, new Map());
  const projects = groups.get(task.agent);
  if (!projects.has(task.project)) projects.set(task.project, []);
  projects.get(task.project).push(task);
 }
 const expanded = new Map([...document.querySelectorAll('#task-navigation details')].map(node => [node.dataset.group,node.open]));
 $('#task-navigation').innerHTML = [...groups].map(([agent, grouped]) => `<details class="group" data-group="${esc(agent)}" ${expanded.get(agent)===false?'':'open'}><summary>${esc(agents[agent] || agent)}</summary>${[...grouped].map(([project, entries]) => {
  const key = agent + '/' + project;
  return `<details class="project-group" data-group="${esc(key)}" ${expanded.get(key)===false?'':'open'}><summary>${esc(project)}</summary>${entries.map(task=>`<button class="task-link ${selected===task.sessionId?'active':''}" data-task-id="${esc(task.sessionId)}">${esc(task.title)}<small>${esc(states[task.status] || task.status)}</small></button>`).join('')}</details>`;
 }).join('')}</details>`).join('') || '<div class="hint" style="padding:8px 10px">派出的任务会显示在这里</div>';
 $('#overview').textContent = `${tasks.filter(task=>task.status==='running').length} 项执行中 · ${tasks.filter(task=>['blocked','failed'].includes(task.status)).length} 项需处理`;
}
function renderStation() {
 const signature = JSON.stringify(station);
 if (signature === stationSignature) return;
 stationSignature = signature;
 const feed = $('#station-feed');
 const nearBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 90;
 const previousTop = feed.scrollTop;
 feed.innerHTML = station.turns.map(turn => `<article class="event user"><div class="event-title">你</div><div class="text">${esc(turn.request)}</div></article><article class="event agent"><div class="event-title">SuperAI · ${esc(states[turn.state] || turn.state)}</div><div class="text">${turn.replyHtml || esc(turn.reply || '正在结合已有记录安排…')}</div>${(turn.tasks || []).map(taskCard).join('')}${technical(turn.diagnostic)}</article>`).join('') || '<div class="station-welcome"><h2>今天要推进什么？</h2>在这里讨论需求、安排任务。SuperAI 会结合已有记录选择执行端，并把任务卡片和回执带回这里。</div>';
 feed.scrollTop = nearBottom ? feed.scrollHeight : previousTop;
 const busy = station.turns.some(turn=>['planning','dispatching'].includes(turn.state));
 $('#station-status').textContent = busy ? '正在安排…' : '统一工作站';
 $('#station-send').disabled = stationBusy || busy;
 $('#station-send').textContent = busy ? '正在安排…' : '发送';
}
async function openTask(id, updateHash=true) {
 selected = id;
 if (updateHash) history.replaceState(null,'','#task=' + encodeURIComponent(id));
 taskSignature = '';
 if (mobile.matches) closeOverlays();
 await refreshTask();
 renderNavigation();
}
async function refreshTask() {
 if (!selected) return;
 const id = selected;
 const current = await api('/api/sessions/' + encodeURIComponent(id));
 if (selected !== id) return;
 const signature = JSON.stringify(current);
 if (signature === taskSignature) return;
 taskSignature = signature;
 $('#title').textContent = current.title;
 const metadata = tasks.find(task=>task.sessionId===id);
 const visibleEvents = current.events.filter(event=>!['superai-plan','dispatch-requested','collection-receipt'].includes(event.kind));
 const transportEvents = current.events.filter(event=>['superai-plan','dispatch-requested','collection-receipt'].includes(event.kind));
 const content = $('#content');
 const nearBottom = content.scrollHeight - content.scrollTop - content.clientHeight < 90;
 const previousTop = content.scrollTop;
 content.innerHTML = `<div class="task-meta"><span class="tag">${esc(agents[metadata?.agent] || '受管任务')}</span><span class="tag">${esc(current.project)}</span><span class="tag">${esc(states[current.status] || current.status)}</span></div>${visibleEvents.map(event=>renderEvent(event,metadata?.agent)).join('')}${transportEvents.length ? `<details class="technical"><summary>派单与收取记录</summary>${transportEvents.map(event=>renderEvent(event,metadata?.agent)).join('')}</details>` : ''}`;
 content.scrollTop = nearBottom ? content.scrollHeight : previousTop;
 $('#task-composer').hidden = current.status === 'history';
 $('#task-send').disabled = taskBusy || current.status === 'running';
 $('#task-send').textContent = current.status === 'running' ? '执行中…' : '发送';
}
async function refresh() {
 if (refreshing) return;
 refreshing = true;
 try {
  const [managed, workstation] = await Promise.all([api('/api/managed-tasks'),api('/api/workstation')]);
  tasks = managed.tasks;
  station = workstation;
  renderNavigation();
  renderStation();
  await refreshTask();
 } catch (error) {$('#station-error').textContent = error.message;}
 finally {refreshing = false;}
}
async function sendStation() {
 const input = $('#station-input');
 const text = input.value.trim();
 if (!text || stationBusy || $('#station-send').disabled) return;
 stationBusy = true;
 $('#station-send').disabled = true;
 $('#station-error').textContent = '';
 const project = $('#project-select').value || null;
 if (!requestToken || requestText !== text || requestProject !== project) {
  requestToken = crypto.randomUUID(); requestText = text; requestProject = project;
 }
 try {
  await api('/api/workstation/messages',{requestId:requestToken,text,project});
  input.value = '';
  requestToken = null;
  await refresh();
 } catch (error) {$('#station-error').textContent = error.message;}
 finally {
  stationBusy = false;
  stationSignature = '';
  renderStation();
 }
}
async function sendTask() {
 const input = $('#task-input');
 const text = input.value.trim();
 if (!selected || !text || taskBusy || $('#task-send').disabled) return;
 taskBusy = true;
 $('#task-send').disabled = true;
 $('#task-error').textContent = '';
 try {
  const id = selected;
  await api('/api/sessions/' + encodeURIComponent(id) + '/messages',{text});
  input.value = '';
  const agent = tasks.find(task=>task.sessionId===id)?.agent || 'auto';
  await api('/api/sessions/' + encodeURIComponent(id) + '/dispatch',{agent:agent==='unassigned'?'auto':agent});
  await refresh();
 } catch (error) {$('#task-error').textContent = error.message;}
 finally {
  taskBusy = false;
  taskSignature = '';
  await refreshTask();
 }
}
function bindSend(inputId, buttonId, submit) {
 $(inputId).addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
   event.preventDefault(); submit();
  }
 });
 $(buttonId).addEventListener('click',submit);
}
async function openSettings() {
 selected = ''; taskSignature = '';
 history.replaceState(null,'',location.pathname);
 $('#title').textContent = '设置';
 $('#task-composer').hidden = true;
 const settings = await api('/api/settings');
 const history = await api('/api/sessions');
 $('#content').innerHTML = `<h2>设置</h2><div class="card"><strong>随身资料库</strong><p>${esc(settings.database)}</p><strong>执行端</strong><p>Codex ${settings.codex?'已发现':'未配置'} · ZCode ${settings.zcode?'已发现':'未配置'}</p></div><h3>项目与归属</h3>${settings.projects.map(project=>`<div class="card"><strong>${esc(project.id)}</strong> · ${esc(project.boundary)}<div class="hint">${esc(project.workspace)}</div></div>`).join('')}<h3>导入历史资料</h3><div class="card"><input id="mapping" aria-label="导入映射路径" placeholder="映射 JSON 文件路径"><button class="icon-button" id="import-button">导入</button><pre id="import-result"></pre></div><details><summary>已导入的历史会话</summary>${history.sessions.filter(item=>item.status==='history').map(item=>`<button class="task-link" data-task-id="${esc(item.id)}">${esc(item.title)}</button>`).join('')}</details>`;
 $('#import-button').addEventListener('click',async()=>{
  try {
   const result = await api('/api/import-map',{mapping:$('#mapping').value});
   $('#import-result').textContent = JSON.stringify(result,null,2);
  } catch(error) {$('#import-result').textContent = error.message;}
 });
 if (mobile.matches) closeOverlays();
}
$('#left-toggle').addEventListener('click',()=>togglePanel('left'));
$('#right-toggle').addEventListener('click',()=>togglePanel('right'));
$('#panel-backdrop').addEventListener('click',closeOverlays);
$('#open-station').addEventListener('click',()=>{
 panels.right = true;
 if (mobile.matches) panels.left = false;
 renderPanels(); $('#station-input').focus();
});
$('#settings-button').addEventListener('click',()=>openSettings().catch(error=>{$('#station-error').textContent=error.message;}));
document.addEventListener('click',event=>{
 const link = event.target.closest('[data-task-id]');
 if (link) {event.preventDefault();openTask(link.dataset.taskId).catch(error=>{$('#station-error').textContent=error.message;});}
});
document.addEventListener('keydown',event=>{if(event.key==='Escape')closeOverlays();});
compact.addEventListener('change',()=>{if(compact.matches)panels.right=false;renderPanels();});
mobile.addEventListener('change',()=>{if(mobile.matches)panels.left=false;renderPanels();});
bindSend('#station-input','#station-send',sendStation);
bindSend('#task-input','#task-send',sendTask);
renderPanels();
async function initialize() {
 if (new URLSearchParams(location.search).get('view') === 'workstation') {panels.right=true;if(mobile.matches)panels.left=false;renderPanels();}
 const response = await api('/api/projects');
 projects = response.projects;
 $('#project-select').innerHTML += projects.map(project=>`<option value="${esc(project.id)}">${esc(project.id)}</option>`).join('');
 await refresh();
 const target = new URLSearchParams(location.hash.slice(1)).get('task');
 if (target) await openTask(target,false);
}
initialize().catch(error=>{$('#station-error').textContent=error.message;});
setInterval(refresh,1800);
</script>
</body>
</html>
'''
