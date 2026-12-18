"""Verify package contents against source and exercise its actual CLI after extraction."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from build_mvp_package import FILES, ROOT


def main():
    archive = ROOT / "artifacts/SuperAI-MVP.zip"
    expected = {name: (ROOT / name).read_bytes() for name in FILES}
    expected["README.md"] = (ROOT / "docs/SuperAI-MVP接手指南.md").read_bytes()
    with tempfile.TemporaryDirectory(prefix="superai packaged ") as folder:
        directory = Path(folder).resolve()
        code = directory / "unpacked app"
        code.mkdir()
        with zipfile.ZipFile(archive) as package:
            names = package.namelist()
            if len(names) != len(set(names)) or set(names) != set(expected) | {"MANIFEST.json"}:
                raise SystemExit("Unexpected or duplicate files in MVP package")
            manifest = json.loads(package.read("MANIFEST.json"))
            if manifest["format"] != 1 or set(manifest["files"]) != set(expected):
                raise SystemExit("Package manifest does not match source allowlist")
            for name, content in expected.items():
                if package.read(name) != content:
                    raise SystemExit(f"Package/source drift: {name}")
                if hashlib.sha256(content).hexdigest() != manifest["files"][name]:
                    raise SystemExit(f"Package hash mismatch: {name}")
            package.extractall(code)
        dispatch_help = subprocess.run([sys.executable, str(code / "superai.py"), "dispatch", "--help"],
                                       check=True, capture_output=True, encoding="utf-8", timeout=20)
        if "--codex-task" not in dispatch_help.stdout or "--zcode-task" not in dispatch_help.stdout:
            raise SystemExit("Packaged CLI did not expose both task inputs")
        workspace = directory / "workspace with spaces"
        workspace.mkdir()
        source = directory / "synthetic.jsonl"
        source.write_text(json.dumps({"type": "session_meta", "payload": {"id": "synthetic-package"}}) + "\n"
                          + json.dumps({"type": "event_msg", "timestamp": "2026-12-19T01:00:00Z",
                                        "payload": {"type": "user_message", "message": "中文上下文可回读"}},
                                       ensure_ascii=False) + "\n", encoding="utf-8")
        database = directory / "context.db"

        def call(*arguments):
            result = subprocess.run([sys.executable, str(code / "superai.py"), "--database", str(database),
                                     *arguments], check=True, capture_output=True, encoding="utf-8", timeout=20)
            return json.loads(result.stdout)

        call("project", "--project", "demo", "--workspace", str(workspace), "--boundary", "personal")
        if call("import-codex", "--project", "demo", "--file", str(source))["imported"] != 1:
            raise SystemExit("Packaged import failed")
        if call("import-codex", "--project", "demo", "--file", str(source))["imported"] != 0:
            raise SystemExit("Packaged import replay duplicated content")
        messages = call("history", "--project", "demo", "--contains", "中文")["messages"]
        if len(messages) != 1 or messages[0]["text"] != "中文上下文可回读":
            raise SystemExit("Packaged history did not round-trip Unicode")
    print("Verified package allowlist, hashes, standalone CLI, import replay and Unicode history.")


if __name__ == "__main__":
    main()
