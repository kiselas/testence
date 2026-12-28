# Checking local benchmark pages

If navigation timings differ across machines or browser channels, check whether
Chromium receives the HTML that the local fixture served. From a development
checkout with the selected browser installed, run the [probe](../../../bench/loopback_integrity.py)
once per channel you intend to compare.

```sh
uv run python bench/loopback_integrity.py --channel chromium
uv run python bench/loopback_integrity.py --channel chromium-headless-shell
```

The default is `chromium`. To check the selected channel before and during
a [session benchmark](../../../bench/session_scale.py), use a fresh output directory.

```sh
uv run python bench/session_scale.py --cases 12 --out outputs/checked-session --check-integrity
```

The flag enables two checks. The first starts a separate headless browser before creating the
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

## Each measured order

After a successful probe, the flag also enables a [pytest fixture](../../../bench/session_form.py)
in the generated project. It retains the response returned by the existing
Playwright `Page.goto`. After the order assertions and cleanup, before closing
the context, it checks for one direct main-frame GET of `/form` with status 200,
no redirect or service worker, and the expected final URL. It compares the
SHA-256 of the response body to that of the fixture without another GET.
This cost is inside pytest. The note records `form_integrity` and `form_check_us`
without attaching the body. The latter measures the check itself in microseconds.

The benchmark requires one successful note per order. A failure during the
run leaves the output directory for diagnosis without a successful `result.json`.
Compare runs with matching `form_checks` counts and the same options. The
check happens after page scripts have run. It cannot prevent execution or
establish the origin of a change.

## Save variants

The [Save benchmark](../../../bench/persistence_proof.py) accepts the same
flag. Use a fresh directory for each run.

```sh
uv run python bench/persistence_proof.py --group valid --channel chromium-headless-shell --check-integrity --out outputs/checked-save
```

After the static probe, the benchmark writes the expected SHA-256 for
each variant to `forms.json`. The fixture checks the URL and body of the
actual navigation response for `/form/<variant>`. The server requires
exactly one form GET per variant. Missing, duplicate or misattributed
checks block creation of `result.json`. Inspect `pytest.log` and the
`form_integrity` notes in the run ledger for the cause.

The `valid` group expects four verified saves. The `all` group includes
deliberate faults, so a successful benchmark self-check can report
pytest exit 1 and assurance exit 10. The `form_checks` count covers only
the input documents. See `results` for individual verdicts. Include the
separate browser launch for the static probe when comparing end-to-end times.
