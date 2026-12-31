# CodeGraph access implementation plan

**Goal:** Restore [the two narrow exceptions](spec.md) through the configured OMP hook chain. Use existing Node ESM guards, native child identity, filesystem checks and inventory. No new dependency, file, config or runtime state.

`guardWrite` asks `scopes.guard` before the generic URI bypass. Today the latter routes messages as files and rejects every non-tester shell call. The next loaded hook independently rejects worker bash. A broader MCP classification or change to `isAllowedWorkerBash` would also affect nested workers. Keep the new decision with the existing scoped child map, not a second grant or a model-supplied flag.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-005","REQ-006","REQ-007"],"paths":[".agents/scripts/knowledge-scope-guard.mjs"],"symbols":["currentChild","createScopeGuard","guard","validateDeclared","route"],"intent":["Share a narrow external CodeGraph decision with the worker hook. Recognize plain Main messages before file routing. Preserve all other target checks. Give scoped failures specific remedies."]},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-001","REQ-003","REQ-006"],"paths":[".agents/scripts/knowledge-core-task-guard.mjs",".omp/extensions/enforce-agent-boundaries.mjs"],"symbols":["guardWrite","fail","enforceAgentBoundaries","evaluateToolCall"],"intent":["Keep bridge denial first. Surface actionable scoped denials without changing the generic main or managed suffix. Use the shared decision only at the loaded external worker bash boundary. Keep reviewer inspection limits and give read-only users a remedy."]},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-007"],"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/agent_instructions/implementer.md",".agents/domain/harness/core-admission.md",".agents/domain/index.md"],"symbols":["OMP scoped admission","Indexed codebase synchronization","harness.core-admission"],"intent":["Replace blanket shell and direct-access claims with the spec exceptions, preserved REQ-004 access, live versus revalidated pin distinction, server-default assumption, possible index refresh and unchanged file authority.","For declared external OMP implementers only, rely on automatic refresh and use the permitted query without sync before and after edits, or obtain current results from main. Preserve managed and other runtime rules.","Summarize the invariant and link the contract and plan from capability history. Append only the three source mappings below."]},
  {"id":"CHG-004","action":"inspect","requirement_refs":["REQ-004"],"paths":[],"symbols":["isAllowedWorkerBash","evaluateNestedWorkerTool","evaluateNestedExplorerTool","bridgeDenied"],"intent":["Preserve managed and nested routing, support profiles, tester shell and bridge precedence. Do not edit nested-delegation-guard.mjs or broaden standalone classifiers."]}
]}
```

## Integration decisions

- Export one narrow decision from scope for both hooks. Use the actual `currentChild` pin (physical root, native ID, session, depth 1, matching role, live row). Distinguish not applicable from denied. Never let an invalid pinned call fall through to managed or generic URI handling. The core path alone runs `child.validate(ctx)` before admitting a recognized query, including help; keep existing creation suspension and revoke-on-inventory-failure semantics. The loaded boundary checks the live pin and same request policy for worker bash only, after bridge denial and never with a delegated workspace. Do not repeat the Python inventory in that second hook. No cached decisions, role-only bypass, token in tool input or change to the standalone worker allowlist.
- Parse the original command with a closed, fully consumed literal grammar, not `shellSegments` (drops comments and quoting), a prefix match or a shell. Use a simple scan or anchored tokens, bare word alphabet limited to letters, digits and literal `_./:@,+-` characters; quote more complex values. Reject controls, double-quoted expansion or ambiguous backslashes; use forward slashes or single quotes for Windows paths. Never execute, rewrite or log payloads. Both transports share project validation.
- Use the physical pinned root, platform-aware component boundaries and existing `runtimeRef`/path protections. Check directory and index components, including junctions; reject ambiguous Windows aliases and unsafe links, and fail closed on inspection errors. Walk upward only to the pinned root, not past an unsafe nearer index. For omitted/null paths check the root index without binding the server default. `checked` expects a file leaf, not a directory; `runtimeHit(...,true)` also rejects ancestors of runtime, including the root. Do not apply those file-only checks directly to the root directory. Preserve `mapTargets` and ordinary declarations, including eligible declared `.codegraph/**` files. Grant no new or undeclared file authority.
- Match the exact message envelope before `route`, after live identity, with no second destination (`rename`, `edits`, `input` included). Deny malformed or other device calls whole. Keep `read-only agent`, `main host operation`, target and conflict reasons; name `bash` and the attempted CodeGraph tool for malformed invocations. Suggest `--query` for JSON, omitting/correcting projectPath for a bad path, asking main for index/results or corrected scope, or plain `write` to `agent://Main`. Do not advise readers to use a forbidden writer route. Keep `fail` defaults for unrelated callers.
- The contract must preserve direct explore for nested workers and explorers and main-started explorers and `req_analyzer` agents, even under `write_intent: none`. Revocation removes the pin, not existing unpinned direct MCP or URI routes. Refuse `codegraph sync` as another executable, not `sync` as query text.

```yaml
preparation_targets: []
no_preparation_rationale: Existing native lifecycle fixtures and loaded tool hooks expose all verdicts before implementation; no scaffold or cleanup is needed.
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
    sources: [.omp/extensions/enforce-agent-boundaries.mjs, .omp/extensions/enforce-agent-boundaries.test.mjs, .agents/agent_instructions/implementer.md]
    tasks: [TASK-002]
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.agents/scripts/knowledge-core-task-guard.mjs]
    note: The shared core guard changes scoped tool responses only; authenticated host recovery and native callback routing stay unchanged.
```

Deliver [one implementation unit](tasks.md) after PRE. Implementer supplies `node --check` exit 0 for each changed `.mjs` production file and documentation evidence before [fresh testing](verification-plan.md). Release both hooks together. Restart OMP from the checkout root at a settled frontier; a running host keeps its old guard. To roll back, restore the guard, contract, knowledge and related test changes together and restart. No migration or index deletion.
