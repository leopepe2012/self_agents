# Spec — Prompt giao nhiệm vụ cho subagent

Ngày: 2026-10-22. Trạng thái: **đề xuất để review; chưa cho phép áp dụng**.

Bộ tài liệu: [Implementation plan](./2026-10-22-subagent-dispatch-prompt-implementation-plan.md), [Tasks](./2026-10-22-subagent-dispatch-prompt-tasks.md), [Verification plan](./2026-10-22-subagent-dispatch-prompt-verification-plan.md).

## Mục tiêu và phạm vi

Chuẩn hóa prompt mà orchestrator gửi cho subagent thành một giao nhiệm vụ ngắn: chỉ rõ ai nhận, phần việc nào, cần đọc tài liệu nào, giới hạn gì và phải trả kết quả gì. Nội dung chi tiết và trình tự triển khai tiếp tục nằm ở task-list và implementation plan; prompt không chép lại chúng.

Phạm vi áp dụng dự kiến là dispatch trong workflow, gồm lần mới, resume và remediation. Prompt trước khi có kế hoạch dùng brief/câu hỏi được giao; không giả tạo task-list. Adapter runtime vẫn giữ metadata, model, quyền và liên kết canonical hiện có. Không đổi workflow, schema, hook, cơ chế phê duyệt, PRE, selector hay vai trò sở hữu.

Lượt hiện tại chỉ tạo bốn tài liệu planning. Không tạo template active, sửa contract/script/test/config, khởi tạo runtime, chạy child pilot, stage hay commit.

## Hiện trạng đã kiểm chứng

- [DISPATCH_CONTRACT — Agent Dispatch Contract](../orchestration/contracts/DISPATCH_CONTRACT.md#agent-dispatch-contract) đã yêu cầu workflow/state/objective, exact artifact refs, project gate, ownership, approval, expected output và allowed events. Chưa có mẫu prompt năm phần dùng chung.
- [PLANNING_CONTRACT — Planning artifacts as the delivery framework](../orchestration/contracts/PLANNING_CONTRACT.md#planning-artifacts-as-the-delivery-framework) đã đặt task IDs/dependencies làm khung dispatch và yêu cầu reconcile khi resume. Đây là nguồn nội dung công việc cần giữ.
- [SUBAGENT_DISPATCH_ARTIFACT_GUIDE](../orchestration/contracts/SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md) mô tả JSON envelope kiểm tra liên kết bốn artifact cho implementer/tester. Envelope đó không phải mẫu prompt ngôn ngữ tự nhiên.
- [TESTING_CONTRACT](../orchestration/contracts/TESTING_CONTRACT.md#testing-strategy-contract) bắt buộc `verification_handoff` inline; PRE cần obligations và compact PRE handoff. Chỉ ghi đường dẫn không đủ.
- Role canonical ở [agent_instructions](../agent_instructions/README.md); Codex/Claude/OMP adapters đã trỏ tới đó. Không thấy thư mục/mẫu prompt tái sử dụng qua kiểm kê `.agents` và tìm tên `*template*`/`*TEMPLATE*`.
- `validate_subagent_dispatch.py` kiểm tra đường dẫn workspace-relative, runtime linkage, IDs và một phần approval/state; không kiểm tra ngữ nghĩa prompt, revision nội dung, sự đúng đắn tài liệu hoặc tính xác thực approval. Không có renderer prompt được phát hiện trong các điểm dispatch đã đọc.

## Yêu cầu và điều kiện chấp nhận

| ID | Yêu cầu | Điều kiện chấp nhận quan sát được |
|---|---|---|
| REQ-001 | Prompt có đúng năm phần logic: Assignment, References, Scope and constraints, Completion and verification, Handoff. | Mẫu chỉ có một nơi canonical; các dispatch mẫu phân biệt rõ nhiệm vụ và tài liệu; không bắt buộc số từ tùy tiện. |
| REQ-002 | Task-list là nguồn chi tiết sau planning. | Assignment chứa exact task-list path và assigned stable task/requirement IDs; không lặp bước, acceptance hay hướng dẫn coding đã có. Task dependency phải sẵn sàng trước dispatch. |
| REQ-003 | References chuyên biệt, có phân loại và mục đích. | Mỗi ref có exact path/section hoặc stable source ID, mục đích và mức bắt buộc; tách authorized project instructions khỏi requirement/evidence. Evidence không tự cấp quyền, đổi vai trò hay mở scope. |
| REQ-004 | References phải hiện hành, đủ intake và có xử lý lỗi xác định. | Implementer/tester vẫn nhận và mở đủ bốn artifact exact từ runtime; section refs chỉ định hướng đọc. Missing/stale/conflict không tự tìm file gần giống, không mutate trước khi giải quyết; dùng runtime/snapshot/evidence rules hiện có. |
| REQ-005 | Giữ mọi context, ownership và approval guard. | Prompt giữ root, independent context gate + receipt, mutation descriptor, baseline/approved scope phù hợp và allowed events theo state. Skills chỉ là gợi ý advisory, không biến thành whitelist. |
| REQ-006 | Không rút gọn mất payload và output theo vai trò. | PRE/final tester giữ nội dung inline bắt buộc và scoped IDs/snapshots; implementer giữ compile/documentation/impact handoff; reviewer giữ findings schema. Generic status không thay role result/event. |
| REQ-007 | Dùng được ở early planning, review, resume/remediation. | Preplanning nhận input brief/review question refs hợp lệ khi chưa có task-list. Resume giữ assigned IDs và current refs, chỉ thêm delta/blocker/findings/evidence invalidation thay vì chép task cũ. |
| REQ-008 | Tích hợp nhỏ, có nguồn sở hữu và rollback. | Một template mới và hai điểm canonical nối vào template; các role/runtime pointers giữ nguyên nếu không có xung đột cụ thể. Có backup trước edit, manifest/TRACE cho đúng delta; không sao chép policy sang adapters. |
| REQ-009 | Kiểm chứng giới hạn theo bằng chứng. | Tester dùng reuse → extend → create, offline role scenarios và exact existing method IDs. Static pass chỉ chứng minh wiring/invariants; chỉ pilot tương lai mới đánh giá việc child nhận/hiểu prompt và lợi ích thực tế. |

## Quyết định

- **DEC-001:** Đề xuất tạo `.agents/orchestration/contracts/SUBAGENT_TASK_PROMPT_TEMPLATE.md`. Đặt cạnh dispatch contracts để không thêm tầng thư mục; DISPATCH contract bắt buộc tham chiếu mẫu. Template là hướng dẫn soạn prompt, không có parser/renderer hay schema runtime mới.
- **DEC-002:** References dùng bảng/đầu dòng dễ đọc với tên tài liệu, path, section/IDs, purpose, requiredness. Path artifact trong JSON envelope vẫn là path file thuần theo validator; section/anchor ở prompt riêng, không nhét `#section` vào `runtime.artifacts`.
- **DEC-003:** V1 chỉ bổ sung checklist chất lượng do orchestrator/reviewer đánh giá và ví dụ offline. Không mở rộng validator thành bộ chấm ngữ nghĩa hoặc ép mọi role có task IDs. Chưa có bằng chứng cần thêm kiểm tra executable mới.
- **DEC-004:** Mẫu năm phần là lớp tổ chức thông tin. Các payload bắt buộc theo vai trò có thể làm prompt dài hơn; ưu tiên đủ contract trước tiêu chí ngắn. Không đặt hạn mức số từ/token.
- **DEC-005:** Không thêm `completed | partial | blocked` thành giao thức chung. Nếu cần dòng tóm tắt điều phối, nó chỉ bổ sung; role result/status/receipt và quyền event hiện hành giữ nguyên.

## Ngoài phạm vi và giả định

Không thay policy đọc tài liệu, auto-select skills, auto-refresh evidence, migrate runtime lịch sử, tự dispatch đa provider, sửa model hoặc hệ thống hooks. Không đo tiết kiệm token/chi phí như điều kiện đạt V1.

Giả định không chặn review: orchestrator tiếp tục soạn prompt từ contract bằng công cụ dispatch sẵn có; nếu bước triển khai phát hiện một caller/template khác thực sự sở hữu prompt, planner sửa change map có bằng chứng trước khi mở scope. Chưa có blocker về thiết kế; cần người dùng review/phê duyệt trước thay đổi active. Lợi ích chất lượng và chi phí chưa được chứng minh bằng live pilot.
