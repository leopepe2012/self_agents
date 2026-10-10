# Spec-first two-phase testing

Trạng thái: thiết kế được người dùng duyệt ngày 2026-10-10; plan được revise trong workflow `spec-first-two-phase-testing-20261010` và được phê duyệt tại `PLAN_REVIEW` (kèm sửa VP-009(d)), đã hoàn tất implementation, verification (VP-001..VP-012) và review (kèm một vòng remediation đi qua `PRE_IMPLEMENT_TESTING`), còn `PILOT-1` là post-merge obligation đang mở; runtime files bị ignore và người dùng đã yêu cầu commit.

## Revision summary

Revise theo `.agents/orchestration/runtime/spec-first-two-phase-testing-20261010-requirement-analysis.json#/plan_reuse_recommendation/required_revisions`. Mọi quyết định đã duyệt giữ nguyên; chỉ thêm phần loại bỏ nondeterminism.

- R1 (plan gốc :22, 34-36, 54, 60, 79-81, 94, 129): thêm `Serialized shapes và persistence`; mapping dùng `requirement_or_case_ids: []` thay `requirement_id`.
- R2 (:50, 104, 112-116): thêm `Transition rows từ PRE`: target theo workflow, `plan_revision_ready`, `resume_pre_testing` + resume target, `planning.mode` của bug, quick eligibility/escalation.
- R3 (:26, 112-116): zero-obligation chạy PRE với manifest rỗng; không có skip transition.
- R4 (:148-160): thêm `Verification plan` (VP-001..VP-013) và `verification_mapping` cho AC-1..AC-12; pilot là post-merge obligation `PILOT-1`.
- R5 (:120-131, 170): treatment của workflow đang chạy khi v3 land; step 1 là early preparation, không phải PRE.
- R6 (:135-144): thêm row selector validator và smoke histories.

## Mục tiêu và acceptance criteria

Thay workflow kiểm thử một pha bằng hai pha có trách nhiệm tách biệt:

1. `PRE_IMPLEMENT_TESTING`: sau khi production scope và verification scope được duyệt, tester tạo hoặc chuẩn hóa bộ test tối thiểu từ spec để hướng dẫn implementer.
2. `TESTING`: sau production mutation, tester đánh giá lại baseline theo spec/quyết định mới nhất và delta thực tế, cập nhật artifact khi hợp lệ, rồi thực thi final verification.

## Lý do thiết kế

State `TESTING` hiện gắn với implementation/remediation report, actual production delta, test-scope selector và event `tests_passed` đi tới reviewer. Dùng lại state đó trước implementation sẽ trộn baseline evidence với final gate, buộc tạo input giả và làm semantics phục hồi/blocking khó hiểu.

Thêm một state `PRE_IMPLEMENT_TESTING` là thay đổi topology nhỏ nhất giữ được approval trước mọi mutation, quyền test artifact ở tester, executable guidance cho implementer, và `TESTING -> code_reviewer` làm final gate.

Chi phí là thêm một state và migration definition-version cho bốn workflow. Đổi lại, audit trail, freshness và failure routing không còn nhập nhằng. Không thêm test case count cứng, migration framework lớn hoặc một spec artifact trùng lặp.

## Nguồn spec và baseline tối thiểu

Giữ `verification_plan` cùng `verification_mapping` làm nguồn sự thật. Mỗi core obligation phải có stable ID trong `requirement_or_case_ids: []` (requirement ID hoặc approved finding ID), behavior/contract, observable interface/surface, deterministic expected result, existing check, coverage gap, `artifact_action: reuse | extend | create` và source decision/spec reference.

Đây là short authored spec nằm trong plan theo convention dự án, không phải một giant spec mới. Planner phải chốt behavior độc lập với implementation; tester không suy expected result từ code hiện tại.

Baseline coverage theo core requirement, không theo số lượng test cố định. Mỗi mandatory obligation phải có artifact/check hoặc readiness exception minh bạch; một artifact có thể map nhiều requirement khi evidence chứng minh từng mapping. Ưu tiên public/observable behavior, tránh private implementation coupling. Pre phase không tự thêm broad regression, edge combinatorics, `impact_based` hoặc `trigger_based` suites ngoài core contract đã duyệt.

Supplied plan chỉ bypass planner khi đã có mapping đủ requirement, behavior, interface và expected result. Nếu production decisions còn hợp lệ nhưng thiếu baseline contract, planner chỉ bổ sung/revise phần verification tương ứng.

Planning/PRE phải ghi trước các mandatory gaps đã biết, deferred post work, existing checks/prerequisites, intended outcome và estimated design effort. Việc này tạo lịch dự kiến nhưng không chuyển exhaustive test design vào PRE.

Zero-obligation/non-behavioral scope không có skip transition. Khi approved `verification_plan` ghi `zero_obligation_rationale` (planner.md:179: compile/build validation alone là đủ), orchestrator vẫn vào PRE với `obligations: []`; tester trả manifest `entries: []` cùng rationale và `pre_test_report.status: ready` không có observation; orchestrator emit `baseline_ready`. `entries: []` không kèm rationale thì là `spec_or_scope_change_required`. Vì vậy `PLAN_REVIEW --approved` luôn tới PRE; remediation entry chỉ đi thẳng `REMEDIATION` khi guard chứa `approved_detecting_check_present` (bullet contained review finding trong `Flow theo từng workflow`).

## `PRE_IMPLEMENT_TESTING` contract

Orchestrator tạo `pre_test_execution_plan` từ approved verification plan và source/test snapshot trước implementation. Không có `source_change_ref`, `impact_handoff`, production delta hoặc semantic selector ở pha này.

Tester tạo hoặc tái sử dụng bộ artifact nhỏ nhất và trả `base_spec_test_manifest` (IDs, path, approved command, stable surface, expected result), `pre_test_report` (observation, diagnostic, snapshot, artifact changes, blockers) và trace từ từng assertion về approved behavior.

Observation hợp lệ:

- `expected_red` + `behavioral_mismatch`: test chạy được và fail đúng assertion của behavior chưa được triển khai;
- `expected_red` + `planned_missing_contract`: chỉ khi đúng API/symbol/route/schema được duyệt chưa tồn tại và diagnostic trỏ chính xác vào surface đó;
- `passed`: behavior đã tồn tại; ghi trung thực và yêu cầu implementer xác định delta production còn cần;
- `not_executed`: readiness exception hẹp, có lý do và không tạo pass evidence;
- `blocked`: artifact sai, spec thiếu, compile/import lỗi không liên quan planned contract, hoặc environment/tooling không sẵn sàng.

Generic build failure, arbitrary import error, missing tool/service/credential và harness failure không được gọi là red. `planned_missing_contract` là readiness classification, không phải compile pass.

`baseline_ready` chỉ xác nhận manifest/artifacts và observation classification đủ dùng cho implementation. Nó không khẳng định behavior đúng, không tăng final coverage counters và không tạo evidence có thể reuse cho `tests_passed`.

Các event `baseline_ready`, `test_artifact_failure`, `pre_testing_blocked`, `spec_or_scope_change_required`, `resume_pre_testing`: target và guard theo từng workflow nằm ở `Transition rows từ PRE`.

## Quyền local feedback của implementer

Implementer được chạy lại đúng commands trong approved `base_spec_test_manifest` để nhận red/green feedback trong lúc code. Quyền này là execute-only: không sửa test/fixture/assertion/expectation/manifest, không mở rộng suite, không dùng kết quả làm final evidence; ghi dưới `implementation_feedback` và vẫn trả compile/build validation riêng.

Tester sở hữu pre run, mọi test edit và final run. Code reviewer phải review material test/assertion changes cùng production diff; điều này giảm rủi ro tester vừa sửa assertion vừa tự xác nhận pass.

## Post-implementation assessment và verification

Trước khi dispatch `TESTING`, orchestrator phải chốt `test_execution_plan` cho cycle gồm selected approved obligations, relevant baseline artifacts, permitted artifact action cho từng gap (`reuse | repair | extend | create`), observable completion/expansion triggers, và một finite assessment/design budget phù hợp scope. Budget là effort/time estimate của cycle, không phải quota số test dùng chung cho mọi risk level.

`TESTING` hậu triển khai thực hiện theo thứ tự hữu hạn:

1. Đánh giá relevant baseline chỉ theo approved spec delta, direct mandatory base obligations và selected current-delta cases.
2. Đối chiếu coverage với mapped expected outcomes; không enumerate private branches hoặc khám phá exhaustive edge space.
3. Thực hiện tối đa một consolidated assessment/amendment batch mặc định theo permitted actions.
4. Chạy final verification theo `test_execution_plan`.
5. Hợp nhất report và kết thúc, hoặc dừng để re-scope theo trigger dưới đây.

Empty new-artifact scope là kết quả bình thường. Một test mới trong post chỉ hợp lệ khi có đủ concrete approved requirement/finding, uncovered expected outcome và relevance tới selected current delta. Luôn ưu tiên reuse/repair/extend existing harness trước `create`; “cùng approved behavior” không phải quyền blanket để tự thiết kế thêm case.

Post design phải dừng và trả short gap report khi gặp một trong các điều kiện:

- cần harness/framework/dependency/integration environment mới;
- xuất hiện behavior/contract expectation mới hoặc consumer surface rộng hơn nhưng chưa được xác minh;
- cần amendment/design batch mở rộng thứ hai;
- finite design budget của cycle đã dùng hết.

Gap report nêu evidence, mandatory hay optional, impacted obligations, smallest remaining scope và estimate. Mandatory gap đi `BLOCKED`/planning handling và chặn completion; optional improvement được ghi/defer, không tạo fake pass. Chỉ dispatch targeted planner khi còn material decision; chỉ hỏi user khi production/verification scope thực sự vượt authorization hiện có.

Redispatch phải mang cumulative design budget, actual usage và expansion history; không được reset ngầm. Orchestrator phải ghi revised scope/budget rõ trước khi tiếp tục. Normal rerun của selected detecting checks không phải design batch mới; test execution/rerun time được theo dõi riêng và không được cắt required checks để vừa design estimate. Test result làm lộ actual gap mới có thể kích hoạt reassessment theo cùng policy.

Final cycle đầu tiên sau implementation phải fresh-run mọi direct base obligation. Pre red, pre pass và implementer local feedback đều bị invalid sau production mutation và không thỏa final gate.

Phần kiểm thử còn lại giữ selector hiện có:

- actual implementation/remediation delta quyết định `impact_based` cases;
- approved observable trigger quyết định `trigger_based` cases;
- broad regression chỉ chạy khi risk/expansion trigger có bằng chứng;
- Jev chỉ được dùng ở bounded post-implementation semantic frontier;
- later remediation có thể validly reuse unaffected checks theo freshness contract hiện có;
- check phát hiện defect phải chạy lại sau fix; không dùng pre-failure pass.

Report tối thiểu có baseline assessment/snapshot provenance; kept/updated/added/retired artifacts và lý do; requirement/finding cùng uncovered outcome làm căn cứ cho mỗi new action; spec/decision revisions; mandatory gaps; design budget so với actual và expansion reasons; runner time riêng; executed/reused evidence; failure classification, preserved original failure evidence và residual risks.

Report phải map từng mandatory requirement/core obligation tới assertion và current valid evidence cụ thể. Nếu còn mandatory selected/core coverage gap chưa giải quyết hoặc thiếu current execution/valid reuse evidence, final result là `blocked` hoặc `failed`, không phải `passed`, kể cả khi mọi runner invocation đã chạy đều xanh.

## Amendment và retirement policy

Ba lớp amendment:

1. Setup/fixture/adapter thay đổi nhưng behavior và assertion không đổi: tester được sửa trong approved verification scope, ghi amendment reason và diff.
2. Bổ sung coverage trong approved scope chỉ khi có concrete approved requirement/finding, uncovered expected outcome và relevance tới selected delta; tester ưu tiên existing harness, giữ mapping và ghi gap đã lấp.
3. Đổi expected behavior, public contract/interface hoặc mở rộng production/verification scope: cập nhật spec/plan; chỉ xin thêm approval khi authorization hiện có không bao phủ delta.

Known discrepancy trong lúc coding phải được route ngay, không giữ tới post phase. Implementer dừng trước out-of-scope mutation và trả evidence cho orchestrator.

Retire baseline artifact chỉ khi requirement đã được approved retirement hoặc coverage được artifact khác thay thế đầy đủ. Không xóa mapping để làm report xanh. Original failing evidence phải được giữ khi tester sửa tester-owned artifact.

## Serialized shapes và persistence

Theo convention hiện có: slot `artifacts.<name>` giữ path `.agents/orchestration/runtime/<workflow_id>-<kind>.<ext>`; state/counter là additive key dưới `testing.*`; snake_case; `runtime_schema_version` vẫn `1`; schema chỉ thêm optional typed properties nên legacy record vẫn hợp lệ.

```yaml
workflow_definition_version: 3      # root integer, template mới
testing:
  pre_implementation:
    status: not_started             # not_started | baseline_ready | blocked | legacy_not_run
    source_state: null              # implementation | remediation; set khi vào PRE, giữ nguyên qua spec loop
  design_budget:                    # cumulative; redispatch chỉ cộng dồn, không reset
    estimate_minutes: null
    used_minutes: 0
    batches_used: 0
    expansions: []                  # {cycle, reason, revised_estimate_minutes, decided_by: orchestrator | user, ref}
artifacts:
  pre_test_execution_plan: null     # <workflow_id>-pre-test-execution.json
  base_spec_test_manifest: null     # <workflow_id>-base-spec-manifest.json
  pre_test_report: null             # <workflow_id>-pre-test-report.md
```

- `pre_test_execution_plan` (JSON): `workflow_id`, `workflow_name`, `verification_plan_ref`, `source_state`, `source_snapshot_ref` (→ `<workflow_id>-pre-baseline.json`, mảng `{path, sha256}` như `-baseline.json`), `obligations[] {requirement_or_case_ids, expected_result, existing_check, artifact_action}`, `existing_checks[]` (shape `verification_handoff.existing_checks`), `zero_obligation_rationale`, `constraints[]`. Không có `source_change_ref`, `impact_assessment`, `semantic_selector`.
- `base_spec_test_manifest` (JSON): `workflow_id`, `verification_plan_ref`, `source_snapshot_ref`, `zero_obligation_rationale`, `entries[] {artifact_id, requirement_or_case_ids, path, command, cwd, surface, expected_result, assertion_refs[], spec_ref}`.
- `pre_test_report` (Markdown, fenced YAML `context_preflight:` rồi `pre_test_report:` như `-test-report.md`): `status` (`ready`, `failed`, `blocked`), `pre_test_execution_plan_ref`, `manifest_ref`, `source_snapshot_ref`, `observations[] {artifact_id, requirement_or_case_ids, observation, reason (behavioral_mismatch, planned_missing_contract hoặc null), diagnostic, command, exit_code, evidence_refs}`, `artifact_changes[] {path, action (reuse, extend, create), reason}`, `blockers[] {classification, detail, evidence_ref}` dùng tester failure classes hiện có.
- `implementation_feedback`: section trong implementation report, không có slot riêng: `[] {artifact_id, command, exit_code, result (passed, failed)}`; không bao giờ được chép vào `test_report.case_results`.
- Post gap report: section `gap_report[]` trong tester `test_report`: `{gap_id, requirement_or_case_ids, mandatory, evidence_refs, impacted_obligations, smallest_remaining_scope, estimate_minutes, stop_reason (new_harness_or_dependency, unverified_behavior_or_consumer, second_batch_required, budget_exhausted)}`. `test_report` thêm `design_budget {estimate_minutes, used_minutes, batches_used}`, `runner_seconds` và `artifact_changes[] {path, action (kept, updated, added, retired), reason, requirement_or_case_ids}`.
- `test_execution_plan` thêm `design_budget {estimate_minutes, max_batches: 1}` và `permitted_artifact_actions[] {requirement_or_case_ids, action (reuse, repair, extend, create)}` cạnh `expansion_triggers` hiện có. Orchestrator cộng `test_report.design_budget.used_minutes`/`batches_used` vào `testing.design_budget` sau mỗi cycle và ghi mọi re-scope vào `expansions` trước redispatch.
- `verification_plan` thêm optional `zero_obligation_rationale` (string hoặc null).
- Legacy marker: `testing.pre_implementation.status: legacy_not_run`; khi đó ba slot pre artifact phải là `null`.

## Flow theo từng workflow

- Feature: `PLAN_REVIEW --approved--> PRE_IMPLEMENT_TESTING --baseline_ready--> IMPLEMENTATION`.
- Bug, gồm quick-fix/full: cùng flow trên; bug reproducer là baseline ưu tiên và missing contract vẫn theo classification nghiêm ngặt.
- Quick update: cùng flow trên, giữ eligibility/escalation guards và baseline tối thiểu.
- Code review: review-only không thêm PRE; production/mixed remediation đi `REMEDIATION_APPROVAL -> PRE_IMPLEMENT_TESTING -> REMEDIATION`; test-only remediation vẫn đi `TESTING`.
- Contained review finding dùng incremental PRE khi thiếu approved detecting artifact; finding/post failure đã có check hợp lệ đi thẳng remediation, không lặp PRE vô ích.

### Transition rows từ PRE

| Workflow | From | Event | Guard | To |
| --- | --- | --- | --- | --- |
| feature, bug, quick_update | `PRE_IMPLEMENT_TESTING` | `baseline_ready` | `pre_test_report_ready_and_manifest_recorded_and_pre_source_is_implementation` | `IMPLEMENTATION` |
| cả bốn | `PRE_IMPLEMENT_TESTING` | `baseline_ready` | `pre_test_report_ready_and_manifest_recorded_and_pre_source_is_remediation` | `REMEDIATION` |
| cả bốn | `PRE_IMPLEMENT_TESTING` | `test_artifact_failure` | `approved_test_only_correction_scope_available` | `PRE_IMPLEMENT_TESTING` |
| cả bốn | `PRE_IMPLEMENT_TESTING` | `pre_testing_blocked` | `pre_testing_blocker_recorded_with_resume_target` | `BLOCKED` |
| cả bốn | `BLOCKED` | `resume_pre_testing` | `pre_testing_blocker_resolved_and_resume_target_is_pre_implement_testing_and_verification_scope_authoritative` | `PRE_IMPLEMENT_TESTING` |
| feature | `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_implementation` | `PLANNING` |
| bug | `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_implementation_and_planning_mode_is_quick_fix` | `QUICK_FIX_PLANNING` |
| bug | `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_implementation_and_planning_mode_is_full` | `FIX_PLANNING` |
| quick_update | `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_implementation` | `QUICK_PLANNING` |
| feature, bug, quick_update | `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_remediation` | `REMEDIATION_APPROVAL` |
| code_review | `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded` | `REMEDIATION_PLANNING` |
| feature `PLANNING`; bug `QUICK_FIX_PLANNING`, `FIX_PLANNING` | planning state | `plan_revision_ready` | `pre_revision_delta_within_approved_production_and_verification_scope_and_approved_expected_results_and_public_contracts_unchanged` | `PRE_IMPLEMENT_TESTING` |
| quick_update | `QUICK_PLANNING` | `plan_revision_ready` | guard của row feature/bug cộng `_and_quick_eligibility_holds` | `PRE_IMPLEMENT_TESTING` |
| code_review | `REMEDIATION_PLANNING` | `plan_revision_ready` | `pre_revision_delta_within_approved_remediation_scope_and_approved_expected_results_and_public_contracts_unchanged` | `PRE_IMPLEMENT_TESTING` |

- Event từ `pre_test_report`: `status: ready` → `baseline_ready`; blocker class `test_artifact` → `test_artifact_failure`; `verification_plan_gap` → `spec_or_scope_change_required`; `environment_or_tooling` hoặc `unknown` → `pre_testing_blocked`. `production_code` không dùng ở PRE vì red là observation. Orchestrator set `testing.pre_implementation.status` tương ứng (`baseline_ready`, `blocked`).
- Re-approval (amendment lớp 3): `plan_revision_ready` là đường duy nhất quay lại PRE không qua approval, và guard của nó là định nghĩa "authorization bao phủ delta". Planning không thỏa guard dùng `plan_ready`/`quick_plan_ready` hiện có tới `PLAN_REVIEW`/`REMEDIATION_APPROVAL`; quick không còn eligible dùng `escalate_to_standard` → `DEFERRED` hiện có. Remediation của feature/bug/quick không có planning state, nên mọi spec change ở đó đi `REMEDIATION_APPROVAL` (state này vốn chỉ trình bày delta chưa được bao phủ).
- Bug: `COMPLEXITY_ASSESSMENT` ghi `planning.mode: quick_fix | full` trên mọi exit tới planning/`PLAN_REVIEW`, kể cả `provided_plan_ready` (guard thêm `_and_planning_mode_recorded`), theo cùng tiêu chí complexity; `escalate_to_full_planning` đổi giá trị thành `full`. Cùng giá trị route `changes_requested` hiện có.
- Resume target: PRE blocker ghi `execution.blocker.resume_target: PRE_IMPLEMENT_TESTING`. `resume_pre_testing` được thêm vào BLOCKED allowed events của cả bốn workflow (code_review hiện chỉ có `resume_intake`, `resume_review`, `resume_remediation`, `resume_testing`); PRE blocker không resume bằng `resume_testing`/`resume_remediation`. Blocker khác giữ nguyên.

## Runtime definition version và legacy migration

Bump Markdown workflow `schema_version` từ `2` lên `3`. Persist `workflow_definition_version` trong template/runtime record mới. Giữ `runtime_schema_version: 1` nếu thay đổi JSON shape vẫn additive.

Resume policy:

- terminal legacy records luôn đọc được ở chế độ historical/read-only;
- nonterminal record thiếu hoặc lệch workflow definition version bị chặn resume cho tới khi migrate rõ ràng;
- migration giữ nguyên approval, history, artifacts, blockers, correlation và timestamps;
- record trước approval tiếp tục theo topology mới;
- record tại approval đi vào PRE sau approval;
- record đã ở implementation/remediation/testing/review được đánh dấu `testing.pre_implementation.status: legacy_not_run` và tiếp tục, không tạo retrospective pre report/pass giả.

Trước hết tài liệu hóa procedure migration và kiểm tra inventory runtime thực tế. Chỉ thêm helper nhỏ nếu inventory cho thấy cần thao tác lặp lại; không xây migration framework khi chưa có nhu cầu.

Workflow đang chạy `spec-first-two-phase-testing-20261010` (feature, chưa có `workflow_definition_version`) chạy theo definition v2 đã load (ORCHESTRATOR.md:456) cho tới khi v3 definitions land. Tại transition `implementation_ready` (`IMPLEMENTATION -> TESTING`), orchestrator migrate explicit một lần theo procedure trên (ORCHESTRATOR.md:455): set `workflow_definition_version: 3` và `testing.pre_implementation.status: legacy_not_run`, giữ nguyên approval/history/artifacts/correlation/timestamps, thêm một history entry, rồi chạy `validate_runtime_state.py --state` trên record. Đây là exception self-hosting duy nhất của :456; không cần helper. Remediation cycle sau đó theo topology v3.

## Change map

| Nhóm | File/ý định |
| --- | --- |
| Shared orchestration | `.agents/orchestration/ORCHESTRATOR.md`: two-phase contract, dispatch, approval, evidence và migration policy |
| Selector | `.agents/orchestration/TEST_SCOPE_SELECTOR.md`: pre phase excluded; initial post base obligations fresh; remediation vẫn delta-based |
| Canonical roles | `.agents/agent_instructions/{planner,tester,implementer}.md`: spec mapping, pre/post tester profiles, execute-only implementer feedback |
| Four workflows | `wf_{feature_development,bug_resolving,quick_update,code_review}/{WORKFLOW.md,state-model.md,runtime-state.schema.json}`: state, transitions, guards, templates và definition version |
| Runtime validation | `.agents/orchestration/runtime-state.common.schema.json`, `.agents/scripts/validate_runtime_state.py`: additive definition version, optional typed `testing.pre_implementation`/`testing.design_budget`, explicit legacy resume policy và check `legacy_not_run` không đi kèm pre artifacts |
| Contract validation | `.agents/scripts/{validate_workflow_contracts,validate_agent_contracts}.py`: PRE ownership/routing, `baseline_ready`, final `tests_passed`, role declarations |
| Catalogs/adapters | `.codex/AGENTS.md`, `.codex/ORCHESTRATOR.md`, `.claude/CLAUDE.md`, `.claude/ORCHESTRATOR.md`, `.omp/AGENTS.md`, và OMP/other role summaries có câu single-phase hoặc ownership mâu thuẫn |
| Tests | `.agents/tests/{test_contract_validators,test_runtime_state_schema,test_workflow_lifecycle_smoke,test_test_scope_selector_contract}.py`; migration fixture/helper tests chỉ khi helper được thêm |
| Selector validator và smoke histories | `.agents/scripts/validate_test_scope_selector.py` (prose markers cho pre-phase exclusion); hard-coded histories trong `.agents/tests/test_workflow_lifecycle_smoke.py` theo v3; `workflow_smoke_harness.py` generic, chỉ inspect. Danh sách dòng ở pre-review implementer checklist |

Giữ ổn định model, reasoning effort, permission, tool/spawn metadata, hook wiring, dependencies và production/test **write ownership**. Ngoại lệ execute-only cho implementer chạy approved baseline commands là thay đổi hành vi canonical có chủ đích; nó không chuyển quyền sửa test hoặc final verification khỏi tester.

## Validation plan

Contract negative fixtures phải chứng minh approval không bypass PRE; `baseline_ready` chỉ đi từ tester-owned PRE tới implementer; `tests_passed` chỉ đi reviewer; implementer không bypass post TESTING; supplied plan thiếu mapping không bypass revision; local feedback không thành final evidence.

Pre classification fixtures phải phân biệt behavioral mismatch, exact planned missing contract, already-green behavior, unrelated compile/import/harness failure, environment/tooling blocker và `not_executed` không tạo pass evidence.

Post/selector fixtures phải chứng minh initial direct base obligations fresh-run; pre evidence không reuse; Jev không chạy ở PRE; selector dùng actual post/remediation delta; detecting check được rerun; amendment trái approval bị từ chối; retirement giữ coverage hoặc approved retirement. Bounded-design scenarios gồm: không có evidenced gap thì zero new artifact; small allowed amendment hoàn tất trong một batch; new harness hoặc budget exhaustion thì dừng/re-scope; mandatory gap chặn completion; redispatch không reset budget; known planned regression execution không bị ảnh hưởng.

Runtime fixtures phải chứng minh template/state/schema/active-agent parity; legacy terminal readable; legacy nonterminal bị block trước migration; migration idempotent, giữ approval/history/artifacts và không tạo fake pre evidence.

Lifecycle smoke chỉ chứng minh state/event routing vì guard truth do fixture cung cấp. Không dùng smoke pass để tuyên bố red classification hoặc freshness đúng trong runtime thật.

Sau implementation chạy các checks hiện có theo README/CI (VP-011..VP-013). Pilot feature và bug xác nhận behavior claims end-to-end sau merge (`PILOT-1`, ngoài `tests_passed`).

### Verification plan

```yaml
verification_plan:
  objective: Chứng minh two-phase contract đồng bộ ở bốn workflow, routing từ PRE xác định theo Transition rows từ PRE, legacy policy an toàn và không có đường fake pre/final evidence, bằng validators và unittest fixtures hiện có.
  source_acceptance_criteria: [AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-8, AC-9, AC-10, AC-11, AC-12]  # requirement-analysis.json#/requirement_brief/acceptance_criteria
  environment:
    prerequisites: [Python 3.11+, Node.js cho hook tests, cwd F:/CodeSource/self_agents]
    constraints: [fixtures inline trong unittest hiện có, không dependency mới, không network, không runtime engine]
  cases:
    - id: VP-001
      objective: State table, embedded template, schema enum và active_agent parity cho PRE_IMPLEMENT_TESTING ở bốn workflow
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [state table-template-schema parity, active_agent của PRE_IMPLEMENT_TESTING, workflow_definition_version trong template]
      risk_tags: [public-contract/schema]
      triggers: []
      setup: []
      inputs: bốn state-model.md và runtime-state.schema.json sau implementation; fixture xóa PRE_IMPLEMENT_TESTING khỏi một schema enum
      steps:
        - python .agents/scripts/validate_runtime_state.py
        - python -m unittest discover -s .agents/tests -p "test_runtime_state_schema.py" -v
      expected_result: Cây thật exit 0; mỗi template có workflow_definition_version 3 và testing.pre_implementation {status not_started, source_state null}; PRE_IMPLEMENT_TESTING có active_agent tester; fixture lệch enum làm validator fail.
      evidence_required: [command, exit_code, test_names]
    - id: VP-002
      objective: Approval không bypass PRE, kể cả zero-obligation scope
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [PLAN_REVIEW approved routing, REMEDIATION_APPROVAL production/mixed routing, zero-obligation rule]
      risk_tags: [public-contract/schema]
      triggers: []
      setup: []
      inputs: "negative fixtures: PLAN_REVIEW --approved--> IMPLEMENTATION ở feature/bug/quick; row tương tự có guard chứa zero_obligation; REMEDIATION_APPROVAL production/mixed --approved--> REMEDIATION thiếu approved_detecting_check_present"
      steps:
        - python .agents/scripts/validate_workflow_contracts.py
        - python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
      expected_result: Cây thật exit 0; mỗi negative fixture bị validator từ chối với lỗi chỉ đúng row.
      evidence_required: [command, exit_code, test_names]
    - id: VP-003
      objective: baseline_ready chỉ từ tester-owned PRE tới IMPLEMENTATION/REMEDIATION theo source guard; tests_passed chỉ tới reviewer; implementer không bypass post TESTING
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [baseline_ready routing, tests_passed routing, implementation_ready/remediation_ready targets]
      risk_tags: [public-contract/schema]
      triggers: []
      setup: []
      inputs: "negative fixtures: baseline_ready từ TESTING; baseline_ready tới CODE_REVIEW; tests_passed từ PRE_IMPLEMENT_TESTING; implementation_ready tới CODE_REVIEW; PRE với active_agent khác tester"
      steps:
        - python .agents/scripts/validate_workflow_contracts.py
        - python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
      expected_result: Cây thật exit 0; mỗi fixture bị từ chối.
      evidence_required: [command, exit_code, test_names]
    - id: VP-004
      objective: Mỗi workflow có đúng các row trong Transition rows từ PRE
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [spec_or_scope_change_required targets, plan_revision_ready guard, resume_pre_testing và resume target, bug planning.mode, quick eligibility]
      risk_tags: [public-contract/schema]
      triggers: []
      setup: []
      inputs: "negative fixtures: code_review BLOCKED thiếu resume_pre_testing; bug spec_or_scope_change_required thiếu planning_mode guard; provided_plan_ready thiếu _and_planning_mode_recorded; quick plan_revision_ready thiếu quick_eligibility_holds; PRE blocker resume bằng resume_testing"
      steps:
        - python .agents/scripts/validate_workflow_contracts.py
        - python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
      expected_result: Cây thật exit 0 và chứa mọi row của bảng; mỗi fixture bị từ chối.
      evidence_required: [command, exit_code, test_names]
    - id: VP-005
      objective: Role contracts cấm supplied plan thiếu mapping bypass revision và giữ implementer feedback execute-only, không phải final evidence
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [planner supplied-plan revision rule, implementer execute-only manifest commands, implementation_feedback evidence role]
      risk_tags: [security-boundary]
      triggers: []
      setup: []
      inputs: planner.md, implementer.md, tester.md sau implementation; fixtures xóa từng marker tương ứng
      steps:
        - python .agents/scripts/validate_agent_contracts.py
        - python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
      expected_result: Cây thật exit 0; xóa marker supplied-plan revision, execute-only boundary hoặc "không phải final evidence" làm validator fail.
      evidence_required: [command, exit_code, test_names]
    - id: VP-006
      objective: PRE classification contract phân biệt đủ observations và non-red causes
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [pre observation set, expected_red reasons, non-red failure causes, not_executed không tạo pass evidence]
      risk_tags: []
      triggers: []
      setup: []
      inputs: tester.md và ORCHESTRATOR.md; fixtures xóa từng phần behavioral_mismatch, planned_missing_contract, passed, not_executed, blocked, câu generic build/import/tool/harness failure không phải red
      steps:
        - python .agents/scripts/validate_agent_contracts.py
        - python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
      expected_result: Cây thật exit 0; mỗi fixture bị từ chối. Case chỉ chứng minh contract text; classification thật thuộc PILOT-1.
      evidence_required: [command, exit_code, test_names]
    - id: VP-007
      objective: Selector loại PRE và giữ freshness post
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [pre-phase selector exclusion, no Jev in PRE, initial post fresh-run direct base obligations, pre evidence và implementation_feedback không reuse, detecting check rerun, remediation delta selection]
      risk_tags: [shared/core utility]
      triggers: []
      setup: []
      inputs: TEST_SCOPE_SELECTOR.md sau implementation; fixtures xóa từng marker
      steps:
        - python .agents/scripts/validate_test_scope_selector.py
        - python -m unittest discover -s .agents/tests -p "test_test_scope_selector_contract.py" -v
      expected_result: Cây thật exit 0; mỗi fixture bị từ chối.
      evidence_required: [command, exit_code, test_names]
    - id: VP-008
      objective: Bounded post design, amendment/retirement và report fields được khai báo; mandatory gap không thể pass
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [one consolidated batch, bốn stop conditions, cumulative design_budget, amendment classes, retirement rule, test_report gap_report/design_budget/runner_seconds/artifact_changes, mandatory gap result]
      risk_tags: [public-contract/schema]
      triggers: []
      setup: []
      inputs: ORCHESTRATOR.md, tester.md, common schema; fixtures xóa marker; runtime fixtures testing.design_budget.used_minutes -1 và expansions không phải mảng
      steps:
        - python .agents/scripts/validate_agent_contracts.py
        - python .agents/scripts/validate_runtime_state.py
        - python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
        - python -m unittest discover -s .agents/tests -p "test_runtime_state_schema.py" -v
      expected_result: Cây thật exit 0; marker fixtures bị từ chối; hai runtime fixtures fail schema.
      evidence_required: [command, exit_code, test_names]
    - id: VP-009
      objective: Legacy resume policy và migration không tạo fake PRE evidence
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [workflow_definition_version resume gate, legacy_not_run marker, migration preservation]
      risk_tags: [public-contract/schema]
      triggers: []
      setup: []
      inputs: "fixtures: (a) terminal không version; (b) nonterminal không version; (c) nonterminal version 2; (d) record IMPLEMENTATION đã migrate (version 3, legacy_not_run, approval/history giữ nguyên); (e) legacy_not_run kèm pre_test_report khác null"
      steps:
        - python -m unittest discover -s .agents/tests -p "test_runtime_state_schema.py" -v
      expected_result: (a) valid; (b) và (c) invalid với thông báo nêu migration; (d) valid và áp lại procedure migration cho JSON bằng hệt; (e) invalid.
      evidence_required: [command, exit_code, test_names]
    - id: VP-010
      objective: Lifecycle smoke route đúng topology v3 và chỉ là routing evidence
      level: functional
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [v3 state/event routing bốn workflow, PRE blocker resume route]
      risk_tags: []
      triggers: []
      setup: []
      inputs: "histories: feature/bug/quick PLAN_REVIEW -> PRE_IMPLEMENT_TESTING -> IMPLEMENTATION -> TESTING -> CODE_REVIEW -> COMPLETED; code_review REMEDIATION_APPROVAL production -> PRE_IMPLEMENT_TESTING -> REMEDIATION -> TESTING -> RE_REVIEW; test-only -> TESTING; PRE_IMPLEMENT_TESTING -> BLOCKED -> PRE_IMPLEMENT_TESTING"
      steps:
        - python -m unittest discover -s .agents/tests -p "test_workflow_lifecycle_smoke.py" -v
      expected_result: Exit 0; test report không dùng kết quả này làm evidence cho red classification hoặc freshness.
      evidence_required: [command, exit_code, test_names]
    - id: VP-011
      objective: Existing Python suites và validators trong CI pass trên một snapshot ổn định
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: reuse_if_valid
      impact_targets: [agent contract validator, workflow contract validator, runtime-state validator, selector validator, lifecycle smoke harness]
      risk_tags: [shared/core utility]
      triggers: []
      setup: []
      inputs: cây sau implementation
      steps:
        - python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
        - python -m unittest discover -s .agents/tests -p "test_runtime_state_schema.py" -v
        - python -m unittest discover -s .agents/tests -p "test_workflow_lifecycle_smoke.py" -v
        - python -m unittest discover -s .agents/tests -p "test_test_scope_selector_contract.py" -v
        - python .agents/scripts/validate_agent_contracts.py
        - python .agents/scripts/validate_workflow_contracts.py
        - python .agents/scripts/validate_test_scope_selector.py
        - python .agents/scripts/validate_runtime_state.py
      expected_result: Mọi command exit 0.
      evidence_required: [command, exit_code]
    - id: VP-012
      objective: Runtime compatibility audit pass khi adapter/catalog đổi
      level: regression
      mandatory: true
      selection_policy: trigger_based
      freshness_policy: reuse_if_valid
      impact_targets: [Codex/Claude/OMP adapter và catalog consistency]
      risk_tags: [global-runtime]
      triggers: [delta chạm .codex/**, .claude/** hoặc .omp/**]
      setup: []
      inputs: cây sau implementation
      steps:
        - python -m unittest discover -s .agents/tests -p "test_runtime_compatibility_audit.py" -v
        - python .agents/scripts/audit_runtime_compatibility.py
      expected_result: Cả hai exit 0.
      evidence_required: [command, exit_code]
    - id: VP-013
      objective: Boundary hook tests pass khi hook/extension đổi
      level: regression
      mandatory: true
      selection_policy: trigger_based
      freshness_policy: reuse_if_valid
      impact_targets: [agent boundary hooks]
      risk_tags: [security-boundary]
      triggers: [delta chạm .claude/hooks/** hoặc .omp/extensions/**]
      setup: []
      inputs: cây sau implementation
      steps:
        - node .claude/hooks/enforce-agent-boundaries.test.js
        - node .omp/extensions/enforce-agent-boundaries.test.mjs
      expected_result: Cả hai exit 0; plan dự kiến trigger không active vì hook wiring giữ nguyên.
      evidence_required: [command, exit_code]
  execution_order: [VP-001, VP-002, VP-003, VP-004, VP-005, VP-006, VP-007, VP-008, VP-009, VP-010, VP-011, VP-012, VP-013]
  verification_mapping:
    - requirement_or_case_ids: [AC-1, AC-7, VP-001, VP-004, VP-010, VP-012]
      expected_result: Topology, templates, schemas, catalogs và validators đồng bộ ở bốn workflow, gồm mọi row từ PRE.
      existing_check: validate_runtime_state.py, validate_workflow_contracts.py, test_runtime_state_schema.py, audit_runtime_compatibility.py
      coverage_gap: chưa có PRE state, definition version và PRE rows
      artifact_action: extend
    - requirement_or_case_ids: [AC-4, VP-002, VP-003, VP-005]
      expected_result: Không có đường approval-to-mutation bỏ qua PRE, baseline_ready/tests_passed sai owner/target, implementer bypass TESTING, supplied plan thiếu mapping bypass revision, hoặc local feedback thành final evidence.
      existing_check: validate_workflow_contracts.py:293-355, validate_agent_contracts.py, test_contract_validators.py
      coverage_gap: chưa có rule cho PRE/baseline_ready/execute-only feedback
      artifact_action: extend
    - requirement_or_case_ids: [AC-5, VP-006]
      expected_result: Contract phân biệt đủ năm observations, hai expected_red reasons và non-red causes; not_executed không tạo pass evidence.
      existing_check: validate_agent_contracts.py
      coverage_gap: chưa có observation markers
      artifact_action: extend
    - requirement_or_case_ids: [AC-6, VP-007, VP-008]
      expected_result: Initial post fresh-run direct base obligations; PRE evidence không reuse; không Jev ở PRE; selection theo actual delta; detecting check rerun; amendment trái approval bị từ chối; retirement giữ coverage.
      existing_check: validate_test_scope_selector.py:101-104, test_test_scope_selector_contract.py
      coverage_gap: chưa có pre-phase markers
      artifact_action: extend
    - requirement_or_case_ids: [AC-3, AC-9, VP-008]
      expected_result: Budget/batch/stop conditions và cumulative re-scope được khai báo; report có gap_report, budget so với actual, runner time; mandatory gap không thể passed.
      existing_check: validate_agent_contracts.py, runtime-state.common.schema.json testing block
      coverage_gap: chưa có budget fields và report markers
      artifact_action: extend
    - requirement_or_case_ids: [AC-2, VP-009]
      expected_result: Terminal legacy readable; nonterminal thiếu/lệch version bị chặn; migration idempotent, giữ approval/history/artifacts, không fake PRE evidence.
      existing_check: validate_runtime_state.py:259-263 (chỉ runtime_schema_version)
      coverage_gap: chưa có definition-version logic
      artifact_action: extend
    - requirement_or_case_ids: [AC-12, VP-010]
      expected_result: Smoke chỉ chứng minh routing v3; không được dùng làm evidence cho classification/freshness.
      existing_check: test_workflow_lifecycle_smoke.py
      coverage_gap: histories còn topology v2
      artifact_action: extend
    - requirement_or_case_ids: [AC-8, VP-011, VP-012, VP-013]
      expected_result: Mọi applicable CI check exit 0.
      existing_check: .github/workflows/agent-contracts.yml:40-51
      coverage_gap: none
      artifact_action: reuse
    - requirement_or_case_ids: [AC-10]
      expected_result: CODE_REVIEW review_accepted không còn blocker; material test/assertion changes được review cùng production diff.
      existing_check: code_reviewer.md:99 và CODE_REVIEW gate
      coverage_gap: none; là workflow gate, không phải VP case
      artifact_action: reuse
    - requirement_or_case_ids: [AC-11, PILOT-1]
      expected_result: Pilot feature và bug ghi metrics của Pilot metrics và rollout, không có fake pre evidence, silent schedule expansion hoặc test-bending.
      existing_check: null
      coverage_gap: post-merge obligation, ngoài tests_passed của workflow này
      artifact_action: create
  non_goals:
    - runtime classifier hoặc workflow engine
    - dùng lifecycle smoke để khẳng định classification/freshness
    - đưa PILOT-1 vào tests_passed hoặc review_accepted
    - dependency mới hoặc migration helper khi inventory chưa cần
```

## Pilot metrics và rollout

Pilot ít nhất một feature và một bug workflow. Thu thập tỷ lệ core requirements có baseline mapping; số assertion đổi vì spec chưa rõ; gaps chỉ phát hiện ở post; artifacts kept/updated/added/retired; design-budget breach frequency và số lần re-scope/rework; implementer feedback so với official runs; failure classification/thời gian sửa; review findings liên quan test/assertion changes.

Không dùng một global coverage percentage hoặc fixed test count làm success metric. Mục tiêu là traceable core behavior trước code và gap-driven verification sau code.

## Thứ tự triển khai

1. Sau approval, dogfood early preparation theo ORCHESTRATOR.md:258 (approved verification scope, contract đã freeze, source snapshot đã kiểm; không thêm state, không đổi approval): tester viết focused negative contract tests cho PRE routing, red classification, freshness và legacy records. Đây không phải PRE evidence; final TESTING fresh-run lại các test này.
2. Implementer cập nhật shared contracts và canonical roles.
3. Implementer cập nhật bốn workflow/state/schema templates và catalogs/adapters mâu thuẫn.
4. Implementer cập nhật validators/runtime definition handling; chỉ thêm migration helper nếu runtime inventory chứng minh cần.
5. Tester chạy focused tests, rồi applicable existing suites một lần trên snapshot ổn định.
6. Code reviewer review production/runtime contracts và material test/assertion changes.
7. Sau merge chạy pilot feature + bug (`PILOT-1`); ghi metrics trước khi tuyên bố hiệu quả thực tế. Khi workflow này `COMPLETED`, orchestrator ghi `PILOT-1` vào `artifacts.post_merge_obligations`; nó không thuộc `tests_passed` hay `review_accepted`.

## Rủi ro, giả định và non-goals

- Giả định approved verification scope cho phép tester tạo artifact trước production mutation; ngoài scope phải quay lại approval.
- Giả định planner có thể chốt observable behavior/interface đủ ổn định; nếu không, PRE phải block thay vì test private implementation guesses.
- Self-review của tester được giảm bằng traceability, preserved evidence và code review material assertion changes, không bị loại bỏ hoàn toàn.
- Baseline nhỏ có thể bỏ sót gap; post assessment chỉ lấp evidenced gap thuộc selected approved obligations trong budget/batch đã chốt, rồi re-scope minh bạch nếu cần thêm effort.
- Không bắt buộc strict red cho refactor hoặc behavior đã tồn tại một phần; readiness và observed result là hai khái niệm riêng.
- Không thêm parallel production/test ownership, active Jev narrowing, migration framework lớn, dependency mới hoặc runtime engine.

## Definition of done

Thiết kế được xem là triển khai xong khi topology, role contracts, schemas/templates, catalogs và validators đồng bộ; legacy resume policy hoạt động; bounded post-design budget/batch và cumulative re-scope được enforce; negative fixtures và applicable suites pass; tester report thể hiện baseline assessment/amendments/evidence cùng budget/expansion trace; mandatory gaps không thể pass; review không còn blocker. Pilot feature và bug (`PILOT-1`) là post-merge obligation theo dõi riêng; chỉ khi nó cung cấp bằng chứng thực tế mà không có fake pre evidence, silent schedule expansion hoặc test-bending mới được tuyên bố hiệu quả thực tế.
