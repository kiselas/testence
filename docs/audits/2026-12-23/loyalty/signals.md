# S8-220 · Network diagnostics across Playwright contexts

23 December 2026. Windows RU, Python 3.13.11, Playwright 1.62.0, local
Chromium, one worker. Base Testence 4ce85da on codex/outcome-scopes.
No published release. [Reproduction script](twins.py).

A guest could fail to submit a batch even when the main browser's network
log was clean. In [CORE-301](privacy.md) the operator and guest used
different contexts. An operator-only check could not explain a guest's 422.

## Implementation and boundary

Use [NetworkSignals](../../../en/agent-workflow.md#network-diagnostics-for-multiple-roles)
around each independent context. Keep it open until the last relevant request.
One read per buffer, no new browser subscription. Only classified issues
need a binary search over that role's completed step intervals. The report
stores approved labels, method, status, state and mock flag. The labels must
be static. Do not construct them from test data. Background traffic can
coincide with a step. An observed start is timing evidence only.

Standalone diagnostics do not change pytest, claim verdicts or CI. The optional
file sink belongs to the consumer. Failure to snapshot produces an explicit
unknown state without serializing exception text or replacing the UI error.
Capture limit counts can include discarded bodies. A positive count cannot
tell how many requests were lost. Unobserved requests, other protocols and
requests excluded by the engine's API filter are outside the report.

## Controls and cost

The first synthetic fixture used /events, which was outside the default
/api/ filter. The independent POST check caught an empty log. Added a
rejection for explicitly configured routes outside that filter. Then ran
a new fixture under /api/ with request and response body capture enabled.
The operator and guest both click Send and verify the status in the UI.
The same route returns 202 and 422. Logout on the guest page produces a
separate 401. Check raw status sequences in memory and require exactly
guest.send and guest.logout in the report. Require no origin, query marker
or synthetic body sentinel. The test never calls an application endpoint.

From the worktree root in PowerShell, with a new unused pytest directory:

```powershell
$env:TESTENCE_DEBUG_PORT='0'
$z='outputs/s8155-20261221'
$env:TEMP="$PWD/$z/tmp"
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
uv run --no-sync pytest -q tests/test_network_signals.py -p no:cacheprovider --basetemp="$z/pytest-signals220c" --tb=short
uv run --no-sync python docs/audits/2026-12-23/loyalty/twins.py
```

18 tests passed in 0.08 s. Unit controls cover a late response, hidden
query and fragment, unknown method, failed transport, mocked response,
pending request, an earlier buffer entry, outside-step traffic, capture
limits, failed collection, invalid filter and duplicate labels.

One warm-up pair then 10 alternating pairs on two reused contexts with
fresh pages and cleared taps. Both arms include the same named steps and
three visible outcomes. The timer includes navigation, actions, checks,
watch setup and serialization, excluding startup, writer close and disk IO.

| Interval | Median ms | Nearest-rank p95 ms |
| --- | ---: | ---: |
| Named steps only | 265.0934 | 268.2730 |
| Watched steps | 264.9379 | 282.0724 |
| Snapshot and JSON alone | 0.0644 | 0.0910 |

The median paired difference was −0.4380 ms. No speed gain established.
The p95 is the maximum of ten measurements. Payload size was 385 bytes.
Local receipts under outputs/s8155-20261221 include signals220c.log,
twins220.log (initial filter failure) and twins220b.log (paired measurements).

## Regression

From the same shell and worktree with new exclusive temporary paths:

```powershell
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-23/loyalty
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-23/loyalty
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full220" --tb=short --durations=12
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-examples220" --tb=short
uv run --no-sync pytest -q tests/test_documentation.py -p no:cacheprovider --basetemp="$z/pytest-doc220" --tb=short
```

Formatting, lint and types passed. Full regression started at 02:29:13
UTC+3. 2537 passed, 4 skipped, one warning from the synthetic secret-in-ID
test in 1072.62 s. Examples 5 passed and 1 skipped in 6.92 s. Documentation
14 passed in 0.26 s. Receipts full220.log, examples220.log and doc220.log.
Next verify role attribution on the local CORE-322 stand with
`uv run --no-project --python $tv testence inspect runs/nd058-411 --json`
from NextDish, comparing the local sidecar with the primary network summary.
Do not infer UI assurance from these signals.
