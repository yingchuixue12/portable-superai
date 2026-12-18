"""Check relative document links and traceability from acceptance to work items."""

import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\((?:<([^>]+)>|([^\s)]+))\)")
ACCEPTANCE = ROOT / "docs" / "SuperAI-首版接口契约与验收用例.md"
HANDOFF = ROOT / "docs" / "SuperAI-开工评审与Ubuntu交接.md"


def check_links(documents):
    errors = []
    for document in documents:
        text = document.read_text(encoding="utf-8-sig")
        for match in LINK.finditer(text):
            reference = urlsplit(match.group(1) or match.group(2))
            if reference.scheme or reference.netloc or not reference.path:
                continue
            target = (document.parent / unquote(reference.path)).resolve()
            if not target.is_relative_to(ROOT) or not target.is_file():
                errors.append(f"{document.relative_to(ROOT)}: missing link {reference.path}")
    return errors


def check_acceptance_mapping():
    contract = ACCEPTANCE.read_text(encoding="utf-8-sig")
    handoff = HANDOFF.read_text(encoding="utf-8-sig")
    cases = re.findall(r"^\| (V\d{2}) \|", contract, re.MULTILINE)
    work_items = re.findall(r"^\| \d{2} .*\|$", handoff, re.MULTILINE)
    mapped = set(re.findall(r"V\d{2}(?!\d)", "\n".join(work_items)))
    errors = []
    if not cases or len(cases) != len(set(cases)):
        errors.append("The contract needs unique acceptance IDs.")
    if set(cases) != mapped:
        errors.append(f"Unmapped acceptance IDs: {sorted(set(cases) - mapped)}")
        errors.append(f"Unknown IDs in work items: {sorted(mapped - set(cases))}")
    return errors


def main():
    documents = sorted(
        [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"),
         *(ROOT / "contracts").rglob("*.md"), *(ROOT / "prototype").rglob("*.md"),
         *(ROOT / ".github").rglob("*.md")]
    )
    errors = check_links(documents) + check_acceptance_mapping()
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked links in {len(documents)} documents and acceptance mapping.")


if __name__ == "__main__":
    main()
