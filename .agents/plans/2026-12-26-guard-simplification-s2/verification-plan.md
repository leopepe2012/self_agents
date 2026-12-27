# Bước 2 — Kiểm chứng S3

[Việc cần làm](tasks.md) · [Thay đổi](implementation-plan.md). Theo quy trình dọn test của [bước 1](../2026-12-26-guard-simplification-s1/verification-plan.md). Dùng lại fixture, không dùng lại kết quả chạy. PRE ghi ca nào đang đỏ và lý do. Lỗi import hoặc selector rỗng không chứng minh hành vi. TESTING chạy trên host mới.

```json
{"planning_trace_version":1,"verification_plan":{
"objective":"Huỷ được dù child mất. Chỉ kết quả của lượt hiện hành mới có giá trị.","source_acceptance_criteria":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006"],"environment":{"prerequisites":["Python 3.12","Git","Node","OMP"],"constraints":["Chỉ ghi fixture tạm. Không chạy prune hay kiểm sâu trên hồ sơ thật."]},"cases":[
{"id":"VP-001","requirement_refs":["REQ-001","REQ-006"],"objective":"Huỷ không phụ thuộc recovery","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["host cancel"],"risk_tags":["public-contract"],"triggers":[],"setup":["State từ template bốn model và fixture crash"],"inputs":"Từng state chưa kết thúc, claim mơ hồ, marker, publication dở và control hỏng","steps":["A1","E"],"expected_result":"CANCELLED, đủ bốn danh sách, không sửa Git hay tự nhận kết quả. Vẫn từ chối sai quyền, consent hoặc revision.","evidence_required":["Tên state, kết quả, revision và ref trước/sau"]},
{"id":"VP-002","requirement_refs":["REQ-002","REQ-006"],"objective":"Khoá tự nhả","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["state_lock"],"risk_tags":["concurrency"],"triggers":[],"setup":["Hai process trên cùng state"],"inputs":"Chủ sống, chết và file lock cũ","steps":["A2"],"expected_result":"Chỉ một writer ghi, sau khi chủ chết ghi tiếp ngay. Stale CAS thất bại.","evidence_required":["Mã thoát process và byte state"]},
{"id":"VP-003","requirement_refs":["REQ-003","REQ-006"],"objective":"Một lần nhận return","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["finalize-return"],"risk_tags":["role-boundary"],"triggers":[],"setup":["run_stages"],"inputs":"Fresh, failure, review, lỗi trước CAS và mất ack","steps":["B","E"],"expected_result":"Hoặc không đổi gì, hoặc một lần ghi đủ resolution, acceptance và stage evidence. Không chuyển failure thành pass.","evidence_required":["CAS, operation và kết quả review"]},
{"id":"VP-004","requirement_refs":["REQ-004","REQ-006"],"objective":"Chạy lại đúng việc","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["claim, callback, Git"],"risk_tags":["concurrency"],"triggers":[],"setup":["Fixture PRE và workspace thật trong repo tạm"],"inputs":"Return hỏng hoặc mất, trước/sau tích hợp, child cũ báo muộn","steps":["C","E"],"expected_result":"Giữ HEAD, không nợ mới, claim mới chạy được. Lượt cũ không ghi. Vẫn phải có test và review thật.","evidence_required":["Hai attempt ID, OID, baseline và revision"]},
{"id":"VP-005","requirement_refs":["REQ-005","REQ-006"],"objective":"Gỡ hết đường cũ","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["host, CLI, adapter, model, domain"],"risk_tags":["global-runtime"],"triggers":[],"setup":["Checkout nhánh"],"inputs":"Import, startup, registry và liên kết","steps":["D","E","F"],"expected_result":"Không còn caller chết. Host khởi động, inventory không đọc sâu. Script giảm.","evidence_required":["Kết quả validator, boot, số dòng"]},
{"id":"VP-006","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006"],"objective":"Chốt cả bước","level":"regression","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["Bốn lát cùng nhau"],"risk_tags":["role-boundary"],"triggers":[],"setup":["Bản cuối, không dùng capture cũ"],"inputs":"A–D và các matrix CI","steps":["A1–D","G"],"expected_result":"Đủ ca, không selector rỗng, toàn bộ job đạt.","evidence_required":["Lệnh, số ca, mã thoát và URL CI theo commit"]}
],"execution_order":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006"],"verification_mapping":[
{"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","REQ-006","VP-001"],"observable_surface":"submit, inspect, operation","expected_result":"Mọi state mở đều huỷ được; đủ quan sát và replay không ghi.","existing_check":"SessionlessCancelRaceTests, SessionlessGitCrashWindowTests, SessionlessCorruptionTests","coverage_gap":"Thiếu ma trận host và trường hợp mơ hồ.","artifact_action":"extend","source_ref":"spec.md REQ-001"},
{"pre_obligation_id":"PRE-O-002","requirement_or_case_ids":["REQ-002","VP-002"],"observable_surface":"state_lock","expected_result":"Process chết không cần phục hồi lock.","existing_check":"StatePublicationTests.test_shared_lock_and_stale_writer","coverage_gap":"Thiếu chủ chết khi đang giữ khoá.","artifact_action":"extend","source_ref":"spec.md REQ-002"},
{"pre_obligation_id":"PRE-O-003","requirement_or_case_ids":["REQ-003","VP-003"],"observable_surface":"finalize-return","expected_result":"Ghi đủ một lần kể cả review.","existing_check":"test_publisher_s2_fresh_return_and_late_fences, test_publisher_s2_review_receipt_readiness","coverage_gap":"Bỏ giả định journal trong helper; giữ chèn lỗi.","artifact_action":"reuse","source_ref":"spec.md REQ-003"},
{"pre_obligation_id":"PRE-O-004","requirement_or_case_ids":["REQ-004","VP-004"],"observable_surface":"claim và checkout","expected_result":"Lượt mới chạy từ HEAD hiện hành, không có nợ từ return thiếu.","existing_check":"test_p2_v006_non_delivery_then_replacement_pre_is_admitted_with_original_role_phase_and_scope","coverage_gap":"Chưa có claim trực tiếp cả hai phía tích hợp.","artifact_action":"extend","source_ref":"spec.md REQ-004"},
{"pre_obligation_id":"PRE-O-005","requirement_or_case_ids":["REQ-004","VP-004"],"observable_surface":"native callback","expected_result":"Sự kiện lượt cũ không đổi byte state hay được nhận thay lượt mới.","existing_check":"test_knowledge_recovery.py:862–1150","coverage_gap":"Phải bỏ giả định lưu late_events.","artifact_action":"extend","source_ref":"spec.md REQ-004"},
{"pre_obligation_id":"PRE-O-006","requirement_or_case_ids":["REQ-005","REQ-006","VP-005","VP-006"],"observable_surface":"host mới, tài liệu và CI","expected_result":"Host nhận yêu cầu thật. Quyền, workflow và ràng buộc §2 còn hiệu lực.","existing_check":"StatePublicationTests.test_p1_v003_host_bridge_server_lock_capability_and_cooperative_limit và validators","coverage_gap":"Đối chiếu thủ công các tên đã bỏ, không thêm test ghim danh sách.","artifact_action":"reuse","source_ref":"spec.md REQ-005, REQ-006"}
],"zero_obligation_rationale":null,"non_goals":["Không khôi phục hồ sơ cũ. Không kiểm chứng writer cũ đã dừng."]}}
```

## Dọn test ngay khi đổi hành vi

Mốc `95404a8`. Tên ngắn trỏ `.agents/tests/test_knowledge_<tên>.py`, trừ khi ghi khác. DELETE gồm import, nhánh fixture, patch, helper, selector và comment chỉ phục vụ ca bỏ. UPDATE bỏ riêng vế hết hiệu lực. KEEP giữ nguyên mục tiêu, không lấy việc đổi tên làm lý do bỏ. Không thêm test chỉ để chứng minh API đã biến mất.

| Lát | File, nhóm | Xử lý |
|---|---|---|
| A | `test_runtime_state_publication.py` 7, 300–410, 512–637, 1165–1180 | DELETE `test_failed_cleanup_does_not_imply_uncommitted_state`, `test_confirmed_commit_survives_cleanup_failure` nếu chỉ làm hỏng `.lock`. UPDATE `test_staged_guard_*` thành kiểm busy và token, pending snapshot đi thẳng vào `inspect`. KEEP thay state thật, lỗi sau replace, guard malform/race, ack và stale. |
| A | activation:390–423; bootstrap:176–283 | DELETE lỗi cleanup giả. UPDATE `test_existing_lock_not_removed` thành publish thành công vẫn giữ byte lock cũ. Thay phục hồi bootstrap sau hard exit bằng chạy lại, giữ kiểm shared checkout. |
| A | crash_recovery:610–879,1326–cuối | DELETE `LockRecoveryTests`, `DelegatedWriterLockRecoveryTests`, `_assert_lock_recovers`, `test_p2_v010_attributable_bootstrap_lock*` và `_b_has_fence`. UPDATE race trước/sau admission, terminal, plan/integrate/revert cả hai cửa sổ: so đúng refs/index/worktree lúc vừa crash, không settlement, không drift fence. KEEP helper `_b11_*` còn caller, `PlanPublicationNegativeTests`, `PlanPublicationRecoveryTests` độc lập. |
| A | round2:664–730,1363–cuối | UPDATE 664 giữ callback sai quyền. DELETE 692, import `recovery_control`, ba ca `p2_v012` và helper giữ/thả fence, scan, drift riêng. KEEP `test_s1_*`, quarantine và các hàm chung của `SessionlessCorruptionTests`. UPDATE 1966,2016,2083 thành báo ref hỏng, pending và đường dẫn không rõ; giữ conflict/replay. |
| A | candidate_integration:122–124,1880–1924,4707,7059,7324,7883 | DELETE probe lock/orphan, `test_final_anchored_cancel*`, `test_final_cancel_recorded_revert*` chỉ chứng minh anchor/settlement. UPDATE các nhánh trong `run_stages` và `idle_cancel_stage`: giữ sai quyền, thiếu quyết định, stale, huỷ sau accepted ở mọi delivery. Bỏ kỳ vọng từ chối vì đang bận. |
| A | core:583, `test_contract_validators.py:1292`, default_activation:185, recovery:1747 | UPDATE tên guard và ca sửa sai model (thay guard thật bằng giá trị sai). KEEP bypass, consent và lineage. Không thêm test văn bản. |
| A | `test_knowledge_recovery.py` | DELETE `test_p1_v007_stale_and_altered_publication_lock_not_excluded`. UPDATE `test_p1_v007_uncertainty_precedes_refusal_and_own_lock_is_excluded`: bỏ phần lock và guard, đổi tên, giữ uncertainty trước refusal. UPDATE `test_p1_v007_state_and_evidence_uncertainty_matrix`: chỉ bỏ vế `orphan-arm.json`, giữ các vế khác, kể cả JSON không đọc được (`T3-unparseable.json`). UPDATE `test_p1_v007_publication_refuses_changed_evidence_and_retains_state`: bỏ khối `alter_lock`, `operation="arm"` và vế `orphan-arm.json`, giữ evidence đổi, marker sống, CAS cũ, core work còn tồn và publish cuối thành công. Lý do: mục A bỏ `publication_lock`, `own_lock`, `guard` và `orphan_arm` khỏi quan sát/refusal. |
| A/B/D | activation:219; `test_knowledge_core_task_guard.mjs:1238–1258,1530–1546`; `test_advisor_reconciliation_stage3.mjs:127–136`; `.omp/extensions/enforce-agent-boundaries.test.mjs:188,433` | DELETE list recovery ở activation, ca CLI operator và vòng gọi recovery giả. UPDATE mẫu import và danh sách tool khi module bị xoá. KEEP các kiểm sai quyền hiện hành, compile-only còn dùng, missing session, advisor, VP-022 veto thật, stale lock OS và lifecycle. |
| B | core:12–85; recovery:21–39; default_activation:88; activation:1011 | DELETE hai ca chỉ ghim encoding journal và `IndexedReturnRoutingTests`. KEEP `test_w05b_preparation_approved_shape_and_compile_consistency`, snapshot, native pilot refusal. UPDATE phase còn dùng và publish qua `finalize-return`. |
| B | `test_knowledge_crash_recovery.py` | UPDATE `test_s3_cancel_reports_partial_state`: chỉ bỏ phần tạo hold trong fixture và kỳ vọng về hold. KEEP boundary, hai claim không khớp, child sống và đã kết thúc, marker, evidence mất, history sai và pending Git. |
| B | candidate_integration:3056–3161, 5339–5481, 7888–7944; recovery:1149,1665 | DELETE `test_publisher_s2_original_index*`, `test_w01b_bound_indexed_prepared*`, fixture `indexed`, nhánh prepared/hold, journal mutation và imports kể cả `getattr`. UPDATE `run_stages`, `publisher_s2_final_checks`, review, caller `commit`/`review-commit`, acceptance và index. KEEP raw sai dispatch/compile, conflict, thay dữ liệu trước replace, normalized, failure, report, history hash và `core_lifecycle_captures`/`g1_shared_armed_capture`. |
| C | recovery:862–1150,1566–2183; round2:1140; crash_recovery:1889 | UPDATE callback muộn, `test_p2_v006_non_delivery_of_integrated*`, `debted()` và mọi fixture lấy debt từ non-delivery sang **failure thật đã tích hợp** cho successor, revert, remediation và invalidation. KEEP quyền, receipt bất biến, empty delta, grant, hết lượt, consent, `p2_v018` vế non-delivery. |
| C | core:200; candidate_integration:275–278,4449,6456; `test_runtime_state_publication.py:638,689` | UPDATE chỉ từ chối khác việc, baseline cũ hay claim trùng. Chuyển nhánh gọi lại cùng việc sang claim mới; giữ số lượt, thứ tự, caller helper `run_stages` và coverage veto. KEEP competing claims, không miễn stale. |
| C | `test_tester_stage.py` | UPDATE `test_s3_replace*`: thay lượt tester còn giữ claim sau `delivered` hoặc `handle_lost`. `core-prepare` chỉ xem trước, claim giữ token và unit, đưa cycle về `waiting`, xoá verdict, `returned_at`, report đã giao, `delivery_dependencies` và kết quả đã niêm phong của riêng unit PRE đó. Từ chối đóng bằng đúng byte report lúc thay, nhận report mới hợp lệ. |
| C | `test_contract_validators.py` | DELETE `test_state_model_projections_and_bytes_match_the_pinned_originals`: ca này ghim hash của các state model cũ mà CHG-002 đã chủ ý thay đổi. `validate_workflow_contracts.py` vẫn kiểm tra các model. |
| D | core:145–198; recovery:141–216,481,1324,2144–2183; crash_recovery:960,1048–1257 | DELETE `OutstandingStopAssessmentTests`, partial, lease, no-start, cleanup pending, `RetainedMarkerRepairTests` và helper riêng. UPDATE ca refusal giữ cấm giả test pass; crash quanh snapshot bỏ action `interrupted` và `late_events`. KEEP terminal thật và reconcile snapshot đúng OID. |
| D | candidate_integration:111,1953–2067,2973–2996,4449–4755,6456,8138; default_activation:155 | DELETE `test_w01b_*` còn lại, recovered-no-start, interruption-only, cờ stop, partial, scan, repair, status và phase `core-recovery-status`. UPDATE nhánh trộn để giữ veto thật, blocked/resume, review, accepted cancellation; không xoá lớp fixture dùng chung. |
| D | operator_recovery:12–cuối; `test_runtime_state_publication.py:1560`; `test_knowledge_core_task_guard.mjs:638–823` | KEEP `WindowsProcessRowsTests`, identity, liveness và provider thật. UPDATE Linux/Mac bỏ riêng scan. DELETE Windows descendant scan, ba ca từ 458, helper consent/interrupt riêng, `record-decision`, durable stop và adapter interrupted. Không bỏ toàn file. |
| A–D | worktree:252, `test_prune_runtime_artifacts.py:109`, `test_knowledge_documentation.py:120`, `test_tester_stage.py` | KEEP byte workspace nghỉ (disposition nội bộ snapshot không phải host action), prune từ chối history hỏng, links còn dùng và gate PRE/TESTING. |
| A–D | `.github/workflows/agent-contracts.yml:250–290,295–339` | UPDATE ngay A: bỏ selector 252,254,277–279,281; đổi 258,282–286 theo tên thực, thêm `test_runtime_state_publication.StatePublicationTests.test_s3_dead_state_writer` và `test_knowledge_crash_recovery.SessionlessCancelRaceTests.test_s3_cancel_every_nonterminal`. Không bỏ canary Git. KEEP 308, worktree, VP-022 và discovery theo file. Nếu đổi tên ca ở C/D sửa selector cùng commit. |
| A–D | `unittest_shard.py:16–35`, `validate_workflow_contracts.py:115–140,537,567`, `test_contract_validators.py:2333–2554` | KEEP trọng số default không đổi ID, candidate table rỗng và trọng số mặc định; không cân lại shard. UPDATE validator guard, bỏ phân biệt idle và thêm standalone. KEEP danh sách enrollment prune/accept/selector và default shard. Bỏ mục chỉ khi suite thật biến mất. |

## Lệnh từ gốc checkout

Từ lát C, TESTING chạy toàn bộ từng tệp test đã sửa trong lát vì các ca chọn lọc ở lát A đã bỏ sót hồi quy trong `round2` và lỗi ghim hash nêu trên.

Chạy riêng từng lệnh, `-v` phải có đúng ca, không skip. Không gọi shell để import bridge. Dùng tiến trình host thật qua test hiện có. Capture chỉ dùng lại trong cùng lát và cùng nguồn; đổi lát bỏ biến `CORE_LIFECYCLE_CAPTURES_DIR` hoặc chọn thư mục tạm mới. Lệnh dài giao main chạy foreground. Không chạy cả suite Node trên Windows ở mỗi lát.

**A1.** Trong `SessionlessCancelRaceTests`, `test_s3_cancel_every_nonterminal` duyệt từng row chưa terminal lấy từ model, kể cả trước bootstrap và `BLOCKED`. Gọi host thật trong repo tạm riêng. `test_s3_cancel_reports_partial_state` trộn boundary armed, hai claim không khớp, child sống, terminal đã biết, marker, hold, evidence mất, history sai và pending Git. Kiểm từng ID, path, mục không đọc được; mất ack rồi tra và replay; không đổi Git hay ghi lần hai. Không dùng trạng thái hỏng để cấp phép thao tác khác.

```bash
python -m unittest discover -s .agents/tests -p test_knowledge_crash_recovery.py -k test_s3_cancel -v
python -m unittest discover -s .agents/tests -p test_knowledge_default_activation.py -k active_early_cancellation -v
python -m unittest discover -s .agents/tests -p test_contract_validators.py -k implementation_cancel -v
python -m unittest discover -s .agents/tests -p test_knowledge_round2.py -k test_p2_v013_cancel -v
```

**A2.** `StatePublicationTests.test_s3_dead_state_writer`: đợi child báo đã vào `state_lock`, thử ghi cạnh tranh, kết thúc process, đợi exit bằng API subprocess, ghi tiếp bằng revision hiện hành. Không sleep, không xoá file. Kiểm lock cũ bằng ca activation đã đổi.

```bash
python -m unittest discover -s .agents/tests -p test_runtime_state_publication.py -k test_s3_dead_state_writer -k shared_lock_and_stale_writer -k changed_state_after_lock -v
python -m unittest discover -s .agents/tests -p test_knowledge_activation.py -k existing_lock -v
```

**B.** Sửa probe chèn lỗi trước replace của publisher. Đếm CAS trên file state, không đếm evidence. Kiểm đủ kết quả sau đúng một CAS, replay operation không tăng cycle. Không tạo ca mới.

```bash
python -m unittest discover -s .agents/tests -p test_knowledge_core.py -k test_w05b -k test_p1_v011 -v
python -m unittest discover -s .agents/tests -p test_knowledge_candidate_integration.py -k test_publisher_s2_fresh -k test_publisher_s2_review -k test_publisher_s2_verified_failure -v
python -m unittest discover -s .agents/tests -p test_runtime_state_publication.py -k lost_ack -k lost_reply -v
```

**C.** Trong recovery, dùng fixture PRE cho `test_s3_replace_before_integration`, `test_s3_replace_after_integration`, chuyển ca :862 thành `test_s3_replace_ignores_late_callback`. Không gọi non-delivery trước. Tách thiếu terminal và terminal có return sai. So HEAD, byte, baseline, không nhập delta chưa tích hợp. Kiểm vẫn không được publish pass hay hoàn tất. Thử claim sai việc trước, đúng việc sau; kiểm claim cũ còn sau lỗi. Gửi start, terminal, handback cũ sau claim mới, so byte state và marker. Kết thúc lượt mới bằng return đúng của nó.

```bash
python -m unittest discover -s .agents/tests -p test_knowledge_recovery.py -k test_s3_replace -k test_p2_v007_integration_receipt -k test_p2_v006_exhausted_budget -v
python -m unittest discover -s .agents/tests -p test_tester_stage.py -k test_s3_replace -v
python -m unittest discover -s .agents/tests -p test_runtime_state_publication.py -k competing_claims -v
```

**D.** Xác thực vòng đời và quyền còn lại. Node chỉ chọn một ca không cần dựng capture dài.

```bash
python -m unittest discover -s .agents/tests -p test_knowledge_operator_recovery.py -k second_instance_host_identity -v
python -m unittest discover -s .agents/tests -p test_knowledge_recovery.py -k native_lifecycle_correlates -k substituted_child -v
node --test --test-name-pattern='^p1-v002: non-main host bridge' .agents/tests/test_knowledge_core_task_guard.mjs
```

**E.** Sau mỗi lát: main chạy compile, kiểm import qua discovery không chạy test (`errors` phải rỗng), `node --check` rồi restart OMP như [tasks](tasks.md). Tester dùng ca mở `--host-server`, phải nhận phản hồi và đóng được. Compile riêng không chứng minh import. Đối chiếu mọi import lười của module xoá với bảng trên.

```bash
python -m compileall -q .agents/scripts .agents/tests
python -c "import unittest; loader=unittest.TestLoader(); tests=loader.discover('.agents/tests'); assert tests.countTestCases() and not loader.errors, loader.errors"
node --check .agents/scripts/knowledge-core-task-guard.mjs
node --check .omp/extensions/advisor-reconciliation-gate.mjs
python -m unittest discover -s .agents/tests -p test_runtime_state_publication.py -k host_bridge_server_lock_capability -v
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
```

**F.** Cuối bước, đọc diff tài liệu và dùng công cụ grep trên script, hook, test, CI, hợp đồng đang dùng: không còn reader lock, tên module hoặc action đã bỏ. Không tìm trong log cũ. `--inventory` trên checkout có dữ liệu gốc phải cho 7 `CANCELLED` đã xong; checkout không có dữ liệu cho danh sách rỗng. Không chép dữ liệu thật vào nhánh. Dòng xoá trừ thêm phải dương.

```bash
python .agents/scripts/knowledge_inventory.py --inventory --root .
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
python .agents/scripts/audit_runtime_compatibility.py
python .agents/scripts/check_result_contract.py --validate-registry --root .
python -m unittest discover -s .agents/tests -p test_knowledge_documentation.py -k relocated_documents -v
python -m unittest discover -s .agents/tests -p test_prune_runtime_artifacts.py -k refuses_unverified_history -v
git diff --numstat 95404a8 -- .agents/scripts .omp/extensions/advisor-reconciliation-gate.mjs
```

**G.** Sau review và commit, lấy kết quả đúng SHA của `agent-contracts.yml`: `validate`, `default-activation` (4 shard), `lifecycle-diagnostics`, `unit`, `candidate-integration` (3 shard), `windows-knowledge-publication` (canary và lượt `workflow_dispatch` đầy đủ). Không thay CI bằng lệnh hẹp. Main ghi số ca, kết quả và link vào sổ. Nếu CI chưa có thì ghi chưa xác nhận, chưa đóng bước.
