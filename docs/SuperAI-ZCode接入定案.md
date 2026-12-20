# ZCode CLI 接入定案

本文件规定首版 ZCode 原生 CLI 适配边界。统一任务、上下文快照、幂等尝试与结果记录沿用 SuperAI 现有用例。ZCode 执行状态、原生会话 ID、标准输出和诊断随原尝试保存。

## 调用接口

首版通过本机 ZCode CLI 发起一次非交互任务。SuperAI 以参数数组启动进程，不经过 shell，并传入冻结后的完整任务文本和明确工作区。CLI 入口为 `run --agent zcode --workspace <path>`，默认数据目录为 `~/.local/share/superai/zcode`，可用 `--zcode-home` 显式指定。

```text
zcode --prompt <frozen-prompt> --cwd <agent-workspace> --mode plan --output-format json --no-color --disallowed-tools <all-tools>
```

运行目录必须由任务记录明确指定。Codex 和 ZCode 使用各自的独立目录，同一 SuperAI 项目可以共享上下文历史。调用前保存 adapter ID、adapter 版本、工作区、实际提示摘要和稳定 attempt ID。

## 权限与隔离

`plan` 用于分析并限制常见写入和命令工具。它不是操作系统只读沙箱，MCP、会话控制及扩展仍可能具备额外能力。Ubuntu 首版通过 bubblewrap 将工作区只读挂载，使用独立 HOME 与 ZCode 数据目录，屏蔽用户 HOME、可移动介质和系统私钥目录，并从模型工具表中移除所有工具。ZCode 首轮只能依据 SuperAI 传入的上下文文本回答，尚不提供项目文件读取或代码修改。Windows 的系统隔离另行验收。

SuperAI 不复制用户默认 ZCode 登录态、provider 配置、插件、记忆或会话。独立目录中的配置由用户另外准备，调用日志不包含环境变量。当前合成验收只使用本机回环模拟 provider，没有读取或调用真实账号。

## 结果与恢复

stdout 和 stderr 分开保存。正常 JSON 结果必须回读 `sessionId` 与 `response`，并记录 CLI 版本、退出码、工作区路径和原始诊断位置。解析失败、响应缺失或执行结束状态不明时保留 `unknown`，查询同一 attempt，不得重新启动同一任务。工作区摘要目前在合成验收前后计算，尚未作为运行记录字段保存。

进程返回零并不单独证明工具动作成功。需要检查工具事件和隔离工作区证据。拒绝权限的工具调用可能作为模型可见错误后继续回答，不能仅凭最终回答判断任务验收通过。

## 首轮验收

2026-12-19 已通过 SuperAI 入口在两个独立目录并行派出 Codex 与 ZCode 合成任务。Codex 使用隔离假 CLI，ZCode 使用实际 0.18.4 CLI 和本机回环模拟 provider。两条任务均 completed，SuperAI 保存了各自版本、原生会话引用和回答。后续 ZCode 任务读到两边的已完成结果并返回固定标记。provider 每次收到的工具数为零，两个目录文件摘要保持相同。

这次不使用真实 Codex 或 ZCode 模型账号。自然语言拆分、代码目录文件工具、真实 ZCode 账号、Windows、原生叫停和自动选择 Agent 仍需单独验收。

## 上游接口依据

上游 CLI 文档定义了非交互 `--prompt`、工作区、权限模式和 JSON 输出。其批量任务说明要求隔离用户目录和数据目录，并由调用方处理运行时限与进程树。权限文档明确区分计划模式和操作系统级隔离。

- [快速开始与隔离运行环境](https://github.com/zai-org/ZCode/blob/82a618d43999f50b22115cfba5d602ec2c6b9e8b/apps/zcode-cli/docs/usage/01-quickstart.md)
- [命令行参数与 JSON 输出](https://github.com/zai-org/ZCode/blob/82a618d43999f50b22115cfba5d602ec2c6b9e8b/apps/zcode-cli/docs/usage/02-cli-reference.md)
- [权限模式](https://github.com/zai-org/ZCode/blob/82a618d43999f50b22115cfba5d602ec2c6b9e8b/apps/zcode-cli/docs/usage/05-permissions.md)
- [配置与隔离目录](https://github.com/zai-org/ZCode/blob/82a618d43999f50b22115cfba5d602ec2c6b9e8b/apps/zcode-cli/docs/usage/03-config.md)
