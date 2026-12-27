"""Command-line interface for structured-output-guard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .repair import extract_and_repair_json
from .validator import validate_json_schema


def _cmd_repair(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if not path.exists():
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 2
    raw = path.read_text(encoding="utf-8")
    try:
        res = extract_and_repair_json(raw)
    except ValueError as exc:
        print(f"Repair failed: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(res.to_dict(), indent=2))
        return 0

    print("structured-output-guard :: Auto-Repair Succeeded")
    print("=" * 52)
    print(f"Repair actions : {list(res.actions) if res.actions else ['none (already valid)']}")
    print(res.repaired_json)
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    schema_path = Path(args.schema)
    data_path = Path(args.data)
    if not schema_path.exists() or not data_path.exists():
        print("Error: schema or data file not found.", file=sys.stderr)
        return 2

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    raw_data = data_path.read_text(encoding="utf-8")

    try:
        if args.repair:
            parsed = extract_and_repair_json(raw_data).data
        else:
            parsed = json.loads(raw_data)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"Parse error: {exc}", file=sys.stderr)
        return 1

    result = validate_json_schema(parsed, schema)
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
        return 0 if result.valid else 1

    if result.valid:
        print("VALID :: Data conforms 100% to JSON Schema.")
        return 0

    print(f"INVALID :: {len(result.errors)} schema violation(s):")
    print(result.format_repair_prompt())
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="output-guard",
        description="Deterministic JSON auto-repair and JSON Schema validator.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_rep = sub.add_parser("repair", help="Extract and deterministically repair malformed JSON from a file.")
    p_rep.add_argument("file", help="Path to file containing noisy/malformed JSON.")
    p_rep.add_argument("--json", action="store_true", help="Output structured JSON report.")
    p_rep.set_defaults(func=_cmd_repair)

    p_val = sub.add_parser("validate", help="Validate JSON data against a JSON Schema.")
    p_val.add_argument("--schema", required=True, help="Path to JSON Schema file.")
    p_val.add_argument("--data", required=True, help="Path to JSON data file.")
    p_val.add_argument("--repair", action="store_true", help="Run deterministic JSON repair before validating.")
    p_val.add_argument("--json", action="store_true", help="Output structured JSON report.")
    p_val.set_defaults(func=_cmd_validate)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
