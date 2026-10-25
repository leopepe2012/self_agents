# PREPARE_CODEBASE implementation plan

Approved for implementation by the current user request on 2026-10-25. This approval authorizes the reviewed scope and test work; it does not claim completion or authorize a commit.

References: [spec](spec.md), [tasks](tasks.md), [verification plan](verification-plan.md), [source decisions](../2026-10-25-prepare-codebase-stage-plan.md).

## Change map

| Change | Action / verified target | Intended outcome | Requirements |
|---|---|---|---|
| CHG-001 | Modify `.agents/orchestration/contracts/{TESTING_CONTRACT,DISPATCH_CONTRACT,PLANNING_CONTRACT}.md`, `.agents/orchestration/ORCHESTRATOR.md`, `.agents/agent_instructions/{planner,implementer,tester}.md` | Conditional preparation, valid-stub/manifest/readiness/reconciliation policy and existing report/baseline reference chain; no aggregate delta in per-dispatch handoff | REQ-001, REQ-002, REQ-004, REQ-005, REQ-006, REQ-007 |
| CHG-002 | Modify `.agents/orchestration/{wf_feature_development,wf_bug_resolving,wf_quick_update}/{state-model.md,runtime-state.schema.json,WORKFLOW.md}` | Preparation state, conditional approval, prepared/blocked/resume transitions, matching schema slot/enum and workflow docs | REQ-001, REQ-002, REQ-003, REQ-007 |
| CHG-003 | Modify `.agents/orchestration/wf_code_review/state-model.md` header/template only; `.agents/scripts/validate_runtime_state.py` constant | Definition version 4 in every model/template; preserve code-review topology and runtime schema 1 | REQ-003, REQ-007 |
| CHG-004 | Modify `.agents/scripts/validate_workflow_contracts.py` PRE pins/transition/template checks and `.agents/scripts/validate_subagent_dispatch.py` STATES | Accept narrow preparation path and reject wrong owner/guard/pin/slot/role; existing approval/artifact/task checks remain | REQ-001, REQ-002, REQ-004, REQ-007 |
| CHG-005 | Inspect existing runtime records read-only and current report/boundary conventions | Report migration needs without mutating persisted records; pin trustworthy baseline/report references for aggregate context | REQ-003, REQ-005, REQ-006 |

No new production importable symbol is required before this package's PRE checks: existing validators, state models and temporary test fixtures expose the changed contracts. This package itself can follow the current PRE route; it does not need to use the future preparation stage to implement that stage.

```yaml
preparation_targets: []
no_preparation_rationale: Existing validator APIs and fixture surfaces support the approved PRE checks; this package has no existing preparation scaffold requiring reconciliation.
```

## Detailed retained implementation decisions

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

## 5. Ràng buộc bất biến khi sửa

- **Pinned markers** (`validate_agent_contracts.py` TWO_PHASE_MARKERS): 17 chuỗi trong `tester.md`, 3 trong `implementer.md`, 7 trong `TESTING_CONTRACT.md` (đặc biệt câu "Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation." và heading "### Definition-version resume and migration") — giữ nguyên byte, chỉ thêm text mới xung quanh.
- Guard fragments của PRE rows hiện có không đổi ngữ nghĩa (row approved→PRE chỉ **thêm** fragment điều kiện).
- `runtime_schema_version` stays 1. `ORCHESTRATOR.md` giữ catalog table shape + 5 contract link ghim.
- `impact_handoff.changed_files` = per-dispatch actual changed list theo assurance; aggregate chỉ ở orchestrator report/verification context. Baseline trước preparation và accepted report refs có provenance, loại preexisting user changes; không thay bằng Git HEAD khi workspace dirty.
- Prepared-only narrowing của `planned_missing_contract` không ảnh hưởng legacy/no-preparation. Missing/empty hợp lệ khác malformed; partial/no-scaffold phải account mọi target và compile hiện trạng, không giả assertion-red.
- Replan không trao ownership scaffold/user content mới; cleanup cần nằm trong revised approval. Giữ history/reference chain và refresh manifest/PRE snapshots.
- Không đụng: `check_stage_clock.py`, `check_dispatch_return.py`, `dispatch_assurance.py`, `wf_code_review` ngoài header/template version, `orchestration/runtime/*.json`, dormant partition/Jev machinery.

## 8. Rủi ro và giảm thiểu

- **Hai row cùng event `approved`** → harness yêu cầu `target=` (hỗ trợ sẵn); orchestrator đánh giá guard như fork `design_required/design_not_required` vốn đã idiomatic.
- **Conditional approval predicates** (`preparation_targets_declared` và `no_preparation_targets_declared`) — validator kiểm tra từng route khớp theo exact `_and_` token: có predicate kỳ vọng và không có predicate đối nghịch; duplicate đúng không thể che route sai hoặc contradictory.
- **Scaffold-only file bị POST bỏ sót hoặc assurance reject** → handoff luôn per-dispatch; orchestrator aggregate từ trustworthy baseline trước preparation + accepted reports, không mutate `handoff_ok`. Dirty/untracked user changes và net reversions phải được phân biệt, provenance thiếu thì block.
- **Neutral return gây runtime error** → type/constructor/approved usage phải hợp lệ; infeasible target ghi gap/blocker, không tự thêm business logic. Assertion-red chỉ là kết quả có thể có; không bảo đảm bằng null/zero.
- **Declaration thiếu hoặc sai** → missing legacy/valid empty mới no preparation; malformed cần clarification/planning. Rule narrowing chỉ áp sau valid preparation của current approved revision; không khóa legacy plan khỏi readiness.
- **Replan bỏ/đổi target nhưng scaffold còn trên disk** → reconcile ownership + explicit cleanup approval, giữ referenced history, refresh manifest/PRE snapshots; không blind overwrite/delete hoặc quên scaffold còn ảnh hưởng production.
- **Global version bump ảnh hưởng code review** → metadata v4 và migration policy bao cả 4 workflow, code-review topology nguyên vẹn. Nonterminal record cũ block đến explicit migration; re-inventory tại thời điểm triển khai.
- **Static routing/contract tests không chứng minh agent tuân thủ** → evidence giới hạn local validator/assurance; first live workflow cần inspect routing, manifest, classification và aggregate references trước claim runtime behavior.

## Revision routing and dependent fixtures

The existing `plan_revision_ready` shortcut back to PRE is valid only when no preparation/reconciliation production work remains. If the revision needs new scaffold or required reconciliation/cleanup, use the existing full planning/approval route into conditional preparation, even when expected behavior is unchanged; retain the current shortcut guard pins and qualify its orchestration policy rather than silently bypassing implementer ownership.

A global version constant can reach directly dependent fixture literals outside the five initially mapped test modules. Tester must identify exact neighboring IDs/files and failure reasons, report their direct dependency, and obtain orchestrator-scoped assignment for the necessary fixture synchronization; do not leave a changed-input failure as preexisting, broaden discovery, or make unrelated assertions conform to current code.

## Handoff and ordering

TASK-001 establishes baseline before any production edit. Implementer owns CHG-001..005 in one coordinated mutation scope (TASK-002 then TASK-003); contracts, model versions, validators and changed fixtures must agree before validation is claimed. Tester alone edits test artifacts. No partial intermediate production state is completion evidence. Test mappings and executable selection belong only to verification-plan.md.

Prefer one coherent core integration commit boundary if a commit is later requested; never commit an inconsistent half of the definition-version/model/validator update. No commit is authorized now. Rollback, if needed, is a scoped reversal of these task changes preserving unrelated edits and all evidence; never reset the workspace or rewrite existing runtime records.
