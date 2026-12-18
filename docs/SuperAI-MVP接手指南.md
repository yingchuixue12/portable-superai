# SuperAI MVP 接手指南

这是可在 Ubuntu 使用的命令行原型，支持 Codex 会话导入、历史查询、带上下文派发只读任务及保存结果。需要 Python 3.11+ 和已配置的 Codex CLI。压缩会话需要 Python 3.14 的 compression.zstd，或本机可用的 zstd 命令。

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

chat 内直接输入任务，每次调用 Codex 并保存结果。输入 `/history` 回看最近消息，`/quit` 退出。当前执行模式为只读。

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

后台执行已在 Ubuntu 验证命令退出后继续。unknown 表示预留或执行尚待确认。原请求重放返回原记录，新的冲突任务会被拦住。完成回执已落盘时，reconcile 可以恢复尚未提交的数据库结果。默认只核对已发布结果。确认是预留后未启动的情况时，可显式运行 `reconcile --attempt task-001 --resume-unstarted`，程序通过文件锁及启动记录核对是否能按原快照继续。后台进程依赖电脑保持唤醒，注销、休眠与系统重启后的行为需另行验收。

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

完整实现范围及验收说明保存在程序的 `docs/SuperAI-MVP.md`。当前 Windows 真机、ZCode 接入、写代码任务和原生叫停仍在后续范围。
