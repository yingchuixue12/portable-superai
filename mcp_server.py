"""Small stdio JSON-RPC adapter over the SuperAI CLI use cases."""
import json
import sys
from pathlib import Path
import superai
import task_board
import workstation
from superai_store import UserError, encode

TOOLS = {
    "projects": "列出项目及归属",
    "overview": "列出项目、目标、阻塞和执行资源",
    "history": "按项目回读历史，可按 contains 检索",
    "brief": "读取项目接手摘要",
    "inspect": "读取一次执行记录",
    "result": "读取终态结果清单",
    "resources": "列出执行目录和残留资源",
    "sessions": "按会话索引读取任务阶段与回执时间线",
    "start_session": "建立新的任务会话",
    "send_message": "向任务会话添加一条用户消息",
    "dispatch_session": "让 SuperAI 选择可用执行端并派单",
    "workstation": "读取统一工作站对话、任务卡片与执行回执",
    "workstation_message": "向统一工作站发送需求，由 SuperAI 回复或安排受管任务",
    "managed_tasks": "查询受管任务状态与回执，含 attemptId、sessionId、agent、project、state、answer、nativeRef 和 collection",
}

WORKSTATION_SCHEMAS = {
    "workstation": {"type": "object", "properties": {}, "additionalProperties": False},
    "managed_tasks": {"type": "object", "properties": {}, "additionalProperties": False},
    "workstation_message": {
        "type": "object", "properties": {
            "requestId": {"type": "string", "minLength": 1},
            "text": {"type": "string", "minLength": 1},
            "project": {"type": ["string", "null"]},
        }, "required": ["requestId", "text"], "additionalProperties": False,
    },
}


def call(name, arguments, database):
    arguments = arguments or {}
    if name == "workstation":
        return workstation.state(database)
    if name == "managed_tasks":
        return workstation.managed_tasks(database)
    if name == "workstation_message":
        return workstation.send_message(database, arguments["requestId"], arguments["text"], arguments.get("project"))
    if name == "projects":
        return superai.projects(database)
    if name == "overview":
        return superai.overview(database)
    if name == "history":
        return superai.history(database, arguments["project"], arguments.get("contains"))
    if name == "brief":
        return superai.project_brief(database, arguments["project"], arguments.get("goalMessage"))
    if name == "inspect":
        return superai.inspect(database, arguments["attempt"])
    if name == "result":
        return superai.result_manifest(database, arguments["attempt"])
    if name == "resources":
        return superai.resource_inventory(database, arguments.get("attempt"))
    if name == "sessions":
        return task_board.list_sessions(database, arguments.get("project"))
    if name == "start_session":
        return task_board.create_session(database, arguments["project"], arguments["title"], arguments["request"])
    if name == "send_message":
        return task_board.add_message(database, arguments["sessionId"], arguments["text"])
    if name == "dispatch_session":
        result = task_board.dispatch(database, arguments["sessionId"], arguments.get("agent", "auto"))
        result.pop("future", None)
        return result
    raise UserError("未知 MCP 工具")


def main():
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    database = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path.home()/'.local/share/superai/personal.db'
    for line in sys.stdin:
        request = None
        try:
            request = json.loads(line)
            method = request.get("method")
            if method == "initialize":
                result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                          "serverInfo": {"name": "portable-superai", "version": "mvp"}}
            elif method == "tools/list":
                result = {"tools": [{"name": name, "description": description,
                                     "inputSchema": WORKSTATION_SCHEMAS.get(name, {"type": "object"})}
                                    for name, description in TOOLS.items()]}
            elif method == "tools/call":
                params = request.get("params", {})
                result = {"content": [{"type": "text", "text": encode(call(params["name"], params.get("arguments"), database))}]}
            elif method == "notifications/initialized":
                continue
            else:
                raise UserError("不支持的 MCP 方法")
            response = {"jsonrpc": "2.0", "id": request.get("id"), "result": result}
        except (UserError, KeyError, TypeError, ValueError) as error:
            response = {"jsonrpc": "2.0", "id": request.get("id") if isinstance(request, dict) else None,
                        "error": {"code": -32602, "message": str(error)}}
        print(json.dumps(response, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
