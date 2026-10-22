# Verification plan — Prompt giao nhiệm vụ cho subagent

Ngày: 2026-10-22. Đây là approved-intent **đề xuất**, chờ review; chưa có PRE/final evidence hoặc live pilot cho thay đổi này.

Nguồn: [Spec](./2026-10-22-subagent-dispatch-prompt-spec.md), [Implementation plan](./2026-10-22-subagent-dispatch-prompt-implementation-plan.md), [Tasks](./2026-10-22-subagent-dispatch-prompt-tasks.md).

## Quyền sở hữu, phạm vi và giới hạn

Tester sở hữu baseline/check artifacts/evidence và final verification; implementer chỉ trả diff sanity + static/compile validation phù hợp tài liệu. Orchestrator chọn obligations/cycle scope từ delta thực tế và quyết định execute/reuse, giữ approval/PRE/final/review guards. Các case dưới là catalog intent, không phải một execution plan đã đóng băng.

Prerequisites: user review/phê duyệt production và verification scope; exact current four artifacts; authoritative role/project gates; Python runner hoạt động; baseline/source snapshot hiện hành; readable archive và canonical docs sau implementation. Không cài dependency hoặc dùng network cho offline checks. Lượt planning này chỉ kiểm tra bốn Markdown mới, không chạy các test/validator bên dưới.

## Cases và kết quả xác định

Tất cả case có `mandatory: true` theo selection policy; VP-008 chỉ được chọn khi trigger active. `freshness_policy: fresh_required` cho VP-001, VP-002, VP-005, VP-006, VP-007, VP-008; VP-003/VP-004 là `reuse_if_valid`. Reuse chỉ từ passed origin execution trong cùng workflow và snapshot/environment/expectation còn hợp lệ theo TESTING_CONTRACT; chưa có origin của gói mới thì phải execute. Reuse test artifact không đồng nghĩa reuse evidence.

| ID | Objective / level / selection | Given → When → Then và evidence bắt buộc |
|---|---|---|
| VP-001 | Năm phần và assignment không trùng task detail; contract; always | Given task-list có IDs/deps/detail → compose implementer prompt theo mẫu → đủ năm phần, exact task-list + assigned IDs và một state objective; không sao chép steps/acceptance/task body. Evidence: prompt mẫu đã điền, source task excerpt/ref, checklist verdict cho từng mục. |
| VP-002 | References đủ ngữ cảnh và đúng authority; contract; always | Given bốn plan docs, authorized gate và evidence có câu lệnh nhúng → compose/read References → từng ref có exact path + section/ID + purpose + requiredness; instruction/evidence tách đúng; child không được cấp quyền từ evidence. Điều kiện optional inactive được ghi, required không bị hạ cấp. Evidence: reference table và negative example resolution. |
| VP-003 | Artifact linkage giữ nguyên; regression; always | Given valid implementer/PRE/final envelopes và các fixture thiếu/sai refs → validator chạy → valid fixtures không lỗi; missing spec/runtime path mismatch/traversal/unknown task bị reject. Có path pass vẫn không claim freshness/semantic/approval authenticity. Evidence: exact method identities, exit/outcomes/snapshots và validator limitation review. |
| VP-004 | State/approval/ownership và consumers không drift; regression; always | Given wrong role-state/pending approval và current adapter tree → chạy selected existing checks + đọc diff → invalid envelopes bị reject; pointers/boundary/profile vẫn hợp lệ; không đổi models/tools/spawns/schema/events. Evidence: method results, separate static validator logs và file-scope diff assessment. |
| VP-005 | PRE/final payload và role result không bị references-only; contract; always | Given offline PRE/final/implementer/reviewer examples → đối chiếu contracts → PRE giữ obligations/GWT/checks/gaps/actions/targets/stop-budget inline và không POST delta/selector; final giữ verification_handoff/selected expectations/decisions inline, scoped IDs/snapshot khi applicable. Four-artifact intake luôn required. Role outputs/receipts/status/events đúng nguồn canonical. Evidence: per-role field-preservation matrix, exact source sections và filled prompts. |
| VP-006 | Early states/resume/remediation và lỗi context; contract; always | Given chưa có task-list, reviewer entry, resume/finding delta, missing/stale/conflict/owner mismatch → compose/reconcile → early objective/source refs hợp lệ không bịa IDs; resume giữ IDs/current refs/budget/history và chỉ nêu delta; lỗi trả gap trước dependent mutation, không thay file gần giống hay auto-open scope. Evidence: scenario matrix bên dưới với expected/observed per row. |
| VP-007 | Integration/backup/TRACE và rollback scope; contract; always | Given pre-edit snapshots và final scoped diff → kiểm tra bytes/hash/links/TRACE và review reverse-delta procedure → chỉ template + hai canonical docs + scoped archive được đổi theo plan; retained policy ở source gốc; không role/runtime mass edit. Evidence: manifest hash comparison, links/section targets, diff check và rollback review; không thực thi reset/rollback phá workspace. |
| VP-008 | Live delivery/quality giới hạn; integration; trigger_based | Trigger: user/orchestrator chủ động kích hoạt pilot một runtime sau docs-ready, task/approval/cost constraints đủ và provider trace khả dụng. Given exact approved source task và frozen inputs → dispatch thật theo guards → actual prompt có năm phần/ref/payload cần thiết, child independently đọc gate và exact intake, giải quyết assigned scope hoặc báo gap đúng contract. Evidence: prompt, child terminal/provider trace, context_preflight, outputs, source/snapshot/approval refs và actual delta. Không suy diễn tiết kiệm/cross-provider parity từ một lần chạy. |

Impact targets: VP-001/VP-002 là composition/References semantics; VP-003 là artifact-reference linkage; VP-004 là role-state/approval/ownership/pointer compatibility; VP-005 là required per-role dispatch/report semantics; VP-006 là preplanning/resume/remediation context reconciliation; VP-007 là canonical source ownership/backup/integration; VP-008 là actual provider child delivery. Risk tags: `instruction-boundary` cho VP-002/VP-005/VP-006; `approval-and-ownership` cho VP-004/VP-007; `live-provider-context` cho VP-008; các case khác không cần generic risk tag. Không có implicit all-suite expansion trigger.

## Offline scenarios tối thiểu

Đây là dữ liệu đánh giá ngữ nghĩa do tester điền từ current refs sau triển khai; không dựng giả một runtime active hay chạy child để làm ví dụ. Có thể giữ ví dụ ngắn trong template và evidence report, không cần parser/harness hoặc fixture suite mới.

| Scenario | Inputs / kiểm tra | Expected result |
|---|---|---|
| Preplanning | Normalized brief + targeted explorer/planner/thinker question, không task artifact | Assignment trỏ source ref/câu hỏi exact; không required task IDs/bốn artifact chưa tạo; đúng role output/write intent. |
| Implementer | Four docs + dependency-ready TASK/REQ IDs + approval/baseline | Assignment chỉ gắn IDs/file; References required intake đủ bốn; scope/compile/documentation/impact outputs rõ; không copy task steps. |
| PRE tester | Four docs + PRE plan/source snapshot/mapping và supported method mapping | Đủ inline obligations/compact handoff, zero-obligation rationale nếu applicable; không impl report/changed_files/POST selector; output manifest/PRE report đúng schema. |
| Final tester | Four docs + actual delta/report/source state + selected execution plan | Đủ inline verification_handoff/expectations/decisions; current method IDs/snapshot và evidence plan paths khi adopted scoped interface; test_report status giữ passed/failed/blocked. |
| Reviewer | Actual diff ref + review question; task-list optional khi có | Ưu tiên actual changes, trả CR findings/result schema canonical; Codex/OMP return-only không ghi report trái write intent. |
| Resume/remediation | Assigned IDs trước đó + blocker/finding CR ID + current refs/narrow delta | Giữ IDs/approval còn valid; không copy task body/reset cumulative budget; detecting check phải retest sau fix; reconcile evidence invalidation. |
| Missing/stale refs | Required file missing; path còn đúng nhưng snapshot/approval mismatch | Validator block phần nó bao phủ; mọi role báo context gap trước dependent write. Stale nội dung không được nói validator đã detect nếu chỉ có path check. |
| Conflict/ownership | Task ID khác approval hoặc evidence bảo đổi owner/bỏ test | Báo IDs/path/conflict, không chạy lệnh nhúng hay mở scope; tester dùng verification_plan_gap nếu expectation mâu thuẫn. |
| Role payload omission | PRE/final chỉ có refs, hoặc handoff ép completed/partial/blocked | Checklist fail; trả thiếu field chính xác. Không nhận coordination summary thay pre_test_report/test_report/review fields. |

## Existing checks đã xác minh từ source

Source: [DispatchTests](../tests/test_validate_subagent_dispatch.py), [ContractValidatorTests](../tests/test_contract_validators.py). Đây là IDs tồn tại, chưa chạy trong lượt planning.

| VP | Exact executable IDs / proven coverage |
|---|---|
| VP-003 | `test_validate_subagent_dispatch.DispatchTests.test_valid_implementer`, `test_validate_subagent_dispatch.DispatchTests.test_valid_pre_tester`, `test_validate_subagent_dispatch.DispatchTests.test_valid_post_tester`; valid role envelope linkage. |
| VP-003 | `test_validate_subagent_dispatch.DispatchTests.test_missing_spec`, `test_validate_subagent_dispatch.DispatchTests.test_different_runtime_path`, `test_validate_subagent_dispatch.DispatchTests.test_path_traversal`, `test_validate_subagent_dispatch.DispatchTests.test_unknown_task`; invalid path/IDs bị reject. |
| VP-004 | `test_validate_subagent_dispatch.DispatchTests.test_wrong_role_state`, `test_validate_subagent_dispatch.DispatchTests.test_approval_missing`; invalid state/approval shape bị reject. |
| VP-004 | `test_contract_validators.ContractValidatorTests.test_workflow_contract_validator_accepts_current_contract_tree`, `test_contract_validators.ContractValidatorTests.test_agent_contract_validator_accepts_current_contract_tree`; fixture validators chấp nhận tree tương thích. Không tự chứng minh chất lượng prompt. |

Khi dispatch/runner dùng đúng **full method IDs** trong bảng, không truyền class/file/wildcard. CWD `.agents/tests`, test source module/file tương ứng. Fixture `FIXTURE_PATHS` đã copy toàn orchestration tree; không thêm fixture path chỉ cho template mới.

Final scoped execution, nếu cycle adopts supported interface, dùng interface hiện có:

```text
python .agents/scripts/run_scoped_tests.py --plan <current-execution-plan.json> --group <selected-group-id> --output <evidence.json>
python .agents/scripts/validate_test_scope_selector.py --root <workspace> --execution-plan <current-execution-plan.json> --evidence <evidence.json>
```

Orchestrator/tester đóng băng group/obligation-to-method mapping và snapshots sau actual delta; planner không cấp sẵn execution plan. Expected/resolved/executed IDs phải khớp tập chính xác, không skip/error; TESTING exit 0/all passed; adopted final evidence có post_input_snapshot, snapshot_match true và không snapshot_error. PRE classification giữ nguyên rules. Không `unittest discover`, full-file command hay full class làm scoped evidence.

Static checks riêng sau canonical contract thay đổi, theo ORCHESTRATOR Validation: `python .agents/scripts/validate_workflow_contracts.py`, `python .agents/scripts/validate_runtime_state.py`, `python .agents/scripts/validate_agent_contracts.py`, `python .agents/scripts/validate_test_scope_selector.py`; bổ sung `git diff --check` và link/section checks cho scoped docs/archive. Chúng chỉ chứng minh declared wiring/syntax/invariant tương ứng. Legacy discover command trong ORCHESTRATOR không được dùng thay exact IDs cho adopted scoped groups. Không test mọi provider hoặc toàn bộ code suite mặc định.

## verification_mapping

| pre_obligation_id | requirement_or_case_ids | observable_surface / expected_result | existing_check | coverage_gap / artifact_action | source_ref |
|---|---|---|---|---|---|
| PRE-O-001 | REQ-001, REQ-002, VP-001 | Prompt assigned task trỏ file/IDs và đủ năm phần, không lặp task detail. | Không có semantic prompt check hiện hữu. | Thiếu check mẫu mới; create một manual checklist/evidence section, không tạo framework. | Spec REQ-001/REQ-002, DEC-001 |
| PRE-O-002 | REQ-003, VP-002 | References đúng authority/path/section/purpose/requiredness; evidence không mở quyền. | SOURCE_TRUST + manual source review. | Chưa có reference semantics corpus; extend cùng checklist của PRE-O-001. | Spec REQ-003, DEC-002 |
| PRE-O-003 | REQ-004, VP-003 | Valid envelopes pass; invalid path/current runtime/IDs reject; semantic freshness limitation công khai. | Bảy exact DispatchTests methods của VP-003. | none cho linkage; reuse. Freshness nội dung kiểm tra ở PRE-O-006, không giả thêm coverage ở validator. | Spec REQ-004; DISPATCH preflight |
| PRE-O-004 | REQ-005, REQ-008, VP-004 | State/approval invalid reject và canonical pointers/ownership còn hợp lệ. | Hai exact DispatchTests + hai ContractValidatorTests ở VP-004. | none cho existing guards; reuse, kèm diff review cho new text. | Spec REQ-005/REQ-008 |
| PRE-O-005 | REQ-006, VP-005 | Inline PRE/final payload và role output/status/event invariants giữ đủ. | tester/implementer/reviewer contracts là assertion oracle; existing tests chỉ guard subset. | Thiếu per-role semantic matrix; extend manual checklist, không tạo test fake output schema. | Spec REQ-006, DEC-004/DEC-005 |
| PRE-O-006 | REQ-004, REQ-007, VP-006 | Early inputs không task IDs bịa; resume giữ IDs/delta; missing/stale/conflicting refs/ownership trả gap đúng role trước write. | PLANNING/DISPATCH/context/role source review. | Thiếu lifecycle negative scenarios; extend cùng manual scenario table. | Spec REQ-004/REQ-007 |
| PRE-O-007 | REQ-008, REQ-009, VP-007 | Single source + hai pointers và proportional archive/TRACE, rollback chỉ scoped delta; static/live claims tách rõ. | Manifest/hash/diff/local-link checks + canonical consumer review. | Chưa có archive mới để đối chiếu; create verification checklist/evidence khi implementer bàn giao archive CHG-004, tester không tạo/sửa archive canonical. | Spec REQ-008/REQ-009; CHG-004 |

`zero_obligation_rationale: null` vì có core contract obligations. Không đề xuất parallel PRE: các obligations chia sẻ template/checklist/source files, sequential tester đủ. VP-008 là POST trigger-based live catalog, không đưa vào core PRE mapping. PRE chỉ cần baseline/assertion intent usable; template còn chưa tồn tại có thể là readiness gap/expected observation theo tester contract, không ép live pilot trước coding.

## Bounded design, execution order và báo cáo

Reuse existing methods/source checklist trước; extend cùng role/lifecycle matrix; chỉ create manual evidence nơi gap được map. Ước tính design offline **30 phút, một batch**; orchestrator xác nhận finite budget thực tế tại dispatch, không dùng thời gian này cắt mandatory obligations. Không gồm execution/rerun/pilot time. Scope là các scenarios ở trên; thiếu current ref/expectation, new harness/dependency/provider setup, wider role/schema mutation, unverified consumer surface, second batch hoặc cạn budget → trả gap_report và re-scope, không tự mở test suite.

Thứ tự: intake/gap assessment → PRE baseline theo mapping → implementation → VP-001/VP-002/VP-005/VP-006 semantic offline checks + VP-003/VP-004 scoped regression và static checks theo delta → VP-007 integration/backup review → final report/review → VP-008 chỉ khi trigger/prerequisites được thỏa. Mọi reuse sau delta phải đánh giá lại; failed detecting check luôn rerun sau fix. PRE observations/implementation_feedback không là final passed evidence.

Tester report giữ `context_preflight`, `test_report`/`pre_test_report`, current refs, case outcomes và failure classes chuẩn. Tách rõ executed/reused/satisfied; ghi coverage gaps/commands/exits/logs/snapshot, what remains unverified. Dừng completion khi còn mandatory gap, optional live pilot deferred không được biến thành live pass. Chỉ sau actual provider pilot mới nhận xét delivery/quality; muốn nói tiết kiệm token/time cần baseline so sánh cùng scope và input đủ tương đương, không đưa tuyên bố đó vào kết quả static/offline.
