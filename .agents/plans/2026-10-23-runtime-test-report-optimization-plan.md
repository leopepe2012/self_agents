# Runtime test-report optimization plan

- **Ngày:** 2026-10-23
- **Trạng thái:** Đã triển khai toàn bộ WS1–WS6 (2026-10-23) — xem log thực thi ở §9
- **Nguồn:** Review cơ chế viết report runtime của sub-agent `tester` (phiên 2026-10-23)
- **Phạm vi:** `.agents/agent_instructions/tester.md`, `.agents/orchestration/contracts/TESTING_CONTRACT.md`, `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`, script/tooling mới trong `.agents/scripts/`, dọn một lần `.agents/orchestration/runtime/`

---

## 1. Bối cảnh và bằng chứng định lượng

Số liệu đo được trên `runtime/` ngày 2026-10-23:

| Chỉ số | Giá trị |
| --- | --- |
| Tổng file (ngoại trừ `.venv`, `__pycache__`) | 303 file / ~2.6 MB |
| Residue môi trường | `.venv` 15 MB trong `2026-10-23-portable-skill-validation-evidence/` (83% dung lượng `runtime/`) |
| File `*test-report.md` | 27 file / 324 KB (7–32 KB mỗi file) |
| Nhóm file trùng từng byte | 7 nhóm (md5 giống hệt) |
| Lặp ID trong 1 report | 6 test-ID duy nhất xuất hiện **18 lần** (bộ ba `expected/resolved/executed_test_ids` + bản trong evidence JSON được tham chiếu) |

Các lớp dư thừa đã xác định:

- **A. Bản sao trùng byte:** `2026-10-22-dispatch-assurance-test-report.md` == `cycle1-test-report.md` (20,653 B — bản không-được-tham-chiếu đã xóa trong dedupe WS5, xem §9); `cycle1-assurance-evidence.json` == `cycle1-assurance-rerun-evidence.json` (24,852 B); cùng 3 nhóm nhỏ khác (boundary-audit, dispatch envelope, selector-validation 182–183 B).
- **B. Song sinh định dạng:** cả 3 evidence-dir ngày 23-10 đều có `test-report.md` + `test-report.json` cùng nội dung. Slot `artifacts.test_report` trong runtime state trỏ vào `.json`; bản `.md` không được slot nào tham chiếu.
- **C. Lặp ba lần trong nội dung:** validator bắt buộc 3 tập `expected/resolved/executed` identical theo set, nhưng report vẫn phải liệt kê cả 3 danh sách inline, dù `evidence_ref` cạnh đó đã trỏ tới JSON chứa bộ danh sách chính xác.
- **D. Toàn bộ report của cycle thất bại được giữ lại:** report cuối đã có `failures[]` với `log_excerpt` + `evidence_refs` và evidence JSON gốc không bị ghi đè → các file `test-report-initial-failed.*`, `assertion-matrix-initial-failed.md`, `cycle<N>-test-report.md` là bản full-copy không thêm thông tin.
- **E. Residue môi trường:** `.venv` được verification-plan chủ động cấp phép ("isolated venv") nhưng không có quy tắc nào buộc ghi fingerprint thay vì giữ nguyên thư mục.
- **F. Không retention:** không có chính sách/script nào cho runtime artifacts; `runtime/` đã gitignore nên sự tích tụ vô hình.

Nguyên nhân gốc trong contract (đã đối chiếu validators):

1. Câu "preserve the original failing evidence" (`tester.md`, `TESTING_CONTRACT.md`) bị tester (LLM) diễn giải rộng thành "copy toàn bộ file report/evidence mỗi cycle".
2. Report contract yêu cầu inline 3 danh sách ID, không có quy tắc "đã có trong JSON thì tham chiếu".
3. Không quy ước nào nói định dạng nào canonical cho slot `test_report` → tester viết cả md lẫn json "cho chắc".
4. Layout evidence-dir per workflow (thực tiễn 23-10) **trái** với quy ước flat `<workflow_id>-<kind>.<ext>` duy nhất đang được ghi trong `TESTING_CONTRACT.md:259`.
5. Không chính sách retention; chỉ có quy tắc đọc "Terminal records stay readable in historical/read-only mode".

Chi phí thực tế: mỗi dispatch `implementer`/`code_reviewer`/tester redispatch phải đọc lại các report này (đốt context); các bản copy "trông như canonical" xung đột với quy tắc "Do not silently choose nearby files" của chính contract.

## 2. Mục tiêu / Không mục tiêu

**Goals:**

- **G1** — Mỗi slot report đúng **1 file canonical, 1 định dạng**: `test_report` = JSON, `pre_test_report` = Markdown (như hiện hành).
- **G2** — Report persist thu gọn theo nguyên tắc **reference-not-restate**: hết bộ ba danh sách ID inline, hết dữ liệu trùng với plan/evidence JSON.
- **G3** — Layout **evidence-dir per workflow** (`<workflow_id>-evidence/`) được codify trong contract.
- **G4** — Chính sách **retention** trong RUNTIME_CONTRACT + script `prune_runtime_artifacts.py` thủ công, terminal-only, fail-closed.
- **G5** — One-off cleanup: **chỉ dedupe file trùng byte** (theo quy tắc an toàn reference); **giữ nguyên `.venv`** theo quyết định D4 (cập nhật 2026-10-23).
- **G6** — Định lượng nghiệm thu: report persist ≤ ~6 KB/cycle (từ 20 KB+); hết twin trùng byte không-được-tham-chiếu. Dung lượng `runtime/` giữ nguyên ~18 MB do giữ `.venv`.

**Non-goals:**

- Không đổi state model, transitions, guard names/fragments.
- Không đổi evidence JSON schema của `run_scoped_tests.py` (output giữ nguyên).
- Không đổi semantics của 4 validator hiện có (chỉ thêm script mới; không thêm check mới vào validator trong đợt này).
- Không auto-prune; không đụng `.agents/backups/`; không refactor các plan/final-report docs cũ; không migrate các artifact flat cũ sang evidence-dir.

## 3. Quyết định thiết kế đã chốt (2026-10-23)

| # | Quyết định | Lựa chọn | Lý do chính |
| --- | --- | --- | --- |
| D1 | Định dạng canonical của `test_report` persist | **JSON** (cấm bản .md twin); `pre_test_report` giữ Markdown | Validators + `handoff.json` đã tiêu thụ JSON; các runtime state mới nhất đã trỏ slot vào `.json`; đổi ít contract nhất |
| D2 | Layout `runtime/` | **Evidence-dir per workflow**: `<workflow_id>-evidence/` chứa artifact + evidence; runtime state JSON giữ flat `<workflow_id>.json` | Codify thực tiễn 23-10 (tốt hơn flat); dễ nhóm, dễ prune |
| D3 | Retention | **Policy trong RUNTIME_CONTRACT + script prune thủ công** (`--dry-run` mặc định, chỉ terminal workflow, fail-closed) | Tránh rủi ro xóa evidence đang được reuse-chain tham chiếu; orchestrator chỉ gợi ý, không tự xóa |
| D4 | One-off cleanup | **Chỉ dedupe byte-identical** (quy tắc verify-references-before-delete); **giữ nguyên `.venv`** và toàn bộ file còn lại *(cập nhật 2026-10-23: bỏ bước dọn residue môi trường)* | Dọn file trùng không phá audit trail; `.venv` được người dùng giữ lại để tái sử dụng (môi trường đã có bản ghi trong `environment.json` nên không mất dấu vết) |

## 4. Ràng buộc bất biến khi sửa contract

Đã xác minh bằng đọc source validators. **Sau mỗi lần sửa contract phải chạy lại `validate_agent_contracts.py` và `validate_workflow_contracts.py`.**

### 4.1 Marker ghim trong `tester.md` (TWO_PHASE_MARKERS, `validate_agent_contracts.py:38-76`)

17 chuỗi sau phải còn **nguyên văn ở đâu đó trong tester.md** (vị trí tự do, không được xóa/reword). Ghi chú ở cuối một số dòng: marker hiện đang nằm trong/kề section "Required report contract" sẽ bị viết lại ở WS1/WS2:

```
`expected_red` with reason `behavioral_mismatch`
`expected_red` with reason `planned_missing_contract`
observation: expected_red | passed | not_executed | blocked
a narrow readiness exception with a stated reason; `not_executed` creates no pass evidence
arbitrary import error, missing tool/service/credential, and harness failure are not red
PRE observations are not final evidence: they raise no final coverage counter and cannot satisfy `tests_passed`
`new_harness_or_dependency` (a new harness, framework, dependency, or integration environment is needed)
`unverified_behavior_or_consumer` (a new behavior/contract expectation or broader unverified consumer surface appears)
`second_batch_required` (a second expanding amendment batch is needed)
`budget_exhausted` (the cycle's finite design budget is used)
1. Setup/fixture/adapter change with unchanged behavior and assertions: allowed within approved verification scope
Retire a baseline artifact only when its requirement has an approved retirement or another artifact fully replaces its coverage
design budget against actual usage with expansion reasons, runner time separately, and residual risks   ← nằm trong §"Pass and handoff rules"
runner_seconds: 0                                                        ← nằm trong YAML report contract (WS2 giữ nguyên dòng này)
action: kept | updated | added | retired                                  ← nằm trong YAML report contract (WS2 giữ nguyên dòng này)
Stop and return `gap_report[] {gap_id, requirement_or_case_ids, mandatory, evidence_refs, impacted_obligations, smallest_remaining_scope, estimate_minutes, stop_reason}`
Never report `passed` while a mandatory `gap_report` entry is unresolved or a mandatory core obligation lacks a concrete assertion
```

Thêm 2 marker selector từ `validate_test_scope_selector.py:431-443`: `informational selector trace only` và `Do not call Jev or another semantic resolver, reinterpret its probability/outcome`.

### 4.2 Marker ghim trong `TESTING_CONTRACT.md`

8 marker (dict cùng file, dòng 67–75), đã biết quan trọng nhất: chuỗi `test_report.case_results` (trong câu về `implementation_feedback`). Danh sách đầy đủ lấy từ source tại thời điểm thực thi — không sửa/reword các câu chứa chúng.

### 4.3 Guard fragments và template keys

- `validate_workflow_contracts.py:35` ghim `_BASELINE_READY_GUARD = ("pre_test_report_ready", "manifest_recorded")`; guard `tests_passed` chứa `test_report_passed` — không đổi tên guard trong 4 state-models.
- Template key `test_report`, `pre_test_execution_plan`, `base_spec_test_manifest`, `pre_test_report` phải tồn tại trong template của 4 state-models (kiểm tra key-presence) — không thêm/bớt key.
- **Guardrail template:** `validate_workflow_contracts.py` kiểm tra runtime-template alignment giữa state-model Markdown và schema → **không thêm/bớt key trong bất kỳ YAML template nào** (cả block "Persisted additions" trong TESTING_CONTRACT); chỉ được đổi *comment* các dòng slot.

### 4.4 An toàn đổi định dạng

Không validator nào parse nội dung `*-test-report.md`; `validate_runtime_state.py` chỉ check null/non-null slot; `dispatch_assurance.py` đã validate `handoff.result.test_report` dạng JSON. → Việc chuyển slot `test_report` sang canonical JSON **không break validator nào**.

## 5. Workstreams

### WS1 — Contract: 1 canonical file/slot, 1 định dạng, layout chuẩn (D1 + D2)

**File 1: `.agents/orchestration/contracts/TESTING_CONTRACT.md`**

(a) Sửa câu mở đầu vùng "Persisted additions" (~dòng 259) từ:

> Persisted additions (additive; `runtime_schema_version` stays `1`; slot paths follow `.agents/orchestration/runtime/<workflow_id>-<kind>.<ext>`):

thành:

> Persisted additions (additive; `runtime_schema_version` stays `1`). Tester-owned artifacts of one workflow live together under the evidence directory `.agents/orchestration/runtime/<workflow_id>-evidence/`; the runtime state itself stays at `.agents/orchestration/runtime/<workflow_id>.json`. Legacy flat artifacts remain readable history and are not migrated.

(b) Đổi *comment* 3 dòng slot trong YAML block (chỉ comment, không đổi key):

```yaml
  pre_test_execution_plan: null   # <workflow_id>-evidence/pre-test-execution.json
  base_spec_test_manifest: null   # <workflow_id>-evidence/base-spec-manifest.json
  pre_test_report: null           # <workflow_id>-evidence/pre-test-report.md
```

(c) Thêm subsection mới ngay sau bullet định nghĩa các artifact (~sau dòng 281):

```markdown
### Single canonical report artifact

- Each testing slot persists exactly one canonical file, in exactly one format:
  `test_execution_plan` JSON, `base_spec_test_manifest` JSON, `pre_test_report`
  Markdown (fenced YAML), and `test_report` JSON. Never persist a second format
  twin of the same report (for example a Markdown copy beside the canonical
  JSON report).
- The canonical slot file is overwritten in place by the newest cycle, and the
  runtime-state slot keeps pointing at the same path. A superseded failed cycle
  is represented inside the final `test_report.failures[]` plus its untouched
  runner evidence JSON and logs — never by copying the whole report to a
  per-cycle file. Beside-suffixes such as `cycle<N>-test-report.*`,
  `test-report-initial*.json`, or a `final-test-report.*` duplicate of a
  canonical `test-report.*` are prohibited.
- Evidence-directory content is limited to workflow artifacts, runner evidence,
  dispatch/boundary records, and fingerprints. Environment evidence is recorded
  as versions/fingerprints/paths inside evidence JSON — never by persisting the
  environment itself (no `.venv`, `node_modules`, or caches inside the evidence
  directory).
- Dispatch-assurance bookkeeping directories keep their own narrow contract in
  `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md` and stay separate from the workflow
  evidence directory.
```

**File 2: `.agents/agent_instructions/tester.md`**

(d) Mở rộng bullet cuối của §"Allowed workspace writes":

> - test reports and test evidence artifacts, persisted only at the canonical slot path inside the workflow evidence directory — one file and one format per slot, no per-cycle copies, no format twins, no environment residue.

(e) Thêm đoạn sau vào §"Required report contract" (ngay trước hoặc sau YAML block):

```markdown
Persist the returned `test_report` once, as JSON, at the canonical slot path
(`<workflow_id>-evidence/test-report.json`); the runtime-state slot keeps
pointing at that same file across cycles, and each newer cycle overwrites it in
place. Do not persist a Markdown twin and do not write per-cycle report copies
(`cycle<N>-*`, `*-initial*`): a superseded failed cycle lives on in
`failures[]` with its log excerpt and evidence references, while its runner
evidence JSON and logs stay untouched. "Preserve the original failing
evidence" means origin evidence files are never overwritten or timestamp-reset;
it never requires duplicating a report file.
```

### WS2 — Report shape: reference-not-restate (G2)

**File: `tester.md`** — trong YAML của §"Required report contract", đổi dòng:

```yaml
  scoped_execution: []           # {group_id, case_ids, expected_test_ids, resolved_test_ids, executed_test_ids, evidence_ref}
```

thành:

```yaml
  scoped_execution: []           # {group_id, case_ids, evidence_ref, counts {expected, resolved, executed}, id_set_sha256?}
```

(`id_set_sha256` = sha256 trên danh sách sorted `expected_test_ids`, tùy chọn, chống drift giữa report và evidence.)

Thêm quy tắc ngay sau YAML:

```markdown
Reference, do not restate: data already persisted in the `test_execution_plan`
or in runner evidence JSON must be referenced, not copied into the report.
`expected/resolved/executed_test_ids` live only in the evidence JSON; the
report records `group_id`, `case_ids`, `evidence_ref`, counts, and only
deviations from the planned identity. `commands` lists each command of this
cycle once; `log_excerpt` stays a few relevant lines.
```

Giữ nguyên các dòng YAML có marker pin: `runner_seconds: 0`, dòng `artifact_changes` chứa `action: kept | updated | added | retired`, đoạn `gap_report[]` (xem §4.1).

**File: `TESTING_CONTRACT.md`** — cuối §"Scoped unittest execution and evidence", thêm 1 câu:

```markdown
The persisted `test_report` references scoped evidence by `evidence_ref`; the
identity sets `expected/resolved/executed_test_ids` live only in the runner
evidence JSON and are not duplicated inside the report.
```

Validator identity check vẫn chạy trên evidence JSON — **không sửa validator**.

### WS3 — RUNTIME_CONTRACT.md: mục "Runtime Artifact Retention" mới (D3)

Chèn sau §"Completion":

```markdown
## Runtime Artifact Retention

Runtime artifacts are working evidence, not permanent storage. Retention is
manual and opt-in: the orchestrator may suggest pruning after a workflow
reaches a terminal state, and nothing is deleted automatically.

- Keep set (per terminal workflow): the runtime-state JSON; the planning,
  slot, and final-report artifacts it references (`pre_test_execution_plan`,
  `base_spec_test_manifest`, `pre_test_report`, `test_report`, final report);
  runner evidence, logs, and snapshots referenced by the final `test_report`
  or final review; dispatch and boundary records of the final cycle.
- Prune-eligible: superseded per-cycle intermediates (old selector logs,
  boundary audits, dispatch envelopes, report copies already represented in
  the final report) and environment residue (`.venv`, caches) inside the
  workflow evidence directory.
- Never prune: artifacts of a nonterminal workflow, or any file still
  referenced by a live runtime state, final report, or a cross-workflow reuse
  chain (check all `runtime/*.json` references before applying).
- The supported tool is `.agents/scripts/prune_runtime_artifacts.py`
  (dry-run by default, terminal-only, fail-closed); its summary is printed,
  not persisted as a new runtime file.
```

### WS4 — Script `prune_runtime_artifacts.py` + test (D3)

**Script:** `.agents/scripts/prune_runtime_artifacts.py`

- CLI: `python .agents/scripts/prune_runtime_artifacts.py --root <workspace> --workflow-id <id> [--apply] [--json]`; **mặc định dry-run**.
- Behavior (fail-closed, exit codes theo style `run_scoped_tests.py`: 0 OK / 1 lỗi dữ liệu / 2 từ chối an toàn):
  1. Đọc `.agents/orchestration/runtime/<workflow_id>.json`. Thiếu file hoặc `status` nonterminal (không phải terminal status của workflow đó) → **exit 2**, không xóa gì.
  2. Compute **keep-set**: runtime JSON; mọi path xuất hiện trong `artifacts.*`, `history[].*`, final report; evidence refs trong final `test_report` JSON (`case_results[].evidence_refs`, `scoped_execution[].evidence_ref`, `failures[].evidence_refs/artifact_refs`).
  3. **Candidates**: file trong `<workflow_id>-evidence/` và các file flat `<workflow_id>-*` không thuộc keep-set; cộng residue patterns (`.venv/`, `__pycache__/`, `node_modules/`) trong evidence dir — residue chỉ là *candidate* do người vận hành quyết định khi `--apply`; `.venv` hiện có của portable-skill-validation được giữ theo D4 và script không tự động xóa gì nếu không có `--apply`.
  4. Dry-run in bảng keep/prune + dung lượng; `--apply` chỉ xóa file liệt kê, **không xóa** runtime state JSON, không xóa ngoài `runtime/`, từ chối path-escape/symlink (resolve + prefix check).
  5. Summary in stdout (không persist file mới).
- Ghi chú tương thích layout cũ: cũng xử lý được layout flat legacy (`<workflow_id>-<kind>.*`).

**Test:** `.agents/tests/test_prune_runtime_artifacts.py` (fixture tmp dir):

1. Terminal workflow: prune residue + intermediates, giữ nguyên keep-set (slot + evidence được tham chiếu).
2. Nonterminal workflow → exit 2, không có file nào bị xóa.
3. Thiếu state file → exit 2.
4. Dry-run mặc định: không xóa gì, in đúng candidates.
5. Artifact tham chiếu path-escape (`../outside`) → bị bỏ qua + error, không xóa ngoài runtime.
6. Legacy flat layout: candidates tính đúng.

### WS5 — One-off cleanup (local, không commit — `runtime/` đã gitignore)

Dữ kiện đã xác minh ngày 2026-10-23 (ghi vào để thực thi nhanh):

- **`.venv` trong `2026-10-23-portable-skill-validation-evidence/` được GIỮ NGUYÊN** theo quyết định D4 cập nhật 2026-10-23 — WS5 không dọn residue môi trường. Thông tin môi trường vẫn có bản ghi độc lập trong `environment.json` (interpreter 3.12.14 + path).
- Runtime state `2026-10-22-dispatch-assurance.json` (status: completed) có `artifacts.test_report` trỏ vào **`cycle3-test-report.md`** (không phải `test-report.md`); `cycle1-test-report.md` còn **được tham chiếu** trong runtime JSON (history).

Các bước:

1. Dedupe byte-identical theo quy tắc: **chỉ xóa twin khi (i) bản còn lại là bản được runtime-state/final-report tham chiếu HOẶC là tên canonical slot, VÀ (ii) path bị xóa không còn bất kỳ reference nào** — reference check = grep chuỗi tên file trong `runtime/*.json` + `plans/*.md`. Cụ thể theo dữ kiện hiện tại:
   - Nhóm `dispatch-assurance-test-report.md` == `cycle1-test-report.md`: `cycle1` còn reference → **giữ cả hai**, chỉ log. (Không xóa `test-report.md` nếu grep thấy reference.)
   - Nhóm `cycle1-assurance-evidence.json` == `cycle1-assurance-rerun-evidence.json`: cả hai được tham chiếu (`evidence_ref` + `rerun_evidence_ref` trong report) → **giữ cả hai**, chỉ log.
   - Nhóm `boundary-audit.json` == `final-boundary-audit.json` và `cycle1-fix-dispatch.json` == `implementation-dispatch.json`: kiểm tra reference tại thời điểm chạy; xóa bản không-được-tham-chiếu nếu thoả (i)+(ii), ngược lại giữ.
   - Các nhóm 182/183 B (selector-validation trùng nội dung trivial): xóa tùy chọn, ưu tiên thấp.
2. Không đụng file còn lại — bao gồm `.venv` — giữ làm lịch sử. Ghi chú kết quả vào mục §9 của file này.

### WS6 — Validation & rollout

Chạy sau **mỗi** bước sửa contract/script:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
python -m unittest discover -s .agents/tests -p "test_*" -v
python -m unittest discover -s .agents/tests -p "test_workflow_lifecycle_smoke.py" -v
```

Commit sequence (house style `type(scope): summary`):

1. `docs(testing): enforce single canonical runtime report format and layout` — WS1(a,b,c) + WS2 câu TESTING_CONTRACT.
2. `docs(tester): reference-not-restate report hygiene for tester handoffs` — WS1(d,e) + WS2 tester.md.
3. `docs(runtime): add runtime artifact retention policy` — WS3.
4. `feat(orchestration): add terminal-only runtime artifact prune script` — WS4 script + test.

WS5 là thao tác filesystem local (runtime/ gitignored) — không commit; đánh dấu xong ở §9.

## 6. Acceptance criteria

- [ ] Workflow kiểm thử kế tiếp (bất kỳ) persist: đúng 1 file/slot; `test_report` là JSON tại `<workflow_id>-evidence/test-report.json`; không có bản .md twin; không có `cycle<N>-*` / `*-initial*` report copies; `scoped_execution` dùng shape reference (`group_id`, `case_ids`, `evidence_ref`, `counts`).
- [ ] 4 validator xanh và toàn bộ unittest xanh, không sửa semantics validator nào; các marker/guard pin (§4) còn nguyên văn.
- [ ] `runtime/`: không còn twin trùng byte nào *không-được-tham-chếu* (`.venv` hiện có được giữ nguyên theo D4).
- [ ] Report persist của 1 cycle testing ≤ ~6 KB.
- [ ] File này được cập nhật trạng thái thực thi ở §9.

## 7. Rủi ro và giảm thiểu

| # | Rủi ro | Giảm thiểu |
| --- | --- | --- |
| R1 | Sửa tester.md/testing contract làm mất marker pin → validator đỏ | Liệt kê nguyên văn ở §4.1; chạy `validate_agent_contracts.py` sau mỗi edit; commit tách nhỏ để revert dễ |
| R2 | Xóa nhầm twin vẫn còn được tham chiếu | Quy tắc verify-references-before-delete (WS5.2); twin trùng byte nên nội dung không mất kể cả khi sót |
| R3 | Prune đụng evidence đang được reuse-chain của workflow khác dùng | Keep-set bao mọi reference; grep toàn bộ `runtime/*.json` trước `--apply`; terminal-only; dry-run mặc định |
| R4 | Tester (LLM) vẫn giữ thói quen viết twin/copy | Contract dùng lệnh cấm tường minh + ví dụ tên cấm; acceptance G6 kiểm bằng workflow chạy thật; follow-up tùy chọn (ngoài phạm vi): advisory check trong validator |
| R5 | Conflict với quy tắc dir của `dispatch_assurance.py` (dir tồn tại trước chỉ chấp nhận nếu là subset của 6 bookkeeping files) | Đã ghi trong WS1(c): dispatch-assurance bookkeeping dir là dir riêng, tách biệt workflow evidence dir — không giao nhau |

## 8. Ước lượng và thứ tự thực thi

| Thứ tự | Workstream | Ước lượng |
| --- | --- | --- |
| 1 | WS1 + WS2 (contract edits) | ~1.5–2 h |
| 2 | WS3 (retention policy) | ~0.5 h |
| 3 | WS4 (script + test) | ~2–3 h |
| 4 | WS6 validators/sau mỗi bước + commits | ~0.5 h |
| 5 | WS5 (one-off cleanup) | ~15 m |

## 9. Trạng thái thực thi

| Workstream | Trạng thái | Ghi chú |
| --- | --- | --- |
| WS1 Contract single-canonical + layout | ✅ Hoàn tất 2026-10-23 | TESTING_CONTRACT.md: intro layout rule, slot comments, subsection "Single canonical report artifact" |
| WS2 Reference-not-restate | ✅ Hoàn tất 2026-10-23 | tester.md: bullet writes, persist-once + reference-not-restate, `scoped_execution` shape; câu scoped-evidence trong TESTING_CONTRACT.md |
| WS3 Retention policy | ✅ Hoàn tất 2026-10-23 | RUNTIME_CONTRACT.md: mục "Runtime Artifact Retention" |
| WS4 Prune script + test | ✅ Hoàn tất 2026-10-23 | `prune_runtime_artifacts.py` + `test_prune_runtime_artifacts.py`; 6/6 pass lúc triển khai, 7/7 sau follow-up patch |
| WS5 One-off cleanup | ✅ Hoàn tất 2026-10-23 | Đã xóa 5 file không-được-tham-chiếu, thu hồi 22,518 B; `.venv` giữ nguyên theo D4. Chi tiết bên dưới |
| WS6 Validation + commits | ✅ Hoàn tất 2026-10-23 | 4 validator xanh sau mỗi bước; toàn bộ WS1–WS6 + follow-up patch được squash thành **một commit duy nhất** trên `main` (2026-10-24). Chi tiết bên dưới |

### WS5 execution log (2026-10-23)

Đã xóa (thoả quy tắc (i)+(ii) — survivor được tham chiếu, path bị xóa không còn reference):

1. `2026-10-22-dispatch-assurance-boundary-audit.json` (1,404 B) — survivor `final-boundary-audit.json` được final report tham chiếu.
2. `2026-10-22-dispatch-assurance-test-report.md` (20,653 B) — survivor `cycle1-test-report.md` được runtime state tham chiếu; reference duy nhất còn lại là nhắc lịch sử trong chính file plan này (đã ghi chú ở §1).
3. `implementer-bootstrap-20261018-vp003-vp005-selector-validation.txt` (183 B) — không-được-tham-chiếu; survivor byte-identical được tham chiếu.
4. `implementer-bootstrap-20261018-vp006-selector-validation.txt` (183 B) — như trên.
5. `2026-10-23-concise-documentation-evidence/validate-agent-contracts-pre.log` (95 B) — survivor `2026-10-22-subagent-dispatch-prompt-validate-agent-contracts.txt` được 2 test report tham chiếu.

Giữ nguyên (cả hai thành viên đều được tham chiếu hoặc survivor không-được-tham-chiếu): nhóm `cycle1-assurance-evidence.json`/`-rerun-evidence.json`; nhóm `cycle1-fix-dispatch.json`/`implementation-dispatch.json`; nhóm 182 B × 8 (selector-validation, tất cả được tham chiếu); 4 file cycle3-selector (được tham chiếu). `.venv` giữ nguyên theo D4.

### WS6 validation log (2026-10-23)

- `validate_workflow_contracts.py`, `validate_runtime_state.py`, `validate_agent_contracts.py`, `validate_test_scope_selector.py`: **pass** sau mỗi bước sửa contract và ở điểm kết thúc.
- Full suite: 350 test, 30 failure — **toàn bộ pre-existing**, đã xác minh bằng cách chạy lại tại commit gốc `45be355` (worktree tạm): 27 lỗi `test_validate_skill` do system Python thiếu module `yaml` (dependency ghi trong `.agents/scripts/requirements-skill-validation.txt`), 3 lỗi `test_pre_partition_*` fail cả ở baseline. Không có regression nào từ tập thay đổi này; `test_prune_runtime_artifacts.py` 6/6 pass.

### Follow-up review patch (2026-10-24)

Review sau triển khai phát hiện các vấn đề ở script prune và một số điểm contract; đã sửa (gộp chung vào cùng commit squash 2026-10-24):

1. **Script — reference ngoài runtime không còn là error**: trước đây dry-run trên workflow thật in ~140 dòng error và exit 1 dù hoàn toàn lành mạnh; giờ rút còn 1 dòng note (`ignored N reference(s) outside runtime scanned read-only`), exit 1 chỉ dành cho lỗi thật (xóa thất bại, artifact không đọc được).
2. **Script — keep-set quét read-only toàn workspace**: các file được state tham chiếu nhưng nằm ngoài runtime (final report ở `plans/`) giờ được mở read-only để thu lượm reference về runtime — evidence chỉ được final report tham chiếu sẽ không còn rơi vào prune candidates. Đã xác minh dry-run trên 2 workflow thật: exit 0, `errors: []`, candidates ổn định.
3. **RUNTIME_CONTRACT — khớp policy với hành vi script**: keep-set đổi thành "dispatch and boundary records of the final cycle **that remain referenced**" (hướng (a) đã chọn) và bổ sung "the final report" vào nguồn reference của runner evidence.
4. **TESTING_CONTRACT — siết wording**: "Beside-suffixes" → "Filename variants"; bullet mới chốt `test_execution_plan` ở `<workflow_id>-evidence/test-execution.json`, orchestrator tạo evidence dir ở dispatch đầu và persist slot của mình; carve-out cho PRE partition partials; `pre-baseline.json` chuyển vào evidence dir.
5. **Test**: sửa test path-escape (reference giờ trỏ đúng file tồn tại ngoài runtime, kỳ vọng exit 0 + `ignored_outside_references ≥ 1`); thêm regression test `test_evidence_referenced_only_from_workspace_doc_is_kept`. Suite prune 7/7 pass; 4 validator xanh.
