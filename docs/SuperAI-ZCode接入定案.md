# ZCode CLI 接入定案

本文件规定首版 ZCode 原生 CLI 适配边界。统一任务、上下文快照、幂等尝试与结果记录沿用 SuperAI 现有用例。ZCode 执行状态、原生会话 ID、标准输出和诊断随原尝试保存。

## 调用接口

首版通过本机 ZCode CLI 发起一次非交互任务。SuperAI 以参数数组启动进程，不经过 shell，并传入冻结后的完整任务文本和明确工作区。

```text
zcode --prompt <frozen-prompt> --cwd <agent-workspace> --mode plan --output-format json --no-color
```

运行目录必须由任务记录明确指定。Codex 和 ZCode 使用各自的独立目录，同一 SuperAI 项目可以共享上下文历史。调用前保存 adapter ID、adapter 版本、工作区、实际提示摘要和稳定 attempt ID。

## 权限与隔离

`plan` 用于分析并限制常见写入和命令工具。它不是操作系统只读沙箱，MCP、会话控制及扩展仍可能具备额外能力。Ubuntu 首版只读验收还要使用 bubblewrap 等系统边界，将项目目录只读挂载，使用独立临时 HOME 与 ZCode 数据目录，屏蔽用户资料和可移动介质。Windows 的系统隔离另行验收。

SuperAI 不自动复制用户 ZCode 登录态、provider 配置、插件、记忆或会话。调用依赖用户明确准备的隔离运行配置；凭据不写入任务快照、日志或结果报告。

## 结果与恢复

stdout 和 stderr 分开保存。正常 JSON 结果必须回读 `sessionId` 与 `response`，并记录退出码、运行时长、工作区摘要和原始诊断位置。解析失败、响应缺失或执行结束状态不明时保留 `unknown`，查询同一 attempt，不得重新启动同一任务。

进程返回零并不单独证明工具动作成功。需要检查工具事件和隔离工作区证据。拒绝权限的工具调用可能作为模型可见错误后继续回答，不能仅凭最终回答判断任务验收通过。

## 首轮验收

首轮使用合成项目和两个独立目录。Codex、ZCode 各接收一条只读任务，分别返回可核对的固定结果标记。验收检查两条实际 prompt、尝试 ID、原生会话引用及运行状态各自可查，工作区之间没有串读，项目文件没有变化。随后单独记录真实 ZCode 账号调用。Windows、原生叫停、自动选择 Agent 和写代码执行不属于这轮验收。

## 上游接口依据

上游 CLI 文档定义了非交互 `--prompt`、工作区、权限模式和 JSON 输出。其批量任务说明要求隔离用户目录和数据目录，并由调用方处理运行时限与进程树。权限文档明确区分计划模式和操作系统级隔离。

- [快速开始与隔离运行环境](https://github.com/zai-org/ZCode/blob/82a618d43999f50b22115cfba5d602ec2c6b9e8b/apps/zcode-cli/docs/usage/01-quickstart.md)
- [命令行参数与 JSON 输出](https://github.com/zai-org/ZCode/blob/82a618d43999f50b22115cfba5d602ec2c6b9e8b/apps/zcode-cli/docs/usage/02-cli-reference.md)
- [权限模式](https://github.com/zai-org/ZCode/blob/82a618d43999f50b22115cfba5d602ec2c6b9e8b/apps/zcode-cli/docs/usage/05-permissions.md)
- [配置与隔离目录](https://github.com/zai-org/ZCode/blob/82a618d43999f50b22115cfba5d602ec2c6b9e8b/apps/zcode-cli/docs/usage/03-config.md)
