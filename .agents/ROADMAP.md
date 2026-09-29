# Agent Architecture Roadmap

This file records architectural hardening work for the shared agent/runtime system. It is a planning note, not an executable instruction source.

## Completed baseline

- **Batch 1 — Approval and remediation scope gates:** centralized approval ownership in the orchestrator and made remediation scope expansion explicit.
- **Batch 2 — Context preflight and mutation boundaries:** added preflight receipts, post-run ownership validation, and Claude read-only runtime hardening.
- **Batch 3 — Runtime catalog parity and agent contract validation:** added `thinker` parity, cross-runtime structural validation, and CI.
- **Batch 4 — Source trust and conditional instructions:** added evidence/control-plane separation, conditional analysis/review playbooks, and risk-based documentation/comment policy.
- **Batch 4 extension — Review depth:** added business-logic/behavioral-flow and project-convention/clean-code review playbooks.

## Batch 5 — Workflow/state-model contract validation

Goal: detect orchestration drift before workflow execution.

The validator should keep Markdown as the authoritative human-readable workflow format while checking:

- orchestrator workflow catalog ↔ workflow directories;
- `WORKFLOW.md` workflow identity ↔ `state-model.md`;
- state table ↔ detailed state sections;
- initial and terminal state validity;
- per-state `Allowed events` ↔ transition-table parity;
- transition source/target existence, non-empty guards, duplicate rows, and graph reachability;
- approval-state ownership and explicit-user approval guards;
- production mutation routing through tester verification before review/completion;
- `tests_passed` routing to a reviewer-owned state;
- runtime template workflow name, initial state/agent, common metadata, approval/testing sections, and compile/test/review artifacts.

CI runs this validator together with the agent contract validator.

## Next candidates

### P1 — Runtime enforcement parity for Codex and OMP

Claude currently has the strongest direct runtime guard through `PreToolUse`. Investigate current Codex/OMP capabilities and add equivalent hard enforcement for read-only roles and scoped writers where the runtime exposes stable hook/sandbox/tool-policy primitives.

Constraints:
- do not emulate unsupported hooks with brittle shell wrappers;
- retain orchestrator post-run mutation-boundary validation as defense in depth;
- keep runtime-specific enforcement metadata separate from canonical behavioral instructions.

### P1 — Validator regression and negative-fixture tests

Add deterministic tests for both validators using minimal fixture repositories/contracts. Cover at least:

- missing/orphan runtime adapter;
- missing/orphan playbook;
- wrong read-only sandbox/tool metadata;
- missing hook wiring;
- workflow missing state or state section;
- allowed-event/transition mismatch;
- invalid transition target;
- unreachable state;
- approval guard without explicit user approval;
- implementer bypassing TESTING;
- `tests_passed` bypassing reviewer;
- malformed or inconsistent runtime template.

The tests should prove that known-invalid contracts fail for the intended reason, not merely that the current repository passes.

### P2 — Machine-readable runtime-state schema

After the Markdown validator is stable, consider a JSON Schema or equivalent machine-readable schema for persisted runtime-state **instances**. Keep Markdown workflow definitions authoritative unless a clear runtime engine use case justifies migrating the definitions themselves.

Potential scope:
- validate persisted runtime state before resume/transition;
- version runtime-state schema independently from workflow prose;
- enforce common metadata/approval/testing shapes;
- support migration tooling between schema versions.

Avoid introducing a workflow engine or code-generation step until there is a concrete runtime need.
