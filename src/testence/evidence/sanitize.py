"""Deterministic redaction and size limits applied before evidence is persisted.

Keys are matched by their parts, not only by an exact spelling: ``authToken``,
``session_token`` and ``X-Api-Key`` are the same secret to a reader and must be the
same secret to the redactor. Values that are secrets by their shape — a JWT, a
provider token prefix, a payment card number — are removed wherever they appear.

What is redacted beyond the built-in rules is a project decision recorded in
``RedactionPolicy``. The policy carries names, never values, so it can be written
into the ledger and applied again when a run is exported (ADR-0024).
"""

from __future__ import annotations

import json
import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator, Mapping

REDACTED = "<redacted>"
LEDGER_STRING_LIMIT = 16_384
FULL_SECTION_CHAR_LIMIT = 262_144
REDACTION_POLICY_SCHEMA = "testence/redaction-policy/1"

# Exact normalized names that are secrets on their own.
_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "proxyauthorization",
        "cookie",
        "cookies",
        "setcookie",
        "password",
        "passwd",
        "secret",
        "clientsecret",
        "token",
        "accesstoken",
        "refreshtoken",
        "idtoken",
        "apikey",
        "privatekey",
        "storage",
    }
)
# A normalized name containing one of these is a secret: ``authtoken``,
# ``sessionid``, ``xcsrftoken``, ``dbpassword`` are all spelled without separators.
# ``cookie`` is deliberately exact-only (``_SENSITIVE_KEYS``): a field such as a raw
# header line keeps its text-rule redaction (``Cookie: <redacted>``) as evidence.
_SENSITIVE_FRAGMENTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "credential",
    "authorization",
    "apikey",
    "privatekey",
    "accesskey",
    "sessionid",
    "csrf",
    "xsrf",
    "jwt",
    "bearer",
)
# Short words that are secrets only as a whole part of a name: ``pwd`` and ``pin``
# but not ``pinned``; ``pass`` but not ``passage``.
_SENSITIVE_PARTS = frozenset(
    {"pass", "pwd", "passcode", "session", "sid", "otp", "pin", "sig", "signature", "creds"}
)
# ``<qualifier> key`` pairs: ``api_key``, ``accessKey``, ``private-key``.
_KEY_QUALIFIERS = frozenset(
    {"api", "access", "private", "secret", "client", "signing", "encryption", "auth"}
)
# Evidence field names Testence writes itself whose values are counts or timings, not
# credentials. They would otherwise match a rule (``sections_est_tokens``, ``session_ms``).
_INTERNAL_KEYS = frozenset({"sectionsesttokens", "esttokens", "sessionms"})
# URL-only credentials include invite links and OAuth callback fragments.
_URL_ONLY_PARAMS = frozenset({"code", "key", "invite", "xamzsignature", "xamzcredential"})
_PII_KINDS = frozenset({"email", "phone"})
# A record that names its field in data rather than in its key: an oracle diff
# ``{"field": "authToken", "ui": ...}`` or a HAR header ``{"name": "Authorization",
# "value": ...}``. Only these value slots are redacted; an element fingerprint keeps
# its role and selector even when its accessible name is "Password".
_NAME_SLOTS = frozenset({"name", "field", "key", "header", "param", "parameter"})
_VALUE_SLOTS = frozenset({"value", "ui", "api", "expected", "actual", "old", "new"})

_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_WHITESPACE = re.compile(r"\s")
_AUTH_VALUE = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]+")
# Any scheme: `Authorization: Token x`, `ApiKey x`, `Digest username=..., response=...`.
_AUTHORIZATION_HEADER = re.compile(
    r"(?im)(\b(?:proxy-)?authorization\s*:\s*)(?!<redacted>)[^\r\n]+"
)
# The password of `scheme://user:password@host`.
_URL_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://[^\s/@:]+:)[^\s/@]+@")
_PEM_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S
)
_COOKIE_HEADER = re.compile(r"(?im)(\b(?:cookie|set-cookie)\s*:\s*)[^\r\n]+")
_URL_PARAM = re.compile(r"[?#&;]([^=&#\s?;]{1,192})=")
_URL_VALUE = re.compile(r"[^&#\s\"']+")
# Only ``name`` and ``sep`` are consumed; the value is a lookahead. ``console: token=x``
# must still see ``token`` as the next name instead of swallowing it as a value.
# A name may follow an escaped line break: in a repr()ed string `\npin: 1234` the `n`
# of `\n` otherwise fused with the name into `npin`.
_ASSIGNMENT = re.compile(
    r"(?P<name>(?:(?<=\\[nrt])|(?<![\w.\\-]))[A-Za-z_][A-Za-z0-9_.-]{0,63})"
    r"(?P<sep>[\"']?\s*[:=]\s*[\"']?)"
    r"(?=(?P<value>(?:(?!\\[nrt])[^\s\"'&,;}])+))"
)
_JWT = re.compile(r"(?<![\w-])eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*")


def _token_pattern(prefix: str, suffix: str) -> str:
    """Scan for the fixed prefix before checking its left boundary."""
    # The lookbehind spans the exact text just consumed, plus one preceding
    # character. Preserve the Unicode word and hyphen exclusions at the start.
    literal = re.escape(prefix)
    return literal + r"(?<![\w-]" + literal + ")" + suffix


_TOKEN_PREFIX = re.compile(
    "|".join(
        _token_pattern(prefix, suffix)
        for prefix, suffix in (
            ("gh", r"[pousr]_[A-Za-z0-9]{20,}"),
            ("github_pat_", r"[A-Za-z0-9_]{20,}"),
            ("glpat-", r"[A-Za-z0-9_-]{20,}"),
            ("xox", r"[abprs]-[A-Za-z0-9-]{10,}"),
            ("sk-", r"[A-Za-z0-9_-]{20,}"),
            ("AKIA", r"[0-9A-Z]{16}"),
            ("sk_", r"(?:live|test)_[A-Za-z0-9]{10,}"),
            ("rk_", r"(?:live|test)_[A-Za-z0-9]{10,}"),
            ("AIza", r"[0-9A-Za-z_-]{35}"),
            ("ya29.", r"[0-9A-Za-z_-]{20,}"),
            ("npm_", r"[A-Za-z0-9]{36}"),
            ("https://hooks.slack.com/services/", r"[A-Za-z0-9/_-]+"),
        )
    )
)
# Same boundary after consuming one leading digit.
_CARD = re.compile(r"[2-6](?<![\w-].)\d{3}(?:[ -]?\d){9,15}(?![\w-])")
# DOM text can join a non-ASCII label directly to an address. Use the same
# alphabet for the left boundary and the local part, including percent.
_EMAIL_LOCAL = r"[A-Za-z0-9._%+-]"
_EMAIL = re.compile(
    rf"(?<!{_EMAIL_LOCAL}){_EMAIL_LOCAL}+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{{2,}}"
)
_PHONE = re.compile(r"(?<![\w+])\+?\d[\d ()-]{8,18}\d(?![\w])")


def _normalized_key(key: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(key).casefold())


def _key_parts(key: object) -> list[str]:
    spaced = _CAMEL_BOUNDARY.sub(" ", str(key))
    return [part for part in re.split(r"[^A-Za-z0-9]+", spaced.casefold()) if part]


def _names(values: Iterable[object], field_name: str) -> frozenset[str]:
    names = set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"evidence.redact.{field_name} must contain non-empty strings")
        names.add(_normalized_key(value))
    return frozenset(names)


@dataclass(frozen=True)
class RedactionPolicy:
    """Project additions to the built-in redaction rules. Names only, never values."""

    keys: frozenset[str] = field(default_factory=frozenset)
    allow_keys: frozenset[str] = field(default_factory=frozenset)
    url_params: frozenset[str] = field(default_factory=frozenset)
    pii: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def from_config(cls, value: object) -> RedactionPolicy:
        """Build from the ``evidence.redact`` object of ``testence.json``.

        ``env`` (names of variables whose values are redacted) and ``auto_env`` (the
        switch for masking secret-looking variables by name) are resolved by the caller,
        because values must never enter a policy that is written to evidence.
        """
        if value is None:
            return cls()
        if not isinstance(value, Mapping):
            raise ValueError("evidence.redact must be an object")
        unknown = sorted(
            set(value) - {"keys", "allow_keys", "url_params", "pii", "env", "auto_env"}
        )
        if unknown:
            raise ValueError("unknown evidence.redact field(s): " + ", ".join(unknown))
        lists: dict[str, list[object]] = {}
        for name in ("keys", "allow_keys", "url_params", "pii"):
            raw = value.get(name, [])
            if not isinstance(raw, list):
                raise ValueError(f"evidence.redact.{name} must be a list of strings")
            lists[name] = raw
        pii = _names(lists["pii"], "pii")
        unsupported = sorted(pii - _PII_KINDS)
        if unsupported:
            raise ValueError(
                "evidence.redact.pii supports "
                + ", ".join(sorted(_PII_KINDS))
                + f"; got {', '.join(unsupported)}"
            )
        return cls(
            keys=_names(lists["keys"], "keys"),
            allow_keys=_names(lists["allow_keys"], "allow_keys"),
            url_params=_names(lists["url_params"], "url_params"),
            pii=pii,
        )

    @classmethod
    def from_json(cls, value: object) -> RedactionPolicy:
        """Read the policy a run recorded in its ``run.start`` event."""
        if not isinstance(value, Mapping) or value.get("schema") != REDACTION_POLICY_SCHEMA:
            return cls()
        try:
            return cls.from_config({key: value.get(key, []) for key in _POLICY_LISTS})
        except ValueError:
            return cls()

    def to_json(self) -> dict[str, Any]:
        return {
            "schema": REDACTION_POLICY_SCHEMA,
            **{name: sorted(getattr(self, name)) for name in _POLICY_LISTS},
        }


_POLICY_LISTS = ("keys", "allow_keys", "url_params", "pii")
DEFAULT_POLICY = RedactionPolicy()


def _fixed_policy(policy: RedactionPolicy) -> bool:
    """Direct constructors can supply mutable sets despite the frozen annotations."""
    return type(policy) is RedactionPolicy and all(
        type(names) is frozenset and all(type(name) is str for name in names)
        for names in (policy.keys, policy.allow_keys, policy.url_params, policy.pii)
    )


def is_sensitive_key(key: object, policy: RedactionPolicy = DEFAULT_POLICY) -> bool:
    """Whether a field or parameter name holds a credential."""
    if not policy.keys and type(key) is str and key in _ORDINARY_FIELDS:
        return False
    return _sensitive_key(key, policy)


def _sensitive_key(key: object, policy: RedactionPolicy) -> bool:
    # A lower-case ASCII word is already normalized and cannot have a
    # camel-case or punctuation boundary. Keep the whole-name checks below.
    if type(key) is str and key.isascii() and key.isalnum() and key == key.lower():
        normalized = key
        simple = True
    else:
        normalized = _normalized_key(key)
        simple = False
    if not normalized or normalized in policy.allow_keys or normalized in _INTERNAL_KEYS:
        return False
    if normalized in _SENSITIVE_KEYS or normalized in policy.keys:
        return True
    if any(fragment in normalized for fragment in _SENSITIVE_FRAGMENTS):
        return True
    if simple:
        return normalized in _SENSITIVE_PARTS
    parts = _key_parts(key)
    if any(part in _SENSITIVE_PARTS or part in policy.keys for part in parts):
        return True
    return any(
        second == "key" and first in _KEY_QUALIFIERS for first, second in zip(parts, parts[1:])
    )


# Preclassify only fixed ledger keys and common literal names in evidence
# such as digest prefixes, URL schemes and locator descriptions.
_ORDINARY_FIELDS = frozenset(
    key
    for key in (
        "project_id case_id variant_id attempt_id proof_id run_id parameters plan claims"
        " assertions plan_digest test_digest policy_digest id digest claim_id oracle required"
        " step intent target kind status duration_ms nodeid phase test name source_line depth"
        " operation producer engine_type method dispatch children ok detail text"
        " expected scenario_title display_name statement claim_statements path schema"
        " capabilities requirements risk owner url"
        " v worker event_id seq ts weakenings soft fingerprint error assertion_id"
        " oracle_kind outcome actual source diff observation browser_context pattern"
        " content_type size request response role attempts action protocol custom_drop"
        " offline sockets dropped delivered drain_ms"
        " issues file code markers allure full_name test_case_id history_id title_path"
        " package suite test_class test_method labels links tags value plan_scenario title"
        " lifecycle_phase nested_in skipped tag ariaLabel testid classes fingerprint_status exact matched"
        " waited_ms ops by_op n ms outcomes deadlines timeout_ms remaining_us measured near"
        " top op confirmation failure_capture"
        " sha256 http https css label placeholder within"
    ).split()
    if not _sensitive_key(key, DEFAULT_POLICY)
)


def _is_sensitive_param(name: str, policy: RedactionPolicy) -> bool:
    normalized = _normalized_key(name)
    return (
        normalized in _URL_ONLY_PARAMS
        or normalized in policy.url_params
        or is_sensitive_key(name, policy)
    )


def _redact_url_params(text: str, policy: RedactionPolicy) -> str:
    """Scan query and fragment fields without consuming nested URLs in ordinary values."""
    if "=" not in text:
        return text
    parts: list[str] = []
    cursor = 0
    for param in _URL_PARAM.finditer(text):
        if param.start() < cursor:
            continue
        name = param[1]
        # A 64-character ASCII name can occupy 192 characters when percent encoded.
        if not _is_sensitive_param(name, policy) and not (
            "%" in name and _is_sensitive_param(urllib.parse.unquote_plus(name), policy)
        ):
            continue
        value = _URL_VALUE.match(text, param.end())
        if value is not None:
            parts.append(text[cursor : param.end()])
            parts.append(REDACTED)
            cursor = value.end()
    if not parts:
        return text
    parts.append(text[cursor:])
    return "".join(parts)


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        number = int(char)
        if index % 2:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return total % 10 == 0


def _card(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return REDACTED if 13 <= len(digits) <= 19 and _luhn(digits) else match.group(0)


def _phone(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return REDACTED if 10 <= len(digits) <= 15 else match.group(0)


def _redact_assignments(text: str, policy: RedactionPolicy) -> str:
    """Replace the value of every ``name: value`` / ``name=value`` with a secret name."""
    pieces: list[str] = []
    cursor = 0
    for match in _ASSIGNMENT.finditer(text):
        if match.start() < cursor or not is_sensitive_key(match.group("name"), policy):
            continue
        value_end = match.end() + len(match.group("value"))
        quote = match.group("sep")[-1:]
        if quote in ("'", '"'):
            # A quoted value ends at its closing quote: `password = 'correct horse
            # staple'` kept everything after the first space in clear text.
            closing = text.find(quote, match.end())
            line_end = text.find("\n", match.end())
            if closing != -1 and (line_end == -1 or closing < line_end):
                value_end = closing
        pieces.append(text[cursor : match.end()])
        pieces.append(REDACTED)
        cursor = value_end
    if not pieces:
        return text
    pieces.append(text[cursor:])
    return "".join(pieces)


def _known_forms(secrets: Iterable[str], *, into: set[str] | None = None) -> set[str]:
    """Each known secret as text can carry it: verbatim, URL-encoded, JSON-, repr- and
    pytest-id-escaped. `SYNTH-S&Y#N` reached network.jsonl as `SYNTH-S%26Y%23N`."""
    forms: set[str] = set() if into is None else into
    for secret in secrets:
        if len(secret) < 4:
            continue
        forms.update(
            {
                secret,
                urllib.parse.quote(secret, safe=""),
                urllib.parse.quote_plus(secret, safe=""),
                json.dumps(secret, ensure_ascii=False)[1:-1],
                json.dumps(secret)[1:-1],
                repr(secret)[1:-1],
                # pytest writes a parameter id with ``unicode_escape``: an accented
                # letter becomes backslash-x-e9, which is neither JSON's spelling
                # (backslash-u-00e9) nor repr()'s (the letter itself).
                secret.encode("unicode_escape").decode("ascii"),
            }
        )
    return {form for form in forms if len(form) >= 4}


class _SecretHistory:
    """Accumulate spellings under one writer's lock. Readers only see frozen snapshots."""

    def __init__(self) -> None:
        self._forms: set[str] = set()
        self._values: tuple[str, ...] = ()

    def extend(self, values: Iterable[str]) -> _PreparedSecrets:
        # Keep the same sequence of set updates, including equal-length
        # overlaps. Merging sorted snapshots would change the substitution order.
        batch = tuple(values)
        forms = _known_forms(batch, into=self._forms)
        self._values += batch
        return _PreparedSecrets(self._values, forms=forms)


class _PreparedSecrets:
    """One writer's snapshot. Never retain credentials in a process-wide cache."""

    __slots__ = ("values", "forms", "prefixes")

    def __init__(self, values: Iterable[str], *, forms: set[str] | None = None) -> None:
        self.values = tuple(values)
        if forms is None:
            forms = _known_forms(self.values)
        self.forms = tuple(sorted(forms, key=len, reverse=True))
        self.prefixes = (
            frozenset(form[:4] for form in self.forms) if len(self.forms) >= 32 else None
        )

    def __iter__(self) -> Iterator[str]:
        return iter(self.values)

    def mask(self, text: str) -> str:
        if not self.forms or len(text) < len(self.forms[-1]):
            return text
        # A match must start with one of these four-character prefixes. For a
        # short field and many sessions, rule out the entire set in one pass.
        # On any possible match use the original longest-first replacement order.
        if self.prefixes is not None and len(text) < len(self.forms):
            last = len(text) - len(self.forms[-1])
            for index in range(last + 1):
                if text[index : index + 4] in self.prefixes:
                    break
            else:
                return text
        for secret in self.forms:
            text = text.replace(secret, REDACTED)
        return text


_EMPTY_SECRETS = _PreparedSecrets(())


def _prepare(secrets: Iterable[str]) -> _PreparedSecrets:
    if isinstance(secrets, _PreparedSecrets):
        return secrets
    if isinstance(secrets, tuple) and not secrets:
        return _EMPTY_SECRETS
    return _PreparedSecrets(secrets)


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"<truncated:{len(text) - limit} chars>"


def sanitize_text(
    text: str,
    *,
    secrets: Iterable[str] = (),
    limit: int = LEDGER_STRING_LIMIT,
    policy: RedactionPolicy = DEFAULT_POLICY,
) -> str:
    """Redact credential forms, caller-known values and opted-in PII from free text."""
    safe = _prepare(secrets).mask(text)
    # Test each mandatory literal on the current text, in substitution order.
    # Use builtin string semantics even for a caller's str subclass.
    if type(safe) is not str:
        safe = str.__str__(safe)
    if "-----BEGIN " in safe:
        safe = _PEM_PRIVATE_KEY.sub(REDACTED, safe)
    if "@" in safe:
        safe = _URL_USERINFO.sub(lambda match: f"{match.group(1)}{REDACTED}@", safe)
    if ":" in safe:
        safe = _AUTHORIZATION_HEADER.sub(lambda match: f"{match.group(1)}{REDACTED}", safe)
    if "eyJ" in safe:
        safe = _JWT.sub(REDACTED, safe)
    safe = _TOKEN_PREFIX.sub(REDACTED, safe)
    if _WHITESPACE.search(safe):
        safe = _AUTH_VALUE.sub(lambda match: f"{match.group(1)} {REDACTED}", safe)
    if ":" in safe:
        safe = _COOKIE_HEADER.sub(lambda match: f"{match.group(1)}{REDACTED}", safe)
    safe = _redact_url_params(safe, policy)
    if ":" in safe or "=" in safe:
        safe = _redact_assignments(safe, policy)
    if len(safe) >= 13:
        safe = _CARD.sub(_card, safe)
    if "email" in policy.pii and "@" in safe:
        safe = _EMAIL.sub(REDACTED, safe)
    if "phone" in policy.pii:
        safe = _PHONE.sub(_phone, safe)
    return _clip(safe, limit)


def _sanitize_json_lines(
    value: str, *, secrets: Iterable[str], limit: int, policy: RedactionPolicy
) -> str | None:
    """Redact JSON Lines record by record, or return ``None`` when this is not JSONL.

    Network evidence is one JSON object per line (``dump_net``), so a capture with
    more than one request is not a single JSON document. Without this path the whole
    blob fell back to regex-only text redaction, where a body field already escaped
    once as ``\\"password\\":\\"...\\"`` no longer matches the assignment pattern and
    the value reached ``network.jsonl`` in clear text. Key-based redaction must apply
    to every record, not only to a capture that happens to hold exactly one.
    """

    lines = value.splitlines()
    if len(lines) < 2:
        return None
    documents: list[str] = []
    parsed_any = False
    for line in lines:
        if not line.strip():
            documents.append(line)
            continue
        try:
            document = json.loads(line)
        except (json.JSONDecodeError, RecursionError):
            # A truncated or interleaved line still gets the text policy; one
            # unparsable record must not disable structural redaction for the rest.
            documents.append(sanitize_text(line, secrets=secrets, limit=limit, policy=policy))
            continue
        parsed_any = True
        documents.append(
            json.dumps(
                sanitize(document, secrets=secrets, limit=limit, policy=policy),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
    if not parsed_any:
        return None
    return _clip("\n".join(documents), limit)


class _LedgerMemo:
    """Bounded decisions under one fixed policy, secret snapshot and string limit."""

    def __init__(self) -> None:
        self.keys: dict[str, bool] = {}
        self.unchanged: set[str] = set()

    def classify(self, key: str, policy: RedactionPolicy) -> bool:
        decision = is_sensitive_key(key, policy)
        if len(key) <= 96:
            if len(self.keys) >= 512:
                self.keys.clear()
            self.keys[key] = decision
        return decision


def sanitize(
    value: Any,
    *,
    secrets: Iterable[str] = (),
    key: object = "",
    limit: int = LEDGER_STRING_LIMIT,
    policy: RedactionPolicy = DEFAULT_POLICY,
) -> Any:
    """Return a JSON-safe copy with secrets removed and strings bounded."""
    return _sanitize(value, _prepare(secrets), key, limit, policy, None)


def _sanitize(
    value: Any,
    secrets: _PreparedSecrets,
    key: object,
    limit: int,
    policy: RedactionPolicy,
    memo: _LedgerMemo | None,
) -> Any:
    if memo is not None and type(key) is str:
        sensitive = memo.keys.get(key)
        if sensitive is None:
            sensitive = memo.classify(key, policy)
    else:
        sensitive = is_sensitive_key(key, policy)
    if sensitive:
        return REDACTED
    # The enclosing name/value rule and current key both take precedence.
    # Reuse only immutable builtins. Empty containers still get fresh copies.
    kind = type(value)
    seen = None
    if kind is str:
        if memo is not None and len(value) <= 512:
            seen = memo.unchanged
            if value in seen:
                return value
    elif value is None or kind is int or kind is float or kind is bool:
        return value
    elif kind is list and not value:
        return []
    elif isinstance(value, dict):
        if kind is dict and not value:
            return {}
        # A typed target's value addresses a UI element; its name may legitimately
        # be "Password". This is not a name/value credential record. Key, known
        # value and shape redaction below still apply to every target field.
        target = (
            key == "target"
            and isinstance(value.get("kind"), str)
            and value.get("kind") in {"role", "label", "text", "testid", "placeholder", "css"}
            and set(value) <= {"kind", "value", "name", "nth"}
        )
        named_secret = False
        if not target:
            for slot, name in value.items():
                if (
                    str(slot).casefold() in _NAME_SLOTS
                    and isinstance(name, str)
                    and is_sensitive_key(name, policy)
                ):
                    named_secret = True
                    break
        return {
            str(child_key): REDACTED
            if named_secret and str(child_key).casefold() in _VALUE_SLOTS and child is not None
            else _sanitize(child, secrets, child_key, limit, policy, memo)
            for child_key, child in value.items()
        }
    elif isinstance(value, (list, tuple)):
        return [_sanitize(child, secrets, key, limit, policy, memo) for child in value]
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[")):
            # Embedded documents need a fresh examination of their fields.
            seen = None
            try:
                document = json.loads(value)
            except (json.JSONDecodeError, RecursionError):
                as_lines = _sanitize_json_lines(value, secrets=secrets, limit=limit, policy=policy)
                if as_lines is not None:
                    return as_lines
            else:
                return _clip(
                    json.dumps(
                        sanitize(document, secrets=secrets, limit=limit, policy=policy),
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                    limit,
                )
        result = sanitize_text(value, secrets=secrets, limit=limit, policy=policy)
        if seen is not None and result is value:
            if len(seen) >= 2048:
                seen.clear()
            seen.add(value)
        return result
    if isinstance(value, (bool, int, float)):
        return value
    return sanitize_text(str(value), secrets=secrets, limit=limit, policy=policy)


def recorded_policy(events: Iterable[Mapping[str, Any]]) -> RedactionPolicy:
    """The policy a run recorded in ``run.start``; defaults for older ledgers."""
    for event in events:
        if event.get("kind") == "run.start" and event.get("redaction"):
            return RedactionPolicy.from_json(event.get("redaction"))
    return DEFAULT_POLICY


def redact_events(
    events: list[dict[str, Any]], policy: RedactionPolicy | None = None
) -> list[dict[str, Any]]:
    """Apply the current rules again to a loaded ledger.

    A ledger is redacted when it is written, but a rule added later (or a ledger from
    an older release) must not reach an export or a report in clear text.
    """
    active = policy if policy is not None else recorded_policy(events)
    memo = _LedgerMemo() if _fixed_policy(active) else None
    return [
        _sanitize(event, _EMPTY_SECRETS, "", LEDGER_STRING_LIMIT, active, memo) for event in events
    ]


def redact_document_text(
    text: str,
    *,
    suffix: str,
    policy: RedactionPolicy = DEFAULT_POLICY,
    limit: int = FULL_SECTION_CHAR_LIMIT,
    secrets: Iterable[str] = (),
) -> str:
    """Redact one evidence file for export, keeping its bytes when nothing changes."""
    if suffix == ".json":
        try:
            document = json.loads(text)
        except (json.JSONDecodeError, RecursionError):
            return sanitize_text(text, secrets=secrets, limit=limit, policy=policy)
        cleaned = sanitize(document, secrets=secrets, limit=limit, policy=policy)
        if cleaned == document:
            return text
        return json.dumps(cleaned, ensure_ascii=False, indent=1) + "\n"
    if suffix == ".jsonl":
        lines: list[str] = []
        for line in text.splitlines():
            try:
                record = json.loads(line) if line.strip() else None
            except (json.JSONDecodeError, RecursionError):
                lines.append(sanitize_text(line, secrets=secrets, limit=limit, policy=policy))
                continue
            if record is None:
                lines.append(line)
                continue
            cleaned = sanitize(record, secrets=secrets, limit=limit, policy=policy)
            lines.append(line if cleaned == record else json.dumps(cleaned, ensure_ascii=False))
        rebuilt = "\n".join(lines) + ("\n" if text.endswith("\n") else "")
        return text if rebuilt == text else rebuilt
    # CSV, XML and HTML name some secrets by structure, not by spelling. They are
    # replaced first and the text rules below run on the result as a second pass. The
    # import is local because the structural rules build on this module's key rules.
    from .structured import redact_structured

    structured = redact_structured(text, suffix, policy)
    if structured is not None:
        text = structured
    return sanitize_text(text, secrets=secrets, limit=limit, policy=policy)
