"""Stop request, confirmation, late receipt and corrected retry behavior."""
from contextlib import redirect_stdout
import io, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import superai
import codex_executor

class StopTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='superai stop ');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve();self.db=self.root/'context.db';self.workspace=self.root/'workspace';self.workspace.mkdir()
        superai.register(self.db,'demo',self.workspace,'personal')
    def cli(self,*args):
        out=io.StringIO()
        with redirect_stdout(out): code=superai.main(['--database',str(self.db),*args])
        return code,json.loads(out.getvalue())
    def reserve(self, attempt='A'):
        with patch.object(superai.shutil,'which',return_value='codex'):
            superai.prepare_run(self.db,'demo',attempt,'Synthetic long task')
        return superai.inspect(self.db,attempt)
    def test_stop_request_is_idempotent_and_confirmation_releases_scope(self):
        record=self.reserve();
        with superai.database(self.db) as db: db.execute("UPDATE runs SET execution=? WHERE id=?",(json.dumps({'workerPid':999999}), 'A'))
        code,requested=self.cli('stop','--attempt','A','--reason','用户纠正任务')
        self.assertEqual(code,0);self.assertEqual(requested['resources'],'retained-until-confirmed');self.assertIn(requested['stopMethod'],('unavailable','taskkill'))
        self.assertEqual(self.cli('stop','--attempt','A','--reason','用户纠正任务'),(code,requested))
        self.assertEqual(self.cli('confirm-stopped','--attempt','A','--evidence','pid 不存在，完成回执不存在')[0],0)
        stopped=superai.inspect(self.db,'A');self.assertEqual(stopped['state'],'stopped');self.assertEqual(stopped['stop_evidence'],'pid 不存在，完成回执不存在')
        with self.assertRaises(superai.UserError): superai.finish_run(self.db,'A',{'attempt':'A','promptHash':record['prompt_hash'],'state':'failed','answer':None,'answerHash':'a'*64,'diagnostic':'late'})
    def test_confirmation_does_not_release_while_process_alive(self):
        record=self.reserve();
        with superai.database(self.db) as db: db.execute("UPDATE runs SET execution=? WHERE id=?",(json.dumps({'workerPid':os.getpid()}), 'A'))
        with patch.object(codex_executor.os, 'kill'):
            superai.request_stop(self.db,'A','test')
        with self.assertRaises(superai.UserError): superai.confirm_stopped(self.db,'A','same process still alive')
        self.assertEqual(superai.inspect(self.db,'A')['state'],'unknown')
    def test_corrected_attempt_after_stop_keeps_old_record_and_runs_new_task(self):
        self.reserve('old')
        superai.request_stop(self.db,'old','改派')
        superai.confirm_stopped(self.db,'old','old worker absent')
        calls=[]
        def external(command,**kwargs):
            calls.append(command);Path(command[command.index('-o')+1]).write_text('CORRECTED_OK',encoding='utf-8');return subprocess.CompletedProcess(command,0)
        with patch.object(superai.shutil,'which',return_value='codex'),patch.object(superai.subprocess,'run',side_effect=external):
            new=superai.run(self.db,'demo','new','Corrected task')
        self.assertEqual(new['state'],'completed');self.assertEqual(new['answer'],'CORRECTED_OK');self.assertEqual(superai.inspect(self.db,'old')['state'],'stopped');self.assertEqual(len(calls),1)
    def test_invalid_stop_requests_do_not_create_records(self):
        self.assertEqual(self.cli('stop','--attempt','missing','--reason','x')[0],2)
        self.assertEqual(superai.history(self.db,'demo')['runs'],[])
        record=self.reserve('done');
        with superai.database(self.db) as db: db.execute("UPDATE runs SET state='completed',answer='ok',diagnostic='done' WHERE id='done'")
        self.assertEqual(self.cli('stop','--attempt','done','--reason','late')[0],2)

if __name__=='__main__': unittest.main()
