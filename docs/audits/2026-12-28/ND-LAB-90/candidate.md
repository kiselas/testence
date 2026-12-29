# Testence 0.2.0 · local release preparation

**29 December follow-up.** See [ND-LAB-91](../../2026-12-29/ND-LAB-91/README.md)
for the integrated regression, replacement build and 12 paired comparisons.
The latest candidate showed no consistent full-cycle speedup.

28 December 2026. **Hold publication.** This is an engineering candidate
under the [stable-core rules](../../../../release/README.md).
There is no hosted receipt, signed provenance, candidate-bound decision,
owner approval or release tag. The historical 0.1.0 decision remains intact.

## Scope

- Merge `0f43ad711799c233d7ba19a2fcf4fdadc86f48c5` combines lab
  `f53c4a2cfc8cf0bbfb6d7df67548615471ca74f4` with S8-530
  `98a70a6998c136f8dda43504aa9feb7f917fa458`. Both include the earlier
  framework work. S8-531 and S8-532 arrived after this cutoff and remain
  separate. Review those timing-report changes before the final freeze.
- 35 conflicting files across engine, DSL, evidence, UI policy, persistence,
  readiness, pytest, tests and bilingual docs. No test names were lost from
  either parent in the conflicting test modules. Use `git diff --stat
  98a70a6 0f43ad7 -- src tests` and the same comparison from `f53c4a2`.
- `98935e7c5ffbdc9ace92f8375d7ebd61dc7e844f` is the clean local build.
  Version 0.2.0 reflects new DSL methods and stricter proof rules. Package,
  support, server and agent manifests and lock agree. See the
  [changes](../../../en/CHANGELOG.md) and [migration](../../../ru/upgrading.md).
- `7062640f39f0e876afaf1501dba79d283b1dfeb9` changes only
  `tests/test_ui_attempt_writes.py` after the build. Release checks must
  be bound to the exact final commit, including any later fixes.

## What was measured

[Protocol and pre-merge data](README.md) · [commands](candidate-commands.md).
Same Windows environment and dependency set for both source arms. Time in ms
for the whole batch, four workers, alternating order, no timing observer.
Source was extracted from Git. The installation check below used the wheel.

| Pair | v0.1.0 | 98935e7 | Saving |
| --- | ---: | ---: | ---: |
| 0 | 9705.2 | 9136.4 | 5.86% |
| 1 | 9565.1 | 8640.5 | 9.67% |
| 2 | 8848.8 | 8841.2 | 0.09% |

Median batch 9565.1 → 8841.2 ms. Median paired saving 5.86%. All 48 attempts
per arm retained the four steps, native Save, visible/a.visible and
stored/a.stored, one POST and one fresh GET per case. Last run
`fresh-p2-check` passed execution and assurance. Receipts under
`outputs/nd-lab90/rc1/versions/release/p2-check` include `ci.json`,
`result.json` and `runs/fresh-p2-check/run-gw*.jsonl`. Three pairs on
battery are preliminary. One changed by less than 8 ms. The earlier
14.98% belongs to the lab only. Repeat on AC power before making a wider
claim. The rare 470 ms outlier remains unexplained.

## Local checks and failures

Logs relative to `outputs/nd-lab90`. Series overlap and ran at different
stages of integration. Never sum them as unique tests on the candidate.

- `fast01.log` through `fast04.log`. Failures 5 → 1 → 2 in a larger set
  → 0. Give synthetic reads the attempt's identity, reject missing child
  counts even after schema removal, observe the strict response decoder,
  require rejection of in-click API writes only on the offending worker.
  A run named foreign initially received an identical damaged run ID.
  The fixture now checks the mutation is real. Final 535 passed, 5
  browser cases outside this subset, one pytest parameter-ID warning.
- Ruff format and check passed. mypy passed on 165 source files.
  `uv lock --check --offline` passed. `rc-docs1.log` 53 passed including
  documentation, skills, corpus, manifest and packaging tests.
- `live1.log` failed twice on the old expectation that a misbound POST
  remained verified. Preserve the defect. Require **both** the assurance
  rejection and the reviewed UI error. `live2.log` 12 passed including
  serial and xdist, deletion of a recorded write and foreign ownership.
  The normal variant remained verified and the substitute remained passed
  in pytest and unverified in Testence.
- `rc-examples.log` 5 passed and one opt-in pack demonstration skipped.
  `more1.log` 202 passed covering readiness, loopback, scenario scopes,
  comparison and assurance.
- `rc1/dist/reproducible-build.json` matched two clean builds byte for byte.
  Wheel SHA-256 `3f65446ad64092af0148497dca77c6cd8b55c3bf74d554efd1e7868f97c5b671`.
  Sdist SHA-256 `584eff0e44f088145f46b665ba267fc388a7a0b5d46bb8ccf37a6d8fbc19c750`.
  `rc1/smoke.json` passed outside the checkout environment using the offline
  cache, pytest 9.0.3, Playwright 1.66.1, Chromium 161.0.8219.4. Verified
  204 package files and 29 schemas. Healthy and harmless demos verified.
  Intentional failure and negative control both violated as expected.
  `rc1/rebuild.json` passed for all 209 normative files from the sdist.
  The rebuilt ZIP digest differed, as distinct from the clean pair above.

## Remaining work

The battery estimate was shorter than the full suite. On AC power, run
[the complete regression](candidate-commands.md), inspect every skip and
failure and repeat affected live gates. The earlier lab-only full run cannot
stand in for this one. Select the clean final SHA, repeat the build there
and obtain all 17 required hosted results, package evidence, attestations
and explicit stable-core acceptance before publication. Keep the 24
requirements and eight gates visible, including the separate full R1 gaps.
No private runs or previous release receipts can replace these checks.
