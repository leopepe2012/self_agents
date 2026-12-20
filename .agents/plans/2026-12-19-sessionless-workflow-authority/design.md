# Thiết kế: Workflow không binding session, một nhánh v6 thống nhất

- Ngày: 2026-12-19
- Trạng thái: bản cuối sau brainstorming và builder check; chờ user duyệt để lập plan
- Vị trí: `.agents/plans/2026-12-19-sessionless-workflow-authority/design.md`
- Repo: `F:/CodeSource/self_agents`
- Nguồn: rà soát guard 2026-12-19; phản biện `thinker` (chỉ đọc); explore `BindingInventory`, `HostChildControl` (chỉ đọc, chưa chạy test); các quyết định của user trong phiên brainstorming.

## 1. Ý định và lý do

LLM (orchestrator hoặc agent) có thể sai ở bất kỳ bước nào. Knowledge Core v6 hiện gắn quyền vận hành workflow với **main session đã bind nó** (SHA đường dẫn transcript, selection journal, binding intent, owner epoch, takeover) và có nhiều guard đòi bằng chứng hoàn hảo. Khi một bước lệch hoặc phiên mất, workflow rơi vào trạng thái không tiếp tục, không hủy, không release được, và không có cách nào làm tiếp.

User muốn: **orchestrator host luôn tác động được để sửa khi gặp lỗi; user và orchestrator là quyền cao nhất để workflow vận hành**, thay vì guard chặt tốn tài nguyên và thời gian. Ưu tiên xử lý vấn đề lớn nhất trước: binding cứng.

Điểm kẹt thực tế do binding (từ rà soát, có `path:line`):

| Điểm kẹt | Cơ chế |
|---|---|
| Binding intent treo | Intent ghi nhưng selection chưa publish (`advisor-session.mjs:111`); chỉ settle khi rebind từ đúng session gốc và head chưa đổi (`advisor-session.mjs:162-169`); detach không consume; bind lặp lại chỉ trả `already_bound` (`knowledge-core-task-guard.mjs:1095-1101`); session khác bind cùng workflow bị chặn (`advisor-session.mjs:100-110`). |
| Mất bằng chứng owner | Mất session file / original binding / lineage (`knowledge-core-task-guard.mjs:26-41,194-226`). |
| Owner mất khi advisor `checkpoint`/`enforce` | Takeover và recovery đều từ chối (`knowledge-core-task-guard.mjs:1034-1036`, `knowledge_owner_recovery.py:572-573`). |
| `selection.lock` bị bỏ lại | Lock độc quyền theo session (`advisor-session.mjs:152`), không có recovery. |
| Terminal nhưng chưa release | Release đòi owner hiện hành và terminal audit (`knowledge-core-task-guard.mjs:1161-1192`). |

## 2. Quyết định đã chốt (của user)

| # | Quyết định |
|---|---|
| D1 | Bỏ hoàn toàn binding cứng workflow ↔ session/owner và SHA dùng để chứng minh owner. |
| D2 | Host = OMP extension trong main process + publisher Python hiện có (`knowledge_runtime.py`, CAS, publication guard). Không thêm service. |
| D3 | Writer mặc định ghi trong linked worktree riêng của từng dispatch; host kiểm tra delta rồi mới đưa vào checkout chính. Worktree **không** được coi là cô lập chống writer cũ. |
| D4 | Writer cũ chưa xác minh dừng → vẫn inspect, reconcile, lập kế hoạch; **chặn ghi** (chi tiết §6). |
| D5 | Kiểm tra dừng bằng công cụ có sẵn, effort nhỏ (§6). User chấp nhận rủi ro còn lại; user kiểm soát số OMP instance nên case nhiều instance hiếm. |
| D6 | Xác thực: máy cá nhân, tin user ở main session, không đăng nhập. Approval vẫn ghi riêng cho từng thao tác cần duyệt. |
| D7 | Advisor: ledger theo workflow, chỉ giữ mode `checkpoint`; bỏ `enforce`. |
| D8 | Sửa trực tiếp v6, không sinh definition version mới. v6 quy về **một nhánh** với nguyên tắc nhất quán. |
| D9 | Xóa hẳn các loại workflow cũ (S, Harness, v5/legacy, native pilot, advisor `enforce`) gồm scripts, tests, contracts, appendix. Bỏ toàn bộ runtime record cũ; không migrate, không giữ reader. Chỉ ưu tiên phiên mới. |
| D10 | Chia hai giai đoạn để tránh một task nặng rủi ro cao. **Giai đoạn 1 = bỏ binding** (làm trước). Giai đoạn 2 = gộp retry/correction/recovery và xóa S/Harness/v5. |
| D11 | Không dùng v6 có binding để triển khai việc này. Dùng **shadow workflow** (§9). |
| D12 | Orchestrator sửa lỗi qua thao tác host (`inspect` / `submit` với CAS / `operation`), không sửa trực tiếp file runtime. |
| D13 | Giai đoạn 1 có **một** thao tác recovery hẹp: đánh dấu attempt `interrupted` để chạy attempt thay thế (§6.1). |

Quyết định của tôi (orchestrator), user kiểm tra khi đọc:

| # | Quyết định |
|---|---|
| C1 | Attempt **đóng** theo đúng một trong hai đường: (a) **giao bình thường** = có native terminal **và** snapshot delta đã reconcile (tích hợp hoặc loại); (b) **`interrupted` đã commit** (§6.1) = retire đúng claim đó mà không chấp nhận delivery. Sau cả hai đường, worktree bị retire và claim không còn outstanding. Kiểm tra PID OMP ở §6 chỉ áp dụng cho attempt **chưa có terminal** và chưa đóng; attempt đã có terminal nhưng chưa tích hợp không cần OMP thoát. |
| C2 | **Mức kiểm tra phạm vi ghi** = kiểm tra hợp tác ở tool `edit`/`write` + từ chối delta ngoài scope khi tích hợp (§7.4). Ghi qua shell/build hook/MCP không chặn được trước, nhưng không vào checkout chính nếu ngoài scope. |
| C3 | **Tích hợp theo snapshot**: chỉ tích hợp đúng commit đã kiểm tra, trên baseline đích không đổi (§7.4). |

## 3. Mục tiêu

- **G1.** Mở và vận hành workflow từ bất kỳ main session nào chỉ bằng `workflow_id`. Không bind, rebind, detach, release, takeover.
- **G2.** Mất main session không làm mất khả năng inspect, reconcile, sửa lỗi hay xin quyết định của user.
- **G3.** Guard chỉ chặn ở rủi ro thật: ghi đồng thời, phạm vi chưa duyệt, kết quả chưa xác minh.
- **G4.** Giữ approval, ranh giới role, PRE, final TESTING, review, integrity evidence, không pass giả.
- **G5 (giai đoạn 2).** Mọi sai sót của LLM đều có đường sửa; một nhánh v6 duy nhất.

## 4. Phi mục tiêu

- Không thay binding bằng cơ chế binding đổi tên (lease theo session, owner token, selection journal mới).
- Không sandbox thật (Job Object, cgroup, mount hạn chế) trong giai đoạn 1.
- Không hỗ trợ Linux/macOS cho bước quét process trong giai đoạn 1.
- Không giữ reader cho runtime record cũ.

## 5. Anti-goal

- `workflow_id` trở thành chìa khóa cấp quyền.
- Writer cũ còn sống ghi đè writer mới mà host biết được nhưng không chặn.
- Xác nhận của user hoặc kết quả quét rỗng được ghi như **bằng chứng** process đã dừng.
- Attempt chưa rõ trạng thái bị tự coi là `no-start` hoặc tự retry.
- Bỏ binding để lại khoảng trống: dispatch/ghi không được kiểm tra role/scope.

## 6. Kiểm tra writer cũ (D4, D5)

Sự thật từ explore (`HostChildControl`):
- Child task OMP là session **trong process OMP** (main thread hoặc worker thread), không phải process OS riêng (`omp://tools/task.md:129-153`). Hook không nhận PID, không có API dừng process tree.
- Bash job của child có thể được chuyển sang parent khi child kết thúc; event `terminal` không chứng minh mọi writer đã dừng (`omp://tools/task.md:188-190`). Agent đã kill có thể được revive (`omp://tools/task.md:136-142`).
- Có thể chạy nhiều OMP instance cùng lúc; "OMP đã restart" không chứng minh instance cũ đã thoát.

Quy tắc:
1. Lúc admit dispatch, host ghi **PID + thời điểm khởi động của process OMP** đang chạy attempt vào record attempt.
2. Khi cần ghi tiếp trên tài nguyên của attempt **chưa có native terminal và chưa đóng** (C1), host kiểm tra process có đúng PID + thời điểm khởi động đó:
   - **còn sống** → attempt thuộc một OMP instance đang chạy; chặn ghi. Instance đó tự xử lý, hoặc user chủ động dừng nó.
   - **đã thoát** → mọi child agent của attempt đã dừng; chuyển bước 3.
3. **Chẩn đoán phụ (Windows, chỉ một chiều):** liệt kê `Win32_Process` (`ProcessId`, `ParentProcessId`, `CreationDate`), tìm process có chuỗi parent về PID OMP cũ (so thời điểm tạo để loại PID tái sử dụng).
   - **thấy** → chặn ghi, đưa danh sách cho user; user tự dừng hoặc chủ động quyết định đi tiếp.
   - **không thấy** → cho ghi tiếp, ghi nhận là *"không phát hiện"*, **không** phải *"đã chứng minh dừng"*. Giới hạn đã biết: shell trung gian đã thoát làm mất liên kết về OMP (`ParentProcessId` trỏ PID đã chết); process tách khỏi cây (service, scheduled task) không bắt được.
4. Host không tự kill process nào.

### 6.1 Thao tác `interrupted` (D13)

Dùng khi attempt không có native terminal (vd. OMP crash trước khi ghi terminal) và không thể settle theo đường thường.

- Điều kiện: qua kiểm tra §6 (process OMP của attempt đã thoát; quét không thấy process con, hoặc user chủ động quyết định đi tiếp khi có danh sách).
- Người thực hiện: user hoặc orchestrator, qua `submit` với CAS và `operation_id`.
- Hiệu lực: attempt chuyển `interrupted`; **claim/boundary của đúng attempt đó được retire** (đóng theo đường (b) của C1, không chấp nhận delivery), nên không còn là công việc outstanding chặn transition. Worktree và delta được **giữ nguyên để xem**, không tính là đã giao, không tích hợp. Cho phép admit **một attempt thay thế** cho cùng công việc.
- Không: tự retry, ghi `no-start`, chấp nhận return của attempt cũ, xóa evidence. Callback muộn của attempt cũ vẫn gắn vào attempt cũ và không đổi kết quả attempt thay thế.
- Tính vào ngân sách retry hiện có của slot; không reset ngân sách (gộp luật retry là việc giai đoạn 2).

## 7. Kiến trúc giai đoạn 1

### 7.1 Trách nhiệm

| Module | Thay đổi |
|---|---|
| Workflow state | Không lưu session owner, owner epoch, owner transfers, recovery authority theo session. Giữ revision/CAS, phase, approval, công việc chưa settle, stop status, evidence. |
| Host (extension + publisher) | Kiểm tra role, scope, approval **theo từng thao tác**; publish qua CAS. Không tra session nào sở hữu workflow. |
| Dispatch / attempt | Claim, lifecycle, return gắn với **attempt** (dispatch/attempt ID, child ID, PID + start time OMP). Callback muộn thuộc attempt gốc, không settle attempt mới. |
| Writer | Worktree riêng mỗi dispatch; quy tắc §6. |
| Advisor | Ledger theo `workflow_id`; concern gắn dispatch/review gốc; đổi phiên không cần chuyển ledger; chỉ `checkpoint`. |
| Presentation | Workflow đang chọn chỉ để điều hướng, không nằm trên đường ghi. |

Interface cho main: `inspect(workflow_id)`, `submit(workflow_id, expected_revision, operation_id, action, payload)`, `operation(operation_id)`. Cùng `operation_id` + cùng nội dung → trả kết quả đã ghi; khác nội dung → conflict. Mất phản hồi → tra `operation`, không launch lại child.

### 7.2 Xóa, thay, giữ (theo inventory `BindingInventory`)

| Nhóm | Vị trí chính | Xử lý |
|---|---|---|
| Tool bind | `advisor-reconciliation-gate.mjs:66-200` (`advisor_checkpoint_bind`, `knowledge_core_bind`, `knowledge_core_release`, `workflow_session_detach`) | Xóa tool. **Giữ extension** và các hook advisor/core khác (`:217-257,335-381,415-443`); `.omp/config.yml:14-18` vẫn nạp extension. Checkpoint enrollment chuyển sang theo workflow. Terminal audit của release (`knowledge-core-task-guard.mjs:1161-1192`) giữ lại như kiểm tra completion, không gắn binding. |
| Session store | `advisor-session.mjs` (selection chain, intents, `selection.lock`, `detachedHolds` `:324-334`) | Xóa phần selection/intent/lock. Vai trò tìm workflow chưa settle của `detachedHolds` thay bằng truy vấn attempt chưa settle theo workflow. |
| Owner trong guard JS | `knowledge-core-task-guard.mjs:26-278,402-451,603-637,699-824,833-996,1193-1262,1308-1438` | Thay owner check bằng kiểm tra role/scope/approval theo thao tác và attempt provenance. |
| Owner trong Python | `knowledge_lifecycle.py`, `knowledge_provenance.py`, `knowledge_staging_schedule.py:750-817`, `tester_stage.py:586-703`, `knowledge_worktree.py:115-291`, `knowledge_finalization.py`, `knowledge_indexed_hold.py`, `knowledge_recovery.py`, `knowledge_recovery_control.py`, `knowledge_infrastructure_evidence.py`, `knowledge_return_correction.py`, `knowledge_return_rejection.py`, `knowledge_core.py`, `knowledge_transition_history.py` | Bỏ `native_owner`/`owner_epoch`/`current_binding` khỏi quyền; dùng attempt provenance làm discriminator, không dùng owner nullable. |
| Owner recovery / takeover | `knowledge_owner_recovery.py`, `knowledge_operator_recovery.py` (phần takeover/transfer) | Xóa phần takeover/transfer/bind authority. Phần còn dùng cho S/Harness để giai đoạn 2. |
| Lifecycle `unknown` không binding | `knowledge_lifecycle.py:126-134` trả `None` | Đổi thành **từ chối**: không chấp nhận return thiếu native terminal. |
| Session digest của **child** | `capture_context_observation.py:238-250`, `check_result_contract.py:559-560` | **Giữ**: đây là bằng chứng child thực sự chạy, không phải quyền của main. |
| Native pilot | `knowledge-native-guard.mjs` (`knowledge_dispatch_arm`) | Giai đoạn 1 chỉ gỡ phần phụ thuộc selection/owner cần thiết để không vỡ; xóa ở giai đoạn 2. |
| Contracts/docs | `ORCHESTRATOR.md:71,84,86`; `RUNTIME_CONTRACT.md:71-72,98,460-478,494,594,741,833`; `ADVISOR_RECONCILIATION.md:7-13,80`; `RUNTIME_APPENDIX_RECOVERY.md:43-81,131-144`; `wf_*/state-model.md` (bind/detach); `.agents/domain/harness/{advisor-reconciliation,core-admission,core-owner-recovery}.md` | Cập nhật về mô hình không binding. Appendix S/Harness/Legacy: giai đoạn 2. |
| Schema `owner` | `runtime-state.common.schema.json:305-314,350-360` | **Không xóa**: đây là owner của obligation, không phải session. |
| Tests | ~22 file khớp keyword (danh sách trong inventory) | Xóa case bind/detach/takeover/release; cập nhật case lifecycle/claim/tester/worktree/advisor; thêm case cho §6 và §7.3. Không xóa nguyên file nếu còn coverage không liên quan binding (vd. `test_knowledge_core_task_guard.mjs:444-531`). |

### 7.3 Bù khoảng trống kiểm tra role/scope (C2)

Sự thật: không có binding thì hook gần như không chặn — main dispatch `implementer`/`tester`/`worker` không bind vẫn qua (`knowledge-core-task-guard.mjs:1293-1322`); implementer/tester ghi được cả production lẫn test (`enforce-agent-boundaries.mjs:220-246`). Reviewer vẫn bị chặn ghi.

Yêu cầu: khi bỏ binding, host phải kiểm tra theo từng thao tác: role đúng phase, đường dẫn ghi nằm trong scope đã duyệt và đúng loại của role (production cho implementer, test cho tester). Thiếu approval hoặc ngoài scope → từ chối kèm lối ra (xin duyệt, sửa scope). Đây là kiểm tra hợp tác ở tool `edit`/`write`; lớp chặn cuối là kiểm tra delta khi tích hợp (§7.4).

### 7.4 Tích hợp delta theo snapshot (C1, C3)

1. Khi attempt có terminal, host **đóng băng snapshot**: commit delta trong branch của worktree; commit hash là định danh.
2. Kiểm tra scope/role/loại đường dẫn **trên đúng commit đó**.
3. Tích hợp **đúng commit hash đó** vào nhánh đích, với điều kiện HEAD nhánh đích vẫn là baseline đã kiểm tra (kiểu CAS). Baseline đổi → kiểm tra lại.
4. Mọi thứ ghi vào worktree sau snapshot không vào checkout chính. Sau tích hợp hoặc loại, worktree bị retire.
5. Bảo đảm chỉ cho đường tích hợp qua host; không chặn process ghi thẳng vào chỗ khác (§4).

## 8. Giai đoạn 2 (phác thảo, design riêng sau)

- Một bộ luật chung cho retry, correction, `uncorrectable_return`; sửa được slot đã `accepted` và evidence đã seal.
- Xóa S, Harness, v5/legacy, native pilot, advisor `enforce`, appendix và test tương ứng. Reader theo nhánh hiện có (`knowledge_core.py:157-160,378-383,403-409`) đi cùng.
- Bắt đầu sau khi giai đoạn 1 đã merge và chạy ổn.

## 9. Quy trình triển khai: shadow workflow

Ngoại lệ do user yêu cầu rõ ràng so với `ORCHESTRATOR.md` (bắt buộc delivery v6 có bind, CAS, release). Hook hiện tại cho phép dispatch khi không bind, nhưng đó không phải căn cứ contract; căn cứ là quyết định của user.

- Giữ trình tự phase/vai trò `wf_feature_development`: analyze → explore → plan → **user duyệt plan** → tester PRE → implementer → tester TESTING → code_reviewer.
- Giữ ranh giới ghi: implementer production, tester test, reviewer không ghi.
- Không runtime v6: không bind, không `knowledge_runtime.py`, không marker `KNOWLEDGE_CORE_BOUNDARY`.
- Trạng thái trong `.agents/plans/2026-12-19-sessionless-workflow-authority/progress.md` (phase hiện tại, approval, evidence từng bước, ghi chú ngoại lệ). Mất session → phiên mới đọc file và làm tiếp.
- Code mỗi giai đoạn làm trong worktree/branch riêng. Chỉ merge khi xong review, không còn writer; sau merge **restart OMP** để nạp guard mới. Các workflow v6 cũ trong runtime bị bỏ (D9).
- Đánh đổi: mất bảo đảm tự động (chống ghi đè state, chống dispatch trùng, digest). Gate giữ bằng kỷ luật orchestrator và file Markdown.

## 10. Kịch bản chấp nhận giai đoạn 1 (đề xuất, chưa chạy)

1. Mở workflow từ main session khác: inspect và tiếp tục được, không bind.
2. Dispatch sai role hoặc ghi ngoài scope/không đúng loại: bị từ chối kèm lối ra.
3. Submit đồng thời: một claim hợp lệ; trùng `operation_id` trả kết quả ổn định; revision cũ bị từ chối.
4. Kill OMP trước/sau commit và trước/sau launch: không `no-start` giả, không launch trùng.
5. Callback cũ đến sau attempt mới: gắn attempt gốc; attempt mới không đổi.
6. **Hai OMP instance cùng sống**: instance B không ghi đè tài nguyên attempt của instance A khi A còn sống.
7. **Shell ngắn để lại process cháu còn sống** sau khi OMP thoát: ghi lại đúng kết quả của bước quét (thấy hoặc không thấy) để đo giới hạn; không thấy thì báo "không phát hiện".
8. Process con còn sống được quét thấy: chặn ghi, hiển thị danh sách.
9. Lifecycle `unknown` khi không có binding: return bị từ chối.
10. Thiếu PRE/TESTING/review hoặc evidence hỏng: không completion.
11. Đổi phiên khi advisor còn concern: concern vẫn mở, gắn đúng dispatch gốc.
12. Không còn tool `knowledge_core_bind`, `knowledge_core_release`, `advisor_checkpoint_bind`, `workflow_session_detach`; workflow mới không ghi trường owner/session.
13. OMP crash trước native terminal: sau kiểm tra §6, `interrupted` được chấp nhận; claim cũ không còn outstanding; attempt thay thế chạy được; return cũ không được chấp nhận; delta cũ còn nguyên để xem; **sau khi attempt thay thế giao thành công, transition tiếp theo của workflow không bị chặn bởi attempt cũ**.
14. `interrupted` khi process OMP cũ còn sống: bị từ chối.
15. Ghi vào worktree **sau khi kiểm tra snapshot, trước khi tích hợp**: phần ghi đó không xuất hiện ở checkout chính.
16. HEAD nhánh đích đổi giữa kiểm tra và tích hợp: tích hợp bị từ chối, yêu cầu kiểm tra lại.
17. Delta snapshot có file ngoài scope (vd. ghi qua shell): tích hợp bị từ chối.
18. Attempt đã có terminal nhưng chưa tích hợp, OMP của nó vẫn đang chạy: tích hợp snapshot được, không đòi OMP thoát.

## 11. Rủi ro và đánh đổi

- **Được:** bỏ lớp lỗi "mất phiên thì mất quyền"; ít thao tác; advisor không chặn recovery vì gắn session.
- **Chấp nhận:** không chứng minh tuyệt đối writer cũ đã dừng (§6); case nhiều instance dựa vào user kiểm soát; shadow workflow không có guard tự động.
- **Blast radius lớn:** ~20 file Python/JS và ~22 file test chạm owner/session (§7.2). Đây là lý do tách giai đoạn.

## 12. Còn để builder/planner quyết

- Cách cụ thể biểu diễn record attempt (trường PID/start time, nơi lưu).
- Cách host lấy PID + start time của chính process OMP (Node `process.pid`, thời điểm khởi động qua công cụ sẵn có).
- Cách gom kiểm tra role/scope vào `enforce-agent-boundaries.mjs` hoặc guard core.
- Thứ tự cập nhật contract và test.
