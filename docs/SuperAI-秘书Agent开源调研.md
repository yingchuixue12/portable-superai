# SuperAI 秘书 Agent 开源调研

资料调查 · 2026 年 12 月 25 日

目标是找出一个能理解目标、组织多个执行器、核对交付并持续跟进的主 Agent 可以怎样构成。以下基于公开源码和文档阅读。各项目在同一真实场景下的行为尚无对照实测。

| 参考案例 | 可研究的机制 | 与 SuperAI 的关系 |
| --- | --- | --- |
| [Magentic-One](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/magentic-one.html) | Orchestrator 持有任务计划和进度账本，选择下一位执行者，判断是否有进展，遇到停滞可重新规划。 | 优先研究秘书的决策循环和停滞判定。SuperAI 还要验证按阶段收齐所有必需结论、把整轮交回指定规划模型，以及保留人工决策点。 |
| [5dive](https://github.com/5dive-ai/5dive) | 共享任务、CLI 执行、委派、复核和人工决策；[人工决策文档](https://github.com/5dive-ai/5dive/blob/main/docs/human-gates.md)描述待决事项如何先留档，再经负责人处理或通知用户。 | 适合参考任务和回执怎样组织。它以 Linux 常驻服务为运行形态。[Fleet Supervisor](https://github.com/5dive-ai/5dive/blob/main/docs/fleet-supervisor-design.md) 标为设计稿，其中的统一监督与恢复不能算作已交付能力。 |
| [Deep Agents](https://github.com/langchain-ai/deepagents) | 主 Agent 的计划、技能、上下文管理与子 Agent 委派。 | 如果要自己搭秘书，可参考主 Agent 如何控制委派输入和回收结果。[LangGraph 的中断与恢复](https://docs.langchain.com/oss/python/langgraph/interrupts)可用来研究长期等待和人工决策点的保存。 |
| [OpenClaw](https://github.com/openclaw/openclaw) | 本机 Gateway 管会话和工具；[子 Agent 文档](https://docs.openclaw.ai/tools/subagents)展示如何分派、查看进度并把结果带回主聊天。 | 可参考个人助手的交互和后台结果回传。还要调查怎样把跨项目证据核对和下一轮规划接到同一秘书会话。 |
| [Local Dot](https://github.com/karthik-local-ai/local-dot) | 本地 SQLite、用户可查看和编辑的记忆、后台研究、带来源的简报。 | 适合研究可审阅的私人记忆和简报呈现。它是一个个人研究助手原型。 |
| [CrewAI](https://docs.crewai.com/en/concepts/processes) 与 [AutoGen Teams](https://microsoft.github.io/autogen/stable/user-guide/agentchat-user-guide/tutorial/teams.html) | 管理者、角色分工、团队对话和结束条件。 | 可以对照静态分工和运行时由主 Agent 决定下一步的效果。 |
| [Paseo SDK](https://paseo.sh/docs/sdk/agents-and-workspaces) | 创建并配置 Agent、发起后续回合、读取 timeline、等待回合结束，保留工作区和会话引用。 | 作为秘书调用执行器的候选接口。运行状态、产物证据和业务验收仍需在秘书的任务记录中关联。 |

ChatGPT Dot 的发布页和帮助文档描述了长期记忆、持续跟进和定期任务。此次在官方资料和 GitHub 中未找到 Dot 本体的公开源码。它的交互适合作为体验参考。[产品介绍](https://openai.com/index/introducing-dots/) · [任务与记忆](https://learn.chatgpt.com/docs/dots/tasks-and-memory)

## 继续调查时用同一案例比较

用 [秘书 Agent 需求](SuperAI-秘书Agent需求.md) 里的“6.3 规划 → 并行执行 → 收齐并核对 → 6.3 评审 → 下一轮”做对照。准备三个必需执行结果，其中一个缺证据、一个迟到，再插入一次用户改方向。查看候选方案能否：

1. 让秘书根据最新证据决定补查、复核或升级请示，并解释原因。
2. 记录每项实际使用的执行器、模型和强度，以及任务、尝试和结果之间的关联。
3. 等齐这轮的必需结论，保留分歧。重启后找回已派任务和待决问题，避免重复派单或把旧回执认成新结果。
4. 用同一份盘上记录生成跨项目汇报，让用户打开每条判断的依据。换机后从明确的任务状态继续。

优先读 Magentic-One 的主 Agent、5dive 的任务与人工决策、OpenClaw 的回传以及 Deep Agents 的委派实现。参考方案的取舍留待源码对照与场景验证。
