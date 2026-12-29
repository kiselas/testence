# 0039. Bound UI evidence and a reviewed scenario inventory

Engineering candidate, 2026-12-14.

## Context

The author controls pytest code. A passing comparison can label itself UI or
the author can omit a difficult scenario. An API test remains legitimate in
its own scope. Reviewers need evidence tied to the requested user interaction.

## Options compared

- Counting browser imports or clicks misses a static heading after a token click.
- Requiring UI in every test would invalidate [API-only cases](0036-browserless-api-tests.md).
- Matching the observation to the DSL operation handles relabelling. A separate
  reviewed inventory also exposes removed scenarios and wrong targets.

## Decision

Bind each UI assertion to a single matching step and engine dispatch in its
attempt. Change the policy digest. Preserve the previous digest for non-UI
attempts. An optional [reviewed UI plan](../ui-quality.md) outside author
control pins the project, plan digest, scenarios, assertion inventory and
built-in engine. Plan extensions may pin the result method, target, exact
text and ordered click/fill addresses. Batch preparation uses the same rules.

2026-12-16. An optional `actions_after` assertion ID bounds those actions
between a prior successful UI step and this result in the same attempt.
This lets a reviewer require a second save while keeping plans where several
UI observations legitimately follow one action. The extension participates
in the approved plan digest. CI indexes completed action spans per attempt.

2026-12-23. An ordered `select` requires `by` set to `label` or `value`.
Recording the argument itself would copy private options into the step.
An intent alone can be written without invoking the engine. Require the
paired dispatch and a separate bound UI observation. Both action edges
must share the result's attempt and variant identity. A ledger with a
correct default value and a missing selection must fail plan review.

## Consequences

New UI proof requires fresh execution. An unbound action or a dictionary
comparison cannot establish it. Existing API-only runs remain usable. This
requires trusted runner code and event storage. A matching sequence cannot
establish causality, legitimate seed values or the absence of arbitrary code.
Keep independent storage checks and claim-specific negative controls.

## Tripwire

Revisit the contract if a substituted observation passes the negative corpus,
if a built-in engine lacks operation evidence, or before accepting untrusted
runner output. The last case requires a separately controlled observer.
