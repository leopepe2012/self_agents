# Implementation plan — Implementer project-gate bootstrap

## Objective and source revision

Implement the approved project-gate bootstrap from [`../2026-10-14-implementer-project-gate-bootstrap.md`](../2026-10-14-implementer-project-gate-bootstrap.md). This revision preserves its shared module, thin adapters, OMP latch, advisory skills, fail-open diagnostics, and evidence-gated enablement. It adds stable requirements, a frozen module/CLI interface, conditional wiring rules, and deterministic verification mapping.

## Material current state

- `.codex/hooks.json` and `.claude/settings.json` have only SessionStart skill-map commands that target the missing `.agents/skills/self/skills-discovery/scripts/build_skill_map.py`.
- Git history shows the generator was deliberately removed in `9cf6b13`; `.agents/skills/skill-map.md` is an ignored ~95 KB snapshot, not an authoritative catalog. Current discovery is `.agents/skills/**/SKILL.md` plus runtime catalogs, so the dangling commands should be removed.
- `.omp/config.yml` loads the boundary extension and top-level workflow reminder. `workflow-bootstrap-reminder.mjs` provides the local `before_agent_start`, hidden-message, and closure-latch pattern.
- T0 docs/source confirms Codex/Claude `agent_type`, payload `cwd`, and `additionalContext`, and OMP `ctx.cwd`/`ctx.agent` plus `before_agent_start`; installed provider delivery remains `not_verified`. Codex/Claude adapter scripts are located from config root but resolve the target gate from payload `cwd`; OMP uses `ctx.cwd`.
- Current Codex/Claude gates are about 11 KB/14 KB and exceed ordinary hook preview limits. Compact `read_original` is the default. OMP factory-latch scope still requires runtime evidence before it becomes an enabled invariant.
- The source plan is the only pre-existing workspace modification and must remain untouched by implementation normalization.

## Solution and ordering

1. **T0 capability record:** Record verified docs/source protocol, installed versions, root mapping, size/error semantics, the skill-map removal decision, and provider status `not_verified`. Do not promote docs/static evidence to delivery evidence.
2. **Spec-first PRE:** Tester creates the minimal contract baseline before production mutation. Missing planned module/extension/validator behavior must appear as an explicit assertion with `expected_red / planned_missing_contract`, never as module-not-found, missing-tool, or harness failure.
3. **Shared module and unregistered adapters:** Create `.agents/scripts/project-gate-bootstrap.mjs` with the single exported interface and CLI, plus all three adapter implementations without production registration. Resolve the child checkout and enforce real-path containment. Use the bounded bootstrap order from `spec.md` (Codex root override/root gate/catalog fallback; Claude root gate/catalog fallback; native OMP gate), calculate UTF-8 SHA-256, default to compact `read_original`, and keep stdout protocol-clean. This selector supplies an entrypoint only; the child resolves nested/configured authoritative instructions. OMP includes the desired role filter/latch behavior for direct tests while its runtime scope remains unverified.
4. **Probe then register:** Tester exercises each unregistered adapter through a temporary fixture/probe hook with a 180-second attempt timeout, at most two attempts per runtime, and a 20-minute total live-probe budget. A successful probe records `verified`; implementer then adds production registration and tester repeats a production-wiring probe. Missing runtime/credentials or two repeated failures leaves `not_verified` and unregistered; confirmed lack of capability records `unsupported`.
5. **Contracts and skills:** Update canonical preflight/implementer/dispatch/runtime contracts for bootstrap-vs-authoritative gate, advisory suggestions, skill decisions, and evidence metadata. Preserve current transition and permission semantics.
6. **Skill-map prerequisite:** Use the smallest supported maintenance path found in T0. Remove dangling SessionStart entries if no maintained generator exists; do not recreate a generator solely to preserve an obsolete command.
7. **Validators, audit, CI:** Validate repository command targets, conditional registration against runtime status, role scoping, OMP extension registration when enabled, and compatibility provenance. Add Node tests before existing validator/audit CI steps.

## Change map

| Target | Action and intent | Ordering / invariant |
| --- | --- | --- |
| `.agents/scripts/project-gate-bootstrap.mjs` | Create shared builder and Codex/Claude CLI. | After T0/PRE; one public export; no writes/state/dependency. |
| `.codex/hooks.json`, `.claude/settings.json` | Remove dangling SessionStart target; add SubagentStart registration only after the unregistered adapter passes its temporary probe. | Preserve all valid hooks; locate script from config root and resolve gate from payload `cwd`. |
| `.omp/extensions/project-gate-bootstrap.mjs`, `.omp/config.yml` | Create hidden implementer adapter; wire it only after temporary runtime probe verifies child factory/latch behavior. | Reuse shared builder and `ctx.cwd`; keep routing in `.omp/AGENTS.md`; preserve existing extensions. |
| `CONTEXT_GATE.md`, `implementer.md` | Define injected bootstrap consumption, independent authoritative resolution, and `skill_decisions`. | Bootstrap evidence alone never completes preflight. |
| `DISPATCH_CONTRACT.md`, `RUNTIME_CONTRACT.md` | Add advisory `skill_suggestions` and normalized evidence/status fields. | No transition, approval, or mutation-boundary change. |
| `RUNTIME_COMPATIBILITY.md`, `runtime-compatibility.json` | Record sources, versions, statuses, size/error semantics, probes, and re-probe triggers. | Registration and validator expectations derive from status. |
| Agent/runtime validators and their Python tests | Detect missing repository command targets and status/wiring drift. | Deferred runtime absence is valid; verified runtime absence is failure. |
| `.agents/tests/project-gate-bootstrap.test.mjs` | Test builder/CLI behavior and discovery/containment. | Tester-owned baseline/final artifact. |
| `.omp/extensions/project-gate-bootstrap.test.mjs` | Test OMP filter/latch/fallback. | Created only with or before OMP adapter contract; no provider needed. |
| `.github/workflows/agent-contracts.yml` | Run new Node tests before validators/audit. | No new dependency. |

## Compatibility, rollout, and rollback

`verified` is the enablement gate, not a documentation label. Static unit/audit success cannot promote a runtime. Oversized gates use `read_original`; delivery evidence must show that the instruction reaches the child and the original is resolved before its first action.

Roll out each runtime independently after its temporary adapter probe, then confirm production wiring. Roll back a runtime by removing its registration and marking the capability deferred; retain the adapter tests and independent SessionStart dangling-target repair. No data cleanup is required.

## Validation and done

Verification is defined in [verification-plan.md](verification-plan.md). Implementation is done when the shared contract passes, every registered adapter has provider evidence, deferred runtimes are represented consistently, existing boundary/contract checks pass, compile/static validation is recorded, final tester evidence covers selected obligations, and review has no blocking finding.

Primary residual risk: context availability does not prove semantic compliance with every project rule; existing review and behavioral checks remain necessary.
