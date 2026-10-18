# Spec — Implementer project-gate bootstrap

## Source and objective

Normalize the approved source plan [`../2026-10-14-implementer-project-gate-bootstrap.md`](../2026-10-14-implementer-project-gate-bootstrap.md) (baseline SHA-256 `2e080598d172ccd27e9771824cae74a809de60859860c67456909a1e77854aab`) without redesigning its accepted architecture.

An enabled runtime must make the applicable project bootstrap available to a spawned `implementer` before its first action. The child still independently resolves the authoritative gate, referenced instructions, and deeper scope under `CONTEXT_GATE.md`. Skills remain orchestrator suggestions that the implementer evaluates and reports.

## Requirements

- **R-BOOT-01 — Delivery:** Each enabled runtime delivers bootstrap context to a confirmed child `implementer` before its first action.
- **R-BOOT-02 — Content identity:** Bootstrap metadata identifies the selected bootstrap gate by path and SHA-256. `context_preflight.authoritative_gate` remains independently resolved and may differ. Compact `delivery_mode: read_original` is the default; full inline content is optional only below a verified hard cap and is never truncated.
- **R-BOOT-03 — Role and fallback:** Non-implementers receive no implementer bootstrap. Unknown role or invalid payload is diagnostic-only. A confirmed implementer with unresolved root/gate receives a nonblocking fallback.
- **R-BOOT-04 — Workspace and discovery:** Resolve from the child workspace/worktree, preserve runtime filename/discovery rules, reject real paths outside the child repository root, and keep OMP model routing in `.omp/AGENTS.md`.
- **R-BOOT-05 — OMP lifecycle:** OMP injects bootstrap/fallback once per confirmed implementer extension runtime; unknown identity does not consume the latch and a new runtime receives a fresh latch.
- **R-SKILL-01 — Suggestions:** Orchestrator supplies rationale-backed advisory `skill_suggestions`; the hook does not select skills and an empty list is valid.
- **R-SKILL-02 — Decisions:** Implementer reports `loaded`, reasoned `skipped`, and `discovered_additionally`; user/project/approved-scope/skill trigger requirements remain authoritative.
- **R-COMPAT-01 — Compatibility:** Preserve permissions, approval/transitions, existing preflight ownership, and unrelated hooks. Add no write blocker, persisted session registry, dependency, or production application change.
- **R-MAP-01 — Skill-map prerequisite:** Remove or repair dangling SessionStart references to the missing skill-map generator, document the valid discovery/maintenance path, and add regression coverage for missing repository hook targets.
- **R-EVID-01 — Evidence:** Record each runtime/version as `verified`, `unsupported`, or `not_verified`, with source/trace. Register bootstrap only for `verified` runtimes; static checks do not prove child delivery.

## Settled contracts

The shared module exposes only:

```text
createProjectGateBootstrap({ runtime, role, workspace })
  -> Promise<{ status, context, diagnostic }>
```

`status` is `injected | fallback | skipped | diagnostic`; `context` and `diagnostic` are strings or `null`. The CLI reads one hook JSON object from stdin and receives `--runtime codex|claude`. Stdout is protocol JSON only, stderr is diagnostics, and fail-open fallback/skip/diagnostic exits successfully. Invocation or programming errors may exit nonzero.

Injected metadata includes `repository_root`, `runtime`, `role`, `bootstrap_gate_path`, `bootstrap_gate_sha256`, `delivery_mode: inline | read_original`, and `status`. `read_original` means full gate content was not injected; it requires the child to read the original path before acting. Inline is allowed only when a runtime-specific hard cap is verified and the complete content fits.

V1 bootstrap selection is deliberately bounded and does not emulate full authoritative instruction discovery:

- Codex: from child Git/workspace root, first non-empty `AGENTS.override.md`, then `AGENTS.md`, then repository fallback `.codex/AGENTS.md`.
- Claude: from child Git/workspace root, first non-empty `CLAUDE.md`, then repository fallback `.claude/CLAUDE.md`; production registration still requires the Claude T0 probe.
- OMP: native `.omp/AGENTS.md`; that file owns model-sensitive routing.

Nested directories, runtime-configured fallback names, references, and authoritative-gate accumulation remain the child's independent preflight responsibility.

T0 docs/source evidence confirms the Codex/Claude `SubagentStart` protocol and OMP `before_agent_start` design surface, while provider delivery remains `not_verified` for all three. Adapter code may be built and tested unregistered. Production registration requires a successful temporary-fixture probe; validators must accept an accurately deferred adapter.

## Acceptance conditions

- Every registered runtime has matching provider-backed delivery evidence and a `verified` compatibility entry.
- Builder/CLI and OMP extension behavior satisfy R-BOOT-02 through R-BOOT-05 under repository fixtures, including worktrees, nested cwd, spaces, invalid payloads, and outside-root paths.
- Skill suggestion/decision contracts satisfy R-SKILL-01 and R-SKILL-02 without creating default mandatory skill paths.
- Existing boundary tests, validators, audit, CI, permissions, and unrelated hooks remain valid.
- SessionStart commands no longer reference missing repository scripts.
- The final report distinguishes implemented/verified runtimes from deferred or unsupported ones; parity is claimed only when all three are verified.

## Constraints and authorization

The user approved coordinated implementation of the source plan. This normalization narrows ambiguity and needs no duplicate scope approval. Workflow sequencing still requires the spec-first PRE baseline, implementer compile validation, final tester verification, and review. Allowed planning completion event: `plan_ready`.

No blocking question remains. Runtime-specific registration decisions wait for T0 evidence and may be deferred without weakening the shared contract.
