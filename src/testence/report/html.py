"""Self-contained single-file HTML report rendered from run.jsonl (ADR-0005).

Constraints: opens from file:// offline, no external
assets, click depth verdict→raw evidence ≤ 3, ≤ 5 MB for a 20-case run, renders in
both light and dark themes. The report is a *view* over the same ledger agents read —
never a second source of truth.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from testence.evidence.sanitize import redact_events
from testence.metrics import load_run

_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Testence run __RUN_ID__</title>
<style>
:root {
  --bg:#f7f7f8; --fg:#1c1c1f; --muted:#6b6b74; --card:#ffffff; --line:#e3e3e8;
  --ok:#1a7f37; --ok-bg:#e6f4ea; --fail:#c62828; --fail-bg:#fdecea; --accent:#4053b8;
}
@media (prefers-color-scheme: dark) {
  :root { --bg:#131316; --fg:#e8e8ec; --muted:#9a9aa5; --card:#1d1d22; --line:#2c2c33;
          --ok:#4caf7d; --ok-bg:#12281b; --fail:#ef6e6e; --fail-bg:#2d1516; --accent:#8fa0ff; }
}
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
       font:14px/1.5 system-ui, "Segoe UI", sans-serif; }
main { max-width:960px; margin:0 auto; padding:24px 16px 64px; }
h1 { font-size:20px; margin:0 0 4px; }
.sub { color:var(--muted); margin-bottom:20px; }
.integrity { color:var(--fail); background:var(--fail-bg); border:1px solid var(--fail);
             border-radius:10px; padding:10px 14px; margin-bottom:18px; }
.negative { border:1px dashed var(--muted); border-radius:10px; padding:10px 14px;
            margin-bottom:18px; }
.summary { display:flex; gap:12px; flex-wrap:wrap; margin-bottom:24px; }
.stat { background:var(--card); border:1px solid var(--line); border-radius:10px;
        padding:10px 16px; min-width:110px; }
.stat b { display:block; font-size:20px; }
.stat span { color:var(--muted); font-size:12px; }
details.test { background:var(--card); border:1px solid var(--line); border-radius:10px;
               margin-bottom:10px; overflow:hidden; }
details.test > summary { list-style:none; cursor:pointer; display:flex; flex-wrap:wrap; gap:10px;
                         align-items:center; padding:12px 16px; }
details.test > summary::-webkit-details-marker { display:none; }
.chip { border-radius:20px; padding:2px 10px; font-size:12px; font-weight:600; }
.chip.pass { color:var(--ok); background:var(--ok-bg); }
.chip.fail { color:var(--fail); background:var(--fail-bg); }
.chip.skip { color:var(--muted); background:var(--line); }
.tname { font-weight:600; flex:1 1 12em; overflow-wrap:anywhere; }
.tdur { color:var(--muted); font-variant-numeric:tabular-nums; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { text-align:left; padding:6px 16px; border-top:1px solid var(--line);
         vertical-align:top; }
th { color:var(--muted); font-weight:500; }
td.ms { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
tr.fail td { background:var(--fail-bg); }
.pack { margin:0 16px 14px; padding:12px 14px; border:1px dashed var(--fail);
        border-radius:8px; font-size:13px; }
.pack code { background:var(--bg); padding:1px 5px; border-radius:4px; }
.pack .err { white-space:pre-wrap; overflow-wrap:anywhere; color:var(--fail);
             max-height:180px; overflow:auto; margin-top:8px; }
.trace { margin:0; padding:10px 16px; border-top:1px solid var(--line);
         background:var(--bg); font-size:13px; }
.trace code { color:var(--accent); }
.trace .claim { display:inline-block; margin:3px 4px 0 0; padding:1px 7px;
                border:1px solid var(--line); border-radius:12px; background:var(--card); }
.overflow { overflow-x:auto; }
.heal { margin:0 16px 14px; padding:12px 14px; border:1px solid var(--accent);
        border-left-width:4px; border-radius:8px; font-size:13px; }
.heal .why { color:var(--muted); margin:6px 0; }
.heal pre { background:var(--bg); padding:8px 10px; border-radius:6px; margin:8px 0 0;
            overflow-x:auto; font-size:12px; }
.heal .add { color:var(--ok); }
.heal .del { color:var(--fail); }
.verdict { font-weight:600; }
.oracle-diff { font-family:ui-monospace, monospace; font-size:12px; }
footer { color:var(--muted); font-size:12px; margin-top:32px; }
</style>
</head>
<body>
<main>
  <h1>Testence run <code>__RUN_ID__</code></h1>
  <div class="sub" id="fingerprint"></div>
  <div class="integrity" id="integrity" hidden></div>
  <div class="integrity" id="target-change" hidden></div>
  <div class="negative" id="negative" hidden></div>
  <div class="summary" id="summary"></div>
  <div id="tests"></div>
  <footer>schema testence/2 · report is a view over run.jsonl — agents read the ledger,
  humans read this page</footer>
</main>
<script>
const EVENTS = __EVENTS__;
const esc = s => String(s ?? "").replace(/[&<>"]/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const byTest = new Map();
let runStart = null, runEnd = null, targetStart = null, targetEnd = null;
const lastByWorker = new Map();
for (const e of EVENTS) {
  if (e.kind === "run.start") runStart = e;
  else if (e.kind === "run.end") runEnd = e;
  else if (e.kind === "target.info") { if (e.phase === "end") targetEnd = e; else targetStart = e; }
  else if (e.test) {
    // Interleaved workers usually resume the same attempt. The worker
    // only selects a candidate. The full identity still decides membership.
    let card = lastByWorker.get(e.worker);
    const previous = card?.first;
    if (!previous || previous.test !== e.test || previous.project_id !== e.project_id ||
        previous.case_id !== e.case_id || previous.variant_id !== e.variant_id ||
        previous.attempt_id !== e.attempt_id) {
      const identity = [e.project_id, e.case_id, e.variant_id, e.attempt_id];
      // Keep an arbitrary legacy name distinct from a structured attempt.
      const key = identity.every(Boolean) ? JSON.stringify(identity) : JSON.stringify([e.test]);
      card = byTest.get(key);
      if (!card) {
        card = { first: e, starts: new Map(), steps: [], oracle: [] };
        byTest.set(key, card);
      }
      lastByWorker.set(e.worker, card);
    }
    if (e.kind === "step.start") card.starts.set(e.step, e);
    else if (e.kind === "step.end") card.steps.push(e);
    else if (e.kind === "oracle") card.oracle.push(e);
    else if (e.kind === "pack") card.pack ??= e;
    else if (e.kind === "test.end") card.end ??= e;
    if (e.plan?.id) card.contract ??= e;
  }
}
function targetText(record) {
  if (record.error) return `${record.path}: ${record.error}`;
  if (record.fields) return Object.entries(record.fields).map(([k, v]) => `${k}=${v ?? "-"}`).join(", ");
  return String(record.body ?? "").slice(0, 160);
}
const fp = runStart?.fingerprint || {};
document.getElementById("fingerprint").textContent =
  `${runStart?.ts ?? ""} · ${fp.os ?? ""} · python ${fp.python ?? ""}` +
  (fp.base_url ? ` · ${fp.base_url}` : "") +
  (targetStart ? ` · target ${targetText(targetStart)}` : "");
if (targetEnd?.changed) {
  const moved = document.getElementById("target-change");
  moved.hidden = false;
  moved.textContent = `TARGET CHANGED DURING THE RUN · now ${targetText(targetEnd)}`;
}
if (runEnd?.run_status === "incomplete") {
  const issues = (runEnd.integrity_errors || []).map(item =>
    `${item.code}: ${item.error}${item.path ? ` (${item.path})` : ""}`
  );
  const warning = document.getElementById("integrity");
  warning.hidden = false;
  warning.textContent = `INCOMPLETE RUN${issues.length ? " · " + issues.join(" · ") : ""}`;
}
if (runStart?.control) {
  const control = runStart.control;
  const banner = document.getElementById("negative");
  banner.hidden = false;
  banner.textContent = `NEGATIVE RUN · control ${control.name}: ${control.description}` +
    ` · targets ${(control.claims || []).join(", ")}` +
    " · a failure here shows a test can fail for its claim; it is not a product verdict";
}
const seconds = ms => Number.isFinite(ms) && ms >= 0 ? (ms / 1000).toFixed(1) + " s" : "—";
// run.end excludes repeated attempts. Keep every attempt's evidence below.
const outcomes = ["passed", "failed", "broken", "skipped", "aborted", "not_run"];
const counts = outcomes.map(key => runEnd?.[key]);
const tests = counts.every(n => Number.isSafeInteger(n) && n >= 0)
  ? counts.reduce((total, n) => total + n, 0) : "—";
const stats = [
  ["tests", tests],
  ["attempts", byTest.size],
  ["reruns", runEnd?.reruns ?? "—"],
  ...outcomes.map((key, index) => [key === "not_run" ? "not run" : key, counts[index] ?? "—"]),
  ["duration", seconds(runEnd?.duration_ms)],
];
document.getElementById("summary").innerHTML = stats.map(([label, value]) =>
  `<div class="stat"><b>${esc(value)}</b><span>${esc(label)}</span></div>`).join("");
const container = document.getElementById("tests");
for (const { first, end, steps, starts, pack, contract, oracle } of byTest.values()) {
  const status = end?.status === "pass" ? "passed" : (end?.status ?? "not_run");
  const assurance = end?.assurance ?? "unverified";
  const failed = ["fail", "failed", "broken", "aborted"].includes(status);
  const chip = failed ? "fail" : (status === "passed" ? "pass" : "skip");
  const rows = steps.map(s => {
    const st = starts.get(s.step) || {};
    return `<tr class="${s.status === "fail" ? "fail" : ""}">
      <td>${esc(st.intent)}</td><td>${esc(st.target ?? "")}</td>
      <td>${esc(s.status)}${s.error ? " — " + esc(s.error) : ""}</td>
      <td class="ms">${esc(s.duration_ms)} ms</td></tr>`;
  }).join("");
  const oracleRows = oracle.map(o => {
    // Older ledgers use ui/api as the wire keys even for custom comparisons.
    const source = o.oracle_kind ? esc(o.oracle_kind) + " · " : "";
    const differences = (o.diff || []).map(d =>
      `${esc(d.field)}: expected ${esc(JSON.stringify(d.ui))}, actual ${esc(JSON.stringify(d.api))}`
    ).join("<br>");
    const reason = o.observation?.reason ? " · " + esc(o.observation.reason) : "";
    const detail = source + (o.ok ? "matched" :
      differences || (esc(o.observation?.outcome || "failed") + reason));
    return `<tr class="${o.ok ? "" : "fail"}">
      <td>oracle: ${esc(o.name)}</td><td></td>
      <td class="oracle-diff">${detail}</td><td></td></tr>`;
  }).join("");
  const packHtml = pack ? `<div class="pack">
      <b>Evidence pack:</b> <code>${pack.pack_unavailable === "shared_pack" ? "unavailable (shared by attempts)" : esc(pack.dir)}</code> ·
      ${Object.entries(pack.sections_est_tokens || {})
        .map(([k, v]) => `${esc(k)} ~${esc(v)} tok`).join(" · ")}
      <div class="err">${esc(pack.error)}</div></div>` : "";
  const traceHtml = contract ? `<div class="trace">
      <b>Proof contract:</b> <code>${esc(contract.plan.id)}</code>
      ${contract.plan.path ? ` · ${esc(contract.plan.path)}` : ""}<br>
      ${(contract.claims || []).map(claim =>
        `<span class="claim">${esc(claim)}</span>`).join("")}
    </div>` : "";
  // A heal proposal is the actionable half of a failure: show the verdict reading,
  // why it was reached, and the exact edit a reviewer is being asked to accept.
  const proposal = pack && pack.heal_hint ? pack : null;
  const healHtml = proposal ? `<div class="heal">
      <span class="verdict">framework reading: ${esc(proposal.heal_hint.verdict_hint)}</span>
      (similarity ${esc(proposal.heal_hint.score)})
      <div class="why">${esc(proposal.heal_rationale || "see heal.json in the pack")}</div>
      ${proposal.heal_edit ? `<pre>${esc(proposal.heal_edit)}</pre>` : ""}
    </div>` : "";
  container.insertAdjacentHTML("beforeend", `
    <details class="test" ${failed ? "open" : ""}>
      <summary><span class="chip ${chip}">${esc(status.toUpperCase())}</span>
        ${end?.rerun === true ? '<span class="chip skip">RERUN</span>' : ""}
        <span class="chip ${assurance === "verified" ? "pass" : (assurance === "violated" ? "fail" : "skip")}">
          ${esc(assurance.toUpperCase())}</span>
        <span class="tname">${esc(end?.nodeid ?? first.nodeid ?? first.test)}</span>
        <span class="tdur">${seconds(end?.duration_ms)}</span>
      </summary>
      ${traceHtml}
      <div class="overflow"><table>
        <tr><th>intent</th><th>target</th><th>status</th><th>ms</th></tr>
        ${rows}${oracleRows}
      </table></div>
      ${packHtml}
      ${healHtml}
    </details>`);
}
</script>
</body>
</html>
"""


# The HTML parser ends a <script> block at the first "</script" and treats "<!--"
# inside it specially, whatever the JavaScript around them says, and U+2028/U+2029
# end a line in older JavaScript. Console messages, URLs and page text all reach the
# events, so each of these is written as its JSON escape, which parses back to the
# same string.
_SCRIPT_ESCAPES = (
    ("<", r"\u003c"),
    (">", r"\u003e"),
    ("&", r"\u0026"),
    ("\u2028", r"\u2028"),
    ("\u2029", r"\u2029"),
)


_PLACEHOLDER = re.compile("__RUN_ID__|__EVENTS__")


def _script_json(value: object) -> str:
    # Literal scans avoid a translation-table lookup at every Unicode
    # character. None of the replacements contains another trigger.
    text = json.dumps(value, ensure_ascii=False)
    for character, escape in _SCRIPT_ESCAPES:
        # A failed search is cheaper than counting matches for an expanding
        # replacement across a large ledger with no special characters.
        if character in text:
            text = text.replace(character, escape)
    return text


def render_report(run_dir: Path, out: Path) -> Path:
    return _render_reconciled(load_run(run_dir), run_dir, out)


def _render_reconciled(events: list[dict[str, Any]], run_dir: Path, out: Path) -> Path:
    """Apply the same redaction to freshly loaded and shared logical ledgers."""
    return _render_redacted(redact_events(events), run_dir, out)


def _render_redacted(events: list[dict[str, Any]], run_dir: Path, out: Path) -> Path:
    """Render the redacted logical ledger before integration-specific projections."""
    run_id = str(next((e.get("run_id") or e.get("run") for e in events), run_dir.name))
    # One pass, so a run id that spells a placeholder stays a run id.
    values = {"__RUN_ID__": html.escape(run_id), "__EVENTS__": _script_json(events)}
    page = _PLACEHOLDER.sub(lambda match: values[match.group(0)], _TEMPLATE)
    out.write_text(page, encoding="utf-8", newline="\n")
    return out
