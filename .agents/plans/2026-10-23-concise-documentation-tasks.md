# Tasks — Concise documentation

Trạng thái: **đã được user phê duyệt triển khai; đã hoàn tất TASK-001..TASK-006**. [Spec](./2026-10-23-concise-documentation-spec.md) sở hữu acceptance; [Implementation plan](./2026-10-23-concise-documentation-implementation-plan.md) sở hữu change map; [Verification plan](./2026-10-23-concise-documentation-verification-plan.md) sở hữu expected results.

| Task / owner | Đầu ra | Dependencies | REQ | VP |
|---|---|---|---|---|
| [x] TASK-001 — orchestrator | Xác nhận user approval, current artifact refs, scope/baseline và runtime sẵn có cho pilot; dispatch PRE đúng guards. | User review/approval | REQ-001, REQ-006 | VP-001, VP-006 |
| [x] TASK-002 — tester PRE | Đóng băng ba packet/rubric từ verification plan và baseline snapshots; chạy check cũ phù hợp, ghi gap/expected-red khi policy/skill chưa có. Không suy ra acceptance từ output cũ. | TASK-001, approved PRE scope | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006 | VP-001, VP-002, VP-003, VP-004, VP-005, VP-006 |
| [x] TASK-003 — implementer | CHG-001/CHG-002/CHG-003; kiểm tra bảo toàn risk triggers/consumer refs, không mở rộng schema. Trả diff, documentation assessment và compile/static handoff phù hợp docs-only change. | TASK-002 usable baseline, implementation authorization | REQ-001, REQ-002, REQ-004, REQ-005 | VP-001, VP-002, VP-003, VP-004, VP-005 |
| [x] TASK-004 — implementer | CHG-004 và CHG-005; tạo một SKILL.md, xác nhận metadata/direct discovery và adapters, không sửa ignored map/generator/hooks. | TASK-003 | REQ-002, REQ-003, REQ-004, REQ-005 | VP-001, VP-002, VP-003, VP-004, VP-005 |
| [x] TASK-005 — tester final | Scope theo delta thực; kiểm tra static/rubric, thực hiện pilot ba packet một runtime, ghi raw outputs + check results + gaps. Thiếu runtime hoặc outcome fail → chưa đạt behavioral acceptance. | TASK-004 valid static/compile handoff, TESTING preflight | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006 | VP-001, VP-002, VP-003, VP-004, VP-005, VP-006 |
| [x] TASK-006 — reviewer / orchestrator | Review policy, consumer compatibility, pilot và coverage; findings production → implementer, test-only → tester, intent/scope → planner. Retest/re-review theo guards; final requirement status dựa evidence. | TASK-005 satisfied evidence; remediation nếu cần | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006 | VP-001, VP-002, VP-003, VP-004, VP-005, VP-006 |

DAG tuần tự: TASK-001 → TASK-002 → TASK-003 → TASK-004 → TASK-005 → TASK-006. Không task nào tự cấp quyền transition hoặc bỏ PRE. Orchestrator chỉ cập nhật status/blocker/evidence; planner sở hữu thay đổi solution/acceptance. Checkbox/self-report không chứng minh hoàn tất. Resume đối chiếu delta và freshness trước khi reuse.

## Coordination evidence

- TASK-001: user yêu cầu triển khai trong chat; approval/scope và baseline được lưu tại `.agents/orchestration/runtime/2026-10-23-concise-documentation.json` và thư mục evidence cùng prefix. Runtime/dispatch preflight passed; chưa có final verification.
- TASK-002: baseline_ready; xem runtime artifacts.pre_test_report và base_spec_test_manifest. Static validator passed; missing policy/skill là planned_missing_contract; chưa có behavioral pass.
- TASK-003/TASK-004: implementation-report.md ghi sáu production paths, compile/static passed; quick_validate thiếu PyYAML được ghi unavailable. TASK-005 chưa đạt cho tới khi có pilot và tester evidence.
- TASK-005: test-report.json passed 6/6 cases, exact 9/9 methods; C precision remediation accepted; GA-001 withdrawn after original contract review (historical report retained). TASK-006 awaiting final source review.
- TASK-006: source-review.md accepted, zero actionable findings; final report `.agents/plans/2026-10-23-concise-documentation-final-report.md`; runtime COMPLETED. Raw runtime evidence Git-ignored, no stage/commit.
