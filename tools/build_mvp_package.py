"""Build a source-only MVP acceptance package from an explicit allowlist."""

import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ["superai.py", "codex_history.py", "docs/SuperAI-MVP.md", "tools/accept_mvp.py"]


def main():
    output = ROOT / "artifacts"
    output.mkdir(exist_ok=True)
    archive = output / "SuperAI-MVP.zip"
    hashes = {}
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for name in FILES:
            data = (ROOT / name).read_bytes()
            hashes[name] = hashlib.sha256(data).hexdigest()
            package.writestr(name, data)
        guide = (ROOT / "docs/SuperAI-MVP接手指南.md").read_bytes()
        package.writestr("README.md", guide)
        hashes["README.md"] = hashlib.sha256(guide).hexdigest()
        package.writestr("MANIFEST.json", json.dumps({"format": 1, "files": hashes}, indent=2))
    with zipfile.ZipFile(archive) as package:
        if package.testzip() is not None:
            raise SystemExit("Package CRC check failed")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / "MVP-SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    print(f"Built {archive.name}, SHA256 {digest}")


if __name__ == "__main__":
    main()
