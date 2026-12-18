# Portable SuperAI

SuperAI 统一保存项目上下文、原始要求、实际派单和执行结果，通过适配器调用 Codex、ZCode 及后续助手。历史 Codex 会话作为初始上下文导入，后续工作从 SuperAI 入口积累记录。

当前按 [MVP 最小闭环](docs/SuperAI-MVP.md) 开发，入口为根目录的 `superai.py`，支持登记项目、导入指定 Codex 会话、回读历史及携带上下文派发只读 Codex 任务。完整产品 API 按使用证据逐步实现。`prototype/` 保存 U 盘中的早期验收原型。

## MVP 使用

本机已可直接运行 `superai projects` 或 `superai chat --project portable-superai`。完整操作见 [MVP 接手指南](docs/SuperAI-MVP接手指南.md)。可用 `python superai.py chat --project 项目标识` 在终端继续工作。

需要 Python 3.11+ 及本机已配置的 Codex CLI。以下命令中的路径替换为自己的实际路径，资料库按归属独立保存。

```sh
python superai.py --database /path/to/private/context.db project --project my-project --workspace /path/to/project --boundary personal
python superai.py --database /path/to/private/context.db import-codex --project my-project --file /path/to/session.jsonl
python superai.py --database /path/to/private/context.db history --project my-project
python superai.py --database /path/to/private/context.db run --project my-project --attempt task-001 --task "结合历史约定，只读检查当前项目并给出结果"
python superai.py --database /path/to/private/context.db inspect --attempt task-001
```

分段会话可以重复传入 `--file`。同一次尝试重放返回已保存记录，`unknown` 需查原运行目录及日志。支持活动、归档和分段会话盘点，可选择导入 JSONL 或 JSONL.ZST。Windows 真实模型和 ZCode 接入在后续推进。

## 设计入口

- [项目总台账及当前进度](docs/SuperAI-项目总台账.md)

- [架构定案与实施顺序](docs/SuperAI-架构定案与实施顺序.md)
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
