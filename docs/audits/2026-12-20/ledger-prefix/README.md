# S8-138 · Reading repeated event bindings

The baseline is Testence `b7c051a` in `codex/outcome-scopes`. The inputs are
the [S8-137 recordings](../assertion-comparison/README.md) on the local
synthetic NextDish RU stand. Windows, CPython 3.13.11, reference kernel
ABI 1, pytest 9.1.1. No browser, application, database or production data
is needed for the parser comparison.

## Change and limits

The controller records the case, variant, attempt, proof, plan, claims
and digests on successive lines. In nd058-214, 16100 lines began with
the same binding as their test start, accounting for 12069585 bytes.
In nd058-212 that was 16004 lines and 11995761 bytes. These counts
include the comma and opening quote of the next key.

In `src/testence/kernels/reference.py`, reconstruct the writer's prefix
from a test start of at most 64 KiB. Only an **exact byte match** permits
the decoder to parse the remaining object fields separately. The opening
quote guard rejects a trailing comma. Changed order, values, missing fields
and deeply nested metadata use the normal path. Each event receives its
own containers. Later duplicate keys keep the decoder's last value.
A malformed suffix is decoded again as a complete line for the original
error location. LF iteration avoids allocating all the raw lines at once.
The reader still validates the original ledger, manifest and attempt
bindings. No change to collection, recording, browser execution or assurance.

## Matched timings

The [driver](bench.py) warms each arm once and alternates the order of
nine pairs, then starts another process with the opposite order.
Collection runs before each timed sample. The percentage is the median
of nine paired reductions. Computing it from the two column medians
instead would answer a different question.

| Work and order | Baseline median ms | Candidate median ms | Paired reduction | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| Decode both recordings from memory, old first | 622.7 | 456.8 | 30.61% | 9/9 |
| Decode both, new first | 612.3 | 430.9 | 30.31% | 9/9 |
| Compare from disk and serialize JSON, old first | 1005.4 | 871.7 | 12.63% | 9/9 |
| Compare from disk and serialize JSON, new first | 1000.9 | 832.7 | 18.82% | 9/9 |
| 80000 synthetic legacy events, one exploratory series | 534.5 | 517.3 | 1.82% | 7/9 |

The exploratory prefix-only version still split the input into a list of
lines. Its median paired reduction was 22.68% (8/9). Host load varied.
The two final series measure the combined change against the same baseline.
The legacy sample uses `bench/kernels.py` without reusable bindings. A
single noisy series is insufficient to claim a speedup there.

Peak traced Python allocations during decoding, measured separately
with the input already resident, exclude interpreter and process memory.

| Recording | Bytes in ledger | Events | Baseline peak bytes | New peak bytes | Reduction |
| --- | ---: | ---: | ---: | ---: | ---: |
| nd058-214 | 22213222 | 16454 | 74282518 | 41963276 | 43.51% |
| nd058-212 | 22084090 | 16358 | 73867169 | 41737035 | 43.50% |

## Verification

The full JSON representation of each of 32812 events matched, including
key order and value types. The serialized comparison matched too. The
S8-137 field check found the same 25 lost observations, the same 25
restored, zero changes on both self-comparisons, 59 changed expectations,
the first failure shift and the expected refusal of a control.
For `training-admin.ru.core-263`, variant `default`, the assertion suffix
changed from `.keyboard` (controller:1432) to `.seed` (controller:1338)
going from 214 to 212. No raw event values are checked in.

`tests/test_kernels.py` compares truncated and damaged rows with the JSON
decoder at every byte position and covers Unicode, duplicate keys, changes
to parameters and digests, large suffixes, nested data and independent
containers. `tests/test_metrics.py` checks the torn tail and rejection of
a corrupt complete record. Focused suite passed 50 with one link fixture
unavailable on Windows (1314).

On 2026-12-20 the first full process ended at 78% without a pytest
summary (`all138.log`, session exit 1073807364, cause unknown). No pass
credit. On 2026-12-21 the full rerun from the start passed 2388 tests
in 1186.93 s. Windows denied two link fixtures and two tests depend on
POSIX process behavior. One existing pytest parameter-ID warning.
Headless examples passed 5 in 7.93 s with the intentional failure demo
skipped. Next repeat the field verification on any new ledger format
before widening prefix eligibility.

## Reproduce

From `D:/Projects/testence-s873`, use the trusted baseline from this repository
and unused pytest temp paths. Output files below are local and ignored.
Only the example and full suites need Chromium. Execute serially.

```powershell
$z='D:/Projects/testence-s873/outputs/s8118-field-20261220'
$runs='D:/Projects/ai_rest_gid_nd058/tests_e2e/testence/runs'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$env:TESTENCE_DEBUG_PORT='0'
$bench='docs/audits/2026-12-20/ledger-prefix/bench.py'
git show b7c051a:src/testence/kernels/reference.py | Set-Content -Encoding utf8 "$z/reference138.py"
uv run --no-sync python $bench $runs "$z/reference138.py" verify *> "$z/verify138.log"
uv run --no-sync python $bench $runs "$z/reference138.py" kernel *> "$z/kernel138.log"
uv run --no-sync python $bench $runs "$z/reference138.py" kernel --reverse *> "$z/kernel2138.log"
uv run --no-sync python $bench $runs "$z/reference138.py" memory *> "$z/memory138.log"
uv run --no-sync python $bench $runs "$z/reference138.py" compare *> "$z/compare138.log"
uv run --no-sync python $bench $runs "$z/reference138.py" compare --reverse *> "$z/compare2138.log"
uv run --no-sync python docs/audits/2026-12-20/assertion-comparison/field.py $runs *> "$z/field-final138.log"
uv run --no-sync python $bench $runs "$z/reference138.py" legacy *> "$z/legacy138.log"
uv run --no-sync pytest -q -rs tests/test_kernels.py tests/test_comparison.py tests/test_metrics.py -p no:cacheprovider --basetemp="$z/pytest-target138-$([guid]::NewGuid().ToString('N').Substring(0,6))" --tb=short *> "$z/target138.log"
uv run --no-sync ruff format --check src tests bench scripts examples docs/audits/2026-12-20/ledger-prefix
uv run --no-sync ruff check --no-fix src tests bench scripts examples docs/audits/2026-12-20/ledger-prefix
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q -rs -p no:cacheprovider --basetemp="$z/pytest-all138b" --tb=short *> "$z/all138b.log"
uv run --no-sync pytest examples -q -rs --testence-headless -p no:cacheprovider --basetemp="$z/pytest-ex138b" --tb=short *> "$z/ex138b.log"
```
