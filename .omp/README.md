# OMP subagent setup

This project uses OMP-native adapters in `.omp/agents/*.md`. Each adapter keeps OMP metadata small and tells the spawned agent to read the matching shared contract in `.agents/agent_instructions/*.md` when that file exists.

The shared instruction file is optional for projects that do not carry `.agents/agent_instructions/*.md`. A missing shared file should be reported as a warning, not thrown as a hard task failure.

The top-level OMP entry-routing policy lives in `.omp/WORKFLOW_ROUTER.md`. It selects the lightest valid entry mode (`DIRECT`, `CLARIFICATION`, or `WORKFLOW`) before the full workflow orchestrator is loaded. The orchestration guide `.agents/orchestration/ORCHESTRATOR.md` is loaded only after `WORKFLOW` is selected. Missing router/orchestrator guidance degrades to the conservative project gate with a warning rather than making the task fail solely because optional orchestration guidance is unavailable.

Start OMP from the project root (`.`) so `.omp/config.yml` is loaded. Native OMP project settings only check the current working directory's `.omp/`; they do not walk up to an ancestor `.omp/`.

Model role changes made from OMP should stay project-local through `modelRoleStorage: project`.

## Model configuration sources

Model configuration is intentionally split by responsibility:

| File | Responsibility |
| --- | --- |
| [`MODEL_CATALOG.md`](./MODEL_CATALOG.md) | Provider/model inventory, valid selector references, candidate models, and provider-specific notes. |
| [`config.yml`](./config.yml) | Runtime source of truth for active `modelRoles`, fallback chains, task routing, and per-agent advisor routing. |
| `WATCHDOG.yml` | Advisor behavior, review policy, tools, and intervention rules when present. It should normally avoid explicit model overrides. |

Do not duplicate the active role/model matrix in this README. Read `.omp/config.yml` for the current runtime routing and `.omp/MODEL_CATALOG.md` before adding or replacing a provider/model selector.

For dynamic providers such as Command Code, verify the live selector and supported effort with:

```bash
omp models
```

The catalog is a repository reference snapshot; the runtime provider registry wins when availability or effort support changes upstream. The catalog's October 20, 2026 refresh includes separately labeled OpenCode Console and OpenCode Go discovery candidates; these do not change approved routing or imply account availability.

### Current direct-provider generation baseline

Latest same-tier direct-provider references:

- Claude Opus tier: `anthropic/claude-opus-5-5`
- Claude Sonnet tier: `anthropic/claude-sonnet-5-5`
- Claude Haiku tier candidate: `anthropic/claude-haiku-5-5` (direct-provider availability not yet verified)
- OpenAI Astra tier candidate: `openai-codex/gpt-6-astra` (Codex backend observed; runtime-check before use)
- OpenAI Sol tier: `openai-codex/gpt-6-sol`
- OpenAI Luna tier: `openai-codex/gpt-6-luna`
- OpenAI Terra tier: `openai-codex/gpt-6.1-terra` (upgraded 2026-10-27)

Claude Sonnet 5.5 was announced by Anthropic on 2026-09-28 as the successor to Sonnet 5. Treat it as the preferred same-tier candidate for future Sonnet routing updates. The active runtime may still reference `anthropic/claude-sonnet-5`; `.omp/config.yml` remains authoritative until a separate routing change is approved.

The catalog also records OpenCode-specific GPT-6.1 Sol, but this is **not** evidence of an `openai-codex/gpt-6.1-sol` selector. Direct Anthropic Haiku 5.5 also remains a candidate pending provider-specific discovery. No active route changes are implied.

Before adopting a newer direct-provider model in active routing, run:

```bash
omp models
```

and confirm the exact selector plus supported reasoning-effort levels exposed by the installed Anthropic provider.

The 2026-10-27 explicit routing update upgrades the four previous GPT-5.6 Terra references in `config.yml` to `openai-codex/gpt-6.1-terra:medium`, retaining their existing effort, route positions, and fallback order. Verify live discovery with `omp models refresh` and `omp models openai-codex`.

When upgrading within the same model tier, preserve the existing role and reasoning-effort policy unless a separate routing change is explicitly approved. Extension-backed provider inventories such as Command Code must be verified independently before replacing their selectors.


## PRE parallel tester runtime certification

The PRE partition dispatch/aggregation scripts validate **recorded evidence**, not
OMP provider/session capabilities. Production PRE remains single-tester until a
real two-sibling tester pilot has passed an independent runtime trace review
and the orchestrator can enforce the gates. Follow the [live PRE pilot
runbook](../.agents/maintenance/testing/2026-10-19-pre-partition-live-pilot-runbook.md)
and run `.agents/scripts/validate_pre_partition_pilot.py --evidence <path>`
only on locally collected live traces. CI fixtures do not certify concurrency.

## Roles and fallback

The adapters use one role alias each, such as `@implement`. OMP resolves the alias through `modelRoles` and applies the role-specific `retry.fallbackChains` entry when retry fallback is needed.

`advisor` is a built-in model role, configured separately from task agent overrides. Its default model is resolved from `modelRoles.advisor`.

`task.agentAdvisor.<agent>` controls whether a spawned agent receives its own OMP advisor and may also select a per-agent advisor model. When the value is `"on"`, the child session uses its resolved `modelRoles.advisor`; when an explicit model selector is configured, that selector becomes the child advisor route.

WATCHDOG should normally define advisor behavior without a `model:` field so it does not override the child session's resolved advisor routing.

## Entry routing bootstrap

OMP loads two independent project extensions from `.omp/config.yml`:

- `.omp/extensions/enforce-agent-boundaries.mjs` is hard runtime defense-in-depth for role/tool boundaries.
- `.omp/extensions/workflow-bootstrap-reminder.mjs` is behavioral orchestration hardening. It injects one hidden reminder on the first top-level `before_agent_start` event and does not select a workflow or mutate workflow state.

The bootstrap reminder requires OMP **18.3.2+**, where extension context exposes `ctx.agent` identity including task depth/top-level versus subagent information. The extension fails closed when agent identity is unavailable so it does not accidentally inject top-level routing guidance into a child agent.

The authoritative routing policy is [`WORKFLOW_ROUTER.md`](./WORKFLOW_ROUTER.md):

```text
first top-level request
        |
        v
DIRECT | CLARIFICATION | WORKFLOW
                            |
                            v
                 .agents/orchestration/ORCHESTRATOR.md
```

`DIRECT` is not an alias for `wf_quick_update`. It is an entry path for explicit, bounded, sufficiently grounded work that does not need workflow lifecycle coordination. Agent ownership and mutation boundaries remain active, and scope/risk growth must escalate to clarification or a workflow before out-of-scope mutation.

The reminder latch is runtime-local rather than persisted in workflow state. Subsequent prompts in the same extension runtime are not re-injected; a fresh/reloaded runtime receives a new first-turn reminder.

Run the lightweight extension tests with:

```bash
node --test .omp/extensions/workflow-bootstrap-reminder.test.mjs
```

## Dispatch

Use exact OMP agent names in the task tool:

- `req_analyzer`
- `explorer`
- `thinker`
- `worker`
- `planner`
- `implementer`
- `tester`
- `code_reviewer`
- `uiux_designer`

Bundled OMP agents may be routed through `task.agentModelOverrides` in `.omp/config.yml`; inspect the current config instead of relying on documentation copies of those mappings.

The generic bundled `task` and `sonic` agents are disabled in the current architecture because their native write surface is broader than the project-specific ownership model. Use the nine project agents instead.

Production ownership remains explicit:

- `thinker` is read-only and advisory: independent problem reasoning, option analysis, architecture challenge, and solution review. It owns no workflow transition or final review judgment.
- `worker` independently loads context and task-relevant skills; it returns actual delta/evidence, not review/test verdicts or workflow transitions.
- `implementer` owns production code/runtime mutations; `worker` may execute only explicitly approved low-risk mechanical changes in the bounded delegated-executor contract.
- `tester` owns test-only artifacts and verification execution.
- `code_reviewer` owns review judgment.
- The main orchestrator owns workflow state, approvals, transitions, and dispatch.

Child-to-child OMP spawning is enabled **only** for `planner → explorer`, `code_reviewer → explorer`, and `implementer → explorer | worker`. Other adapters retain `spawns: []`. `task.maxRecursionDepth: 2` preserves the root → parent → nested child topology; the project nested guard enforces the shared per-parent quota, role pair and mutation boundary.

### Worker model routing

The project OMP worker uses `@worker` → `commandcode/deepseek/deepseek-v4.1-flash:max`, with retry fallback `openai-codex/gpt-6-luna:max`, no default advisor, and `spawns: []`. Verify live selector and effort availability with `omp models`; the local catalog does not guarantee provider availability.

## Bash rights by role

[`bash-policy.json`](./bash-policy.json) sets the `bash` level of external writers (items with a `TARGETS:` line) and of a `code_reviewer` started by main. Managed writers, nested agents and main keep their own rules.

| Level | Permits |
| --- | --- |
| `codegraph` | One literal `mcp__codegraph_explore` call |
| `inspect` | Also one read-only Git inspection, `cat`, `head`, `tail`, `ls`, `wc`, `grep`, `rg` or `pwd` command, without pipes, redirection, expansion or options that run programs or write files. Paths outside the checkout are allowed. |
| `full` | Ordinary `bash`, which also reaches workflow runtime state |

Shipped levels: `planner`, `worker` and `code_reviewer` `inspect`; `implementer` and `tester` `full`. Name exactly these five roles; `code_reviewer` accepts only `inspect`. At every level the host bridge stays closed. Below `full`, a command that names workflow runtime state refuses, apart from a literal CodeGraph query by a planner, implementer or worker. The exact rules are in [OMP scoped admission](../.agents/orchestration/contracts/RUNTIME_CONTRACT.md#omp-scoped-admission).

- OMP reads the file once per process. **Restart OMP after an edit.**
- If the file is missing or invalid, main shows a warning at startup and every role gets its fallback: `tester` `full`; `planner`, `implementer` and `worker` `codegraph`; `code_reviewer` only Git inspection and `pwd`. The fallback `full` still refuses a command that names workflow runtime state.
- `full` does not confine files. Such a role can change this file, which takes effect at the next start.
- `full` can read, change and delete the workflow runtime state of any worktree. Git ignores those files and cannot restore them. A `planner` may run beside a live workflow, so `full` for it lets it change that workflow's state.
- Known gap: for `code_reviewer` the older Git check comes first, so `git diff --output=x` and `git grep -O` still pass. `inspect` refuses both for the other roles.

## Playwright CLI + Skills (general-purpose browser automation)

Use Microsoft's official `@playwright/cli` (terminal-based, **no Playwright MCP server**) for web exploration, repetitive browser actions, UI/UX inspections, responsive screenshots, frontend debugging, network/console analysis, tracing, and authorized E2E verification.

Skill responsibilities are deliberately separated:

- **Official `playwright-cli` Skill** — Microsoft's command/reference documentation, installed into `~/.agents/skills/playwright-cli/` so OMP can discover it across repositories.
- **Portable `browser-automation` Skill** — `.agents/skills/self/browser-automation/SKILL.md` defines cross-harness use cases, operating loop, adaptive selection, safety and evidence. It does **not** duplicate the official command catalog or depend on OMP tools.

### One-time Windows installation (Node.js 20+)

From the repository root, run the provisioned PowerShell installer:

```powershell
& .\.omp\scripts\install-playwright-cli.ps1
```

Equivalent manual commands (run where OMP executes):

```powershell
npm install -g @playwright/cli@latest
playwright-cli --help
playwright-cli install-browser
playwright-cli install --skills=agents --global
```

The global official Skill is shared across projects. For **project-only** installation instead, run `playwright-cli install --skills=agents` in the repo root or `& .\.omp\scripts\install-playwright-cli.ps1 -ProjectSkill`. Project-installed upstream files in `.agents/skills/playwright-cli/` and transient `.playwright/` / `.playwright-cli/` are gitignored; do not commit credentials, profiles, snapshots or browser binaries.

### OMP activation

Restart OMP from this repository root after installation and verify `omp skill list` shows both `playwright-cli` (official, user-level or project-level) and `browser-automation` (OMP entrypoint `.omp/skills/browser-automation/`, which points to the portable `.agents/skills/self/browser-automation/`). Invoke explicitly via `/skill:playwright-cli` or `/skill:browser-automation` when needed, or describe a browser task in your request; the skill descriptions let OMP discover relevant capabilities.

Example direct tasks:

- Inspect an authorized local page using a fresh accessibility snapshot and summarize its DOM semantics.
- Reproduce a frontend issue, inspect console errors and failed requests, and return evidence.
- Open a staging web UI, review responsive layout at mobile/desktop widths, and capture screenshots.
- Automate an approved navigation/data-entry flow; stop before any destructive or irreversible action that was not approved.
- Execute **only the selected** E2E cases in a tester PRE/TESTING dispatch; retain canonical evidence/report semantics.

Quick CLI smoke (public, non-authenticated page):

```bash
playwright-cli -s=omp-smoke open https://example.com
playwright-cli -s=omp-smoke snapshot
playwright-cli -s=omp-smoke close
```

### Optional Jev browser decision tool

`browser_decide` (registered by `.omp/extensions/jev/index.ts`) evaluates sanitized DOM candidates with Choice + Noul and a deterministic probability gate. Outputs `READY` (revalidate DOM before acting), `NEED_ADVISOR` (reasoning recommends **new observations**, then one re-choice), or `ABSTAIN`. It cannot execute browser commands, grant authorization or narrow tester plans. Only use it for genuine low-risk ambiguity; deterministic locators remain fastest.

Offline checks: `node --test .omp/extensions/jev/browser-decision-gate.test.mjs`. Requires Jev SDK + `TYPESAFE_API_KEY` for a live judgment; see [Jev extension](./extensions/jev/README.md). No additional model routing is introduced.
Only OMP roles with an allowed terminal tool can execute browser commands. The existing runtime guard and the [bash levels](#bash-rights-by-role) still restrict `code_reviewer`, `thinker`, `uiux_designer`, `planner` and `worker`, and the role contracts still reserve test artifacts/verdicts for `tester` and production mutations for `implementer`. Installing a Skill never widens agent permissions or workflow scope; no model routing or `.omp/config.yml` changes are required.

References: [Installation](https://playwright.dev/agent-cli/installation), [official Skills](https://playwright.dev/agent-cli/skills), [CLI source](https://github.com/microsoft/playwright-cli).
### Visible browser and automatic Playwright cleanup

The tracked [`.playwright/cli.config.json`](../.playwright/cli.config.json) launches Playwright-managed **Chromium** in **headed mode** (`headless: false`). Start `omp` at the repository root and run `playwright-cli open <url>` normally; `--headed` is not necessary. To override for a process, set `PLAYWRIGHT_MCP_HEADLESS=true`. The CLI default browser profile remains in-memory.

The `.omp/extensions/playwright-runtime-cleanup.mjs` extension redirects **OMP-spawned** CLI snapshots (YAML), logs and other transient outputs into a unique directory under the OS temp folder by setting `PLAYWRIGHT_MCP_OUTPUT_DIR`. It removes that owned directory after a settled top-level agent turn and again on OMP session shutdown. It starts no shell commands and never deletes user-configured external output directories. Regular OMP-driven Playwright commands therefore should not create new `.playwright-cli/` files in the repository.

**Always close your own named browser session** using `playwright-cli -s=<session> close` before returning (including error paths). The extension cleans transient files, not running browser processes; abrupt process termination cannot guarantee cleanup. If screenshots, traces or test evidence must be retained, explicitly save them to the approved **non-temporary** evidence directory before ending the agent turn. Canonical evidence paths are never removed by this extension. Avoid `close-all` / `kill-all` when another agent may have sessions.

Old `.playwright-cli/` files left by previous runs or from manual terminal use are not automatically deleted. After closing sessions that own them, inspect for evidence to retain before manually removing that folder. Commands invoked directly in a separate terminal outside OMP still use the tracked headed config from the project root, but not the OMP lifecycle cleanup.

Validate lifecycle behavior without a browser:

```bash
node --test .omp/extensions/playwright-runtime-cleanup.test.mjs
```
## Verification checklist

- `omp config get modelRoles --json`
- `omp config get retry.fallbackChains --json`
- `omp config get modelRoleStorage --json`
- `omp config get task.agentModelOverrides --json`
- `omp config get task.agentAdvisor --json`
- `omp models`
- Start a fresh `omp` session from the project root (`.`); verify the task tool lists the nine project agents and the resolved model badge shows the expected role model on spawn.


## TypeSafe AI / Jev

Jev is integrated as a project-local decision tool, not as an OMP `modelRole`.

- Canonical upstream skill copy: `.agents/skills/community/typesafe-ai/`
- OMP skill entrypoint: `.omp/skills/typesafe-ai/SKILL.md`
- Runtime extension: `.omp/extensions/jev/index.ts`
- SDK dependency: `@typesafe-ai/sdk@0.7.0`
- Runtime credential: `TYPESAFE_API_KEY`

Install the extension dependency once per checkout:

```bash
npm install --prefix .omp/extensions/jev
```

Then export `TYPESAFE_API_KEY` before starting OMP. The extension registers `jev_judge`, `jev_judge_batch`, `browser_decide` and the experimental `jev_image_judge` / `jev_image_judge_batch`; the text tools expose TypeSafe's `choice`, `noul`, and `score` primitives.

Keep semantic judgment in Jev and workflow/execution policy in code or the orchestrating agent. Prefer narrow questions and review thresholds/questions as repository-owned constants when a use case becomes stable.

## Nested subagent delegation — OMP first

- Allowed: planner → explorer, code_reviewer → explorer, and implementer → explorer/worker. Each parent has **2 total active/reserved children**, shared across types. Third spawn is rejected. Root orchestrator dispatch remains unchanged.
- A nested task includes a standard five-section prompt and the JSON envelope documented at `.agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md`. Actual source requirements/review scope are mandatory. Planning artifacts need not exist before an explorer gathers evidence.
- With OMP `task.batch: true`, invoke `task` as `{ context: "<shared background>", tasks: [{ name, agent, solutionSpace, task }] }` **even for one child**. `context` must be nonempty; `name`/`agent`/`solutionSpace`/`task` belong inside each item. Never pass a flat top-level `agent`/`task`, and never pass `task.tools`. The task name must match `delegation_id`; OMP prefixes the actual lifecycle `id` and spawnKey with `<parent.id>.`. Choose unique names; automatically suffixed collisions fail closed.
- Built-in tool permissions come from `.omp/agents/<role>.md`; `task.tools` refers only to eval-kernel-defined custom tools. Passing `tools: [read, grep, glob, bash, yield]` causes the native `Unknown eval tool(s)` error. The nested guard rejects any `task.tools` to fail with a targeted policy message. The existing `tool_call` guard continues to enforce the dispatch mutation boundary.
- `mutation_boundary.write_intent: none` is recommended. For authorized `support_artifacts`, writes are restricted to `.agents/orchestration/runtime/nested-support/<delegation_id>/`; directory and output path ancestors are checked for symlinks before creation/writes, and the parent remains responsible for baseline/isolation evidence and postflight.
- Slot release normally requires a matching terminal event on OMP `task:subagent:lifecycle`. A synchronous `task` error with confirmed pre-launch failure can also release only its reserved slot; in-flight async jobs and unmatched/ambiguous events never free slots. Exceeding two slots consumes/rejects that attempt rather than queueing it. Nested exploratory shell is read-only inspection.

Static validation:

```bash
node --test .omp/extensions/nested-delegation-guard.test.mjs
python .agents/scripts/validate_agent_contracts.py
```

**Live OMP verification deferred by user:** parent identity, spawnKey-to-lifecycle-ID, event bus delivery, error/cancellation/revival recovery and concurrent write isolation remain unverified. These changes are a reviewable implementation candidate, **not yet a certified runtime guard**. To roll back, restore planner, code_reviewer and implementer adapters to `spawns: []`, `maxRecursionDepth: 1` and remove the nested guard extension registration. Claude/Codex changes are deferred.

For implementer → worker, read-only tasks use `ownership: read_only`, `write_intent: none`. Production tasks use `ownership: approved_production`, `write_intent: production`, with an existing orchestrator-issued worker dispatch JSON, current runtime state JSON, exact approved worker_scope/allowed paths, four current planning artifacts, baseline and approval. The nested guard reuses `.agents/scripts/validate_subagent_dispatch.py` before spawn and rechecks before file mutation. Production nesting fails closed if Python or authoritative dispatch evidence is missing. The implementer retains implementation ownership, actual-diff review and final handoff; worker cannot delegate further.
