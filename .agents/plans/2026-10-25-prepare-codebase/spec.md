# PREPARE_CODEBASE specification

Approved for implementation by the current user request on 2026-10-25. This approval authorizes the reviewed scope and test work; it does not claim completion or authorize a commit.

Source: [reviewed single plan](../2026-10-25-prepare-codebase-stage-plan.md); preserve D1–D7, G1–G5 and VP-PREP-01..07. This four-artifact package is the active dispatch contract; the original remains decision history.

## Approved requirements and acceptance

| ID | Outcome / acceptance | Source | Verification |
|---|---|---|---|
| REQ-001 | Feature/bug/quick approval routes valid nonempty scaffold or reconciliation targets through implementer PREPARE_CODEBASE, then PRE. Missing legacy/valid empty enters PRE only without required reconciliation; malformed declaration does not dispatch. Block/resume returns to preparation. | G1/G2, D1/D6, §4.1 | VP-PREP-01/02 |
| REQ-002 | Valid stubs respect type/non-null/constructor/PRE usage without business logic. Account targets by entry/gap/completed approved reconciliation disposition. Partial/zero-entry preparation can progress with rationale and current compile evidence. Only valid current-revision preparation narrows planned_missing_contract; legacy behavior remains. Runtime errors never qualify as expected-red. | G3/G4, D3/D5, §4.2 | VP-PREP-02 |
| REQ-003 | Global definition version 4 in all four headers/templates; only three workflows gain topology/enum/manifest slot. Code-review topology is unchanged. Explicit migration preserves historical fields; terminal records remain readable; old nonterminal records cannot resume unmigrated. | D4, §4.2 migration/4.4 | VP-PREP-03 |
| REQ-004 | Dispatch accepts approved implementer PREPARE_CODEBASE with normal artifact/task/approval checks; incorrect role or missing required authorization still fails. Stage-clock and dispatch-return guards stay unchanged. | §4.4 | VP-PREP-04 |
| REQ-005 | Each accepted handoff retains actual per-dispatch delta. Orchestrator report/verification context aggregates net workflow production delta from trustworthy pre-preparation baseline and accepted reports, including unchanged scaffold-only files and excluding preexisting user changes; assurance equality remains intact. | G5, D7, §4.2 | VP-PREP-05 |
| REQ-006 | PRE replan reconciles retained/changed/removed scaffolds with ownership, approved cleanup scope, retained history and fresh current manifest/PRE snapshots. Cleanup-only retains explicit preparation target until approved disposition completes; removed surfaces need no surviving signature or missing-contract gap. | §4.2a | VP-PREP-06 |
| REQ-007 | Preserve pinned markers, existing PRE/test/final gates, runtime schema version 1, current ownership, and unrelated user work. Keep all changes within the reviewed files and prove exact task checks without failure-count waivers. | §5/7 | VP-PREP-07 + all cases |

## Scope and settled decisions

- **Phạm vi triển khai dự kiến:** `wf_feature_development`, `wf_bug_resolving`, `wf_quick_update` (mỗi workflow: `state-model.md`, `runtime-state.schema.json`, `WORKFLOW.md`); `wf_code_review/state-model.md` chỉ header/template definition version; contracts `TESTING_CONTRACT.md`, `ORCHESTRATOR.md`, `DISPATCH_CONTRACT.md`, `PLANNING_CONTRACT.md`; agent instructions `implementer.md`, `tester.md`, `planner.md`; scripts `validate_workflow_contracts.py`, `validate_runtime_state.py`, `validate_subagent_dispatch.py`; tests `test_workflow_lifecycle_smoke.py`, `test_contract_validators.py`, `test_runtime_state_schema.py`, `test_validate_subagent_dispatch.py`, `test_dispatch_assurance.py`. **Không đụng:** `check_stage_clock.py`, `check_dispatch_return.py`, `dispatch_assurance.py`, topology/schema/WORKFLOW của `wf_code_review`, `orchestration/runtime/*.json`, dormant partition/Jev machinery.

| # | Quyết định | Lý do |
|---|---|---|
| D1 | 3 workflow (feature/bug/quick), routing **có điều kiện** qua `preparation_targets` do planner khai báo trong `implementation_plan` | Không tốn dispatch khi không cần scaffold (đúng hướng cắt ceremony của backlog 2026-10-24); bug/quick hầu như không cần surface mới |
| D2 | **Không** mở stage-clock + dispatch-return guard cho stage mới | Theo non-goal đã ghi của stage-return guard (implementer stages); giữ scope thay đổi tối thiểu |
| D3 | Chỉ tạo stub khi return/object hợp lệ với type, constructor invariants và approved PRE usage; không tự thêm business logic | Neutral null/zero/empty có thể gây runtime error hoặc vi phạm non-null contract. Không khả thi → gap hoặc blocker; runtime error không bao giờ là expected-red |
| D4 | Bump global `workflow_definition_version` 3 → 4 cho cả 4 workflow, kèm migration rule | Validator kiểm tra mọi header/template theo cùng constant; chỉ 3 workflow đổi topology. Nonterminal record cũ bị block đến khi migrate |
| D5 | Manifest là artifact duy nhất của stage, nằm tại `<workflow_id>-evidence/codebase-preparation.json` | Theo rule single-canonical-artifact; evidence dir đã là nơi workflow artifacts sống |
| D6 | Missing declaration legacy hoặc declaration rỗng hợp lệ → PRE trực tiếp; malformed → clarification/planning, không coi là no preparation | Giữ tương thích plan cũ mà không để declaration sai âm thầm bỏ qua stage; planner normalize khi revise |
| D7 | Handoff từng dispatch giữ delta thực; orchestrator tổng hợp workflow delta bằng baseline/ref có provenance | `dispatch_assurance.handoff_ok` yêu cầu `impact_handoff.changed_files` bằng changed paths thực của dispatch; aggregate không được nhét vào handoff này |

## Constraints and completion

No new dependency, live provider/pilot automation, aggregator utility, stage-clock/return expansion, or runtime-record migration. Existing runtime files are read-only; this does not prevent orchestrator-owned new execution bookkeeping under its existing authority. No automatic commit/push.

Completion requires implementer compile/contract validation, tester evidence for all selected mandatory outcomes, review and any required remediation/retest, plus evidence-linked final status. Live agent adherence is a separate watch-item and is not established by local static/harness tests.

No unresolved product decision blocks the approved implementation. Stop and return evidence if exact source behavior conflicts with an approved invariant or ownership/baseline provenance cannot be established.
