"""Validate API schemas, examples, generated references and prototype provenance."""

import argparse
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]


def reference(schema, operations):
    lines = ["# SuperAI v1 API 参考", "", "由 `python tools/check_contracts.py --write` 生成。", "",
             "以下为完整产品 API 设计。当前可执行接口见 [MVP 说明](SuperAI-MVP.md)。", "",
             "API 的事务、幂等及跨模块约束见 [架构定案](SuperAI-架构定案与实施顺序.md)。", "",
             "## 操作", "", "| 操作 | 模块 | 请求 | 成功结果 | 语义 |", "| --- | --- | --- | --- | --- |"]
    for name, operation in operations.items():
        lines.append(f"| `{name}` | {operation['module']} | `{operation['request']}` | "
                     f"`{operation['response']}` | {operation['semantics']} |")
    for name, definition in schema["$defs"].items():
        if "properties" not in definition:
            continue
        lines.extend(["", f"## {name}", "", "| 字段 | 定义 | 必填 |", "| --- | --- | --- |"])
        for field, value in definition["properties"].items():
            description = json.dumps(value, ensure_ascii=False, sort_keys=True)
            required = "是" if field in definition.get("required", []) else "否"
            lines.append(f"| `{field}` | `{description}` | {required} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    schema = json.loads((ROOT / "contracts/v1.json").read_text(encoding="utf-8"))
    operations = json.loads((ROOT / "contracts/operations.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    examples = json.loads((ROOT / "contracts/examples.json").read_text(encoding="utf-8"))
    covered = set()
    for example in examples:
        valid = validator.is_valid(example["message"])
        if valid != example["valid"]:
            errors = [error.message for error in validator.iter_errors(example["message"])]
            raise SystemExit(f"Example {example['name']} disagrees with schema: {errors}")
        if valid:
            message = example["message"]
            covered.add((message["operation"], "request" if "payload" in message else message["outcome"]))
    for name, operation in operations.items():
        for direction in ("request", "response"):
            if operation[direction] not in schema["$defs"]:
                raise SystemExit(f"Unknown schema for {name} {direction}")
        if (name, "request") not in covered or (name, "ok") not in covered:
            raise SystemExit(f"Missing successful request/response example for {name}")
    generated = ROOT / "docs/SuperAI-v1-API参考.md"
    expected = reference(schema, operations)
    if args.write:
        generated.write_text(expected, encoding="utf-8")
    if not generated.exists() or generated.read_text(encoding="utf-8") != expected:
        raise SystemExit("API reference drift. Run python tools/check_contracts.py --write")
    provenance = json.loads((ROOT / "docs/prototype-source.json").read_text(encoding="utf-8"))
    for name, expected_hash in provenance["files"].items():
        actual = hashlib.sha256((ROOT / "prototype" / name).read_bytes()).hexdigest()
        if actual != expected_hash:
            raise SystemExit(f"Archived prototype changed: {name}")
    print(f"Checked {len(operations)} APIs, {len(examples)} examples and prototype hashes.")


if __name__ == "__main__":
    main()
