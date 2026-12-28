# 0040. Connect a browser write to a fresh read

Engineering candidate, 2026-12-16. [UI proof](0039-ui-proof.md) and
[the persistence checks](../../../bench/persistence_proof.py).

## Context

A test can compare two identical dictionaries after a real UI check.
A nearby GET can also be a decoy while the test returns an earlier answer.
Both patterns left an approved save scenario green in the audit. Long
scenarios also paid the cost of copying every assertion into every step.

## Options compared

Counting HTTP events misses substitutions. Requiring a separate fault run
for each variant can detect weak assertions but adds replay time. Keeping
full request and response objects in the ledger would expose additional
data and still leave a gap between reading and returning a value.

## Decision

An optional reviewed PlanSpec extension binds a required API assertion
to a required UI result, its last click, a mutation method and two exact
path templates with the same parameter set. Validate the rule before
execution. Resolve parameters inside the attempt. Check the original
browser request inside the click window and require successful completion
before observing state. A pending response may finish within a separate
budget bounded by the configured observation deadline. The save helper
already waits for completion and receives no second wait.

The recorded click must be a single strict action. Check the opening
and closing flags, the integer child count and the actual sequence of
step boundaries. A matching fresh response cannot compensate for a
weakened or composite action. Keep the visible observation and report
the broken link as unverified persistence.

During each poll, require the original response returned by the fresh
client read. Compare it with the in-memory snapshot before evaluation.
Retain first and last polls, event references, and a digest over selected
masked fields for each retained read. An initial transport failure or different
response is compatible with a later successful GET for the same URL. Earlier
ledgers lack the initial digest and support only structural checks on that
first poll. Use proof and event IDs to check order and provenance
again when reading the ledger. CI compares the declared rule with an
independently reviewed plan. Keep assertion inventories at attempt
boundaries with identity and actual evidence on each individual event.

## Consequences

Existing plans need an explicit rule to acquire these checks. Direct
consumers of intermediate events should join to the attempt by proof ID.
Exact path matching excludes queries, arbitrary projections, IDs learned
from the write and delayed dispatch. A test author able to tamper with
the interpreter or evidence can bypass these checks. An always-true
predicate or a pre-existing message still needs independent review and
negative controls. A matching request during a click alone cannot prove
causation.

## Tripwire

Revisit on any accepted substitution, loss of a required observation,
repeated action, or rejection of an intact supported chain. Investigate
median overhead above 3% on the four-worker mixed save fixture. Preserve
the full negative observation window and separate execution from proof.
