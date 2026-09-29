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

## Batch 7 — Runtime enforcement parity for Codex and OMP

Goal: strengthen runtime-level role boundaries without inventing unsupported or heuristic path policies.

Implementation:
- Codex `code_reviewer` uses `sandbox_mode = "read-only"` and returns the complete review through the handoff instead of persisting workspace report files. `planner` deliberately remains `workspace-write` because planning-document persistence is a canonical capability.
- OMP `code_reviewer` omits `edit/write`; a project extension intercepts `tool_call` and restricts reviewer `bash` usage to read-only Git inspection commands plus `pwd`. OMP `planner` deliberately retains `bash/edit/write` as a scoped planning-document writer.
- The OMP extension also fail-closes accidental `bash/edit/write` exposure for canonical read-only roles.
- OMP project config explicitly loads the extension so it applies to child sessions.
- Tester and implementer remain write-capable because their canonical roles require test/production mutation. Exact approved-path boundaries remain enforced by the orchestrator's pre/post workspace baseline validation rather than by brittle filename heuristics.
- Agent-contract validation and regression tests verify Codex reviewer return-only sandboxing, preservation of planner write scope, OMP reviewer return-only tool surfaces, and extension wiring. The OMP guard has direct Node behavior tests.

Runtime ceiling:
- Codex workspace-write sandboxing protects the workspace boundary but does not provide a per-agent project-file ownership schema that can distinguish planner/tester/implementer-owned paths generically.
- OMP can intercept tools by role, but the approved test/production path set is workflow-instance data, not static adapter metadata. Batch 7 therefore does not guess test paths from filenames.

## Batch 8 — Machine-readable runtime-state schema

Goal: make persisted workflow state structurally and semantically verifiable without replacing the Markdown workflow definitions or introducing a workflow engine.

Implementation:
- JSON Schema Draft 2020-12 is used for runtime-state instances.
- `.agents/orchestration/runtime-state.common.schema.json` defines the shared lifecycle envelope, metadata, approval, testing, execution, and history shapes.
- Each `wf_*` directory owns a `runtime-state.schema.json` that composes the common schema and constrains workflow identity, legal states, legal agents, and required workflow-specific sections.
- Runtime-state instances carry `runtime_schema_version: 1`, versioned independently from each Markdown state model's `schema_version`.
- `validate_runtime_state.py` is dependency-free and validates the JSON Schema subset used by this repository, schema/state-model parity, embedded runtime templates, and optionally persisted instances supplied with `--state`.
- Persisted-state validation additionally checks current-state ownership, approval-gate alignment, terminal status, non-empty workflow IDs, and materialized `metadata.updated_at`.
- The orchestrator validates initialized state before first persistence, validates persisted state before resume, and revalidates after transitions before persistence/dispatch.
- Runtime persistence is standardized on JSON under `.agents/orchestration/runtime/<workflow_id>.json`.
- Regression tests cover valid templates/instances, missing schemas, schema enum drift, runtime schema version drift, missing persistence identity/timestamps, active-agent mismatch, approval mismatch, and terminal-status mismatch.

Non-goals:
- Markdown workflow/state-model definitions remain authoritative.
- No workflow engine or generated state model is introduced.
- Runtime schemas intentionally leave workflow artifact payloads extensible; they enforce the lifecycle envelope and workflow baseline rather than pretending all agent-output shapes are stable.
- Schema-version migration tooling is deferred until a second runtime schema version is actually needed.

## Batch 9 — End-to-end workflow lifecycle smoke tests

Goal: verify that the documented orchestrator lifecycle, transition tables, runtime-state persistence, and runtime-state validation work together across complete workflow paths.

Implementation:
- `.agents/tests/workflow_smoke_harness.py` is a test-only lifecycle simulator. It reads the authoritative Markdown state model and transition table, materializes the embedded runtime template, applies a selected legal transition, persists JSON state, and invokes `validate_runtime_state.py` after initialization and every transition.
- The harness does not evaluate natural-language business guards. Smoke tests explicitly declare whether the selected guard is satisfied; transitions whose guard requires `explicit_user` also require an explicit `user_approved=True` signal.
- Multi-target events require an explicit target so the harness cannot guess between guarded alternatives.
- Every transition updates `previous_state`, `current_state`, `active_agent`, `approval.required`, lifecycle `status`, `history`, and `metadata.updated_at` before validation.
- Resume tests validate persisted state before loading it into the lifecycle harness.

Smoke coverage:
- feature-development happy path through planning, approval, implementation, testing, code review, and completion;
- bug-resolution full-planning happy path through implementation, testing, review, and completion;
- code-review remediation path through remediation approval, implementation, testing, re-review, and completion;
- blocked/resume lifecycle;
- explicit user approval enforcement;
- unsatisfied-guard rejection;
- illegal transition rejection without state mutation;
- ambiguous multi-target transition rejection;
- `IMPLEMENTATION -> CODE_REVIEW` bypass rejection;
- `TESTING -> COMPLETED` bypass rejection;
- terminal-state transition rejection;
- valid persisted-state resume and continuation;
- corrupted persisted-state rejection before resume;
- transition-history and timestamp bookkeeping.

Non-goals:
- The smoke harness is test-only and is not a production workflow engine.
- It does not infer whether natural-language transition guards are true.
- It does not dispatch real agents or mutate production/test artifacts.

## Batch 10 — Runtime compatibility/capability audit

Goal: detect drift between repository enforcement assumptions and the evolving Claude Code, Codex, and OMP runtime surfaces without making CI depend on all external runtimes being installed.

Implementation:
- `.agents/runtime-compatibility.json` records the audited runtime capabilities, public upstream sources, stable CLI probes, manual provider-backed probes, and review date.
- `audit_runtime_compatibility.py` performs a required static audit of Claude hook wiring/agent identity usage, Codex role sandbox profiles, OMP extension/tool surfaces, and child context-gate contracts.
- Optional `--live` probes installed `claude`, `codex`, and `omp` executables for version/help compatibility. Missing runtimes warn; `--strict-live` makes them required for workstation verification.
- Machine-readable `--json` output is available for automation.
- Claude's existing boundary-hook unit test is now part of CI.
- The legacy OMP config test is refreshed: it covers all eight project agents, derives active model-role expectations from `.omp/config.yml`, understands reviewer return-only/planner writer profiles, and skips its live portion when OMP is not installed.
- Provider-backed child behavior remains an explicit manual probe because version/help checks cannot prove subagent hook inheritance, effective sandboxing, or context-gate execution.

Compatibility policy:
- Static repository compatibility is a CI gate.
- External runtime installation/version pinning is not a CI requirement.
- Upstream capability sources should be re-reviewed after material runtime upgrades; the audit warns when the recorded source review is older than 120 days.
- Do not replace stable documented runtime APIs with shell-wrapper emulation when a capability disappears; fail the audit and reassess the integration.

## Future candidates

- Add explicit runtime-state migration tooling when `runtime_schema_version` first needs to advance.
- Tighten history-entry schema once transition-history payload shape is stable enough to standardize.
