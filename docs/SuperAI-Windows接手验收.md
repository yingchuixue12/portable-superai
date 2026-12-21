# SuperAI Windows 独立接手验收

本包包含当前 MVP 程序、合成 Git bundle 及交接 JSON。需要 Python 3.11+、Git。文件全部为合成样例，可在任意新建的可写目录解压。数据库与交接 JSON 放在检出目录之外。

在 PowerShell 中进入解压目录后执行。

```powershell
Expand-Archive -LiteralPath .\SuperAI-MVP.zip -DestinationPath .\app
git -c core.autocrlf=false clone --branch main .\project.bundle ".\Receiver With Spaces"
python .\app\superai.py doctor
python .\app\superai.py handoff-assess --handoff .\handoff.json --workspace ".\Receiver With Spaces" --plan-version 1 --step-id B
```

正常结果为 status=ready，退出码 0。保存 JSON 中的 assessmentHash。修改合成检出的 values.txt 后再次评估，应返回 blocked、退出码 1，并指出内容变化。恢复文件原始字节后应重新 ready。缺工具、错误目录或包损坏时保留 JSON 和退出码，读取错误通常退出 2。

真实 B 需要该机器已经配置可用的个人 Codex CLI 和中转。确保独立 CLI 的目录位于当前进程 PATH，并通过 doctor 核对版本。配置的模型为 gpt-6.2-sol，推理强度为 low 或 medium。将下面的 ASSESSMENT_HASH 替换为本次 ready 返回的实际值。

```powershell
python .\app\superai.py --database .\receiver.db project --project demo --workspace ".\Receiver With Spaces" --boundary personal
python .\app\superai.py --database .\receiver.db handoff-run --handoff .\handoff.json --workspace ".\Receiver With Spaces" --plan-version 1 --step-id B --assessment-hash ASSESSMENT_HASH --attempt B --task "Read values.txt using cmd.exe /d /c type values.txt. Compare with the upstream COUNT=21 text. If equal, add one. Reply only COUNT=22."
python .\app\superai.py --database .\receiver.db collect --attempt B --output .\B.json --boundary personal --entry answer --entry execution
python .\app\superai.py --database .\receiver.db brief --project demo
```

预期真实任务返回 COUNT=22，并保存原生线程引用。重复原 handoff-run 和 collect 命令应回读原记录。执行中断后用 inspect 和 reconcile 核对原 attempt，unknown 继续占用该目录。模型返回一段无法完成的说明也可能形成 completed，验收时应同时检查回答、工具事件及项目文件。

把输出 JSON、数据库路径、Python/Git/Codex 版本及任务的 execution.log 和 codex-events.jsonl 作为取证位置记录。临时模型配置留在本机的私有目录中。请按项目归属保存真实工作上下文。
