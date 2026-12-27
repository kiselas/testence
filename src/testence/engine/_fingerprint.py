"""Pass a diagnostic failure to the DSL without retaining browser data."""

from typing import Any, Literal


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
