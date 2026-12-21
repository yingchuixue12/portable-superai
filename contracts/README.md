# v1 API 合同

v1.json 定义新增应用 API 的请求、成功响应和错误响应。operations.json 记录操作所属模块、类型关联和幂等语义。API 采用 JSON Schema Draft 2020-12，与具体传输方式独立。完整性规则和事务要求见架构定案文档，Schema 负责结构校验。

所有请求包含 apiVersion、requestId、operation 和 payload。成功响应包含 outcome=ok 与 data，错误响应包含 outcome=error 与 error。调用方用 requestId 关联记录，attemptId 等业务标识提供跨请求幂等性。错误响应保留用户可理解的原因及可核对细节。

当前 prototype 保持历史 CLI，其字段与本合同之间的迁移在后续工单实现。合同自检通过只说明接口定义及例子一致，业务行为还须实现及契约测试。

当前运行入口采用 [MVP 的最小 CLI 契约](../docs/SuperAI-MVP.md)。v1 保存完整产品设计，已有字段和操作在对应能力实现时验证并演进。
