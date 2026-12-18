# Release evidence

## Stable core from 0.1.0

The `stable-core` profile covers isolated pytest replay on Playwright Chromium,
local evidence, reviewed UI checks and CI assurance. The published support
boundary is in [SUPPORT.md](../SUPPORT.md). Allure and TestOps integrations
are experimental. No specific speed, flake rate or user adoption is guaranteed.

Keep all 24 requirements and eight gates in the decision. Record missing
evidence for R13, R14, R17, R23, G4 and G7. These six checks remain mandatory
for the separate full R1 profile. A stable core requires all other checks,
an exact final version and tag, a clean SHA, no exemptions, the candidate's
`core_ci` receipt covering CORE-01 and the required checks, and explicit
owner acceptance for that scope. An alpha decision cannot publish a final tag.

The hosted receipt must cover all 17 CI jobs including dependency floors,
installed wheels and visual simulations. Verify the reproducible build,
attestations and both distributions before recording the owner decision.
Use the protected publishing workflow, then verify both public distribution
hashes and an installation in a clean environment. Never overwrite a release.

## Historical candidates

The [13 September engineering audit](../docs/audits/2026-09-13/README.md) records
the consolidated source candidate, checks and remaining release acceptance work.

`rc-manifest.json` and `rc-manifest-v2.json` retain historical, **no-go**
development snapshots. Their `outputs/` paths point into retained local evidence
bundles, which are intentionally excluded from source control. They are not the
manifest for the current branch HEAD.

On a fresh checkout their structure can be inspected with
`testence release validate release/rc-manifest-v2.json --structure-only --json`
(expected exit 3: no-go). Full verification requires the original bundle and
must never substitute `--structure-only` for artifact verification.

`publish.yml` reads the decision of the release it publishes from
`release/manifest-<tag>.json` and its receipts from `release/evidence/<tag>/`, so each
release keeps its own record and earlier ones stay verifiable.

Current candidates are built by CI from a clean SHA. Download the immutable
candidate-distributions artifact and all required acceptance evidence before
assembling a new candidate-bound manifest. A green private CI run may lack signed
GitHub attestations: private repositories require Enterprise Cloud for that feature.
Set `PRIVATE_ATTESTATIONS_ENABLED=true` only when that entitlement is available.
Unsigned provenance is labelled as such and does not count as signed release evidence.
