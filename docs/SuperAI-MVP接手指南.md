## 随身工作环境

U 盘接收包中的 `portable/run.sh` 和 `portable/run.ps1` 是统一启动入口。它们把资料库默认放在 U 盘 `data/personal.db`，启动图形界面，不需要手写 Python 命令。新机器缺少 Codex 时，`doctor` 显示缺项，但历史、brief、handoff、collect、resources 和 MCP 查询继续可用。安装或恢复 Codex 后，使用同一资料库继续派单。

# SuperAI MVP 接手指南

这是可在 Ubuntu 使用的命令行原型，支持 Codex 会话导入、历史查询、显式选择 Codex 或 ZCode 派单及保存结果。需要 Python 3.11+ 和已配置的 Codex CLI。ZCode 还需要 ZCode CLI、Node.js 和 bubblewrap。压缩会话需要 Python 3.14 的 compression.zstd，或本机可用的 zstd 命令。

## 开始使用

在程序所在目录打开终端，先查看可用项目与会话。

```sh
python3 superai.py doctor
python3 superai.py projects
python3 superai.py codex-sessions --cwd-contains portable-superai
```

默认资料库位于用户目录的 `.local/share/superai/personal.db`。如果首次使用，先登记实际项目，再用上一步列出的 sessionId 选择导入。公司项目使用独立数据库，给每个命令加 `--database /实际私有目录/company.db`，登记时选择 company。

```sh
python3 superai.py project --project my-project --workspace /实际项目目录 --boundary personal
python3 superai.py import-codex --project my-project --session 会话ID
python3 superai.py history --project my-project --contains 关键词
python3 superai.py chat --project my-project
```

chat 内直接输入任务，每次调用 Codex 并保存结果。输入 `/history` 回看最近消息，`/dispatch` 逐项填写两个 Agent 的任务和工作目录，也可直接输入“让 Codex 做……，让 ZCode 做……”再填写独立工作目录。`/quit` 退出。当前执行模式为只读。

无法确定项目目录的旧会话可先只归档，历史仍可查询但不能派单。确认该会话所属项目并取得可用源码目录后，显式迁移项目记录才会开放执行。

```sh
python3 superai.py --database /私有目录/unclassified.db project --project old-project --boundary unclassified --history-only
python3 superai.py --database /私有目录/unclassified.db history --project old-project
python3 superai.py --database /私有目录/unclassified.db project --project old-project --workspace /已确认的项目目录 --boundary unclassified --relocate
```

## 后台执行和取结果

```sh
python3 superai.py run --project my-project --attempt task-001 --task "只读检查这个项目，结合历史说明下一步" --background
python3 superai.py inspect --attempt task-001
python3 superai.py reconcile --attempt task-001
```

每一单都可以指定 Agent 和它自己的工作目录。以下两条请求共享同一项目历史，可以分别后台执行并在 history 中并列查看状态、答案、CLI 版本和原生会话引用。

```sh
python3 superai.py run --project my-project --attempt codex-001 --agent codex --workspace /项目/codex-checkout --task "分析当前任务"
python3 superai.py run --project my-project --attempt zcode-001 --agent zcode --workspace /项目/zcode-checkout --task "结合 Codex 的已完成结果做文字交叉检查" --background
python3 superai.py history --project my-project
python3 superai.py inspect --attempt zcode-001
```

也可以在一次命令或一次 chat 操作中把两条任务一起提交。两边都必须使用互不重叠的本机工作目录。程序先原子预留两条请求，再并行执行，最后一并返回结果。

```sh
python3 superai.py dispatch --project my-project \
  --codex-attempt codex-002 --codex-task "检查 A 模块的接口" \
  --codex-workspace /项目/codex-checkout \
  --zcode-attempt zcode-002 --zcode-task "检查 C 模块的边界" \
  --zcode-workspace /项目/zcode-checkout
python3 superai.py history --project my-project
```

Codex 是默认 Agent。ZCode 使用 `~/.local/share/superai/zcode` 作为独立数据目录，可用 `--zcode-home` 显式指定路径。首版 ZCode 使用 bubblewrap、只读工作区、隔离 HOME 和空工具列表。任务可使用 SuperAI 已发给它的上下文文本，不能通过 ZCode 自行读取或写入项目文件。真实 ZCode 账号与代码文件访问尚未验收。

后台执行已在 Ubuntu 验证命令退出后继续。unknown 表示预留或执行尚待确认。原请求重放返回原记录，新的冲突任务会被拦住。重叠工作目录会阻止新任务，隔离目录可以并发。并行任务不会把另一条未完成任务的用户要求放进自己的快照。完成回执已落盘时，reconcile 可以恢复尚未提交的数据库结果。默认只核对已发布结果。确认是预留后未启动的情况时，可显式运行 `reconcile --attempt task-001 --resume-unstarted`，程序通过文件锁及启动记录核对是否能按原快照继续。后台进程依赖电脑保持唤醒，注销、休眠与系统重启后的行为需另行验收。

inspect 可以查看实际提示词、选中的上下文条目、预算截断记录和运行日志位置。默认预算为 60000 字符，使用最近消息及关键词匹配选择上下文。所有导入原文保存在资料库。需要明确使用某条历史时，在 run 加 `--context-id 消息ID`，可以重复指定。

## 备份与目录迁移

```sh
python3 superai.py backup --output /私有目录/history-backup.db
python3 superai.py --database /私有目录/history-backup.db history --project my-project
python3 superai.py project --project my-project --workspace /新的项目目录 --boundary personal --relocate
```

备份包含项目、导入文字、任务、实际提示词及已保存回答。原生执行日志和项目源码保留在原位置。备份标记为历史只读，避免把同一任务从备份再次执行。迁移项目目录要求先核对该项目的未知执行。

## 在新目录接回上下文

把 history-only 备份带到新环境，另行取得项目源码后，指定实际工作目录接收。来源项目须已经核对完未知执行。

```sh
python3 superai.py --database /私有目录/new-host.db receive-history --source /私有目录/history-backup.db --project my-project --workspace /本机项目目录
python3 superai.py --database /私有目录/new-host.db chat --project my-project
```

项目历史和已保存回答会接回，新任务使用新的尝试标识。原始运行记录可直接从备份 inspect 查询。

## 显式记录和撤回

```sh
python3 superai.py note --project my-project --id decision-001 --text "这次确认的项目决定"
python3 superai.py revoke --project my-project --message 消息ID --reason "该条目已过期"
```

history 提供消息 ID 及撤回标记。被撤回的条目从未来上下文选择中排除，已有记录及过去的实际提示词保留。修订内容使用新笔记 ID。

## 自行验收

下面命令创建一个全新的独立目录，并用本机 Codex 实际调用两次。预期结果依次为 MVP=21、MVP=22，最后显示 PASS。

```sh
python3 tools/accept_mvp.py --directory /私有目录/全新验收目录 --real-model --background
```

完整实现范围及验收说明保存在程序的 `docs/SuperAI-MVP.md`。chat 识别明确指派给两个 Agent 的句式，未标明 Agent 的普通请求不会自动拆分。Windows 后台运行、真实 ZCode 账号、ZCode 项目文件操作和原生叫停仍在后续范围。

## 选取结果带走

任务发布终态后，可显式选择要带走的条目。下例收取回答文本副本和原机执行引用，资料归属需与项目一致。

```sh
python3 superai.py result --attempt task-001
python3 superai.py collect --attempt task-001 --output /私有目录/task-001.json --boundary personal --entry answer --entry execution
```

answer 保存 UTF-8 回答副本，prompt 保存完整实际提示词副本，execution 保存原机 execution.json 引用。回执记录实际选择、摘要、尝试和版本。引用在另一台机器上可能需要回原机查询。重复同一请求返回原回执，改变选择或来源需另用输出路径。输出旁保留 .lock 锁文件供并发发布复用，进程退出会释放实际锁。发生错误时保留原机结果，按原请求重试。Windows 和真实 U 盘继续按现场验收执行。

## 保存任务、步骤和原始要求

```sh
python3 superai.py run --project my-project --attempt task-003 --task-id goal-001 --step-id analyze --plan-version revision-1 --request "用户原始要求" --task "实际发给 Agent 的只读任务"
python3 superai.py inspect --attempt task-003
```

inspect 的 context_selection.intent 保存这些关联及固定 snapshotId、executionId。省略关联参数时，单步任务以 attempt 为 taskId、single 为 stepId、1 为 planVersion。原始要求默认等于实际任务。重放时保留原关联，修改参数需新 attempt。

## 从独立检出检查交接

先在来源项目收取下游需要的文本。以下示例使用已完成的 A，项目须提交内容为项目 ID 的 `.superai-project-id`。将 `FULL_COMMIT_ID` 替换为实际完整提交值，接收端检出对应分支，并保留必需文件的原始字节。

```sh
python superai.py --database source.db collect --attempt A --output collected.json --boundary personal --entry answer
python superai.py --database source.db handoff-export --attempt A --collection collected.json --output handoff.json --boundary personal --commit FULL_COMMIT_ID --target-ref refs/heads/main --next-step B --file values.txt --required-entry answer
python superai.py handoff-assess --handoff handoff.json --workspace "receiver with spaces" --plan-version 1 --step-id B
```

交接 JSON 与数据库都放在检出目录外。接收端只需交接 JSON 和对应的 Git 工作区。评估成功退出码为 0，依赖缺失为 1，格式及读取错误为 2。交接中的外部交付状态为 unknown，本地核对结果及未满足依赖可在 JSON 中查看。交接文件携带所选上下文，按项目归属保管。

接收端登记同一项目 ID、归属和检出目录后，可以把评估返回的 `assessmentHash` 传给 `handoff-run`。命令重新读取工作区，证据发生变化时会要求重新评估。将以下示例中的 `ASSESSMENT_HASH` 和项目 ID 替换为实际值。

```sh
python superai.py --database receiver.db project --project demo --workspace "receiver with spaces" --boundary personal
python superai.py --database receiver.db handoff-run --handoff handoff.json --workspace "receiver with spaces" --plan-version 1 --step-id B --assessment-hash ASSESSMENT_HASH --attempt B --task "核对并继续 A 的结果"
python superai.py --database receiver.db collect --attempt B --output B.json --boundary personal --entry answer
```


## Windows SSH 与本机执行

Windows 10 22H2 已验证独立接手、C 到 D 盘迁移、中文历史、真实 Codex 文件读取及结果收取。需要独立 Codex CLI 可执行文件所在目录出现在当前进程 PATH。桌面应用存在时，SSH 会话仍可能找不到 CLI。可用 `python superai.py doctor` 检查入口、版本和执行策略。模型提供方使用当前 CODEX_HOME 的配置，密钥保存在该机器的私有配置中。

正式适配器保存并使用 approval_policy=never、read-only，以及 Windows unelevated 沙箱。非交互执行不等待人工审批。部分 SSH 环境启动 PowerShell 会返回 0xC0000142，合成只读任务可以明确使用 `cmd.exe /d /c type values.txt`。工具命令失败会留在 codex-events.jsonl 和 execution.log，completed 表示执行器成功返回文本，业务目标需要另行核对。当前模型验收使用 gpt-6.2-sol，强度为 low 或 medium。


## 批量导入已有会话

将项目归属和来源选择写入显式映射 JSON，结构见 docs/SuperAI-MVP.md 中的“显式批量历史导入”。每份映射对应一个归属和一个资料库。可用以下命令执行，重试沿用同一映射。

```sh
python superai.py --database personal.db import-map --mapping personal-import.json
```

命令输出逐项目及逐会话结果，保留实际来源文件定位，损坏会话报错时其他已完成会话仍可查询。部分失败退出 1，修复来源后再次执行即可。无源码目录的项目可声明 historyOnly=true，接收后可以查历史，恢复源码并显式迁移目录后再派单。附件二进制及工具输出保存在原来源，文本导入报告会说明处理范围。


## 接手时查目标和缺失资料

先读取项目摘要，核对最近要求、来源、执行状态和资料位置。

```sh
python superai.py --database personal.db brief --project demo
```

未选择目标时，latestRequest 保存最近要求，currentGoal 为空。确认一条用户消息代表本次目标后，将它的消息 ID 传入 goal-message。

```sh
python superai.py --database personal.db brief --project demo --goal-message 1
```

返回的目标原文带有会话来源和行号，未知执行及本机无法读取的原始文件、日志位置逐项列出。消息 ID 只在该资料库内使用，换机接收后按新库摘要重新选择。摘要也可以查询 history-only 备份。
