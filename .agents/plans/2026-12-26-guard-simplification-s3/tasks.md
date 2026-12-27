# Bước 3 — Việc cần làm

Một lát trên `feat/guard-simplification`, mốc `fc9500a`. Main theo [sổ](../2026-12-26-guard-simplification/progress.md), phân biệt đóng bước 2 với duyệt [bước 3](spec.md). Không tạo workflow, state hay claim v6 cho việc này. Không sửa `.omp/config.yml` hay hồ sơ thật.

```json
{"planning_trace_version":1,"tasks":[
{"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005"],"paths":[".agents/tests/test_knowledge_core.py",".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_knowledge_recovery.py",".agents/tests/test_knowledge_round2.py"],"change_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004"],"verification_refs":[]},
{"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-005"],"paths":[".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py",".agents/scripts/knowledge_operations.py",".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_request_validation.py",".agents/scripts/knowledge_projection.py",".agents/scripts/tester_stage.py",".agents/scripts/knowledge_staging_schedule.py"],"change_refs":["CHG-001","CHG-002"],"pre_obligation_refs":[],"verification_refs":[]},
{"id":"TASK-003","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-005"],"paths":[".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/orchestration/contracts/DISPATCH_CONTRACT.md",".agents/orchestration/contracts/RESULT_CONTRACT.md",".agents/orchestration/contracts/TESTING_CONTRACT.md",".agents/domain/harness/core-admission.md",".agents/domain/harness/core-owner-recovery.md",".agents/domain/harness/result-contract-evidence.md",".agents/maintenance/knowledge/KNOWLEDGE_V2_SMOKE.md"],"change_refs":["CHG-003"],"pre_obligation_refs":[],"verification_refs":[]},
{"id":"TASK-004","state":"TESTING","role":"tester","dependencies":["TASK-003"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005"],"paths":[".agents/tests/test_knowledge_core.py",".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_knowledge_recovery.py",".agents/tests/test_knowledge_round2.py",".agents/tests/test_knowledge_default_activation.py"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004"]}
]}
```

- [x] User duyệt gói và thêm trần TESTING ngày 2026-12-27.
- [ ] Main ghi mốc, duyệt, các lượt chạy và review trong sổ. Mở OMP từ checkout của nhánh. Chỉ dùng đường dẫn của đúng dòng dưới đây, cách nhau bằng dấu phẩy.
- [ ] **TASK-001 · tester.** Dọn theo [bảng](verification-plan.md), chạy riêng A và B trên code cũ. Mở rộng `candidate_integration` và `recovery` cho PRE-O-004. Ghi rõ ca đỏ do trần; đổi chữ ký helper ở TESTING để PRE không đỏ vì sai tham số. Không đụng production hoặc CI.

TARGETS: .agents/tests/test_knowledge_core.py, .agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_knowledge_recovery.py, .agents/tests/test_knowledge_round2.py

- [ ] **TASK-002 · implementer.** Làm [CHG-001 và CHG-002](implementation-plan.md). Chuyển từng caller, gỡ import rồi mới bỏ định nghĩa trong projection. Giữ host import được sau mỗi lần ghi. Không shell, không xoá file.

TARGETS: .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_operations.py, .agents/scripts/knowledge_transition.py, .agents/scripts/knowledge_request_validation.py, .agents/scripts/knowledge_projection.py, .agents/scripts/tester_stage.py, .agents/scripts/knowledge_staging_schedule.py

- [ ] **TASK-003 · implementer.** Đồng bộ CHG-003, các neo và cách báo. Đọc `.github/workflows/agent-contracts.yml` và `.agents/scripts/unittest_shard.py`: CI chọn theo file, không có selector nào trỏ tên đã bỏ nên không cấp quyền ghi hai file. Main chạy compile, discovery và kiểm tên. Trong lúc sửa chỉ chạy ca liên quan; đó chưa phải TESTING.

TARGETS: .agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md, .agents/orchestration/contracts/PLANNING_CONTRACT.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/RESULT_CONTRACT.md, .agents/orchestration/contracts/TESTING_CONTRACT.md, .agents/domain/harness/core-admission.md, .agents/domain/harness/core-owner-recovery.md, .agents/domain/harness/result-contract-evidence.md, .agents/maintenance/knowledge/KNOWLEDGE_V2_SMOKE.md

- [ ] **TASK-004 · tester.** Dừng child, ghi sổ, **khởi động lại OMP sau lần sửa production cuối trước TESTING**. Chuyển lời gọi test sang chữ ký mới. Chạy A–C, chốt D theo bản cuối. Chỉ sửa test trong danh sách; suite khác chỉ chạy. Không `wait` ở writer, main nhận job dài hoặc chạy thay.

TARGETS: .agents/tests/test_knowledge_core.py, .agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_knowledge_recovery.py, .agents/tests/test_knowledge_round2.py, .agents/tests/test_knowledge_default_activation.py

- [ ] `code_reviewer` độc lập kiểm diff, đường trực tiếp và thay claim, §2, cảnh báo cả ba trần, replay không ghi thêm, resume không tăng vòng và dòng giảm. Nếu phải sửa, chỉ chạy lại ca liên quan trong vòng sửa; sau đổi production phải mở lại OMP. Sau accept mới commit `warn on excess attempts, review and testing cycles`. Nếu dùng CI thay lượt trọn bộ, giữ bước mở tới khi đối chiếu đủ D đúng SHA. Revert cả commit nếu cần lùi.
