# Tasks — Implementer project-gate bootstrap

- [x] **T0 — Protocol and prerequisite evidence** (`R-BOOT-04`, `R-MAP-01`, `R-EVID-01`; `VP-005`, `VP-006`): record verified docs/source protocol, installed versions, payload/ctx cwd mapping, size/error behavior, generator deletion, filesystem skill discovery, and provider status `not_verified` for all three runtimes. Dependency: none.
- [x] **T1 — PRE contract baseline** (`R-BOOT-02`–`R-BOOT-05`, `R-MAP-01`; `VP-001`, `VP-002`, `VP-005`): tester creates the minimal behavior-first baseline described in `verification-plan.md`. Expected missing contracts use explicit assertions classified `expected_red / planned_missing_contract`. Dependency: plan ready; before production mutation.
- [x] **T2 — Shared bootstrap and unregistered adapters** (`R-BOOT-02`–`R-BOOT-05`, `R-COMPAT-01`; `VP-001`, `VP-002`): implement the frozen shared interface/CLI and all three adapters without production registration; default to compact `read_original`, and test OMP role/latch behavior directly. Dependency: T0, T1 baseline ready.
- [x] **T3 — Temporary probes and conditional registration** (`R-BOOT-01`, `R-COMPAT-01`, `R-EVID-01`; `VP-006`, `VP-007`): tester probes each unregistered adapter through a temporary fixture; verified runtimes are then registered by implementer and probed again through production wiring. Unsupported/not_verified runtimes remain unregistered. Preserve unrelated hooks. Dependency: T2.
- [x] **T4 — Contracts and skill handoff** (`R-SKILL-01`, `R-SKILL-02`, `R-COMPAT-01`; `VP-003`, `VP-004`): update canonical preflight, implementer, dispatch, runtime, and compatibility documents/manifests. Dependency: T0 status decisions.
- [x] **T5 — Skill-map and validation hardening** (`R-MAP-01`, `R-EVID-01`; `VP-005`, `VP-006`): remove/repair dangling SessionStart commands; extend validators/audit/tests so missing repository targets and status/wiring drift are deterministic failures while valid deferral passes. Dependency: T0.
- [x] **T6 — CI and implementer validation** (`R-COMPAT-01`; `VP-001`–`VP-006`): wire new Node tests into CI, run focused tests/validators/audit and `git diff --check`, then return compile/static evidence plus documentation/comment assessment. Dependency: T2–T5.
- [x] **T7 — Final tester phase** (all requirements; `VP-001`–`VP-007`): perform one consolidated assessment/amendment batch, execute selected fresh checks, run provider probes only for enabled runtimes, and return requirement-mapped evidence/gaps. Dependency: T6.
- [x] **T8 — Review and completion** (all requirements): review the production/test/config delta, remediate only approved findings through the correct owner, and write the requirement-based final report. Dependency: T7 passed.

The orchestrator owns task status and evidence references. Planner owns any change to requirements or solution decisions. The planning handoff event is `plan_ready`; the user's existing approval covers this normalized scope, but PRE remains mandatory.


## Coordination evidence

- T0: `exploration.md`; protocol/source findings only, provider delivery remains `not_verified`.
- T1: `.agents/orchestration/runtime/implementer-bootstrap-20261018-pre-test-report.md` and base-spec manifest; `baseline_ready`, not final verification evidence.
- T2/T4/T5/T6: implementer dispatched after PRE; T3 temporary provider probes assigned tester in parallel preparation.
- T2-T6 completed: shared CLI/OMP adapter, OMP-only registration, advisory skill contracts, dangling hook removal, validators and CI. Codex/Claude remain deferred by approved runtime policy.
- T7 completed: `test-report.md`; versioned final snapshot, four exact Python methods, fresh Node checks, static/boundary checks, and terminal OMP production receipt. No evidence reuse; one Windows symlink conditional skip.
- T8 completed: `review-report.md` final re-review accepted CR-001/CR-002; all 13 snapshot SHA values independently matched. Requirement-by-requirement handoff: `final-report.md`.
