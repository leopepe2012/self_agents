# Thiết kế: Nới và bỏ guard để đơn giản hoá cơ chế workflow/knowledge

Trạng thái: user đã duyệt (2026-12-26).

## 1. Mục tiêu và lý do

User (2026-12-26): "Mục tiêu mà tôi muốn hướng đến là nới và bỏ các guard để đơn giản hóa cơ chế". Workflow hiện nặng và có thể bị chặn bất cứ lúc nào.

- **Mục tiêu:** xoá guard cùng phần máy móc nuôi nó. Chấp nhận một số sự cố không còn được máy bắt (§3).
- **Không phải mục tiêu:** làm guard thông minh hơn, thêm chẩn đoán, thêm phiên bản workflow mới, viết lại lõi.
- **Coi là thất bại nếu:** số dòng script sau một bước tăng lên; một guard bị xoá được thay bằng guard khác; phải giữ song song đường code cũ và mới.

## 2. Giữ nguyên

- User duyệt plan trước khi sửa code.
- Workflow chỉ hoàn tất khi reviewer đã chấp nhận, như hiện nay.
- Phân vai ghi: implementer ghi production, tester ghi test, reviewer không ghi.
- Trình tự PRE → implementation → TESTING → review.
- Agent chính không ghi trực tiếp vào runtime state.
- Kiểm tra `expected_revision` khi submit và khoá ghi state ngắn hạn (chống mất cập nhật).

## 3. Quyết định của user cho sáu tình huống

Tất cả chọn "nới" (form Ask, 2026-12-26).

| # | Tình huống | Sau khi nới | Rủi ro user chấp nhận |
|---|---|---|---|
| S1 | Nhiều writer cùng lúc | Một quy tắc: mỗi checkout một workflow đang chạy. Bỏ kiểm kê chéo worktree. | Hai worktree sửa cùng file thì chỉ lộ ra khi merge. |
| S2 | Bằng chứng đổi sau khi duyệt | Chỉ ghim plan đã duyệt và báo cáo test cuối. Bỏ kiểm lại lịch sử và lineage. | Bằng chứng trung gian bị sửa sẽ không bị phát hiện. |
| S3 | Agent con chết giữa chừng | Huỷ luôn thành công. Workflow hỏng thì huỷ và chạy lại; user tự xem `git diff`. | Agent con chưa dừng hẳn có thể còn ghi sau khi huỷ. |
| S4 | Kết quả test/review cũ | Chỉ so các file trong scope đã duyệt. | Phụ thuộc ngoài scope đổi thì không bị phát hiện. |
| S5 | Chạy lặp vô hạn | Tới trần thì cảnh báo, không chặn. | Tốn lượt nếu không ai để ý cảnh báo. |
| S6 | Knowledge bị hoãn rồi quên | Bỏ lịch staging. Kiểm một lần ở bước hoàn tất. | Phát hiện muộn, ở cuối workflow. |

## 4. Cách làm

Các cách đã cân nhắc:

- **A. Cắt tại chỗ, từng cụm (user chọn).** Sáu bước nhỏ, mỗi bước kiểm được và lùi được.
- **B. Phiên bản v7 song song.** Loại: có hai đường code trong lúc chuyển tiếp, và không có workflow sống nào cần bảo vệ.
- **C. Cắt một lần.** Loại: quá lớn để review.

### Thứ tự: S1 → S3 → S5 → S6 → S4 → S2

Khác thứ tự tôi nêu trong hội thoại (S3 trước). Lý do: việc này chạy bằng shadow workflow nên không cần lối huỷ. Thứ cần gỡ trước là đường nhận writer. Mỗi lần dispatch và mỗi lần ghi, `knowledge-scope-guard.mjs` chạy `knowledge_runtime.py --inventory`; lệnh này import gần hết các module sắp bị cắt và kiểm sâu cả bảy bản ghi đã huỷ (`knowledge_runtime.py:150-180,337-347`). Làm S1 trước, và tách lệnh kiểm kê khỏi các module đó, thì các bước sau khó tự chặn mình hơn nhiều.

Thứ tự này không cắt rời hoàn toàn được các cụm. Bước 2 phải sửa trước vài chỗ trong lineage và transition đang đọc finalization (`knowledge_result_lineage.py:91-106`, `knowledge_core.py:315-317`, `knowledge_transition.py:676-682`). Bước 4 phải sửa trước vài chỗ trong provenance (`knowledge_provenance.py:242,287`).

### Từng bước

**Bước 1 — S1, đường nhận writer.**
- Kiểm kê chỉ đọc các file state trong checkout hiện tại và xét `current_state` đã kết thúc hay chưa. Không kiểm sâu, không đọc worktree khác. Lệnh này không import module nào sẽ bị sửa ở các bước sau; hiện `knowledge_runtime.py:16-23` import sẵn bootstrap và projection.
- Có workflow đang chạy: writer ngoài workflow bị từ chối, trừ planner ghi trong `.agents/plans/`. Không kiểm slot hay package của planner nữa.
- File state không đọc được: với writer ngoài workflow thì chỉ cảnh báo kèm tên file, không chặn. Riêng việc mở workflow mới thì bị từ chối, vì file đó có thể là workflow đang chạy; thông báo nêu tên file và cách gỡ (user chuyển file ra khỏi thư mục runtime). Test: file state của workflow đang chạy bị hỏng → không mở được workflow mới; khôi phục file → vẫn chỉ có một workflow; chuyển file đi → mở được.
- Mở workflow thứ hai trong cùng checkout: bị từ chối. Đây là cách thực thi quy tắc S1. Cần một khoá tạo workflow chung cho cả checkout, vì khoá hiện tại theo ID ngẫu nhiên của từng workflow (`knowledge_operations.py:2944-2952`).
- Bỏ kiểm tra trùng tài nguyên chéo worktree (`knowledge_operations.py:1096-1148`).
- Bảy bản ghi CANCELLED để nguyên tại chỗ; bản kiểm kê mới đọc được chúng.

**Bước 2 — S3, recovery và huỷ.**
- `cancel` thành công từ mọi trạng thái chưa kết thúc, chỉ cần user đồng ý. Kết quả liệt kê: đường dẫn attempt đang mở, agent con chưa có tín hiệu kết thúc, publication Git dở dang. Không giữ fence sau khi huỷ.
- Khoá ghi state do tiến trình đã chết để lại thì tự gỡ.
- Xoá indexed hold, finalization hai pha, và các thao tác recovery: `no-start`, `interrupted`, `recover-*`, `release-fence`, orphan arm.
- Return hợp lệ được nhận trong một lần ghi state. Return thiếu hoặc hỏng thì chạy lại agent con; claim cũ bị thay thế.
- Nếu code của agent con đã được tích hợp vào Git trước khi return hỏng: giữ nguyên code, lần chạy lại bắt đầu từ code đó. Không tự hoàn tác.

**Bước 3 — S5, trần lượt.** Vượt trần chỉ thêm cảnh báo vào kết quả. Áp cho cả hai trần: số lượt mỗi việc và số vòng review (`knowledge_core.py:1138-1139,1178-1180`). Xoá thao tác `grant-attempt`.

**Bước 4 — S6, staging.** Xoá `knowledge_staging_schedule.py` và các trường lịch trong plan. Ở bước hoàn tất, kiểm một lần rằng tài liệu knowledge ứng với file đã đổi đã được cập nhật, hoặc được khai rõ là không cần. Dùng lại phép đối chiếu sẵn có, nhưng tách nó khỏi phần kiểm độ mới của review đang đi kèm (`check_knowledge_targets.py:2361-2378`). Nếu thiếu: workflow quay về bước sửa lỗi (REMEDIATION), rồi TESTING và review lại.

**Bước 5 — S4, độ mới.** Mọi phép so baseline, fingerprint PRE và snapshot review chỉ tính các đường dẫn trong scope đã duyệt, cộng `inputs` mà unit khai. File staged hoặc submodule ngoài scope không chặn. TESTING cuối luôn chạy trên code cuối cùng, không tái dùng.

**Bước 6 — S2, bằng chứng.** Giữ hash của bốn file plan đã duyệt và báo cáo test cuối. Xoá phát lại lịch sử chuyển trạng thái, lineage, provenance và cách ly bằng chứng. User quyết định ngày 2026-12-30 cho cả bốn workflow: đổi logic, yêu cầu, phạm vi, kết quả mong đợi, contract hoặc quyền ghi phải duyệt lại. Nếu chỉ sửa lỗi runtime trong giới hạn `plan_revision_ready`, orchestrator ghi lý do, tự cho đi tiếp và báo từng lần ở báo cáo cuối. Không chắc hoặc ngoài tuyến thì hỏi user. Cùng ngày, user yêu cầu lỗi test sửa được thì không dừng: thiếu kế hoạch thực thi hoặc thiếu ca dưới mục đã duyệt thì tự bổ sung và test lại; lỗi môi trường, chưa rõ nguyên nhân hoặc nhiều lỗi không chung tuyến thì tự thử lại để xác định nguyên nhân; chỉ chờ khi không thể khắc phục hoặc cần quyết định của user. Khi test trượt, tester xác định đúng chỗ lỗi trước khi giao sửa; trong lúc sửa chỉ chạy lại ca lỗi; khi xanh thì chạy các ca bắt buộc một lần trên code cuối rồi mới review. User duyệt cùng ngày: orchestrator tự sửa nợ tích hợp trong quyền còn hiệu lực của cùng việc, vai trò, pha và đường dẫn receipt, ghi lý do và báo ở cuối; lượt TESTING hợp lệ chỉ còn lỗi production tất toán phần test đã tích hợp, không thay cho test đạt.

Mỗi bước xoá luôn phần liên quan trong contract, state-model, schema, validator, CI và test. Test chỉ ghim hành vi đã bỏ thì xoá, không viết lại. Test mới chỉ viết cho hành vi mới (ví dụ: huỷ được ở mọi trạng thái).

## 5. Quy trình: shadow workflow

Theo quy ước đã dùng ở `.agents/plans/2026-12-19-sessionless-workflow-authority/design.md` §9. Đây là ngoại lệ do user yêu cầu so với router, vốn đòi `WORKFLOW` cho thay đổi script/schema.

- Không `create_workflow`, không runtime v6. Trạng thái, phê duyệt và bằng chứng ghi trong `progress.md` cùng thư mục này; mất phiên thì phiên mới đọc file đó làm tiếp.
- Mỗi bước: plan → user duyệt → PRE → implementer → TESTING → code_reviewer → commit. Mỗi bước là một plan riêng.
- Vai trò ghi giữ như §2. Writer được dispatch bằng dòng `TARGETS:`.
- Code làm trong một git worktree và branch riêng, dùng chung cho cả sáu bước. OMP phải được mở từ worktree đó, vì `TARGETS:` chỉ nhận đường dẫn trong checkout của phiên. Main giữ bộ guard cũ, còn chạy được, cho tới khi merge.
- Guard JavaScript nạp lúc mở OMP: sau bước nào sửa file `.mjs` thì khởi động lại OMP trong worktree.
- Script Python được đọc trực tiếp mỗi lần ghi, và phiên OMP mới cần khởi động được `--host-server` (import `knowledge_operations` cùng phần lõi). Vì vậy ở **mọi** bước, sau mỗi lần sửa các module phải còn import được.
- Trước khi Bước 1 xong, workflow chạy ở checkout chính vẫn chặn writer trong worktree này. Trong lúc làm Bước 1, không mở workflow thật ở checkout chính.

### Dọn test cũ (user yêu cầu, 2026-12-26)

Nới guard làm nhiều test cũ lỗi thời. Mỗi plan phải có bảng phân loại mọi test bị ảnh hưởng:

- **Xoá:** test chỉ ghim hành vi đã bỏ. Không viết lại thành test ngược.
- **Sửa:** test vẫn bảo vệ một mục ở §2 nhưng đang so với kết quả hoặc dữ liệu mẫu cũ.
- **Giữ:** không đổi.

Tester làm phần dọn, kèm các fixture, helper, file dữ liệu mẫu và mục CI không còn ai dùng. Test hỏng mà không có trong bảng thì dừng lại phân loại trước: hỏng một mục ở §2 là lỗi code; lỗi thời thì thêm vào bảng. Không xoá lặng lẽ.

### Điều kiện xong mỗi bước

1. Test liên quan và các validator trong `agent-contracts.yml` đạt.
2. Lệnh kiểm kê (`knowledge_inventory.py --inventory` kể từ Bước 1) trả `complete: true`, `unsettled: false` trên worktree, và cả trên bản sao bảy bản ghi CANCELLED của checkout chính.
3. Một phiên OMP mới mở được trong worktree, host sẵn sàng.
4. Số dòng script (không tính test) giảm so với trước bước.
5. Reviewer độc lập xác nhận các mục ở §2 còn nguyên.

Lùi lại: revert commit của bước đó.

## 6. Việc để người lập plan quyết

- Ranh giới xoá chính xác trong từng module, và module nào biến mất hẳn.
- Bước 1 có tạm giữ tên trường cũ của `--inventory` hay đổi luôn mọi nơi gọi. Ưu tiên đổi luôn.
- Lệnh chọn test cho từng bước.
