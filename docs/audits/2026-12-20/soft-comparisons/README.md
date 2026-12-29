# S8-130 · Consecutive independent comparisons

In NextDish CORE-450 a mobile organizer saved a quantity with a
deliberately undersized button. A mismatch in the second of seven
layout comparisons prevented the remaining five from reaching the
journal. An outer `ex.soft` alone produced the same incomplete run.
With a separate `ex.step(title, check=True)` around each comparison,
all 32 required observations were reached on both runs. Exactly one
failed on the control. See [the field notes](../../../ru/nextdish-observations.md)
and [authoring guidance](../../../en/testing-a-feature.md).

## Repeat

From Testence `f2c46b3` with this audit, Windows 11, CPython 3.13.11,
PowerShell 7, one local process. The script uses disposable temporary
directories and the real writer. Run without Python optimization so
that the contract assertions execute.

```powershell
$z='D:/Projects/testence-s873/outputs/s8118-field-20261220'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
$file='docs/audits/2026-12-20/soft-comparisons/bench_group.py'
uv run --no-sync ruff check $file
uv run --no-sync python $file *> "$z/group-130.log"
if ($LASTEXITCODE) {throw 'measurement'}
```

The first probe assumed a flat output directory and stopped before
reading the journal. Use the actual path supplied by the writer.

## Observations

- Two mismatches at offsets 0 and 4 in seven independent comparisons.
  Direct `ex.verify` inside `ex.soft` produced only the first failed
  assertion. Explicit check steps produced all seven and both failures.
  Both approaches raised an error. Each observed assertion kept its
  original ID, claim, outcome and custom source.
- A collection exception at offset 2 stopped both approaches after
  two successful observations. It was never treated as a mismatch.
- Six alternating pairs of 1000 successful comparisons each after
  warmup. Timing includes writer setup, comparisons and close. It
  excludes subsequent journal verification and temporary directory
  removal. No browser, pytest runner, network or application timings
  are included.

| Inside one soft group | Median ms | Range ms | Events | First sample bytes |
| --- | ---: | ---: | ---: | ---: |
| Direct verify | 784.585 | 693.47–915.62 | 2002 | 1,071,536 |
| Explicit check steps | 971.565 | 889.59–1142.47 | 4002 | 2,029,221 |

The explicit steps added 186.98 ms to the median and 2000 events.
This local comparison concerns 1000 measurements, not 1000 tests.
The ledger sizes include source locations and can vary by machine.

## Next experiment

Preserve the complete failure set without requiring a second wrapper
per comparison. Test a malformed binding, an unavailable browser, a
collection exception and two disjoint mismatches. Keep ordinary
fail-fast behavior outside the group. Require all original IDs and
sources, no extra action and a failed final result on any mismatch.
Measure successful and failing groups separately. Check compatibility
with explicit check steps before changing the runner.
