# ND-LAB-90 · Save cycle against 0.1.0 and first-frame delays

**29 December follow-up.** See [ND-LAB-91](../../2026-12-29/ND-LAB-91/README.md)
for the integrated regression, replacement build and 12 paired comparisons.
The latest candidate showed no consistent full-cycle speedup.

28 December 2026. Windows 11 10.0.26300, CPython 3.13.11, pytest 9.1.1,
xdist 3.8.0, Playwright 1.62.0, chromium-headless-shell, reused browser per
worker, fresh contexts, `-n4` and `TESTENCE_DEBUG_PORT=0`. See
[commands](commands.md). All inputs are synthetic on loopback. Local results
under `outputs/nd-lab90` are excluded from Git.

## Does the whole task get faster?

Compare `v0.1.0` (0ea0481200e64ef6e26387b329310907e015890d) with
`f53c4a2cfc8cf0bbfb6d7df67548615471ca74f4` before integration. Both use
the same bench from f53c4a2, separate archived source trees and the same
installed dependencies. Alternate first arm by pair. Each time includes
the child process, integrity checks, pytest and verification. No click
observer in either arm. A sample is one batch of 16 saves. The 96 cases
in each arm are correlated within batches.

| Pair | 0.1.0 ms | Lab ms | Time saved |
| --- | ---: | ---: | ---: |
| 0 | 10974.1 | 8281.7 | 24.53% |
| 1 | 10053.6 | 10147.2 | −0.93% |
| 2 | 9180.1 | 7776.1 | 15.29% |
| 3 | 9915.3 | 7916.1 | 20.16% |
| 4 | 9569.3 | 8166.0 | 14.66% |
| 5 | 9324.3 | 8625.2 | 7.50% |

Median batch 9742.3 → 8223.9 ms. Median paired saving 14.98%.
One pair slowed down. This is a local workload result. It cannot establish
a speed guarantee or the effect of merging S8 changes.

`compare90.py` checks identical plans, form receipts, test source and variant
IDs across the twelve processes. In `versions/release/p{0..5}-{base,check}`
see `external.json`, `result.json` and `runs/fresh-p5-check/run-gw*.jsonl`
for the final arm. All 192 attempts passed execution and assurance. Each
completed s1 goto, s2 native Save, s3 hidden dialog and s4 exact Saved,
with `visible/a.visible`, a linked POST 201, a fresh GET 200 and
`stored/a.stored`. The 60 ms fixture delay is identical across variants.

## Where did the slow click spend its time?

A separate A/A series on f53c4a2 used four cases from ND-LAB-89.
The observed arm joins the Python request to the Node call, CDP intervals,
animation frames and trusted input, then checks the hidden wait.
In `pairs/pilot/p0-check` step `gw1:22` took 382.8 ms. The RPC took
367.604 ms, including 366.782 ms in Node and 350.627 ms waiting on CDP.
The state check took 292.610 ms. The gap before the frame was 279.34 ms
while both timer streams advanced. The 0.823 ms outside Node includes
transport and scheduling. CDP elapsed time is not a CPU measurement.

In `pairs/sample/joined.json` the 24 unobserved clicks had median 103.3 ms
and max 398 ms. Observed median was 116.25 ms and max 276.7 ms.
Six of 24 observed state checks reached 100 ms. Their median frame gap
was 113.509 ms and median outside Node was 0.906 ms. All four workers'
intervals overlapped for at least 99.723 ms in pair 2 and 79.229 ms in
pair 3. In `pairs/later` none of eight reached 100 ms. The 470 ms outlier
did not recur. No change to native actionability or timeouts follows.

In the 16-save diagnostic series `pairs/trial` and `pairs/repeat` none
of 80 observed state checks reached 100 ms. In repeat the median click
RPC was 98.382 ms on the first case per worker (16) and 79.112 ms
afterwards (48). The observed arm cost 10.65% more in median paired
batch time. This is why the release comparison has no observer.

The initial pilot join could not import owners89. Correcting the audit
import path allowed reuse of the recorded data. The first offline tail
reader imported unrelated framework code during integration. It now
loads trace81 directly. To compare a later commit, prepare a new
directory with `against90.py DIRECTORY prepare FULL_SHA` and repeat
`against90.py DIRECTORY release 6` then `compare90.py DIRECTORY release 6`
under the same lock. Keep these receipts separate.
