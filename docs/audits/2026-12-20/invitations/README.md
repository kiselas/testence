# S8-118 · URL fragments in evidence

Base `0ff2912`, branch `codex/outcome-scopes`. Windows 11 build 26300,
Python 3.13.11, pytest 9.1.1, Playwright 1.62.0. No external traffic,
app invitations or customer data were used in the framework controls.

## Problem and boundary

An invitation link uses a fragment field. In the baseline
`url_params=["ticket"]` removed a value after `?ticket=` and `&ticket=`
but missed the same field directly after `#`. A project setting for
ordinary keys could cover a literal assignment, leaving the URL-only
case unresolved. An unrelated parameter could consume a second URL.

The redactor now scans parameter names first and only consumes a value
when the name needs masking. A matched sensitive value still extends
over a literal question mark or semicolon. URL-specific names include
`invite`. One round of percent decoding is applied to names for matching.
The original spelling is kept and replacement happens in the original
string. Ordinary fields such as `{"invite":"sent"}` remain useful.

Tests check repeated application, ordinary anchors, an empty value, a
nested URL, encoded names, multiple fields and the exact boundary of
a protected value. An old ledger containing a synthetic marker must
render and export to HTML, Allure and CTRF without that marker. Each
output must retain a non-sensitive neighbour. The original ledger must
remain unchanged. This control covers parameter-shaped fragments.
Unlabelled values, pixels, trace archives and arbitrary encodings need
separate protection.

## Reproduction

Run from the Testence worktree in PowerShell. Use fresh temporary
directories on repeat. The first run used the new tests on the old
implementation, then the same cases after the patch.

```powershell
$z='D:/Projects/testence-s873/outputs/s8118-field-20261220'
New-Item -ItemType Directory -Force "$z/tmp" | Out-Null
$env:TESTENCE_DEBUG_PORT='0'
$env:TEMP="$z/tmp"
$env:TMP=$env:TEMP
uv run --no-sync pytest -q tests/test_redaction_policy.py tests/test_evidence_leaks.py --basetemp="$z/pytest-before" --tb=short > "$z/before.log"
uv run --no-sync pytest -q tests/test_redaction_policy.py tests/test_evidence_leaks.py --basetemp="$z/pytest-after" --tb=short > "$z/after.log"
uv run --no-sync ruff format --check src tests bench scripts examples
uv run --no-sync ruff check src tests bench scripts examples
uv run --no-sync mypy src scripts
uv run --no-sync pytest -q --basetemp="$z/pytest-full" *> "$z/full.log"
uv run --no-sync pytest examples -q --testence-headless --basetemp="$z/pytest-examples" *> "$z/examples.log"
```

Ten failures and 45 passes in 6.17 s before the change. All 55 passed
in 5.32 s afterwards. Formatting and lint passed across 409 files.
Mypy passed across 135 files. A loop variable was renamed after Ruff
reported shadowing the imported dataclass field helper.

## CPU sample

One discarded warm-up and eight alternating pairs in one process on
a shared host. Each sample covers 10,000 calls. The old module is read
from the repository into the ignored result directory. Use a separate
directory for each repetition.

```powershell
git show 0ff2912:src/testence/evidence/sanitize.py > "$z/baseline.py"
@'
import runpy, statistics, sys, time
from testence.evidence.sanitize import sanitize_text
before=runpy.run_path(sys.argv[1])["sanitize_text"]
common=["click role='button' name='Save'","expect_text","https://example.invalid/venue/42","plain message","row 123","click","passed","selected","https://example.invalid/venue?id=28&lang=ru","test_cart.py::test_discounted_total"]
links=["https://example.invalid/venue?id=28&lang=ru","/join#invite=probe&view=1","?page=2#ticket=probe","/route?code=probe&tab=1"]
for label,values in [("common",common),("links",links)]:
 fn=[before,sanitize_text]
 if label=="common":assert list(map(fn[0],values))==list(map(fn[1],values))
 times=[[],[]]
 for i in range(9):
  for j in (i%2,1-i%2):
   start=time.perf_counter_ns()
   for v in values*(10000//len(values)): fn[j](v)
   if i: times[j].append(round((time.perf_counter_ns()-start)/1e6,2))
 print(label,times,list(map(statistics.median,times)))
'@ |uv run --no-sync python - "$z/baseline.py" |Tee-Object -FilePath "$z/redaction-bench.txt"; Get-Date -Format o
```

| Input | Baseline median | Candidate median |
|---|---:|---:|
| Common strings, identical output | 81.08 ms | 72.41 ms |
| URL-heavy mix with new masking | 217.56 ms | 226.94 ms |

The common path skips parameter scanning on strings without an equals
sign. The second mix does more masking and its outputs differ. The
additional median cost was 9.38 ms per 10,000 URL-heavy calls. This
sample gives no estimate of suite wall time. Raw samples are local
in `$z/redaction-bench.txt`.

## Regression and field controls

Full pytest completed with 2,345 passes, four skips and one warning
in 1,075.75 s. The existing escaped-ID control in
`tests/test_secret_outside_values.py` triggers the warning. The separate
headless example process passed five cases and skipped one in 10.43 s.

The isolated NextDish probe at `308f5e88` runs five intentional
failures. With the candidate framework the marker in the URL fragment
disappeared from `aria.txt` even in the open mode. A standalone
console error still contained it in open, mask and keys. Registration
before display plus pixel masking was necessary to cover both surfaces.
For the baseline see `.local/invitation-7pk_dc1k/`, for the new run
`.local/invitation-dvd2y8xx/` (20.88 s). Each case produced one checked
image with an unaffected colour control. The synthetic tile stands in
for a QR code.

A second probe delayed a local POST response until the page was
waiting. A CDP session paused the original response so the writer
could register the marker before the browser received it. A rejected
registration and a malformed response both blocked delivery. They
produced deliberate failures after confirming the blank field. A
third case verified successful delivery and an auxiliary guest browser.
The local guard refused screenshots, body recording, traces and video.
It did not send a substitute request.

An early attempt (`.local/issue-yr7emm0c`) correctly rejected an external
request observed from a second tab of the manager browser. A minimal
loopback HTML page reproduced this in the CDP browser. Chromium
reported a request to a Kaspersky domain with a base64-encoded copy of
the test page address, including a synthetic fragment. The loopback
HTTP server saw no fragment. This is a browser observation. It does
not establish physical egress or identify a defect in the application.
No system security settings were modified.

The final guest control uses the same independent headless Chromium
launch and loopback allowlist as the guest workflow. An external
request still fails the check. The observer distinguishes an analytics
initializer before and after fragment removal even when both result
in the same final URL. The new scan includes synthetic HttpOnly cookie
values and embedded base64 forms. It found no markers in 43 files,
98 with HTML, Allure and CTRF exports (`.local/issue-uy00dtw5`,
12.62 s). The six local control files containing the reference
markers are intentionally excluded. The scan covers known spellings
and the configured channels only.

Run from `tests_e2e/testence` in the NextDish worktree with a local
editable Testence installation. Both commands create fresh ignored
directories. Use only artificial probes.

```powershell
$tv="D:/Projects/testence-s873/.venv/Scripts/python.exe"
uv run --no-project --python $tv python -m stand.probe_invitation
uv run --no-project --python $tv python -m stand.probe_issue
```
