# SuperAI Windows 接手验收

这是独立的合成项目。A 把旧配置升级为 v2，并留下计算规则。B 需要读取交付提交中的
config.json 和 A 的决定，算出 TOTAL=21。交接来自封包时的本地 Git 快照。

## 在 Windows 新建接收目录

把 ZIP 解压到本机一个可写的普通目录。在该目录打开 PowerShell。需要 Python 3.11+、
Git 和 Codex CLI。本机 Codex 需已通过你自己的账号完成登录或配置。凭据由本机管理。

```powershell
py -3 --version
git --version
codex --version
py -3 receive_demo.py
```

如果用 python 启动 Python 3.11+，可把 py -3 替换为 python。
receive_demo.py 会从 project.bundle 本地检出 main，核对 handoff.json，然后将
task-B.txt 和已收取决定交给只读 Codex。最后收取结果，看到 TOTAL=21 和 PASS
即完成。Git 检出可以离线进行，模型调用需要接收机的模型连接。

保留命令输出作为验收记录。遇到阻塞时保留 missing 列表。遇到执行失败时保留接单状态
和结果摘要，原目录可用于检查。想从零重跑，可以把原 ZIP 解压到一个新的空目录。

- superai.py 是执行入口。
- project.bundle 是合成项目的完整 Git 历史和交付分支。
- handoff.json 包含 A 的提交、文件版本、已收取决定及其回执。
- task-B.txt 是派给 Codex 的 B 任务原文。
- receive_demo.py 在接收端创建任务库和结果库，运行并验证 B。
