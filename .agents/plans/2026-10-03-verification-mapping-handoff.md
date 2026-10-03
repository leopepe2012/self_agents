# Verification mapping và context handoff cho tester

Trạng thái: hoàn tất implementation, verification và review ngày 2026-10-03, theo phê duyệt “Oke triển khai theo hướng này cho tôi”. Orchestrator (main model) sở hữu thinking/planning trong session này. Người dùng đã yêu cầu ignore runtime files và commit patch.

## Mục tiêu

Chốt điều cần chứng minh trước implementation, tận dụng test hiện có và tránh tester khám phá lại toàn bộ context. Giữ một lượt tester sau implementation trong flow mặc định, cùng các gate approval/testing/review và evidence reuse của patch 1.

## Thiết kế được triển khai

1. Req analyzer: đưa verification intent vào brief hiện có, gồm requirement ID/source, expected behavior, ví dụ/ranh giới/invariant hoặc failure quan trọng khi nguồn đủ rõ. Không tự phát minh nghiệp vụ hoặc sinh danh sách branch/test boilerplate.
2. Explorer: đưa existing_checks vào exploration report, gồm test/check ref, điều assertion thực sự bảo vệ, command/working directory khi đã xác minh, môi trường/prerequisites và gap/uncertainty. Không chỉ liệt kê tên test hoặc giả định test tồn tại tức là đã pass.
3. Planner: thêm verification_mapping trong verification_plan cho từng nghĩa vụ được duyệt: requirement/case IDs, expected result độc lập với implementation, existing check, coverage gap và artifact action reuse/extend/create. Reuse ở mapping là dùng test artifact sẵn có; execute/reuse evidence vẫn là quyết định độc lập theo freshness. Giữ hai artifact quick planning hiện tại; không thêm artifact hoặc state bắt buộc.
4. Orchestrator: tạo verification_handoff nằm trong test_execution_plan ngay trước tester dispatch, dựa trên delta thực tế và selected cases. Inline phần thiết yếu: approved expectations, actual delta/consumers, existing checks/commands, gaps, execution/evidence decisions, constraints và source refs. Không gửi cả lịch sử chat; chỉ đường dẫn không thay thế nội dung thiết yếu. Không được đổi expectation hoặc scope khi compact.
5. Tester: đọc behavior/contract và existing checks trước; dùng reuse → extend → create theo khoảng trống, rồi chạy/kiểm tra reused evidence theo plan. Không có test artifact mới là kết quả bình thường. Đọc production code/consumers khi cần xác minh setup/impact, không dùng implementation làm nguồn expected result. Context gate vẫn bắt buộc.
6. Ngoại lệ sớm có điều kiện: orchestrator có thể dispatch tester return-only feasibility assessment trước approval cho kiểm chứng khó/rủi ro cao; không test writes/commands và không thay state/approval. Contract tester phân biệt mode này với execution đã được duyệt. Bug reproducer/test preparation trước production mutation chỉ khi scope verification đã duyệt, quyền tester được khai báo và trace vào execution evidence; flow mặc định không thêm lượt tester. Parallel production/test preparation chỉ sau approval, khi interface/expectation ổn định, ownership không giao nhau và snapshot execution được kiểm tra; không mặc định bật parallel.

## Change map

- .agents/agent_instructions/{req_analyzer,explorer,planner,implementer,tester}.md: trách nhiệm upstream, delta handoff, mapping và tester consumption; optional feasibility profile không mở rộng quyền.
- .agents/orchestration/ORCHESTRATOR.md: shared contract/templates, dispatch integration, conditional early support; không đổi topology.
- Bốn WORKFLOW.md và state-model.md: tham chiếu/expected outputs nhất quán; không đổi states/events/guards/approval/schema.
- .codex/AGENTS.md và .claude/CLAUDE.md: cập nhật tóm tắt responsibility khi cần; không sửa agent model/permission config.
- .agents/scripts/validate_workflow_contracts.py: bổ sung kiểm tra tối thiểu declarations mapping/handoff vào validator hiện có; không tạo runtime engine.
- .agents/tests/test_contract_validators.py: một regression tham số hóa cho contract thiếu mapping/handoff; giữ fixtures hiện có.

Không sửa performance fixture, CI, hooks, runtime schemas, dependencies hoặc cấu hình model. Giữ năm config delta có trước task. Theo yêu cầu commit sau review, ignore `.agents/orchestration/runtime/` và bỏ các runtime artifacts đã track khỏi index, giữ bản trên máy; không push.

## Verification plan cho patch

| Case | Kỳ vọng | Bằng chứng |
| --- | --- | --- |
| MAP-01 | Contract tree hợp lệ; thiếu mapping/handoff declaration bị từ chối | Existing contract suite + regression nhỏ |
| MAP-02 | Expected behavior chốt upstream; unknown giữ nguyên gap, không suy ra từ code | Walkthrough requirement/explorer/planner contracts |
| MAP-03 | Mapping reuse artifact không bỏ chạy test nếu freshness/delta yêu cầu execute | Walkthrough mapping và patch 1 integration |
| MAP-04 | Selected expectation/delta/check/command/gap/constraint được inline vào handoff; refs giữ truy xuất | Walkthrough orchestrator/tester template và legacy fallback |
| MAP-05 | Default flow chỉ một tester stage; early feasibility return-only không cần approval cho analysis nhưng không được write/execute | Walkthrough mode/ownership contract |
| MAP-06 | Early reproducer/parallel cần scope approval và snapshot hợp lệ; tester không sở hữu production | Walkthrough conditional support rules |
| MAP-07 | States/events/guards/schema vẫn tương thích | Workflow validator, runtime schema và lifecycle suites hiện có |

Tester chạy selected suites một lần sau snapshot ổn định: agent/workflow validators, test_contract_validators.py, test_runtime_state_schema.py, test_workflow_lifecycle_smoke.py. Không chạy compatibility audit/hook suites vì không đổi runtime adapter wiring/permissions/manifest; reviewer xác nhận exclusion. Nếu có remediation chỉ prose, đối chiếu lại case liên quan; không replay suites không bị ảnh hưởng.

Legacy plan/dispatch chưa có mapping/handoff: orchestrator xây mapping nhỏ từ approved expectations và checks đã xác minh, hoặc mở context gap khi thiếu; không tự approve expected behavior mới, không silent blanket creation, không claim executed test từ command metadata. Freshness legacy vẫn theo patch 1.

Giới hạn: validators chỉ xác nhận declarations/lifecycle, không đo chất lượng coverage hoặc agent context trong live project. Hoàn tất khi implementation scoped, checks pass và reviewer không còn blocker; pilot tiết kiệm context/thời gian chưa phải claim của patch.

## Kết quả

- Hai standalone validators pass; 54/54 tests trong ba selected suites pass; MAP-01..07 được đối chiếu. Regression mới dùng fixture hiện có để kiểm tra thiếu declarations.
- Review phát hiện CR-001 (Low), key `existing_checks` trùng trong template. Implementer sửa một dòng; tester kiểm tra riêng MAP-04 và reviewer đóng finding. Không compile hoặc replay suites cho correction chỉ đổi template.
- Final review không còn actionable/blocking findings. Năm config delta có trước task giữ nguyên theo SHA-256 baseline.
- Test/review reports: `.agents/orchestration/runtime/verification-mapping-handoff-20261003-test-report.md`, `verification-mapping-handoff-20261003-remediation-test-report.md`, `verification-mapping-handoff-20261003-review-report.md`.

## OMP adapter follow-up

Người dùng yêu cầu thay đổi áp dụng cả OMP agent config. Main/orchestrator tiếp tục sở hữu thinking/planning. Các adapter OMP đã trỏ tới canonical instructions; scope bổ sung là descriptions/role summaries của `.omp/agents/{req_analyzer,explorer,planner,implementer,tester}.md` và một tóm tắt/link test strategy trong `.omp/AGENTS.md`. Không sao chép templates hoặc đổi model aliases, tools, spawns, context routing, guards hay `.omp/config.yml` (model settings hiện tại thuộc commit riêng `a947368`).

Verification intent: OMP-01 cả năm adapter tiếp tục resolve đúng canonical file và có responsibility summary nhất quán; OMP-02 gate nhắc upstream mapping, compact handoff và phân biệt artifact/evidence reuse; OMP-03 permissions/model/tool routing không đổi. Tester dùng validator hiện có và source/diff walkthrough; không tạo test mới hoặc replay suites vì executable code, permissions và topology không đổi. Review targeted sau tester; runtime evidence vẫn ignored. Đây là bổ sung cho scope commit đã được yêu cầu trong session.

Kết quả OMP follow-up: validator agent pass một lần; OMP-01..03 pass, tools/spawns/model aliases và các config baseline giữ nguyên. Reviewer không có actionable/blocking findings. Không compile, replay 54 tests hoặc chạy live OMP session cho delta Markdown này; chưa đo live context/time savings. Test/review reports nằm trong runtime ignored `verification-mapping-omp-20261003-{test,review}-report.md`.
