# PREPARE_CODEBASE stage plan

- **Ngày:** 2026-10-25
- **Trạng thái:** Completed (2026-10-25) — local verification/review hoàn tất; xem [final report](2026-10-25-prepare-codebase/final-report.md). Chưa commit; live pilot chưa chạy.
- **Artifacts điều phối hiện hành:** [spec](2026-10-25-prepare-codebase/spec.md), [implementation plan](2026-10-25-prepare-codebase/implementation-plan.md), [tasks](2026-10-25-prepare-codebase/tasks.md), [verification plan](2026-10-25-prepare-codebase/verification-plan.md). Bản đơn này giữ decision/review trace; package 4 file là dispatch contract hiện hành.
- **Nguồn:** Yêu cầu user — bổ sung stage dựng prototype codebase sau khi implementation plan được duyệt, để `PRE_IMPLEMENT_TESTING` có symbol thật để khai báo và viết baseline.
- **Phạm vi triển khai dự kiến:** `wf_feature_development`, `wf_bug_resolving`, `wf_quick_update` (mỗi workflow: `state-model.md`, `runtime-state.schema.json`, `WORKFLOW.md`); `wf_code_review/state-model.md` chỉ header/template definition version; contracts `TESTING_CONTRACT.md`, `ORCHESTRATOR.md`, `DISPATCH_CONTRACT.md`, `PLANNING_CONTRACT.md`; agent instructions `implementer.md`, `tester.md`, `planner.md`; scripts `validate_workflow_contracts.py`, `validate_runtime_state.py`, `validate_subagent_dispatch.py`; tests `test_workflow_lifecycle_smoke.py`, `test_contract_validators.py`, `test_runtime_state_schema.py`, `test_validate_subagent_dispatch.py`, `test_dispatch_assurance.py`. **Không đụng:** `check_stage_clock.py`, `check_dispatch_return.py`, `dispatch_assurance.py`, topology/schema/WORKFLOW của `wf_code_review`, `orchestration/runtime/*.json`, dormant partition/Jev machinery. Lần sửa hiện tại chỉ cập nhật file plan này.

## 1. Bối cảnh và động cơ

Sau `PLAN_REVIEW --approved-->` hiện vào thẳng `PRE_IMPLEMENT_TESTING`. Tester viết baseline theo spec-first, nhưng khi plan đòi hỏi surface mới (file, class, method, DTO, route, schema) chưa tồn tại thì test chỉ có thể classify `expected_red / planned_missing_contract` — không import được, không khởi tạo được, không assert behavior được. Baseline mất giá trị red/green thật cho `IMPLEMENTATION`.

Stage mới `PREPARE_CODEBASE` (agent `implementer`) chạy **giữa approval và PRE**, dựng scaffold từ approved implementation_plan khi có thể tạo surface hợp lệ với cách dùng đã duyệt trong PRE. Scaffold giúp PRE tham chiếu symbol thật và có thể đỏ ở **assertion** (`behavioral_mismatch`); không bảo đảm neutral return luôn tạo được expected-red.

## 2. Mục tiêu / Không mục tiêu

Mục tiêu:

- **G1:** Stage `PREPARE_CODEBASE` (implementer-owned, không approval riêng — kế thừa approval của plan) trong 3 workflow có đường initial implementation.
- **G2:** Routing có điều kiện theo khai báo của planner: vào stage khi có surface mới cần scaffold hoặc required existing-scaffold reconciliation theo 4.2a; chỉ giữ đường `approved → PRE` khi không còn required reconciliation/preparation.
- **G3:** Manifest chuẩn `codebase_preparation_manifest` (JSON, canonical, 1 file 1 format) trong evidence directory.
- **G4:** PRE snapshot chụp **sau** preparation; chỉ khi preparation hợp lệ đã chạy mới thu hẹp `planned_missing_contract` theo manifest/declaration hiện hành. Nhánh không preparation giữ rule legacy.
- **G5:** IMPLEMENTATION nhận scaffold và fill behavior; handoff giữ **delta từng dispatch**, orchestrator tổng hợp delta production toàn workflow cho TESTING/review từ baseline tin cậy trước preparation; public surface chỉ đổi qua plan revision.

Không mục tiêu:

- Không mở stage-clock SLO / dispatch-return guard cho stage mới (giữ non-goal cũ của stage-return guard: không theo dõi implementer). Giữ nguyên `check_stage_clock.py`, `check_dispatch_return.py`; dispatch role-state validator phải nhận stage mới.
- Không thêm planning-loop từ preparation (surface không suy dẫn được → `gaps[]` trong manifest; plan thiếu thật sự do PRE tự phát hiện qua `spec_or_scope_change_required` sẵn có).
- Không thêm preparation topology cho `wf_code_review` (không có đường initial implementation); header/template của workflow này vẫn phải theo global definition version 4.
- Không đổi semantics `baseline_ready`, `tests_passed`, evidence rules, micro-tier.

## 3. Quyết định thiết kế đã chốt (2026-10-25)

| # | Quyết định | Lý do |
|---|---|---|
| D1 | 3 workflow (feature/bug/quick), routing **có điều kiện** qua `preparation_targets` do planner khai báo trong `implementation_plan` | Không tốn dispatch khi không cần scaffold (đúng hướng cắt ceremony của backlog 2026-10-24); bug/quick hầu như không cần surface mới |
| D2 | **Không** mở stage-clock + dispatch-return guard cho stage mới | Theo non-goal đã ghi của stage-return guard (implementer stages); giữ scope thay đổi tối thiểu |
| D3 | Chỉ tạo stub khi return/object hợp lệ với type, constructor invariants và approved PRE usage; không tự thêm business logic | Neutral null/zero/empty có thể gây runtime error hoặc vi phạm non-null contract. Không khả thi → gap hoặc blocker; runtime error không bao giờ là expected-red |
| D4 | Bump global `workflow_definition_version` 3 → 4 cho cả 4 workflow, kèm migration rule | Validator kiểm tra mọi header/template theo cùng constant; chỉ 3 workflow đổi topology. Nonterminal record cũ bị block đến khi migrate |
| D5 | Manifest là artifact duy nhất của stage, nằm tại `<workflow_id>-evidence/codebase-preparation.json` | Theo rule single-canonical-artifact; evidence dir đã là nơi workflow artifacts sống |
| D6 | Missing declaration legacy hoặc declaration rỗng hợp lệ → PRE trực tiếp; malformed → clarification/planning, không coi là no preparation | Giữ tương thích plan cũ mà không để declaration sai âm thầm bỏ qua stage; planner normalize khi revise |
| D7 | Handoff từng dispatch giữ delta thực; orchestrator tổng hợp workflow delta bằng baseline/ref có provenance | `dispatch_assurance.handoff_ok` yêu cầu `impact_handoff.changed_files` bằng changed paths thực của dispatch; aggregate không được nhét vào handoff này |

## 4. Thiết kế chi tiết

### 4.1 Topology — mỗi workflow (feature/bug/quick)

**States table** — thêm dòng giữa `PLAN_REVIEW` và `PRE_IMPLEMENT_TESTING`:

```
| `PREPARE_CODEBASE` | `implementer` | — | — |
```

**Section mới:**

```markdown
### `PREPARE_CODEBASE`

Build the approved plan's new production surfaces (files, classes, methods, DTOs,
routes, schemas) as an importable, callable scaffold when valid stubs support the
approved PRE usage without business logic. Record infeasible targets as gaps or
blockers. Prototype context only: never behavioral evidence or a behavior claim.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `codebase_preparation_manifest`, `compile_validation`
- **Allowed events:** `codebase_prepared`, `preparation_blocked`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`
```

(quick dùng metadata keys của workflow mình — chỉ `constraints`, `notes`.)

**Transitions mới/sửa:**

| From | Event | Guard | To |
|---|---|---|---|
| `PLAN_REVIEW` | `approved` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_preparation_targets_declared` | `PREPARE_CODEBASE` |
| `PLAN_REVIEW` | `approved` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_no_preparation_targets_declared` | `PRE_IMPLEMENT_TESTING` |
| `PREPARE_CODEBASE` | `codebase_prepared` | `scaffold_manifest_recorded_and_created_surfaces_match_approved_plan_and_all_targets_accounted_for_and_compile_evidence_valid` | `PRE_IMPLEMENT_TESTING` |
| `PREPARE_CODEBASE` | `preparation_blocked` | `preparation_blocker_recorded_with_resume_target` | `BLOCKED` |
| `BLOCKED` | `resume_codebase_preparation` | `preparation_blocker_resolved_and_resume_target_is_prepare_codebase` | `PREPARE_CODEBASE` |

**Chỉnh thêm:**

- `### BLOCKED`: thêm `resume_codebase_preparation` vào Allowed events (3 workflow).
- Header `schema_version: 3` → `4`; template `workflow_definition_version: 4` cho **cả 4 workflow**. Chỉ 3 workflow preparation thêm `artifacts.codebase_preparation_manifest: null`; `wf_code_review` chỉ đổi 2 metadata version, giữ topology và artifact slots.
- `runtime-state.schema.json`: thêm `"PREPARE_CODEBASE"` vào enum `current_state` + `previous_state`.

Không có planning-loop trực tiếp từ preparation: scaffold target chưa dựng được phải có `gaps[]`. Partial/no-scaffold vẫn phát `codebase_prepared` khi mỗi target được account bởi scaffold entry, gap hoặc completed approved reconciliation disposition có reference trong existing report/history; các entry đã tạo match plan và compile/import hiện trạng pass. Removed target đã cleanup hợp lệ không cần còn surface/signature và không trở thành missing-contract gap. Không yêu cầu mọi target có scaffold. Với zero entries, require `no_scaffold_rationale` cho infeasible targets hoặc cleanup-only không cần scaffold; không được claim compile của symbol chưa tồn tại. Compile/environment failure, baseline/ownership không tin cậy hoặc mutation cần quyết định vượt scope → `preparation_blocked`. PRE dùng readiness legacy cho gap hợp lệ và route `spec_or_scope_change_required` khi cần sửa spec/scope.

**Declaration routing (cùng một nghĩa trong planner, guards và orchestrator):**

- Missing declaration trên supplied/legacy plan → no preparation; giữ nguyên PRE classification cũ. Không coi manifest từ revision trước là preparation của revision hiện tại.
- `preparation_targets: []` hợp lệ, có `no_preparation_rationale` trên plan mới/revised → PRE trực tiếp khi không còn required reconciliation theo 4.2a. Legacy explicit empty được đọc theo rule no preparation, không bắt normalize hồi tố, nhưng không bypass cleanup đã xác định là bắt buộc.
- Nonempty list hợp lệ → preparation; mỗi scaffold target có stable `surface_id`, path/symbol/kind, approved signature/shape và task/approved PRE obligation refs đủ xác định usage. Existing-scaffold reconciliation target dùng surface ID/path của history, approved disposition/scope và task/report refs theo 4.2a; removed target không cần khai báo signature cho surface sẽ không còn tồn tại. Không bịa signature hoặc behavior.
- Sai type, null thay list, target thiếu thông tin bắt buộc, ID trùng hoặc declaration mâu thuẫn rationale → malformed; giữ approval chưa dispatch và trả clarification/planner revision theo luồng sẵn có. Không fallback PRE và không cần thêm state/event để tự sửa plan.

### 4.2 `TESTING_CONTRACT.md` — section mới + chỉnh additive

Section mới `## Codebase preparation stage (PREPARE_CODEBASE)` đặt ngay trước `## Two-Phase Testing Contract`:

- **Entry:** `PLAN_REVIEW --approved-->` với nonempty `preparation_targets` hợp lệ trong approved `implementation_plan`; routing missing/empty/malformed theo 4.1.
- **Ownership & boundary:** implementer, class `approved_production` (`write_intent: production`, `baseline_required: true`), mutation hoàn toàn trong approved production scope. Không viết test artifact/fixture (tester-owned), không thêm dependency ngoài plan.
- **Scaffold rules (D3):** public surface (tên, signature, shape) theo approved plan. Chỉ dùng neutral return/object khi hợp lệ với type/non-null contract, constructor invariants và approved PRE usage (import, construction, invocation). Không dùng null chỉ vì compile được; không bịa business logic hay giá trị nghiệp vụ để ép assertion-red. Nếu không có stub hợp lệ trong scope, ghi gap và lý do; dùng blocker khi không thể tiếp tục an toàn. Không chủ động raise từ stub. Compile/import hiện trạng phải pass và trả `compile_validation` (`mode: executed`), ghi rõ phần đã/không được kiểm tra. Runtime exception/null dereference không bao giờ được đổi nhãn thành `expected_red`; chỉ failed assertion của approved expectation mới có thể là `behavioral_mismatch`.
- **Manifest shape:**

```yaml
codebase_preparation_manifest:   # persisted as <workflow_id>-evidence/codebase-preparation.json
  workflow_id: <id>
  implementation_plan_ref: <approved plan path>
  # Pin revision/content identity in the report/evidence refs; path alone is not freshness.
  entries:
    - surface_id: <stable id>
      path: <workspace-relative path>
      symbol: <class/method/DTO name>
      kind: file | class | method | dto | route | schema
      task_ids: []
      signature: <approved signature/shape>
  gaps:                          # declared targets missing or infeasible to scaffold safely
    - surface_id: <declared target id>
      path_or_symbol: <target>
      reason: <why not scaffolded or why approved usage is infeasible>
  no_scaffold_rationale: null    # non-null for zero entries: infeasible scaffolds or cleanup-only, no scaffold required
  compile_validation_ref: <reference>
```

- **PRE integration:** `pre_test_execution_plan.source_snapshot_ref` chụp **sau** preparation; PRE handoff kèm manifest + approved revision identity. Chỉ khi preparation run/manifest hợp lệ và match revision hiện hành, `planned_missing_contract` mới giới hạn ở declared target thực sự thiếu, được account trong `gaps[]`; thiếu chưa được account phải reconcile manifest trước gate. Nếu chưa chạy preparation (missing/empty declaration, legacy hoặc record migrate không retrospective scaffold), giữ nguyên rule `planned_missing_contract` cũ. Manifest stale/malformed không cho phép áp rule mới hay giả vờ đã chạy; repair/reconcile trước dispatch. Partial/no-scaffold không tự block `baseline_ready` nếu mọi obligation có readiness classification hợp lệ; runtime errors vẫn là gap/blocker, không phải expected-red. `baseline_ready` và zero-obligation rationale giữ nghĩa hiện có.
- **IMPLEMENTATION integration:** implementer đọc manifest, fill behavior; public surface chỉ đổi qua plan revision path. `changed_files`/`impact_handoff` và assurance `changed_paths` luôn là **delta dispatch hiện tại**, kể cả preparation; scaffold file không đổi ở IMPLEMENTATION không được thêm vào handoff này. Orchestrator xây **delta production toàn workflow** cho POST selection/review bằng so sánh current workspace với baseline tin cậy ngay trước preparation, kết hợp các accepted preparation/implementation reports, gồm add/modify/delete và symbols/consumers còn hiệu lực; không chỉ union tên file, phải loại net-reverted changes và delta user có trước baseline. Nhánh không preparation dùng baseline trước IMPLEMENTATION theo convention hiện có.
- **Provenance/storage:** giữ baseline status/diff + content hashes (kể cả relevant dirty/untracked paths) theo `DISPATCH_CONTRACT.workspace_baseline_ref`, ở evidence directory và existing dispatch/boundary records. Report implementation hiện hành tham chiếu baseline/ref bất biến trước preparation, accepted stage handoffs và factual aggregate context trong report/notes; `test_execution_plan.source_change_ref` trỏ report này, `verification_handoff` mang aggregate delta cho tester/reviewer. Không thêm runtime slot, aggregator tool hoặc sửa `dispatch_assurance.handoff_ok`. Baseline theo revision history phải được giữ để nhận diện scaffolds còn tồn tại sau replan; snapshot sau scaffold không thay baseline toàn workflow. Không phân biệt được user/interleaved mutations với agent delta → record gap/block, không nhận scope verification đã pass.
- **Events:** `codebase_prepared` không phải evidence, không raise coverage counter, không đổi `baseline_ready` semantics. Blocker → `BLOCKED` với `execution.blocker.resume_target: PREPARE_CODEBASE`, resume bằng `resume_codebase_preparation`.

Chỉnh các chỗ hiện có (additive, giữ nguyên byte pinned markers):

1. Two-Phase **Routing** bullet 1: sau câu pinned "Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation." thêm câu về nhánh điều kiện preparation.
2. Câu "Early preparation..." (Verification handoff and evidence routing): tách rõ production-surface preparation (nay có state riêng) khỏi tester reproducer/preparation early support.
3. Section "Single canonical report artifact": thêm `codebase_preparation_manifest` JSON vào danh sách slot 1-file-1-format; thời điểm tạo evidence dir mở rộng.
4. Section "### Definition-version resume and migration": current version 3 → 4 áp **cả 4 workflow**; preserve approval/history/artifacts/blockers/correlation/timestamps, bump version và append đúng 1 migration history entry, validate record; idempotent khi đã migrate. Chỉ 3 workflow preparation thêm manifest slot `null` nếu thiếu; `wf_code_review` không thêm stage/slot. Preserve các v3 fields; record cũ hơn bổ sung missing template fields theo policy hiện có. Terminal records vẫn readable, không auto rewrite. Record trước approval đi topology mới; record PLAN_REVIEW routing theo declaration; record đã trong PRE/IMPLEMENTATION/TESTING/review không retrospective preparation (giữ legacy PRE handling phù hợp); remediation approval vẫn REMEDIATION.

### 4.2a Reconcile sau PRE → PLANNING → approval → preparation

- Khi PRE trả `spec_or_scope_change_required`, planner revise approved artifacts và declaration, giữ stable target IDs khi cùng surface. Orchestrator kiểm tra approval scope của revision trước mọi production cleanup; không tự cho rằng approval cũ bao gồm xóa scaffold.
- Trước preparation tiếp theo, inventory existing scaffold theo manifest/report/boundary evidence của lần trước và actual content. So sánh targets giữ nguyên, đổi signature/path và bị loại; phân biệt agent-owned delta với preexisting hoặc concurrent user edits. Dùng lại surface còn đúng; không blind overwrite hoặc delete file chỉ vì không còn trong declaration.
- Cleanup/replacement chỉ do implementer làm khi approved revised scope bao gồm thao tác đó, với baseline mới trước dispatch và bảo toàn unrelated user content. Không đủ ownership/scope → blocker/clarification; khi target bị loại nhưng scaffold còn ảnh hưởng production, không lờ đi khỏi aggregate.
- Ghi reconciliation/approval/baseline refs và target disposition trong existing report/history. Canonical manifest được refresh tại cùng path cho revision hiện hành; giữ previous acceptance/manifest identity và disposition cần thiết trong report/history + boundary evidence (không tạo format twin). Fresh PRE plan/source/test snapshots sau reconciliation; prior PRE evidence không mặc nhiên hợp lệ, áp freshness rules hiện có.
- Nếu revised plan không còn surface mới nhưng còn bắt buộc cleanup/replacement scaffold, planner giữ explicit preparation/reconciliation target gắn existing surface ID + approved cleanup scope để approval vẫn route implementer-owned PREPARE_CODEBASE; mục tiêu reconciliation này là ngoại lệ có bằng chứng cho rule chỉ scaffold surface mới, không mở rộng business scope. Chưa đủ quyết định/authorization → giữ blocked/planning handling hiện có, không dùng empty declaration để bypass production work. Chỉ route PRE trực tiếp với empty/missing declaration sau khi xác minh không còn required cleanup hoặc cleanup đã hoàn thành qua implementer với compile/boundary evidence hợp lệ. Manifest cũ không kích hoạt narrowing cho revision chưa preparation hợp lệ.

### 4.3 Contracts khác

- **ORCHESTRATOR.md:** loading table dòng TESTING_CONTRACT thêm điều kiện "entering codebase preparation (`PREPARE_CODEBASE`)"; operating loop mô tả fork/declaration validation, reconciliation và aggregate delta/provenance trước POST/review.
- **implementer.md:** section mới `## Codebase preparation profile (PREPARE_CODEBASE)`; intake manifest/revision, valid-stub feasibility, reconciliation và report baseline/aggregate references ở IMPLEMENTATION; bảo toàn rule handoff current-dispatch delta.
- **tester.md:** PRE scaffold intake + legacy/prepared classification split, partial/no-scaffold readiness, runtime-error handling và freshness sau replan (giữ pinned text).
- **DISPATCH_CONTRACT.md:** preflight `For PREPARE_CODEBASE`: approved target/task refs, implementer production boundary, trustworthy baseline trước preparation, existing scaffold ownership và compile requirements; postflight giữ per-dispatch assurance semantics; ghi reference chain cho aggregate theo 4.2.
- **planner.md + PLANNING_CONTRACT.md:** khai báo `preparation_targets[]` / `no_preparation_rationale` theo 4.1 trong implementation_plan; surface **mới** mà approved PRE obligations tham chiếu, hoặc explicit existing-scaffold reconciliation target theo 4.2a khi cleanup/replacement bắt buộc; readiness check phân biệt missing/empty/malformed, revision có scaffold cũ phải xác định retention/cleanup scope và không route empty declaration khi required cleanup chưa xong.
- **WORKFLOW.md ×3:** diagram fork sau approved; Agents bullet implementer; Key Gates.

### 4.4 Validators

**`validate_workflow_contracts.py`:**

1. `PRE_ROWS_BY_WORKFLOW` (feature/bug/quick): row `PLAN_REVIEW/approved → PRE` thêm fragment `no_preparation_targets_declared`; thêm 5 pinned row mới.
2. Carve-outs trong `validate_transitions`: implementer allowed_targets thêm `PRE_IMPLEMENT_TESTING` khi source là `PREPARE_CODEBASE`; cho `PLAN_REVIEW → PREPARE_CODEBASE` qua rule "follow PRE"; exempt `PREPARE_CODEBASE` khỏi rule route-to-TESTING.
3. Check ownership mới: implementer-owned, non-approval, non-terminal; events ⊆ `{"codebase_prepared", "preparation_blocked"}`; `codebase_prepared` → tester-owned; `resume_codebase_preparation` chỉ BLOCKED → PREPARE_CODEBASE; BLOCKED khai báo event; wf_code_review không có state này.
4. `validate_runtime_template`: workflow có `PREPARE_CODEBASE` phải expose `artifacts.codebase_preparation_manifest`.

**`validate_runtime_state.py`:** `WORKFLOW_DEFINITION_VERSION = 3 → 4`.

**`validate_subagent_dispatch.py`:** thêm `PREPARE_CODEBASE` vào `STATES["implementer"]`; giữ approval/artifact/task/mutation boundary checks hiện có và reject wrong role-state pairing. Không mở stage-clock/dispatch-return. `dispatch_assurance.py` giữ nguyên production code; acceptance test chứng minh stage mới đi được preflight/prepare/bind/accept với per-dispatch delta.

**Migration thực tế:** re-inventory `orchestration/runtime/*.json` read-only khi triển khai; inventory cũ không chứng minh trạng thái lúc đó. Nonterminal definition cũ của bất kỳ workflow nào → block resume đến khi explicit migration theo 4.2-4; không tự mutate runtime records trong task này.

### 4.5 Tests

- **`test_workflow_lifecycle_smoke.py`:** sửa 3 happy path + PRE replan path, chọn `target="PRE_IMPLEMENT_TESTING"` cho no-preparation approval; route declared targets và block/resume. Harness chọn target/guard không tự chứng minh declaration parsing; mapping/check phải chứng minh routing semantics và invalid declaration được reject trước dispatch.
- **`test_contract_validators.py`:** giữ fixture VP-002 khớp no-preparation row; negative pins/guard/owner/slot/event, partial/no-scaffold gate cho phép gaps (không yêu cầu all scaffolded), declaration/classification/reconciliation contract text và metadata-only `wf_code_review` compatibility.
- **`test_runtime_state_schema.py`:** version 4 cho cả 4 workflow; enum/slot chỉ 3 workflow; nonterminal migration và terminal history behavior.
- **`test_validate_subagent_dispatch.py`:** approved implementer PREPARE dispatch passes; wrong role, thiếu approval/task/artifact vẫn reject.
- **`test_dispatch_assurance.py`:** acceptance với scaffold-only file đã được tạo/accepted ở preparation nhưng không đổi ở IMPLEMENTATION; IMPLEMENTATION handoff chỉ chứa actual dispatch delta nên accept passes. Aggregate report/handoff context tham chiếu baseline trước preparation phải chứa scaffold-only file lẫn implementation changes và loại dirty tracked/untracked user changes; thêm case aggregate nhét vào per-dispatch changed_files bị reject. Test đây chứng minh local assurance/report contract, không claim live orchestrator đã aggregate.

## 5. Ràng buộc bất biến khi sửa

- **Pinned markers** (`validate_agent_contracts.py` TWO_PHASE_MARKERS): 17 chuỗi trong `tester.md`, 3 trong `implementer.md`, 7 trong `TESTING_CONTRACT.md` (đặc biệt câu "Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation." và heading "### Definition-version resume and migration") — giữ nguyên byte, chỉ thêm text mới xung quanh.
- Guard fragments của PRE rows hiện có không đổi ngữ nghĩa (row approved→PRE chỉ **thêm** fragment điều kiện).
- `runtime_schema_version` stays 1. `ORCHESTRATOR.md` giữ catalog table shape + 5 contract link ghim.
- `impact_handoff.changed_files` = per-dispatch actual changed list theo assurance; aggregate chỉ ở orchestrator report/verification context. Baseline trước preparation và accepted report refs có provenance, loại preexisting user changes; không thay bằng Git HEAD khi workspace dirty.
- Prepared-only narrowing của `planned_missing_contract` không ảnh hưởng legacy/no-preparation. Missing/empty hợp lệ khác malformed; partial/no-scaffold phải account mọi target và compile hiện trạng, không giả assertion-red.
- Replan không trao ownership scaffold/user content mới; cleanup cần nằm trong revised approval. Giữ history/reference chain và refresh manifest/PRE snapshots.
- Không đụng: `check_stage_clock.py`, `check_dispatch_return.py`, `dispatch_assurance.py`, `wf_code_review` ngoài header/template version, `orchestration/runtime/*.json`, dormant partition/Jev machinery.

## 6. Workstreams và thứ tự commit dự kiến (chưa thực hiện)

1. `docs(plans): revise prepare-codebase stage plan after review` (WS0 — chỉ file này, chỉ commit khi user yêu cầu).
2. `feat(orchestration): add conditional preparation contracts and version 4 workflow routing` (WS1/WS2 — atomic contracts + 3 topology/schema/WORKFLOW changes + all-4 metadata/version constant + dispatch allowlist; cập nhật trực tiếp fixtures/checks bị ảnh hưởng trong cùng commit, tránh contract/validator mismatch trung gian).
3. `test(orchestration): verify preparation compatibility and assurance delta provenance` (WS3 — các negative/edge/assurance regression còn lại, sau khi core integration/checks pass).

User đã duyệt triển khai trong yêu cầu hiện tại; chưa có quyền tự commit. Khi triển khai, tester capture baseline **trước edit** cho đúng selected existing method IDs với command, exit code, snapshot, exact failure IDs + assertion/error reason; không dùng con số “30 failures” làm waiver. Mọi task test mới/sửa phải pass; existing failures chỉ được đánh dấu preexisting nếu exact ID + reason match baseline trên unchanged relevant inputs. Failure mới/đổi reason hoặc relevant input đổi cần investigate/remediate, không chấp nhận vì tổng count không tăng.

Verification mapping dự kiến (VP IDs ổn định; IDs method mới là proposal, tester phải author/resolve trước chạy, không claim đã tồn tại):

| Case | Obligation / expected result | Exact executable selection / evidence |
|---|---|---|
| VP-PREP-01 | Legacy missing/valid empty → PRE; valid nonempty → preparation → PRE; malformed không dispatch | Existing `test_workflow_lifecycle_smoke.WorkflowLifecycleSmokeTests.test_feature_happy_path_reaches_completed`, `test_bug_full_planning_happy_path_reaches_completed`, `test_quick_update_direct_context_happy_path_reaches_completed`; proposed same class `test_preparation_declaration_routing` (3 workflows + malformed/empty/missing subcases); contract assertions for orchestrator declaration validation |
| VP-PREP-02 | Block/resume và partial/no-scaffold gate account targets; không invent behavior hoặc nhận runtime error là expected-red | Proposed `test_workflow_lifecycle_smoke.WorkflowLifecycleSmokeTests.test_preparation_blocked_and_resumed`; proposed `test_contract_validators.ContractValidatorTests.test_preparation_manifest_and_pre_readiness_contract` (valid-stub usage, partial/zero entries + rationale, prepared-only narrowing, legacy compatibility) |
| VP-PREP-03 | Version 4 mọi template/header; PREPARE enum/slot chỉ 3 workflows, code-review topology giữ nguyên; migration preserve history | Existing `test_runtime_state_schema.PreImplementTestingSchemaTests.test_vp001_all_templates_have_workflow_definition_version_3` đổi assertion/name sang `_4` (baseline ghi old→new identity); existing same class `test_vp009a_terminal_legacy_record_without_definition_version_is_valid`, `test_vp009d_migrated_record_validates_and_preserves_fields`; proposed same class `test_preparation_schema_and_all_workflow_v4_migration` |
| VP-PREP-04 | Approved implementer preparation được dispatch; wrong role/missing approval/artifact/task reject | Existing `test_validate_subagent_dispatch.DispatchTests.test_valid_implementer`, `test_wrong_role_state`, `test_approval_missing`, `test_missing_spec`, `test_unknown_task`; proposed same class `test_valid_prepare_codebase_implementer` |
| VP-PREP-05 | Per-dispatch assurance accept không chứa unchanged scaffold; workflow aggregate có scaffold + implementation delta và loại user changes; cumulative dispatch handoff reject | Existing `test_dispatch_assurance.AssuranceTests.test_postflight_tracks_real_delta_and_preserves_dirty_baseline`; proposed same class `test_preparation_then_implementation_preserves_dispatch_delta_and_aggregate_refs` |
| VP-PREP-06 | PRE→planning→approval reconcile unchanged/changed/removed scaffold; cleanup-only giữ preparation target đến completed approved disposition, zero-entry rationale hợp lệ, không tạo missing-contract gap; fresh manifest/snapshot/history | Existing `test_workflow_lifecycle_smoke.WorkflowLifecycleSmokeTests.test_feature_spec_change_from_pre_routes_through_planning_and_back`; proposed same class `test_preparation_revision_requires_no_pending_preparation_for_direct_pre` (topology-only direct-PRE guard; cleanup/freshness evidence belongs to the bounded real-agent pilot); proposed `test_contract_validators.ContractValidatorTests.test_preparation_revision_requires_ownership_and_cleanup_scope` |
| VP-PREP-07 | Pins/ownership/guard/slots + bypass protection đúng; existing checks không drift | Existing `test_contract_validators.ContractValidatorTests.test_workflow_contract_validator_accepts_current_contract_tree`, `test_agent_contract_validator_accepts_current_contract_tree`, `test_workflow_validator_rejects_plan_review_approval_bypassing_pre`, `test_workflow_validator_rejects_implementer_bypassing_testing`, `test_workflow_validator_rejects_schema_version_other_than_definition_version`; proposed same class `test_preparation_contract_rejects_pin_owner_slot_and_event_drift` |

Tester dùng exact method IDs tương ứng selected VP/current delta, ghi expected/resolved/executed IDs và matching snapshots theo scoped runner hiện có. Chạy selected core checks sau atomic change; regression chỉ chọn khi mapped input/surface đổi. Ví dụ selector chuẩn (không full-file discovery):

```bash
python -m unittest test_validate_subagent_dispatch.DispatchTests.test_valid_prepare_codebase_implementer -v
```

Ví dụ yêu cầu working directory `.agents/tests` và repo/tool prerequisites đã resolve; method mới phải tồn tại trước execution. Adopted final evidence dùng execution group/scoped runner của repository, không chỉ command minh họa. Từng validator là standalone check, không gán nhầm method-level coverage:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
```

## 7. Acceptance criteria

- 4 standalone validators pass; mọi selected task tests mới/sửa pass với exact IDs/mapping và snapshots. Existing failure chỉ reuse classification khi có baseline exact ID + reason hợp lệ; không có failure mới hoặc changed failure bị bỏ qua.
- VP-PREP-01..07 có evidence; smoke đi cả 2 nhánh approval, invalid declaration, block/resume, partial/no-scaffold và revision reconciliation. Static checks chỉ chứng minh local wiring/contract; live pilot là watch-item riêng.
- Pinned markers byte-identical (validator đảm nhiệm).
- Diff xác nhận chỉ `validate_subagent_dispatch.py` thay trong các dispatch/clock guard; `dispatch_assurance.py` nguyên vẹn; `wf_code_review/state-model.md` chỉ 2 version metadata, topology/schema/WORKFLOW nguyên vẹn; runtime records không đổi.

## 8. Rủi ro và giảm thiểu

- **Hai row cùng event `approved`** → harness yêu cầu `target=` (hỗ trợ sẵn); orchestrator đánh giá guard như fork `design_required/design_not_required` vốn đã idiomatic.
- **Conditional approval predicates** (`preparation_targets_declared` và `no_preparation_targets_declared`) — validator kiểm tra từng route khớp theo exact `_and_` token: có predicate kỳ vọng và không có predicate đối nghịch; duplicate đúng không thể che route sai hoặc contradictory.
- **Scaffold-only file bị POST bỏ sót hoặc assurance reject** → handoff luôn per-dispatch; orchestrator aggregate từ trustworthy baseline trước preparation + accepted reports, không mutate `handoff_ok`. Dirty/untracked user changes và net reversions phải được phân biệt, provenance thiếu thì block.
- **Neutral return gây runtime error** → type/constructor/approved usage phải hợp lệ; infeasible target ghi gap/blocker, không tự thêm business logic. Assertion-red chỉ là kết quả có thể có; không bảo đảm bằng null/zero.
- **Declaration thiếu hoặc sai** → missing legacy/valid empty mới no preparation; malformed cần clarification/planning. Rule narrowing chỉ áp sau valid preparation của current approved revision; không khóa legacy plan khỏi readiness.
- **Replan bỏ/đổi target nhưng scaffold còn trên disk** → reconcile ownership + explicit cleanup approval, giữ referenced history, refresh manifest/PRE snapshots; không blind overwrite/delete hoặc quên scaffold còn ảnh hưởng production.
- **Global version bump ảnh hưởng code review** → metadata v4 và migration policy bao cả 4 workflow, code-review topology nguyên vẹn. Nonterminal record cũ block đến explicit migration; re-inventory tại thời điểm triển khai.
- **Static routing/contract tests không chứng minh agent tuân thủ** → evidence giới hạn local validator/assurance; first live workflow cần inspect routing, manifest, classification và aggregate references trước claim runtime behavior.

## 9. Trạng thái thực thi

Đã approved for implementation theo yêu cầu user hiện tại; orchestration sử dụng package 4 file đã liên kết phía trên. Chưa claim implementation/testing/review hoàn tất và không tự commit; execution log phải tham chiếu exact check IDs/evidence thực.

### Watch-items cho workflow thật đầu tiên

- Planner xuất declaration hợp lệ + approved PRE usage; missing legacy/empty/malformed được route đúng, không dùng stale manifest.
- PRE dùng fresh post-preparation snapshot, valid stubs hỗ trợ usage; runtime errors không masquerade expected-red. Partial/no-scaffold và legacy readiness giữ đúng rule, không đặt mục tiêu số `planned_missing_contract` bằng zero.
- Preparation và IMPLEMENTATION handoffs chỉ chứa actual dispatch delta; aggregate report/verification_handoff vẫn chứa scaffold-only file còn hiệu lực và loại preexisting user delta, với baseline/report refs kiểm chứng được.
- PRE→planning→approval reconcile retained/changed/removed scaffold, scope cleanup và user edits; manifest/snapshots được refresh nhưng retained provenance/history vẫn đọc được.
- Migration v4 không thay code-review topology; current nonterminal state validate trước resume.
