import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import superai,task_board
class TaskBoardTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.db=Path(t.name)/'db';self.ws=Path(t.name)/'ws';self.ws.mkdir();superai.register(self.db,'demo',self.ws,'personal')
 def test_conversation_dispatch_event_and_result_are_durable(self):
  s=task_board.create_session(self.db,'demo','First task','Read synthetic input')
  with patch.object(superai.shutil,'which',return_value=None):
   started=task_board.dispatch(self.db,s['id'],'codex')
   started['future'].result(timeout=5)
  result=task_board.get_session(self.db,s['id'])
  self.assertEqual(result['status'],'blocked')
  self.assertEqual([e['kind'] for e in result['events']],['user-message','superai-plan','dispatch-requested','executor-unavailable'])
  self.assertIn('找不到 codex CLI',result['events'][-1]['body'])
 def test_session_new_message_versions_plan_and_rejects_duplicate_active(self):
  s=task_board.create_session(self.db,'demo','First task','Initial request')
  newer=task_board.add_message(self.db,s['id'],'Corrected request')
  self.assertEqual(newer['plan_version'],2)
  self.assertEqual(newer['events'][-1]['kind'],'user-message')
  with patch.object(superai.shutil,'which',return_value=None):
   task_board.dispatch(self.db,s['id'],'codex')['future'].result(timeout=5)
  self.assertEqual(task_board.get_session(self.db,s['id'])['status'],'blocked')
 def test_completed_agent_turn_and_collect_receipt_are_visible_in_same_session(self):
  import subprocess
  def external(command,**kwargs):
   Path(command[command.index('-o')+1]).write_text('SYNTHETIC_RESULT',encoding='utf-8')
   return subprocess.CompletedProcess(command,0)
  s=task_board.create_session(self.db,'demo','可追溯任务','Read synthetic input')
  with patch.object(superai.shutil,'which',return_value='codex'),patch.object(superai.subprocess,'run',side_effect=external):
   task_board.dispatch(self.db,s['id'],'codex')['future'].result(timeout=5)
  result=task_board.get_session(self.db,s['id'])
  self.assertEqual(result['status'],'completed')
  kinds=[e['kind'] for e in result['events']]
  self.assertEqual(kinds,['user-message','superai-plan','dispatch-requested','agent-result','collection-receipt'])
  self.assertIn('SYNTHETIC_RESULT',result['events'][-2]['body'])
  self.assertIn('manifest',result['events'][-1]['body'])
 def test_imported_codex_history_appears_as_readable_session(self):
  source=self.ws/'rollout.jsonl'
  source.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in [
   {'type':'session_meta','payload':{'id':'imported-turn'}},
   {'type':'event_msg','timestamp':'2026-12-21T00:00:00Z','payload':{'type':'user_message','message':'历史里的工作要求'}},
   {'type':'event_msg','timestamp':'2026-12-21T00:00:01Z','payload':{'type':'agent_message','message':'历史里的回答'}}]),encoding='utf-8')
  superai.import_codex(self.db,'demo',[source])
  sessions=task_board.list_sessions(self.db,'demo')['sessions']
  imported=next(item for item in sessions if item['id']=='history-imported-turn')
  self.assertEqual(imported['status'],'history')
  self.assertEqual([event['actor'] for event in imported['events']],['user','assistant'])
  self.assertIn('rollout.jsonl:2',imported['events'][0]['reference'])
if __name__=='__main__':unittest.main()
