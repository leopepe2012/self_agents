# Spec — Tài liệu và comment ngắn, đủ nghĩa

Ngày: 2026-10-23. Trạng thái: **proposed — chờ user review/phê duyệt**. Chỉ tạo planning; chưa khởi tạo runtime instance hoặc cho phép implementation. Workflow dự kiến: `wf_feature_development`.

Mục tiêu là đổi cách agent quyết định **cần viết gì**, để người đọc hiểu contract, intent và ràng buộc với ít nội dung dư. Quy tắc cú pháp/tag/checker theo stack được phát hiện trong từng project.

## Yêu cầu và acceptance

| ID | Điều kiện chấp nhận V1 |
|---|---|
| REQ-001 | Một policy canonical, stack-neutral: giữ contract/intent/invariant/constraint/trade-off cần thiết; bỏ diễn giải lại syntax, boilerplate và rationale không có bằng chứng. Brevity không làm mất security, data safety, compatibility hoặc hướng dẫn vận hành cần thiết; giải thích dài được giữ khi cần. |
| REQ-002 | Implementer và reviewer bắt buộc dùng cùng policy. Reviewer chấp nhận thiếu comment ở code tự rõ; chỉ yêu cầu sửa nội dung thiếu/thừa/sai khi có rule hoặc tác hại cụ thể. Không biến sở thích độ dài thành blocker. |
| REQ-003 | Skill `concise-documentation` hỗ trợ decision tree và ví dụ đúng/sai ngắn ở Python, Java, TypeScript; metadata đủ để tìm khi viết/rút gọn/review tài liệu và comment. Skill hỗ trợ không thay thế hoặc làm yếu policy bắt buộc. |
| REQ-004 | Agent đọc project/directory instructions, skill metadata, config/build/checker hiện có và ví dụ lân cận liên quan để xác định syntax/tag/tool. Giữ required tags; không áp quy tắc Java/Go lên mọi stack. Xung đột authority được xử lý theo gate; mâu thuẫn bắt buộc chưa giải được phải nêu gap, không tự bỏ rule. Tool thiếu phải báo chưa kiểm tra, không tự cài hoặc claim pass. |
| REQ-005 | Khi đổi behavior, cập nhật/xóa nội dung cũ trong cùng scope; mỗi thông tin có một vị trí authoritative, nơi khác dẫn chiếu. Dùng nguyên `documentation_updates`, `comment_coverage` và bốn trạng thái hiện có; `not_required` phải giải thích cụ thể, `covered_by_existing_context` phải chỉ nguồn còn đúng. |
| REQ-006 | Verification phân biệt static wiring, đánh giá rubric và output agent thực tế. Pilot bắt buộc trên một runtime sẵn có với ba packet cố định trong verification plan phải đạt toàn bộ outcome; thiếu pilot là behavioral acceptance chưa xác minh. Không claim tính quyết định của LLM, tiết kiệm token hoặc cải thiện mọi runtime từ kiểm tra tĩnh. |

## Phạm vi đã chốt

Policy mới: `.agents/agent_instructions/policies/CONCISE_DOCUMENTATION.md`; skill mới: `.agents/skills/self/concise-documentation/SKILL.md`. Không di chuyển cấu trúc đang có. Chỉ thay nội dung policy risk-based trùng trong implementer/reviewer bằng ref bắt buộc và giữ nghĩa/handoff hiện hành; consumers cần thiết được liệt kê trong implementation plan.

V1 không thêm schema/handoff fields, workflow state, dependency, universal regex/parser, hard word/line cap, hook, generator hoặc rule riêng cho stack. Không sửa `base-convention` hay các skill ngôn ngữ. Length heuristic/stack guard chỉ là follow-up nếu pilot cho thấy lỗi lặp lại; không thuộc acceptance V1.

## Căn cứ hiện tại

- `implementer.md` mục “Documentation and comments” và `code_reviewer.md` mục “Documentation and comment review policy” đã có risk-based policy; vấn đề cần làm rõ là concision, fidelity và cách áp convention, không tạo blanket comment requirement mới.
- `RUNTIME_CONTRACT.md` dẫn policy qua implementer; `DISPATCH_CONTRACT.md` yêu cầu documentation coverage. `dispatch_assurance.py` kiểm tra hai trường là list, chưa kiểm tra chất lượng nội dung.
- `validate_agent_contracts.py:canonical_roles()` glob Markdown ở instruction root; đặt policy trong `policies/` tránh role giả. Adapter Codex/Claude/OMP hiện dẫn canonical role.
- `skill-map.md` bị ignore, chỉ là snapshot advisory; `build_skill_map.py` không tồn tại và hooks hiện không gọi generator. Discovery dùng `.agents/skills/**/SKILL.md` theo `.codex/AGENTS.md`; không phục hồi generator.

Không có blocking question sau phạm vi trên. Runtime/model pilot được ghi tại execution; nó không thay đổi expected outcomes. Xem [Implementation plan](./2026-10-23-concise-documentation-implementation-plan.md), [Tasks](./2026-10-23-concise-documentation-tasks.md), [Verification plan](./2026-10-23-concise-documentation-verification-plan.md).
