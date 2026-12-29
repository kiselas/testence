# ND-LAB-92 · Testence 0.2.0 release matrix

The [first PR run](https://github.com/kiselas/testence/actions/runs/52475726627)
at `dd4dd460f6f9cb9eaaf96f242f73f702d19b5bba` failed. The three
minimum-dependency suites timed out in `tests/test_ui_list.py`. The
remaining errors included the export mock target on Python 3.10, button
lab setup, fingerprint failure injection, disabled option selection and
same-tick Windows network events. The cancelled macOS job did not verify
that environment.

## Local isolation on Windows

- `5a2a068` patches the sanitizer module explicitly on Python 3.10.
  `e7d60c0` uses positions for network events sharing the step timestamp.
  A fixed clock regression and live two-role requests exercise the boundary.
- On Python 3.10.19, pytest 8.0.0, Playwright 1.49.0 and bundled Chromium,
  `python -m pytest -vv -s -x tests/test_ui_list.py` hit a fatal Node
  heap limit of about 4 GiB after 14 seconds on the first live mismatch.
  In that driver `combineTokens` tests the length of the token chain
  instead of the output count. Grouped selectors can exhaust the process
  while producing equivalent diagnostic spellings. A local experiment
  extending the empty prefix let all 53 list tests finish. We discarded it.
- The same binding implements `Locator.is_enabled` through
  `Frame.is_editable`. Its native selection also allowed a disabled
  option to trigger a change. Supporting those behaviours would undermine
  reviewed interactions. The new floor is the already locked and exercised
  1.62.0. Intermediate releases were not qualified. Older pins must change.
  No test, job, assertion or worker was removed. The fingerprint failure
  is injected at either supported read path and must fire exactly once.

## Repeat the focused run

At `e7d60c0` with the support, package, workflow and test changes in
this commit, `TESTENCE_DEBUG_PORT=0` and the exclusive serial lab lock,
the following commands passed. Use an unused temporary directory.
Local logs under `outputs/release-020-20261229/` include `min-list-first.log`,
`min-list2.log` (experimental), `install-floor62.log` and `verify62.log`
(281 passed in 122.78 s). The focused run is separate from the release gate.

```powershell
uv lock --check --offline
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
$out="$PWD/outputs/release-020-20261229"
uv venv --python 3.10 "$out/floor62"
uv pip install --python "$out/floor62/Scripts/python.exe" "jsonschema==4.23.0" "playwright==1.62.0" "pytest==8.0.0" "pytest-xdist==3.6.1" "spdx-tools==0.8.5" "pillow==12.1.1" .
& "$out/floor62/Scripts/python.exe" -m pytest -q -p no:cacheprovider --basetemp="$out/tmp-verify62" --tb=short -rfEs tests/test_ui_list.py tests/test_select_value.py tests/test_button_sample.py tests/test_fingerprint_diagnostics.py tests/test_browser_reuse.py tests/test_documentation.py tests/test_export_owned_rows.py tests/test_network_signals.py
```

Next verify all jobs of [PR 108](https://github.com/kiselas/testence/pull/108)
and the clean main commit. Only the latter supplies release distributions.

## macOS follow-up

The [second PR run](https://github.com/kiselas/testence/actions/runs/52486701438)
at `c0437a1df470707ccf0abdfa6f7d1abbee42febc` passed the six Linux
and Windows suites and the locked Python 3.10 macOS suite. GitHub could
not allocate a runner for the macOS visual job. Two failures remained.

- Python 3.12 saw a connection reset during `test_pair[no-right]` setup.
  Three synthetic handlers could close a connection with an unread POST
  body. Consume the body before replying, check the two-device API payload
  and frame the response. The macOS reset itself requires hosted verification.
- At the floor, `other-result` was unverified despite a successful pytest
  run. On Windows, wait for the page to settle before the final click in
  that variant, then delay its HTTP 201 by 350 ms in `Screen.send`. This
  reproduces an identical result. Navigation could cancel the POST response
  after the server had saved the mutation. Check that response from the
  original click before leaving. Keep the visible result, independent GET,
  write counts and rejection of the unexpected step `s4`.
- Local comparison under the same lock and browser settings used
  `& "$out/floor62/Scripts/python.exe" "$out/navigation-race.py" before`
  and `after`, with the original test from `git show c0437a1:bench/transition_proof.py`
  and the updated version. See `nav-before.log` and `nav-after.log`.
  Both runs had four attempts, five browser writes, four fresh reads and
  quality exit 10. Only the original lost proof of the response.
- `$env:PYTHONPATH="$PWD/src"` and
  `& "$out/floor62/Scripts/python.exe" -m pytest -q -p no:cacheprovider --basetemp="$out/tmp-macproof" --tb=short -rfEs tests/test_ui_actor_writes.py tests/test_ui_transitions.py tests/test_ui_policy.py tests/test_persistence.py tests/test_persistence_form.py`
  gave 355 passes in 85.10 s (`macproof.log`).
