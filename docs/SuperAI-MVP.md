# SuperAI 最小可用闭环

## 这一轮要验证的事

在 Ubuntu 通过同一个入口登记项目、导入一段指定 Codex 会话、回读历史、显式选择 Codex 或 ZCode 派单，并保存任务、结果与原生会话引用。两个独立工作目录可以同时运行，后续任务可使用两边的结果。大台账保存产品范围，本轮按这里的最小闭环实施。

## 入口与数据

入口为 `python superai.py --database <资料库路径> <命令>`，输出 UTF-8 JSON。可省略 database 使用用户目录中的 `.local/share/superai/personal.db`。chat 提供同一用例的终端交互入口。数据库和运行产物由用户指定路径保存，建议使用用户私有数据目录。数据库记录格式标记及版本，拒绝无关数据库。同一资料库保存同一归属的项目。

| 命令 | 输入 | 输出与约定 |
| --- | --- | --- |
| project | project、workspace、boundary，可选 relocate | 登记项目并返回记录，相同参数重放返回原记录，显式 relocate 可迁移无未知执行的项目目录 |
| doctor | 无 | 检查本机 Python、Codex 入口及版本、后台平台能力和 ZCode 接入状态，模型连接单独实测 |
| projects | 无 | 列出项目目录、归属、消息及运行数量 |
| overview | 无 | 汇总项目、目标、阻塞、缺失资料、运行和资源 |
| codex-sessions | codex-home，可选 cwd-contains | 按元数据盘点活动、归档及分段来源，返回会话、文件和读取失败清单 |
| import-map | mapping | 读取显式项目与会话映射，逐项目登记、逐会话原子导入，报告成功、去重、空会话及例外 |
| import-codex | project，file 或 session，可重复指定 | 按文件或会话标识选择导入。同会话重复导入去重，格式错误回滚该会话，批量操作逐会话记录结果并可重试 |
| brief | project，可选 goal-message | 返回接手摘要、目标原文来源、最近历史、待核实执行和缺失资料位置 |
| resources | 可选 attempt | 列出执行目录、执行引用、进程是否存在、日志文件、停止事实和残留项，不删除资源 |
| reconcile-all | 无 | 重新读取所有尝试的完成回执，返回每项当前状态，缺少完成证据的 unknown 保留 |
| history | project，可选 contains | 返回导入原文、来源与经 SuperAI 发出的任务和结果；每条运行包含 Agent、工作目录、状态、回答、版本与原生引用 |
| run | project、attempt、task，可选 agent、workspace、zcode-home、background、context-limit、context-id、task-id、step-id、plan-version、request | 冻结历史和实际提示词，持久预留后调用选定 CLI；相同 attempt/task 重放返回原记录 |
| dispatch | project、Codex 与 ZCode 各自的 attempt、task、独立 workspace，可选 zcode-home | 单个请求在一个 SQLite 事务中预留两条任务，检查目录隔离后并行执行；配置或预留失败时两条一起回滚，返回两个结果 |
| result | attempt | 查询终态结果版本、任务关联、可收取条目和稳定清单摘要 |
| collect | attempt、output、boundary、entry（可重复） | 按明确选择发布回答/提示词副本及执行引用，原子保存完整 JSON 回执，原请求幂等重试 |
| handoff-export | attempt、collection、output、boundary、commit、target-ref、next-step、file（可重复）、required-entry（可重复） | 从当前来源库核对收取回执，导出显式收取的终态文本及本地 Git 依赖证据 |
| handoff-assess | handoff、workspace、plan-version、step-id | 脱离原机资料库核对交接摘要、计划、项目标记、分支、提交、工作文件及独立声明的必需文本，返回 ready 或 blocked |
| handoff-run | handoff、workspace、plan-version、step-id、assessment-hash、attempt、task | 复核上一次 ready 的证据，匹配已登记项目后派发只读 Codex 任务，保留交接关联 |
| inspect | attempt | 回读实际任务、所用上下文、提示词摘要、执行状态、结果和本机日志位置 |
| reconcile | attempt，可选 resume-unstarted | 从已发布完成回执恢复尚未提交的结果。显式 resume-unstarted 只允许从未记录启动的预留任务按原快照继续 |
| chat | project | 交互输入任务，使用同一 run 用例保存上下文和结果；输入 `/dispatch` 可逐项填写两边任务，或发送明确的“让 Codex 做……，让 ZCode 做……”请求，再填写独立工作目录 |
| backup | output | 创建带校验值的历史备份，支持查询，禁止在备份上派单及覆盖旧备份 |
| receive-history | source、project、workspace | 从历史备份接回指定项目的原文及结果到新目录，幂等保存，原执行记录留在备份可查，未知执行需先在原机核对 |
| note | project、id、text | 显式添加项目笔记，同 ID 同内容重放幂等，改变内容需新 ID |
| revoke | project、message、reason | 按条目撤回，未来快照排除该条目，已有原文及过去派单证据保留 |

Codex 导入支持明确指定的 JSONL 和 JSONL.ZST 会话文件，包括 event_msg 和 response_item 两种可见消息格式。文件必须有一致的 session_meta ID，同一批属于同一会话。系统及开发者指令、工具输出和环境注入不作为对话导入。完整的用户消息与助手最终回答保留原文及来源。活动文件最后一行不完整时跳过并报告，下一次导入补齐。

本机全量接管按现有项目路径与已确认会话映射，分别写入个人、公司和待分类资料库。无法可靠归属的历史登记为 history-only，只能查询，不能派单。恢复并确认项目源码目录后，必须显式 `project --relocate` 才能激活。单次全库导入报告保存在用户私有数据目录，不进入公开仓库。Codex 会话没有可导入的用户消息或最终回答时只记录为无可见对话，不生成空上下文项目内容。

导入是显式操作，用户选择来源与项目。未来在 SuperAI 发起的任务和结果直接进入同一项目历史。历史原文完整保留。派单默认按 60000 字符预算选取最近消息及关键词匹配条目，实际范围、遗漏 ID 和截断范围随任务冻结。可使用 context-id 显式选择，context-limit 调整预算。显式选择要求原文完整进入预算，放不下就报错。中文使用词组二元匹配，当前为确定性的基础检索，仍需用实际任务检验相关性。

## 执行与重试

每次执行有稳定 attemptId，状态为 unknown、completed 或 failed。unknown 在启动前写入，覆盖启动确认丢失及进程意外中断。相同 ID、相同任务和 Agent 返回原记录，改变任务或 Agent 返回冲突。同一资料库的重叠工作目录会互相阻止，独立目录可以同时运行，包括同一项目下不同 Agent 的目录。并行任务的上下文快照排除尚未完成任务的用户要求，已完成要求和回答会进入后续任务。此互斥范围为当前资料库，跨资料库及外部原生客户端的执行另需核对。

实际任务文本、历史条目 ID、提示词及摘要与运行记录一起保存。Codex 使用 ephemeral、read-only，关闭 hooks、plugins 及 MCP，开启 JSONL 事件输出并记录线程引用。ZCode 仅在 Ubuntu 通过 bubblewrap 执行，使用独立 HOME 和数据目录，将工作目录只读挂载，屏蔽用户 HOME、可移动介质及系统私钥目录。它运行在 plan 模式并禁用所有模型工具，因此当前 ZCode 仅能回答已随提示发送的上下文，不能读写项目文件。两个适配器的标准输出、标准错误和诊断写到资料库旁的专属运行目录。正常退出并取得回答后，在同一事务中保存结果及对应助手消息。超时、启动无法核实或主进程中断时保留 unknown、原运行目录和诊断，按原 ID 查询。

Ubuntu 可用 background 通过独立进程运行，任务快照已在启动前保存。worker 使用系统文件锁避免同一尝试重复启动，先发布带提示词和回答摘要的完成回执，再提交结果。原进程意外退出且缺少完成回执时保留 unknown，程序不会凭 PID 消失重新执行。后台运行要求主机保持唤醒，注销、休眠和重启恢复尚待验证。

`dispatch` 在同一资料库事务中冻结并预留 Codex 与 ZCode 的两条请求，再并行执行。两条任务各自指定现有工作目录，目录不得相同或互相嵌套；两者都完成配置检查后才提交预留。某一条 attempt 已存在时，必须两条都对应同一次重放，否则整批回滚。命令等待两边结束后统一返回结果，随后可用 `history` 重读。chat 中可输入 `/dispatch` 逐项填写两边任务，也可直接发送“让 Codex 做……，让 ZCode 做……”这种明确指派。两种方式都会继续询问两个独立工作目录。当前只识别这种明确语法，不会把未标明 Agent 的普通请求自动拆分或分配。

备份通过 SQLite 一致性快照创建，携带项目、原文、任务及已保存回答，原生日志及项目文件仍引用原位置。receive-history 选择一个已无未知执行的项目，在指定本机目录建立上下文，原始运行记录留在历史备份可查。已有条目按来源去重，新增撤回记录可以增量接收。接回后需给新任务使用新 attempt，历史中的尝试 ID 保留其来源含义。备份使用独立数据库类型，只能从 history、inspect、projects 查询。

旧的 v1 API 是产品设计参考，本轮 CLI 采用这里明确的最小接口。后续在真实场景支持下迁移，接口演进及旧记录兼容需另有测试。Windows 后台执行、真实 ZCode 账号调用、ZCode 安全文件访问、按项目自动分类的全库迁移、原生取消、无完成证据的任务自动恢复及长期经验规则仍在后续范围。

## 通过条件

1. 通过正常 CLI 登记项目、导入带来源的历史，重复导入不增加条目，history 能回读。
2. 带着导入历史实际调用 Codex，得到依赖历史约定和项目文件的答案。
3. 第二次任务可以使用上一次任务结果；关闭并重新启动 CLI 后能回读。
4. 重放已完成尝试不再次调用 Codex，换任务重用 ID 被拒绝。
5. 格式错误、执行失败及 unknown 的行为通过贯穿入口的测试。

自动测试使用合成会话和模拟执行器边界，真实模型验收使用独立的合成项目。用户历史和运行库保存在用户指定的私有目录。

## 本轮实际验收结果

Ubuntu 26.04、Python 3.14.4、Codex CLI 0.177.3 上完成真实模型闭环。输入是合成会话中的 DEMO= 前缀约定及项目 values.json 内的 7、14。

- 首次导入 2 条消息，再次导入新增 0 条。
- 第一个任务读取历史与文件，返回 DEMO=21，状态 completed。
- 第二个任务使用上一结果，加 1 后返回 DEMO=22，状态 completed。
- 同一已完成尝试重放返回原记录，历史从新进程可读，项目文件内容保持原值。
- 7 项 MVP 测试及 7 项旧原型测试通过。覆盖正常入口、重复导入、混合日志去重、未完成尾行、错误回滚、任务重放、失败、unknown 与重叠目录阻塞。

验收资料库与本机日志位于用户私有数据目录中的 superai/mvp-acceptance，公开仓库记录合成输入及结果说明。该段为首轮合成验收。后续真实历史及独立打包验收见下面记录，Windows 真实模型验收仍待完成。

## 后续 Ubuntu 验收

本机 Codex 目录共发现 166 个 rollout 文件，按元数据归并为 115 个会话，元数据读取失败 0 项。盘点保存在本机私有目录。SuperAI 指定会话的 4 个来源文件导入 153 条可见消息，重复导入新增 0 条。

真实项目历史经后台 Codex 调用后，正确概括了统一入口、Codex/ZCode 派单、上下文管理及跨电脑接续目标。命令启动进程退出后，独立 worker 自行完成并保存结果。

将 MVP 程序包解压到开发目录之外，再运行 tools/accept_mvp.py，真实 Codex 依次返回 MVP=21、MVP=22。完成记录重放一致，历史可读、合成文件内容保留，并创建可查询的历史备份。

后续测试覆盖压缩解码与损坏、UTF-8 不完整尾行、旧库迁移、批量部分失败后的重试、长历史预算、并发双进程单次启动、完成回执对账、备份防误派单、目录迁移及 chat 入口。准确数量以交付记录及本次 CI 为准。

## 换目录接手验收

将独立验收包生成的历史备份接收到全新的 SQLite 库和工作目录，导入 6 条原文与两轮任务消息。第三次真实 Codex 调用从收到的上一轮 MVP=22 继续，返回 MVP=23。来源库和原项目文件保留。对应自动测试覆盖来源未知执行拦截、跨归属拦截、导入幂等及历史尝试 ID 防冲突。

笔记和按条目撤回支持原文、旧快照保留及未来选取过滤，撤回记录可以随备份接收。这里的撤回针对明确条目，其他原文中引用过的同一内容仍可能存在，长期规则的语义冲突及派生经验维护仍属于后续产品验收。

## Ubuntu 双 Agent 合成验收

2026-12-19 通过同一个 `dispatch` 请求在同一资料库原子预留并并行派出两条合成任务。Codex 使用隔离假 CLI，ZCode 使用本机 0.18.4 CLI 和仅绑定回环地址的模拟 provider。没有调用真实模型账号，也没有导入真实项目数据。

- 两条任务使用不同工作目录，分别得到 `SYNTHETIC_CODEX_OK` 和 `SYNTHETIC_ZCODE_OK`，均为 completed。
- Codex 记录 CLI 版本和 `threadId`，ZCode 记录 CLI 版本、`sessionId` 与 `traceId`。
- SuperAI history 同处显示三条请求及回答。第三条 ZCode 任务收到前两条回答并返回 `SYNTHETIC_CONTEXT_OK`。
- ZCode provider 收到的两次请求均没有工具。两个合成工作目录文件摘要前后相同。

本次验收覆盖单次双 Agent 派单、原子预留、并行隔离、原生引用、上下文写回与续用。Codex 使用合成 CLI 边界，ZCode 使用本地模拟 provider。chat 的明确双 Agent 句式已做入口测试。真实账号、一般请求自动拆分和代码文件操作尚未验收。

另以 Codex CLI 0.177.3 通过 MVP 的 JSONL 执行路径完成一次独立合成目录只读任务，回答 `CODEX_LIVE_OK`。完成记录保存 `threadId` 和版本，新进程的 history 能读回结果，`TARGET.txt` 内容未改变。该次调用使用 CLI 临时会话模式，没有导入或修改 Codex 对话历史。

## 当前代码边界

superai.py 保存应用用例及 CLI，superai_store.py 负责 SQLite、迁移及原子文件发布，codex_executor.py 管理共用执行回执并调用 Codex，zcode_executor.py 管理隔离式 ZCode 调用，codex_history.py 负责来源读取与盘点。当前仍使用一个按归属分库的资料库，不同归属应指定独立路径。

reconcile 默认只对账。显式 resume-unstarted 会尝试按原快照启动尚无 execution.json 的预留任务，操作系统文件锁保证旧 worker 即使随后到达，也只能执行一次。已记录过启动且缺少完成证据时继续保留 unknown。

本轮本机全量历史接管已完成。可见对话原文及源文件位置分库保存，完整清单和例外在本机私有报告中。产品 CLI 仍要求用户按项目选择会话导入，按来源自动归类的持续批量同步尚未实现。

## 资料库迁移验收约定

A1.2 沿用现有 CLI 和 SQLite 事务接口。打开旧库时，结构升级与当前用例在同一事务中提交。升级中途遇到写入失败或权限拒绝时，CLI 返回错误，旧库的版本号、结构和原文均应完整回滚。排除故障后通过原 CLI 再次打开，升级到当前版本并回读原文。验收使用临时合成旧库，并核对失败前后的结构、版本及原始消息。

迁移故障验收已通过 tests/test_migrations.py。合成 v1 库升级至 v4 后注入盘满异常或 SQLite 权限拒绝，失败后完整结构、版本和消息保持一致。随后使用 history CLI 重试成功升级至 v6，中文原文可读，重复打开、完整性和外键检查通过。盘满场景为异常注入，物理介质实测继续按 A5 执行。

## 上下文快照与撤回验收约定

A1.7 使用 run 的既有持久记录作为快照。inspect 返回冻结提示词、prompt_hash、context_ids 和 context_selection，包含顺序、遗漏及截断范围。撤回只作用于未来选取，已预留和已完成尝试均按原记录回读。重放已有 attempt 沿用原快照，显式选取已撤回条目必须在创建新任务前拒绝。通过正常 CLI 和重新打开数据库核对截断文本与原文区间、实际送给执行器的文本、撤回后的历史证据及备份回读。

## 备份发布与失败约定

A6.4 的 MVP 部分继续沿用 backup、receive-history 和 inspect。备份独占创建目标名称，完成 SQLite 一致性快照、格式标记、完整性检查、文件与目录同步和摘要计算后才返回成功回执。目标已存在时返回错误，写入、校验或同步失败时清理本次目标文件。操作期间目标路径可能存在，使用方应等待成功回执后再携带或接回。接回损坏备份须返回错误且保留目标原记录。已有活动执行继续保留 unknown 和原始执行证据。完整交接记录恢复待 A4 相应数据模型实现后验收。

## 结果收取接口与状态约定

收取目标按已存在的父目录解析绝对路径并保留文件名，首次创建与重放返回相同路径形式。目标文件存在与否不应改变响应中的路径表示。

A2.6、A2.7 的 MVP 入口为 `collect --attempt <id> --output <json> --boundary <归属> --entry answer --entry execution`。entry 可重复选择 answer、prompt、execution，其中 answer 与 prompt 收取 UTF-8 文本副本，execution 保存原机 execution.json 的绝对引用。选项必填，输出携带实际选择、项目、归属、attempt、结果版本 1、提示词摘要、每项摘要及副本/引用类型。来源为终态 completed 或 failed，unknown 返回错误。归属参数必须匹配来源项目。

收取先写输出同目录临时文件，fsync 后在操作系统文件锁内检查目标并以原子替换发布，fsync 父目录后返回回执。单个 JSON 同时包含副本、引用和收取回执，发布之前不会出现半份正式记录。相同来源、选择和目标重复请求返回原回执，同目标改选条目或改来源返回冲突。同步失败保留可校验的完整目标，原请求重试核对并补同步；发布前失败清理临时文件。原机资料库、原始结果和既有收取文件保留。输出旁保留 .lock 锁文件作为稳定锁对象，进程退出后由操作系统释放锁；锁文件保留供后续调用复用。收取文本由显式 entry 选择决定，真实介质及跨系统行为在 A5 验收。

## 任务与执行关联接口约定

A2.1 为 run 增加可选 `--task-id`、`--step-id`、`--plan-version`、`--request`。前三项使用稳定字符串标识，request 保存用户原始要求，task 保存实际派单。默认分别为 attempt、single、1 和 task 原文。新任务在同一预留事务中保存 intent，其中含原始要求来源、taskId、stepId、planVersion、snapshotId 和 executionId。快照和执行标识首次生成后固定，同 attempt 指定不同关联信息返回冲突；省略参数重放使用已冻结关联。已有历史记录缺少关联时保留缺失事实，显式补写旧尝试关联被拒绝。

inspect 通过 context_selection.intent 回读原始关联；新任务执行记录和完成回执沿用预留的 executionId，原生会话引用另行保存。收取新任务结果时回执携带 intent，旧任务结果收取格式兼容。该实现复用现有 JSON 快照字段，资料库结构版本保持 v6。

## 结果清单接口约定

A2.5 的 MVP 入口为 `result --attempt <id>`，输出 resultVersion=1 的不可变文本结果清单，包含任务关联、来源项目、状态、实际提示词摘要、可收取条目和清单摘要。completed 必须有回答，failed 允许只有提示词及执行引用，unknown 返回错误。结果来自已有终态记录，终态冲突继续由 finish_run 拒绝。collect 按这份清单筛选条目，并随回执保存 manifestHash。该版本只声明文本副本与执行引用，文件产物及远端代码交付另行验收。

## MVP 交接接口与状态约定

handoff-export 要求 completed 尝试有 intent、来源相符且摘要完整的 collect 回执，以及显式目的归属。它沿用上游 planVersion，以 next-step 声明下游稳定步骤。required-entry 独立声明下游所需的 answer 或 prompt 文本，缺少已收取副本时仍可导出，接收评估必须返回具体缺项。只携带收取回执中已选择的文本副本。原机执行引用仅保留在原收取记录。原始用户要求及未选择上下文按原记录查询。

源码依赖使用项目内相对 file 路径和完整 commit ID，记录目标 refs/heads/ 分支、提交中文件的 SHA-256 及 Git blob ID。Git 根目录必须恰为工作目录，提交内的 .superai-project-id 必须等于项目 ID。当前工作区、目标分支必须包含该提交，必需文件的提交内容及实际字节必须一致，目录干净。普通文件以字节一致为准，跨机检出时应保留 LF，自动 CRLF 转换会报告文件内容变化。路径禁止绝对位置、反斜线、冒号、空段、点段及目录越界，符号链接和子模块条目暂不支持。

导出记录 delivery.source 为 local-git，externalStatus 为 unknown，保留来源尝试、结果清单摘要、执行关联和观测时间。外部评审与合入状态需要后续交付适配器补齐。JSON 复用收取的加锁、原子发布和幂等重试规则。目标文件应位于源码目录之外。

handoff-assess 仅读包及接收目录，不打开来源数据库或联系模型。校验包及各文本摘要，独立核对 requiredEntries，并要求当前 plan-version、step-id 匹配交接。Git 核对同时检查目标分支与 HEAD 中的项目身份、祖先关系和必需文件，返回现场 HEAD、分支提交、文件摘要、缺项及观测时间。ready 只代表该次观察的本地依赖满足。ready 返回 assessmentHash，覆盖交接摘要、工作区和现场证据。handoff-run 要求显式传入该摘要，先复核，再在派单预留事务内复查。检查失败时不创建尝试。接收项目需已登记相同目录和归属，资料库须位于检出目录之外。实际派单附上交接选取的文本，原始任务和交接摘要随意图保存。当前使用同步只读 Codex，复核覆盖到预留时点，外部进程随后修改文件仍可能改变执行现场。

## Windows 真实交接补充验收

Windows 10 22H2、Python 3.11.13、独立 Codex CLI 0.179.0，经 catbee 中转使用 gpt-6.1-sol、low 强度完成 B。临时 CODEX_HOME 显式配置 approval_policy=never 及 windows.sandbox=unelevated，执行仍使用 --sandbox read-only。B 实际读取合成文件并核对上游文本，返回 COUNT=22，重放与收取均通过，临时凭据配置已清理。执行 completed 只表示 CLI 成功返回非空回答，任务预期另以实际读取证据和期望输出核对。物理介质验收继续独立记录。

本项目后续模型验收统一使用 gpt-6.2-sol，推理强度限 low 或 medium，由任务需要选取。该约定适用于后续派出的验收任务。

## 非交互 Codex 执行策略

新 Codex 尝试在预留事务内保存 executionPolicy，明确 approvalPolicy=never、sandbox=read-only。Windows 采用已实测的 windowsSandbox=unelevated，执行参数从冻结策略生成。旧尝试缺少 executionPolicy 时使用相同平台默认值，原始快照保持可读。执行回执保存实际策略。策略只作用于子进程，模型与 provider 沿用该次 CODEX_HOME 的配置。Windows PowerShell 启动曾出现 0xC0000142，工具失败与最终回答分开留证，验收须实际读取文件并核对答案。

doctor 返回 Codex 的 approvalPolicy 和 Windows 沙箱模式，便于现场核对实际执行默认值。Windows 的 py 启动器可能指向已移除的解释器，验收使用 python 或 sys.executable 的完整路径。


## 显式批量历史导入

A1.4 使用 `import-map --mapping <JSON>`，映射格式为 superai-import-map-v1。顶层 boundary 与资料库归属一致，projects 为非空数组。每个项目声明 project、workspace 和 sessions，也可用 historyOnly=true 归档暂无工作区的资料。sessions 中每项明确 sessionId 与非空 files 数组，JSONL 或 JSONL.ZST 的分段文件属于同一会话。相对文件及工作区位置按映射文件所在目录解析。

整个映射先检查结构、重复项目、重复会话及跨归属冲突，再登记项目。成功项目中的每个会话单独提交，声明的 sessionId 必须与原文件相同。某会话失败保留其他已完成会话，重试同一映射自动去重。项目登记冲突逐项目报告并继续其他项目。输出包含映射摘要、实际来源位置、项目归属、会话成功/失败/无可见文本状态、原文及去重数量、未完成尾行数量和处理范围。部分失败退出 1，映射错误退出 2，全成功退出 0。

处理范围为用户原文和助手最终文本及各自来源定位。工具输出、系统及开发者指令、环境注入和附件二进制保留在来源文件中，报告标明这些范围供接手时核对。无可见对话的会话登记会话来源，状态为 empty，写入 0 条消息。映射仅表示本次用户明确选择的来源，不推断公司/个人归属。不同归属使用不同映射和资料库。

```json
{
  "format": "superai-import-map-v1",
  "boundary": "personal",
  "projects": [
    {
      "project": "demo",
      "workspace": "./project",
      "sessions": [
        {"sessionId": "synthetic-session", "files": ["./session.jsonl"]}
      ]
    }
  ]
}
```


## 项目接手摘要

A1.8 使用 brief --project，支持活动项目及历史备份。返回项目归属、当前目录、消息及会话数、最近 6 条消息、最近要求、目标原文、未知执行及缺失资源列表。每条文本保留 messageId、role、source、source_file 和 source_line，撤回状态随历史展示。当前目标由调用方显式传入 goal-message 选择一条有效用户消息，助手回答、其他项目消息和已撤回内容不能选为目标。未选择时 currentGoal 为空，latestRequest 作为最近可查要求返回，并在 pendingChecks 中标明目标尚待确认。

摘要检查当前工作目录、导入来源文件、原运行目录与执行日志引用是否仍存在，缺项携带原始位置及关联来源。history-only 项目列出源码待恢复项。工具输出和附件仍留在来源，摘要标明可导入文本范围；仅从文本消息不能确认附件已经恢复。brief 不联系模型、不派单、不变更目标和上下文。输出 currentGoal 的原文供继续派单时引用，未来计划语义与长期规则仍按各自工单演进。

Windows 完整合成接手包可用 `python tools/check_mvp_package.py --handoff-output artifacts/SuperAI-MVP-Windows-handoff.zip` 构建。该命令核对当前 MVP 源码包，生成 Git bundle、交接 JSON、内容摘要与 PowerShell 指南，再在新目录从 bundle 检出并评估。先运行 build_mvp_package.py，CI 通过同一入口构建并上传此包。

## 停止、资源清单和批量对账

`stop --attempt ID --reason TEXT` 持久记录停止原因，并按平台执行 best-effort 进程停止。返回 `resources=retained-until-confirmed`，调用方继续把工作区视为占用。当前 Codex 能力声明为 process-stop，适配器未提供原生 cancel 证据。`confirm-stopped --attempt ID --evidence TEXT` 只有执行进程不可见且没有完成回执时才将状态转为 stopped 并释放范围。迟到完成回执拒绝写入旧尝试，旧结果和停止证据保留。

停止后用 `resources` 查看执行目录、日志、execution.json、进程状态和残留文件。该命令只读，不删除文件。`reconcile-all` 逐尝试重读 completion.json，已完成和失败回执幂等应用，缺完成证据的 unknown 继续保留。更正派单必须使用新 attemptId，停止前的旧 attemptId 仍可查询，独立目录任务不受影响。


## 日常总览和 MCP

`overview` 汇总所有项目的归属、当前目标、最近要求、待核查执行、缺失资源和运行摘要。它只读，不替用户选择目标，也不自动派单。历史与笔记通过 `history --contains` 检索，来源文件和行号保留在结果中。`doctor` 检查本机运行时、Codex、ZCode 和沙箱依赖，不写入资料库。

`mcp_server.py <database>` 提供 stdio JSON-RPC 的 initialize、tools/list 和 tools/call。第一版暴露 projects、overview、history、brief、inspect、result、resources 七个只读工具，工具调用复用同一 Python 用例和同一资料库。错误返回 JSON-RPC error，服务进程不执行未列入工具表的操作。两个客户端可以各自启动服务，结果直接回读同一持久记录。派单与收取仍通过 CLI 用例，接入写操作时必须复用相同幂等入口。


## 图形界面入口

`superai_ui.py` 是本机浏览器界面，默认只绑定 127.0.0.1。页面显示项目归属、工作区、消息/任务数量、当前目标、待核查、缺失资料和执行资源，接手摘要页面显示最近要求、目标来源和缺项。它只调用 overview、projects、brief 三个已有只读用例，派单和停止按钮将在同一用例完成后接入，避免界面另写一套状态逻辑。


## U 盘自带运行时

发布包分别在 Windows 和 Ubuntu 构建 one-file 可执行程序，运行时和 Python 标准库一起内置。Windows 用户可双击 `portable/run.cmd`，Ubuntu 用户运行 `portable/run.sh`，两者将默认 SQLite 资料库放在同一 U 盘 `data/personal.db` 并打开本机浏览器。首次启动不需要目标机安装 Python。Codex/ZCode 缺失只会阻塞模型执行，不阻塞会话规划、事件记录、历史查询、交接评估和结果回读。Codex 桌面应用可选连接 U 盘上的 MCP 可执行模式，settings 显示配置命令。

## 会话索引任务工作台

SuperAI 会话是任务和事件的可视主轴。导入的 Codex 原始会话按来源显示为可回看的历史条目，继续历史会创建新的 SuperAI 会话，保留原始导入记录。新任务会话先记录用户要求，再写入 SuperAI 的路由说明、派单事件、执行器结果和收取回执。路由按本机可用工具及请求中明确的 Agent 名称选择 Codex/ZCode，选不到执行器时标记 blocked 并保留请求。每个会话有独立 planVersion，补充要求生成新版本，运行中的会话拒绝重复并发派单。

图形界面使用同一任务用例，左侧按项目和会话索引，中央按时间线显示谁说了什么、SuperAI 作了什么安排、Agent 实际回了什么，右侧汇总阶段。用户只向 SuperAI 发消息，执行端选择由 SuperAI 完成。MCP 也暴露相同的 start_session、send_message、dispatch_session、sessions 工具。

输入框采用 Enter 发送、Shift+Enter 换行，输入法组词期间保留回车选词行为。执行期间显示正在回复并阻止重复发送，提交错误显示在输入框旁。助手回复与系统事件分别标明来源，错误原文、执行引用及收取摘要默认折叠在技术详情中。

会话派单支持历史项目问答，通过显式 historyChat 意图调用原派单用例，在资料库旁的 `.conversations` 独立会话目录运行，使用该项目的历史上下文。项目继续保留 history-only 归档状态，常规源码任务沿用源码目录检查。每次问答仍保存快照、执行引用、回答与收取回执。真实 Codex 的隔离合成问答已返回历史中的验证词，补充回归覆盖历史问答和常规源码任务的各自入口。

## 发行介质的免预装运行时

`tools/build_portable.py` 在目标 OS 上用 PyInstaller 打包 Python 运行时、UI、CLI、MCP 和标准库。GitHub Actions 分别生成 Windows x64 与 Linux x64 zip。Windows 双击 portable/run.cmd，Ubuntu 运行 portable/run.sh，程序将 SQLite 放在 U 盘 data/personal.db。构建验收会暂时把 PATH 限制为仅应用目录，启动 UI、查询空项目并调用 MCP initialize，确认运行不依赖目标机 Python。Codex/ZCode 是可选执行工具，缺少时会话仍可规划、显示和保存。\n
Codex 桌面应用的 MCP 连接可在设置中选择 U 盘 app，使用 --mode mcp --database 参数。每台 Codex 应用只需将配置指向当前 U 盘路径，重插后路径改变时重新选择介质位置。此项是客户端本机设置，不影响 U 盘独立图形界面。

## 统一工作站与受管任务接口

统一工作站保存用户与 SuperAI 的编排对话。桌面主区左半展示选中的受管任务，右半展示持续存在的 SuperAI 工作站，左侧导航按执行端、项目、任务三级组织。点击工作站回复中的任务卡片可定位具体任务。历史导入资料通过设置访问，工作站使用用户已导入且归属一致的资料作为参考。

工作站消息先生成结构化编排结果，包含面向用户的 Markdown 回复及零个或多个任务。一般讨论允许返回空任务列表。编排输入包含工作站最近对话、当前选择项目、各项目可用状态、成功派单的执行端统计和已派任务状态。首版编排推理复用本机配置的 Codex 模型，执行端仍由现有 Codex/ZCode 适配器提供，模型配置沿用 6.2-sol/low。任务选择必须落在已登记且归属一致的项目内。

| 入口 | 请求与返回 |
| --- | --- |
| GET /api/workstation | 返回工作站 turns、关联任务卡片、执行端可用情况。 |
| POST /api/workstation/messages | requestId、text、可选 project，返回持久 turn 和任务关联。相同 requestId 与内容重试复用原记录，内容变化返回冲突。 |
| GET /api/managed-tasks | 返回 SuperAI 受管任务及可读状态，含 agent、project、sessionId、当前派单及结构化回执。 |
| GET /api/sessions/{sessionId} | 回读 SuperAI 派单及回执事件，沿用原会话读取用例。 |
| MCP workstation、workstation_message、managed_tasks | 复用对应工作站和受管任务用例。 |

工作站消息异步受理，MCP 客户端通过 workstation 或 managed_tasks 查询关联任务与完成回执，界面定期读取相同记录并更新卡片。

派单协议固定关联 sessionId、attemptId、planVersion、agent 和 project。回执包含 receiptVersion、attemptId、sessionId、agent、project、state、answer、nativeRef、collection 引用。执行完成与收取失败分别表达。执行端内部推理、工具日志及用户在原生执行端独立开展的对话由原生执行端管理。历史导入保留为显式记忆来源。技术诊断沿原尝试引用查看。重复工作站请求复用同一批任务，部分执行失败时其余独立任务继续。

编排计划持久化后才创建关联任务，任务建立与工作站关联在同一事务提交，再通过已有派单入口执行。启动状态不明时沿用原尝试查询。Markdown 在本机通过 markdown-it-py 渲染，支持表格、列表、引用、代码块及链接，并禁用原始 HTML。
