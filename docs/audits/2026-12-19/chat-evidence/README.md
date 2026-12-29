# S8-84 · Early UI binding checks and an outgoing chat control

Local authoring experiment, 2026-12-19. Testence runtime `f2452d3`
(unchanged in documentation commit `cda4e7f`), Python 3.13.11,
Playwright 1.62.0, Windows 11 build 26300, headless Chromium 151.0.7922.34.
Application `04f436f9`, local preflight `2bc91265`, chat tests `24adabe0`.
No change to the framework runtime or the approved proof policy.

## Authoring failures worth catching early

During guest chat authoring an attempt to attach both IDs to
`expect_value` failed the source check. A second invalid binding on
`expect_hidden` would have required another pass. The final tests keep
both checks as prerequisites and bind a positive visible result separately.
For the cleared input this includes a visible input showing its placeholder.
For the typing indicator it includes a visible input in the drawer with
the indicator absent, after the answer appeared.

The application's `preflight.py` now returns source diagnostics together,
before opening a browser. It checks known proof keys on actions and
comparisons against installed signatures. It also rejects literal UI labels
on data comparisons through `ex.verify` or common module-level imports of
`testence.oracle.verify`. It never executes a test to recover arguments.
The signature table lives for just one scan. This is a lint check for
ordinary Python source. Dynamic arguments, shadowing, wrappers and aliases
outside the recognized syntax require runtime evidence and review.

Six negative tests failed against the earlier checker. Five additional
import forms failed before alias handling. All 57 local harness tests
then passed, including unrelated clients and real custom and API calls.
Testence's 24 UI policy and run projection tests passed in 5.27 s.
The active runtime already reconciles UI evidence. Catching an invalid
label earlier saves the cost of a doomed replay.

On the same 105-case checkout, a short serial ABBA probe repeated four
times found median source scan times of 97.013 ms for the previous
implementation and 89.612 ms for the candidate. Five of eight pairs were
faster. These noisy local observations do not establish a general gain.

## Test the sender as well as the visible echo

Seven browser scenarios used the real local menu and configuration,
a controlled AI availability response and a Playwright WebSocket peer.
The peer observes outgoing chat frames and supplies deterministic history
and replies. It does not exercise the server-side worker or model.
`nd058-060` produced all 40 required observations. All 23 UI, one fresh
configuration and nine custom checks passed. Seven comparisons detected
a second connect frame. Menu subscription requests the default language
and chat opens another connection with Russian selected. The intended
connection contract is under review. Preserve the one-connect expectation
until a decision is recorded. Do not equate seven failed comparisons
with seven distinct product defects.

In `nd058-061` an explicit control on `chat.ru.core-162` changed outbound
text inside the browser after the UI echo. Both user-visible assertions
still passed. The full frame sequence already failed in the baseline.
A separate `chat.ru.core-162.payload` assertion caught the new discrepancy.
The comparator requires the same source, policy, expected values and
observed IDs. The delta is diagnostic only. This negative trial cannot
establish assurance on a failing baseline.

## Reproduce

From Testence on the local Windows checkout, use a fresh output directory

```powershell
$env:TESTENCE_DEBUG_PORT='0'
$z="$PWD/outputs/s883-20261219"
uv run --no-sync pytest -q tests/test_ui_policy.py tests/test_run_projection.py --basetemp="$z/tmp/policy"
```

Local log in `outputs/s883-20261219/policy.log`. From the application's
`tests_e2e/testence` with its local stand and variables from the suite
README, set fresh run IDs on replay

```powershell
. ./stand/credentials.ps1 -AppRoot $Root -RunnerPython $tv
$env:TESTENCE_DEBUG_PORT='0'
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence stand/check_preflight.py stand/check_compare.py -q --basetemp=.local/tmp/preflight-060
uv run --no-project --python $tv python registry.py --prepare .local/preflight/nd058-060
$env:ND058_RUN_ID='nd058-060'
uv run --no-project --python $tv testence run --project . --run-id nd058-060 -- test_chat.py --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-060 -q --tb=short --durations=4
$env:ND058_RUN_ID='nd058-061'
uv run --no-project --python $tv testence run --project . --run-id nd058-061 --control discarded-chat-text -- test_chat.py::test_user_message --testence-headless --testence-browser-reuse --basetemp=.local/tmp/nd058-061 -q --tb=short --durations=4
uv run --no-project --python $tv python stand/compare.py runs/nd058-060 runs/nd058-061 --control-delta discarded-chat-text
```

Local evidence in `runs/nd058-060/run.jsonl`, `runs/nd058-061/run.jsonl`,
`.local/nd058-060-delta.json` and `.local/check-views-060.json`.

## Next hypothesis

Measure whether emitting all source errors at once improves authoring on
a second corpus. Include shadowed names, unsupported keyword dictionaries
and intentionally independent helpers. Require zero false positives on
valid examples and no authority to approve UI claims. Keep the local
experiment out of core until those results are available.
