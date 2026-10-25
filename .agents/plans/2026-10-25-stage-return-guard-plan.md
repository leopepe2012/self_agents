# Stage-return guard plan

- **Ngày:** 2026-10-25
- **Trạng thái:** In progress (2026-10-25)
- **Nguồn:** Session review sự cố "tester vòng 2 reuse session → wait no-op (`Nothing to wait for`) → poll `test-report.json` in-band chết (exit 130) → orchestrator block vô hạn 31 phút".
- **Phạm vi:** `.agents/orchestration/contracts/{RUNTIME_CONTRACT,DISPATCH_CONTRACT,TESTING_CONTRACT,SUBAGENT_TASK_PROMPT_TEMPLATE,SUBAGENT_DISPATCH_ARTIFACT_GUIDE}.md`, `.agents/orchestration/ORCHESTRATOR.md`, `.agents/agent_instructions/tester.md`, `.agents/orchestration/runtime-state.common.schema.json`, `.agents/scripts/check_dispatch_return.py` (mới), `.agents/scripts/validate_subagent_dispatch.py`, `.agents/tests/test_check_dispatch_return.py` (mới), `.agents/tests/test_validate_subagent_dispatch.py`, `.github/workflows/agent-contracts.yml`.

## 1. Bối cảnh và nguyên nhân gốc

Dispatch tester dạng reuse session (lượt mới của agent đã có) không tạo tracked task nên `wait` không còn handle để bám — trả về ngay "Nothing to wait for". Orchestrator ứng cứu bằng lệnh Python poll mtime `test-report.json` chạy in-band; kernel bị ngắt (exit 130) làm mất luôn observer duy nhất. Report slot lại bị overwrite in place theo rule "Single canonical report artifact" và không mang danh tính cycle, nên "file không đổi 31 phút" không phân biệt được *đang chạy* / *đã chết* / *chưa từng nhận dispatch*. Stage-clock SLO chỉ được kiểm tra "khi control quay về orchestrator" — chính xác sự kiện không bao giờ xảy ra. Kết quả: block vô hạn, vượt SLO TESTING 20 phút vô hình.

Guard biến câu hỏi "cycle N đã trả kết quả chưa?" thành **hàm thuần của file durable**: cycle token fencing (đẳng thức, không suy đoán mtime) + sidecar liveness + single-shot checker có giới hạn + routing `dispatch_lost` vào machinery `BLOCKED` sẵn có.

## 2. Mục tiêu / Không mục tiêu

Mục tiêu:

- **G1:** Mỗi dispatch tester có danh tính cycle (`cycle_token`) được echo vào report; delivery được định nghĩa bằng đẳng thức token.
- **G2:** Trạng thái stage luôn tính được từ file durable (verdict `delivered | in_progress | not_started | stale_leftover`), bất kể observer/process sống hay chết.
- **G3:** Không tồn tại wait không có deadline: budget = effective SLO, hard cap 2×, triage ladder deterministic, escalate về user.
- **G4:** `dispatch_lost` route qua event `testing_blocked`/`pre_testing_blocked` và `execution.blocker` hiện có — không state/transition mới, không schema version bump.
- **G5:** Return channel được khai báo tường minh: fresh tracked dispatch là mặc định cho tester; reuse session opt-in có khai báo; `wait` no-op sau dispatch là lỗi mechanism (`handle_lost`), cấm ứng cứu bằng in-band poll.
- **G6:** Preflight fail-closed: envelope tester thiếu `cycle_token` bị chặn trước khi dispatch.

Không mục tiêu:

- Không auto-abort child; mọi abort/re-dispatch do user quyết định (clock vẫn advisory).
- Không đổi state-model, transition, guard fragment, workflow schema, runtime instance nào.
- Không theo dõi liveness của implementer/reviewer (chỉ tester-owned stages trong phạm vi này).
- Không thay đổi rule single-canonical-report (sidecar là dispatch/liveness record, không phải report twin).

## 3. Quyết định thiết kế đã chốt (2026-10-25)

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Fresh tracked dispatch là mặc định cho PRE/TESTING; reuse session opt-in khai báo `handle: resumed_turn`, khi đó artifact protocol là kênh completion duy nhất | Dispatch contract vốn yêu cầu self-contained envelope nên fresh không mất thông tin; reuse là nguồn gốc sự cố, phải là lựa chọn có chủ đích |
| D2 | `validate_subagent_dispatch.py` bắt buộc `cycle_token` nonempty cho role tester, fail-closed (exit 1) | Envelope tạo mới từ runtime state mỗi dispatch nên chi phí chuyển đổi ≈ 0; đúng văn hóa fail-closed của repo |
| D3 | Áp dụng cho cả PRE lẫn TESTING | PRE có rủi ro kẹt y hệt; rule theo convention áp dụng cho "mọi testing slot" |
| D4 | Script là single-shot checker (`check_dispatch_return.py`), không phải blocking waiter; có `--wait-seconds` trần 300s | Blocking waiter dài sẽ vượt tool-timeout của orchestrator agent; trạng thái nằm trong file nên re-run rẻ và an toàn |
| D5 | Sidecar tên `cycle-state.json` (không prefix `cycle<N>-`), phases `received\|scope_mapped\|running\|writing_report\|done`, cadence ≤ 5 phút, stale threshold 10 phút | Tránh pattern filename bị cấm (TESTING_CONTRACT L220); 2× cadence là ngưỡng phân biệt alive/dead hợp lý |
| D6 | `dispatch_lost` ghi blocker `{classification: environment_or_tooling, cause: dispatch_lost, detail, resume_target}` + event hiện có; report muộn mang token cũ = late evidence, không auto-apply | Blocker schema free-form; guard các event cause-agnostic; không bao giờ để kết quả đến muộn tự tạo transition |

## 4. Ràng buộc bất biến khi sửa contract

### 4.1 Marker ghim trong tester.md

`validate_agent_contracts.py` `TWO_PHASE_MARKERS` ghim 17 chuỗi exact-substring trong `tester.md` (ví dụ `` `expected_red` with reason `behavioral_mismatch` ``, `` `runner_seconds: 0` ``, câu `gap_report[] {...}`). `validate_test_scope_selector.py` ghim thêm "informational selector trace only" và "Do not call Jev or another semantic resolver, reinterpret its probability/outcome". Chỉ thêm text mới, không viết lại bất kỳ câu chứa marker nào.

### 4.2 Marker ghim trong TESTING_CONTRACT.md

7 markers gồm `freshness_policy`, `original executed evidence`, `Reuse is invalid`, `verification_handoff:`, heading `### Definition-version resume and migration`. Giữ nguyên byte.

### 4.3 Guard fragments và template keys

Không đụng `wf_*/state-model.md` (guard fragments ghim trong `validate_workflow_contracts.py` L39–107), không đụng `wf_*/runtime-state.schema.json`, không đụng `runtime/*.json`. `ORCHESTRATOR.md`: giữ catalog table row shape và 5 link contract ghim.

### 4.4 An toàn đổi schema

`dispatch_return` là property tùy chọn trong `$defs/execution.properties` của common schema (pattern commit `56719af` cho `stage_clock`); chỉ dùng keyword subset validator hỗ trợ (không oneOf/anyOf/if/format/maximum); không bump `runtime_schema_version` (const 1) hay `workflow_definition_version` (const 3). Không thêm vào bất kỳ template state-model nào.

## 5. Workstreams

### WS1 — Contracts (additive, tiếng Anh)

1. `RUNTIME_CONTRACT.md`: section mới `## Stage Return and Dispatch-Loss Guard` sau section Stage Clock — yaml block `execution.dispatch_return`, bảng verdict, orchestrator duties (ghi trước dispatch song song stage_clock; re-check cadence ≤ budget; triage ladder; hard cap), rule `handle_lost`, routing `dispatch_lost`, late-report rule, quan hệ với stage clock (advisory giữ nguyên).
2. `DISPATCH_CONTRACT.md`: subsection `### Return channel declaration` — enum `handle`, mặc định fresh cho tester, reuse opt-in, envelope thêm `cycle_token` + `handle`, rule handle_lost (cấm in-band poll).
3. `TESTING_CONTRACT.md`: delivery = token đẳng thức; report thiếu/khác token hiện tại = superseded cycle (history only, không phải điều kiện thoát wait); carve-out sidecar trong section Single canonical report artifact + phân loại sidecar thuộc "dispatch records" trong evidence dir.
4. `SUBAGENT_TASK_PROMPT_TEMPLATE.md`: dòng Assignment khai báo cycle_token + handle; dòng Handoff echo token + sidecar duty.
5. `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`: envelope example thêm `cycle_token`/`handle`; nới câu "pure workspace-relative file paths only".
6. `tester.md`: required dispatch inputs nhận `cycle_token`; `test_report` YAML + `pre_test_report` fenced YAML thêm `cycle_token` top-level; câu token-equality ở đoạn persistence; carve-out sidecar trong Allowed workspace writes; phases + cadence trong Execution procedure; phase `done` bắt buộc trong Pass and handoff rules.
7. `ORCHESTRATOR.md`: operating loop ghi `dispatch_return` trước dispatch tester (cùng stage_clock), chạy checker khi control quay về; Validation section thêm unittest discover cho test mới.

### WS2 — Schema (thiết kế gốc — superseded bởi follow-up patch §9)

`runtime-state.common.schema.json`: `dispatch_return` tùy chọn trong `$defs/execution.properties` với `cycle_token` (string minLength 1), `handle` (enum), `wait_started_at` (["string","null"]), `wait_budget_minutes`/`hard_cap_minutes` (["integer","null"] minimum 1), `status` (enum waiting|arrived|handle_lost|dispatch_lost), `checked_at` (["string","null"]), `last_verdict` (enum delivered|in_progress|not_started|stale_leftover|unknown), `triage` (array of object); `additionalProperties: true`.

### WS3 — Script `check_dispatch_return.py`

Stdlib, read-only, style `check_stage_clock.py`. Args `--root --workflow-id [--cycle-token] [--staleness-minutes 10] [--wait-seconds 0..300] [--now] --json`. Đọc runtime state → evidence dir `<id>-evidence/` → `cycle-state.json` → `test-report.json` (JSON) và `pre-test-report.md` (regex `cycle_token` trong fenced `pre_test_report:` YAML; mơ hồ → không delivered). Exit codes: 0 delivered, 3 waiting, 1 data error, 2 refusal.

### WS4 — Preflight fail-closed

`validate_subagent_dispatch.py` nhánh tester: require `cycle_token` nonempty (PRE + TESTING); chấp nhận `handle` enum khi có. Cập nhật test fixtures + case fail. Không đụng `dispatch_assurance.py` (TOP allowlist, role_payload key sets).

### WS5 — Tests + CI

`.agents/tests/test_check_dispatch_return.py` theo pattern `test_stage_clock.py` (temp tree, subprocess, BASE_NOW, build_state/build_evidence): delivered qua JSON/PRE-md, in_progress fresh/stale, not_started, stale_leftover, report-wins, mismatch, exit 2/1, `--wait-seconds`. CI yml thêm dòng discover cạnh `test_stage_clock.py`.

### WS6 — Validation & rollout

4 validator xanh + unittest liên quan xanh + smoke xanh; grep xác nhận không diff state-model/workflow-schema/runtime-instance; §9 execution log; shipped-item line trong `plans/2026-10-24-testing-overhead-backlog.md`. Watch-item rollout: workflow thật đầu tiên phải materialize `dispatch_return` và verdict `delivered` hoạt động.

## 6. Acceptance criteria

- 4 validator xanh; các suite liên quan xanh (30 failure tiền tồn đã documented không tăng); smoke xanh.
- Envelope tester thiếu/blank `cycle_token` → exit 1 lỗi rõ; envelope implementer không đổi.
- Checker đúng exit-code contract; đủ 4 verdict; deterministic qua `--now`.
- Không diff `wf_*/state-model.md`, `wf_*/runtime-state.schema.json`, `runtime/*.json`.
- Pinned markers byte-identical (validator đảm nhiệm).

## 7. Rủi ro và giảm thiểu

- **Tester agent không tuân thủ sidecar/token** → verdict `not_started` → triage escalate, không block im lặng; preflight fail-closed chặn trước khi thiếu nhận thức contract; workflow thật đầu tiên là kiểm chứng.
- **Regex extract token từ PRE Markdown** → permissive; mơ hồ → không delivered (fail toward waiting, có hard cap).
- **State cũ không có stage_clock** → checker fallback default SLO theo state; thiếu cả hai → `unknown`.
- **Tool-timeout** → single-shot mặc định; `--wait-seconds` trần 300s.

## 8. Ước lượng và thứ tự thực thi

Thứ tự commit (English, nhỏ): (1) `docs(plans): add stage-return guard implementation plan`; (2) `docs(contracts): add stage return guard, return-channel declaration, cycle-token fencing`; (3) `feat(orchestration): add dispatch_return schema block and stage-return checker` (schema + script + tests + CI, gộp như 56719af); (4) `feat(orchestration): require cycle_token on tester dispatch preflight`. Validation chạy trước mỗi commit và sau tất cả.

## 9. Trạng thái thực thi

### Execution log (2026-10-25)

Thực thi trọn vẹn WS0–WS6 trong một session, 4 commit theo đúng thứ tự §8:

1. `dc14801` — `docs(plans): add stage-return guard implementation plan` (WS0).
2. `b4a2759` — `docs(contracts): add stage return guard, return-channel declaration, cycle-token fencing` (WS1: RUNTIME_CONTRACT §"Stage Return and Dispatch-Loss Guard"; DISPATCH_CONTRACT §"Return channel declaration"; TESTING_CONTRACT token-delivery + sidecar carve-out + micro-tier sentence; tester.md 7 điểm chèn; template/guide/ORCHESTRATOR).
3. `e2940d4` — `feat(orchestration): add dispatch_return schema block and stage-return checker` (WS2 + WS3 + WS5: schema additive theo pattern 56719af; script 25-test suite; CI line).
4. `1ff08a3` — `feat(orchestration): require cycle_token on tester dispatch preflight` (WS4).

### Validation log (2026-10-25)

- `validate_workflow_contracts.py` / `validate_runtime_state.py` / `validate_agent_contracts.py` / `validate_test_scope_selector.py`: all green.
- `test_check_dispatch_return.py` 25/25 OK; `test_validate_subagent_dispatch.py` 10/10 OK (fixtures tester thêm token, implementer giữ nguyên — bất đối xứng được phủ); `test_stage_clock.py` 21/21 OK; `test_runtime_state_schema.py` 24/24 OK; `test_workflow_lifecycle_smoke.py` 23/23 OK.
- Phát hiện giữa chừng: `test_dispatch_assurance.py` fail 20 subtests vì fixtures dựng tester dispatch không có `cycle_token` — validator lồng (legacy) từ chối đúng thiết kế. Đã sửa fixtures (thêm token cho role tester; script `dispatch_assurance.py` không đụng theo ràng buộc §4). 6/6 OK sau sửa.
- Scope diff xác nhận: không đụng `wf_*/state-model.md`, `wf_*/runtime-state.schema.json`, `orchestration/runtime/*.json`; pinned markers nguyên vẹn (validator xanh đảm nhiệm).

### Watch-items cho workflow thật đầu tiên

- `execution.dispatch_return` được materialize trước dispatch tester (cycle_token + handle + wait_started_at) và được persist qua các lần re-check.
- Sidecar `cycle-state.json` thật sự được tester cập nhật theo phases; verdict `in_progress` có sidecar_age/fresh hợp lệ.
- Verdict `delivered` thoát wait đúng; trường hợp dispatch thật bị mất sẽ đi `testing_blocked` với blocker `cause: dispatch_lost` và user quyết định resume.

### Follow-up review patch (2026-10-25, commit `4cd28c6`)

Re-review theo quy tắc cũ: architecture PASS, 3 findings + 4 optimizations, tất cả đã áp trong một commit:

- **F1** — duty 6 cũ gộp nhầm "hết hard cap còn sống" với "dispatch mất" (blocker `cause: dispatch_lost` sẽ sai sự thật khi sidecar còn fresh). Đã tách: hard cap + sidecar fresh → surface to user (duty 6 mới); `dispatch_lost` chỉ khi sidecar stale/vắng + probe im (duty 7 mới).
- **F2 (hấp thụ bởi O1)** — script từng honor `wait_budget_minutes` recorded dưới sàn SLO, vi phạm rule "may only exceed".
- **F3** — enum `last_verdict` thiếu `unmonitored` mà checker có thể emit; đã thêm vào schema + comment contract.
- **O1** — xóa `wait_budget_minutes`/`hard_cap_minutes` khỏi `dispatch_return` (schema + contract + script): wait budget single-source từ `stage_clock.slo_minutes` (đã có sẵn floor `max(default, recorded)`), hard cap = 2×. F2 tự triệt tiêu.
- **O2** — bỏ `arrived` khỏi enum `status` (`last_verdict: delivered` đã mô tả sự kiện đó; không script/test/duty nào dùng).
- **O3** — recommendation của checker budget-aware: trong budget → "waiting, re-check"; qua budget → mới "triage/probe" (sửa guidance sai ở phút thứ 2, kể cả kịch bản `stale_leftover` của chính sự cố gốc).
- **O4** — gộp `cycle_token` vào enumeration micro minimal-report, bỏ câu rời.

Validation sau patch: 4 validator xanh; checker 28/28 (3 test mới: not_started/stale_leftover qua budget → triage, fresh-sidecar quá budget → budget-boundary rule); schema 24/24; stage-clock 21/21; smoke 23/23.

### Re-review phase 2 (2026-10-25, commit `0e38ab5`)

Re-review trạng thái sau `4cd28c6`: PASS. Bằng chứng máy: 4 validator xanh, checker 28/28, sweep xác nhận không còn tham chiếu active nào tới từ vựng đã xóa. 3 findings + 1 cosmetic, tất cả đã áp trong một commit:

- **P2-F1** — yaml §"Return channel declaration" (DISPATCH_CONTRACT) lồng field dưới `dispatch_return:` trong khi envelope thực tế là top-level (validator đọc `dispatch.get("cycle_token")`, GUIDE ghi "top-level") — agent theo yaml sẽ dựng envelope bị preflight từ chối. Đã phẳng hóa yaml + mệnh đề nối tới `execution.dispatch_return` của runtime state.
- **P2-F2** — `past_budget` dùng `>` trong khi ladder contract bắt đầu "at the budget boundary" (`waited == budget` vẫn khuyên re-check). Đã đổi `>=`.
- **P2-F3** — nhánh sidecar-stale luôn khuyên probe/triage bất kể vị trí budget, lệch nhịp với duty 5. Đã thêm vế budget-aware cho nhánh stale.
- **P2-O1** — marker "(thiết kế gốc — superseded bởi follow-up patch §9)" ở heading WS2.

Checker suite 28 → 30 (2 test mới: boundary `waited == budget` → triage; stale-sidecar quá budget → triage). 4 validator + dispatch suite 10/10 xanh sau patch. Observations không hành động: report ghi dở → exit 1 (fail-closed đúng); sidecar phase free-text; token collision chỉ khi orchestrator tái dùng token (contract đã cấm).
