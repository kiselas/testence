# Checking local benchmark pages

If navigation timings differ across machines or browser channels, check whether
Chromium receives the HTML that the local fixture served. From a development
checkout with the selected browser installed, run the [probe](../../../bench/loopback_integrity.py)
once per channel you intend to compare.

```sh
uv run python bench/loopback_integrity.py --channel chromium
uv run python bench/loopback_integrity.py --channel chromium-headless-shell
```

The default is `chromium`. To check the selected channel immediately before
a [session benchmark](../../../bench/session_scale.py), use a fresh output directory.

```sh
uv run python bench/session_scale.py --cases 12 --out outputs/checked-session --check-integrity
```

The optional check starts a separate headless browser before creating the
output directory or starting any pytest workers. Its time is outside the pytest
timer. It prints a JSON line on standard output. Without the flag the benchmark
runs as before.

| Exit from the probe | Status | Interpretation |
|---|---|---|
| 0 | `ok` | Both samples matched. With the flag the benchmark proceeds and can still fail. |
| 1 | `error` | The probe could not finish. Check the stage and browser installation. |
| 2 | `mismatch` | At least one check failed. Keep the report with the measurements. |

On a nonzero probe exit the flag stops the run and preserves that code.
No result directory is created. For each of two script-free documents
(3 and 1,000 buttons), `direct` and `browser` check separate GET responses
against the original bytes. `dom` checks the serialized page, button count
and absence of script elements. `requests` requires exactly two server hits
and one allowed browser navigation. The browser route blocks additional
requests. The report omits URLs, bodies and exception messages.

This samples local HTTP in fresh contexts with JavaScript and service workers
disabled. A mismatch can occur even when the expected buttons are present.
It cannot identify which component changed a response. An `ok` report
covers only those static documents. Keep the scenario's UI interactions,
visible results and independent state checks in the measured run.
