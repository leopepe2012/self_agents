# S1 — Một workflow đang chạy trong mỗi checkout

Nguồn: [thiết kế đã duyệt, §2–5](../2026-12-26-guard-simplification/design.md). Chỉ làm bước 1. Mục tiêu là bỏ việc xét lịch sử và tranh chấp giữa các checkout khi nhận người ghi.

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Chỉ đọc file state ngay trong runtime của checkout được chỉ định. Chỉ COMPLETED, DEFERRED và CANCELLED là đã kết thúc. Không gọi Git, đọc bằng chứng, kiểm sâu hay nạp lõi. Bỏ --audit."},
{"id":"REQ-002","disposition":"change_required","acceptance":"Khi có state chưa kết thúc, từ chối cả lô nếu có writer ngoài workflow không phải planner. Planner được ghi đúng TARGETS dưới .agents/plans/ ở mọi pha, kể cả nhiều thư mục. Xét lại khi ghi. File không đọc được chỉ gây cảnh báo nêu tên; không làm mất hiệu lực của state khác đọc được."},
{"id":"REQ-003","disposition":"change_required","acceptance":"Từ chối tạo nếu có workflow đang chạy hoặc file state không đọc được. Lỗi sau nêu tên file và hướng dẫn chuyển ra ngoài runtime. Khôi phục file đang chạy không cho tạo thêm; chuyển nó đi thì tạo được. Hai tiến trình tạo đồng thời chỉ thành công một lần. Tiến trình chết không giữ khoá tạo."},
{"id":"REQ-004","disposition":"change_required","acceptance":"Không còn khoá tài nguyên dùng chung giữa worktree hay xét attempt, fence, publication của workflow khác khi claim hoặc ghi Git. Workflow ở checkout khác không chặn writer tại đây."},
{"id":"REQ-005","disposition":"change_required","acceptance":"Router, hợp đồng, tài liệu domain và CI dùng cùng quy tắc. Dọn test theo bảng quyết định, không để tham chiếu cũ, helper mồ côi hay selector rỗng. Báo riêng dòng test bỏ/thêm. Số dòng script ngoài test giảm."},
{"id":"REQ-006","disposition":"regression_only","acceptance":"Bảy file CANCELLED giữ nguyên, đều được tính là đã kết thúc. Host khởi động được sau từng lần sửa. Giữ quyền theo vai, TARGETS, bảo vệ runtime, expected_revision, khoá ghi state và duyệt trước khi hoàn tất."}
]}
```

`BLOCKED`, chờ duyệt và tạm nghỉ vẫn là đang chạy. Không sửa state, schema, quy trình huỷ, bằng chứng hay giới hạn lượt. Không sửa `.omp/config.yml`. Không di chuyển file thật để thử. Người dùng chấp nhận xung đột chỉ lộ khi merge và khả năng ghi cạnh một workflow bị mất state. Chuyển file không dừng tiến trình cũ.

Không còn câu hỏi mở. [Cách làm](implementation-plan.md) · [Việc cần làm](tasks.md) · [Kiểm chứng](verification-plan.md).
