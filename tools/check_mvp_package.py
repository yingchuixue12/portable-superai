"""Verify package contents against source and exercise its actual CLI after extraction."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from build_mvp_package import FILES, ROOT


def main(handoff_output=None):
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
        mapping = directory / "mapping.json"
        mapping.write_text(json.dumps({"format": "superai-import-map-v1", "boundary": "personal",
            "projects": [{"project": "demo", "workspace": str(workspace), "sessions": [
                {"sessionId": "synthetic-package", "files": [str(source)]}]}]}), encoding="utf-8")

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
        report = call("import-map", "--mapping", str(mapping))
        if report["results"][0]["sessions"][0]["status"] != "existing":
            raise SystemExit("Packaged mapping import replay did not reuse the source")
        brief = call("brief", "--project", "demo", "--goal-message", str(messages[0]["id"]))
        if brief["currentGoal"]["text"] != messages[0]["text"]:
            raise SystemExit("Packaged project brief did not preserve the source goal")
        seed = """
import argparse
import hashlib
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import superai
store = Path(sys.argv[2])
with patch.object(superai.shutil, 'which', return_value='codex'):
    superai.prepare_run(store, 'demo', 'packaged-result', 'Synthetic packaged result')
record = superai.inspect(store, 'packaged-result')
answer = 'COUNT=21'
superai.finish_run(store, 'packaged-result', {
    'attempt': 'packaged-result', 'promptHash': record['prompt_hash'], 'state': 'completed',
    'answer': answer, 'answerHash': hashlib.sha256(answer.encode()).hexdigest(),
    'diagnostic': 'synthetic completion for standalone collection acceptance',
})
"""
        subprocess.run([sys.executable, "-c", seed, str(code), str(database)],
                       check=True, capture_output=True, encoding="utf-8", timeout=20)
        collected = directory / "portable results" / "result.json"
        arguments = ("collect", "--attempt", "packaged-result", "--output", str(collected),
                     "--boundary", "personal", "--entry", "answer")
        receipt = call(*arguments)
        if receipt["receipt"]["entries"][0]["text"] != "COUNT=21":
            raise SystemExit("Packaged collection did not preserve the selected answer")
        if call(*arguments) != receipt:
            raise SystemExit("Packaged collection replay changed the receipt")
        def git(*arguments):
            return subprocess.run(["git", "-C", str(workspace), *arguments], check=True,
                                  capture_output=True, encoding="utf-8", timeout=20).stdout.strip()

        git("init", "-b", "main")
        git("config", "core.autocrlf", "false")
        (workspace / ".superai-project-id").write_bytes(b"demo\n")
        (workspace / "values.txt").write_bytes(b"COUNT=21\n")
        git("add", ".")
        git("-c", "user.name=Synthetic", "-c", "user.email=synthetic@example.invalid",
            "commit", "-m", "Synthetic package checkout")
        handoff = directory / "portable results" / "handoff.json"
        call("handoff-export", "--attempt", "packaged-result", "--collection", str(collected),
             "--output", str(handoff), "--boundary", "personal", "--commit", git("rev-parse", "HEAD"),
             "--target-ref", "refs/heads/main", "--next-step", "B", "--file", "values.txt",
             "--required-entry", "answer")
        database.unlink()
        check = call("handoff-assess", "--handoff", str(handoff), "--workspace", str(workspace),
                     "--plan-version", "1", "--step-id", "B")
        if check["status"] != "ready" or database.exists():
            raise SystemExit("Packaged handoff could not be assessed without the source database")
        if handoff_output is not None:
            bundle = directory / "project.bundle"
            git("bundle", "create", str(bundle), "refs/heads/main")
            guide = ROOT / "docs/SuperAI-Windows接手验收.md"
            contents = {"SuperAI-MVP.zip": archive.read_bytes(), "handoff.json": handoff.read_bytes(),
                        "project.bundle": bundle.read_bytes(), "README.md": guide.read_bytes()}
            # Recheck the self-contained fixture from its bundle, outside the original checkout.
            receiver = directory / "new receiver"
            subprocess.run(["git", "-c", "core.autocrlf=false", "clone", "--branch", "main",
                            str(bundle), str(receiver)], check=True, capture_output=True, timeout=20)
            independent = call("handoff-assess", "--handoff", str(handoff), "--workspace", str(receiver),
                               "--plan-version", "1", "--step-id", "B")
            if independent["status"] != "ready":
                raise SystemExit("Bundled checkout did not satisfy the handoff")
            output = Path(handoff_output).resolve()
            output.parent.mkdir(parents=True, exist_ok=True)
            manifest = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as package:
                for name, data in contents.items():
                    package.writestr(name, data)
                package.writestr("MANIFEST.json", json.dumps({"format": 1, "files": manifest}, indent=2))
            with zipfile.ZipFile(output) as package:
                if package.testzip() is not None:
                    raise SystemExit("Handoff package integrity check failed")
            digest = hashlib.sha256(output.read_bytes()).hexdigest()
            output.with_suffix(".sha256").write_text(f"{digest}  {output.name}\n", encoding="utf-8")
            print(f"Built {output.name}, SHA256 {digest}")
    print("Verified standalone CLI, Unicode history, collection replay and source-independent handoff.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handoff-output", type=Path)
    main(parser.parse_args().handoff_output)
