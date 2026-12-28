# Bước 5 — S4: chỉ xét độ mới trong phạm vi đã duyệt

Theo [thiết kế §1–5](../2026-12-26-guard-simplification/design.md), mốc `f9a514d`. Đây là kế hoạch chờ duyệt, không phải quyền sửa code.

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Bind, arm, claim, TESTING, review và hoàn tất xét toàn phạm vi đã duyệt; từ khi có khai báo PRE, core tính thêm inputs ở mốc tương ứng. Thêm, mất, đổi byte hoặc mode trong tập đó làm cũ kết quả. HEAD đổi riêng, staged, untracked, dirty hoặc submodule bên ngoài không chặn. Review độc lập thiếu danh sách file chỉ cảnh báo thiếu phạm vi."},
{"id":"REQ-002","disposition":"change_required","acceptance":"PRE có tên so phạm vi của unit cộng inputs, kể cả glob và file chưa có, sau khi tích hợp chính lượt đó. Không khai inputs không còn nghĩa là cả checkout. Ghi nơi khác hay ghi rồi trả về cùng nội dung không tự mở lại. Giữ thứ tự, skip, retry và điều kiện đủ kết quả."},
{"id":"REQ-003","disposition":"change_required","acceptance":"Mọi ca được chọn cho TESTING phải chạy trên code cuối của chính chu kỳ, kể cả validator tĩnh và sau sửa. Không nhận pass cũ, PRE hoặc compile thay cho lần chạy mới. Không chạy được thì blocked, không ghi passed. Bỏ đường tái dùng kết quả cuối và cache đi kèm. Script giảm ròng so với f9a514d."},
{"id":"REQ-004","disposition":"regression_only","acceptance":"Giữ §2, đặc biệt duyệt plan, quyền ghi đúng vai trò và file, PRE trước triển khai, TESTING rồi review được chấp nhận, host giữ state, expected_revision và khoá ghi ngắn. Không đưa staged của người dùng vào commit. Giữ kiểm knowledge khi hoàn tất, N1–N3 và lịch sử ngoài S4."}
]}
```

## Phạm vi và giới hạn

- Phạm vi công việc là hợp `approval.approved_scope`, `approved_verification_scope`, `approved_remediation_scope`, `approved_remediation_verification_scope` đã đối chiếu với plan. Core đọc lại `inputs` đã khai ở từng mốc, không đòi code sau triển khai giống lúc thoát PRE. Input không cấp quyền ghi, không sinh nghĩa vụ knowledge. Giữ ghim plan, registry, tài liệu đối chiếu, bằng chứng và danh tính lượt.
- Phụ thuộc không khai ngoài phạm vi có thể đổi mà không bị phát hiện. Không suy ra scope từ báo cáo, glob của runner hay Git. Advisor xét danh sách file đã duyệt; core chịu trách nhiệm về input PRE. Review độc lập không có danh sách thì `coverage_warnings` nói rõ chưa kiểm độ mới của file nào, không chặn vì lý do này.
- Không biến so độ mới thành kiểm quyền ghi. So delta của writer từ lúc giao việc tới lúc nhận vẫn phải đủ để phát hiện vượt quyền. Đường chỉ có một checkout không phân biệt được tác giả: thay đổi đồng thời ngoài phạm vi trong chính cửa sổ ghi có thể vẫn bị từ chối vì không chứng minh được quyền. Không coi đó là bằng chứng cũ. Xem bảng trong kế hoạch thực hiện.
- Giữ việc dùng lại **file test**, compile riêng của implementer, đọc knowledge, mô phỏng offline và chọn ca theo tác động. Không đổi phiên bản, thêm cờ, di trú hồ sơ, mở workflow thật hay làm trước S2 (lineage, replay, provenance, quarantine). Không đổi điều kiện đồng bộ Git: HEAD đổi sau khi đã cấp worktree vẫn phải kiểm lại trước khi tích hợp.

## Hai quyết định cần user duyệt riêng

1. **PRE có tên (REQ-002): đề nghị chỉ xét `test_write_scope ∪ inputs` của từng unit.** Hẹp hơn chữ “scope đã duyệt” trong thiết kế §4 bước 5. Nếu U2 sửa helper dùng chung mà U1 không khai, U1 không chạy lại dù helper thuộc phạm vi công việc. Phải khai helper đọc chung. Đổi lại, hai unit ghi hai file riêng không làm cũ lẫn nhau. Không thu hẹp phép so cấp công việc.
2. **T5 (REQ-001/003): đề nghị so thêm đúng một lần khi chuẩn bị review.** Nếu snapshot lúc TESTING được nhận khác snapshot sắp review thì từ chối giao review; không tự chuyển trạng thái hay tự chạy lại TESTING. T5 chỉ so checkout đích ở hai mốc đó, không chứng nhận byte trong worktree tester hoặc thay đổi trước lúc nhận kết quả. Đây là ngoại lệ mới với §1, không phải kiểm chứng lệnh đã chạy. Nếu không duyệt, bỏ riêng T5 và ca A1-T5; chỉnh sửa giữa hai mốc này vẫn có thể lọt. Không thêm cờ hay đường chạy thứ hai.
