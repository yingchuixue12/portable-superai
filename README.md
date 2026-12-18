# Portable SuperAI

SuperAI 统一保存项目上下文、原始要求、实际派单和执行结果，通过适配器调用 Codex、ZCode 及后续助手。历史 Codex 会话作为初始上下文导入，后续工作从 SuperAI 入口积累记录。

当前处于架构与接口基线恢复阶段。`prototype/` 保存 U 盘中的早期验收原型，新版 API 尚待实现。Windows 真实模型验收仍待完成。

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
```

API 变更后运行 `python tools/check_contracts.py --write` 更新生成参考。CI 在 Windows 和 Ubuntu 上运行同样的离线检查，模型账号、真实 U 盘和模型调用通过单独实机验收验证。

## 原型使用

`prototype` 来自旧验收包，六个文件的摘要保存在 `docs/prototype-source.json`。在独立目录复制这六个文件后按包内说明执行。验收会新建合成 Git 工作区和 SQLite 数据库。真实模型运行需要当前机器可用的 Codex CLI 配置。
