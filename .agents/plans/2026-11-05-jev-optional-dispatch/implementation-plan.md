# Kế hoạch triển khai shadow Jev

Kế thừa [spec](spec.md), giữ quyết định handoff §1–8; chỉ bổ sung integration, budget, trace integrity, rubric và kiểm chứng. Chưa implementation approval. [Tasks](tasks.md) quản lý thứ tự; [verification plan](verification-plan.md) là nguồn expected outcomes.

Requirement inventory theo [spec](spec.md): REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008; cột REQ bên dưới dùng shorthand tương ứng.

## Change map

| ID | Action / target | Kết quả và giới hạn | REQ |
|---|---|---|---|
| CHG-001 | Modify .agents/orchestration/wf_quick_update/WORKFLOW.md tại CONTEXT_ASSESSMENT; modify .agents/orchestration/contracts/PLANNING_CONTRACT.md tại Optional Semantic Decision Support; create .agents/orchestration/contracts/JEV_OPTIONAL_DISPATCH_PILOT.md | Tài liệu canonical pilot chứa DEC-001/003/004, rubric, schema, ordering, manual opt-in và rollback; hai entrypoint link đến đó. Nhánh shadow không thay baseline event hoặc logic generic khi opt-out. | 001–008 |
| CHG-002 | Modify .omp/extensions/jev/index.ts: parameterSchema và single execute; modify README.md cùng thư mục | Add request_timeout_ms theo DEC-002; mô tả no-retry per invocation, legacy defaults, shadow protocol link và giới hạn whole-turn. Giữ batch, lazy client, error envelope và signal. | 004,005,008 |
| CHG-003 | Create .agents/scripts/evaluate_jev_optional_dispatch.py | evaluate(record, current) → dict; summarize(records, split_manifest, split_manifest_anchor) → dict. Pure offline validation/reduction theo DEC-003/004, gồm frozen payload/source hashes, manifest binding và retained-result consistency; không provider, writes, ref resolver hoặc routing. CLI --input <normalized-json> đọc {records:[{record,current,split,source_group_id}],split_manifest,split_manifest_anchor}, in JSON; exit 2 khi có invalid, 0 cho valid/fallback/skipped. | 001–008 |
| CHG-004 | Create .agents/tests/test_evaluate_jev_optional_dispatch.py và fixtures/jev_optional_dispatch/*.json dưới .agents/tests; create .omp/extensions/jev/jev.test.mjs | Tester-owned checks và finite fixtures theo VP mapping. Dùng unittest/node:test, SDK/TypeScript installed; không thêm dependency. | 001–008 |

CHG-003 cần thiết để invalid trace, stale input và unknown metrics có kết quả tái lập, không phụ thuộc diễn giải prose. Reuse pattern read-only evaluate + CLI từ evaluate_pre_efficiency_pilot.py; reuse invariant dispatch_authorized=false từ evaluate_pre_partition_policy.py. Không gọi hai evaluator đó: input/semantics PRE khác bài toán này. Không chỉnh validate_test_scope_selector.py hoặc dormant PRE/selector.

## Invariants và tích hợp

Tài liệu canonical chứa contract một lần; README/workflow/planning contract chỉ giữ thông tin cần cho caller và link. Không copy protocol vào agent configs. Orchestrator vẫn chuẩn bị/review input, ghi sidecars và gọi tool thủ công; evaluator chỉ chứng minh dữ liệu đã cung cấp nhất quán, không chứng minh source thật hoặc thao tác xảy ra đúng thời điểm.

baseline.json giữ frozen outbound arguments và source manifest theo spec DEC-003; hash baseline được pin ngoài file trước call, cùng payload được gửi nguyên vẹn. Caller recompute current snapshot độc lập; evaluator kiểm tra frozen digest/shape và retained-result consistency, không silent correction. summarize nhận verified split manifest content + independent pin theo DEC-004, không tự resolve ref/resplit. Snapshot đổi làm judgment không dùng được cho context mới; không gọi lại cùng decision. JSON flags không thay approval và không có transition từ evaluator.

Giữ compatibility: optional parameter mới không thay single caller cũ; batch hoàn toàn giữ cũ. Invalid request parameter dùng error envelope hiện hữu. Một dòng comment về retry per attempt khi set budget đủ giải thích lý do; không viết comment mô tả cú pháp. Không sửa package.json, lockfile, SDK, .omp/config.yml hay role configs.

## Preparation targets

Không có callable neutral evaluator trả dict mà không giả business output; vì vậy PRE-S-001 được giữ là approved new surface nhưng toàn bộ evaluate/summarize/CLI behavior ghi declared gap, không tạo exception/empty-dict stub. Existing extension default registration đã đủ cho tool PRE checks. Không có scaffold cũ cần cleanup theo baseline; nếu phát hiện scaffold thực tế, trả reconciliation gap cho orchestrator, không xóa hoặc bypass guards bằng empty declaration.

| surface_id | Target / kind | Approved shape | Task / obligations |
|---|---|---|---|
| PRE-S-001 | .agents/scripts/evaluate_jev_optional_dispatch.py; Python module | Final shape evaluate(record,current) → dict; summarize(records,split_manifest,split_manifest_anchor) → dict và CLI theo CHG-003. PRE disposition: no scaffold, declared missing contract; không tạo module/callable giả. | TASK-002; PRE-O-001,002,003,005 |

```yaml
preparation_targets:
  - surface_id: PRE-S-001
    target: .agents/scripts/evaluate_jev_optional_dispatch.py
    symbols: [evaluate, summarize]
    kind: python_module
    approved_shape: "Final evaluate(record,current) -> dict; summarize(records,split_manifest,split_manifest_anchor) -> dict; CLI per CHG-003. PRE: declared gap, no safe neutral callable; no scaffold."
    task_refs: [TASK-002]
    obligation_refs: [PRE-O-001, PRE-O-002, PRE-O-003, PRE-O-005]
    owner: implementer
```

Declaration vẫn nonempty; owner implementer vào PREPARE_CODEBASE sau approval, không nhảy thẳng PRE. Current-revision codebase-preparation.json phải có entries: [], gap PRE-S-001 bao gồm evaluate/summarize/CLI và cả bốn obligation refs, no_scaffold_rationale, plan/baseline identity và executed compile_validation_ref cho unchanged existing extension (npm run check --prefix .omp/extensions/jev). Không compile/import file chưa tồn tại, không gọi import thành công là behavioral evidence. Mọi surface được accounted trước PRE; stale/missing manifest hoặc compile evidence → blocker theo testing contract.

Tester giữ đầy đủ PRE-O-001/002/003/005 trong baseline manifest/report với readiness planned_missing_contract theo đúng gap current revision; không execute callable chưa có, không catch runtime exception thành assertion/expected-red, không assertRaises cho stub. PRE-O-004 execute tool/SDK portions trên registration hiện hữu; evaluator fallback portion của VP-004 được map vào PRE-O-002, cùng gap PRE-S-001. Không coi readiness là pass. Sau PRE, TASK-004 mới tạo evaluator behavior; final TESTING bắt buộc chạy toàn bộ behavior checks. Chi tiết check/readiness và POST-only disposition ở verification-plan, không thay preparation guard.

## Compile/build và rollout

Implementer chạy npm run check --prefix .omp/extensions/jev và Python compile(source, path, "exec") cho evaluator sau delta hiện tại; báo command/exit/snapshot. Đây là compile evidence, không final behavioral evidence.

Offline hoàn tất qua PRE → implementation → TESTING → review. Rollback pilot: bỏ opt-in note cho lượt tiếp theo; active lượt đang gọi chỉ thu result rồi giữ baseline. Không xóa evidence. Có thể giữ additive request option và offline evaluator vì không tự kích hoạt gì. Live qualification/measurement được tách TASK-007, không phải dependency của offline acceptance và chưa được phép chạy.