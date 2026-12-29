# ND-LAB-91 · Integrated 0.2.0 regression

Follow-up to [ND-LAB-90](../../2026-12-28/ND-LAB-90/candidate.md).
The development cutoff remains S8-530. Selected corrections were checked
against the integrated candidate. Work after that cutoff is otherwise
outside this comparison. All run evidence here is local and synthetic.

## What failed at e67d537

Windows, Python 3.13.11, pytest 9.1.1 and Playwright 1.62.0.
The unfiltered run of `e67d53792edbcab4ea47805c88e9ad5e6b0f0cac`
took 2850.53 s. Of 9114 collected cases, 8830 passed, 74 failed,
206 had setup errors and four were skipped. See `full-rc2.log` and
`tmp/full-rc2` under `outputs/nd-lab90`. Two causes amplified the error count.

- 40 setup errors came from the collection and issued-row DELETE fixtures.
  Chromium reported 204 with zero bytes and rejected the body read. The
  six packs in `row-proof0/cases/runs/fresh-cases` contained a
  `response_body_error` omission. Skip reading only that explicitly
  empty DELETE response. Keep status, request, the original visible
  action and independent fresh GET. A nonempty or unavailable body
  still cannot certify deletion.
- 166 setup errors came from the shared synthetic timing writer. Its API
  events lacked the node ID present at attempt start. Bind the node at
  the writer, exactly as in pytest. An API request missing that field
  must still prevent a speed comparison.

## Changes and counterexamples

- Select S8-531/532 timing changes through `32e863a`. A missing successful
  click timer on both sides previously gave −50% on synthetic 1000/500 ms
  input. Both sides now report `unconfirmed_engine_timings` and withhold
  the percentage. Require upload timers as well. A picker clear differs
  from selection. Integer 0 and 1 cannot impersonate boolean flags.
- Apply the run alias check from `231ec83`. A conflicting `run` and
  `run_id` in an otherwise valid worker journal changed from passed to
  incomplete. Protect the fingerprint before constructing the persistent
  key so late credentials reach both key components.
- Apply the outcome binding and deadline fixes from `e40f339` through
  `5643f19`, the poll pause helper from `c021bbc` and flag parsing from
  `b4dc7ea`. In the fallback scan the original synthetic case reported
  saved after a target or page substitution. Those cases now fail and the
  unchanged case still reports saved. Budget expiry after the first read
  prevents the next two reads. Keep conflicts even on an interrupted
  confirmation. The nested-frame trace requires both real scan results
  and zero DOM changes.
- A failed worker collection can clear the item list and return normally
  from the hook. Report an aborted collection before inventory comparison.
  Verify the invalid worker prevents any test setup.
- Reconcile fixture assumptions across the branches. Distinguish shared
  captures from independent packs, explicit empty accessible names from
  unrestricted button names, and worker startup from test contexts.
  Check HTML assurance labels without leading whitespace. Control the
  timestamp on synthetic damage for two independent reads. Bind both
  receipts for transient faults and separately reject a changed read.
  An incomplete xdist projection cannot prove whole-run coverage.
- Select the setup-read variant by ID regardless of worker completion
  order. Corrupt only its setup GET, leaving the other variant's fresh
  read intact. For a real picker clear plus API write require rejection
  of the write in `a.2`. A separate damaged copy must independently reject
  repeated selection. A nested action during an assertion invalidates
  assurance before comparison. The field deadline test delays a genuine
  matching response including the diagnostic sample.

## Focused regression

See [commands](commands.md). Counts overlap across runs.

| Local log | Passed | Failed | Setup errors | Seconds |
| --- | ---: | ---: | ---: | ---: |
| `rc3-focus.log` | 1796 | 1 | 40 | 397.51 |
| `rc3-row.log` | 108 | 0 | 0 | 16.30 |
| `rc3-late.log` | 310 | 0 | 0 | 66.20 |

The focused run recovered the DELETE exchanges and the reads. The
remaining setup failures were a second, independent problem. Both synthetic
benchmarks named their oracle `pass`. The sanitizer correctly masked
`expected` and `actual`, leaving no matching oracle for `a.stored`.
Name the synthetic oracle `grant`. Keep a test that applies the real
sanitizer to `pass` and requires unverified assurance. See
`tmp/rc3-row/row-proof0/cases` and `tmp/rc3-row/issued0/valid`.
The former requires seven attempts with a mixture of verified,
unverified, violated and inconclusive results. The latter requires two
verified attempts, two clicks and three independent list reads per attempt.

The last failure was `test_client_write_stays_with_active_save[transfer]`.
A test-client POST carried all coordinates of a closed attempt but
arrived on the same worker during a later save. Review raised the
orphan-write error yet missed the broken isolation of `a.stored`.
Retain that error and pass only the position into the active persistence
review. Preserve both original identities. Require the second diagnostic
after the click and before the fresh read, and exclude it before the click
and after both checks. Cover live serial and xdist replays, interrupted
workers, retry gaps and a write transferred to the wrong worker.

Changes are recorded in `687cf48`, `51b23fd`, `a130a8a` and `1e4e6aa`.
Ruff (633 files), mypy (165 files) and the offline lock check passed.

## Clean candidate

Candidate SHA `1e4e6aaef246ec2af17076ed9e42b02ec5cc5bd9`.
The follow-up receipt commit contains documentation only. Bind package
checks to the SHA above. A new release SHA needs its own receipts.

- `collection-rc3.log` listed 9530 tests. `full-rc3.log` and `full-rc3.xml`
  recorded 9526 passed and four skipped in 2672.94 s. Windows denied
  creation of a file and directory symlink (1314). Two process-tree
  tests depend on PID reuse or POSIX. Four pytest warnings flag synthetic
  parameter names `token`, `token`, `secret` and `sid` in test IDs.
  No filters, retries or new skips. `rc3-examples.log` recorded five
  passes and the opt-in pack demonstration skipped in 12.25 s.
- In `tmp/full-rc3/row-proof0/cases/result.json` the reference and stable
  controls verified. Manual, stateful and clipped controls remained
  unverified. Lost was violated and offline inconclusive. The intentional
  quality exit was 10. Both `issued0/valid` variants and all four
  `proof0/valid` variants ended verified with quality exit zero.
- `rc3/dist/reproducible-build.json` matched two clean builds byte for
  byte. Wheel SHA-256
  `d2a665e6e09fcea473c95a9d9d73375eaa31de554cebdb1b483231669091f456`.
  Sdist SHA-256
  `7f0fa863775b7ea52dc7774b8967801c79ac9dbc2223d9c80e2a472a44ea538b`.
- `rc3/smoke.json` passed on the installed wheel, pytest 9.0.3,
  Playwright 1.66.1, Chromium 161.0.8219.4. Checked 204 package files and
  29 schemas. `rc3/rebuild.json` matched all 209 normative files from
  the sdist. Repacking the wheel produced a different archive hash.

## Full cycle on AC power

The [commands](commands.md) use the ND-LAB-90 harness from `f53c4a2`
with the same source and plan on both sides of each pair except for the
framework itself. Baseline `v0.1.0` at
`0ea0481200e64ef6e26387b329310907e015890d`. Same Windows host,
development dependencies, chromium-headless-shell, xdist 3.8.0, four
reused browser workers, fresh contexts, loopback and no click observer.
Each wall time in ms covers a fresh child process, integrity checks, pytest
and verification for 16 saves. The first arm alternates within each series.
After the first six pairs gave mixed results, repeat another six and keep all
observations. The second series is exploratory.

| Series and pair | v0.1.0 | 1e4e6aa | Time saved |
| --- | ---: | ---: | ---: |
| rc3 0 | 10343.1 | 10625.2 | −2.73% |
| rc3 1 | 9177.4 | 9170.1 | 0.08% |
| rc3 2 | 10059.3 | 9494.3 | 5.62% |
| rc3 3 | 10359.5 | 9996.3 | 3.51% |
| rc3 4 | 9751.8 | 10202.8 | −4.63% |
| rc3 5 | 9845.3 | 11122.2 | −12.97% |
| rc3b 0 | 10122.5 | 10241.1 | −1.17% |
| rc3b 1 | 9648.3 | 9028.5 | 6.42% |
| rc3b 2 | 9742.9 | 9806.9 | −0.66% |
| rc3b 3 | 9496.2 | 9065.7 | 4.53% |
| rc3b 4 | 9501.2 | 8832.4 | 7.04% |
| rc3b 5 | 9147.0 | 9520.2 | −4.08% |

**No consistent full-cycle improvement.** The candidate won 6/12 pairs.
Median paired saving was −1.32% and +1.94% by series, −0.29% combined.
Separate batch medians were 9747.33 and 9663.57 ms. The two statistics
can differ because separate medians discard pairing. The preliminary
5.86% and pre-integration 14.98% from ND-LAB-90 do not describe this
candidate. Do not promise faster runs in the release notes.

The following diagnostics use the median within each batch and then the
median across 12 batches. Workers overlap. Do not add these figures.

| Stage, ms | v0.1.0 | 1e4e6aa |
| --- | ---: | ---: |
| Browser worker startup | 1230.20 | 1056.95 |
| Test call | 225.75 | 220.07 |
| s1 navigation | 22.30 | 22.32 |
| s2 native Save | 102.80 | 82.80 |
| s3 wait for dialog to close | 53.62 | 75.88 |
| s4 visible Saved text | 18.88 | 16.07 |

A faster click can leave more work for the following wait. This series
cannot establish the cause. The highest candidate click was 147.4 ms.
The earlier 470 ms outlier remains unexplained. A future paired probe
should time the combined click through dialog closure and separate the
renderer from transport on that same attempt.

Both arms retained all 192 verified attempts. Each has s1–s4, one browser
POST (201), one fresh GET (200), `visible/a.visible` and `stored/a.stored`.
The 16 attempts per batch share workers. The last candidate run
`fresh-p5-check` is in `rc3b/versions/release/p5-check` with `ci.json`,
`result.json` and `runs/fresh-p5-check/run-gw*.jsonl`. See
`rc3-speed.json`, `rc3b-speed.json` and `combined91.log`. Run
[summary91.py](summary91.py) with the final command in
[commands.md](commands.md) to verify both series and recompute the table.

## Release boundary

This is a local engineering candidate. Keep the 0.1.0 decision intact.
For [stable core](../../../../release/README.md) the final clean SHA must
have the full 17-job hosted receipt, immutable distributions and signed
attestations. Verify those before preparing a candidate-bound decision
and obtaining owner acceptance. Keep all 24 requirements and eight gates
visible, including separate R1 gaps R13, R14, R17, R23, G4 and G7.
No workflow was dispatched. No publication, tag or push was made.
