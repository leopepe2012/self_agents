# Shadow workflow progress — Nới và bỏ guard

- Workflow ID (shadow): `shadow-guard-simplification-20261226`
- Ngoại lệ quy trình: user yêu cầu (2026-12-26) không bind workflow thật, dùng shadow workflow cho toàn bộ các bước. Chi tiết: `design.md` §5.
- Không đụng: `.omp/config.yml` (user đang sửa, chưa commit), các bản ghi trong `.agents/orchestration/runtime/`.

## Trạng thái hiện tại

- Phase: Bước 1 xong, `code_reviewer` chấp nhận; đã commit (xem Lịch sử). Bước 2 (S3) chưa bắt đầu, cần plan riêng và user duyệt.
- Worktree: `D:/Source Code/self_agents-guard-simplification`, branch `feat/guard-simplification`, từ `main` = `5b76ddb`. Bản plan ở đây là bản duy nhất.
- Approval: sáu quyết định "nới" (form Ask), cách A, `design.md`, và plan Bước 1 (user, 2026-12-26).
- Plan Bước 1: `.agents/plans/2026-12-26-guard-simplification-s1/`.
- Bước tiếp: chạy CI đầy đủ (gồm `workflow_dispatch` cho bộ Windows) khi user push. Sau đó dispatch `planner` lập plan Bước 2 (S3, recovery và huỷ) theo `design.md` §4, dùng lại quy trình dọn test.
- Bài học cho các bước sau: `TARGETS:` cách bằng dấu phẩy; writer không dùng được `wait`, nên lệnh dài chạy foreground hoặc main nhận job; sửa Python thì khởi động lại OMP trước TESTING.

## Lịch sử

| Ngày | Phase | Sự kiện | Evidence |
|---|---|---|---|
| 2026-12-26 | ANALYSIS | Rà soát guard: 5 explorer và 1 thinker | `agent://GuardsHooks`, `agent://GuardsCore`, `agent://GuardsEvidence`, `agent://GuardsTransition`, `agent://GuardsScope`, `agent://GuardThinker` |
| 2026-12-26 | DESIGN | User chọn "nới" cho cả sáu tình huống, chọn cách A, chọn shadow workflow | form Ask; tin nhắn user |
| 2026-12-26 | DESIGN | Kiểm tra bản thiết kế với tư cách người lập plan; đã sửa các sai lệch được nêu vào `design.md` | `agent://BuilderCheck` |
| 2026-12-26 | DESIGN | Tách trường hợp file state không đọc được: writer chỉ cảnh báo, mở workflow mới thì từ chối | advisory EngineeringGuard |
| 2026-12-26 | DESIGN | User duyệt `design.md` ("Oke bắt đầu planning chi tiết để triển khai") | tin nhắn user |
| 2026-12-26 | PLANNING | User yêu cầu tính thêm phương án dọn test lỗi thời; thêm vào `design.md` §5 và chuyển cho planner Bước 1 | tin nhắn user; `agent://PlanStep1` |
| 2026-12-26 | PLANNING | Plan Bước 1 xong; `validate_planning_artifacts.py` exit 0 (chỉ kiểm ID và tham chiếu) | `agent://PlanStep1` |
| 2026-12-26 | PLAN_REVIEW | User duyệt plan Bước 1 ("Oke tôi approve"). Tạo worktree và branch; kiểm kê từ worktree: `complete: true`, `unsettled: false` | tin nhắn user; `git worktree list` |
| 2026-12-26 | PRE_IMPLEMENT_TESTING | Phiên OMP mới tại worktree; kiểm kê cũ `complete: true`, `unsettled: false` (bảy CANCELLED). Dispatch `tester` TASK-001 | `agent://S1PreTester` |
| 2026-12-26 | PRE_IMPLEMENT_TESTING | TASK-001 bị chặn: main viết `TARGETS:` cách bằng dấu cách, hợp đồng đòi dấu phẩy (`RUNTIME_CONTRACT.md:408`), nên edit bị từ chối. Tester đã sửa qua bash hai file trong TARGETS (xoá `InventoryPolicyTests`, `valid_attempt`, helper mồ côi; bỏ import ở recovery), đúng nội dung plan nhưng sai kênh; round2 lỗi import tạm thời. Dispatch lại với dòng TARGETS đúng | `agent://S1PreTester` |
| 2026-12-26 | PRE_IMPLEMENT_TESTING | TASK-001 xong (edit tool). Bảng S1 áp dụng, giữ `NestedSupportInventoryTests` chờ CI. A exit 2 (thiếu script, đúng kỳ vọng; chưa có `$S1_COPY`); B 5/5 fail đúng hành vi cũ (2 do thiếu script); C 5/7 fail đúng hành vi cũ; D OK. Nạp module: round2 31, recovery 52, vectors 5, 0 lỗi; Legacy/TesterStage 5 OK. Test −813/+283 dòng. `inventory_cr010_vectors.py` còn LF trong working copy (autocrlf, diff chỉ nội dung). Lệch quy trình: tester đọc proc và chạy shell chỉ đọc sau một lần bị từ chối | `agent://S1PreTester2`; `proc://python-unittest-2` |
| 2026-12-26 | IMPLEMENTATION | TASK-002 xong: `knowledge_inventory.py` 59 dòng. E (compile, `node --check`) exit 0. A: worktree trả `complete:true, unsettled:false, workflows:[], warnings:[]` exit 0; importtime chỉ có `workflow_definition` trong module dự án; `--audit` exit 2. Bản sao bảy file (`$S1_COPY`) chưa có: hook chặn main liệt kê runtime | `agent://S1ImplInventory` |
| 2026-12-26 | IMPLEMENTATION | TASK-003 xong: `knowledge-scope-guard.mjs` −64/+21. E: `node --check` 0, `VP-022 veto raw host` 1/1 (fixture, chưa phải host phiên mới). C: 7/7 đạt (ba ca S1, CR-001, CR-015, hai ca p2-v016). Dừng chờ khởi động lại OMP trước TASK-004 | `agent://S1ImplScopeGuard`; `proc://node-knowledge` |
| 2026-12-26 | IMPLEMENTATION | User khởi động lại OMP. Phiên mới (omp PID 22784) bắt đầu 11:42:00, sau mtime `knowledge-scope-guard.mjs` 11:37:16, nên đã nạp JS mới. Host `--host-server` của worktree (PID 33532, 11:42:03) chạy và trả lời `inspect` thăm dò bằng lỗi có cấu trúc `evidence_unusable`, tức host đã phục vụ yêu cầu. Dispatch `implementer` TASK-004 | `ps`; `inspect s1-host-ready-probe` |
| 2026-12-26 | IMPLEMENTATION | TASK-004 xong: `knowledge_runtime.py` −327/+1, bỏ `--inventory`/`--audit` và mười symbol kiểm kê, không alias. E: compile 0; `validate_runtime_state.py` (import `knowledge_runtime`) exit 0; A trên worktree exit 0. Import trực tiếp qua shell bị hook chặn (bridge), đúng như plan. `NestedSupportInventoryTests` còn gọi `runtime.inventory`, xoá ở TESTING | `agent://S1ImplRuntime` |
| 2026-12-26 | IMPLEMENTATION | TASK-005 xong: `knowledge_operations.py` −133/+29. `_create_workflow` lấy `_exclusive(runtime/.workflow-create)` trước `knowledge_inventory.inventory`, từ chối `operation_conflict` khi có cảnh báo (kèm hướng dẫn chuyển file) hoặc workflow đang chạy. Bỏ cụm `_resource_guard`…`_foreign_conflict` và năm lời gọi `_resources`, gỡ bảy lớp bọc. Main đọc diff: khớp CHG-004. E: compile 0; `rg` không còn tên đã bỏ | `agent://S1ImplOperations`; `git diff main` |
| 2026-12-26 | IMPLEMENTATION | TASK-006 xong: router, ba hợp đồng, hai tài liệu domain, `index.md`, CI dòng 289 → `test_knowledge_round2.CheckoutCreationTests` (8 file, −46/+40). D 2/2 đạt; sáu validator của `validate` đều exit 0. G chỉ còn `NestedSupportInventoryTests` trong test (tester xoá ở TESTING) và `_LIVE_MARKERS` ở `knowledge_operations.py:639`. Hằng này có từ main, dùng cho recovery anchor (bước 2), không thuộc kiểm kê đã bỏ. Mẫu G trong plan bắt quá rộng, nên ghi ngoại lệ và báo reviewer, không xoá | `agent://S1ImplDocs` |
| 2026-12-26 | IMPLEMENTATION | Sửa plan theo advisory EngineeringGuard (verification_plan_gap): planner bỏ `_LIVE_MARKERS` khỏi mẫu G chung, thêm dòng 141 chỉ cấm tên này trong `knowledge_runtime.py`; các mẫu và phạm vi khác giữ nguyên. `validate_planning_artifacts.py` exit 0. G dòng 140 chỉ còn khớp `NestedSupportInventoryTests` (xoá ở TESTING); dòng 141 exit 0. Chờ user duyệt bản sửa | `agent://S1PlanGFix` |
| 2026-12-26 | TESTING | User duyệt bản sửa G và khởi động lại OMP. Host worktree PID 7060 bắt đầu 11:57:07, sau mtime `knowledge_operations.py` 11:46:21; `inspect` thăm dò trả lỗi có cấu trúc. Chưa có `$S1_COPY`. Dispatch `tester` TASK-007 | tin nhắn user; `ps`; `agent://S1Testing` |
| 2026-12-26 | TESTING | TASK-007 đạt mọi lệnh trừ A2 (gate chưa xong). Tester xoá `NestedSupportInventoryTests`, helper riêng và import `knowledge_runtime`. A1/A3 0, A4 2; B 5/5; C 7/7; D 2/2; E đạt (VP-022 raw host 1/1); F dòng 1 3/3, dòng 2 11/11, sáu validator 0; G dòng 140 và 141 không khớp; CI-selector `OK`; shard 7/7 rc 0; ba TAP 12/12, 1/1, 2/2. Script 4279 → 3865 (−414, kể cả `knowledge_inventory.py`). Test +282/−988. Thiếu A2 (`$S1_COPY`). `wait` bị guard chặn với writer, nên main nhận job F và dispatch tester riêng cho TAP | `agent://S1Testing`; `agent://S1TestingTap`; `proc://echo-1` |
| 2026-12-26 | REVIEW | `code_reviewer`: changes_required (0 critical, 0 high, 2 medium, 1 low). CR-001: `knowledge_inventory.py` nhận khoá JSON trùng nên file mơ hồ bị coi là settled. CR-002: thiếu A2 (bản sao bảy file). CR-003: `RUNTIME_RECOVERY_CORRECTION.md:410` còn điều kiện "no conflicting fence". Xác nhận §2 còn nguyên; script −414. Chuyển sang REMEDIATION: implementer sửa CR-001 và CR-003 | `agent://S1Review` |
| 2026-12-26 | REMEDIATION | CR-001: `knowledge_inventory.py` thêm `object_pairs_hook` từ chối khoá trùng ở mọi tầng (59 → 67 dòng). CR-003: sửa câu ở `RUNTIME_RECOVERY_CORRECTION.md:410`, bỏ điều kiện fence xung đột, giữ stop fence, debt và pending Git effect. Compile 0, A1 0, D 2/2, `validate_agent_contracts` và `validate_workflow_contracts` 0. Dispatch tester thêm ca hồi quy khoá trùng | `agent://S1FixCR001`; `agent://S1FixCR003` |
| 2026-12-26 | REMEDIATION | Tester thêm `CheckoutCreationTests.test_duplicate_key_state`: CLI báo tên file trong `warnings`, `complete:false`, không có dòng; tạo ID khác bị `operation_conflict`, không ghi state. Ca mới 1/1, B 6/6, C 7/7. Test so với main: round2 +242/−579. Dispatch `code_reviewer` xem lại CR-001, CR-003 | `agent://S1TestCR001` |
| 2026-12-26 | REVIEW | Re-review: CR-001 và CR-003 resolved, không có phát hiện mới. Chỉ còn CR-002 (A2). Nếu A2 đạt trên `knowledge_inventory.py` không đổi thì chấp nhận S1 | `agent://S1ReReview` |
| 2026-12-26 | TESTING | User tạo `S1_COPY` = `C:/Users/Admin/AppData/Local/Temp/s1_copy` bằng script sao bảy JSON, rồi khởi động lại OMP. Host worktree PID 2312 bắt đầu 13:48:48, sau mtime `knowledge_inventory.py` 12:08:09; `inspect` thăm dò trả lỗi có cấu trúc. Dispatch `tester` TASK-007 chỉ chạy A2 | tin nhắn user; `ps`; `agent://S1TestA2` |
| 2026-12-26 | TESTING | A2 đạt: exit 0, `complete:true`, `unsettled:false`, `warnings:[]`, đúng bảy file, đều `CANCELLED`/`settled:true`. `knowledge_inventory.py` blob `d4070f087b3b5e0bd1b3ac1d8d74f2e832eb6fcb`. TASK-007 xong. Dispatch `code_reviewer` xem bằng chứng A2 | `agent://S1TestA2` |
| 2026-12-26 | REVIEW | `code_reviewer` accept: CR-002 resolved, không còn phát hiện. Blob `knowledge_inventory.py` khớp bằng chứng A2. Commit Bước 1 kèm hai thư mục plan | `agent://S1FinalReview` |

## Mở phiên mới

Dán làm tin nhắn đầu tiên trong OMP mở tại worktree:

```text
Tiếp tục shadow workflow nới và bỏ guard, Bước 1. Nguồn trạng thái:
.agents/plans/2026-12-26-guard-simplification/progress.md. Đọc file đó, design.md cùng thư mục,
rồi bốn file trong .agents/plans/2026-12-26-guard-simplification-s1/. Plan đã được duyệt.
Không create_workflow, không dùng runtime v6. Làm tiếp từ mục "Bước tiếp"; ghi một dòng Lịch sử
sau mỗi việc. Dispatch writer bằng dòng TARGETS: đúng theo tasks.md.
```
