"""Build a source-only MVP acceptance package from an explicit allowlist."""

import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ["superai.py", "superai_store.py", "codex_executor.py", "zcode_executor.py", "codex_history.py", "result_collection.py", "handoff.py", "mcp_server.py", "superai_ui.py", "task_board.py", "workstation.py", "workstation_ui.py", "requirements-runtime.txt",
         "docs/SuperAI-MVP.md", "tools/accept_mvp.py", "portable/run.sh", "portable/run.ps1", "portable/run.cmd", "portable/README.md"]


def main():
    output = ROOT / "artifacts"
    output.mkdir(exist_ok=True)
    archive = output / "SuperAI-MVP.zip"
    hashes = {}
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as package:
        def add_file(name, data):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 19, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            package.writestr(info, data)

        for name in FILES:
            data = (ROOT / name).read_bytes()
            hashes[name] = hashlib.sha256(data).hexdigest()
            add_file(name, data)
        guide = (ROOT / "docs/SuperAI-MVP接手指南.md").read_bytes()
        add_file("README.md", guide)
        hashes["README.md"] = hashlib.sha256(guide).hexdigest()
        add_file("MANIFEST.json", json.dumps({"format": 1, "files": hashes}, indent=2).encode())
    with zipfile.ZipFile(archive) as package:
        if package.testzip() is not None:
            raise SystemExit("Package CRC check failed")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / "MVP-SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    print(f"Built {archive.name}, SHA256 {digest}")


if __name__ == "__main__":
    main()
