# MCP server

`testence mcp` gives an agent the calls the write-and-prove loop needs, over the Model
Context Protocol (stdio). It is narrow on purpose: the loop an agent runs, not the
framework. Nothing in it calls a model, and the tests the agent writes still run in CI
without one ([ADR-0006](adr/0006-no-llm-in-runner.md)).

## Connect a client

The [registry manifest](../../server.json) describes a local stdio server named
`io.github.kiselas/testence`. Start the client in a trusted project containing
`testence.json`. If its working directory differs, replace `.` after `--project`
with the absolute project path. The server can execute project tests.
For browser tools, [set up the browser](first-test.md) first. If your tests
need project dependencies, use the project's Testence executable as shown below.

Run it from the project (the directory with `testence.json`):

Claude Code, `.mcp.json`:

```json
{"mcpServers": {"testence": {"command": "testence", "args": ["mcp", "--project", "."]}}}
```

Codex, `~/.codex/config.toml`:

```toml
[mcp_servers.testence]
command = "testence"
args = ["mcp", "--project", "."]
```

OpenCode, `opencode.json`:

```json
{"mcp": {"testence": {"type": "local", "command": ["testence", "mcp", "--project", "."], "enabled": true}}}
```

Each block is that client's own format; check your client's MCP
documentation if it differs from your version. `--headed` shows the exploration browser.

## The tools

| tool | what it does |
|---|---|
| `testence_status` | the active package, settings and declared parallel policy, to locate the installation |
| `testence_debug` | replays exactly one pytest node in a fresh, guarded process and returns failure ARIA, triage and phase timings ([authoring loop](authoring-loop.md)) |
| `testence_doctor` | checks the runtime; `target: true` also reaches `base_url`, checks credentials and tries the login |
| `testence_snapshot` | Opens `url` (absolute or relative to `base_url`) or keeps the page. Returns ARIA, Targets, Python, match counts and [kit hints](kits.md). Pass `{"components_only":true}` for ARIA and kit hints without Target enumeration. This mode does not verify uniqueness. |
| `testence_click` | clicks a `Target` in the exploration browser, to see what happens before writing the step |
| `testence_wait` | waits for the requested state of `target` and reports `elapsed_ms` |
| `testence_wait_view` | waits for every entry in `checks` to hold in the same DOM sample |
| `testence_ws_mark` | creates a mark in the open browser session before the action |
| `testence_wait_ws` | waits for an incoming text frame after `mark` by `path` and `fields`, `event` or `payload_contains` |
| `testence_fill` | fills a field; the value is not echoed back |
| `testence_run` | runs pytest through `testence run` and returns the exit code, the run directory and its summary |
| `testence_inspect` | run outcome, execution, assurance, integrity errors, evidence packs, flaky tests and a latency profile |
| `testence_oracle_suggest` | the API checks a finished run implies ([testing a feature](testing-a-feature.md)) |

## Wait for an effect without a fixed delay

`testence_snapshot` and `testence_click` default to `settle=true`. A polling page can
spend up to 1500 ms per call waiting for network idle. Pass `settle=false` when
a specific condition signals readiness. The first snapshot may show a loading
state. Wait for the element and read the page again. Perform the action once.

For Socket.IO, open the page with `testence_snapshot`, wait for the application's
subscription to be ready and call these tools in order. Substitute the returned
mark and the ID from the test seed.

```text
testence_ws_mark  {}
testence_click    {"target":{"kind":"role","value":"button","name":"Save","exact":true},"settle":false}
testence_wait_ws  {"mark":"<mark>","path":"/socket.io/","event":"saved","namespace":"/orders","fields":{"id":17}}
testence_wait     {"target":{"kind":"testid","value":"status"},"state":"text","text":"Saved"}
```

For a raw JSON object omit `event` and `namespace` and supply `fields`. In Socket.IO,
`fields` applies to the first argument and `namespace` defaults to `/`. An exact
`path` excludes the query. All supplied conditions must match. The last 64 marks
remain valid until the session closes. The tool returns `received` and `elapsed_ms`
without frame contents. A timeout sets `isError=true`. Both waits default to 3000 ms
and accept integer `timeout_ms` from 1 to 30000. Inspect the outcome on failure
and never replay the mutation automatically.

After one action on a reactive page, call `testence_wait_view` with these arguments.

```json
{"checks":[{"testid":"total","text":"2"},{"css":"tbody tr.skeleton","count":0},{"css":"tbody td:first-child","texts":["Alpha","Beta"]}],"timeout_ms":3000}
```

[Conditions and limitations](reference.md) apply to both MCP and pytest.

## Run and diagnose

After `testence_run` read `summary.profile`. After `testence_inspect` read `profile`.
Start with `slow_steps` and `operations`. Check `wait_sites` against the test source
before replacing a pause. See the [reference](reference.md) for field semantics.

A session that fits in a few calls: snapshot the page, click and fill to learn what the
flow does, write an ordinary pytest file with `ex`, run it, inspect it, then ask for the
oracle suggestions and add the API check.

Arguments are held to each tool's `inputSchema`, which declares
`additionalProperties: false`: a misspelt key (`targett`), a field a `Target` does not
have, or a wrong type (`limit: "5"`, `workers: true`) is an error that names it, and
nothing starts.

A failed `testence_click` or `testence_fill` answers as the `ex` step would in a test:
`isError: true` with a JSON document whose `error` is the step's message (what the
target matched, targets that address similar elements, then the cause and
Playwright's call log), plus `target` and `matches` on their own. A filled value is
replaced by `<value>` even inside that message. `testence_doctor` with a failed check
returns `isError: true` with the full report.

`testence_run.timeout_s` is an integer from 1 to 900 (default 300). On deadline it
returns `isError: true` with a JSON document containing `timed_out: true`,
`exit_code: null`, the available `run_dir`, its summary and bounded, redacted output.
The owned process tree is terminated; partial evidence remains inspectable and no
completion event is fabricated. Leftover descendants are also stopped after normal
CLI exit. Windows uses a gated process job; POSIX uses a process group. This controls
trusted test lifetimes; deliberately detached POSIX processes are outside that group.

## What it will not do

- There is no file-writing tool: source changes stay ordinary edits under the client's own
  permissions.
- Every tool response, including URLs, target descriptions and errors, is redacted
  with the project's policy before the agent sees it
  ([configuration](configuration.md#evidence-capture-policy)); a filled value is never
  echoed; resolved `run_dir` paths must be inside the project. If the redaction
  configuration is invalid, details are withheld until it is fixed. Invalid JSON-RPC
  parameters return an error without closing the protocol stream.
- The exploration browser is separate from the browsers a run starts, and it is signed in
  with the project's `auth`. `testence_run` runs the project's own tests, which is code
  execution by design: give it only to a client you would let run `pytest`.
- Not covered yet: repairing from a proposal, verdict submission and PlanSpec tools stay on
  the CLI ([agent workflow](agent-workflow.md)).

`testence_status` returns the active package/settings and declared parallel policy. `testence_debug` takes `node`, optional `workers`, `allow_multiple` and `timeout_s`; it refuses accidental suite execution and returns failure ARIA/triage and phase timings. Collection and replay use separate owned processes. Parallel declarations must be backed by application-specific isolation and cleanup checks.

`testence_debug` accepts `browser_reuse: true` for one owned browser per worker and a fresh context per case. Attached/persistent/warm modes are rejected; browser process isolation requires the default fresh-browser mode. Final worker shutdown is included in the run. See the authoring-loop guide.
