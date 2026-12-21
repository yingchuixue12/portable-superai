import json,subprocess,sys,tempfile,urllib.request,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import superai
class UiTests(unittest.TestCase):
 def test_local_dashboard_and_api(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);db=root/'db';ws=root/'ws';ws.mkdir();superai.register(db,'demo',ws,'personal');superai.note(db,'demo','goal','图形界面演示')
   p=subprocess.Popen([sys.executable,'superai_ui.py','--database',str(db),'--port','18765'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
   try:
    line=p.stdout.readline().strip();self.assertEqual(line,'http://127.0.0.1:18765')
    page=urllib.request.urlopen(line,timeout=5).read().decode();self.assertIn('SuperAI',page);self.assertIn('Personal workspace',page)
    data=json.loads(urllib.request.urlopen(line+'/api/overview',timeout=5).read());self.assertEqual(data['projects'][0]['project']['id'],'demo')
   finally:p.terminate();p.wait(timeout=5)
if __name__=='__main__':unittest.main()
