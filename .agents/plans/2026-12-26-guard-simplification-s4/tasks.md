# Bước 4 — Việc cần làm

`feat/guard-simplification-s4`, mốc `eb6d2d7`. [Sổ](../2026-12-26-guard-simplification/progress.md) thuộc main. Shadow theo §5, không tạo workflow, state, claim; không ghi `.omp/config.yml` hoặc runtime thật. Mỗi lượt chỉ dùng dòng TARGETS của lượt đó.

```json
{"planning_trace_version":1,"tasks":[
{"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".agents/tests/test_check_knowledge_targets.py",".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_knowledge_activation.py",".agents/tests/test_knowledge_core.py",".agents/tests/test_knowledge_recovery.py"],"change_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004"],"verification_refs":[]},
{"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-002","REQ-003"],"paths":[".agents/scripts/check_knowledge_targets.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_transition_history.py",".agents/scripts/knowledge_request_validation.py",".agents/scripts/knowledge_runtime.py",".agents/scripts/knowledge_execution_units.py",".agents/scripts/knowledge_plan_trace.py",".agents/scripts/knowledge_provenance.py",".agents/scripts/knowledge_recovery.py"],"change_refs":["CHG-001"],"pre_obligation_refs":[],"verification_refs":[]},
{"id":"TASK-003","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"paths":[".agents/scripts/knowledge_execution_units.py",".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_plan_contract.py",".agents/scripts/knowledge_provenance.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py",".agents/scripts/knowledge_transition.py",".agents/scripts/check_knowledge_targets.py"],"change_refs":["CHG-002"],"pre_obligation_refs":[],"verification_refs":[]},
{"id":"TASK-006","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-003"],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"paths":[".agents/scripts/knowledge-core-task-guard.mjs",".agents/scripts/knowledge_runtime.py",".agents/scripts/knowledge_request_validation.py",".agents/scripts/knowledge_diagnostics.py",".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_provenance.py",".agents/scripts/knowledge_recovery.py",".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_transition_history.py",".agents/scripts/knowledge_core.py",".agents/scripts/check_knowledge_targets.py",".agents/scripts/knowledge_staging_schedule.py"],"change_refs":["CHG-005","CHG-003"],"pre_obligation_refs":[],"verification_refs":[]},
{"id":"TASK-007","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-006"],"requirement_refs":["REQ-003"],"paths":[".agents/scripts/knowledge_transition_history.py",".agents/scripts/knowledge_execution_units.py",".agents/scripts/knowledge_plan_trace.py",".agents/scripts/knowledge_provenance.py",".agents/orchestration/wf_feature_development/state-model.md",".agents/orchestration/wf_bug_resolving/state-model.md",".agents/orchestration/wf_quick_update/state-model.md"],"change_refs":["CHG-006","CHG-007"],"pre_obligation_refs":[],"verification_refs":[]},
{"id":"TASK-004","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-007"],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"paths":[".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md",".agents/domain/index.md",".agents/domain/harness/core-admission.md",".agents/domain/harness/core-owner-recovery.md",".agents/domain/harness/knowledge-intent-binding.md",".agents/maintenance/knowledge/KNOWLEDGE_V2_SMOKE.md",".agents/maintenance/knowledge/KNOWLEDGE_V2_RELEASE.md"],"change_refs":["CHG-004"],"pre_obligation_refs":[],"verification_refs":[]},
{"id":"TASK-005","state":"TESTING","role":"tester","dependencies":["TASK-004"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".agents/tests/test_check_knowledge_targets.py",".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_knowledge_activation.py",".agents/tests/test_knowledge_core.py",".agents/tests/test_knowledge_recovery.py",".agents/tests/test_knowledge_scope.py",".agents/tests/test_knowledge_plan_controls.py",".agents/tests/test_knowledge_crash_recovery.py",".agents/tests/test_knowledge_round2.py",".agents/tests/test_runtime_state_publication.py",".agents/tests/test_run_cached_check.py",".agents/tests/test_contract_validators.py",".agents/tests/test_knowledge_core_task_guard.mjs"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005"]}
]}
```

Chỉ một writer mỗi lúc. Main ghi quyết định, kết quả và review vào sổ; chạy `python -m compileall -q .agents/scripts` sau mỗi lượt script và sau xoá module. Hook chặn lệnh import riêng; kiểm qua C–D và host mới.
- [x] **TASK-001 · tester, PRE gốc.** PRE-O-001–003 theo [A–C](verification-plan.md). PRE bổ sung cho A ở dưới.

TARGETS: .agents/tests/test_check_knowledge_targets.py, .agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_knowledge_activation.py, .agents/tests/test_knowledge_core.py, .agents/tests/test_knowledge_recovery.py

- [x] **TASK-002 · implementer.** [CHG-001](implementation-plan.md). Chuyển kiểm đủ sang complete, nối receipt và quyền qua `dispatch_fields`, `knowledge_provenance.verify`, `knowledge_recovery.historical_stage` và kiểm snapshot sau bind. Không thêm chế độ song song. Mọi lượt implementer không shell, không xoá file.

TARGETS: .agents/scripts/check_knowledge_targets.py, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_activation.py, .agents/scripts/knowledge_transition.py, .agents/scripts/knowledge_transition_history.py, .agents/scripts/knowledge_request_validation.py, .agents/scripts/knowledge_runtime.py, .agents/scripts/knowledge_execution_units.py, .agents/scripts/knowledge_plan_trace.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_recovery.py

- [x] **TASK-003 · implementer.** CHG-002: bỏ lịch unit và chuyển nợ.

TARGETS: .agents/scripts/knowledge_execution_units.py, .agents/scripts/knowledge_activation.py, .agents/scripts/knowledge_plan_contract.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_transition.py, .agents/scripts/check_knowledge_targets.py

- [x] **TASK-006 · implementer.** CHG-005: bỏ giao diện hook/CLI/request, amendment và reader lịch.

TARGETS: .agents/scripts/knowledge-core-task-guard.mjs, .agents/scripts/knowledge_runtime.py, .agents/scripts/knowledge_request_validation.py, .agents/scripts/knowledge_diagnostics.py, .agents/scripts/knowledge_activation.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_transition.py, .agents/scripts/knowledge_transition_history.py, .agents/scripts/knowledge_core.py, .agents/scripts/check_knowledge_targets.py, .agents/scripts/knowledge_staging_schedule.py

- [x] **Main · CHG-003.** Đã xoá `knowledge_staging_schedule.py` sau khi hết caller và có phép.
- [x] **TASK-005 · phần đầu.** Đã chuyển candidate integration và recovery. B1–B2 tới COMPLETED; B3 đỏ vì cạnh trùng. Chưa tính là TESTING cuối.
- [ ] **TASK-001 · tester, PRE bổ sung.** PRE-O-004: B4 và kiểm cạnh duy nhất. Ghi lỗi đầu không vá model.

TARGETS: .agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_knowledge_core.py

- [ ] **TASK-007 · implementer.** Sau PRE bổ sung, gộp dòng theo CHG-007 và làm CHG-006. Main compile theo C.

TARGETS: .agents/scripts/knowledge_transition_history.py, .agents/scripts/knowledge_execution_units.py, .agents/scripts/knowledge_plan_trace.py, .agents/scripts/knowledge_provenance.py, .agents/orchestration/wf_feature_development/state-model.md, .agents/orchestration/wf_bug_resolving/state-model.md, .agents/orchestration/wf_quick_update/state-model.md

- [ ] **TASK-005 · tester, chuẩn bị tiếp.** Dùng TARGETS của TASK-005 bên dưới. Chạy lại B3–B4 không vá; bổ sung nợ tích hợp và claim thay thế ở C, chuyển các file test còn lại theo bảng trước TASK-004.
- [ ] **TASK-004 · implementer.** CHG-004, cả neo liên kết, giới hạn A và nợ tích hợp. `.github/workflows/agent-contracts.yml` chọn theo module, shard, `-k vp` và canary cụ thể, không có selector phải bỏ. Đọc, không cấp quyền ghi CI. Main chạy compile, discovery, kiểm tên.

TARGETS: .agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/contracts/PLANNING_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md, .agents/domain/index.md, .agents/domain/harness/core-admission.md, .agents/domain/harness/core-owner-recovery.md, .agents/domain/harness/knowledge-intent-binding.md, .agents/maintenance/knowledge/KNOWLEDGE_V2_SMOKE.md, .agents/maintenance/knowledge/KNOWLEDGE_V2_RELEASE.md

- [ ] **Main** dừng child, ghi sổ, **khởi động lại OMP sau lần sửa production cuối, trước TESTING**. Xác nhận host mới. Không dùng lại capture hay kết quả cũ.
- [ ] **TASK-005 · tester.** TESTING cuối: chạy mới A–C, gồm B3–B4 và hồi quy nợ. Chạy cả các suite chỉ đọc ở D theo bản cuối, hoặc giao main đối chiếu CI. Không `wait` ở writer. Nếu gặp ca chưa phân loại, dừng và phân loại trước khi sửa.

TARGETS: .agents/tests/test_check_knowledge_targets.py, .agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_knowledge_activation.py, .agents/tests/test_knowledge_core.py, .agents/tests/test_knowledge_recovery.py, .agents/tests/test_knowledge_scope.py, .agents/tests/test_knowledge_plan_controls.py, .agents/tests/test_knowledge_crash_recovery.py, .agents/tests/test_knowledge_round2.py, .agents/tests/test_runtime_state_publication.py, .agents/tests/test_run_cached_check.py, .agents/tests/test_contract_validators.py, .agents/tests/test_knowledge_core_task_guard.mjs

- [ ] `code_reviewer` độc lập kiểm §2, tuyến từ review đã đạt, lịch sử, quyền và dòng giảm. Sửa → chỉ chạy ca liên quan, mở lại OMP nếu sửa production, TESTING và review lại. Main dò caller lần cuối trước commit. Sau accept mới commit `reconcile knowledge at completion without staging schedules`. Nếu dùng PR CI, user push bằng tài khoản có Actions; giữ bước mở tới khi đủ D đúng SHA. Lùi cả commit nếu cần.
