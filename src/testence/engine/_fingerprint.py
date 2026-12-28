"""Pass a diagnostic failure to the DSL without retaining browser data."""

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Literal, TypeGuard

# Preserve the one-argument Engine contract, including wrappers forwarding
# the current target. A nested diagnostic for another target is independent.
private_target: ContextVar[object | None] = ContextVar("private_fingerprint_target", default=None)


@dataclass(slots=True)
class FieldSample:
    """Destination for one bound check, never shared with a subsequent step."""

    engine: object
    target: object
    snapshot: dict[str, Any] | None = None


field_sample: ContextVar[FieldSample | None] = ContextVar("field_sample", default=None)


def valid_fingerprint(value: Any) -> TypeGuard[dict[str, Any]]:
    """Same diagnostic shape for browser replies and saved inline field samples."""
    return (
        isinstance(value, dict)
        and value.keys() == {"tag", "text", "classes", "id", "testid", "role", "ariaLabel"}
        and isinstance(value["tag"], str)
        and isinstance(value["text"], str)
        and isinstance(value["classes"], list)
        and all(isinstance(item, str) for item in value["classes"])
        and all(
            value[k] is None or isinstance(value[k], str)
            for k in ("id", "testid", "role", "ariaLabel")
        )
    )


def valid_field_fingerprint(value: Any) -> TypeGuard[dict[str, Any]]:
    return (
        valid_fingerprint(value)
        and value["tag"] in ("input", "select", "textarea")
        and value["text"] == ""
    )


class CandidateScanFailure(list[dict[str, Any]]):
    """Empty for list consumers, distinct from a successfully scanned empty page."""

    def __init__(self, reason: Literal["limit", "invalid", "error"] = "invalid") -> None:
        super().__init__()
        self.reason = reason


class FingerprintFailure(dict[str, Any]):
    """Keep the engine's empty-dict contract for callers outside the DSL."""

    def __init__(self, *, invalid: bool = False) -> None:
        super().__init__()
        self.invalid = invalid
