# S1 — Kế hoạch thực hiện

[Đặc tả](spec.md) · [Thứ tự](tasks.md) · [Kiểm chứng](verification-plan.md). Dùng Python chuẩn và Node hiện có. Tách lệnh kiểm kê để OMP đang mở vẫn dùng được lệnh cũ đến lúc khởi động lại. Không giữ hai lệnh sau S1.

```json
{"planning_trace_version":1,"change_map":[
{"id":"CHG-001","action":"create","requirement_refs":["REQ-001"],"paths":[".agents/scripts/knowledge_inventory.py"],"intent":"Một hàm đọc state dùng chung cho CLI và lúc tạo."},
{"id":"CHG-002","action":"modify","requirement_refs":["REQ-002","REQ-004"],"paths":[".agents/scripts/knowledge-scope-guard.mjs"],"intent":"Chuyển sang CLI mới, cảnh báo và xét vai thay cho cửa sổ theo workflow."},
{"id":"CHG-003","action":"modify","requirement_refs":["REQ-001"],"paths":[".agents/scripts/knowledge_runtime.py"],"intent":"Bỏ toàn bộ kiểm kê cũ sau khi nạp lại OMP."},
{"id":"CHG-004","action":"modify","requirement_refs":["REQ-003","REQ-004"],"paths":[".agents/scripts/knowledge_operations.py"],"intent":"Khoá tạo tại checkout; bỏ loại trừ tài nguyên giữa các workflow."},
{"id":"CHG-005","action":"modify","requirement_refs":["REQ-005"],"paths":[".omp/WORKFLOW_ROUTER.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md",".agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md",".agents/domain/harness/core-admission.md",".agents/domain/harness/core-owner-recovery.md",".agents/domain/index.md",".github/workflows/agent-contracts.yml"],"intent":"Thay hướng dẫn, nguồn tra cứu và bộ chọn Windows; giữ các neo còn người dùng."}
]}
```

```yaml
preparation_targets: []
no_preparation_rationale: PRE dùng host, hook và dữ liệu tạm sẵn có; không cần dựng khung.
```

## Đường đọc và ghi

**CHG-001.** `inventory(root: Path) -> dict` và `python -B .agents/scripts/knowledge_inventory.py --inventory --root <checkout>`. Đây là lệnh thay cho ví dụ ở §5 thiết kế. Dùng `argparse`; ngoài thư viện chuẩn chỉ nhập `workflow_definition.TERMINAL` (file đó chỉ nhập `re`, dòng 2,47). Không cần Git. Không nhập `knowledge_runtime`, `check_knowledge_targets`, bootstrap, projection hay publication. Không hỗ trợ `--audit`.

- Duyệt một lần các `<id>.json` không bắt đầu bằng dấu chấm ngay trong `.agents/orchestration/runtime/`, theo tên. Không có thư mục thì rỗng. Không theo link hay reparse point ra ngoài; giữ kiểm tra đường dẫn hiện có. Không đọc thư mục con, lock, guard hoặc file điều khiển ẩn như `knowledge_worktree.py:14–15`. Lỗi liệt kê thư mục không phải lỗi của một file; không giả làm thư mục rỗng.
- Trả một JSON, ví dụ `{"complete":true,"unsettled":false,"workflows":[{"file":"a.json","current_state":"CANCELLED","settled":true}],"warnings":[]}`. Đọc JSON UTF-8, chấp nhận BOM. Chỉ cần `current_state` là chuỗi không trắng. Chuỗi lạ không thuộc `TERMINAL` nên vẫn đang chạy. Lỗi đọc, link không an toàn, JSON hỏng, thiếu hoặc sai kiểu trường này: đưa tên file vào `warnings`, không tạo dòng giả, đọc tiếp. `complete` khi không có cảnh báo; `unsettled` khi có dòng chưa kết thúc, độc lập với `complete`. File hỏng vẫn trả mã 0.

**CHG-002.** Trong `inventory(root)` đổi đường dẫn script, giữ giới hạn `spawnSync` và từ chối khi tiến trình lỗi hoặc phản hồi không dùng được. Không yêu cầu `complete === true`. `writerWindow(root, writers, ctx)` không trả ID. Báo từng tên trong `warnings` trước khi xét `unsettled`. Nếu có workflow chạy, chỉ nhận khi mọi writer là planner. `declaredFiles` đã buộc đúng loại đường dẫn. Giữ lỗi chứa `workflow conflict` cho lô bị từ chối.

- `knowledge-core-task-guard.mjs:737–742,773–785` đã chuyển `ctx` vào `scopes.spawn` và `scopes.guard`. Truyền tiếp qua `admitBatch(batch, ctx)` và `child.validate(ctx)` → `validateDeclared(row, ctx)` cho cả ghi và bash của tester. Dùng `ctx.ui.notify(text, 'warning')` nếu có, không thì `console.warn(text)` như dòng 823–827. Không gọi `warnMain` vì câu kết chỉ đúng cho main. stderr của Python bị `spawnSync` thu lại, không tự đến người dùng.
- Xoá `slots`, `slotFor`, `planPackage`, `row.window`, so ID, số owner, package, slot, revision, lý do, trạng thái planner và đọc lại state. Giữ `digest` cho `readerProfile`, pin phiên và file, thu hồi khi lỗi, `creating` trong cùng host, quyền reader và managed claim. Không đụng `runtimeDirs` ở JS: `git worktree list` tại `knowledge-core-task-guard.mjs:608–619` bảo vệ đường dẫn runtime, không xét workflow khác.

**CHG-003.** Bỏ `knowledge_runtime.py:63–377,381–388`, `os`, `canonical_digest` và phần nhập chỉ dùng ở đó. Không để alias. Giữ `knowledge_runtime_errors` cho `validate_runtime_state.py:18`, `--host-server` và các `--phase`. Không cắt kiểm lịch sử riêng của `inspect` hay validator.

**CHG-004.** Trong `_create_workflow(root, params)` thay `publication_guard(target)` bằng `_exclusive(target.parent / '.workflow-create')` sau `mkdir`. Lấy khoá trước khi gọi `inventory(root)`, giữ qua kiểm trùng ID và thư mục evidence, `os.link`, đồng bộ và dọn file tạm. Không dùng thư mục Git chung. Nếu có `warnings`, trả `OperationError('operation_conflict', ...)` nêu tên và `Move <file> out of .agents/orchestration/runtime/ before creating a workflow.` Nếu có dòng đang chạy, cùng mã, nêu tên workflow đang chiếm checkout. Không tạo state khi từ chối. Lỗi qua `_dispatch` → `_failure` → `advisor-reconciliation-gate.mjs:178–185`.

`_exclusive` (1658–1670) dùng `publication_guard` (`runtime_state_publication.py:177–178,191–232`): OS nhả khoá khi tiến trình chết. Giữ file `.workflow-create-core-update.guard`; người sau dùng lại token hoặc điền file rỗng. Không xoá theo tuổi, không tạo `.lock`. Khi còn người giữ, chờ tối đa 60 giây rồi `slot_busy`. Không đổi khoá ghi state và CAS từng workflow.

Bỏ cả cụm 1055–1148: `_resource_guard`, `_checkouts`, `_pending_paths`, `_resources`, `_foreign_conflict`. Bỏ lời gọi tại `publish_approval` (303), `_recover_plan` (340), `_claim` (1167), `_reconcile` (1599), `_revert` (1946). Gỡ lớp `_exclusive(_resource_guard(root))` tại 302,339,1598,1945,2286 (`_settle_uncertain`),2386 (`_drift_cleared`),2516 (`_publish` nhánh claim). Giữ nội dung bên trong kể cả `observe_baseline`, `reserve`, `_commit` và Git CAS. Sửa chú thích 60–63. Không xoá `_exclusive`, `git`, `resource_fenced` hay `UNSUPPORTED_LIVE_CONTROL` còn dùng nội bộ.

### Ranh giới để lại cho bước 2

- Fence: `_cancel` ghi khi còn writer; `_pending_effect`/`_effect_fence` ghi drift hoặc effect chưa rõ. `unreleased_fences` chỉ còn `_inspect_view` (906,922), `_settle_uncertain` (2284, cùng workflow) và `_release_fence` (2430, dùng `_writer_cleared`, `_drift_cleared`, `_uncertain_cleared`). Giữ bằng chứng huỷ, release và lỗi mất đường dẫn ở 2056,2633. Không lấy các kết quả này để nhận writer hay mở workflow.
- Attempt: giữ `_attempts`, `_inspect_view`, `_remediation`, `_claim` và `require_parent_idle`; `_active` cho `_non_deliver`, `_interrupt`, `_reconcile`, `_writer_event`, `_host_evidence`. Giữ `_grant`, `_successor`, `_cancel`, `_publish` (nợ và chặn thao tác 2499,2544–2552), `_callback`, `_tester_stage` (3106). Giữ `audit_attempts` cho `knowledge_core.py:1886` và `knowledge_recovery.py:1028`, `knowledge_core.attempt_blockers` và `knowledge_projection` cho tiến độ, lịch sử và hoàn tất. Không bỏ marker, journal, cleanup hay xử lý publication dở của chính workflow.

## CHG-005 — Đồng bộ trong S1

- Router 118–121 và `RUNTIME_CONTRACT.md:68–98,369,416–426`: thay lệnh, giải thích cảnh báo, tạo mới và ngoại lệ planner. Tách báo cáo bàn giao có ngày giờ khỏi quyết định nhận ghi. Giữ neo `read-only-runtime-exit-inventory`, `inventory-classification-and-admission`. `RUNTIME_RECOVERY_CORRECTION.md:101,146,182–210,226`: bỏ tuyên bố kiểm chung, nợ/fence chặn workflow khác và khoá chung; giữ `inventory-and-grants` cùng quy tắc bảo trì nội bộ. `NESTED_DELEGATION_CONTRACT.md:63–69` giữ vòng đời bản ghi hỗ trợ, bỏ tác dụng chặn.
- `core-admission.md:11–12,25,109` và `core-owner-recovery.md:11,21`: nêu phạm vi mới, cập nhật điểm vào và liên kết lịch sử về gói này. Trong `index.md` thêm `knowledge_inventory.py` theo đường dẫn đầy đủ vào nguồn `harness.core-admission`. Không đổi danh tính capability. CI dòng 289 thay selector đã xoá bằng `test_knowledge_round2.CheckoutCreationTests` trong danh sách Windows. Linux và Windows thủ công đã chạy cả file.
- Không có luật riêng cho đầu ra kiểm kê trong `validate_agent_contracts.py`, `validate_workflow_contracts.py`, `validate_runtime_state.py`, schema hay state-model. Chỗ kiểm đầu ra cần đổi là `knowledge-scope-guard.mjs:69–72`. Các state-model chỉ trỏ tới neo còn giữ. Không thêm luật thay thế.

## Triển khai và lùi

Không mở workflow thật trên main hay worktree khi chuyển. Cài bộ đọc trước, chuyển JS rồi khởi động lại OMP **trước khi xoá CLI cũ**. Không giao tiếp việc cho phiên còn giữ JS cũ. Mỗi sửa Python là một thay đổi trọn file, không để import treo. Nạp lại host cuối bước. Không thay dữ liệu. Khi cần lùi, revert nguyên commit S1 rồi mở lại OMP.

Ước tính dòng bỏ/thêm, không tính test, tài liệu và CI: `knowledge_inventory.py` 0/55, `knowledge-scope-guard.mjs` 65/17, `knowledge_runtime.py` 325/1, `knowledge_operations.py` 132/24. Tổng 522/97, giảm khoảng 425 dòng.
