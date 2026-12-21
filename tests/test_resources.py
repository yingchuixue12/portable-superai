from contextlib import redirect_stdout
import io, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import superai
class ResourceTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory(prefix='superai resources ');self.addCleanup(t.cleanup);self.root=Path(t.name);self.db=self.root/'db';self.ws=self.root/'ws';self.ws.mkdir();superai.register(self.db,'demo',self.ws,'personal')
 def cli(self,*args):
  out=io.StringIO()
  with redirect_stdout(out):code=superai.main(['--database',str(self.db),*args])
  return code,json.loads(out.getvalue())
 def test_resources_are_read_only_and_reconcile_all_replays_receipt(self):
  def ext(command,**kwargs):Path(command[command.index('-o')+1]).write_text('OK');return __import__('subprocess').CompletedProcess(command,0)
  with patch.object(superai.shutil,'which',return_value='codex'),patch.object(superai.subprocess,'run',side_effect=ext):
   code,done=self.cli('run','--project','demo','--attempt','done','--task','Synthetic task')
  self.assertEqual(code,0); before=superai.inspect(self.db,'done'); code,inventory=self.cli('resources');self.assertEqual(code,0);item=inventory['resources'][0];self.assertTrue(item['directoryExists']);self.assertTrue(item['residual']);self.assertTrue(Path(item['outputDir']).is_dir());self.assertEqual(superai.inspect(self.db,'done'),before)
  code,report=self.cli('reconcile-all');self.assertEqual(code,0);self.assertEqual(report['results'][0]['answer'],'OK')
 def test_unknown_resource_and_stopped_residual_are_visible(self):
  with patch.object(superai.shutil,'which',return_value='codex'):superai.prepare_run(self.db,'demo','unknown','Long')
  code,inventory=self.cli('resources','--attempt','unknown');self.assertEqual(code,0);self.assertTrue(inventory['resources'][0]['residual']);self.assertEqual(inventory['resources'][0]['state'],'unknown')
if __name__=='__main__':unittest.main()
