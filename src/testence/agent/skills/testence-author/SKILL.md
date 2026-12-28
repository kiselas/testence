---
name: testence-author
description: Discover, implement, and prove deterministic Testence browser tests from a validated PlanSpec. Use when asked to generate coverage, turn approved claims into pytest code, validate selectors and oracles, or complete the plan-to-evidence authoring phase.
---

# Testence Author

Turn an approved PlanSpec into a deterministic, reviewable test and prove that it detects the claimed failure.

For visible UI exploration or external applications, read
[references/visual-discovery.md](references/visual-discovery.md) for observation,
state checks, timing and a portable handoff.
For automated screenshot regression or an isolated client simulation, also read
[references/visual-regression.md](references/visual-regression.md).
Before running cases in parallel against one shared target, or marking one
`testence_parallel`, read [references/parallel-safety.md](references/parallel-safety.md).

## Workflow

1. Locate the PlanSpec and run `testence plan validate <path> --json`. Do not author against an invalid plan.
2. Run `testence plan prepare <path> --project <root> --json` before opening a browser; add `--profile <name>` only for a profile the project's `testence.json` declares under `profiles`. Work only on scenarios reported `ready`; report each `blocked` reason instead of inventing a fixture, oracle, or skip. When the project defines a fix recipe and the approved scope permits it, use `--apply-fixes`, inspect the second report, and continue only for scenarios that became ready.
3. Build a small claim-to-proof map: action, UI observation, independent oracle, expected value and where it comes from, seed, cleanup, and expected failure signal. Stop on a scenario whose expected outcome needs a guess (see the authoring rules).
4. Confirm the target, account/profile, mutation boundary, seed isolation, and allowed browser actions. Do not touch production or shared data without explicit authority. A test runs in parallel on a shared target only after its class is proven (references/parallel-safety.md); until then it runs serially.
5. Inspect source, API schemas, and project adapters. Use controlled browser discovery only against the approved target.
6. Prefer role plus accessible name, then label/placeholder, stable test ID, and only then CSS. Keep application-specific targets in project code.
7. Write ordinary pytest plus Testence actions. Bind the exact plan path and claim IDs with `@pytest.mark.testence` as shown in [references/proof-gates.md](references/proof-gates.md).
   A stub from `testence plan skeleton` already carries the binding, intents and a bound check per expected result; replace each `TODO(...)` with a Target from `testence explore` or the MCP snapshot, and take seed and cleanup from `testence seed scaffold --openapi <spec>` (marked names, dependents-first deletion, absence proven by 404). Iterate on one case with `testence watch --warm -w <tests> -- pytest <file>::<test>`; after a run, `testence inventory <run dir>` adds its Targets, API calls, texts and traps to `docs/inventory/`, which the next case reads before exploring again.
8. Prove every claim on the healthy target, exercise a seeded defect or negative control, verify failure for the intended reason, restore the target, and rerun green from a clean seed. Record the control: declare it under `controls` in `testence.json`, apply it in the test when `testence_control` names it, run `testence run --control <name>`, and read each targeted claim's outcome in `testence inspect`.
9. Report changed files, exact commands, claim coverage, evidence/run paths, readiness and run timings, remaining ambiguity, and any proof gate that could not be completed.

## Authoring rules

- For a UI case follow the UI checklist in [proof gates](references/proof-gates.md).
  Exercise the requested action through the browser and bind its visible result.
  Keep backend reads separate. Preserve the reviewed plan and its CI gate.
- For several cases on one screen, `testence plan batch PLAN --group GROUP --json`
  checks addresses once. Resolve blocked rows before writing their interactions.
  Match the reviewed methods, order and targets. For repeated controls specify
  an explicit container such as `"within":{"role":"main"}` in the group action.
  Verify later-screen addresses live when reached. A unique match alone cannot
  approve a different action.
  Always give each case its own seed, replay, assertions and cleanup.
- Generated code is a hypothesis until it has run live.
- Take every expected value from the PlanSpec assertion's `expected` or from data the
  test itself created through its seed. What discovery shows (`testence_snapshot`,
  `explore`, a first run, `testence oracle suggest`) chooses targets, endpoints and
  field names; it never supplies the value an assertion compares against. An
  expectation copied from the current UI or API restates today's behaviour, defects
  included, and cannot fail for the claim.
- Do not author a scenario whose expected outcome you would have to guess: no number,
  unit, boundary, order or exact text, or words such as "some", "usually", "a while",
  "quickly" or "correctly". Report it as an open question with the readings you see
  and continue only after a person updates the PlanSpec. Do not encode your guess in
  the test or in the plan.
- Never replace an independent oracle with only rendered UI or an HTTP acknowledgement.
- Avoid arbitrary sleeps, broad text matches, unbounded retries, and silent locator fallback.
  For a known readiness condition use `ex.wait_for(target, state="enabled")` or
  `state="text", text=expected`. On polling pages pass `settle=false` to MCP
  snapshot/click and follow with `testence_wait`. For push updates mark before
  one action (`testence_ws_mark` → action → `testence_wait_ws`). In pytest wrap
  that action in `with ex.expect_ws(path="/events", fields={"id": seed_id}):`.
  Correlate by a unique seed or revision. Keep bound checks and independent
  oracles. A timeout is a failure, never a reason to repeat the action.
  When counters, placeholders and rows can change independently, check one
  DOM sample with `ex.wait_for_view([{"testid":"total","text":"2"},
  {"css":"tbody tr.skeleton","count":0},{"css":"tbody td:first-child","texts":["A","B"]}])`
  or pass the same `checks` to `testence_wait_view`. Use a seeded result and
  an explicit app readiness marker if handler attachment is delayed.
  Read `summary.profile` after `testence_run`, `profile` after `testence_inspect`,
  or `testence timing RUN --top 5`. Compare measured step self time and operation
  groups separately. A `wait_sites` line only suggests a possible pause. Check
  the branch, preserve deliberate negative windows and verify the same claims
  and failure reasons after replacing a wait.
- Do not modify product code merely to make the generated test pass.
- `ex` is logged in with the project's configured `auth`. A test of the login page
  itself or of public pages opts out with `@pytest.mark.testence(anonymous=True)`.
  When an oracle is `inconclusive` on HTTP 401 against a SPA, the token lives in
  browser storage: configure `api_auth_from_storage` instead of weakening the check.
  Prove a deletion with `ExpectedState.absent(...)`, not with a predicate on `[]`.
  A claim about permissions or about what another user sees needs a second session:
  declare the roles under `users` and use `testence_actor("viewer")` (`.api`, `.ex`)
  instead of logging in by hand.
  Keep a payload, a log excerpt or a picture with the evidence via `ex.attach(name,
  data)`; do not write files next to the run.
  `ex.route(pattern, status=..., json=...)` answers requests from the test; use it for how
  the UI handles an error or an empty list, never for persistence (mocked responses are
  refused as proof).
  For a tab that must miss live updates from another client, install
  `gate = ex.ws_gate("**/socket.io/**")` before `goto`, then `gate.go_offline()` /
  `gate.go_online()`; do not hand-write `route_web_socket` in `ex.native`. The stale UI
  is the claim under test; prove the server state with an independent oracle.
  When the `testence` MCP server is connected, explore with `testence_snapshot`
  (each element comes with a uniqueness-checked `Target`) and try steps with
  `testence_click`/`testence_fill` before writing them; run and read with
  `testence_debug` for one guarded case and immediate failure ARIA, then
  `testence_run`/`testence_inspect` for acceptance. `testence_status` locates the package.
  Prove a save with `save_and_verify_state(ex, SAVE, name=..., request=RequestExpectation(
  path, "POST"), read=lambda created: ..., expected=lambda created:
  ExpectedState.fields(..., entity_id=created["id"]))` (from `testence.oracle`): it clicks
  once, binds the mutation's response and proves the entity that save created, naming
  each differing field. `ex.verify_state` proves a state, not which action caused it: a
  read of a row that already matched is `verified` without any save, so use it only when
  the checked fields cannot hold before the action. `ex.verify` compares two views taken once.
  Run the test once and use `testence oracle suggest <run dir> --json` to find
  candidate reads for the relevant variant and attempt. Check warnings. Confirm
  legacy hints without mocks. Even a strong traffic match only identifies a route.
  Complete `save_and_verify_state` for a save returning nonempty JSON with a fresh
  read and expectations from the seed or plan. For DELETE 204 on a seeded item,
  use `delete_and_verify_absence` only if the contract removes the item and GET
  reads it at that path. For a retained row in a parent JSON array, use
  `delete_and_verify_collection_update` with the seeded ID and distinct before
  and after states. Confirm the route and semantics for `review_collection`.
  A missing list entry cannot prove absence. Preserve related permission checks.
  A `manual` hint requires choosing the state transition and independent read.
  Assert the visible result of the same click separately.
- Prefer the DSL. Check state with its exact checks — `expect_text`, `expect_value`,
  `expect_count`, `expect_visible`/`expect_hidden`, `expect_enabled`/`expect_disabled`,
  `expect_checked`, `expect_attribute`, `expect_url`, `expect_settled` (before measuring
  anything that animates in) — and act with `click`, `fill`,
  `press`, `check`/`uncheck`, `hover`, `drag(source, destination)` and
  `select(..., label=...)`, and beyond them `double_click`, `right_click`,
  `click(..., modifiers=[...])`, `drag_by` (a panel edge, a column border),
  `drag(..., html5=True, handle=...)`, `type` (an editor, a masked field), `set_viewport`,
  `reload`, `set_storage` and `new_page` (a second client of the same login). Read what
  the page shows with the readers — `text`, `texts`, `count`, `is_visible`, `attribute`,
  `box(..., settled=True)`, `boxes`, `url`, `storage_item`, `read_js` — and assert on
  the value in the test: they are strict like a click, keep the page shareable under
  `page_reuse: module` and never put the value in the ledger. Group independent
  facts of one screen in `with ex.soft(...)`; drive timers with `ex.clock` instead of
  sleeping (`run_for` for a timer that schedules the next one, such as a countdown);
  reach app-opened tabs with `ex.switch_page(url_contains=...)`. A failed step says
  what its target matched — no element and the accessibility-tree entries with that
  name, several elements, or the one element's text; read it before changing the
  target or the expectation. When it cannot express
  an interaction (canvas, a custom drag widget), use
  `with ex.native("<what the code does>") as page:` with raw Playwright inside, keep the
  block minimal and assert through the DSL afterwards.
- Keep accepted replay free of an LLM; discovery is authoring-time only.

## Completion gate

The phase is complete only when the exact code passes from a clean seed, fails on the intended negative control for the expected claim, passes again after restoration, and preserves every claim binding in the resulting ledger or evidence pack. If a negative control is unavailable, label the test as generated but not fully proven.
