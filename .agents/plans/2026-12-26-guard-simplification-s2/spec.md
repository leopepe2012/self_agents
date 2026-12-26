# Bước 2 — S3: huỷ ngay, chạy lại việc chưa có kết quả

Nguồn: [thiết kế đã duyệt, §2–5](../2026-12-26-guard-simplification/design.md). Mốc `95404a8`. `s2` trong tên thư mục là số bước, không phải tình huống S2.

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Host nhận cancel có user_decision_ref hợp lệ và expected_revision hiện hành từ mọi trạng thái chưa kết thúc, kể cả BLOCKED, trước bootstrap và khi control hay lịch sử hỏng. Ghi CANCELLED một lần. Trả danh sách đường dẫn attempt mở, child chưa có terminal, publication Git dở và phần không đọc được. Không chờ, dựng fence, dọn hay phân xử Git."},
{"id":"REQ-002","disposition":"change_required","acceptance":"Chỉ khoá OS ngắn hạn bảo vệ CAS. Chủ chết thì ghi tiếp được. Không tạo, đọc, xoá hay đòi sửa file *-core-update.lock cũ."},
{"id":"REQ-003","disposition":"change_required","acceptance":"Return hợp lệ được nhận bằng một CAS, kể cả review. Không có journal chuẩn bị, indexed hold hay thao tác gỡ hold. Mất phản hồi thì tra operation đã ghi. Không có CAS thì chưa nhận."},
{"id":"REQ-004","disposition":"change_required","acceptance":"Thiếu hoặc hỏng return: claim mới cùng việc thay claim cũ, không cần terminal hay lệnh phục hồi. Bắt đầu ở checkout hiện tại. Nếu đã tích hợp thì giữ code, không có nợ vì thiếu return. Callback muộn không ghi state hay trở thành kết quả mới. Git không chứng minh đã test hay review."},
{"id":"REQ-005","disposition":"change_required","acceptance":"Xoá lệnh, schema yêu cầu, UI, chẩn đoán, reader và hướng dẫn phục hồi không còn dùng. Cập nhật hợp đồng, model, router, domain, vai, validator, test và CI cùng lát. Script ngoài test giảm."},
{"id":"REQ-006","disposition":"regression_only","acceptance":"Giữ §2: duyệt trước sửa, quyền theo vai, PRE → implementation → TESTING → review, reviewer chấp nhận mới hoàn tất, main không ghi state, CAS có khoá. Mỗi lát khởi động được host mới. Kiểm kê S1 vẫn đọc bảy state CANCELLED, không đổi file thật."}
]}
```

Huỷ không phải hoàn tất. Child cũ có thể còn ghi; người dùng tự xem `git diff`, workspace và ref được báo. Cần đọc và ghi được chính file state, nhận diện đúng workflow và đọc được quyết định của người dùng. Không lấy lỗi evidence khác làm lỗi quyết định. Không khôi phục JSON state bị cắt, không hứa chống lỗi đĩa.

Không thêm phiên bản, cờ hay đường tương thích. Không đổi `.omp/config.yml`, runtime thật, trần lượt, staging, độ mới, hoặc bỏ kiểm lịch sử ngoài phần S3 buộc đổi. Không có câu hỏi mở. [Cách làm](implementation-plan.md) · [Việc cần làm](tasks.md) · [Kiểm chứng](verification-plan.md).
