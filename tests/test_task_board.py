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
 def test_history_only_session_can_chat_without_activating_source_project(self):
  import subprocess
  from superai_store import database
  with database(self.db) as db:
   db.execute("UPDATE projects SET mode='history-only' WHERE id='demo'")
  superai.note(self.db, 'demo', 'chat-context', 'Remember the synthetic label ORCHID.')
  prompts = []
  def external(command, **kwargs):
   prompts.append(kwargs['input'])
   self.assertNotEqual(Path(kwargs['cwd']), self.ws)
   self.assertIn('.conversations', str(kwargs['cwd']))
   Path(command[command.index('-o') + 1]).write_text('ORCHID', encoding='utf-8')
   return subprocess.CompletedProcess(command, 0)
  current = task_board.create_session(self.db, 'demo', '历史问答', 'What label did I ask you to remember?')
  with patch.object(superai.shutil, 'which', return_value='codex'), patch.object(superai.subprocess, 'run', side_effect=external):
   task_board.dispatch(self.db, current['id'], 'codex')['future'].result(timeout=5)
  result = task_board.get_session(self.db, current['id'])
  self.assertEqual(result['status'], 'completed')
  self.assertEqual(result['events'][-2]['body'], 'ORCHID')
  self.assertIn('ORCHID', prompts[0])
  self.assertIn('isolated chat workspace', prompts[0])
  self.assertIn('appear separately as system messages', prompts[0])
  run_record = superai.inspect(self.db, 'run-' + current['id'].removeprefix('session-') + '-1')
  self.assertEqual(run_record['context_selection']['intent']['originalRequest'], current['request'])
  self.assertEqual(superai.projects(self.db)['projects'][0]['mode'], 'history-only')
  with self.assertRaisesRegex(superai.UserError, '仅保存会话历史'):
   superai.run(self.db, 'demo', 'ordinary-code-task', 'Read source files')
if __name__=='__main__':unittest.main()
