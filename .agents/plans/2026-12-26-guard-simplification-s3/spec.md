# Bước 3 — S5: vượt trần thì báo, không chặn

Nguồn: [thiết kế đã duyệt, §1–5](../2026-12-26-guard-simplification/design.md), mốc `fc9500a`. `s3` là số bước. Ngày 2026-12-27 user duyệt gói này và bổ sung trần thứ ba `testing.max_cycles` vào S5.

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Với cùng việc, lượt hợp lệ vượt slot_attempts vẫn được arm, claim, thay thế, nhận kết quả và kiểm lịch sử. Cảnh báo nêu số lượt và trần; đúng trần hoặc thấp hơn thì không báo. Không cần xin thêm lượt."},
{"id":"REQ-002","disposition":"change_required","acceptance":"Vòng review tiếp theo vượt max_review_cycles vẫn được chuẩn bị, arm, claim và chốt theo kết quả thật, có cảnh báo. Đúng trần hoặc thấp hơn thì không báo. Hai trần có thể cùng bị vượt. Không tự tăng vòng hay chấp nhận review."},
{"id":"REQ-003","disposition":"change_required","acceptance":"Xoá grant-attempt từ đề xuất đến ghi và đọc lại, phép cộng lượt, mã hết lượt, hướng dẫn, fixture và test riêng. Không thay bằng cờ, lệnh, điều kiện dừng hay đường tương thích. Script ngoài test giảm ròng so với fc9500a."},
{"id":"REQ-004","disposition":"regression_only","acceptance":"Giữ §2, định danh và thứ tự lượt, veto thật, quyền xử lý nợ và các lối BLOCKED có chứng cứ độc lập. Giữ expected_revision và khoá ghi. Host mới chạy được, kiểm kê được bảy CANCELLED, không sửa hồ sơ cũ."},
{"id":"REQ-005","disposition":"change_required","acceptance":"Mỗi lần vào TESTING hợp lệ tăng testing.cycle đúng một, kể cả vượt testing.max_cycles. Chỉ lần tăng vượt trần mới có cảnh báo trong kết quả transition-publish. Resume từ BLOCKED không tăng, không báo lại. Replay trả cùng kết quả và revision, không ghi thêm. Ordinary update không được sửa cycle hay max_cycles."}
]}
```

## Kết quả người dùng thấy

Dùng `result.warnings` của thao tác thành công (`arm`, `review-arm`, `claim` kể cả claim thay thế, `finalize-return`, `transition-publish`); `inspect` trả `warnings` ở cấp ngoài cho boundary đang giữ, kể cả chưa claim. Mảng chuỗi theo thứ tự dưới đây, chỉ chứa mục vượt trần; **bỏ hẳn trường** nếu không có mục nào.

- `Attempt 6 exceeds slot_attempts=5.` — số `attempt` của việc này, không phải tổng lượt workflow.
- `Review cycle 4 exceeds max_review_cycles=3.` — chỉ cho reviewer, lấy `boundary.cycle + 1` kể cả khi thử lại vòng chưa có kết quả.
- `Testing cycle 4 exceeds testing.max_cycles=3.` — chỉ ở `transition-publish` mở vòng TESTING mới, lấy số sau tăng. Không lặp trên `inspect`: đây là cảnh báo của lần chuyển, không phải của boundary; main thấy ngay và có thể đọc lại qua `operation`.

Thay số bằng giá trị thực. Main báo nguyên văn cho user khi thấy cảnh báo của lượt mới, kèm việc đang làm, rồi tiếp tục; không đợi trả lời, không báo lặp khi đọc lại cùng lượt. Lấy lại phản hồi qua `operation`. Cảnh báo không chứng minh đã chạy, không phải lỗi, quyền dispatch hay bằng chứng review. User chấp nhận rủi ro tốn lượt.

**Ranh giới:** Không bỏ test, tăng cấu hình, đổi staging, độ mới, lineage, ngân sách thiết kế test hay retry ghi state. Không có câu hỏi chặn.

[Cách làm](implementation-plan.md) · [Công việc](tasks.md) · [Kiểm chứng](verification-plan.md).
