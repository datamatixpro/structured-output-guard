"""Runnable demo showing deterministic JSON auto-repair + bounded schema retry."""

from __future__ import annotations

import json
from pathlib import Path

from structured_output_guard import StructuredOutputGuard


def main() -> None:
    schema = json.loads((Path(__file__).parent / "sample_schema.json").read_text(encoding="utf-8"))
    guard = StructuredOutputGuard(schema, max_retries=2)

    responses = [
        # Attempt 1: malformed prose + single quotes + invalid currency & negative total
        "Here you go:\n{'invoice_id': 'BAD', 'currency': 'GBP', 'total_usd': -10, 'approved': True, 'line_items': []",
        # Attempt 2: after receiving exact repair hints, LLM fixes schema errors (still has markdown fence + trailing comma)
        "Fixed:\n```json\n{\"invoice_id\": \"INV-9021\", \"currency\": \"USD\", \"total_usd\": 1450.5, \"approved\": true, \"line_items\": [{\"sku\": \"DMX-01\", \"qty\": 2,}],}\n```",
    ]
    call_idx = [0]

    def mock_llm(prompt: str) -> str:
        out = responses[call_idx[0]]
        call_idx[0] += 1
        return out

    res = guard.run("Extract invoice fields.", mock_llm)
    print(f"Succeeded in {res.attempts} attempt(s) | repair_actions={list(res.repair_actions)}")
    print(json.dumps(res.data, indent=2))


if __name__ == "__main__":
    main()
