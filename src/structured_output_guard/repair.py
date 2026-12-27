"""Deterministic JSON extractor and auto-repairer for noisy LLM outputs."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RepairResult:
    """Result of deterministic JSON extraction and repair."""

    data: Any
    repaired_json: str
    actions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "data": self.data,
            "repaired_json": self.repaired_json,
            "actions": list(self.actions),
        }


_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*\n?(.*?)\n?```", re.S)


def _strip_comments(text: str) -> tuple[str, bool]:
    out: list[str] = []
    i = 0
    n = len(text)
    in_str: str | None = None
    escaped = False
    changed = False

    while i < n:
        ch = text[i]
        if in_str is not None:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            i += 1
            continue

        if ch in ('"', "'"):
            in_str = ch
            out.append(ch)
            i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "/":
            changed = True
            i += 2
            while i < n and text[i] != "\n":
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            changed = True
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i = min(n, i + 2)
        else:
            out.append(ch)
            i += 1
    return "".join(out), changed


def _extract_json_span(text: str) -> tuple[str, bool]:
    """Extract the first top-level JSON object/array span from surrounding prose."""
    start = -1
    for idx, ch in enumerate(text):
        if ch in "{[":
            start = idx
            break
    if start == -1:
        return text, False

    stack: list[str] = []
    in_str: str | None = None
    escaped = False
    end = -1

    for idx in range(start, len(text)):
        ch = text[idx]
        if in_str is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            continue

        if ch in ('"', "'"):
            in_str = ch
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if stack and stack[-1] == ch:
                stack.pop()
                if not stack:
                    end = idx
                    break

    extracted = text[start : end + 1] if end != -1 else text[start:]
    changed = extracted != text.strip()
    return extracted, changed


def _convert_single_quotes(text: str) -> tuple[str, bool]:
    """Convert single-quoted JSON strings/keys to double-quoted strings safely."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_double = False
    in_single = False
    escaped = False
    changed = False

    while i < n:
        ch = text[i]
        if in_double:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            i += 1
            continue

        if in_single:
            if escaped:
                if ch == "'":
                    out.append("'")
                elif ch == '"':
                    out.append('\\"')
                else:
                    out.append("\\" + ch)
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == "'":
                out.append('"')
                in_single = False
            elif ch == '"':
                out.append('\\"')
            else:
                out.append(ch)
            i += 1
            continue

        if ch == '"':
            in_double = True
            out.append(ch)
        elif ch == "'":
            in_single = True
            changed = True
            out.append('"')
        else:
            out.append(ch)
        i += 1

    return "".join(out), changed


def _normalize_literals_outside_strings(text: str) -> tuple[str, bool]:
    """Replace Python/JS unquoted True/False/None/undefined literals outside strings."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    escaped = False
    changed = False
    mapping = {
        "True": "true",
        "False": "false",
        "None": "null",
        "NULL": "null",
        "undefined": "null",
    }

    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            i += 1
            continue

        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue

        if ch.isalpha():
            j = i
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j]
            if word in mapping:
                out.append(mapping[word])
                changed = True
            else:
                out.append(word)
            i = j
            continue

        out.append(ch)
        i += 1

    return "".join(out), changed


def _remove_trailing_commas(text: str) -> tuple[str, bool]:
    """Remove trailing commas immediately preceding } or ] outside strings."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    escaped = False
    changed = False

    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            i += 1
            continue

        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue

        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                changed = True
                i += 1
                continue
        out.append(ch)
        i += 1

    return "".join(out), changed


def _close_truncated_delimiters(text: str) -> tuple[str, bool]:
    """Close any unclosed string, object, or array delimiters left by token truncation."""
    stack: list[str] = []
    in_str = False
    escaped = False

    for ch in text:
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            stack.append("}")
        elif ch == "[":
            stack.append("]")
        elif ch in "}]":
            if stack and stack[-1] == ch:
                stack.pop()

    if not in_str and not stack:
        return text, False

    repaired = text.rstrip()
    if in_str:
        repaired += '"'
    repaired = repaired.rstrip()
    if repaired.endswith(","):
        repaired = repaired[:-1].rstrip()
    elif repaired.endswith(":"):
        repaired += " null"
    while stack:
        repaired += stack.pop()
    return repaired, True


def extract_and_repair_json(raw_text: str) -> RepairResult:
    """Deterministically extract and repair malformed LLM JSON outputs."""
    if not raw_text or not raw_text.strip():
        raise ValueError("Cannot repair empty input.")

    stripped = raw_text.strip()
    try:
        parsed = json.loads(stripped)
        return RepairResult(
            data=parsed,
            repaired_json=json.dumps(parsed, indent=2),
            actions=(),
        )
    except json.JSONDecodeError:
        pass

    actions: list[str] = []
    candidate = stripped

    fence_match = _FENCE_RE.search(candidate)
    if fence_match:
        candidate = fence_match.group(1).strip()
        actions.append("stripped_markdown_fence")

    candidate, span_changed = _extract_json_span(candidate)
    if span_changed:
        actions.append("extracted_from_prose")

    candidate, comments_removed = _strip_comments(candidate)
    if comments_removed:
        actions.append("stripped_comments")

    candidate, quotes_fixed = _convert_single_quotes(candidate)
    if quotes_fixed:
        actions.append("normalized_single_quotes")

    candidate, literals_fixed = _normalize_literals_outside_strings(candidate)
    if literals_fixed:
        actions.append("normalized_unquoted_literals")

    candidate, commas_fixed = _remove_trailing_commas(candidate)
    if commas_fixed:
        actions.append("removed_trailing_commas")

    candidate, closed = _close_truncated_delimiters(candidate)
    if closed:
        actions.append("closed_truncated_delimiters")
        # Clean up any trailing comma revealed right before newly added closing braces
        candidate, commas_fixed2 = _remove_trailing_commas(candidate)
        if commas_fixed2 and "removed_trailing_commas" not in actions:
            actions.append("removed_trailing_commas")

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Unable to repair JSON after actions {actions}: {exc}") from exc

    return RepairResult(
        data=parsed,
        repaired_json=json.dumps(parsed, indent=2),
        actions=tuple(actions),
    )


def repair_json(raw_text: str) -> Any:
    """Convenience helper returning only the repaired Python object."""
    return extract_and_repair_json(raw_text).data
