# Inventory Phase 2 — kết quả khảo sát chỉ đọc

**Trạng thái: chưa thể coi là inventory đầy đủ.** Các bảng dưới đây ghi những điểm đã kiểm tra bằng source; đặc biệt, chưa rà hết mọi file/test theo từng nhánh và chưa có đủ bằng chứng để kết luận mọi ứng viên có thể xóa nguyên file. Không sửa file và không chạy test.

Quyết định Phase 2 được dùng làm tiêu chí phân loại: bỏ reader/profile cũ, giữ lõi sessionless CAS/claim/attempt, retry mặc định 5 lần/slot, cancel mọi state, main được ghi ngoài runtime, và PRE nhiều unit tuần tự (`.agents/plans/2026-12-20-sessionless-phase2/progress.md:48-71`).

## 1. Ứng viên xóa nguyên file

Số dòng là kết quả `wc -l`; cột “đề xuất” không có nghĩa là đã chứng minh mọi caller đã được thay thế.

| Path | Dòng | Lý do và bằng chứng |
|---|---:|---|
| `.agents/scripts/knowledge-native-guard.mjs` | 355 | Native pilot và tool `knowledge_dispatch_arm`: `:153-171,205,336`. Phải gỡ import tại `.omp/extensions/advisor-reconciliation-gate.mjs:10` và `.agents/scripts/knowledge-core-task-guard.mjs:8,230`. |
| `.agents/scripts/knowledge_owner_recovery.py` | 38 | Verifier authority chỉ nhận S: `:1,17-31`; caller gồm `knowledge_bootstrap.py:215`, `knowledge_infrastructure_evidence.py:23`. |
| `.agents/scripts/knowledge_recovery_signature.mjs` | 25 | Được `knowledge_owner_recovery.py:17-20` gọi để verify chữ ký S; xóa sau khi xác nhận không còn caller khác. |
| `.agents/scripts/knowledge_retry_policy.py` | 482 | Module tự mô tả S accounting `:1-7`, policy identity `:103-117`; **thay** bằng luật attempt chung, không xóa trước khi chuyển caller. |
| `.agents/scripts/knowledge_retry_extension.py` | 242 | Extension của S vector và correction lineage: `:78-85,141-147,166-179`; thay bằng thao tác user cấp thêm một lượt. |
| `.agents/scripts/knowledge_correction_lineage.py` | 886 | S correction projection, giới hạn root/workflow/slot: `:85-110,118-133`; thay bằng lineage successor chung theo design. Có caller cả trong advisor (`advisor_reconciliation_runtime.py:319,382,410`). |
| `.agents/scripts/knowledge_return_rejection.py` | 484 | Publication `proposal` bị giới hạn S tại `:248-255`; tuy nhiên helper được import từ core, recovery và transition (`knowledge_core.py:130,259`, `knowledge_transition.py:426,449`). **Ứng viên thay thế nguyên module**, không phải xóa độc lập. |
| `.agents/tests/test_harness_admission.py` | 881 | Suite Harness riêng `:1,46-47,65`. |
| `.agents/tests/test_knowledge_native_enrollment.py` | 49 | Kiểm tra staged native và v5 native `:16-45`. |
| `.agents/tests/test_knowledge_native_guard.mjs` | 207 | Test `createKnowledgeGuard` và pilot fixture `:6-18,27`. |
| `.agents/tests/test_s_native_correction_host.mjs` | 991 | Fixture correction S, ví dụ `:95-100,152`. Cần thay coverage tương ứng bằng luật chung nếu còn hợp lệ. |
| `.agents/tests/test_knowledge_return_correction.py` | 148 | Test staged Harness correction `:1,15-16`. |
| `.agents/tests/test_knowledge_return_correction_lifecycle.py` | 870 | Fixture Harness correction `:1,14,28,33-49`; cần phân loại từng assertion trước khi xóa, vì invariant CAS/lifecycle có thể tái sử dụng. |
| `.agents/orchestration/contracts/RUNTIME_APPENDIX_S.md` | 253 | Appendix S, identity tại `:9`. |
| `.agents/orchestration/contracts/RUNTIME_APPENDIX_HARNESS.md` | 71 | Appendix Harness `:10-12`. |
| `.agents/orchestration/contracts/RUNTIME_APPENDIX_LEGACY.md` | 201 | Appendix legacy/native pilot, tool tại `:178`. |

**Không xóa chỉ vì tên:**

- `.agents/scripts/knowledge_operator_recovery.py:1-28` là CLI chẩn đoán generic/terminal, không phải module chỉ S/Harness; quyết định giữ hay gộp phụ thuộc thiết kế `inspect`.
- `.agents/tests/test_knowledge_operator_recovery.py:1,11-24,397-496` kiểm tra sessionless process observation và interruption; **giữ**.
- `.agents/scripts/knowledge_return_correction.py:40-43` hiện giới hạn Harness/S, nhưng chứa 1.568 dòng và nhiều invariant/đường gọi; cần thiết kế successor chung trước khi quyết định xóa file hay thay nội dung.
- Tên thư mục `.agents/domain/harness/` không chứng minh toàn bộ file chỉ phục vụ Harness profile. Ví dụ `advisor-reconciliation.md` còn mô tả advisor chung (`:44` chỉ là một tham chiếu native).

## 2. Nhánh cần sửa trong file giữ lại

| Path:line | Đã đọc / bằng chứng | Đề xuất |
|---|---|---|
| `.agents/scripts/workflow_definition.py:82-141,223-258` | Profile constants, pin validation, phân loại core/native/pilot/legacy. | Bỏ profile và reader cũ; giữ phân loại cần thiết cho v6 còn hỗ trợ. |
| `.agents/scripts/knowledge_bootstrap.py:49-54,119-150,197-215` | Tạo/kiểm tra profile, pin S retry và S authority. | Gỡ enrollment/profile pin; giữ bootstrap v6. |
| `.agents/scripts/knowledge_core.py:109-165,256-259,367-427` | Reader resolution theo S/Harness, retry reservation và correction lineage. | Bỏ reader cũ, chuyển sang một resolution/lineage chung. |
| `.agents/scripts/knowledge_core.py:728-741,946-980` | Replay và allocation cứng 1–2 cho non-S. | Thay cả hai bằng cùng nguồn ngân sách 5 + extension; không chỉ sửa admission. |
| `.agents/scripts/knowledge_activation.py:145-201,455-522,610-809` | Profile projection và router S correction/retry. | Bỏ profile branch; thay action bằng luật chung. |
| `.agents/scripts/knowledge_candidate_validation.py:21-22,65-102` | Candidate/correction-head và reservation profile. | Gộp validation vào contract mới. |
| `.agents/scripts/knowledge_execution_units.py:65-98,167-179,681-757,1656-1679` | Chỉ implementation unit; S cho chain dài hơn. | Thiết kế unit PRE riêng/cùng abstraction; bỏ nhánh S, không vô tình mất handover cần thiết. |
| `.agents/scripts/knowledge_operations.py:723-735,898,1023,1646` | S resolution/capacity/correction callback. | Giữ attempt host chung, thay nhánh S. |
| `.agents/scripts/knowledge_recovery.py:148-223,257-319,371,838-860` | Generic recovery có nhánh S/Harness. | Giữ recovery generic; bỏ/gộp nhánh profile. |
| `.agents/scripts/knowledge_result_lineage.py:108,189,247` | S correction lineage và profile. | Thay bằng successor/invalidations chung. |
| `.agents/scripts/knowledge_transition.py:97,155-160,451-515,607-617` | S/Harness route, gate và finalization. | Gộp route, bảo toàn transition và completion hiện hành. |
| `.agents/scripts/knowledge_transition_history.py:29-47,174-192,347-382,437,592` | Profile provenance và S decision replay. | Thay replay bằng contract mới, không giữ reader cũ. |
| `.agents/scripts/tester_stage.py:410,649-776,862` | S tester-open/retirement và identity. | Gỡ nhánh S; thiết kế PRE unit/cumulative evidence chung. |
| `.agents/scripts/knowledge_worktree.py:159-186` | `publish_flex_native` là đường S; Phase 2 progress ghi không caller (`progress.md:41`). | Xóa hàm sau clean cutover; **không xóa worktree module**. |
| `.agents/scripts/knowledge_native.py:19-52` và `knowledge_runtime.py:987-990` | Native staged/v5 enrollment và kiểm tra pilot. | Bỏ pilot branch; phân biệt native *lifecycle attempt* Phase 1 cần giữ. |
| `.agents/scripts/advisor-reconciliation-enforcement.mjs:118,292,421,473,672`; `advisor-reconcile.mjs:214`; `advisor_reconciliation_runtime.py:39,132-145` | Nhận hoặc xử lý `enforce`. | Bỏ `enforce`, giữ checkpoint. Cần quyết định riêng việc xử lý `observe`, vì source hiện còn nhận mode này. |
| `.agents/orchestration/runtime-state.common.schema.json:284-285` | Enum Harness/S. | Xóa profile schema và các field cũ sau khi xác định field chung. |
| `.agents/orchestration/ORCHESTRATOR.md:34-36,56,65`; `contracts/RUNTIME_CONTRACT.md:14-16,397,897,988` | Link đến appendix cũ. | Gỡ link/cập nhật contract chung. |
| `.agents/orchestration/contracts/DISPATCH_CONTRACT.md:148-156,315,441`; `PLANNING_CONTRACT.md:132,435-437`; `RESULT_CONTRACT.md:164-167,256-288,338-350`; `TESTING_CONTRACT.md:339-371,486`; `TEST_SCOPE_SELECTOR.md:101` | Nhánh/link S, Harness, legacy. | Sửa trong file; không xóa contract chung. |
| `.agents/orchestration/wf_feature_development/state-model.md:305-311`; `wf_bug_resolving/state-model.md:331-337`; `wf_quick_update/state-model.md:310-316` | S effective event. | Thay bằng luật chung. |
| `.agents/domain/index.md:8-9`; `.agents/domain/harness/core-admission.md:17,54`; `advisor-reconciliation.md:44`; `contract-loading.md:11` | Index và kiến thức domain còn dẫn profile cũ. | Chỉnh/xóa từng đoạn sau khi phân loại nội dung dùng chung. |

**Gap:** Search cũng tìm thấy nhánh trong `knowledge_artifact_history.py:105-128`, `knowledge_delivery_revision.py:26,175`, `knowledge_finalization.py:226,299-323`, `knowledge_indexed_hold.py:165-166`, `knowledge_infrastructure_evidence.py:25-27`, `knowledge_plan_contract.py:171-185`, `knowledge_provenance.py:59-70,106-107,205-206`, `knowledge_stage_evidence.py:651-652,787-802,1081-1086` và `validate_runtime_state.py:604-608`. Chưa phân tích đầy đủ từng nhánh để khẳng định phạm vi sửa chính xác.

## 3. Recovery operations và caller production

`ACTIONS` được xây từ `PUBLISH_OPERATIONS` cùng bootstrap/ordinary/transition/snapshot (`knowledge_operations.py:39`; danh sách `knowledge_request_validation.py:8-14`). Router publication thực tế ở `knowledge_activation.py:778-829`.

| Thao tác | Profile hiện tại và caller production | Đề xuất |
|---|---|---|
| `no-start` | Generic; `knowledge_recovery.py:148,223`, router `knowledge_activation.py:804`. | Giữ, vẫn đòi bằng chứng không chạy. |
| `interrupted` | Generic sessionless host; `knowledge_operations.py:859-906`; router cũ `knowledge_activation.py:805`. Có nhánh correction S tại `knowledge_operations.py:897-901`. | Giữ đường generic; gộp/xóa nhánh correction profile. |
| `recover-parent`, `recover-writer` | Generic, `knowledge_recovery.py:529,572`; router `knowledge_activation.py:818-822`. | Giữ. |
| `recover-lock`, `recover-orphan-arm` | Generic publication control `knowledge_recovery_control.py:93,114,160`; orphan router `knowledge_activation.py:815-817`; lock action được phép qua `knowledge_operations.py:581-583`. | Giữ. |
| `request-stop` | Generic fence tại `knowledge_recovery.py:57-75`; router `knowledge_activation.py:809-811`. | Giữ hoặc gộp vào cancel mới, nhưng không coi fence là chứng minh writer đã dừng. |
| `recover-lease` | Router gọi `committed_owner` (`knowledge_activation.py:807,830-845`; `knowledge_recovery.py:882`). | Cần phân tích sâu occupancy/caller trước khi quyết định giữ hoặc xóa. |
| `record-partial` | Router `knowledge_activation.py:806`; `knowledge_recovery.py:586,736`. | Chưa đủ bằng chứng phân loại mọi profile; rà invariant delta trước khi gộp. |
| `correction-arm`, `correction-claim`, `correction-commit`, `uncorrectable` | Parent nhận Harness/S (`knowledge_return_correction.py:40-43`); implementations `:907,928,1121,1468,1553`; router `knowledge_activation.py:783-789`. | Thay bằng non-delivery/successor chung; không tự chấp nhận output thiếu bằng chứng. |
| `reject-return` | S-only publication `knowledge_return_rejection.py:248-255,452`; router `knowledge_activation.py:781,793`. | Thay/gộp vào non-delivery chung. Các helper còn được core/transition dùng phải chuyển cùng lúc. |
| `extend-retry-budget`, `record-correction-decision`, `replace-decision` | S lineage/policy tại `knowledge_activation.py:610,662,732,790-792`. | Thay bằng user quyết định +1 lượt và successor append-only; không reset history. |
| `redeliver`, `index-result`, `finalize-return` | Router `knowledge_activation.py:778-795`; `knowledge_delivery_revision.py:26,175` có điều kiện S. | Rà từng nhánh; giữ đường finalize generic, thay chức năng successor cần thiết. |
| `knowledge_owner_recovery.authority`, `verify_signature` | S-only `knowledge_owner_recovery.py:17-31`; caller `knowledge_bootstrap.py:215`, `knowledge_infrastructure_evidence.py:23`. | Xóa cùng S infrastructure exemption nếu không còn chức năng mới phụ thuộc. |
| `knowledge_operator_recovery.classify` | Generic read-only CLI `:23-28`; terminal chỉ trả status, live gọi `recovery_status`. | Giữ hoặc gộp vào `inspect`, không coi là S-only. |

## 4. Ngân sách attempt

| Điểm | Hành vi đã xác minh | Thay đổi cần xét |
|---|---|---|
| `knowledge_core.py:728-741` | Replay yêu cầu attempt = số predecessor + 1; non-S chỉ `(1, 2)`; accepted predecessor không được retry. | Thay trần trong replay và biểu diễn successor, không chỉ admission. |
| `knowledge_core.py:962-973` | Slot suy ra từ state/intent/unit; attempt = `len(prior)+1`; non-S trần 2. | Mặc định 5, +1 theo quyết định user, giữ số thứ tự lịch sử. |
| `knowledge_retry_policy.py:18-27,42-47,114-117,166-183` | S có vector capacity, coherence E/D và giới hạn theo category/role. | Bỏ vector S/reservation riêng; dùng policy chung. |
| `.agents/orchestration/orchestration.config.json:4-14` | S defaults: root 5, workflow recovery 15, correction 5, task retry 1, infrastructure 2, no-start 1, executions 7, dispatches 10. | Gỡ/đổi config; các con số này **không** phải default mới 5 attempt/slot. |
| `knowledge_correction_lineage.py:95-110,118-133,231-242`; `knowledge_retry_policy.py:418-445` | Root/workflow/slot projected limits và hard stops. | Bỏ hoặc thay toàn bộ hard-stop S; rà `knowledge_activation.py:691`, `knowledge_core.py:889`, `knowledge_return_correction.py:29`, `knowledge_runtime.py:456-465`. |
| `knowledge_retry_extension.py:141-161,175-235` | Extension sửa vector/root/workflow và phải giải hard stops. | Thay bằng +1 slot, không reset history. |

## 5. Guard ghi của main

| Guard | Hành vi hiện tại | Cần đổi |
|---|---|---|
| `.agents/scripts/knowledge-core-task-guard.mjs:435-465` | Chạy scope guard trước; chặn `ast_edit`/`apply_patch`/một số LSP mutation; main edit/write không được scope nhận thì rơi vào `agent.kind !== 'sub'` và bị từ chối. Main bash đi qua nhánh `if(!file) return` tại `:463-465`. | Cho main ghi ngoài runtime; cần guard runtime rõ ràng cho mọi đường mutation được hỗ trợ, không dựa vào role writer. |
| `.agents/scripts/knowledge-scope-guard.mjs:392-407` | Nếu có coordination grant sống, main edit/write phải khớp target grant; không grant thì trả về để guard tiếp theo quyết định. | Không áp grant coordination lên main ngoài runtime. |
| `.agents/scripts/knowledge-scope-guard.mjs:188-219` | Coordination/planning đòi workflow/revision, target package và giới hạn filename. | Không dùng những điều kiện này làm điều kiện main ghi; có thể giữ grant cho child. |
| `.omp/extensions/enforce-agent-boundaries.mjs:330-340` | Main được bypass ngay tại `:332`. | Không cần nới bypass hiện tại; runtime protection phải được đảm bảo tại lớp phù hợp. |
| `.omp/extensions/advisor-reconciliation-gate.mjs:9-10` | Nạp core guard và native guard. | Gỡ native import/hook; kiểm tra thứ tự hook khi thay core guard. |

**Giới hạn quan trọng:** Đã xác minh main bash không bị nhánh role trong core guard chặn; **chưa chứng minh** hiện có guard ngăn bash ghi trực tiếp `.agents/orchestration/runtime/**`. P2-R1/D12 cần thiết kế rõ thực thi và giới hạn bảo đảm, thay vì tuyên bố bash đã được chặn.

## 6. Cancel, terminal, stop fence và bootstrap

| Điểm | Hành vi source | Hệ quả cho cancel mọi state |
|---|---|---|
| `knowledge_operations.py:527-563` | Terminal → `actions.clear()`; thiếu policy → chỉ `bootstrap-publish`; active boundary bỏ transition; outstanding attempt giao tập action hẹp; fence lại giao tập action hẹp. | Thêm đường cancel rõ ràng cho policy-null và outstanding; xác định hành vi idempotent khi đã terminal. |
| `knowledge_operations.py:564-583` | Indexed hold/prepared finalization tiếp tục lọc action; pending integration chỉ cho action pending; lock chỉ cho `recover-lock`. | Thiết kế cancel phải xét cả các intersection này, không chỉ `:539-563`; không phá CAS/lock recovery. |
| `knowledge_transition.py:295-319` | Chỉ staged v6 live; chặn boundary/claim, planner window và parent chưa idle trước transition. | Cancel không thể chỉ thêm edge: cần đường retire claim/boundary và xử lý writer sống theo P2-C5. |
| `knowledge_transition.py:409-415`; `knowledge_transition_history.py:68-71,113` | Cancel core hiện xác minh idle/settled frontier và user confirmation. | Thay xác minh idle bằng evidence user + retirement đúng attempt; cập nhật history replay. |
| `knowledge_recovery.py:26-54,57-75,103-145` | Fence là record durable; chặn admission, ghi yêu cầu exact live boundary và không xác nhận cessation. | P2-C5 yêu cầu gỡ/settle fence sau CANCELLED; hiện chưa thấy thao tác gỡ trong đoạn đã đọc. |
| `knowledge_operations.py:859-906` | `interrupted` hiện yêu cầu host không sống, scan hợp lệ, consent nếu có descendants; sau đó retire không giao. | Cancel với writer còn sống **không thể gọi nguyên xi** `_interrupt`; cần phân biệt retirement logic và writer fence, không giả nhận cessation. |
| `workflow_definition.py:223-245,265-276` | Bootstrap đặc biệt cho lifecycle; terminal core hạn chế phase. | Xét cancel trước policy/enrollment hoàn chỉnh và quy tắc terminal/history. |

## 7. Execution unit và PRE

| Câu hỏi | Kết luận có bằng chứng |
|---|---|
| PRE đã nhiều unit chưa? | **Chưa qua execution-unit mechanism này.** Parser chỉ chấp nhận `(IMPLEMENTATION, implementer)` (`knowledge_execution_units.py:65-71,90-98`); dispatch ngoài IMPLEMENTATION từ chối `execution_unit_id` (`:1671-1679`). |
| Slot hiện tính thế nào? | `logical_slot` suy ra stage entry từ history, giữ entry qua self-loop/BLOCKED resume (`knowledge_core.py:642-663`); explicit unit yêu cầu IMPLEMENTATION/implementer (`:664-668`); boundary unit dùng slot version 2 và role (`knowledge_execution_units.py:780-787`). |
| Có aggregate không? | Có aggregate implementation receipts cho required units (`knowledge_execution_units.py:1866-1873`), nhưng đó không chứng minh aggregate PRE. |
| Ảnh hưởng Phase 2 | Cần mở projection, dispatch, slot identity, tester-stage và aggregate cho PRE, bảo đảm một budget/unit và tuần tự; không thể chỉ thay parser. Đây là **đề xuất suy luận**, không phải tính năng hiện có. |

## 8. CI selectors và checks hiện có

| Selector/job | Bằng chứng và tác động |
|---|---|
| Active native separation | `.github/workflows/agent-contracts.yml:57-61`: selector `test_knowledge_native_enrollment.py`, Node `test_knowledge_native_guard.mjs`, `test_s_native_correction_host.mjs`; sửa danh sách, giữ core-task guard nếu còn coverage chung. |
| `harness-profile-validation` | `:87-124`: Harness occupant, correction suites, `test_harness_admission.py`; không xóa mù cả job vì `:105-121` cũng gọi ownership, context observation và diagnostics có thể còn dùng. |
| Default activation sharding | `:71-85` chạy `unittest_shard.py` không nêu từng file; cần rà discovery/shard selector khi xóa test. |
| Windows native canary | `:272-287` ghim tên S native và legacy Harness, kể cả grep exact output; cập nhật/xóa canary và selector S host. |
| Advisor glob | `:147-148,153-154` chạy toàn bộ advisor suites; phải xóa case `enforce` nhưng giữ checkpoint coverage. |
| Windows generic recovery | `:249-254` chạy publication/crash/round2; không xóa chỉ vì thay profile. |

Các lệnh trên là **cấu hình CI đã đọc**, không phải kết quả chạy. Ví dụ coverage cụ thể đã đọc: native enrollment test kiểm tra staged native và v5 `test_knowledge_native_enrollment.py:20-45`; operator recovery test kiểm tra process observation và interruption `test_knowledge_operator_recovery.py:397-496`. Chưa kiểm chứng prerequisite/coverage của toàn bộ selector.

## Ước lượng dòng và gap

- Tổng 16 file trong bảng ứng viên: **7.199 dòng** theo `wc -l`; đây là **tổng kích thước ứng viên**, không phải dự báo net deletion. Các module retry/correction cần thay thế, test lifecycle cần phân loại, và một phần hành vi phải được giữ.
- Riêng ba appendix: **525 dòng**. Native guard + hai native test: **611 dòng**. Các con số không bao gồm xóa từng nhánh trong file giữ lại.
- Chưa kiểm tra toàn bộ test, docs/domain, schema, validator, CI selector và caller gián tiếp; vì vậy **không thể khẳng định danh sách là mọi file hoặc ước lượng tổng dòng xóa cuối cùng**.
- Không đọc/sửa runtime archive, snapshot hay attempt branch; không chạy test.

### Context preflight

- Runtime: OMP; model: `openai-codex/gpt-6.1-terra`.
- Gate: root `AGENTS.md` không tồn tại; đã đọc `.codex/AGENTS.md`, `.omp/AGENTS.md`, `CONTEXT_GATE.md`, `SOURCE_TRUST.md` và `.agents/agent_instructions/explorer.md`.
- Skill: `using-superpowers` (skill yêu cầu subagent bỏ qua phần còn lại).