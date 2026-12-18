"""Bounded, redacted discovery shared by the CLI and persistent MCP session."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from testence.config import Settings
from testence.engine import Engine, Target, create_engine
from testence.evidence.sanitize import sanitize, sanitize_text
from testence.kits import recognize


def python_target(target: dict[str, Any]) -> str:
    parts = [repr(target["kind"]), repr(target["value"])]
    for key in ("name", "nth", "exact"):
        if target.get(key) is not None:
            parts.append(f"{key}={target[key]!r}")
    if target.get("within") is not None:
        parts.append(f"within={python_target(target['within'])}")
    return f"Target({', '.join(parts)})"


def snapshot(
    engine: Engine,
    settings: Settings,
    *,
    limit: int = 60,
    rows: bool = False,
    components_only: bool = False,
    settle: bool = True,
) -> dict[str, Any]:
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError("limit must be an integer from 1 to 200")
    if type(settle) is not bool:
        raise ValueError("settle must be a boolean")
    if settle:
        engine.settle(1_500)
    elements: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    # The kit recognizer is a separate, bounded DOM read. Do not spend one
    # browser round trip per ordinary Target in a component-only request.
    candidates = () if components_only else engine.candidate_elements()
    for candidate in candidates:
        target = candidate["target"]
        key = (target["kind"], target["value"], target.get("name") or "")
        if key in seen:
            continue
        seen.add(key)
        spec = {k: target[k] for k in ("kind", "value", "name") if target.get(k)}
        count = engine.count(Target(spec["kind"], spec["value"], name=spec.get("name")))
        elements.append({"target": spec, "matches": count, "unique": count == 1})
        if len(elements) == limit:
            break
    result: dict[str, Any] = {
        "url": engine.current_url(),
        "aria": engine.aria_snapshot(),
        "elements": elements,
    }
    result["components"] = _components(engine)
    if rows and not components_only:
        result["rows"] = engine.eval_js(
            """() => Array.from(document.querySelectorAll('[data-key]'))
                .filter(el => el.getClientRects().length > 0).slice(0, 200)
                .map(el => ({key: (el.getAttribute('data-key') || '').slice(0, 300),
                            text: (el.innerText || '').slice(0, 300)}))"""
        )
    cleaned: dict[str, Any] = sanitize(
        result,
        secrets=settings.redaction_values(),
        policy=settings.redaction_policy(),
        limit=20_000,
    )
    for element in cleaned["elements"]:
        # Build snippets only from already redacted fields.
        element["python"] = python_target(element["target"])
    recognize.describe(cleaned["components"])
    if components_only:
        cleaned["components_only"] = True
        # A count in a bounded list is not proof of uniqueness on the page.
        # Count after redaction, including collisions it introduces.
        counts = Counter(item["python"] for item in cleaned["components"])
        for item in cleaned["components"]:
            review = []
            if counts[item["python"]] > 1:
                item["hint_occurrences"] = counts[item["python"]]
                review.append("duplicate hint: scope explicitly")
            if item.get("input_id") and not item["name"]:
                review.append("ID only: check stability and nearby label")
            if "nth=" in item["python"]:
                review.append("positional: check scope")
            if review:
                item["review"] = review
    return cleaned


def _components(engine: Engine) -> list[dict[str, Any]]:
    """Kit components on the page (``koobiq.select(ex, "Mode")`` …), next to the Targets.

    A hint for authoring: an engine without JavaScript, or a page the recognizer
    cannot read, yields none rather than failing the snapshot.
    """
    evaluate = getattr(engine, "eval_js", None)
    if not callable(evaluate):
        return []
    try:
        return recognize.clean(evaluate(recognize.script()))
    except Exception:  # noqa: BLE001 - recognition is best-effort, the map is not
        return []


def _check_explore_url(url: str) -> None:
    """A page of the application: a path on base_url or an http(s) URL, never a file.

    Git Bash on Windows rewrites `/` to `C:/Program Files/Git/`, and explore then mapped
    that directory as a file:// page and exited 0. An inline `data:` page stays allowed
    for synthetic fixtures.
    """
    text = url.strip()
    lowered = text.lower()
    if lowered.startswith(("http://", "https://", "data:", "about:")):
        return
    if text.startswith("/") and not text.startswith("//"):
        return
    hint = (
        " Git Bash rewrote the path: run `MSYS_NO_PATHCONV=1 testence explore / ...` or pass "
        "the full http URL."
        if re.match(r"^[A-Za-z]:[/\\]", text)
        else ""
    )
    raise ValueError(
        f"explore takes a path on base_url (such as /login) or an http(s) URL, not {text!r}." + hint
    )


def explore(
    project: Path,
    url: str,
    *,
    profile: str = "",
    headed: bool = False,
    limit: int = 60,
    components_only: bool = False,
    probe: tuple[Target, ...] = (),
) -> dict[str, Any]:
    """One configured, read-only navigation and map. This is discovery, not test proof."""
    from testence.auth import from_settings

    settings = Settings.load(project, profile=profile) if profile else Settings.load(project)
    settings.headed = headed
    try:
        settings.redaction_policy()
    except ValueError as exc:
        raise ValueError("cannot explore: fix the project's redaction configuration") from exc
    # Validate before launching or navigating.
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError("limit must be an integer from 1 to 200")
    _check_explore_url(url)
    engine = create_engine(settings)
    try:
        engine.start()
        if str(settings.auth or "none").strip().lower() != "none":
            from_settings(settings).authenticate(engine)
        engine.goto(url)
        result = snapshot(engine, settings, limit=limit, rows=True, components_only=components_only)
        if probe:
            # The map is bounded and may prefer a test ID over an accessible
            # name. Check each requested address against the live page itself.
            result["probes"] = []
            for target in probe:
                count = engine.count(target)
                result["probes"].append(
                    {"matches": count, "visible": count == 1 and engine.is_visible(target)}
                )
        return result
    except Exception as exc:
        raise ValueError(
            sanitize_text(
                str(exc),
                secrets=settings.redaction_values(),
                policy=settings.redaction_policy(),
                limit=2000,
            )
        ) from exc
    finally:
        engine.stop()
