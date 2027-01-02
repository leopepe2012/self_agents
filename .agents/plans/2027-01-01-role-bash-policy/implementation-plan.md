# Role bash policy implementation plan

Implement [the spec](spec.md) in the existing Node/Bun ESM hooks. Keep pin evidence in scope, not in the configuration.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"create","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".omp/bash-policy.json",".agents/scripts/omp-bash-policy.mjs"],"intent":["Ship the five settings; load and validate one snapshot. Move both classifiers with their private dependencies unchanged; add the inspect check and refusal formatting here."]},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".agents/scripts/knowledge-scope-guard.mjs",".agents/scripts/knowledge-core-task-guard.mjs",".omp/extensions/enforce-agent-boundaries.mjs",".omp/extensions/advisor-reconciliation-gate.mjs"],"intent":["Apply the same decision at both hooks, retain independent checks and show fallback at main session_start."]},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".omp/README.md",".omp/AGENTS.md",".omp/agents/code_reviewer.md",".agents/agent_instructions/README.md",".agents/agent_instructions/implementer.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/domain/harness/core-admission.md",".agents/domain/index.md"],"intent":["Add short README settings, fallback, restart and reviewer caveat. Update OMP scoped admission, Git-only reviewer descriptions, DIRECT tester execution (needs full) and external implementer sync exception (only when restricted). Update core-admission rules, entry points, plan history and registry."]}
]}
```

1. Resolve `../../.omp/bash-policy.json` from the module's `import.meta.url`. At import use `node:worker_threads` environment data keyed by absolute file path: undefined means unseen, store raw text or null even on read failure. Validate the whole object. Fallback: planner/implementer/worker `codegraph`, tester `full`, reviewer `inspect` limited to legacy Git/pwd. Use the gate's `visible` at main `session_start` (UI warning or console, no advisor record). Include fallback and cause in each affected refusal; retain bridge, runtime, index and live-pin remedies. Do not show query usage for other executables.
2. Re-export `isSafeInspectionBash` and `isAllowedWorkerBash` from the boundary; importing the new leaf from scope avoids a cycle. Split direct MCP from `child.query`. Replace `pinnedQuery` with a shared pinned bash decision used by `guardPinned` and `boundaryToolCall` after `bridgeDenied`. Verify `requireCurrent` in both; only core runs `child.validate(ctx)` before granting bash. Recheck the same request for a live nondelegated worker, returning on success even at full. Denial never falls through; no pin or delegated workspace keeps today's worker checks. Share the core `mainEffect` → `shellRuntime` check with role and checkout instead of hardcoding tester.
3. For planner, implementer and worker first preserve exactly today's `exploreShell` + `requireIndex` success (help skips index), before scanning query text as paths. At codegraph require this exact form with old fields; a tester also needs `shellRuntime`. At full any other input, including failed query recognition/index, takes ordinary tester bash with `shellRuntime`, not a new syntax or index restriction. Tester full always takes that route. At inspect check the envelope below and `shellRuntime` for all remaining calls; CodeGraph must pass the unchanged command grammar and index check, not fall through to a view.
4. Keep the unpinned reviewer route in `boundaryToolCall`: after bridge denial accept `isSafeInspectionBash(command)` first, unchanged, without field or runtime filtering. Only for depth-one reviewers with valid policy, check remaining calls as inspect using `attachedCoreRoot(ctx)` and the same core runtime and scope index checks. Expose the existing checks through core for the boundary; no synthetic pin or scope-to-core import. Fallback and nested callers gain nothing.
5. For inspect require spec fields (`cwd` physical directory at/below root, not a sibling or escaping link). For Git/views match the entire input: bare command, then space-separated words. Each word consists of one or more adjacent `shellWord` fragments: single-quoted, double-quoted without expansion or bare. Allow `=` (as in `checkpointCommand`), `~`, `^`, `%` and, subject to the following rule, `*` in bare fragments too. For Git and `rg` under `inspect`, refuse an unquoted `*` in a word starting with `-` or `*` unless a standalone `--` has already appeared: the shell expands it after the check, so `git diff --out*` can become `git diff --output=x`. Allow `*` after another literal prefix (`rg x src/*.js`), after `--` (`git diff -- *.js`) and in quotes (`rg -g '*.js' x`); other views keep unquoted `*` (`cat *.md`), and legacy `code_reviewer` Git accepts stay unchanged. The tester covers these cases for planner and worker under VP-002 and PRE-O-002. Reject controls everywhere. Outside single quotes, reject `$`, backticks, backslashes and `!` as `shellWord` does. Reject braces and shell composition or redirection characters only outside any quotes. Leave CodeGraph grammar unchanged. Strip quotes and join each word's fragments before checking refused options, including `=value` forms: `--include='*.js'` and `--format="%h %s"` work but `rg "--pre"=sh x` fails. Git must also pass `isSafeInspectionBash` on the raw text, so even a quoted `|` fails. Refuse Git `-C`, `--git-dir`, `--work-tree`, `--paginate`, `--output`, `--ext-diff`; for `git grep` also `--open-files-in-pager` including abbreviations and `O` in short clusters with attached values. For `rg` refuse `--pre`, `--hostname-bin`, `--search-zip` and clustered `z`. No extra option restrictions for other views. Do not inherit worker build commands.

```yaml
preparation_targets: []
no_preparation_rationale: Loaded hooks expose all verdicts and tests can dynamically import the new module; no scaffold or cleanup is needed.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: .agents/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: .agents/domain/harness/core-admission.md
    operation: extend_sources
    sources: [.agents/scripts/omp-bash-policy.mjs, .omp/bash-policy.json, .omp/README.md, .omp/AGENTS.md, .omp/agents/code_reviewer.md, .agents/agent_instructions/README.md]
    tasks: [TASK-002]
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.agents/scripts/knowledge-core-task-guard.mjs]
    note: Shell admission does not change host authentication or native callback recovery.
  - capability: harness.advisor-reconciliation
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.omp/extensions/advisor-reconciliation-gate.mjs]
    note: The startup warning neither enrolls workflows nor changes advisor evidence.
```

Deliver [the hooks and policy together](tasks.md); [verification](verification-plan.md) is separate. Activation or rollback (restore the prior set) needs a later operator restart.
