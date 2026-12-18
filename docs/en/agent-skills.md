# Portable Agent Skills

Testence ships one versioned skill pack inside the Python distribution. The pack is the workflow layer between a user's intent and Testence's deterministic contracts; it contains no model SDK, provider credentials, or client-specific business logic.

Current pack: `testence/skill-pack/1`, version `0.1.30`.

## The four phases

| Skill | Invoke when | Durable completion condition |
|---|---|---|
| `testence-plan` | a feature, risk, issue, or change needs coverage intent | a validated `testence/planspec/2` with reviewed claims and oracles |
| `testence-author` | an approved plan must become executable coverage | deterministic pytest code proved green → intended red → green, with claim bindings |
| `testence-triage` | a bound run failed and has an evidence pack | a claim-complete, pack-bound `testence/verdict/2` or explicit abstention |
| `testence-repair` | a validated verdict permits test maintenance | a visible minimal diff and targeted proof without weakened claims |

The phases are separate because their authority differs. Planning should not mutate code, triage should not quietly repair it, and repair must refuse to rewrite a test around a `real_bug`.

## Source of truth

The canonical files live under `src/testence/agent/skills/`; `skill-pack.json` records the pack version, public contract versions, phase inputs/outputs, and safe update policy. They are package data, so an installed wheel contains the exact same assets as a source checkout.

Client locations are installation adapters, not forks:

| Client | Project adapter |
|---|---|
| Codex | copy/link the four directories into `.agents/skills/` |
| OpenCode | `--client opencode` installs into the same `.agents/skills/` (OpenCode also reads `.claude/skills/`) |
| Claude Code | copy/link the same directories into `.claude/skills/` |
| ChatGPT or managed distribution | bundle the same directories as plugin skills |
| other clients | use an Agent Skills directory when supported, otherwise link to the public workflow docs and CLI |

`agents/openai.yaml` adds optional Codex UI metadata. Other clients ignore it; workflow behavior remains in standard `SKILL.md` plus references.

## Find a skill with the skills CLI

List the four skills on GitHub, then optionally copy just the authoring skill
into a new Codex project. Review the files before enabling the skill.

```bash
npx skills add kiselas/testence --list
npx skills add kiselas/testence --skill testence-author --agent codex --copy
```

This installs instructions and references from the default branch. Install
[Testence and a browser](first-test.md) separately. The branch may be ahead of
PyPI. Check [minimum_testence](../../src/testence/agent/skill-pack.json) or use
the bundled installer below for a matching release. Choose one installer per
project adapter. The skills CLI writes its own lockfile and does not create
`.testence/agents.json` for `testence agent verify`.

To match a specific PyPI release using the skills CLI, use its Git tag.
For example, for Testence `0.1.0a3` this selects the four skills from that release:

```bash
npx skills add https://github.com/kiselas/testence/tree/v0.1.0a3/src/testence/agent/skills --skill '*' --agent codex --copy
```

## Repository plugin catalogs

Use one of these alternatives if you prefer the four skills as a plugin.
Register the repository as a marketplace in your client. For a local checkout,
replace `kiselas/testence` with its absolute path. Avoid installing duplicate
copies in the same client.

### Codex CLI

```bash
codex plugin marketplace add kiselas/testence
codex plugin add testence-skills@testence
```

### Claude Code (current project)

```bash
claude plugin marketplace add kiselas/testence --scope local
claude plugin install testence-skills@testence --scope local
```

The plugin uses the same skill files as the Python package. It does not install
Python dependencies, start an MCP server or enable the separate runs pane.
Check the pack's minimum Testence version before using it.

## Install and verify

Install the exact bundled pack into one or both project adapters:

```bash
testence agent install --project . --client codex --client claude --client opencode --json
testence agent verify --project . --client codex --client claude --json
```

Codex receives `.agents/skills/<skill>/`; Claude Code receives
`.claude/skills/<skill>/`. Both are copied from the installed Testence distribution.
The command records the pack digest and every accepted file digest in
`.testence/agents.json`. Exit `0` means installed/valid, `2` means invalid input or
state, and `3` means a local conflict or drift.

The implemented update contract:

1. read the bundled manifest rather than download mutable prompts at runtime;
2. accepts only explicit supported clients and reports every target path in its receipt;
3. install identical skill content through thin adapters;
4. record pack version, adapter, installed paths, and SHA-256 of every installed file in `.testence/agents.json`;
5. on update, replace a file only when its current hash matches the previously installed hash;
6. preserve a locally modified file and report a repeatable conflict for manual merge;
7. write state atomically and report installed, unchanged, and conflicted files;
8. never place credentials, target URLs, user data, or generated evidence inside a skill.

Pack versions follow SemVer. Any instruction or reference change increments the pack version. Public PlanSpec, evidence, and verdict schemas retain their own versions; a breaking contract change requires a new contract version and a compatible skill-pack release.

## Release gate

Every skill release is tested with:

- direct invocation by skill name;
- indirect natural-language requests matching the description;
- incomplete input that should produce a useful gate or abstention;
- a nearby request that must not trigger the skill;
- a golden end-to-end path across plan → author → triage → repair;
- package/wheel checks proving all files and the manifest are present;
- client smoke tests for discovery and reference loading.

Metrics are task success, contract-valid output, policy violations, unnecessary tool calls, time, and tokens. Prompt polish is accepted only when these measurements improve without weakening safety gates.

## Current boundary

The portable pack, conflict-safe client installer, integrity verifier, metadata,
manifest, and wheel distribution checks are implemented.

References: [OpenAI skills](https://learn.chatgpt.com/docs/build-skills), [Claude Code skills](https://code.claude.com/docs/en/skills), [OpenCode skills](https://opencode.ai/docs/skills).
