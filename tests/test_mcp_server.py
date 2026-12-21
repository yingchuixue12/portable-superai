import json, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import superai
class McpTests(unittest.TestCase):
 def test_initialize_list_and_history_call(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);db=root/'db';ws=root/'ws';ws.mkdir();superai.register(db,'demo',ws,'personal');superai.note(db,'demo','n','MCP 中文检索')
   requests=[{'jsonrpc':'2.0','id':1,'method':'initialize'},{'jsonrpc':'2.0','id':2,'method':'tools/list'},{'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'history','arguments':{'project':'demo','contains':'中文'}}}]
   p=subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'mcp_server.py'),str(db)],input=''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in requests),text=True,encoding='utf-8',capture_output=True,check=True)
   rows=[json.loads(line) for line in p.stdout.splitlines()];self.assertEqual(rows[0]['result']['serverInfo']['name'],'portable-superai');self.assertIn('overview',[x['name'] for x in rows[1]['result']['tools']]);payload=json.loads(rows[2]['result']['content'][0]['text']);self.assertEqual(payload['messages'][0]['text'],'MCP 中文检索')
 def test_unknown_tool_is_error(self):
  p=subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'mcp_server.py'),str(Path(tempfile.gettempdir())/'nonexistent-superai.db')],input=json.dumps({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'bad'}})+'\n',text=True,encoding='utf-8',capture_output=True,check=True);self.assertEqual(p.stdout.count('未知 MCP 工具'),1)
if __name__=='__main__':unittest.main()
