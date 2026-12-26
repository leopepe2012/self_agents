# S1 — Kiểm chứng

Một đơn vị PRE tuần tự `S1-PRE`, bắt buộc. Dùng bốn nghĩa vụ dưới đây, lệnh A–D và phạm vi ghi TASK-001. Chuẩn bị dự kiến 30–45 phút, chủ yếu cho hai tiến trình và dữ liệu tạm. TESTING chạy mới, không dùng kết quả PRE hoặc phản hồi của implementer làm bằng chứng cuối.

```json
{"planning_trace_version":1,"verification_plan":{
"objective":"Chứng minh quyết định nhận ghi chỉ phụ thuộc checkout hiện tại và việc tạo được tuần tự hoá.","source_acceptance_criteria":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006"],"environment":{"prerequisites":["Python 3.12","Git","Node","OMP"],"constraints":["Chỉ sửa dữ liệu trong fixture tạm. Không thao tác trên runtime thật."]},
"cases":[
{"id":"VP-001","requirement_refs":["REQ-001","REQ-006"],"objective":"Đọc nông","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["CLI inventory"],"risk_tags":["public-contract"],"triggers":[],"setup":["Checkout rỗng và bản sao bảy state"],"inputs":"CANCELLED, COMPLETED, DEFERRED, state chưa kết thúc và dữ liệu legacy","steps":["A","B: hai ca phân loại đã có"],"expected_result":"Bảy dòng CANCELLED đều settled; không có workflow chạy. Các trạng thái khác theo REQ-001, không phụ thuộc control. Không nhập lõi; --audit bị từ chối.","evidence_required":["JSON, mã thoát, danh sách module"]},
{"id":"VP-002","requirement_refs":["REQ-002","REQ-004"],"objective":"Nhận writer tại đúng checkout","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["spawn và kiểm lại khi ghi"],"risk_tags":["role-boundary"],"triggers":[],"setup":["p2v016Root"],"inputs":"worktree khác, state lỗi, planner và lô trộn vai","steps":["C","Kiểm các điểm bỏ loại trừ ở CHG-004 khi review"],"expected_result":"Workflow ở nơi khác không chặn. File lỗi chỉ báo tên. Khi có workflow tại đây, planner ghi đúng khai báo; writer khác bị từ chối. Không còn tra tài nguyên workflow khác.","evidence_required":["Kết quả hook, cảnh báo, diff nơi gọi"]},
{"id":"VP-003","requirement_refs":["REQ-003"],"objective":"Chỉ tạo một workflow","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["create-workflow qua host"],"risk_tags":["concurrency"],"triggers":[],"setup":["_simple_delivery_repo riêng cho từng ca"],"inputs":"File hỏng, hai tiến trình tạo, tiến trình giữ khoá chết","steps":["B"],"expected_result":"Hỏng và khôi phục đều chặn tạo thêm. Di chuyển cho phép tạo. Hai yêu cầu chỉ ghi một state. Chủ khoá chết thì tạo được mà không xoá guard.","evidence_required":["Kết quả từng tiến trình, tên và nội dung state, thông báo lỗi"]},
{"id":"VP-004","requirement_refs":["REQ-005","REQ-006"],"objective":"Giữ hợp đồng và khả năng khởi động","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["router, CI, host và validator"],"risk_tags":["global-runtime"],"triggers":[],"setup":["Worktree S1"],"inputs":"Tài liệu, selector và script đã đổi","steps":["D","E","F","G"],"expected_result":"Neo còn dùng được, không còn tham chiếu đã bỏ, selector có ca chạy, validator đạt, host mới ready, số dòng script giảm.","evidence_required":["Mã thoát, trạng thái host, chênh lệch dòng script và test riêng"]},
{"id":"VP-005","requirement_refs":["REQ-004","REQ-006"],"objective":"Bảo toàn xử lý nội bộ","level":"regression","mandatory":true,"selection_policy":"impact_based","freshness_policy":"fresh_required","impact_targets":["fence, attempt, CAS và host"],"impact_paths":[".agents/scripts/knowledge_operations.py",".agents/scripts/knowledge_runtime.py"],"risk_tags":["concurrency"],"triggers":[],"setup":["Fixture sẵn có"],"inputs":"Huỷ, release, recovery, tester stage","steps":["F và các job CI"],"expected_result":"Vẫn chặn attempt chưa xử lý của chính workflow, kiểm proof trước release, không ghi đè revision cũ.","evidence_required":["Kết quả ca cũ và CI"]}
],"execution_order":["VP-001","VP-002","VP-003","VP-004","VP-005"],"verification_mapping":[
{"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","REQ-006","VP-001"],"observable_surface":"CLI và phân loại terminal","expected_result":"Các file terminal đã xong cả khi còn lock hay marker; một state chưa kết thúc vẫn chặn.","existing_check":"test_knowledge_round2.SessionlessResourceConflictTests.test_p2_v012_clean_deferred_is_settled_while_controls_and_nonterminal_still_block và test_p2_v012_legacy_record_is_read_for_envelope_and_controls_only","coverage_gap":"Đang đòi giữ control; thiếu bản sao bảy file.","artifact_action":"extend","source_ref":"spec.md REQ-001"},
{"pre_obligation_id":"PRE-O-002","requirement_or_case_ids":["REQ-002","REQ-004","VP-002"],"observable_surface":"Hook task và write","expected_result":"Cho phép writer khi chỉ có workflow ở nơi khác hoặc file hỏng; cảnh báo có tên. Planner không phụ thuộc pha hay package.","existing_check":"test_knowledge_core_task_guard.mjs:2198,3365,3396","coverage_gap":"Thiếu ba trường hợp cho phép ở C.","artifact_action":"extend","source_ref":"spec.md REQ-002, REQ-004"},
{"pre_obligation_id":"PRE-O-003","requirement_or_case_ids":["REQ-003","VP-003"],"observable_surface":"Host create-workflow","expected_result":"Không ghi state thứ hai, báo đúng cách xử lý file hỏng và nhả khoá khi chết.","existing_check":"test_runtime_state_publication.StatePublicationTests.test_p1_v003_host_create_workflow_and_evidence_reserved_contracts chỉ thử trùng ID; test_knowledge_round2.HostDispatcherAuthorityTests.test_cr011_create_bootstrap_capability_identity_reset_and_read_only_projection thử quyền tạo.","coverage_gap":"Khác ID, hỏng state, tranh khoá và chủ khoá chết.","artifact_action":"extend","source_ref":"spec.md REQ-003"},
{"pre_obligation_id":"PRE-O-004","requirement_or_case_ids":["REQ-005","REQ-006","VP-004"],"observable_surface":"Hợp đồng và OMP","expected_result":"Giữ neo, host mở được, CI không gọi ca đã xoá, script giảm.","existing_check":"test_contract_validators.ContractValidatorTests.test_default_load_path_keeps_pre_action_rules_and_pinned_owner_text và test_knowledge_documentation.KnowledgeDocumentationTests.test_relocated_documents_keep_every_baseline_link_target","coverage_gap":"Kiểm thay đổi câu chữ, host và số dòng bằng đối chiếu cuối bước, không thêm test ghim văn bản.","artifact_action":"reuse","source_ref":"spec.md REQ-005, REQ-006"}
],"zero_obligation_rationale":null,"non_goals":["Không kiểm lại lịch sử bằng inventory; không thay kiểm toán riêng."]}}
```

## Quy trình dọn test

Dùng lại cho bước 2–6 bằng cách thay bảng và mẫu tìm ở G theo phần bỏ của từng bước.

1. **Tester, PRE:** tìm theo tên hàm, thông báo, mã lý do, trường JSON và fixture. Lần theo import, nơi dùng lại helper, lớp được nạp qua file khác, danh sách validator, selector CI và trọng số shard. Đọc điều kiện được kiểm, không phân loại chỉ vì trùng chữ. Ghi từng ca hoặc nhóm cùng lý do vào bảng trước khi sửa.
2. **DELETE** khi ca chỉ bảo vệ luật bỏ. Xoá, không đảo kết quả cũ để biến thành ca mới. **UPDATE** khi vẫn cần bảo vệ phần còn đúng nhưng dữ liệu hoặc đầu ra đổi. **KEEP** khi vẫn đúng. Làm trong PRE; chỉ thêm ca cho khoảng trống B, C. Ca DELETE còn được CI gọi đích danh thì chờ implementer đổi selector sang ca đã tồn tại, rồi tester xoá ngay đầu TESTING. Không commit hay chạy CI ở giữa. Lỗi đúng kỳ vọng cũ của ca DELETE không phải lỗi production.
3. Dọn luôn helper, import, dữ liệu mẫu và file vector mất người dùng cuối. Tester sửa test; implementer sửa CI và validator. Giữ chỗ dùng chung còn hợp lệ. Kết thúc bằng G.
4. **Gặp lỗi ngoài bảng: dừng và phân loại trước.** Nếu vi phạm điều phải giữ, báo main để implementer sửa sản phẩm. Nếu test cũ, báo main tên, vị trí, lý do và đề xuất thêm hàng qua planner trước khi sửa. Nếu chưa rõ, giữ test và báo bằng chứng. Không tự xoá hay giảm điều kiện kiểm.

### Bảng S1

Đường dẫn dưới `.agents/tests/`. Trong mỗi hàng, dấu `;` tách tên. `*` chỉ nhóm cùng tiền tố trong file, không phải selector để chạy. `R` = `test_knowledge_round2.py`, `J` = `test_knowledge_core_task_guard.mjs`, `V` = `inventory_cr010_vectors.py`.

| File | Lớp hoặc tên ca | Xử lý | Lý do |
|---|---|---|---|
| V | `InventoryPolicyTests.test_cr010_inventory_historical_audit_failure_warning_alone_is_settled`; `test_cr010_inventory_warning_plus_live_controls_is_unsettled` | DELETE | Bỏ audit và control trong kiểm kê. |
| V | `InventoryPolicyTests.test_cr010_inventory_ignores_known_dirs_and_unknown_dir_breaks_completeness`; `test_cr010_inventory_malformed_state_is_incomplete_and_unsettled` | DELETE | Không xét thư mục; file hỏng không phải state đang chạy. |
| R | `NestedSupportInventoryTests.test_cr012_workflow_parent_active_keeps_parent_unsettled`; `test_cr012_standalone_active_live_and_unknown_host_are_controls_exited_is_ignored`; `test_cr012_finished_delegation_is_ignored`; `test_cr012_orphan_malformed_and_stray_entries_are_incomplete` | DELETE | Bỏ phân loại support. Xoá cả lớp đầu TESTING sau khi đổi CI. |
| R | `InventoryAuditBoundaryTests.test_cr015_default_and_audit_agree_on_live_controls_and_default_has_no_warnings`; `test_cr015_inventory_cli_default_and_audit` | DELETE | Không còn hai chế độ. |
| R | `SessionlessResourceConflictTests.test_p2_v012_fence_after_claim_blocks_later_integration_and_linked_worktree_fence_blocks_claim` | DELETE | Chỉ kiểm loại trừ workflow khác. |
| J | `CR-001: a workflow in a linked worktree and an incomplete inventory refuse declared writers` | DELETE | Bỏ chặn do checkout khác và dữ liệu không đọc được. |
| J | `CR-012: active standalone nested support refuses declared writers until finished`; `CR-012: inventory without an array controls field refuses declared writers` | DELETE | Không còn `controls`. |
| J | `p2-v016: a planner batch is refused when the workflow is not in a planner state`; `p2-v016: a planner batch is refused when the declared slot file differs from the workflow slot ref`; `p2-v016: a planner batch spread over two packages is refused` | DELETE | Bỏ pha, slot, package. |
| J | `p2-v016: a planner batch is refused beside a second unsettled workflow`; `p2-v016: a planner batch is refused while the workflow carries a live control`; `p2-v016: a bound planner is refused on its next write once the workflow leaves the planning window` | DELETE | Không đếm owner, đọc control hay ghim cửa sổ. |
| R | `test_p2_v012_clean_deferred_is_settled_while_controls_and_nonterminal_still_block`; `test_p2_v012_legacy_record_is_read_for_envelope_and_controls_only` | UPDATE | Giữ phân biệt đã kết thúc/đang chạy kể cả legacy, bỏ lý do cũ. |
| R | `test_cr011_create_bootstrap_capability_identity_reset_and_read_only_projection` | UPDATE | Giữ quyền host và đọc không ghi, thay API kiểm kê. |
| R | `test_p2_v012_writer_fence_blocks_until_host_exit_and_clean_scan_and_other_proofs_do_not_replace_it`; `test_p2_v012_consent_matching_observed_descendants_releases_only_after_host_exit`; `test_p2_v012_drift_fence_release_frees_only_itself_while_overlapping_writer_fence_still_blocks` | UPDATE | Giữ proof và CAS của release, bỏ kiểm admission. |
| R | `test_p2_v013_unknown_allowed_paths_are_unsupported_live_control_and_cancel_does_not_guess` | UPDATE | Giữ kết quả cancel, bỏ phân loại control. |
| J | `p2-v016: a planner TARGETS batch matching the live workflow slot refs is admitted and writes its declared plan files`; `p2-v016: a planner batch is admitted while the workflow names no plan slot yet`; `p2-v016: an implementer writer is refused inside the planning window, with the planner item` | UPDATE | Giữ pin file, quyền planner và lô trộn. Bỏ chữ cửa sổ/slot ở tên, chú thích và nhãn; giữ tiền tố chọn ở C. |
| J | `CR-001: a live workflow of any state refuses declared writers before spawn, at spawn and at write` | UPDATE | Giữ các lần từ chối, bỏ nhánh regex cũ, chỉ nhận `workflow conflict`. |
| J | `p2-v016: a live non-terminal workflow refuses an external writer batch`; `p2-v016: readers need no TARGETS line, even beside a live workflow` | KEEP | Giữ quyền reader và chặn writer không phải planner trong checkout. |
| J | `CR-012: explorer support writes cannot modify the host-owned sibling delegation record`; `CR-014:*`; `CR-015:*` | KEEP | Quyền support, thu hồi, tạo đang diễn ra, lỗi tiến trình và đọc không quét là luật khác. |
| J | `p2-v015:*`; `pre-o-010:*`; `REQ-004: a failed worktree inventory refuses the checkpoint call`; `p2-v017:*` | KEEP | Bảo vệ runtime, bridge và bash của tester, không phải xét workflow khác. |
| J | Các `p2-v016:*` còn lại; `CR-001: a TARGETS batch refuses substituted, duplicate, unstarted and post-terminal use across hooks` | KEEP | Ràng buộc TARGETS, phiên, vai và vòng đời không đổi. |
| V; `test_knowledge_recovery.py`; `test_tester_stage.py` | `LegacyOwnerHistoricalTests.test_cr010_*`; `TesterStageReconcileGateTests.test_cr002_*`; `test_p1_v007_cleanup_pending_*` | KEEP | Vẫn kiểm lịch sử, marker và attempt riêng qua host. |
| `test_runtime_state_publication.py` | `test_p1_v003_host_create_workflow_and_evidence_reserved_contracts`; `test_changed_state_after_lock_is_not_overwritten`; `test_*guard*` | KEEP | Trùng ID, CAS và khoá OS còn dùng. |
| `test_knowledge_candidate_integration.py`; `test_knowledge_activation.py` | `test_final_anchored_cancel_admits_only_corrections_made_before_it`; `test_publish_cas_and_no_transition`; `test_committed_activation_cleanup_failure_is_not_replayable` | KEEP | Dùng lại fixture R, không kiểm admission. |
| `test_contract_validators.py`; `test_knowledge_documentation.py` | `test_default_load_path_keeps_pre_action_rules_and_pinned_owner_text`; `test_relocated_documents_keep_every_baseline_link_target`; `test_vp014_ci_*`, `test_vp017_ci_*`, `test_vp008_ci_*` | KEEP | Neo, liên kết và nhóm CI không đổi. |

### Dọn phần không còn người dùng

- Trong `test_knowledge_recovery.py:1176` bỏ riêng import `InventoryPolicyTests`. R bỏ import `valid_attempt` trước khi V xoá nó. V giữ hai lớp còn người dùng trong bảng. Bỏ `_Fixture.inventory`, `state`, `write_state`, `runtime_dir`, nhánh `commit=True` không ai gọi và import riêng của chúng. Giữ `save`, `evidence_name` cho kiểm chứng cũ.
- R chuyển `_root`, `_template`, `_write_state` sang `SessionlessResourceConflictTests` thay tham chiếu 1649–1651. Bỏ `_pointer`, `_build_live_kinds`, `_live_projection` của lớp audit, `claim_blocked`, `fence_row`, import `knowledge_runtime` khi hết dùng và helper riêng của lớp support khi xoá lớp. Giữ `foreign_bytes`, `carry_foreign_workflow` cho ca drift, giữ hằng `UNSUPPORTED` của `SessionlessCorruptionTests`, bỏ bản không còn dùng ở `SessionlessResourceConflictTests`.
- J bỏ `coordinationInventory`, `P2_PLAN_WINDOW`, chú thích 2760,3351–3353 và thông báo cũ. Giữ `withSpawnSync`, `nestedGuardHarness` và helper planner còn dùng. CI chỉ thay selector dòng 289; không bỏ job. Không có lớp đã xoá trong danh sách validator hay `unittest_shard.WEIGHT_TABLES`.

### Giữ phần còn đúng

- Trong `test_knowledge_round2.py` đổi hai ca PRE-O-001 thành `test_s1_terminal_states` và `test_s1_legacy_states`. Giữ dữ liệu terminal, marker, lock, legacy và nonterminal. Đối chiếu `file`, `settled`, `unsettled`, không đòi `reasons`. Dùng CLI mới qua subprocess trong ca, không import sớm. Trong `test_cr011_create_bootstrap_capability_identity_reset_and_read_only_projection` thay phần `runtime.inventory` ở 626–628 bằng kiểm CLI mới trả đúng tên state đang chạy, giữ so byte trước/sau.
- Ba ca `test_p2_v012_writer_fence_blocks_until_host_exit_and_clean_scan_and_other_proofs_do_not_replace_it`, `test_p2_v012_consent_matching_observed_descendants_releases_only_after_host_exit`, `test_p2_v012_drift_fence_release_frees_only_itself_while_overlapping_writer_fence_still_blocks`: giữ proof, replay, release và so byte workflow kia. Kiểm fence của chính workflow bằng `self.view(fx)['fences']` thay vì inventory. Bỏ đòi chặn claim khác; đổi đuôi tên cuối thành `while_other_workflow_is_untouched`. `test_p2_v013_unknown_allowed_paths_are_unsupported_live_control_and_cancel_does_not_guess` giữ từ chối huỷ, bỏ đoạn inventory 2421–2430. Không đổi `SessionlessCorruptionTests` dùng lại `observe`, `EXITED`, `CLEAN_SCAN` và `reached_pre`.
- `test_knowledge_candidate_integration.py:198` chỉ chụp byte; dòng 7062 dùng `SessionlessCorruptionTests`. `test_tester_stage.py` dùng lớp hoà giải riêng. `test_contract_validators.py:284` kiểm neo; `test_knowledge_documentation.py:36,120` kiểm liên kết. Không sửa bốn file này. Giữ CR-014, CR-015 lỗi tiến trình, kiểm reader, lô trộn và quyền file ngoài khai báo.

## Lệnh và kết quả

Chạy từ gốc worktree bằng Bash. Dùng `export PYTHONPATH=.agents/tests` cho các lệnh unittest. PRE: A chưa có script, B tạo trùng hoặc không chặn file lỗi, C từ chối các ca mới; D làm mốc. Tách lỗi thiếu lệnh trước triển khai khỏi lỗi hành vi. Sau sửa không được có selector rỗng.

**A — CLI.** Không dùng file thật làm fixture ghi. Với bản sao, người vận hành đặt `S1_COPY` là gốc tạm ngoài repo có đúng bảy JSON dưới cùng đường dẫn tương đối, chỉ sao chép file, không evidence. Không đưa lệnh sao chép runtime vào hook. Dùng đường dẫn gốc, không cần Git.

```bash
python -B .agents/scripts/knowledge_inventory.py --inventory --root .
python -B .agents/scripts/knowledge_inventory.py --inventory --root "$S1_COPY"
python -B -X importtime .agents/scripts/knowledge_inventory.py --inventory --root .
python -B .agents/scripts/knowledge_inventory.py --inventory --root . --audit
```

Ba lệnh đầu: mã 0, `complete:true`, `unsettled:false`, `warnings:[]`. Bản sao có đúng bảy tên, đều `CANCELLED` và `settled:true`. Ngoài thư viện chuẩn chỉ có `workflow_definition` trong phụ thuộc dự án. Lệnh cuối mã 2. Không có bản sao thì báo thiếu bằng chứng, không tính checkout rỗng thay bảy file.

**B — Python.** Trong `test_knowledge_round2.py` dùng `serve(root, 'create-workflow', ...)` trên `_simple_delivery_repo`, không gọi công cụ tạo thật. Ba ca `CheckoutCreationTests`:

1. `test_corrupt_restore_move`: tạo A, lưu byte, ghi JSON cụt. Tạo B phải có `operation_conflict`, tên file, hướng dẫn chuyển ra ngoài runtime, không ghi đè A. Phục hồi A, thử lại vẫn chỉ A với đúng byte. Chuyển A ra ngoài, tạo được B và chỉ còn B. Không ép trùng ID.
2. `test_concurrent_create`: hai tiến trình độc lập cùng gốc, chờ cùng hàng rào rồi tạo với ID ngẫu nhiên. Thu kết quả và chờ có giới hạn. Đúng một thành công, một `operation_conflict`; chỉ một JSON hợp lệ với ID thắng. Không dùng sleep.
3. `test_dead_creator`: dừng tiến trình con bằng `os._exit` ngay trước `os.link` xuất state sau khi lấy khoá thật. Chờ con thoát, không dọn guard, tạo lại trong tiến trình khác với timeout ngắn. Đúng một workflow, không chờ hết hạn. Không mô phỏng khoá bằng PID.

```bash
python -m unittest -v test_knowledge_round2.CheckoutCreationTests test_knowledge_round2.SessionlessResourceConflictTests.test_s1_terminal_states test_knowledge_round2.SessionlessResourceConflictTests.test_s1_legacy_states
```

**C — Node.** Thêm trong `test_knowledge_core_task_guard.mjs` với `p2v016Dispatch`, `p2v016Start`, `p2v016Write`:

- `S1: linked workflow`: chỉ worktree liên kết có `IMPLEMENTATION`; nhận implementer tại đây và cho ghi file đã khai.
- `S1: unreadable state`: JSON cụt trước spawn và khi ghi; nhận writer, bắt cảnh báo có tên ở UI hoặc `console.warn` khi không UI. Khi có thêm state chạy đọc được, từ chối lần ghi kế tiếp.
- `S1: planner`: `IMPLEMENTATION` có slot khác; cùng planner khai hai thư mục trong `.agents/plans/`, ghi được cả hai kể cả sau đổi pha. Vẫn từ chối file chưa khai và đường dẫn production.

```bash
node --test --test-name-pattern='^(S1:|CR-001: a live workflow|CR-015: stalled|p2-v016: an implementer writer|p2-v016: a planner TARGETS)' .agents/tests/test_knowledge_core_task_guard.mjs
```

**D — Hợp đồng.** Hai selector có sẵn phải đạt. So router và ba hợp đồng với CHG-005; kiểm selector Windows bằng B.

```bash
python -m unittest -v test_contract_validators.ContractValidatorTests.test_default_load_path_keeps_pre_action_rules_and_pinned_owner_text test_knowledge_documentation.KnowledgeDocumentationTests.test_relocated_documents_keep_every_baseline_link_target
```

**E — Mỗi lần sửa.** Kiểm cú pháp bằng hai lệnh đầu, mã 0. Không nhập `knowledge_operations` trực tiếp qua shell vì `knowledge-core-task-guard.mjs:294–302,337–338` chặn bridge. Dùng phiên OMP mới từ gốc để kiểm nhập thật sau mỗi lần đổi Python và sau đổi JS. Xác nhận host nhận `ready:true` (`knowledge_operations.py:3183`). Lệnh Node cuối kiểm lại đường mở host ở TESTING.

```bash
python -B -c "from pathlib import Path; [compile(p.read_bytes(),str(p),'exec') for p in map(Path,('.agents/scripts/knowledge_inventory.py','.agents/scripts/knowledge_runtime.py','.agents/scripts/knowledge_operations.py'))]"
node --check .agents/scripts/knowledge-scope-guard.mjs
node --test --test-name-pattern='^VP-022 veto raw host:' .agents/tests/test_knowledge_core_task_guard.mjs
```

**F — Sau tích hợp.** Kiểm lại ca liên quan và đủ sáu lệnh validator của `validate`, đều mã 0. So tổng số dòng trước/sau **kể cả script mới chưa stage**: dòng cũ từ `main` trừ dòng hiện tại phải dương.

```bash
python -m unittest -v test_knowledge_round2.HostDispatcherAuthorityTests.test_cr011_create_bootstrap_capability_identity_reset_and_read_only_projection test_runtime_state_publication.StatePublicationTests.test_p1_v003_host_create_workflow_and_evidence_reserved_contracts test_runtime_state_publication.StatePublicationTests.test_changed_state_after_lock_is_not_overwritten
python -m unittest -v test_knowledge_recovery.LegacyOwnerHistoricalTests test_tester_stage.TesterStageReconcileGateTests test_knowledge_round2.SessionlessResourceConflictTests test_knowledge_round2.SessionlessCorruptionTests.test_p2_v013_unknown_allowed_paths_are_unsupported_live_control_and_cancel_does_not_guess
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_test_scope_selector.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/audit_runtime_compatibility.py
python .agents/scripts/check_result_contract.py --validate-registry --root .
for f in knowledge_runtime.py knowledge_operations.py knowledge-scope-guard.mjs; do git show "main:.agents/scripts/$f"; done | wc -l
wc -l .agents/scripts/{knowledge_runtime.py,knowledge_operations.py,knowledge-scope-guard.mjs,knowledge_inventory.py}
```

**G — Dọn xong.** Chỉ quét tài liệu đang dùng, không quét kế hoạch lịch sử, dữ liệu lưu hay runtime. `rg` phải trả 1 (không khớp), không phải lỗi đọc. Không cấm `resource_fenced`, `unsupported_live_control`, `publication_lock` hay `controls` ở API nội bộ còn dùng.

```bash
if rg --hidden -n -g '!**/fixtures/**' -g '!**/runtime/**' -g '!**/__pycache__/**' '\b(_writers_settled|_legacy_row|_degraded_row|_inventory_workflow|_inventory_support|_inventory_root|_live_control_files|_resource_guard|_checkouts|_pending_paths|_resources|_foreign_conflict|planner_permitted|nested_support_active|unsettled_delegated_writer|terminal_audit_failed|unmatched_claim|unresolved_finalization|InventoryPolicyTests|InventoryAuditBoundaryTests|NestedSupportInventoryTests|valid_attempt|coordinationInventory|P2_PLAN_WINDOW|claim_blocked|fence_row)\b|runtime\.inventory\(|knowledge_runtime\.py --inventory|\.workflow-resources|settle every workflow|active checkout-level controls|wrong planning package or slot|planning slot differs|wrong workflow revision|one plan package|Release the intersecting writer fence|Reconcile the conflicting workflow attempt|Reconcile the pending Git publication|Inspect the unresolved foreign claim|Invalid linked worktree record|Incomplete worktree inventory' .agents/tests .agents/scripts .agents/orchestration .agents/domain .omp/WORKFLOW_ROUTER.md .github/workflows; then exit 1; else test "$?" = 1 || exit 2; fi
if rg -n '\b_LIVE_MARKERS\b' .agents/scripts/knowledge_runtime.py; then exit 1; else test "$?" = 1 || exit 2; fi
git diff --numstat main -- .agents/tests | awk '{a+=$1; d+=$2; print} END {print "DELETE",d,"ADD",a}'
```

Kết quả tìm phải trống. Báo số dòng test theo file và tổng, không gộp vào số dòng script. Không thêm file test mới ở S1. Với bước có file mới chưa stage, cộng số dòng `wc -l` của chúng riêng.

Kiểm selector của `agent-contracts.yml` bằng thu thập, không chạy cả bộ. Mỗi tên Python, mẫu file và `-k` phải có ca, không lỗi nạp. Kiểm đường dẫn Node và glob. Đối chiếu các bộ lọc Node với TAP ở đúng hệ điều hành, yêu cầu số ca đạt khác 0 và không lỗi; canary Windows phải đạt cả hai tên ở dòng 335–336.

```bash
PYTHONPATH=.agents/tests python -B - <<'PY'
import glob, pathlib, re, shlex, unittest
ci = pathlib.Path('.github/workflows/agent-contracts.yml').read_text(encoding='utf-8').replace('\\\n', ' ')
for line in ci.splitlines():
    if 'python -m unittest ' in line:
        args = shlex.split(line.split('python -m unittest ',1)[1].split('2>&1',1)[0])
        loader = unittest.TestLoader()
        if 'discover' in args:
            if '-k' in args:
                loader.testNamePatterns = ['*'+args[args.index('-k')+1]+'*']
            suites = [loader.discover('.agents/tests', pattern=args[args.index('-p')+1])]
        else:
            suites = [loader.loadTestsFromName(name) for name in args if not name.startswith('-')]
        assert suites and not loader.errors and all(s.countTestCases() for s in suites), (args,loader.errors)
    if 'node ' in line:
        for name in re.findall(r'\.[\w./*-]+\.(?:mjs|js)\b',line):
            assert glob.glob(name), name
print('OK')
PY
for i in 1 2 3 4; do python .agents/scripts/unittest_shard.py --list --shard "$i" --of 4 || exit 1; done
for i in 1 2 3; do python .agents/scripts/unittest_shard.py --list --pattern test_knowledge_candidate_integration.py --shard "$i" --of 3 || exit 1; done
node --test --test-reporter=tap --test-name-pattern='^VP-' .agents/tests/test_advisor_reconciliation_stage3.mjs
node --test --test-reporter=tap --test-name-pattern='p1-v012: Windows case alias reopens workflow without selection' .agents/tests/test_advisor_reconciliation_f1.mjs
node --test --test-reporter=tap --test-name-pattern='^(VP-022 stale lock: held publication guard refuses native start without fallback; released start, writer receipt and terminal link exactly|VP-022 native lifecycle replay preserves terminal evidence)$' .agents/tests/test_knowledge_core_task_guard.mjs
```
CI cuối: `validate`, `default-activation` (4 shard), `lifecycle-diagnostics`, `unit`, `candidate-integration` (3 shard), `windows-knowledge-publication` đều phải đạt. Kiểm selector Windows trên push/PR và chạy `workflow_dispatch` để lấy đủ bộ Windows. Không coi lệnh chọn lọc là toàn bộ CI.
