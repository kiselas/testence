"""Evidence-pack assembly: everything a triage agent needs, collected at failure time.

Design goal: most failures should be classifiable from the pack alone, without a
live browser. Composition is evaluated by corpus and ablation runs; budgets live in
``evidence.events.PACK_BUDGETS_TOKENS``. Sections are plain text files so any agent
can read them; ``pack.json`` is the machine index.

The verdict taxonomy is defined by ADR-0014.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from testence.contracts import (
    EVIDENCE_PACK_SCHEMA,
    PACK_MANIFEST_SCHEMA,
    VERDICT_KINDS,
    VERDICT_SCHEMA,
)
from testence.engine import Engine, dump_net
from testence.evidence import EvidenceWriter, budgets_for, estimate_tokens
from testence.evidence.sanitize import FULL_SECTION_CHAR_LIMIT
from testence.identity import proof_id, source_case_id

from .history import execution_history

#: The answers a judge is allowed to give (ADR-0014).
#:
#: ``behaviour_change`` distinguishes coherent current behaviour from a broken
#: operation or locator drift. Intent still requires a specification, so the prompt
#: pairs the verdict with the explicit ``blocked_on`` abstention channel.
VERDICTS = VERDICT_KINDS

_TRIAGE_PROMPT = """You are the judge for a failed browser test.
Read the sections of this evidence pack (events.json, aria.txt, network.jsonl, console.txt,
oracle.json if present) and return a verdict.

events.json projects recorded execution for this proof before pack assembly. Check
its status and omitted counts before relying on absence: partial/unavailable history
cannot prove an action never ran. A successful generic intent-step is not proof of
native dispatch, initial state or an exact handler mechanism. Use weakenings,
native.used, network.mocked and websocket.gated markers when assessing the strength
of the evidence. A UI read while websocket.gated is offline shows stale data on purpose.
For annotated click/fill primitives, step.start operation is only a request. Match
step.end to learn whether the engine method was not called, raised or returned.
The producer and engine_type are recorded identities, not implementation attestation;
interpret them under a verified executor contract, especially for third-party engines.
api.request events are the test's own HTTP calls (seeding, oracle reads), with status
or transport error and redacted, clipped bodies. A failed seed or precondition call
means the test never reached the behaviour under test: weigh environment (5xx,
refused connection, timeout) and test_bug (4xx on a payload the test built) before
real_bug, unless that call is itself the claim.

Verdict taxonomy (choose one with confidence 0..1 when supported; otherwise return
`verdict: null` with a non-empty `blocked_on`):
- real_bug: the product misbehaves — the layers disagree with each other or with the
  product contract (a network response contradicts the page, an oracle diff, a 4xx/5xx
  on the action under test). Element GONE from the page is real_bug, not drift.
- test_bug: the product evidence agrees with the current PlanSpec claim, but the test
  implementation contradicts it (for example, the PlanSpec and page require `1` while
  the assertion expects `999`). Mark the proved claim as passed and propose a source
  correction; do not relabel a product defect just because changing the test makes it green.
- behaviour_change: the product works coherently and does something different from
  what the test expects. The signature is agreement: the page, the network and the
  oracle all tell the same story, nothing errored, and the only disagreement is with
  the test's expectation. If pack.json names a PlanSpec, read that repository file
  before deciding whether the change was intended. Use this only with positive evidence
  that the layers agree; otherwise set `blocked_on` rather than inferring intent from
  the absence of an error.
- ui_change: the product works but the test's element addressing drifted
  (renamed label/role/text). Propose a minimal diff to the test as a motion.
  If heal.json is present it already contains a candidate edit and the framework's
  own moved-vs-gone reading; treat it as evidence to check, not as a conclusion.
- flaky_timing: evidence of async waits/races (action succeeded on the page but the
  assertion raced it). Propose a wait-condition fix, not a sleep.
- environment: the run met infrastructure it did not ask for — backend 5xx on
  unrelated calls, connection refused, browser died — OR the build under test is not
  the one the test was written against. Version skew belongs here.

Set `blocked_on` to the one thing that would settle the verdict if you cannot settle
it from the pack alone — most often the specification or ticket that says whether a
behaviour change was intended. A verdict with `blocked_on` set is provisional and
says so; that is a useful answer, and a confident wrong one is not.

If evidence is insufficient, say what is missing and attach to the live browser
named in browser.json before guessing.
"""


#: How much of the error TRIAGE.md shows; the whole error is in pack.json.
_ERROR_LINES = 8
_ERROR_CHARS = 1_200


def _triage_text(
    index: dict[str, Any],
    pack_dir: Path,
    *,
    requests: int,
    failed: int,
    errors: int,
) -> str:
    """TRIAGE.md: what a person looks at first, then the judge's instructions.

    It used to open with "You are the judge for a failed browser test", so the person
    who opened the pack of their own failure read a prompt before the failure.
    """
    error = str(index.get("error") or "").strip()
    lines = error.splitlines()
    shown = "\n".join(lines[:_ERROR_LINES])[:_ERROR_CHARS]
    if shown != error:
        shown += "\n... the full error is in pack.json"
    page = index.get("page_url") or "unknown"
    state = "settled" if index.get("page_settled") else "still loading when captured"
    present = {path.name for path in pack_dir.iterdir()}
    look = []
    if "screenshot.png" in present:
        look.append("- `screenshot.png`: the page when the test failed.")
    look.append(
        "- `aria.txt`: what the page offered, as an accessibility tree. An element the "
        "test could not find is either there under another name or missing."
    )
    look.append(
        f"- `network.jsonl`: {requests} request(s) to the API, {failed} failed "
        "(status 400 or more, or no answer)."
    )
    look.append(f"- `console.txt`: {errors} error(s) in the browser console.")
    if "oracle.json" in present:
        look.append("- `oracle.json`: where the independent check disagreed with the page.")
    if "heal.json" in present:
        look.append(
            "- `heal.json`: a candidate locator change, and whether the element moved or is gone."
        )
    look.append(
        "- `events.json` contains recent events in order. Check `status` and `omitted` "
        "before drawing conclusions about missing steps."
    )
    return (
        f"# {index.get('test')} failed\n\n"
        "```text\n" + shown.replace("```", "'''") + "\n```\n\n"
        f"Page: {page} ({state}).\n\n"
        "## What to look at first\n\n" + "\n".join(look) + "\n\n"
        "## For an agent judging this failure\n\n" + _TRIAGE_PROMPT
    )


def _truncate(text: str, budget_tokens: int, full_path: Path) -> str:
    if estimate_tokens(text) <= budget_tokens:
        return text
    full_path.write_text(text, encoding="utf-8")
    clipped_chars = budget_tokens * 4
    return (
        text[:clipped_chars]
        + f"\n<truncated: full content in {full_path.name}, "
        + f"{estimate_tokens(text)} est. tokens total>"
    )


def _write_manifest(pack_dir: Path, identity: dict[str, Any]) -> str:
    artifacts = []
    for path in sorted(pack_dir.iterdir(), key=lambda item: item.name):
        if not path.is_file() or path.name == "manifest.json" or path.name.startswith("verdict."):
            continue
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(64 * 1024), b""):
                digest.update(chunk)
        artifacts.append(
            {
                "path": path.name,
                "bytes": path.stat().st_size,
                "sha256": digest.hexdigest(),
            }
        )
    manifest_path = pack_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema": PACK_MANIFEST_SCHEMA,
                **{
                    field: identity[field]
                    for field in (
                        "project_id",
                        "case_id",
                        "variant_id",
                        "attempt_id",
                        "run_id",
                        "proof_id",
                    )
                },
                "artifacts": artifacts,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
        newline="\n",
    )
    return "sha256:" + hashlib.sha256(manifest_path.read_bytes()).hexdigest()


def assemble_pack(
    engine: Engine,
    writer: EvidenceWriter,
    test_id: str,
    error: str,
    oracle_diff: list[dict[str, Any]] | None = None,
    heal: Any = None,
    *,
    diagnostics: dict[str, Any] | None = None,
) -> Path:
    pack_dir = writer.test_dir(test_id) / "pack"
    pack_dir.mkdir(parents=True, exist_ok=True)
    sections: dict[str, int] = {}

    def write_section(name: str, filename: str, content: str) -> None:
        safe_content = str(writer.sanitized(content, limit=FULL_SECTION_CHAR_LIMIT))
        text = _truncate(safe_content, budgets_for(name), pack_dir / f"full-{filename}")
        (pack_dir / filename).write_text(text, encoding="utf-8", newline="\n")
        sections[name] = estimate_tokens(text)

    # Let in-flight requests land first: a snapshot taken mid-fetch describes a
    # page that never existed for the user, and that misleads triage.
    started = time.perf_counter() if diagnostics is not None else 0.0
    settled = engine.settle()
    if diagnostics is not None and type(settled) is bool:
        diagnostics["settle"] = {
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "settled": settled,
        }
    try:
        write_section("aria", "aria.txt", engine.aria_snapshot())
    except Exception as exc:  # page may be gone — that fact is evidence too
        write_section("aria", "aria.txt", f"<aria snapshot unavailable: {exc}>")

    # A screenshot can deliver more callbacks or mutate a pending response.
    # Count the records serialized here before any further browser operation.
    network = engine.network_log()
    requests = len(network)
    failed = sum(
        1 for record in network if record.failure is not None or (record.status or 0) >= 400
    )
    write_section("network", "network.jsonl", dump_net(network))
    console = engine.console_log()
    errors = sum(1 for message in console if message.get("level") == "error")
    write_section(
        "console",
        "console.txt",
        "\n".join(f"[{m['level']}] {m['text']}" for m in console) or "<empty>",
    )
    if oracle_diff:
        write_section(
            "oracle",
            "oracle.json",
            json.dumps(writer.sanitized(oracle_diff), ensure_ascii=False, indent=1),
        )

    screenshot_status = "disabled"
    if bool(getattr(engine, "capture_screenshots", False)):
        try:
            engine.screenshot(str(pack_dir / "screenshot.png"))
            screenshot_status = "captured"
        except Exception as exc:
            screenshot_status = f"error: {type(exc).__name__}"

    if heal is not None:
        document = writer.sanitized(heal.to_json())
        (pack_dir / "heal.json").write_text(
            json.dumps(document, ensure_ascii=False, indent=1),
            encoding="utf-8",
            newline="\n",
        )
        sections["heal"] = estimate_tokens(json.dumps(document))

    manifest = writer.sanitized(engine.browser_manifest())
    (pack_dir / "browser.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
    )

    context = writer.context_for(test_id)
    if not context.get("case_id"):
        direct_attempt = "attempt-direct-1"
        direct_case = source_case_id(test_id)
        context.update(
            {
                "project_id": writer.project_id,
                "case_id": direct_case,
                "variant_id": "default",
                "attempt_id": direct_attempt,
                "run_id": writer.run_id,
                "proof_id": proof_id(writer.run_id, direct_case, "default", direct_attempt),
                "parameters": {},
            }
        )
    plan = context.get("plan") or {}
    history = execution_history(writer, test_id, context)
    (pack_dir / "events.json").write_text(history, encoding="utf-8", newline="\n")
    sections["events"] = estimate_tokens(history)
    claims = context.get("claims") or []
    proof_digests = {
        "plan_digest": context.get("plan_digest") or plan.get("digest"),
        "test_digest": context.get("test_digest"),
        "policy_digest": context.get("policy_digest"),
    }
    has_verdict_template = bool(
        plan.get("id")
        and claims
        and all(
            isinstance(value, str) and value.startswith("sha256:") and len(value) == 71
            for value in proof_digests.values()
        )
    )
    index = writer.sanitized(
        {
            "schema": EVIDENCE_PACK_SCHEMA,
            "test": test_id,
            "error": error,
            "page_url": manifest.get("page_url"),
            "page_settled": settled,
            "capture": {"screenshot": screenshot_status},
            "visual_comparisons": sorted(path.name for path in pack_dir.glob("visual-*.json")),
            "sections_est_tokens": sections,
            "verdicts": list(VERDICTS),
            **context,
        }
    )
    if has_verdict_template:
        index["verdict_template"] = "verdict.template.json"
    elif plan.get("id") and claims:
        index["verdict_unavailable"] = "missing plan/test/policy proof digest"
    index["manifest"] = "manifest.json"
    if heal is not None:
        # Surfaced in the index so a triage agent sees the framework's own reading
        # of "moved vs gone" before it opens any section.
        index["heal_hint"] = {"verdict_hint": heal.verdict_hint, "score": heal.score}
    (pack_dir / "pack.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
    )
    (pack_dir / "TRIAGE.md").write_text(
        _triage_text(index, pack_dir, requests=requests, failed=failed, errors=errors),
        encoding="utf-8",
        newline="\n",
    )
    pack_digest = _write_manifest(pack_dir, context)
    if has_verdict_template:
        verdict_template = {
            "schema": VERDICT_SCHEMA,
            **{
                field: context[field]
                for field in (
                    "project_id",
                    "case_id",
                    "variant_id",
                    "attempt_id",
                    "run_id",
                    "proof_id",
                )
            },
            "plan_id": plan["id"],
            "test_id": test_id,
            **proof_digests,
            "pack_digest": pack_digest,
            "verdict": None,
            "confidence": 0.0,
            "summary": "",
            "claim_results": [
                {
                    "claim_id": claim_id,
                    "status": "not_evaluated",
                    "reason": "",
                    "evidence": [],
                }
                for claim_id in claims
            ],
            "blocked_on": [],
        }
        (pack_dir / "verdict.template.json").write_text(
            json.dumps(verdict_template, ensure_ascii=False, indent=1),
            encoding="utf-8",
            newline="\n",
        )
    pack_event: dict[str, Any] = {
        "dir": str(pack_dir.relative_to(writer.run_dir)),
        "sections_est_tokens": sections,
        "error": writer.sanitized(error),
    }
    if heal is not None:
        # Carried in the ledger too, so the HTML report can show the proposal
        # without reading pack files (it renders from run.jsonl alone).
        pack_event["heal_hint"] = index["heal_hint"]
        pack_event["heal_rationale"] = heal.rationale
        pack_event["heal_edit"] = heal.suggested_edit
    writer.emit("pack", test=test_id, **pack_event)
    return pack_dir
