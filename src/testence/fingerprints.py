"""Memory of the last green run: what each step's element looked like when it worked.

This is the minimum state a heal proposal needs. Healenium keeps the equivalent in
PostgreSQL; a JSON file next to the tests is enough for us and has a property a
database does not: it is reviewable and diffable in the project's own repo, so a
proposed heal can be read as "this is what the element used to be".

Keyed by ``(test id, step intent)`` — intent, not locator, on purpose: the locator is
the thing that drifts, the intent is what stays true (the practice the whole DSL is
built around).

Each xdist worker reads the base and all worker shards, but publishes only its
own observations in ``fingerprints.<worker>.json``. A test can move between
workers on the next run. Per-key revisions in the shards distinguish a new
observation from a former owner's copy. A serial write folds the shards into
one reviewable base file in the original format.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from glob import escape
from pathlib import Path
from typing import Any

from testence.evidence import WORKER_ENV, sanitize, sanitize_text
from testence.evidence.sanitize import DEFAULT_POLICY, RedactionPolicy, _prepare, _PreparedSecrets

DEFAULT_STORE = Path(".testence") / "fingerprints.json"


class FingerprintStore:
    def __init__(
        self,
        path: Path | str = DEFAULT_STORE,
        worker: str | None = None,
        redact_values: tuple[str, ...] | list[str] = (),
        redaction_policy: RedactionPolicy = DEFAULT_POLICY,
        live_secrets: Callable[[], tuple[str, ...]] | None = None,
    ) -> None:
        """``live_secrets`` is asked on every write: a credential the login produced
        is learned after this store is created, and a snapshot would never mask it."""
        self.path = Path(path)
        self._known_redact_values = tuple(value for value in redact_values if value)
        self._live_secrets = live_secrets
        self._prepared: tuple[tuple[str, ...], _PreparedSecrets] | None = None
        self._policy = redaction_policy
        self.worker = worker if worker is not None else os.environ.get(WORKER_ENV, "")
        self.write_path = (
            self.path.with_name(f"{self.path.stem}.{self.worker}{self.path.suffix}")
            if self.worker
            else self.path
        )
        self._data = _read_json(self.path)
        self._revisions: dict[str, int] = {}
        self._owned: set[str] = set()
        pattern = f"{escape(self.path.stem)}.*{escape(self.path.suffix)}"
        self._shards = sorted(self.path.parent.glob(pattern))
        for source in self._shards:
            self._merge_shard(source)
        self._dirty = False

    @property
    def _redact_values(self) -> _PreparedSecrets:
        # Ask again for every field. EvidenceWriter publishes a new immutable
        # tuple on rotation. Only share the expansion of the identical snapshot
        # within this store, never a masked value or an element observation.
        live = self._live_secrets() if self._live_secrets is not None else ()
        last = self._prepared
        if last is not None and last[0] is live:
            return last[1]
        self._prepared = None
        values = (*self._known_redact_values, *(value for value in live if value))
        prepared = _prepare(values)
        if (
            type(live) is tuple
            and all(type(value) is str for value in live)
            and all(type(value) is str for value in self._known_redact_values)
        ):
            self._prepared = (live, prepared)
        return prepared

    def _merge_shard(self, source: Path) -> None:
        own = source == self.write_path
        for key, entry in _read_json(source).items():
            if not isinstance(entry, dict):
                continue
            # Legacy shards supersede the base, but have no ordering among themselves.
            revision = entry.pop("_revision", 0)
            if type(revision) is not int or revision < 0:
                continue
            previous = self._revisions.get(key, -1)
            if revision < previous:
                continue
            if revision > previous:
                self._owned.discard(key)
            elif self._data[key] != entry:
                # A tied conflict has no trustworthy winner. Keep a miss on both
                # sides until a fresh observation supersedes this revision.
                entry = {}
            if own:
                self._owned.add(key)
            self._data[key] = entry
            self._revisions[key] = revision

    @staticmethod
    def key(test_id: str, intent: str) -> str:
        return f"{test_id}::{intent}"

    def _key(self, test_id: str, intent: str) -> str:
        """What the store is keyed by: the masked id, plus a digest when masking changed it.

        Two variants whose ids differ only in a secret both read ``test[<redacted>]``
        once masked. Keyed by that alone they would overwrite each other's memory, so the
        identity of the original id stays in the key as a digest; the file shows no value.
        """
        shown = sanitize_text(test_id, secrets=self._redact_values, policy=self._policy, limit=500)
        if shown != test_id:
            shown += "~" + hashlib.sha256(test_id.encode("utf-8")).hexdigest()[:12]
        return self.key(
            shown,
            sanitize_text(intent, secrets=self._redact_values, policy=self._policy, limit=500),
        )

    def holds(self, test_id: str, intent: str, target: str) -> bool:
        """Whether the store has this step's fingerprint, taken for this same target."""
        entry = self._data.get(self._key(test_id, intent))
        if not isinstance(entry, dict) or entry.get("target_masked"):
            return False
        fingerprint = entry.get("fingerprint")
        if not isinstance(fingerprint, dict) or not fingerprint:
            return False
        recorded = sanitize_text(target, secrets=self._redact_values, policy=self._policy)
        # Two different selectors may have the same redacted description.
        return target == recorded and entry.get("target") == recorded

    def get(self, test_id: str, intent: str) -> dict[str, Any] | None:
        entry = self._data.get(self._key(test_id, intent))
        # Lifecycle events now use the full pytest nodeid to avoid collisions.
        # Fall back to the pre-migration short key so an existing last-green store
        # remains useful until the case is observed and recorded under its nodeid.
        if entry is None and "::" in test_id:
            entry = self._data.get(self._key(test_id.rsplit("::", 1)[-1], intent))
        fingerprint = entry.get("fingerprint") if isinstance(entry, dict) else None
        return fingerprint if isinstance(fingerprint, dict) and fingerprint else None

    def record(self, test_id: str, intent: str, target: str, fingerprint: dict[str, Any]) -> None:
        if not fingerprint:
            return
        recorded = sanitize_text(target, secrets=self._redact_values, policy=self._policy)
        # Resolve the persistent key last. A live supplier can publish new
        # secrets while protecting the observation.
        masked = sanitize(fingerprint, secrets=self._redact_values, policy=self._policy)
        key = self._key(test_id, intent)
        self._data[key] = {
            "target": recorded,
            **({"target_masked": True} if target != recorded else {}),
            "fingerprint": masked,
        }
        if self.worker:
            self._owned.add(key)
            self._revisions[key] = self._revisions.get(key, 0) + 1
        self._dirty = True

    def flush(self) -> None:
        self._prepared = None
        if not self._dirty:
            return
        if not self.path.parent.is_dir():
            self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.worker:
            entries = {
                key: {**self._data[key], "_revision": self._revisions[key]} for key in self._owned
            }
            _publish_shard(self.write_path, entries)
        else:
            self.write_path.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=1, sort_keys=True),
                encoding="utf-8",
                newline="\n",
            )
            # Retire only the shards that this serial store actually read.
            for shard in self._shards:
                shard.unlink(missing_ok=True)
            self._shards.clear()
        self._dirty = False


def _publish_shard(path: Path, entries: dict[str, Any]) -> None:
    """Readers opening a store during teardown should see a complete shard."""
    payload = json.dumps(entries, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return {}  # a corrupt cache must never fail a run
