# S8-88 · Menu delivery and run-specific identities

## Decision

Measure the time to the first catalog request before tuning text waits
again. A first usable menu requires both the exact empty cart count and
the named visible dish. Compare fresh browser contexts and reloads
separately. Preserve the error gate and every browser assertion. Only
adopt a different server after comparing bound outcomes and build cost.

Windows 11 build 26300, Python 3.13.11, Testence ace7951, Playwright
1.62.0, bundled Chromium 151.0.7922.34. Application base 04f436f9, Vite
8.4.2, local synthetic tests at 9d872044. The preview and development
servers use the same local backend. Run from `tests_e2e/testence`
with the RU development stand active. The script starts and stops its
own preview and uses no owner credentials.

```powershell
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
pwsh -NoProfile -File stand/bench_menu.ps1 -RunnerPython $tv -Delivery
```

The first invocation produced ordinary readiness data only. PowerShell
unwrapped the single option and splatted each character separately.
The script now preserves an array and Python rejects unrecognized arguments.
Exclude that first run (`.local/menu-ec84dd570af0433a8f617b39efcf9d9f`).
Use `.local/menu-22e009d50436436293c4d07042fa3ce2/ready.json` and
`build-time.txt`. Build 2986 ms. Exit 1. All 32 samples encountered
one loyalty GET 404 and two console errors each. No server switch.

## Results

Four blocks of dev, preview, preview, dev. Eight pairs in each phase.
Timing buffer raised to 4096 before navigation. Browser timestamps
come from Navigation and Resource Timing. The readiness timer wraps
the original Testence actions. The post-check resource read is outside
the timed region. Script counts use initiatorType script and include
only responses completed before the first catalog request for the
"before" column. Preloaded links can use other initiators. Durations
overlap. The median of differences generally differs from a difference
of medians.

| Phase and server | Document end ms | Scripts before catalog | Catalog start ms | Catalog duration ms | Ready ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh dev | 9.6 | 149 | 444.1 | 74.1 | 833.15 |
| Fresh preview | 8.5 | 23 | 206.9 | 92.1 | 566.64 |
| Reload dev | 9.0 | 149 | 290.3 | 67.4 | 539.88 |
| Reload preview | 7.0 | 23 | 132.1 | 69.5 | 353.72 |

Fresh preview started catalog fetch a paired median 236.2 ms earlier.
The fetch itself took 11.4 ms longer at the paired median. Ready time
fell a paired median 257.6 ms and 2015.9 ms total. On reload the
corresponding startup and ready savings were 159.2 and 183.1 ms.
All 16 pairs favoured preview on readiness. Eight fresh opens alone
did not repay the build. Fresh plus reload saved 3455.2 ms, leaving
469.2 ms before preview startup, shutdown and subsequent operations.
These timings do not predict the runtime of the full suite.

Next measure a sequence with UI actions, separate application and
console diagnostics, then compare bound results on both targets.
The Academy lazy-load assertion currently observes a Vite source module.
A built variant needs its own mapping to a chunk from the build manifest.
Do not remove the check to accommodate a different server.

## Authoring finding

In training-admin.ru.core-262 a user imported just the bakery category
and edited a temporary dish from 111 to 137 in the normal menu. A second
opening had to show the original price. The independent read checked
category membership, source, language, content and identity of the
saved version. The first paired comparison rejected runs nd058-080 and
nd058-081 because generated dish, material and version numbers changed.

Keep strict comparison between runs. Express the identity invariant in
the scenario. Compare every fresh positive integer ID against the
corresponding ID in this attempt's creation receipt. Reject coercion
from booleans, floats or strings. Keep the expected content from the
seed and check cardinality separately. Fourteen new harness tests cover
these distinctions. The local harness passed 79 tests.

At 9d872044, nd058-082 passed 25 assertions in 7.45 s. In nd058-083
the synthetic display changed to 137 while the server retained 111.
Step s62 failed the bound UI price check and the independent full text
comparison also detected 137. All 25 observations present, eight server
checks passed, no integrity errors. This is diagnostic control evidence.
The comparison never grants proof. See the application's local receipt
`.local/nd058-082-delta.json` and its README for stand and seed commands.
