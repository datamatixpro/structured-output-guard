"""structured-output-guard: Zero-dep JSON repair, JSON Schema validator, & bounded retry."""

from .guard import GuardResult, StructuredOutputError, StructuredOutputGuard
from .repair import RepairResult, extract_and_repair_json, repair_json
from .validator import ValidationErrorDetail, ValidationResult, validate_json_schema

__all__ = [
    "GuardResult",
    "RepairResult",
    "StructuredOutputError",
    "StructuredOutputGuard",
    "ValidationErrorDetail",
    "ValidationResult",
    "extract_and_repair_json",
    "repair_json",
    "validate_json_schema",
]
__version__ = "0.1.0"
