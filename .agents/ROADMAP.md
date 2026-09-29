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

## Batch 6 — Validator regression and negative-fixture tests

Goal: prove both contract validators reject known-invalid contracts for the intended reason, not merely that the current repository passes.

Implementation:
- both validators accept `--root <repository>` so tests can validate isolated fixture trees without mutating the working repository;
- tests copy the minimal current contract tree into a temporary directory, mutate one invariant, and invoke the real validator CLI through `subprocess`;
- every negative case asserts a specific failure message;
- CI runs the regression suite before validating the real repository.

Covered agent-contract cases:
- valid contract baseline;
- missing runtime adapter;
- orphan runtime adapter;
- missing referenced playbook;
- orphan playbook;
- read-only Codex sandbox drift;
- read-only Claude tool-deny metadata drift;
- missing Claude boundary-hook wiring.

Covered workflow-contract cases:
- valid contract baseline;
- missing detailed state section;
- `Allowed events` / transition-table drift;
- invalid transition target;
- unreachable state;
- approval guard without explicit user approval;
- implementer bypassing `TESTING`;
- passing tests bypassing reviewer;
- malformed runtime-state template JSON;
- runtime-template initial-agent inconsistency.

## Next candidates

### P1 — Runtime enforcement parity for Codex and OMP

Claude currently has the strongest direct runtime guard through `PreToolUse`. Investigate current Codex/OMP capabilities and add equivalent hard enforcement for read-only roles and scoped writers where the runtime exposes stable hook/sandbox/tool-policy primitives.

Constraints:
- do not emulate unsupported hooks with brittle shell wrappers;
- retain orchestrator post-run mutation-boundary validation as defense in depth;
- keep runtime-specific enforcement metadata separate from canonical behavioral instructions.

### P2 — Machine-readable runtime-state schema

After the Markdown validator is stable, consider a JSON Schema or equivalent machine-readable schema for persisted runtime-state **instances**. Keep Markdown workflow definitions authoritative unless a clear runtime engine use case justifies migrating the definitions themselves.

Potential scope:
- validate persisted runtime state before resume/transition;
- version runtime-state schema independently from workflow prose;
- enforce common metadata/approval/testing shapes;
- support migration tooling between schema versions.

Avoid introducing a workflow engine or code-generation step until there is a concrete runtime need.
