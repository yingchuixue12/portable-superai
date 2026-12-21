# Portable SuperAI

SuperAI 统一保存项目上下文、原始要求、实际派单和执行结果，通过适配器调用 Codex、ZCode 及后续助手。历史 Codex 会话作为初始上下文导入，后续工作从 SuperAI 入口积累记录。

当前按 [MVP 最小闭环](docs/SuperAI-MVP.md) 开发，入口为根目录的 `superai.py`，支持登记项目、导入指定 Codex 会话、回读历史及显式选择 Codex 或 ZCode 派单。`dispatch` 可从一个请求原子预留两条独立目录任务并并行执行。chat 接受明确的“让 Codex 做……，让 ZCode 做……”指派，`/dispatch` 提供逐项填写方式。历史同时保存两种 Agent 的状态、结果和原生会话引用。`prototype/` 保存 U 盘中的早期验收原型。

## U 盘直接启动

双平台 portable zip 内含独立可执行程序和 Python 运行时，Windows 双击 `portable\run.cmd`，Ubuntu 运行 `portable/run.sh`。资料库默认写入 U 盘 `data/personal.db`。Codex 和 ZCode 是可选执行端，缺失时 SuperAI 仍可启动、规划和查询，会明确显示派单阻塞。

## 图形界面

统一工作站右侧与 SuperAI 讨论需求，左半查看具体任务。受管任务按 Agent、项目、任务组织，工作站回复中的卡片可跳转查看执行结果及回执。Markdown 表格、代码块和列表在本机渲染。服务默认绑定 127.0.0.1，数据库路径由你明确指定。源码运行需安装 `requirements-runtime.txt`，便携发行包已内置所需运行时。

```sh
python3 superai_ui.py --database /path/to/private/context.db
```

浏览器打开 `http://127.0.0.1:8765`。界面、MCP 和任务执行复用同一份持久记录。SuperAI 维护经自己派出的任务与回执，原生执行端中的独立聊天由原生执行端管理。初始历史资料通过设置显式导入。

## MVP 使用

登记项目并导入会话后，可运行 `python superai.py chat --project my-project` 继续工作。完整操作见 [MVP 接手指南](docs/SuperAI-MVP接手指南.md)。

需要 Python 3.11+ 及本机已配置的 Codex CLI。Ubuntu 上运行 ZCode 还需 ZCode CLI、Node.js 和 bubblewrap。以下命令中的路径替换为自己的实际路径，资料库按归属独立保存。

```sh
python superai.py --database /path/to/private/context.db project --project my-project --workspace /path/to/project --boundary personal
python superai.py --database /path/to/private/context.db import-codex --project my-project --file /path/to/session.jsonl
python superai.py --database /path/to/private/context.db history --project my-project
python superai.py --database /path/to/private/context.db run --project my-project --attempt task-001 --agent codex --workspace /path/to/codex-checkout --task "结合历史约定，分析当前问题"
python superai.py --database /path/to/private/context.db run --project my-project --attempt task-002 --agent zcode --workspace /path/to/zcode-checkout --task "结合前一条结果，给出交叉检查"
python superai.py --database /path/to/private/context.db history --project my-project
python superai.py --database /path/to/private/context.db inspect --attempt task-001
```

多项目批量导入可用 `import-map --mapping <JSON>`，显式映射结构及逐会话重试见 MVP 文档。分段会话可以重复传入 `--file`。同一次尝试重放返回已保存记录，`unknown` 需查原运行目录及日志。支持活动、归档和分段会话盘点，可选择导入 JSONL 或 JSONL.ZST。ZCode 首版运行在隔离目录中并禁用全部模型工具，适用于上下文携带及文本任务。它还不能读取或修改代码文件，真实账号和 Windows 接入未验收。

接手项目可用 `brief --project <id>` 回读最近要求、原文来源、未知执行和缺失资源；显式 `--goal-message` 可核对所选目标。

完成任务后可用 `collect` 显式收取回答/提示词副本及原机执行引用，回执记录实际选择和摘要，同一请求可以重试。具体操作见 [MVP 接手指南](docs/SuperAI-MVP接手指南.md)。

## 设计入口

- [项目总台账及当前进度](docs/SuperAI-项目总台账.md)

- [架构定案与实施顺序](docs/SuperAI-架构定案与实施顺序.md)
- [ZCode CLI 接入定案](docs/SuperAI-ZCode接入定案.md)
- [API 合同](contracts/README.md)及[生成参考](docs/SuperAI-v1-API参考.md)
- [首版接口契约与验收用例](docs/SuperAI-首版接口契约与验收用例.md)
- [需求草案](docs/随身开发环境-需求草案.md)
- [原型 Windows 接收说明](prototype/README-WINDOWS.md)
- [架构差距与工程基线验收](docs/SuperAI-架构基线验收.md)

## 开发检查

需要 Python 3.11+ 和 Git。安装开发检查依赖后运行以下命令。

```sh
python -m pip install -r requirements-dev.txt
python tools/check_contracts.py
python tools/check_docs.py
python -m unittest discover -s tests -v
python tools/build_mvp_package.py
python tools/check_mvp_package.py
```

API 变更后运行 `python tools/check_contracts.py --write` 更新生成参考。CI 在 Windows 和 Ubuntu 上运行同样的离线检查，模型账号、真实 U 盘和模型调用通过单独实机验收验证。

## MVP 验收包

运行 `python tools/build_mvp_package.py` 构建当前源码包，包含入口、会话读取模块、接手说明和两轮真实模型验收脚本。源码包使用显式文件清单和内容摘要，可重复构建得到一致内容。CI 从解压后的入口检查中文历史导入及重复导入。GitHub Actions 同时构建当前 MVP 和旧原型包。

## 原型使用

`prototype` 来自旧验收包，六个文件的摘要保存在 `docs/prototype-source.json`。在独立目录复制这六个文件后按包内说明执行。验收会新建合成 Git 工作区和 SQLite 数据库。真实模型运行需要当前机器可用的 Codex CLI 配置。
