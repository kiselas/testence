# Agent workflow

This document defines the public Testence workflow. PlanSpec, pytest claim binding,
ledger/evidence-pack propagation, verdict validation and the portable skill pack are
implemented. CLI bootstrap, safe skill installation and managed verdict submission
are implemented too. Controlled discovery is performed by the host agent using the
packaged visual-discovery reference; a narrow MCP server ships ([MCP](mcp.md)); a managed discovery service remains future work.

## The transparent pipeline

```text
human intent / PR / risk
          │
          ▼
   PlanSpec (reviewable claims and scenarios)
          │
          ▼
   controlled UI discovery ──► deterministic Python test + ActionMap
          │                                  │
          └──────── discovery log            ▼
                                      Testence runner (no LLM)
                                              │
                                              ▼
                                  run.jsonl + evidence pack
                                              │
                                              ▼
                                      typed agent verdict
                                              │
                            ┌─────────────────┴────────────────┐
                            ▼                                  ▼
                     product failure                 maintenance proposal
                                                               │
                                                               ▼
                                                     review + targeted rerun
```

The rule is simple: every arrow crosses a file or a versioned protocol. The user can
stop after any phase, inspect its output and continue with another compatible agent.

## Actors and authority

The human defines the mission, acceptable risk and permission policy. The coding agent
coordinates the workflow. Testence owns deterministic execution and evidence integrity.
CI replays already accepted tests.

An agent may be autonomous inside an approved boundary, but it is never the source of
truth for whether a browser step ran or an oracle passed. The ledger is.

## End-to-end lifecycle

| Phase | Agent action | Durable artifact | Default gate |
|---|---|---|---|
| 0. Bootstrap | detects the project, validates the environment and loads the Testence workflow | project config, agent instructions, doctor result | user approves installation/config writes |
| 1. Plan | converts the feature or risk into explicit claims, scenarios, data and oracles | `specs/<feature>.md` PlanSpec | plan review for new coverage |
| 2. Prepare | checks auth, seed isolation, target safety and artifact policy | preflight result and seed references | destructive/shared-environment writes require approval |
| 3. Discover | explores a controlled browser to learn the real UI and validate candidate actions | bounded discovery log and fingerprints | navigation/actions inside approved target are automatic |
| 4. Compile | writes deterministic pytest/DSL code and project ActionMap changes | source diff with plan/claim IDs | source changes remain reviewable |
| 5. Prove | runs the new test live and verifies selectors, assertions and independent oracles | ledger, evidence and generation report | a test is not accepted only because code was generated |
| 6. Replay | runs accepted tests locally or in CI without an LLM | `run.jsonl`, summary and reports | governed by normal test permissions |
| 7. Judge | reads a bounded, redacted failure pack and classifies the result | `verdict.json` | read-only by default; uncertainty is allowed |
| 8. Propose | prepares a locator/assertion/test change when evidence indicates drift | explanation, patch and rerun scope | never applied silently |
| 9. Review | applies an accepted proposal and reruns the smallest proving scope | review decision and linked run | human or repository policy decides |
| 10. Learn | updates traceability, fingerprints and aggregate quality metrics | coverage/maintenance history | no opaque model-memory dependency |

## 1. Bootstrap

Install the bundled skills for one or more clients, then verify the exact packaged bytes:

```bash
testence agent install --project . --client codex --client claude --json
testence agent verify --project . --json
```

The installer never copies secrets into agent configuration. It updates files it
previously installed only when they are still unmodified, and reports local edits as
conflicts.

`testence agent install` writes the four skills under one root per client:

| Client | Skill root |
|---|---|
| `codex` | `.agents/skills/` |
| `opencode` | `.agents/skills/` |
| `claude` | `.claude/skills/` |

Codex and OpenCode share the directory, so asking for both writes each file once. Under
the root:

```text
testence-author/SKILL.md
testence-author/agents/openai.yaml
testence-author/references/parallel-safety.md
testence-author/references/proof-gates.md
testence-author/references/visual-discovery.md
testence-author/references/visual-regression.md
testence-plan/SKILL.md
testence-plan/agents/openai.yaml
testence-plan/references/planspec-v2.md
testence-repair/SKILL.md
testence-repair/agents/openai.yaml
testence-repair/references/repair-gates.md
testence-triage/SKILL.md
testence-triage/agents/openai.yaml
testence-triage/references/verdict-v2.md
```

`agents/openai.yaml` is Codex UI metadata; other clients ignore it. Besides the skills,
the command writes `.testence/agents.json`, the receipt with the pack digest and the
digest of every accepted file, and leaves `.testence/quality-operation.lock`, the lock
that Testence's project writers share. The `--json` receipt lists, per client, the files
it wrote, the ones already identical and the conflicts.

It writes nothing else. The rest of the bootstrap comes from other commands or from you:

- `testence init` writes `testence.json`, an onboarding plan and example tests;
- `testence doctor` checks Python, browser access, writable artifact paths, profile
  selection and sensitive-data settings;
- the MCP server is registered in the client's own configuration ([MCP](mcp.md));
- no `AGENTS.md` or `CLAUDE.md` line is written. The skill descriptions tell a client
  when to load them; add a repository instruction yourself if you want one.

## 2. Plan before browsing

A PlanSpec is human-readable Markdown with machine-readable identifiers. It records:

- the feature, user and business risk;
- testable claims and their priority;
- preconditions and deterministic seed data;
- positive, negative and permission paths;
- the intended UI observation;
- an independent oracle where one is available;
- exclusions, uncertainty and required approvals.

The v2 machine-readable contract stabilizes `project_id`, plan metadata, oracle-typed
claims, and risk-bearing scenarios whose IDs are logical case IDs. Preconditions,
seed/cleanup and approvals remain in
the surrounding Markdown until the authoring corpus justifies additive schema fields.

The Markdown file contains exactly one `testence-planspec` JSON block; surrounding prose
remains free-form context for humans and agents:

```testence-planspec
{
  "schema": "testence/planspec/2",
  "project_id": "checkout",
  "id": "checkout.discount",
  "title": "Apply an eligible discount",
  "claims": [
    {
      "id": "checkout.discount.total",
      "statement": "The UI and cart API expose the same discounted total.",
      "oracles": ["ui", "api"],
      "required": true
    }
  ],
  "assertions": [
    {
      "id": "assert.discount.total",
      "claim_id": "checkout.discount.total",
      "oracle": "api",
      "required": true,
      "expected": "The cart API total equals the rendered total."
    }
  ],
  "scenarios": [
    {
      "id": "eligible-code",
      "title": "Apply an eligible code",
      "claims": ["checkout.discount.total"],
      "risk": "false green from an optimistic UI"
    }
  ]
}
```

Validate the plan before execution and bind tests only to declared claim IDs:

```bash
testence plan validate specs/checkout-discount.md --json
testence plan prepare specs/checkout-discount.md --project . --json
```

To catch missing prerequisites while the stand is offline, add
`--check-bindings .` to `plan validate`. Replace the dot with the project
directory and pass `--profile <name>` when needed. This checks project
identity and requires a nonempty list of known check IDs per scenario,
even for a relaxed project. Exit 2 indicates invalid input. A successful
JSON summary includes `bindings_valid: true`. No probes or fixes run.
This cannot establish that the chosen checks are sufficient or that the
target is ready. Strict preparation blocks empty lists as well as missing
mappings. Add actual prerequisites before continuing.

To detect a removed check even when other checks remain, record the
minimum required IDs for each scenario in the reviewed plan. For example,
the following fragment belongs to a plan with two scenarios.

```json
{
  "x-testence-readiness": {
    "checkout": ["login", "cart"],
    "browse": ["login", "catalog"]
  }
}
```

When present, the section must list every scenario in this plan exactly
once with a nonempty array of distinct IDs. Both
`plan validate PLAN --check-bindings .` and `plan prepare PLAN`
require those IDs in the selected profile's explicit scenario mappings,
including on relaxed projects. Missing IDs cause exit 2 before any probe
or fix. Additional checks still run. The order of IDs is immaterial.
To detect changes under an existing ID, generate a draft offline.

```bash
testence plan validate PLAN --check-bindings . --draft-readiness --json
```

Check the definitions against the intended prerequisites before copying
both fields of `readiness_draft` into the plan. If the plan already
specifies the minimum IDs, only those checks are included. Otherwise
the draft uses the current mappings for this plan. Keep IDs public.
The draft contains IDs and digests, with no request URLs, expected
values or environment contents. Use synthetic values. Hashing is not
a way to protect low-entropy secrets.

`x-testence-readiness-digests` must cover every required ID exactly.
Relative targets can move to a new profile host with the same base path.
The effective HTTP route, query, accepted statuses, request timeouts,
JSON pointer, expected value and any fix recipe are covered. An absolute
URL binds its host too. Variable names and file paths are covered.
The data behind them still requires fresh checks. Extra project checks
continue to run, outside the minimum. Review profile origins, TLS
settings and any redirects separately. A conflicting definition blocks
even a new draft. Review proposed changes separately and protect the
approved plan digest. Older readers may ignore extensions. Use S8-266
for ID lists and S8-268 for definitions.

Run `plan prepare` before opening a browser. `--profile <name>` selects a profile that
`testence.json` declares under `profiles` ([configuration](configuration.md)). The
`readiness` object
maps scenarios to reusable `env`, project-relative `file`, and read-only `http` checks,
and declares installed `api`, `custom`, `a11y`, or `visual` oracle adapters. The command
checks backend capabilities and every required assertion oracle, executes each shared
prerequisite once, and reports per-scenario blockers plus phase timings. Exit 3 means the
result is valid but one or more scenarios are blocked; exit 2 means the plan or readiness
configuration is invalid. Do not author a blocked scenario and turn its missing fixture
or oracle into a skip.

For many plan files, the [single-process example](../audits/2026-12-19/serial-readiness/README.md)
calls the same validation and readiness functions in a loop and saves both
reports per file. Start a new process for each environment. Keep each plan's
checks fresh even when the previous plan used the same target.

For **independent read-only GETs**, `testence plan prepare plan.md --http-workers 2`
allows up to two concurrent probes within each group of adjacent HTTP checks.
Python callers can pass `http_workers=2` to `prepare_plan`. Results stay in
declaration order. File and environment checks run between finished groups.
Use the default of one worker for order-sensitive checks, rate-limited services
and `--apply-fixes`. Worker count only affects preparation. Every plan still
reads each prerequisite afresh. With overlap, compare wall time using
`timings.checks_ms` instead of summing individual durations.

To compare a JSON fixture with `equals`, supply a `json_pointer`. Use
`""` for the whole document or `"/rows/0/ready"` for the first row's flag.
An array index must be a nonnegative decimal integer without leading zeros.
JSON booleans are distinct from numbers even inside arrays and objects.
Use UTF-8 JSON with unique keys. Specify exactly one HTTP target
(`path` or `url`). An environment check must name at least one variable.

A 200 from a login page after a redirect no longer establishes readiness.
Without `redirects`, the regular urllib path may follow a redirect before
the check rejects the answer. To stop before following **any** redirect,
set `"redirects": []`. If a route is expected to move, specify every
required hop in order. For example, this check requires a single 307
and then a 200 with a JSON boolean at `/ready`.

```json
{
  "id": "cart",
  "type": "http",
  "path": "/cart",
  "redirects": [{"status": 307, "target": "/cart/?scope=example"}],
  "status": 200,
  "json_pointer": "/ready",
  "equals": true
}
```

Each target is an origin-relative path starting with a single slash,
including the exact query string. Encode non-ASCII characters. No fragments,
repeated targets or changes of origin. Up to ten hops with codes 301, 302,
303, 307 and 308 are supported. A missing, extra or different hop fails.
The terminal response must still meet the original status and body checks.
A direct 200 alone does not establish which content was returned.

An explicit list uses a dedicated opener that checks each hop before
following it. Review the proxy and TLS configuration separately if you rely
on an application-installed opener. Update reviewed readiness digests
after reviewing a change to the list. Plans using this option require S8-270.

For an already started local service, an HTTP check can set a separate
TCP connection limit in milliseconds, for example
`{"id":"local","type":"http","url":"http://127.0.0.1:8000/health","connect_timeout_ms":500,"timeout_ms":5000}`.
Use a numeric loopback address. The integer must be between 100 and the
check's effective `timeout_ms` inclusive. Only the initial direct TCP
connection uses this limit. TLS, reads, proxy connections and redirects
retain the regular timeout. Every check still makes its own attempt.
A busy listener can miss a short deadline and block the scenario. Leave
the option unset when startup may overlap preparation or when relying on
an application-installed urllib opener. A limited check builds its own opener.

For a suite of plans with a reviewed dependency inventory, a Python
caller can opt into per-plan HTTP selection. The CLI and calls without
`scope` still probe the full project.

```python
from testence.readiness import ReadinessScope, prepare_plan

scope = ReadinessScope(common=("login",), scenario_http=("cart", "catalog"))
report = prepare_plan("specs/checkout.md", ".", scope=scope)
```

This example assumes exactly three checks. Map checkout to cart and
browse to catalog in the project configuration. A checkout-only plan
then reads cart and login afresh. A failed login blocks every scenario.
Each report lists the actual checks and the effective dependencies per
scenario. Archive the reviewed inventory with the batch and compare
receipts against both the current plans and that inventory.

Classify every check once. Include all environment and file checks
and shared services in the nonempty common group. Only put independent
read-only HTTP probes in the scenario group. Every such probe must be
mapped. Empty or missing mappings, relaxed mapping rules and fix recipes
are incompatible with this mode. Check coverage across the suite and keep
full preparation for diagnostics of unrelated routes. A plan cannot
detect an outage on a route it has no reason to visit.

A readiness check may define `fix: {"argv": [...], "cwd": ".", "timeout_ms": 120000}`.
After the blocked report has been reviewed and the project-owned recipe is authorized,
rerun with `--apply-fixes`. Testence executes the argument array directly without a shell,
captures no command output in the report, and checks the prerequisite again. Recipes may
prepare dependencies, start an isolated target, or seed synthetic data; they must not
weaken an assertion or retry a browser interaction.

```python
@pytest.mark.testence(
    plan="specs/checkout-discount.md",
    case_id="eligible-code",
    claims=["checkout.discount.total"],
)
def test_discount_total(ex):
    ...
```

The PlanSpec is the semantic anchor. Pytest rejects an invalid path or unknown claim at
collection, and Testence adds `plan` plus `claims` to every bound-test event, its failure
pack and the HTML report.

## 3. Discover, then compile

UI discovery is an authoring-time activity. The agent may use a browser or another
discovery backend to inspect the application and validate selectors, actions and
assertions. The result is then compiled into ordinary Python plus Testence's
intent-bearing DSL.

Discovery decisions must be inspectable: target candidates, chosen accessible identity,
rejected ambiguities and relevant fingerprints. Raw model-driven actions are not the
artifact promoted to CI.

## 4. Prove generated tests

Generated code is only a hypothesis. Before proposing it for acceptance, the agent must:

1. execute the exact generated code against the declared target;
2. confirm each planned claim has an assertion or oracle;
3. confirm seed data is isolated and repeatable;
4. exercise the intended failure when a seeded defect or negative control exists;
5. rerun green from a clean seed;
6. report uncovered claims and unresolved ambiguity.

Bind UI state checks with `ex.expect_visible(..., assertion_id="...", claim_id="...")`
when the plan declares a UI oracle. Check `testence inspect <run-dir> --json`:
pytest success alone does not satisfy required assertions; accepted healthy proof
must have `verified` assurance and no integrity errors.

This prevents a plausible-looking test from being mistaken for verified coverage.

## 5. Replay without an agent

Once accepted, the test runs through the current Testence/pytest runner. Routine CI has
no model dependency. Its stable outputs are the versioned ledger and renderings derived
from it; an agent can be invoked later only when judgment is useful.

This separation is what makes the economics predictable and the result reproducible.

### Simultaneous checks in one row

Use the experimental `expect_together` when a status and a button must
agree at the same instant. Separate checks can each pass on a different
render. In one claim declare three required UI assertions with IDs
`status`, `caption` and `available` and expected values `Ready`, `Use`
and `enabled`. In `x-testence-ui` give each assertion `"together": "offer"`,
its own target from `Target.describe()` and the approved click action.
Use `expect_text` for the first two checks and `expect_enabled` for the last.
See the [complete plan](../../tests/test_ui_together.py) in `plan_doc`.

```python
from testence.engine import Target

row = Target("testid", "reward")
button = Target("css", "button", within=row)
fields = {
    "status": Target("css", ".state", within=row),
    "caption": button,
    "available": button,
}
ex.click(Target("testid", "issue"))
ex.expect_together("offer", fields, timeout_ms=3000)
```

Supply all 2–8 IDs. Use one shared parent, exact targets without positions
and simple CSS tags, classes or IDs. Every match must be unique. For a button
with a caption and state, its visible text and accessible name must both
match. Use `expect_disabled` for a disabled button. The group has one deadline,
one row fingerprint and separate outcomes for each assertion. No complete
sample means inconclusive evidence. The action check distinguishes engine
instances within one Actions object. Use distinct engines for distinct users.
Keep any independent read required by the plan.

### Check a heading and a single list entry together

For a page that must show exactly one entry after a transition, bind
the count as well as the text. In [the example plan](../../tests/test_ui_list.py)
each field in the same claim requires the Back action and has
`"together": "listing"`. Use one `expect_count` with the literal
`"expected": "1"` and exact `expect_text` rules for the other fields.

```python
from testence.engine import Target

row = "section.list article.entry"
fields = {
    "heading": Target("css", "main h1"),
    "count": Target("css", row),
    "name": Target("css", row + " a"),
    "state": Target("css", row + " p"),
    "amount": Target("css", row + " strong"),
}
ex.click(Target("testid", "back"))
ex.expect_together("listing", fields, timeout_ms=10000)
```

Use CSS paths relative to the current document or frame. Separate simple
selectors with a single space. At least one text selector must extend
the counted selector. The outgoing page may have several entries.
The final sample must have exactly one match, including hidden copies,
and the entry must be visible. Never merge fields from different samples.
Leave other counts, button state checks and independent reads separate.
Standalone `ex.expect_count` keeps its existing behavior.

### Check headings on the same screen

When the plan requires two to eight headings to be visible together,
give each a required UI assertion in the same claim. In `x-testence-ui`
give them the same `together` ID, `check` set to `expect_text`, and the
exact target description returned by `Target.describe()`. Each plan
value must be both the accessible name and the rendered text. For example,
use `role='heading' name='Forest Cafe'` with expected value `Forest Cafe`.
Keep the approved action on each rule as in [the example](../../tests/test_ui_headings.py).

```python
from testence.engine import Target

ex.click(Target("testid", "open"))
ex.expect_together("page", {
    "venue": Target("role", "heading", name="Forest Cafe"),
    "dish": Target("role", "heading", name="Mushroom soup"),
}, timeout_ms=10000)
```

All headings must have distinct names in the current document or frame.
Playwright resolves each role before Testence checks visible text. Two
matching roles are ambiguous even if one displays the wrong text. Elements
excluded from the accessibility tree by the role locator cannot establish
a match. Changes between two different screens still need separate checks.
Keep any independent navigation or server check.

### Network diagnostics for multiple roles

Use one collector per test. Here `operator` and `guest` are Actions objects
with separate Playwright contexts. Leave each watch before stopping that engine.
Keep the UI checks and independent reads in the test.

```python
from testence.signals import NetworkSignals

signals = NetworkSignals({origin + "/api/events": "events"})
try:
    with signals.watch("operator", operator.engine), signals.watch("guest", guest.engine):
        with signals.step(operator, "send"):
            send_and_check_visible_result(operator)
        with signals.step(guest, "send"):
            send_and_check_visible_result(guest)
finally:
    summary = signals.report()
```

Supply static labels only. The optional report contains no URLs, query strings,
body text or error messages. Match exact absolute routes without query or fragment.
The engine's API filter still applies. Unknown routes and starts outside a step
have null labels. Step names describe when Playwright reported a request start.
Background work can overlap a step. Keep expected HTTP errors visible as well.

Playwright reads the buffer once on exit. For equal timestamps, the position
in the log decides which requests belong to the watch and each step.
Adapters without `net_mark` also read the log length at each boundary.
Never reset taps during a watch.
A pending request can still finish later. Positive `limit_hits` include discarded
bodies since the last reset. Null means the engine cannot supply this count.
On snapshot failure, `capture_error` is true and `issues` is null. A clean
summary alone proves neither that a request happened nor that the UI succeeded.
See the [paired Chromium experiment](../audits/2026-12-23/loyalty/signals.md).

## 6. Judge from evidence

With the pytest `ex` fixture, `test.waits` and `testence timing` include
Playwright calls in steps entered on a secondary engine of the same
`Actions` instance. Primary and secondary engines keep independent local
ledgers. Secondary setup and calls outside those steps stay out of this
total. Their absence from older summaries cannot tell you whether an
interaction happened. Use the bound action and result events for that.

On failure, the agent receives the smallest redacted pack that can support a decision and
fills in its `verdict.template.json`. The verdict contract is:

```json
{
  "schema": "testence/verdict/2",
  "project_id": "checkout",
  "case_id": "discount-total",
  "variant_id": "default",
  "attempt_id": "attempt-controller-1",
  "run_id": "r-20260906-120000-abc123",
  "proof_id": "proof-0123456789abcdef0123",
  "plan_digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "test_digest": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "policy_digest": "sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "pack_digest": "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
  "plan_id": "checkout.discount",
  "test_id": "tests/test_checkout.py::test_discount_total",
  "verdict": "real_bug",
  "confidence": 0.91,
  "summary": "The UI showed the discount, but the cart API returned the old total.",
  "claim_results": [
    {
      "claim_id": "checkout.discount.total",
      "status": "failed",
      "reason": "The UI and authoritative API disagree.",
      "evidence": ["oracle.json#/0", "network.jsonl"]
    }
  ],
  "blocked_on": []
}
```

Allowed `verdict` values are `real_bug`, `test_bug`, `behaviour_change`, `ui_change`,
`flaky_timing` and `environment`. `test_bug` means that the product and current PlanSpec
agree while the test implementation contradicts them. `blocked_on` is the explicit
abstention channel:
it names missing evidence rather than inventing another causal class. A `null` verdict
requires at least one blocker; a `passed`/`failed` claim requires references to files that
actually exist in the pack. Validation binds the verdict to the exact plan, test and
claims. It also verifies plan/test/policy/pack digests, every manifest artifact, and
every JSON Pointer against the same attempt:

```bash
testence verdict validate runs/<run>/<test>/pack/verdict.json \
  --plan specs/checkout-discount.md --json
```

## 7. Propose; never silently heal

When the evidence points to `ui_change` or an accepted `behaviour_change`, the agent
may create a maintenance proposal.
It includes:

- the affected claim and step;
- the old and proposed target/assertion;
- fingerprint and candidate evidence;
- a cause explanation and confidence;
- the exact source diff;
- the smallest rerun that can validate it.

The source proposal uses `testence/repair-proposal/1` and binds the verdict file,
protected PlanSpec semantics, and source base by SHA-256. It is valid only with one
verified healthy run, one violated defect control, and one verified harmless control:

```bash
testence repair validate repair.json --verdict <pack>/verdict.json \
  --plan specs/checkout-discount.md --base tests/test_checkout.py \
  --pack <pack> --evidence-root proof-runs --json
```

Applying the patch is a separate permissioned action. Acceptance or rejection is stored
as quality feedback, but never as hidden runtime behavior.

## Integration contract

The portable core should follow the open Agent Skills convention and remain usable from
the CLI. Client-specific packaging is intentionally thin:

| Client | Discovery and instruction surface | Testence integration |
|---|---|---|
| Codex / ChatGPT | project `AGENTS.md`, skills and an optional plugin/MCP server | universal skills plus typed Testence tools |
| Claude Code | `CLAUDE.md`, Agent Skills, plugins and MCP | the same skills and the same MCP contract |
| OpenCode | `AGENTS.md`, `.agents/skills` and MCP | the same skills and MCP contract |
| other agents | Agent Skills when supported, otherwise repository docs and CLI | no runner or artifact-format fork |

Skills define **when and in what order** to use Testence. MCP or CLI tools perform
**bounded actions** and return structured data. They should not duplicate business
logic from the runner.

The shipped surface is smaller and different from the design below: see [MCP](mcp.md).
The initial design was small and task-oriented:

- `project_status` — inspect configuration, capabilities and safety state;
- `plan_validate` — validate a PlanSpec and traceability IDs;
- `session_start` — create a controlled authoring session;
- `run` — execute a declared scope and return run/artifact references;
- `failure_pack_get` — return a bounded pack for a failed test;
- `verdict_submit` — validate and store a typed verdict;
- `repair_propose` — produce a reviewable proposal and targeted rerun scope.

Source mutation should initially remain an ordinary agent edit governed by the host
client's permissions. Testence does not need a privileged generic file-editing tool.

## Permission model

| Action class | Suggested default |
|---|---|
| read project config, plans and redacted evidence | allow |
| validate a plan or inspect project status | allow |
| browse and run against an explicitly approved local/test target | allow for that target |
| create isolated seed data through a declared adapter | allow when reversible |
| write plans or generated tests | produce a visible diff |
| change an accepted assertion or locator | require proposal plus proving rerun |
| touch shared/production data, weaken an oracle or expose unredacted evidence | explicit approval or deny |

The policy belongs in repository configuration so the same boundaries survive a change
of agent client.

## What exists today

Optional `testence[visual]` provides deterministic viewport regression through
`ex.expect_screenshot`, with reviewed, digest-pinned baselines and explicit capture
policy. See [ADR-0023](adr/0023-visual-baseline-proof.md) and the
[installed-client simulation](../../bench/client_simulation/README.md). The simulation
uses one scripted actor across two adapter layouts; actual independent client trials
remain a separate acceptance requirement.

| Capability | Agent workflow status |
|---|---|
| deterministic pytest/Playwright execution | implemented |
| intent-bearing steps and element fingerprints | implemented |
| versioned event ledger and evidence packs | implemented |
| same-session API oracles | implemented |
| verdict taxonomy and reviewable heal-proposal primitives | implemented |
| HTML, Allure and CTRF rendering from the ledger | implemented |
| PlanSpec schema, pytest binding and traceability through ledger/pack/report | implemented |
| portable `plan`, `author`, `triage` and `repair` skills | implemented and packaged |
| CLI bootstrap and safe Codex/Claude skill updates | implemented; independent client acceptance pending |
| verdict schema, pack template and CLI validation | implemented |
| managed verdict persistence | implemented through CLI |
| agent-facing MCP | narrow server implemented (`testence mcp`) |
| managed discovery service | future work; host-agent path available |
| redaction and permission policy | implemented controls; independent security acceptance pending |

Full agent-native acceptance requires that one supported agent can complete the entire
golden path from feature request through evidence-backed result using this contract.

## Why this shape is portable

The major coding-agent ecosystems already distinguish durable workflow instructions
from callable tools. OpenAI describes skills as repeatable workflows and MCP as typed
tool access; Claude Code exposes the same combination of instructions, Agent Skills and
MCP; OpenCode discovers portable skills and project instructions. Testence can therefore
ship one workflow and one tool protocol instead of embedding a proprietary agent.

References:

- [OpenAI plugin architecture](https://developers.openai.com/plugins/concepts/plugins)
- [OpenAI skills](https://developers.openai.com/plugins/concepts/skills)
- [OpenAI MCP servers](https://developers.openai.com/plugins/concepts/mcp-server)
- [OpenAI project instructions with AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- [Claude Code extension overview](https://code.claude.com/docs/en/features-overview)
- [OpenCode skills](https://opencode.ai/docs/skills)
- [OpenCode project instructions](https://opencode.ai/v2/docs/instructions)
- [Playwright Test Agents](https://playwright.dev/docs/test-agents)
