"""Comprehensive test suite for structured-output-guard."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from structured_output_guard import (
    StructuredOutputError,
    StructuredOutputGuard,
    extract_and_repair_json,
    validate_json_schema,
)
from structured_output_guard.cli import main as cli_main


SCHEMA = {
    "type": "object",
    "required": ["name", "score", "status", "tags"],
    "additionalProperties": False,
    "properties": {
        "name": {"type": "string", "minLength": 2, "maxLength": 40, "pattern": "^[A-Z]"},
        "score": {"type": "integer", "minimum": 0, "maximum": 100},
        "status": {"type": "string", "enum": ["ready", "pending", "blocked"]},
        "tags": {"type": "array", "minItems": 1, "items": {"type": "string"}},
    },
}


def test_repair_markdown_fence_single_quotes_trailing_commas_and_python_literals() -> None:
    noisy = (
        "Sure! Here is your JSON:\n"
        "```json\n"
        "{\n"
        "  'ok': True,\n"
        "  'note': None,\n"
        "  'items': [1, 2, 3,], // trailing comma\n"
        "}\n"
        "```\nLet me know if you need more!"
    )
    res = extract_and_repair_json(noisy)
    assert res.data == {"ok": True, "note": None, "items": [1, 2, 3]}
    assert "stripped_markdown_fence" in res.actions
    assert "normalized_single_quotes" in res.actions
    assert "normalized_unquoted_literals" in res.actions
    assert "removed_trailing_commas" in res.actions


def test_repair_truncated_closing_braces() -> None:
    truncated = '{"name": "Atlas", "nested": {"arr": [1, 2, {"k": "v"'
    res = extract_and_repair_json(truncated)
    assert res.data == {"name": "Atlas", "nested": {"arr": [1, 2, {"k": "v"}]}}
    assert "closed_truncated_delimiters" in res.actions


def test_validator_valid_payload() -> None:
    payload = {"name": "Datamatix", "score": 98, "status": "ready", "tags": ["ai", "fde"]}
    res = validate_json_schema(payload, SCHEMA)
    assert res.valid is True
    assert res.errors == ()


def test_validator_catches_all_constraint_types() -> None:
    bad = {
        "name": "a",
        "score": True,  # bool must NOT pass as integer!
        "status": "unknown",
        "tags": [],
        "extra_field": 123,
    }
    res = validate_json_schema(bad, SCHEMA)
    assert res.valid is False
    keywords = {e.keyword for e in res.errors}
    assert {"minLength", "pattern", "type", "enum", "minItems", "additionalProperties"} <= keywords
    prompt = res.format_repair_prompt()
    assert "$.score" in prompt
    assert "$.extra_field" in prompt


def test_guard_retries_with_validation_feedback_and_succeeds() -> None:
    guard = StructuredOutputGuard(SCHEMA, max_retries=2)
    prompts_seen: list[str] = []
    outputs = [
        '{"name": "bad", "score": 150, "status": "nope", "tags": []}',
        '{"name": "Datamatix", "score": 95, "status": "ready", "tags": ["prod"]}',
    ]

    def fake_llm(p: str) -> str:
        prompts_seen.append(p)
        return outputs[len(prompts_seen) - 1]

    res = guard.run("Generate report", fake_llm)
    assert res.attempts == 2
    assert res.data["name"] == "Datamatix"
    assert "$.score" in prompts_seen[1]
    assert "$.status" in prompts_seen[1]


def test_guard_raises_when_retries_exhausted() -> None:
    guard = StructuredOutputGuard(SCHEMA, max_retries=1)
    with pytest.raises(StructuredOutputError) as exc_info:
        guard.run("Generate report", lambda _: '{"name": "x"}')
    assert exc_info.value.attempts == 2
    assert len(exc_info.value.errors) > 0


def test_cli_repair_and_validate(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    schema_file = tmp_path / "schema.json"
    schema_file.write_text(json.dumps(SCHEMA), encoding="utf-8")
    broken_file = tmp_path / "broken.txt"
    broken_file.write_text(
        "Result: {'name': 'Datamatix', 'score': 99, 'status': 'ready', 'tags': ['ai',],",
        encoding="utf-8",
    )

    assert cli_main(["repair", str(broken_file), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["data"]["name"] == "Datamatix"

    assert cli_main(["validate", "--schema", str(schema_file), "--data", str(broken_file), "--repair", "--json"]) == 0
    val = json.loads(capsys.readouterr().out)
    assert val["valid"] is True
