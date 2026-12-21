"""Local graphical dashboard for SuperAI's existing application use cases."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import argparse
import webbrowser

import superai
import task_board
from superai_store import UserError, encode
from codex_executor import shutil as _tools

from markdown_it import MarkdownIt
from workstation_ui import HTML
import workstation

MARKDOWN = MarkdownIt('commonmark', {'html': False, 'breaks': True}).enable(['table', 'strikethrough'])


def rich_values(value):
    if isinstance(value, list):
        return [rich_values(item) for item in value]
    if isinstance(value, dict):
        result = {key: rich_values(item) for key, item in value.items()}
        for field in ('body', 'reply', 'answer'):
            if isinstance(value.get(field), str):
                result[field + 'Html'] = MARKDOWN.render(value[field])
        return result
    return value


class Handler(BaseHTTPRequestHandler):
    database = None
    def log_message(self, *_):
        pass
    def send_json(self, value, status=200):
        data = encode(rich_values(value)).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
    def do_POST(self):
        parsed=urlparse(self.path)
        try:
            if parsed.path == '/api/workstation/messages':
                payload = json.loads(self.rfile.read(int(self.headers.get('Content-Length', '0'))))
                result = workstation.send_message(self.database, payload['requestId'], payload['text'], payload.get('project'))
                return self.send_json(result, 202)
            if parsed.path == '/api/import-map':
                payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                return self.send_json(superai.import_map(self.database,payload['mapping']))
            if parsed.path == '/api/sessions':
                payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                return self.send_json(task_board.create_session(self.database,payload['project'],payload['title'],payload['request']))
            if parsed.path.startswith('/api/sessions/') and parsed.path.endswith('/messages'):
                session_id=parsed.path.split('/')[3];payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                return self.send_json(task_board.add_message(self.database,session_id,payload['text']))
            if parsed.path.startswith('/api/sessions/') and parsed.path.endswith('/dispatch'):
                session_id=parsed.path.split('/')[3];payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                result=task_board.dispatch(self.database,session_id,payload['agent'],payload.get('workspace'))
                result.pop('future',None);return self.send_json(result,202)
            raise UserError('路径不存在')
        except (UserError,OSError,ValueError,KeyError,json.JSONDecodeError) as error:self.send_json({'error':str(error)},400)
    def do_GET(self):
        parsed=urlparse(self.path)
        try:
            if parsed.path == '/':
                data=HTML.encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
            if parsed.path == '/api/workstation': return self.send_json(workstation.state(self.database))
            if parsed.path == '/api/managed-tasks': return self.send_json(workstation.managed_tasks(self.database))
            if parsed.path == '/api/projects': return self.send_json(superai.projects(self.database))
            if parsed.path == '/api/settings':
                return self.send_json({'database':str(self.database),'projects':superai.projects(self.database)['projects'],'codex':_tools.which('codex'),'zcode':_tools.which('zcode')})
            if parsed.path == '/api/sessions':
                project=parse_qs(parsed.query).get('project',[None])[0]
                return self.send_json(task_board.list_sessions(self.database,project))
            if parsed.path.startswith('/api/sessions/'):
                session_id=parsed.path.split('/')[3]
                return self.send_json(task_board.get_session(self.database,session_id))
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--open-browser', action='store_true')
    parser.add_argument('--mode', choices=('ui', 'mcp', 'cli'), default='ui')
    args, remaining = parser.parse_known_args()
    if args.mode == 'mcp':
        import mcp_server
        sys.argv = [sys.argv[0], str(args.database.expanduser().resolve())]
        mcp_server.main()
        return
    if args.mode == 'cli':
        import superai
        superai.main(['--database', str(args.database.expanduser().resolve()), *remaining])
        return
    Handler.database = args.database.expanduser().resolve()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f'http://{args.host}:{args.port}'
    print(url, flush=True)
    if args.open_browser:
        webbrowser.open(url)
    server.serve_forever()
if __name__=='__main__':main()
