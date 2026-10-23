# Implementation plan — Concise documentation

Trạng thái: **proposed — chờ review**. Nguồn scope/acceptance: [Spec](./2026-10-23-concise-documentation-spec.md). Không có implementation approval trong package này.

## Quyết định

**DEC-001 — Một policy bắt buộc, một skill hỗ trợ.** Policy ở `policies/CONCISE_DOCUMENTATION.md` sở hữu tiêu chí viết và bảo toàn nghĩa. Implementer/reviewer đọc policy qua ref bắt buộc; skill chỉ bổ sung cách áp dụng/ví dụ, dẫn policy thay vì chép lại. Không tạo role mới ở instruction root.

**DEC-002 — Khám phá stack trong project.** Thứ tự authority theo gate/SOURCE_TRUST: explicit project/directory rules → standards/skills/config phù hợp → pattern lân cận làm evidence, không biến pattern thành MUST. Đọc đủ syntax/tag/tool của phần thay đổi; không audit toàn repo. Khi thiếu rationale, chỉ viết contract/fact đã biết hoặc nêu gap ảnh hưởng correctness; không sáng tác “why”.

## Change map

Mọi path tương đối với repository root. Các path create là đề xuất mới; các path modify/inspect đã kiểm tra tồn tại.

| ID / action | Target và phần liên quan | Kết quả cần đạt | REQ |
|---|---|---|---|
| CHG-001 create | `.agents/agent_instructions/policies/CONCISE_DOCUMENTATION.md` | Policy ngắn sở hữu tiêu chí cần/không cần viết, fidelity, cập nhật stale, authoritative location, áp local rule và xử lý unknown/conflict. Giữ toàn bộ risk triggers hiện có, không giảm nghĩa để ngắn. | REQ-001, REQ-004, REQ-005 |
| CHG-002 modify | `.agents/agent_instructions/implementer.md` — Documentation and comments; `.agents/agent_instructions/code_reviewer.md` — Documentation and comment review policy | Ref bắt buộc tới CHG-001; gỡ policy prose trùng sau khi đối chiếu nghĩa; giữ handoff fields/statuses và trách nhiệm từng role. Reviewer phân biệt required context với preference. | REQ-001, REQ-002, REQ-005 |
| CHG-003 modify / inspect | `.agents/agent_instructions/review_playbooks/conventions.md` — Sources of convention / What to review; `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` — documentation scope; `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` — documentation dispatch bullet | Nối ref canonical ngắn ở convention review và dispatch. Runtime hiện dẫn qua implementer: giữ transitive ref nếu không gây hiểu nhầm; chỉ sửa đường dẫn/câu chỉ policy khi cần. Không nhân bản nội dung, đổi guards hoặc schema. | REQ-002, REQ-004, REQ-005 |
| CHG-004 create | `.agents/skills/self/concise-documentation/SKILL.md` | Frontmatter `name`/`description` stack-neutral, trigger viết/rút gọn/review docs/comment. Một entrypoint có decision tree và vài cặp ví dụ ngắn Python/Java/TypeScript; chỉ ra cách tìm convention/tool cục bộ. Không scripts/assets/UI metadata không có nhu cầu. | REQ-003, REQ-004 |
| CHG-005 inspect | `.codex/agents/{implementer,code_reviewer}.toml`, `.claude/agents/{implementer,code_reviewer}.md`, `.omp/agents/{implementer,code_reviewer}.md`; `.agents/scripts/validate_agent_contracts.py:canonical_roles`; `.agents/scripts/dispatch_assurance.py` implementer result branch; `.agents/skills/skill-map.md`, `.codex/hooks.json`, `.claude/settings.json` | Xác nhận canonical refs/discovery và handoff tương thích. Adapter/validator/map/hooks không cần edit: role không thêm, fields không đổi; map ignored/generator vắng. Nếu delta thật làm giả định này sai, trả evidence cho planner thay vì mở rộng scope. | REQ-002, REQ-003, REQ-005 |

Skill decision tree cần đủ để lựa chọn: local requirement bắt buộc → gap về contract/intent/risk → context hiện tại đã đủ chưa → đặt đúng một nơi → rút phần chỉ kể lại code → kiểm tra freshness/tag/tool. Ví dụ “sai” phải chỉ rõ mất nghĩa hoặc lặp syntax; không dạy xóa doc chỉ vì dài.

## Invariants và rollout

Giữ `documentation_updates`/`comment_coverage` cùng `documented`, `commented`, `covered_by_existing_context`, `not_required`; không thêm prose vào handoff chỉ để chứng minh đã đọc policy. Required context còn thiếu vẫn chặn handoff, `not_required` hợp lý vẫn hợp lệ. Syntax/tag theo project không bị policy tổng quát ghi đè.

Sau phê duyệt: baseline/PRE theo guards hiện có → policy và consumer refs cùng một scope → skill/discovery → focused static validation → tester/pilot → reviewer/remediation. Task DAG ở [Tasks](./2026-10-23-concise-documentation-tasks.md); toàn bộ expected results và scope/freshness ở [Verification plan](./2026-10-23-concise-documentation-verification-plan.md).

Rủi ro chính: tối ưu độ ngắn làm mất invariant hoặc local tags; policy được “load” nhưng output không đổi; rationale tưởng hợp lý nhưng không có evidence. Static wiring không giải quyết được rủi ro hành vi, cần pilot trước acceptance REQ-006.

Rollback chọn đúng diff của policy/ref/skill trong change này, khôi phục prose gốc tương ứng và bỏ ref trước khi bỏ file mới; kiểm tra refs lại, giữ unrelated edits. Git baseline/diff đủ cho thay đổi không relocation này; không cần wholesale archive. Chưa commit/deploy ở planning. Rollout V1 chỉ có evidence runtime đã thử, không tuyên bố parity mọi provider.
