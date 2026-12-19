# S8-79. First usable menu and repeat observation

## Decision

Measure time to the first observable product state before optimising a
slow locator. Keep the existing server as the default. Neither server passed
the clean-network check. Every sample recorded one loyalty HTTP 404 and
two console errors before the measurement boundary. No filter suppresses
these errors. Replaying a smaller set of claims or accepting missing modules
would invalidate the comparison.

## Browser series

Testence 172b736, application 04f436f9, harness c9a934c0, Windows 11,
Python 3.13.11, Playwright 1.62.0, Chrome 151.0.7922.34 headless,
local Vite 8.4.2 and Uvicorn. One browser, 16 independent contexts, four
blocks of dev, bundle, bundle, dev. Each context opens the synthetic
menu once and then explicitly reloads that page. Server caches can be
warm on both arms. No test accounts or persisted user data are needed.

1. Measure the navigation call, then exact text of the empty counter,
   then visibility of the heading for a seeded dish.
2. Record elapsed time through the heading. Compare the same counter
   and heading again on the rendered page, timing each operation.
   These reads are unconditional measurements after a successful check.
   Any assertion error aborts the experiment. Also verify the heading text.
3. For each phase record HTTP failures by path and console error counts
   up to the final assertion. The harness raises after writing all samples
   if either signal is present.

Each cell shows median / nearest-rank p95 milliseconds, eight samples.
At this size p95 is the maximum. The ready interval is measured end to
end, so its median need not equal a sum of component medians.

| Operation | Dev fresh | Built fresh | Dev reload | Built reload |
|---|---:|---:|---:|---:|
| Navigation | 232.14 / 288.97 | 109.44 / 214.22 | 128.73 / 145.41 | 64.87 / 75.33 |
| First text | 549.80 / 627.51 | 463.28 / 548.91 | 364.02 / 397.79 | 261.37 / 305.82 |
| First heading visibility | 28.39 / 38.87 | 27.69 / 33.17 | 26.10 / 27.98 | 25.93 / 30.96 |
| Ready | 812.14 / 914.90 | 597.54 / 792.75 | 519.59 / 566.32 | 356.76 / 400.06 |
| Rendered text | 11.61 / 15.14 | 11.62 / 17.15 | 11.31 / 14.99 | 12.45 / 16.15 |
| Rendered heading visibility | 15.99 / 17.79 | 16.79 / 21.54 | 15.14 / 23.49 | 17.24 / 26.31 |

The built server reached the first usable state earlier in all eight
pairs for each phase. The reductions in the two medians were 26.42% and
31.34%. Across the eight fresh contexts the total difference was 1682.27 ms,
with another 1321.44 ms for reloads. Together that barely covered the
2990 ms build and excluded preview startup. A test suite using independent
contexts should use the fresh arm when estimating its own break-even point.
The low rendered times suggest substantial application startup work during
the first text check. This comparison cannot assign a precise share to
framework overhead, rendering, network or polling.

From the local suite directory with the disposable server on port 15158

```powershell
$tv = 'D:/Projects/testence-s873/.venv/Scripts/python.exe'
pwsh -NoProfile -File stand/bench_menu.ps1 -RunnerPython $tv -Ready
```

The measured command exited 1 on the shared errors described above.
Local evidence under `.local/menu-745792423b614c35a879fe5f516360d7/`
includes `ready.json`, `bench.log`, `build-time.txt` and
`r-20261219-170037-dd6045/run.jsonl`. Preview used loopback port 15159
and stopped in teardown. This is diagnostic evidence only.

## Plan preparation

Read each fresh `*-prepare.json` in the corresponding local
`.local/preflight/<id>/` directory. Sum `timings.plan_ms`,
`timings.total_ms` and the individual HTTP `checks[].duration_ms`.
The total covers the readiness function. Process startup, YAML registry
parsing and the separate validation pass are outside that measurement.

| Run | Plans | HTTP calls | Plan parsing ms | HTTP ms | Total ms |
|---|---:|---:|---:|---:|---:|
| nd058-029 | 16 | 144 | 5.6 | 3290.2 | 3384.9 |
| nd058-033 | 20 | 200 | 8.0 | 5903.9 | 6036.5 |
| nd058-034b | 23 | 230 | 9.2 | 5668.3 | 5788.1 |

The plans and load changed across runs. These are cost distributions.
In the last sample, readiness spent about 98% of its time on HTTP.
The harness invoked the same 10 HTTP and 3 environment checks for each
plan. The separate registry benchmark on 38 YAML files reduced the
median per parse from 618.40 ms to 72.95 ms using PyYAML's CSafeLoader.
All eight parsed snapshots agreed. The harness falls back to safe_load
without LibYAML and rereads the registry after execution.

## Control and next hypotheses

The pilot `nd058-036` verified two real upload scenarios in 11.83 s
including three file formats. In `nd058-037` a synthetic replacement in
the DOM left the uploaded file and both catalogs untouched. The new image
had the right size and a different colour. Eleven assertions passed,
including visibility. Only `menu-admin.ru.core-046.webp_pixels` failed.
Full replay and control commands are recorded with the local suite.

1. Compare complete dev and built replays including build and server
   startup after the shared 404 has been classified. Require matching
   assertion IDs, sources and outcomes, no unprepared plans and the
   same image, layout, stale-display and lost-write controls.
2. Measure request setup and target response latency separately before
   changing the transport. Retain every fresh check, redirect restrictions,
   timeouts, response limits and the failure of a dependency on the last
   plan. Reject cached successes and reruns that conceal a failed call.
3. Compare visible, already rendered controls across the Playwright
   adapter and full Actions layer on the same DOM. Include a late-changing
   text case and an ambiguous locator so a faster sample cannot come
   from weakened waiting or matching.
