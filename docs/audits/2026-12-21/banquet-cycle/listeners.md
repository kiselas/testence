# S8-170 · Serialize evidence once and isolate listeners

21 December 2026. Windows 11, Python 3.13.11, one worker, varying host
load. Baseline Testence `13b048a`. [The local NextDish rehearsal](rehearsal.md)
uses an EvidenceWriter listener for UI diagnostics. The pytest Allure
stream uses the same path.

## Defect and change

The writer serialized each event for the ledger, serialized it again
when listeners were present and passed one decoded dictionary to all
listeners. The stream made another JSON round trip to retain its own
copy. A listener mutating a nested result and raising an exception could
change the result seen by the next listener. The persisted record still
held the original outcome.

`src/testence/evidence/writer.py` now passes the existing payload dictionary
to its private helper, returns the exact serialized line with its Event and
decodes it independently for each listener outside the lock. The direct
call path in `src/testence/export/stream.py` retains its defensive copy.
`src/testence/pytest_plugin.py` registers `AllureStream.consume` to take
ownership of a private document. Durability, flushes, redaction and
on-disk formats are unchanged. More than one listener requires an
independent decode per listener. Measure high subscriber counts separately.

In `tests/test_evidence_scale.py`, active and deferred writers originally
called `Event.to_json` twice per listening event. The nested emission
test already passed. The faulty listener test failed independently
before isolation. After the changes both writer modes must serialize
once, preserve the ledger, mask synthetic data and isolate the listener
from the Event. A nested emission must leave the outer document intact.
A failing listener must preserve the outcome for the next recipient
and leave its diagnostic in the ledger.

## Sequential measurements

[listeners.py](listeners.py) loads the baseline writer and stream from
Git and compares the working versions in one process. Each batch writes
32 synthetic cases with 24 steps each, one failed test, one failed step,
1602 events, and the same marker for masking. Each series runs ABBA twice
per mode. All events must match after excluding only timestamps. Listener
documents must equal the parsed ledger. Stream output must contain exactly
31 passes and one failure. Neither ledger nor result files may contain the
marker. Time includes emission, disk durability and closing, excluding file
verification. The Allure stream writes to a local temporary directory.

The initial version still expanded keyword arguments in the private
helper. It measured 6.23% slower without listeners, 3.16% faster with
one listener and 12.44% faster with streaming. That short sample included
a slow plain batch. Remove the extra argument copy and measure again.
All three final series are retained below, including individual slower
batches. Timings are seconds summed over four batches per side per series.

| Mode | B before / after | C before / after | D before / after | Aggregate reduction | Faster pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ledger only | 0.9181 / 0.7290 | 0.9457 / 0.7987 | 0.7754 / 0.7600 | 13.32% | 10/12 |
| One collecting listener | 0.8846 / 0.7970 | 0.8744 / 0.8485 | 0.7697 / 0.7314 | 6.00% | 9/12 |
| Streaming Allure | 2.0680 / 1.8450 | 2.1519 / 1.7440 | 2.5349 / 2.4656 | 10.37% | 11/12 |

The stream improved by 10.78%, 18.95% and 2.73% per series. Host and
filesystem variation are large relative to these small batches.
The no-listener result in particular should be rechecked on a quiet host.
These measurements do not estimate browser suite time, network upload or
hosted Allure or TestOps behavior.

## Reproduction and receipts

From the Testence worktree with fresh pytest paths. Each measurement
starts a new Python process. The stream tests include post-run comparison,
interruption and parallel workers.

```powershell
$z='D:/Projects/testence-s873/outputs/s8155-20261221'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$env:PYTHONUTF8='1'
uv run --no-sync pytest -q tests/test_evidence_scale.py -k listener --tb=short -p no:cacheprovider --basetemp="$z/red170"
uv run --no-sync pytest -q tests/test_evidence_scale.py tests/test_allure_stream.py --tb=short -p no:cacheprovider --basetemp="$z/green170b"
uv run --no-sync python docs/audits/2026-12-21/banquet-cycle/listeners.py
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-21/banquet-cycle
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q -p no:cacheprovider --basetemp="$z/pytest-full170" --tb=short
uv run --no-sync pytest examples -q --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex170" --tb=short
```

Local receipts in `$z` include `red170.log` (two failures), `green170.log`
(18 passed), `red170b.log` (one failure), `green170b.log` (22 passed
in 3.40 s), `listeners170.log` (initial version), `listeners170b.log`,
`listeners170c.log` and `listeners170d.log` (final version).

The full regression recorded 2497 passed, four skipped and one
PytestWarning in 1114.36 s (`full170.log`). Headless examples recorded
five passed and one skipped in 7.41 s (`ex170.log`). The skipped cases
are excluded from the passed counts. No public release was produced.
