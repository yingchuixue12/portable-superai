# SuperAI 架构基线与实施顺序

当前实施优先遵循 [MVP 最小闭环](SuperAI-MVP.md)，本文件和 v1 API 保存产品设计方向，按实际验证调整。原有需求与 V01–V12 验收矩阵继续提供产品目标。仓库内 prototype 是从 U 盘逐文件复制的历史实现，行为以回归证据为准。根目录 superai.py 实现当前最小 CLI，完整 v1 API 待逐步演进。

## 产品目标与上下文所有权

SuperAI 是用户日常工作的统一入口，拥有项目目录、原始用户要求、已确认决定、计划版本、实际派单及返回结果。Codex、ZCode、后续 Claude Code 是执行适配器。历史 Codex 会话通过一次性或显式增量导入建立初始上下文。以后经 SuperAI 发起的工作，在同一个持久化流程中保存要求、上下文快照、派单和结果。

用户通过会话索引检查任务。一个会话集中展示用户要求、SuperAI 的安排、派往哪个执行端的实际任务、执行关联、状态及结果回执。全局任务主体由 SuperAI 持有，会话提供用户可查阅的工作视图。Codex、ZCode 作为可调用工具接入，适配器封装 CLI 或 MCP 等具体通信方式。

导入历史、资料库位置和跨机接手操作集中在设置中。项目归属在会话视图展示。派单与结果收取在对应会话形成可读事件，用户可以沿事件关联回查冻结任务及原生执行引用。

当前会话原型使用规则选择单个执行端，后台经 CLI 适配器运行并记录结果。全局自主规划、多步骤拆解及执行端 MCP 客户端接入继续作为产品目标维护，各项接入按实际测试记录能力。

项目目录记录稳定 projectId、资料归属和当前主机的实际路径。跨机会话依赖 projectId 与项目内相对路径定位。主机绝对路径只是带 hostId 的位置记录。用户自己的目录索引负责发现工程，项目元数据负责验证身份。已有公司记忆可在公司项目范围内读取，导出时逐项检查携带范围。

## 模块边界

| 模块 | 内聚的责任 | 依赖方向 |
| --- | --- | --- |
| project | 项目标识、资料归属、主机工作区定位、资源范围 | 向用例提供项目记录 |
| context | 历史导入、原文与来源、搜索、版本与撤回、上下文快照 | 读取 project，调用存储端口 |
| orchestration | 关联原始要求、选适配器、依赖评估、冻结实际派单 | 调用 context、host、handoff |
| host | 持久受理、执行预留、同范围冲突、停止事实、结果发布 | 调用存储与执行适配器端口 |
| collection | 选择副本或引用、校验、事务回执、收取重试 | 读取 host 结果，写携带记录 |
| handoff | 打包交接证据、核对当前项目与工作区、返回缺项 | 读取 project、context、delivery、Git 现场 |
| adapters | Codex/ZCode 的进程、原生会话、事件、停止能力 | 实现 host 所需执行端口 |
| storage / delivery | SQLite 事务、文件发布、Git 与外部交付证据查询 | 实现上层端口，外部原始状态保留来源 |
| CLI / MCP | 参数与结果映射、入口能力展示 | 调用同一组应用用例 |

业务模块不导入具体 Codex/ZCode 客户端。适配器不直接改核心数据库。每次运行绑定 adapterId 与 adapterVersion，返回原生会话引用和可观察事件。自动选 Agent 在显式双 Agent 验收通过后实现。当前 Codex 窗口代为调用 ZCode 工具的能力，应标记为依赖当前客户端。

部署先采用一个本机 Python 进程和 SQLite。CLI 与 MCP 复用应用层，按任务需要引入独立主机执行进程。先保留实际模块边界，等用例实现时拆文件。API 是进程边界的语义合同，JSON 编码供 CLI、MCP 或后续 HTTP 传输复用。

## 基础设施端口

| 端口 | 输入与返回 | 失败及重试 |
| --- | --- | --- |
| Executor.describe | adapterId → adapterVersion、能力及当前环境 | 依赖缺失返回 unavailable 及缺项 |
| Executor.start | executionId、冻结任务文本、快照、workspace、resources → state、nativeRef、observedAt | 预留由 host 持有，适配器按 executionId 识别重放；无法核实启动返回 unknown |
| Executor.inspect | executionId、nativeRef、cursor → state、事件列表、nextCursor、observedAt | 每条事件含 eventId 与 source，重复事件去重，断线保留 unknown |
| Executor.cancel | executionId、nativeRef、reason → stopRequested、停止证据或 unknown | 能力表未声明 cancel 时返回缺项，由司会安排现场核对 |
| Delivery.read | projectId、attemptId、deliveryRef → pending/failed/delivered/unknown、目标分支、实际提交及证据 | 无法读取保留 unknown，按原关联补查 |
| UnitOfWork | 开始事务、按版本更新、提交或回滚 | 对同一资料库事务原子化，跨库使用持久意图及回执对账 |
| ArtifactStore | 写临时对象、校验、发布摘要 → 内容摘要和相对位置 | 未完成对象不进入清单，按摘要校验重试 |

可选 resume 端口在执行器真实恢复能力验证后增加版本。传输层把基础设施错误映射为统一应用错误，同时保留 executionId 和原始诊断引用。

## 数据与事务

- 随身资料库保存项目目录、原始会话、上下文条目、快照、派单意图、回执、计划与交接记录。公司范围使用独立资料库及项目根目录。公开仓库保存程序、契约、合成样例。资料库由单个主机持有写入锁，同一介质在换机前关闭写入并安全移除，网络共享盘的并发 SQLite 写入另行验证。
- 主机库保存稳定 hostId、受理记录、执行预留、适配器版本、原生引用、停止证据及不可变结果。两个数据库通过稳定标识及幂等协议协调，分别提交本地事务。
- 大文件写入同一文件系统上的临时文件，校验并原子改名后才发布清单。收取先复制并校验，再在携带库提交清单和回执。失败保留主机原件与上次完整记录。
- 每个业务任务有 taskId、planVersion、stepId。每次重派有新 attemptId。原请求可通过 requestId 查找。相同幂等标识和相同内容返回原记录，相同标识修改内容返回 conflict。
- 每条上下文包含 sourceId、sourceRevision、contentHash、projectId、boundary、原文位置及观察时间。导入以来源版本去重，更新生成新版本。批次逐条提交，记录成功项和失败项，可从 checkpoint 续导。失败不清空已有记录。
- 上下文快照冻结选中条目的版本、顺序、截断位置和摘要，实际发给 Agent 的输入可回读。搜索支持项目及来源定位，历史原文另行保存。撤回影响未来快照，既有执行证据保留原引用及撤回标记。

## 状态、停止与冲突

执行状态采用 accepted → unknown → running → completed / failed / stopped。unknown 表示执行预留已持久化、启动结果可能已产生。首次启动失败若可证明未产生执行，可发布 failed 及证据。进程断线回到 unknown，须查询原执行。

stopRequested 单独记录。停止请求成功后，accepted、unknown、running 的资源占用继续有效。只有适配器或人工核对提供旧执行不再写入的证据，才能确认为 stopped 并释放资源。迟到结果保留在原 attemptId 下，关联停止事实，供核对外部影响。终态发布与停止确认须原子比较旧版本，防止迟到回包覆盖纠正后的派单。

同一个 attemptId 的 start 先在事务中预留唯一 executionId，再调用适配器。调用结果丢失时按 executionId 查询，不能因为找不到会话就重新启动。核心对同一主机的重叠受管资源实行事务互斥。首版将共享 checkout 的读写任务保守串行化，独立目录可并行。不同机器上的共享服务写入需要对应外部锁或人工核对，首版能力表标明限制。

同一任务由一个司会持有派单权。离线主机默认完成已接任务后等待。拔盘后续派需要明确任务范围及仍在运行的编排进程。新机无法联系旧机时保留 unknown 和资源占用事实，核对或隔离后接管。

结果状态、收取状态、代码交付状态、验收状态分别保存。进程退出、助手回合结束或 CI 通过分别形成对应证据。依赖评估针对当前工作区及指定上游 attemptId/resultVersion/contextSnapshotId。发起执行前再次检查现场，证据变更就返回 blocked。

## API 与错误约定

[API 契约](../contracts/v1.json) 是新增实现的字段来源，[生成参考](SuperAI-v1-API参考.md) 由检查工具生成。每个操作给出成功结果，错误统一含 code、message、retryable 和 details。预期缺项由 handoff.assess 返回 blocked，执行状态未知以 unknown 保存。临时网络错误返回 unavailable，调用方保留原 requestId/attemptId 查询。

所有请求携带 apiVersion 与 requestId。向同一个幂等作用域重试时保持原 payload。变更语义时提升 apiVersion，原型导入由显式迁移处理。v1 使用严格字段校验，增加必填字段或改变语义必须升级版本。版本探测失败返回 unsupported_version。

敏感归属在 project、context、collect 和 handoff 四个边界检查。公司资料导入公司范围时可搜索和使用，导出个人范围或公开输出时必须具有该条目的显式携带授权。实际授权记录与引用关联。项目目录分类是组织手段，隔离强度按执行器及系统能力另行声明。

## 与旧原型的差距

旧原型已有接单去重、执行预留、结果不可变、文本收取与 Git 证据评估。它的 scope 是单一字符串，taskId/stepId/planVersion 尚未表达。它使用 accepted/unknown/completed/failed，未实现独立停止请求与确认。每个尝试仅有结果版本 1，未实现上下文库和 Codex 导入。

旧交接只保存已存在的决定，缺少 B 所需决定的独立声明，不能识别被删除的全部决定。它把本机路径写入受理记录，引用在跨机后可能不可访问。真实调用的错误细节受到抑制，Windows CLI 的启动方式需要实机检验。新版须按本契约逐项补齐，已有原型作为对照样本保留。

## 开发顺序与通过条件

当前状态、子项及验收证据统一维护在 [项目总台账](SuperAI-项目总台账.md)。

| 工单 | 交付 | 验收条件 |
| --- | --- | --- |
| A0 | 架构、API、原型来源、双平台 CI | 契约自检、示例及原型离线回归在两个平台通过 |
| A1 | project/context 存储及 Codex 导入 | 多会话可枚举与搜索，增量导入幂等，失败可续导，归属及撤回有效 |
| A2 | host 接单、执行适配器、结果收取 | 回执丢失可查原尝试，未知状态阻止冲突重派，盘满或收取中断后回执一致 |
| A3 | 单窗口显式双 Agent | Codex/ZCode 独立目录收到可追溯任务与快照，接单及结果同处可查 |
| A4 | handoff 与 Windows 就绪包 | 缺决定、错项目、改动和回退均拦截，Ubuntu 实际模型执行及收取成功 |
| A5 | Windows 实机 | 独立解压，带空格路径读取，使用该机模型配置实际完成并收取，留存版本及结果 |
| A6 | 原生停止与受控重派、清理及恢复 | 停止事实核实前阻止冲突派单，独立任务继续，备份可恢复 |
| A7 | 日常入口、资料查找、MCP、配置与完整交付 | 统一入口找回历史、派单、收取并跨机续作，覆盖原需求与验收矩阵 |

A0 已有双平台工程基线证据，当前实施从 A1 开始，具体进度见总台账。原型 Linux 复跑可在 A0 后单独进行。原有 V01–V12 的完整产品验收仍需后续工单与真机证据，CI 使用合成数据。
