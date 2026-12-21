import json,os,subprocess,sys,tempfile,time,urllib.request,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import superai
class UiTests(unittest.TestCase):
 def test_session_indexed_task_timeline_and_missing_executor(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);db=root/'db';ws=root/'ws';ws.mkdir();superai.register(db,'demo',ws,'personal')
   env=os.environ.copy();env['PATH']=''
   p=subprocess.Popen([sys.executable,'superai_ui.py','--database',str(db),'--port','18765'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
   try:
    line=p.stdout.readline().strip();self.assertEqual(line,'http://127.0.0.1:18765')
    page=urllib.request.urlopen(line,timeout=5).read().decode();self.assertIn('全局进度',page);self.assertIn('会话',page)
    request=urllib.request.Request(line+'/api/sessions',data=json.dumps({'project':'demo','title':'缺工具演示','request':'检查没有 Codex 时如何表示执行缺项'},ensure_ascii=False).encode(),headers={'Content-Type':'application/json'},method='POST')
    session=json.loads(urllib.request.urlopen(request,timeout=5).read());self.assertEqual(session['status'],'planned')
    dispatch=urllib.request.Request(line+f"/api/sessions/{session['id']}/dispatch",data=json.dumps({'agent':'codex'}).encode(),headers={'Content-Type':'application/json'},method='POST')
    self.assertEqual(urllib.request.urlopen(dispatch,timeout=5).status,202)
    for _ in range(30):
     current=json.loads(urllib.request.urlopen(line+'/api/sessions/'+session['id'],timeout=5).read())
     if current['status']=='blocked':break
     time.sleep(.05)
    self.assertEqual(current['status'],'blocked')
    self.assertEqual([event['kind'] for event in current['events']],['user-message','superai-plan','dispatch-requested','executor-unavailable'])
    self.assertIn('找不到 codex CLI',current['events'][-1]['body'])
   finally:p.terminate();p.wait(timeout=5);p.stdout.close();p.stderr.close()
if __name__=='__main__':unittest.main()
