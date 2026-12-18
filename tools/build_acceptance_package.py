"""Package the preserved synthetic receiver without runtime or personal state."""

import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    provenance = json.loads((ROOT / "docs/prototype-source.json").read_text(encoding="utf-8"))
    output = ROOT / "artifacts"
    output.mkdir(exist_ok=True)
    archive = output / "SuperAI-Windows-acceptance.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for name, expected in provenance["files"].items():
            data = (ROOT / "prototype" / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise SystemExit(f"Prototype source changed: {name}")
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 10, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            package.writestr(info, data)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / "SHA256SUMS.txt").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    with zipfile.ZipFile(archive) as package:
        if package.testzip() is not None:
            raise SystemExit("Archive integrity check failed")
    print(f"Built {archive.name}, SHA256 {digest}")


if __name__ == "__main__":
    main()
