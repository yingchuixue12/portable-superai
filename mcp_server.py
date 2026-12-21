"""Small stdio JSON-RPC adapter over the SuperAI CLI use cases."""
import json
import sys
from pathlib import Path
import superai
from superai_store import UserError, encode

TOOLS = {
    "projects": "列出项目及归属",
    "overview": "列出项目、目标、阻塞和执行资源",
    "history": "按项目回读历史，可按 contains 检索",
    "brief": "读取项目接手摘要",
    "inspect": "读取一次执行记录",
    "result": "读取终态结果清单",
    "resources": "列出执行目录和残留资源",
}


def call(name, arguments, database):
    arguments = arguments or {}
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
    raise UserError("未知 MCP 工具")


def main():
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    database = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path.home()/'.local/share/superai/personal.db'
    for line in sys.stdin:
        try:
            request = json.loads(line)
            method = request.get("method")
            if method == "initialize":
                result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                          "serverInfo": {"name": "portable-superai", "version": "mvp"}}
            elif method == "tools/list":
                result = {"tools": [{"name": name, "description": description,
                                     "inputSchema": {"type": "object"}} for name, description in TOOLS.items()]}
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
