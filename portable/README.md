# SuperAI 随身工作环境

这个目录把资料库放在 U 盘本身，Codex 是可选执行器。新机器没有 Codex 时，仍可打开图形界面、回读历史、查看接手摘要、检查交接包、查询失败证据和收取已有结果。调用模型前会由 doctor 明确报告缺少的工具，任务不会伪造 completed。

## Ubuntu

```sh
./portable/run.sh
./portable/run.sh doctor
./portable/run.sh cli brief --project demo
```

浏览器打开 `http://127.0.0.1:8765`。默认资料库是 U 盘 `data/personal.db`。可以用 `SUPERAI_DATA_DIR` 指向另一块私有盘。

## Windows PowerShell

```powershell
.\portable\run.ps1
.\portable\run.ps1 doctor
.\portable\run.ps1 cli brief --project demo
```

脚本只绑定本机回环地址。它不会把公司资料、凭据或模型配置复制进公开包。Codex 可在机器上单独安装，或由 `SUPERAI_PYTHON` 指向该机的 正式 portable zip 自带 Python 运行时，不需要目标机预装 Python；源码验收包中的脚本会回退到系统 Python。如果机器无法联网，离线能力仍然可用，真实模型任务等网络和 Codex 恢复后再重试。

## 资料库迁移

不要把数据库复制到当前系统的临时目录。默认路径是 U 盘的 `data/personal.db`，数据库与原始会话、任务、收取回执一起移动。工作源码可以在机器本地检出，接手时通过 `handoff-assess` 核对项目身份和提交。真实执行日志按原机位置保留引用。
