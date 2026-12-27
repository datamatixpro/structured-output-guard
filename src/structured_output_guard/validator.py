"""Pure-stdlib JSON Schema validator with crisp machine-readable repair hints."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ValidationErrorDetail:
    path: str
    keyword: str
    message: str
    hint: str

    def to_dict(self) -> dict[str, str]:
        return {
            "path": self.path,
            "keyword": self.keyword,
            "message": self.message,
            "hint": self.hint,
        }


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: tuple[ValidationErrorDetail, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "error_count": len(self.errors),
            "errors": [e.to_dict() for e in self.errors],
        }

    def format_repair_prompt(self) -> str:
        if self.valid:
            return "Output is valid."
        lines = ["Your previous JSON output failed schema validation. Fix ALL errors below and return ONLY valid JSON:"]
        for idx, err in enumerate(self.errors, start=1):
            lines.append(f"{idx}. Path {err.path} [{err.keyword}]: {err.message} -> Hint: {err.hint}")
        return "\n".join(lines)


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return True


def _validate_node(value: Any, schema: dict[str, Any], path: str, errors: list[ValidationErrorDetail]) -> None:
    if "const" in schema and value != schema["const"]:
        errors.append(
            ValidationErrorDetail(
                path=path,
                keyword="const",
                message=f"Expected constant value {schema['const']!r}, got {value!r}.",
                hint=f"Set {path} to exact value {schema['const']!r}.",
            )
        )

    if "enum" in schema and value not in schema["enum"]:
        allowed = schema["enum"]
        errors.append(
            ValidationErrorDetail(
                path=path,
                keyword="enum",
                message=f"Value {value!r} is not in allowed enum {allowed!r}.",
                hint=f"Choose one of {allowed!r} for {path}.",
            )
        )

    expected_type = schema.get("type")
    if expected_type is not None:
        types = [expected_type] if isinstance(expected_type, str) else list(expected_type)
        if not any(_matches_type(value, t) for t in types):
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="type",
                    message=f"Expected type {'|'.join(types)}, got {type(value).__name__} ({value!r}).",
                    hint=f"Convert {path} to type {'|'.join(types)}.",
                )
            )
            return

    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="minLength",
                    message=f"String length {len(value)} is less than minLength {schema['minLength']}.",
                    hint=f"Provide at least {schema['minLength']} characters for {path}.",
                )
            )
        if "maxLength" in schema and len(value) > int(schema["maxLength"]):
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="maxLength",
                    message=f"String length {len(value)} exceeds maxLength {schema['maxLength']}.",
                    hint=f"Shorten {path} to at most {schema['maxLength']} characters.",
                )
            )
        if "pattern" in schema and re.search(str(schema["pattern"]), value) is None:
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="pattern",
                    message=f"String {value!r} does not match pattern {schema['pattern']!r}.",
                    hint=f"Format {path} to match regex {schema['pattern']!r}.",
                )
            )

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="minimum",
                    message=f"Value {value} is less than minimum {schema['minimum']}.",
                    hint=f"Set {path} >= {schema['minimum']}.",
                )
            )
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="maximum",
                    message=f"Value {value} exceeds maximum {schema['maximum']}.",
                    hint=f"Set {path} <= {schema['maximum']}.",
                )
            )
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="exclusiveMinimum",
                    message=f"Value {value} must be strictly greater than {schema['exclusiveMinimum']}.",
                    hint=f"Set {path} > {schema['exclusiveMinimum']}.",
                )
            )
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="exclusiveMaximum",
                    message=f"Value {value} must be strictly less than {schema['exclusiveMaximum']}.",
                    hint=f"Set {path} < {schema['exclusiveMaximum']}.",
                )
            )

    if isinstance(value, dict):
        for req in schema.get("required", ()):
            if req not in value:
                errors.append(
                    ValidationErrorDetail(
                        path=f"{path}.{req}",
                        keyword="required",
                        message=f"Missing required property '{req}'.",
                        hint=f"Add required field '{req}' to object at {path}.",
                    )
                )

        props = schema.get("properties", {})
        for key, prop_schema in props.items():
            if key in value and isinstance(prop_schema, dict):
                _validate_node(value[key], prop_schema, f"{path}.{key}", errors)

        additional = schema.get("additionalProperties", True)
        extra_keys = [k for k in value if k not in props]
        if additional is False:
            for k in extra_keys:
                errors.append(
                    ValidationErrorDetail(
                        path=f"{path}.{k}",
                        keyword="additionalProperties",
                        message=f"Unexpected additional property '{k}'.",
                        hint=f"Remove disallowed field '{k}' from {path}.",
                    )
                )
        elif isinstance(additional, dict):
            for k in extra_keys:
                _validate_node(value[k], additional, f"{path}.{k}", errors)

    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="minItems",
                    message=f"Array has {len(value)} item(s); minimum is {schema['minItems']}.",
                    hint=f"Include at least {schema['minItems']} item(s) in {path}.",
                )
            )
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            errors.append(
                ValidationErrorDetail(
                    path=path,
                    keyword="maxItems",
                    message=f"Array has {len(value)} item(s); maximum is {schema['maxItems']}.",
                    hint=f"Limit {path} to at most {schema['maxItems']} item(s).",
                )
            )
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, elem in enumerate(value):
                _validate_node(elem, item_schema, f"{path}[{idx}]", errors)


def validate_json_schema(data: Any, schema: dict[str, Any]) -> ValidationResult:
    """Validate a parsed JSON object against a JSON Schema subset."""
    errors: list[ValidationErrorDetail] = []
    _validate_node(data, schema, "$", errors)
    return ValidationResult(valid=len(errors) == 0, errors=tuple(errors))
