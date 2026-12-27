"""Bounded retry engine wrapping any LLM callable for guaranteed typed outputs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from .repair import extract_and_repair_json
from .validator import ValidationErrorDetail, validate_json_schema


class StructuredOutputError(RuntimeError):
    """Raised when an LLM fails to produce schema-valid output within max_retries."""

    def __init__(
        self,
        message: str,
        *,
        attempts: int,
        last_raw: str,
        errors: tuple[ValidationErrorDetail, ...],
    ) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.last_raw = last_raw
        self.errors = errors


@dataclass(frozen=True)
class GuardResult:
    data: Any
    attempts: int
    repair_actions: tuple[str, ...]
    raw_outputs: tuple[str, ...]


class StructuredOutputGuard:
    """Guarantees schema-validated JSON output via auto-repair + bounded LLM retries."""

    def __init__(
        self,
        schema: dict[str, Any],
        *,
        max_retries: int = 2,
        allow_auto_repair: bool = True,
    ) -> None:
        self.schema = schema
        self.max_retries = max(0, int(max_retries))
        self.allow_auto_repair = bool(allow_auto_repair)

    def run(self, prompt: str, llm_callable: Callable[[str], str]) -> GuardResult:
        raw_outputs: list[str] = []
        current_prompt = prompt
        last_errors: tuple[ValidationErrorDetail, ...] = ()

        for attempt in range(1, self.max_retries + 2):
            raw = llm_callable(current_prompt)
            raw_outputs.append(raw)

            repair_actions: tuple[str, ...] = ()
            try:
                if self.allow_auto_repair:
                    repaired = extract_and_repair_json(raw)
                    parsed = repaired.data
                    repair_actions = repaired.actions
                else:
                    parsed = json.loads(raw)
            except (ValueError, json.JSONDecodeError) as exc:
                err = ValidationErrorDetail(
                    path="$",
                    keyword="json",
                    message=f"Output was not parseable JSON: {exc}",
                    hint="Return ONLY a single valid JSON object/array with no prose.",
                )
                last_errors = (err,)
                current_prompt = (
                    f"{prompt}\n\n"
                    f"PREVIOUS OUTPUT COULD NOT BE PARSED AS JSON: {exc}\n"
                    f"Return ONLY valid JSON matching schema: {json.dumps(self.schema)}"
                )
                continue

            validation = validate_json_schema(parsed, self.schema)
            if validation.valid:
                return GuardResult(
                    data=parsed,
                    attempts=attempt,
                    repair_actions=repair_actions,
                    raw_outputs=tuple(raw_outputs),
                )

            last_errors = validation.errors
            current_prompt = (
                f"{prompt}\n\n{validation.format_repair_prompt()}\n"
                f"Target schema: {json.dumps(self.schema)}"
            )

        raise StructuredOutputError(
            f"Failed to obtain valid structured output after {len(raw_outputs)} attempt(s).",
            attempts=len(raw_outputs),
            last_raw=raw_outputs[-1] if raw_outputs else "",
            errors=last_errors,
        )
