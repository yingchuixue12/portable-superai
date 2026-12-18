# 维护约定

当前采用最小闭环优先的开发方式，先读 docs/SuperAI-MVP.md。大台账维护产品范围，MVP 文档维护本轮接口及验收。按真实流程验证后调整原架构，职责边界随实际需要拆分。

先阅读 README、架构定案、v1 API 及原有验收矩阵。新增行为先写接口与状态规则，再实现并提供可观察证据。当前工作及进度以 docs/SuperAI-项目总台账.md 为准。每次开工先读台账，实施时更新对应子项的状态，验收后补证据并勾选。

project、context、orchestration、host、collection、handoff 保持职责边界，业务模块通过端口使用执行器和持久化。CLI 与 MCP 调用同一应用用例。用户经 SuperAI 的消息和结果统一保存，历史导入保留来源。

contracts/v1.json 是新增 API 的字段来源。修改后更新 examples.json、operations.json、生成参考和行为测试。不能用 Schema 通过代替业务实现验收。运行 python tools/check_contracts.py、python tools/check_docs.py 和 python -m unittest discover -s tests -v。

prototype 作为历史原件保留，修改实现时在正式模块中增量迁移。原型摘要、行为限制和回归证据明确记录。公开仓库仅使用合成任务和资料，真实项目记忆及凭据保存在各自项目范围。

提交前检查 git diff --check。双平台 CI 验证自动检查，真实模型、物理盘和 Windows 使用记录各自留证。发布包通过离线检查后再供实机验收使用。
