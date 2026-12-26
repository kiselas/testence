"""Pass a diagnostic failure to the DSL without retaining browser data."""

from typing import Any


class FingerprintFailure(dict[str, Any]):
    """Keep the engine's empty-dict contract for callers outside the DSL."""

    def __init__(self, *, invalid: bool = False) -> None:
        super().__init__()
        self.invalid = invalid
