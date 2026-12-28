# Bước 4 — S6: bỏ lịch cập nhật knowledge

Nguồn: [thiết kế đã duyệt, §1–5](../2026-12-26-guard-simplification/design.md). Mốc `eb6d2d7`. Gói đã duyệt; bổ sung lựa chọn A ngày 2026-12-28. Đây là bước 4, không phải S4 (độ mới ở bước 5).

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Plan có target hoặc đổi registry chạy qua PRE, thử lại, các unit, TESTING và review mà không cần lịch hay tài liệu đã viết xong. Bỏ đặt chỗ, hoãn, hạn writer, sửa lịch, nợ và chuyển nợ knowledge, kể cả khi đọc lịch sử. Không thêm cờ hoặc đường tương thích. Script giảm ròng so với eb6d2d7."},
{"id":"REQ-002","disposition":"change_required","acceptance":"Chỉ khi hoàn tất mới đối chiếu tài liệu với file thực đổi và khai báo đã duyệt. Đủ cập nhật hoặc lý do hợp lệ thì qua phần knowledge. Thiếu thì chỉ ra capability, đường dẫn và việc còn thiếu; không ghi thành công. Không dùng độ mới của review thay cho đối chiếu hoặc ngược lại."},
{"id":"REQ-003","disposition":"change_required","acceptance":"Sau review đã nhận, thiếu knowledge chỉ mở REMEDIATION cho implementer sửa đúng doc/index thiếu (D). Nếu lần rời TESTING thường gần nhất sau đó là production_failure về REMEDIATION với báo cáo đã xác minh status: failed, cho sửa thêm code trong quyền production đã duyệt và đúng task REMEDIATION nếu có trace. blocked không cấp quyền này. Giữ quyền unit và kết quả reviewer; phải TESTING và review mới. Thiếu lại thì tính lại, không lan sang finding khác. Hoàn tất và phát lại nhất quán."},
{"id":"REQ-004","disposition":"regression_only","acceptance":"Giữ §2: duyệt plan, đúng vai trò và file, PRE trước triển khai, TESTING và reviewer chấp nhận, host sở hữu state, expected_revision và khoá ghi ngắn. Giữ thứ tự unit, bàn giao production, retry, nợ tích hợp thật, độ mới, evidence và lineage không thuộc lịch. Không sửa hồ sơ cũ."}
]}
```

**Ví dụ.** Thay `src/refund/a.py` mà quên tài liệu đã khai. PRE và test vẫn chạy. Reviewer có thể chấp nhận code. Khi kết thúc, main thấy đường dẫn tài liệu thiếu, giao implementer sửa, rồi giao tester và reviewer kiểm lại. Không được biến câu “không cần” trong chat thành ngoại lệ: planner ghi `no_knowledge_rationale` cho đúng capability và đường dẫn trong plan, user duyệt cùng phạm vi. Đổi quyết định phải duyệt lại. Giữ nguyên chế độ tắt và standalone review.

**Giới hạn:** thiếu một file đã khai không phải mở rộng phạm vi. S6 không đi qua REMEDIATION_APPROVAL hoặc sửa riêng test. Chỉ finding thật cần thêm phạm vi mới dùng đường duyệt lại hiện có. Plan phân sai vai trò phải sửa và duyệt đúng trước khi chạy.

**Đánh đổi:** phát hiện muộn, có thể tốn thêm một vòng. Từ chối đầu vào lịch cũ bằng kiểm tra hiện có, không chuyển đổi. Một số hồ sơ có thể không audit sâu được. Không đổi Git staging, không bỏ kiểm tra độ mới hay lineage. Sau đổi plan giữ unit (POST), vẫn cấm sửa code của unit giữ lại, kể cả theo A. Không có câu hỏi thiết kế chặn.

[Cách làm](implementation-plan.md) · [Công việc](tasks.md) · [Kiểm chứng](verification-plan.md).
