# NextDish CORE-448 · native visibility and exact values

20 December 2026. Windows 11, Python 3.13.11, Playwright 1.62.0, bundled
Chromium 151.0.7922.34, Testence runtime 5c78d25. NextDish application
04f436f9, branch `codex/nextdish-testence-local`, browser test d851fa30,
local authoring guard e658e1be. Run from `tests_e2e/testence` with the
isolated RU stand described there. No CI jobs. Source and receipts live
in separate repositories. Paths below refer to the NextDish worktree.

## S8-124 · observing a real page transition

The organizer needs to return to a stale document. Merely switching pages
with `bring_to_front` left the document visible in the default setup.
In the installed Playwright driver, `lib/coreBundle.js` lines 37395–37399
enable Chromium focus emulation for the main frame unless the default
context is attached with `noDefaults`. We compared both modes in a fresh
headless shell with the matching bundled revision. This comparison varies
all defaults together and cannot isolate a single flag.

The full Chromium probe with a random marker produced a request to a
Kaspersky host. The loopback guard blocked it. The probe failed closed.
We used no real invitation in this experiment and changed no machine
protection settings. The following measurements use headless shell only.

```powershell
$q=(Get-Location).Path
$l="$q/.local"
$env:TEMP="$l/tmp"
$env:TMP=$env:TEMP
. ./stand/local.ps1
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
$env:TESTENCE_DEBUG_PORT='0'
Set-Location $q
uv run --no-project --python $tv python -m stand.probe_tab *> "$l/probe-tab-169b.log"
```

| connect_over_cdp no_defaults | startup, s | wall, s | visibility events |
|---|---:|---:|---|
| false | 0.203 | 0.351 | none |
| true | 0.204 | 0.331 | hidden, visible |
| true | 0.229 | 0.432 | hidden, visible |
| false | 0.239 | 0.380 | none |

Each trial used an empty temporary profile, a loopback CDP port and
`Browser.setWindowBounds` to minimize and restore the window.
The probe checked online and offline states, one document request,
fragment removal and no external or exposed marker in observed traffic.
Both event pairs were trusted. These four observations measure capability
on this installation. They establish neither cross-platform support nor
a startup improvement.

In `runs/nd058-170/run.jsonl`, the guest uses a real button. CDP loses the
first successful response. PostgreSQL already has 81 units (148), while the
guest still sees 80 (143). The offline state (152), pending retry (157),
save (159), wake (164), final UI (166), trusted visibility transitions (169),
single durable effect (177), matching request bodies and UUIDs (180),
traffic (182), edit lock (184) and cleanup (199) must all pass.
The manager independently observes the result. Guest Playwright checks
remain custom observations. A premature unlock on wake in nd058-171 failed
only event 184 despite the correct final amount. Both runs reached 29/29.

Commands and receipts for the live tests and the six-case regression are in
`docs/testcases/runs/2026-12-20-testence-banquet-recovery.yaml`.
One worker, 32.31 s isolated, 34.76 s fault control, 101.17 s for nd058-172
with 243/243 checks matching the earlier samples. Compare the control with

```powershell
uv run --no-project --python $tv python stand/compare.py runs/nd058-170 runs/nd058-171 --control-delta early-unlock
```

## S8-125 · detect a plan mismatch before opening a browser

The first version used an entire sentence for the exact value of a form
field. Validation and preparation succeeded independently of the Python
binding. In nd058-169 the runner rejected the mismatch at step end 173,
32.23 s into a failed test run with only 24/29 observations. Quantity
remains 80 + 1. The explanation is now outside the literal value.

NextDish `preflight.py` and `stand/value_contract.py` reuse the parsed
Python tree without importing test modules. They join unique claim and
assertion IDs to reviewed UI rules. Five literal sites are covered. Two
dynamic sites still need runtime checks. Only the local helper pattern
and simple module imports are recognized. No general name resolution
or data flow analysis is claimed. Shadowed names need additional controls
before this could be offered to arbitrary projects.

The 19 controls in `stand/check_value_contract.py` had 12 failures before
and passed after the change (0.18 s). The full stand harness passed
589/589 in 9.18 s. Recreate the original plan inside a temporary copy
and verify the digest against the ignored validation receipt. Use the
corrected source at e658e1be for both sides.

```powershell
uv run --no-project --python $tv python -m pytest --noconftest -p no:testence stand/check_value_contract.py -q --basetemp=.local/tmp/exact-after --tb=short
git show d851fa30:tests_e2e/testence/preflight.py > "$l/preflight-original-448.py"
@'
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import median
from time import perf_counter
from tempfile import TemporaryDirectory
import preflight,json,shutil
from testence.contracts import load_plan
baseline=spec_from_file_location("preflight_old",Path(".local/preflight-original-448.py"))
old=module_from_spec(baseline)
baseline.loader.exec_module(old)
root=Path(".")
before,after=[],[]
for i in range(8):
    for fn,times in ([(old.check_views,before),(preflight.check_views,after)][::1 if i%2==0 else -1]):
        start=perf_counter()
        fn(root)
        times.append(round((perf_counter()-start)*1000,3))
print("baseline",before,median(before))
print("candidate",after,median(after))
with TemporaryDirectory(dir=".local/tmp") as tmp:
    target=Path(tmp)
    for p in root.glob("*.py"):
        shutil.copyfile(p,target/p.name)
    shutil.copytree(root/"specs",target/"specs")
    path=target/"specs/banquet-recovery.md"
    source=path.read_text(encoding="utf-8").replace("В первой строке менеджер видит 81 порцию. Исходные 80 плюс одна прибавка при шаге 1.\n\n","").replace('"expected": "81"','"expected": "В первой строке менеджер видит 81 порцию."')
    path.write_text(source,encoding="utf-8")
    report=json.loads(Path(".local/banquet-169-validate.json").read_text(encoding="utf-8-sig"))
    assert load_plan(path).summary()["digest"]==report["digest"]
    old.check_views(target)
    start=perf_counter()
    try:
        preflight.check_views(target)
    except TypeError as exc:
        msg=str(exc)
        assert "81" not in msg and "banquet_recovery.py" in msg and "banquet-recovery.md" in msg
        print("rejected",round((perf_counter()-start)*1000,3),msg)
    else:
        raise AssertionError("missed original problem")

'@ |uv run --no-project --python $tv python -| Tee-Object -FilePath "$l/bench-value-448.log"
```

The previous guard accepted the original error. The new one rejected
`banquet_recovery.py:227` in 554.826 ms without printing either literal.
This time includes scanning the temporary copy. It excludes process startup
and plan preparation. The measurements below cover only `check_views`
on the corrected worktree, in one warm process, alternating the order.

| check | samples, ms | median, ms |
|---|---|---:|
| previous | 207.909, 243.017, 293.583, 280.798, 277.526, 299.283, 300.251, 276.269 | 279.162 |
| with literals | 241.468, 270.889, 309.866, 273.573, 276.172, 285.634, 293.022, 345.693 | 280.903 |

The median difference of +1.741 ms is small relative to the spread.
The benefit is earlier feedback on a bad binding. No replay speedup is
claimed. Preserve runtime comparison for every binding and never infer
that a passing source check proves the UI value.
