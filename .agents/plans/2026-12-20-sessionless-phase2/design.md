# Thiết kế Phase 2: một nhánh v6, mọi sai sót của LLM có đường sửa

- Ngày: 2026-12-20
- Trạng thái: **bản 4.3**: bản 4.2 đã được duyệt, cộng thêm W1–W3 (bỏ `authorize_scope`/`verify_scope`) theo quyết định của user sau khi duyệt. Bản này thêm `accept-as-is` vào danh sách maintenance ở terminal, theo advisory. Bản 4 đã thu gọn theo `design-review-3.md` (bỏ OC16, sửa B10, B11, B13, M17–M21). Bản 4.1 thêm đúng phần sửa tối thiểu mà `design-review-4.md` nêu cho blocker còn lại (B13, pending effect bất định). Chờ user duyệt.
- Vị trí: `.agents/plans/2026-12-20-sessionless-phase2/design.md`
- Repo: `F:/CodeSource/self_agents`, base `main` = `01ed3c0`
- Nguồn:
  - Phase 1: `.agents/plans/2026-12-19-sessionless-workflow-authority/design.md` (D1–D13, C1–C3, §6, §6.1, §7.3, §7.4)
  - `progress.md`: F1–F15, P2-*, U1–U6, V1–V2
  - `inventory.md`, `design-review-1.md` … `design-review-4.md`

## 1. Ý định và lý do

Phase 1 đã bỏ việc gắn workflow với session. Tuy vậy, workflow vẫn kẹt khi LLM làm sai ở bước giữa. Bằng chứng nằm ở `progress.md` F1–F15 và các review.

| # | Ngõ cụt | Cơ chế trong code |
|---|---|---|
| N1 | Attempt đã integrate nhưng return không hợp lệ thì không đóng được | `check_result_contract.py:156`; `knowledge_return_rejection.py:256`; `knowledge_operations.py:1002-1014` |
| N2 | Mỗi slot non-S tối đa 2 attempt; slot gắn với lần vào stage | `knowledge_core.py:648-677,731-733,965-967`; `knowledge_operations.py:739,1205-1206` |
| N3 | Cancel đòi idle frontier | `knowledge_transition.py:298-319,409-416`; `knowledge_transition_history.py:68-76,101-114` |
| N4 | Stop fence không gỡ được sau terminal | `knowledge_operations.py:539-540,559-563,1089-1090`; `knowledge_recovery.py:33-54` |
| N5 | Record cũ bị validator từ chối và chặn inventory | `knowledge_lifecycle.py:54`; `knowledge_runtime.py:532-586` |
| N6 | `policy` null chỉ cho `bootstrap-publish` | `knowledge_operations.py:541-542` |
| N7 | PRE quá nặng cho một lần dispatch; PRE không có unit | `knowledge_execution_units.py:65-71,1671-1679` |
| N8 | Main không ghi được ngoài tên file/slot mà grant cho phép | `knowledge-core-task-guard.mjs:435-465`; `knowledge-scope-guard.mjs:15-17,219,392-407` |
| N9 | `DEFERRED` đã sạch control vẫn bị coi là unsettled | `knowledge_runtime.py:539-540` |
| N10 | Pending publication bị drift, hoặc pending plan publication có stop fence, thì chặn mọi action | `knowledge_operations.py:564-583,1171-1189`; `knowledge_snapshot.py:651-702` |

Mục tiêu của user (G5): **mọi sai sót của LLM đều có đường sửa; user và orchestrator luôn có quyền cuối để đi tiếp; chỉ còn một nhánh v6.** SHA chỉ dùng để phát hiện dữ liệu hỏng, không dùng làm cửa khóa.

## 2. Quyết định đã chốt (user)

| # | Quyết định |
|---|---|
| P2-Q1 | Xóa S. Viết luật chung mới, gọn, đặt trên lõi CAS/claim/attempt. |
| P2-Q2 | Lệnh quyền cuối: (1) cấp thêm lượt; (2) `interrupted`; (3) successor. Không lệnh nào launch lại khi lifecycle chưa rõ, hoặc nhận delivery chưa có bằng chứng. |
| P2-Q3 | Successor bất biến, append-only. |
| P2-Q4 | Bỏ workflow S/Harness/v5. Không migrate, không giữ reader. |
| P2-C4 | Lệnh (4) non-delivery. Không nới parser. Snapshot đã integrate thì xử lý qua (3). |
| P2-C5 | Lệnh (5) cancel ở mọi state, kể cả `policy` null. Gỡ fence sau CANCELLED. |
| P2-R1 | Main ghi được mọi nơi trừ `runtime/**`. Child vẫn bị kiểm tra role và scope. |
| P2-R2 | Orchestrator tự gọi (2) và (4). Các lệnh (1), (3), (5) cần quyết định của user. |
| P2-R3, T3 | 5 attempt cho mỗi đơn vị việc, lệnh (1) cộng thêm 1. Không có trần root, workflow hay category. |
| P2-R4 | Successor đánh dấu phần phía sau là stale và rewind. Không tự chạy lại. |
| P2-R5 | Giữ recovery generic. Gộp vào contract "recovery & correction". |
| P2-R6, S3 | PRE gồm nhiều unit tuần tự. Ưu tiên reuse và selector; mỗi unit khoảng ≤ 8 vector hoặc ≤ 3 file. Đây là quy tắc cho planner. |
| P2-S1 | Host thực hiện revert theo CAS. Conflict thì từ chối. |
| P2-S2 | Có ref hỏng thì vẫn còn đường cho (3) và (5) nếu có quyết định user. |
| P2-S4 | Một branch; đợt A xóa, đợt B làm luật mới; review chung. |
| P2-T1 | Advisor chỉ còn `checkpoint`. |
| P2-T2 | Guard hợp tác chặn main ghi `runtime/**`. |
| P2-T4 | Planner phân loại `recover-lease`, `record-partial`, `redeliver`, `index-result`. |
| P2-CL | Việc tự dọn `runtime/` để sau Phase 2. |
| U1 | Sau cancel, writer còn sống: fence chặn tài nguyên mà writer có thể chạm tới, đối với writer khác. Việc không xung đột vẫn chạy. |
| U2 | `no-start`/veto có bằng chứng chưa chạy thì không tiêu lượt. Cấm tự lặp lại khi cùng lỗi pre-start chưa đổi nguyên nhân. |
| U3 | Rewind hoặc resume cùng việc thì giữ số lượt đã dùng. Chỉ việc khác có approval mới mới có ngân sách mới. |
| U4 | Revert conflict: user duyệt remediation trên baseline hiện tại, dùng ngân sách của việc gốc. |
| U5 | Cam kết khi workflow còn xác định được identity, CAS preimage và control đang sống. Ngoài phạm vi đó thì operator cách ly và ghi lại. |
| U6 | `DEFERRED` không còn control thì coi là settled. |
| **V1** | **Main có quyền tuyệt đối ngoài `runtime/**`**: không bị writer fence chặn. Đây là **ngoại lệ có chủ ý** so với U1 và D4 của phase 1, chỉ áp dụng cho main. Child, workflow khác và host publication vẫn bị fence chặn. |
| **V2** | Giữ `accept-as-is`, nhưng phải có quyết định riêng của user gắn đúng integration receipt. Không tạo delivery, không bỏ qua PRE/TESTING/review. |

| **W1** | Bỏ hẳn tool `authorize_scope`, marker `DIRECT_SCOPE`/`PLAN_SCOPE`, hộp thoại xác nhận và TTL 15 phút. Khi main dispatch, host tự suy ra scope từ `role` và `targets` khai trong task. Child vẫn bị kiểm tra role theo loại path, phải ghi đúng target đã khai, và không được ghi `runtime/**`. Inventory vẫn chặn khi có workflow v6 chưa terminal. |
| **W2** | Bỏ `verify_scope`. Tester chạy test bằng bash như bình thường. |
| **W3** | W1–W2 làm trong Phase 2, đợt B, cùng §9. |
| **W4** | Cách truyền `targets` (schema `task` của OMP không có trường này): thêm một dòng khai báo `TARGETS: <path>, <path>…` trong nội dung task. Host đọc dòng này ở `before_subagent_spawn`. Không có grant, hộp thoại hay TTL. Đây là khai báo của main (D6), child không sửa được. Writer không có dòng này ⇒ từ chối, kèm hướng dẫn thêm. |

Các quyết định của orchestrator được đánh dấu **[OC]**. Đã bỏ: OC4, OC8, OC12, phần mixed snapshot trong OC14, và **OC16** (grant theo conflict cho workflow chưa terminal). OC16 bị bỏ ở bản 4 để thu gọn, theo lựa chọn của user.

## 3. Mục tiêu, phi mục tiêu, anti-goal

**Mục tiêu**
- **G5.1** Mọi attempt đều đóng được bằng retirement (§4.3).
- **G5.2** Mọi workflow chưa terminal đều cancel được trong phạm vi U5 (§6, §7). Control còn sót lại sau terminal có thao tác bảo trì để xử lý (§6.6).
- **G5.3** Kết quả đã accepted hoặc sealed, và integration receipt, đều vô hiệu hóa được. Delivery mới luôn đi qua attempt bình thường (§5).
- **G5.4** Chỉ còn một nhánh v6.
- **G5.5** PRE chạy nhiều unit tuần tự, freshness tính theo input (§8).
- **G5.6** Main ghi được ngoài `runtime/**` mà không cần grant (§9).

Các mục tiêu trên được chứng minh bằng các kịch bản ở §12. Design không tự tuyên bố "không còn trạng thái kẹt" (m7).

**Phi mục tiêu**
- Tự dọn `runtime/`.
- Chia TESTING thành unit **[OC1]**.
- Nới parser.
- Sandbox, hoặc chặn tuyệt đối bash.
- Đọc archive cũ.
- Dependency graph tổng quát.
- Thêm service.

**Anti-goal**
- Lệnh sửa lỗi tạo ra delivery accepted.
- Launch lại khi lifecycle chưa rõ.
- Coi worktree là sandbox; coi cancel hoặc quét rỗng là bằng chứng writer đã dừng.
- Orchestrator tự tác động Git ngoài đường integrate thường.
- Orchestrator tự cấp lượt, tự cancel, hoặc tự vô hiệu hóa kết quả.
- Bypass CAS hoặc publication exclusion.
- Ghi đè thay đổi mới trong checkout để "đồng bộ".
- Invalidation xóa provenance, ngân sách hoặc quyết định của user.
- Đợt A làm vỡ đường v6 không profile.

## 4. Luật chung

### 4.1 Ba trục trạng thái của attempt

| Trục | Giá trị |
|---|---|
| lifecycle | `unclaimed`, `vetoed`, `open`, `terminal`, `interrupted` (đã qua §6) |
| git | `no_delta`, `retained`, `rejected`, `integrated`, `reverted`, `kept_as_is` |
| delivery | `pending`, `accepted`, `failed`, `not_started`, `not_delivered`, `cancelled` |

`git=rejected` không có nghĩa là delivery được accept. `git=integrated` cũng chưa phải accepted.

### 4.2 Định danh việc và lần chạy (B8, M4, M17, M21, U2, U3)

- **`work_id`**: định danh bất biến, **do approval cấp**. Approval của plan khai báo danh sách work cho từng role/phase.
  - Implementation và PRE: mỗi `unit_id` là một work.
  - Phase không có unit (TESTING, review, planning, và implementation không chia unit): một work mặc định cho mỗi cặp role/phase.
  - `work_id = (workflow, role, phase, unit_id|default, generation)`.
  - `generation` chỉ tăng khi một approval mới khai báo **việc thực sự mới** cho cùng khóa. Approval đó phải ghi rõ `new_generation: true`. Chỉ đổi intent digest thì không tăng `generation` **[OC15]**.
- **`occurrence_id`** = (`work_id`, số thứ tự occurrence). Occurrence mới được mở khi:
  - workflow vào lại phase (failure route, BLOCKED resume, `successor-rewind`). Chỉ mở cho các work **cần làm lại**: work có head bị invalidate hoặc stale, hoặc work chưa có kết quả. Work còn head hiệu lực và fresh thì **giữ nguyên**, không chạy lại. Riêng failure route TESTING → IMPLEMENTATION: TESTING `production_failure` sẽ invalidate các head implementation trong phạm vi lỗi, nên các work đó mở occurrence mới;
  - một head bị invalidate hoặc stale **ngay trong phase** (PRE unit bị stale, §8).
- Mỗi occurrence có tối đa một head hiệu lực.
- **Ordinal** tăng đơn điệu theo `work_id`.
- **Số lượt đã tiêu**: attempt có `lifecycle ∈ {open, terminal, interrupted}`. Attempt `not_started` có bằng chứng thì không tiêu lượt.
- **Ngân sách** = `slot_attempts` (5) + số grant (1) của `work_id`. Đổi occurrence **không** reset ngân sách.
- **Admission** của một occurrence cần đủ:
  1. lượt đã tiêu nhỏ hơn ngân sách;
  2. occurrence chưa có head hiệu lực;
  3. predecessor gần nhất đã retire;
  4. không có pending effect hoặc fence xung đột (§6.3);
  5. không còn debt chặn (§4.4).
- **Pre-start (M21)**: sau một `not_started` có bằng chứng, orchestrator **không được auto-retry** work đó. Chỉ được admit lại khi:
  - request có input liên quan khác đi (role, scope, prompt digest, baseline); hoặc
  - có bằng chứng nguyên nhân đã được xử lý, ghi dưới dạng decision có `reason_ref`; hoặc
  - user quyết định.

  Không cần đổi intent hay cấp work mới.
- Chỉ dùng một mã public: `slot_attempts_exhausted`. Lối ra gồm (1), (5), và (3) nếu có head hoặc receipt.
- **Lệnh (1)**: chỉ dùng khi mọi attempt của `work_id` đã retire. Lệnh gắn với `work_id` + `user_decision_ref` + `operation_id`. Replay không cộng thêm. Không hợp thức hóa lịch sử vượt ngân sách.
- Allocation, replay, `inspect` và inventory đều đọc cùng một projection (§4.5).

### 4.3 Retirement dùng chung

`interrupted`, `not_delivered` và `cancelled` dùng chung một logic: xác định đúng attempt, claim và boundary; ghi resolution; retire claim, boundary và `expected_review`; cấm giao delivery; cleanup có replay theo hash và theo attempt.

| Đường | Điều kiện | Quyền gọi | Hiệu lực riêng |
|---|---|---|---|
| (a) Giao thường | `terminal`, return hợp lệ, snapshot đã reconcile | Orchestrator | Như phase 1 |
| (b) `interrupted` (2) | Không có terminal, đã qua §6 phase 1 | Orchestrator | Như §6.1 phase 1 |
| (c) `not_delivered` (4) | `terminal` hoặc đã qua §6; return thiếu, sai hoặc không chấp nhận được | Orchestrator | Snapshot chưa integrate ⇒ `git=rejected`. Snapshot đã integrate ⇒ giữ `git=integrated`, phát sinh debt (§4.4). Không đụng tới Git. |
| (d) `cancelled` | Lệnh (5) | User | §6 |

### 4.4 Integration debt (B6, B10, M18)

- **Debt = Git effect chưa có settlement hiệu lực.** Mỗi integration receipt còn hiệu lực, tức chưa `reverted` và chưa `kept_as_is`, cần đúng một settlement hiệu lực. Settlement là một trong:
  - `delivered`: delivery của chính attempt đó được accept và còn hiệu lực;
  - `remediated`: delivery của remediation (gắn `debt_ref` = receipt này) được accept và còn hiệu lực;
  - `reverted` hoặc `kept_as_is` (§5.3, V2);
  - `empty`: bằng chứng delta rỗng, gồm OID của snapshot và tree trước/sau giống nhau. Replay xác minh được.
- Delivery của một settlement bị invalidate ⇒ settlement mất hiệu lực ⇒ debt mở lại.
- `integrated` + `delivery=pending` (đang chờ finalize) là **debt đang chờ**. Nó chỉ chặn các thao tác cần baseline sạch (transition tiến, completion). Finalize hợp lệ đóng nó bằng `delivered`.
- **Phạm vi chặn của debt mở** (mã `integrated_debt`):
  - transition tiến;
  - completion;
  - admission của work phía sau;
  - admission **thường** của cùng `work_id`.
- **Lineage**: các debt cùng `work_id` lập thành một lineage. Một remediation có thể gắn **nhiều** `debt_ref` cùng lineage; scope của nó là hợp các path của các receipt đó. Debt khác lineage không bao giờ được bỏ qua.
- **Remediation (M18)** là một occurrence đặc biệt của cùng `work_id`:
  - kế thừa ngân sách, role và loại path. Role bằng role của receipt **[OC14 sửa]**: PRE ⇒ tester, implementation ⇒ implementer. Receipt mixed không hợp lệ;
  - **authority scope** là hợp các path receipt đã kiểm, **không** đòi bằng scope đầy đủ của unit (`knowledge_execution_units.py:1680-1688` được nới cho riêng trường hợp này);
  - dispatch được ở phase của work gốc. Nếu workflow đang ở phase khác thì phải rewind trước (§5.4);
  - cần quyết định user (U4). Nếu approval gốc đã stale thì phải duyệt lại trước;
  - không được miễn lifecycle, fence, PRE/TESTING/review;
  - mỗi lineage có tối đa một remediation đang mở. Remediation thất bại (retire mà không accept) thì debt vẫn mở, và remediation kế tiếp cũng cần quyết định user;
  - remediation mà chính nó integrate rồi không giao được thì receipt của nó gia nhập cùng lineage.

### 4.5 Projection hiệu lực (M3, M12)

- **Lịch sử vật lý** là bất biến. Replay xác minh provenance của từng record theo thời điểm gốc. Payload đã bị cách ly thì không xác minh lại (§7).
- **Projection** là một fold thuần, chạy theo thứ tự CAS. Mỗi publication có `publication_seq` tăng đơn điệu theo workflow. Các fact ghi trong cùng một CAS là một **nhóm nguyên tử**, có thứ tự con cố định theo vị trí trong request.
- Đầu ra của projection: head hiệu lực, occurrence, số lượt đã tiêu, ngân sách, debt, fence, conflict theo tài nguyên, stale set, `cancel_plan` và maintenance được phép.
- **Mọi consumer** (admission, transition, aggregate PRE, completion, `inspect`, inventory, scope guard) đều đọc projection này. Đây là "một bộ luật" duy nhất.
- **Gắn seal/use**: evidence được seal bên ngoài publication được gắn vào publication **đầu tiên** công nhận nó (link, receipt, approval). "Use" là mỗi lần một publication tham chiếu evidence đó.

## 5. Lệnh (3): successor (B4, B7, B11, M12)

### 5.1 Một đường: invalidate head

- Target là **head hiệu lực** trong cùng workflow, thuộc một trong ba loại:
  - delivery accepted của một occurrence;
  - evidence đã seal;
  - integration receipt.
- Có CAS trên revision và trên head. Cấm fork, cycle, target đã stale, target thuộc workflow khác.
- Không invalidate được evidence xác thực lifecycle, claim, consent hay operation receipt.
- Approval không là target trực tiếp **[OC5]**. Approval mà căn cứ bị stale thì cũng stale theo.
- Không có `replace`. Delivery mới luôn đi qua attempt thường và trở thành head kế tiếp. Chuỗi head giữ root identity.
- Record của successor: `kind ∈ {invalidate, revert, accept-as-is}`, `target`, `reason`, `user_decision_ref`, `operation_id`, `publication_seq`, `stale[]`, `rewind_to?`, `git?`.

### 5.2 Quan hệ hai chiều giữa receipt và delivery (B11)

- Delivery accepted mà có integration receipt sẽ **gắn chặt** với receipt đó: `delivery.receipt_ref` ↔ `receipt.delivery_ref`.
- Invalidate delivery ⇒ debt mở cho receipt (§4.4).
- `revert` receipt ⇒ delivery gắn với nó **mất hiệu lực** trong cùng CAS: được tính như invalidate delivery, dùng cùng cutoff và cùng rewind.
- `accept-as-is` không làm mất hiệu lực delivery nào. Nó chỉ settle debt, và chỉ áp dụng khi không có delivery accepted gắn với receipt.
- Git disposition chỉ đánh stale các kết quả **phụ thuộc** vào receipt hoặc delivery đó (§5.4). Không đánh stale lần nữa các kết quả không phụ thuộc.

### 5.3 Revert dùng chung đường publication Git (M6, U4)

- Quy trình: reserve (pending receipt) → Git transaction có marker (update-ref theo CAS trên baseline đã kiểm) → settle → commit receipt. Làm trên worktree riêng của host. Pin: target ref, snapshot OID, baseline, revert OID, các path.
- Replay cùng operation trả lại kết quả cũ; không bao giờ revert hai lần.
- Conflict hoặc drift **trước** Git CAS: từ chối, không có effect. User duyệt remediation (§4.4).
- Crash **sau** Git CAS: xử lý theo §6.2b. Revert đã xảy ra ⇒ receipt `reverted`, settlement `reverted` (m6).

### 5.4 Stale, cutoff và rewind (B11, M12)

- **Hai CAS khác nhau**:
  - `target_seq`: CAS đã tạo hoặc seal hoặc accept target. Lấy CAS **sớm nhất** trong số đó; seal và accept cùng một CAS thì dùng chung seq.
  - `correction_seq`: CAS của lệnh (3) hiện tại.
- **Bị invalidate** gồm: chính target; các kết quả nghiệp vụ gắn trực tiếp với target, kể cả cùng nhóm nguyên tử với target; delivery hoặc receipt gắn hai chiều (§5.2).
- **Stale** gồm mọi lần use có `target_seq < seq < correction_seq`, theo dòng thực thi, kể cả vòng lặp. Chỉ áp dụng cho evidence, return, approval và aggregate. Không áp dụng cho control, provenance, grant, quyết định user, ngân sách, và các fact cùng nhóm nguyên tử với correction.
- **Rewind** đưa workflow về phase **sớm nhất** trong:
  - phase đã tạo target (phải tái lập target);
  - các phase có use bị stale;
  - bước approval nếu căn cứ approval bị stale.
- Rewind chỉ chạy khi frontier đã đóng: không còn attempt mở, pending effect chưa ghi nhận, hold hay fence xung đột. Nếu chưa đóng, lệnh (3) từ chối và trả danh sách việc cần làm trước.
- Rewind là transition host `successor-rewind`. Nó mở occurrence mới **chỉ** cho các work bị invalidate hoặc stale (§4.2). Không có gì tự chạy lại.

## 6. Lệnh (5): cancel và bảo trì (B1, B3, B9, M1, M7, M10, M11, U1, V1)

### 6.1 Một thao tác host riêng

`cancel` là một action host, dùng chung publication exclusion và CAS với các action khác. Nó ghi transition `cancelled → CANCELLED` và audit để replay được; replay xác minh cancel theo dữ kiện của chính cancel. `cancel_plan` là **kết quả đọc** của cùng hàm phân loại control mà `submit` dùng. Nó không được persist và không mang authority riêng.

### 6.2 Xử lý control đang chặn

**a. Control chưa có effect**

| Control | Xử lý |
|---|---|
| Lock đang bị một publisher sống giữ | Chờ, rồi reload. Không cướp lock. |
| Lock mồ côi quy được nguồn (kể cả lock bootstrap) | `recover-lock`, rồi cancel |
| Lock mồ côi không quy được nguồn | Ngoài phạm vi U5: báo lỗi, operator cách ly và ghi lại |
| Pending Git effect mà marker/ref chứng minh **chưa** xảy ra (integrate, revert, plan publication) | Cancel ghi disposition hủy reservation, trong cùng CAS |
| Indexed hold, prepared finalization | Settlement có provenance; không publish delivery |
| Partial recovery, planner window, parent writer, delegated writer | Retire control logic; quyền ghi còn sống chuyển thành writer fence (§6.3) |
| Attempt mở, claim, boundary, `expected_review` | Retirement theo đường (d) |
| `policy` null | Cancel không cần policy, intent hay approval |
| Stop fence | Settlement append-only, gắn workflow, hash của fence và cancellation receipt **[OC9]** |

**b. Pending Git effect đã xảy ra (B9)**

Marker chứng minh effect đã xảy ra, nhưng host chết trước state CAS. Khi đó **tách việc ghi nhận effect khỏi việc đồng bộ checkout**:
- Ghi receipt cho effect thực tế (integrated, reverted, plan committed) theo đúng OID trong marker. Không chạy Git lần thứ hai.
- Nếu checkout, index hoặc file đích đã bị đổi so với postimage, ghi thêm diagnostic `checkout_drift` gồm danh sách path, và đặt fence cho các path đó (§6.3). **Không** ghi đè thay đổi mới. **Không** tự approve proposal của plan publication.
- Effect integrate mà delivery không được accept thì sinh debt (§4.4). Debt này đi theo workflow CANCELLED và được báo cho user.
- Áp dụng giống nhau cho integrate, revert và plan publication. Sau đó cancel chạy bình thường.

### 6.3 Writer fence (U1, V1, M10)

- Attempt bị retire mà writer chưa qua §6 phase 1, hoặc có `checkout_drift`, sẽ sinh fence trên tài nguyên writer có thể ghi: allowed paths, worktree, nhánh `knowledge-attempt/*`, path của delegated writer, path bị drift.
- Ref đích chỉ host được publish thì không bị fence theo nghĩa writer. Ngay trước mỗi Git publication, host kiểm tra dưới exclusion xem path của delta có giao với path đang bị fence không.
- Mỗi fence ghi rõ **nguyên nhân**: `writer_alive_or_unknown` hoặc `checkout_drift`. Mỗi nguyên nhân có nghĩa vụ release riêng (§6.6).
- Fence chặn admission, grant và host publication của mọi workflow, khi tài nguyên được yêu cầu **giao** với fence.
- **Main không bị chặn (V1)**. `inspect` và hook main hiển thị cảnh báo khi main ghi vào path đang bị fence.

### 6.4 Race (M7)

Phân xử bằng CAS dưới publication exclusion:
- cancel đến trước admission: reservation mất hiệu lực, không spawn;
- admission đến trước cancel: retire claim, kèm fence nếu writer chưa an toàn;
- terminal hoặc integration đến trước cancel: reload, ghi theo Git thực tế (§6.2b), rồi mới cancel;
- callback đến sau khi đã retire: xác thực đúng attempt/claim/child; chỉ append late evidence; không mở lại lifecycle; không integrate;
- crash khi đang cleanup: replay theo đúng attempt.

### 6.5 Inventory và grant (M1, U6, m5; bỏ OC16)

- **Phân loại envelope** trước validator, dựa trên `definition`, `workflow_id`, `current_state`, profile marker và `projection_version`. Record v6 tạo trước Phase 2 (không có `projection_version`) và record S/Harness/v5 đều là `legacy`: chỉ đọc envelope và các control file.
- **Luật grant giữ như phase 1, chỉ có hai thay đổi** (thu gọn, B12):
  1. Workflow **chưa terminal** trong checkout: chặn grant child (DIRECT, planning, verify) của toàn checkout, như hiện tại (`knowledge-scope-guard.mjs:95-108`). Riêng grant `coordination`/`planning` của chính workflow đó vẫn theo phase 1. Không có reservation theo tài nguyên.
  2. Workflow **terminal** (`COMPLETED`, `CANCELLED`, `DEFERRED`; U6): chỉ chặn theo **conflict tài nguyên** với các live control còn lại (writer fence chưa release, pending effect chưa ghi nhận, delegated writer, lock). Workflow terminal không còn control nào thì không chặn gì.
- **Control không xác định được tài nguyên** (lock không rõ nguồn; legacy có control file sống; ref control hỏng ngoài phạm vi §7): coi là conflict với mọi thứ, mã `unsupported_live_control`. Operator cách ly theo U5.
- Inventory, resource admission (`knowledge_operations.py:594-610,1108-1112`), scope guard và `inspect` dùng **chung** một hàm phân loại.

### 6.6 Bảo trì sau terminal (M11, M19)

Workflow terminal chỉ được thực hiện các thao tác maintenance sau, không có business action:
- `recover-lock`, kể cả lock bootstrap;
- replay cleanup của retirement;
- ghi nhận pending effect (§6.2b);
- `settle-uncertain-effect` (B13, xem bên dưới);
- **`accept-as-is` cho debt còn lại** (sau advisory): đây là successor duy nhất được phép ở terminal. Áp dụng khi:
  - receipt có debt mở, gồm cả receipt `uncertain` sau `settle-uncertain-effect`;
  - không có delivery accepted nào gắn với receipt;
  - có quyết định user riêng gắn đúng receipt (V2).

  Hiệu lực: receipt chuyển sang `kept_as_is` trên baseline đã kiểm, dưới CAS và publication exclusion. Thao tác này không tạo delivery, không đánh stale, không rewind, không chạy Git, không mở lại business action. Debt của workflow CANCELLED mà không ai settle thì vẫn chỉ là cảnh báo (§6.2b), không chặn checkout. `revert` và `invalidate` không chạy được sau terminal.
- `release-fence`: **nghĩa vụ tách theo nguyên nhân**. Một tài nguyên chỉ hết conflict khi **mọi** nghĩa vụ trên nó đã settle.

| Nguyên nhân | Điều kiện release |
|---|---|
| `writer_alive_or_unknown` | Host của attempt **đã thoát** (đúng PID và start time, §6 phase 1) **và** một trong hai: (i) quét không thấy descendant; (ii) user quyết định trên danh sách descendant đã quét **sau khi** host thoát. Quyết định user không thay được điều kiện host đã thoát. |
| `checkout_drift` | Bằng chứng drift đã được xử lý: path về đúng postimage, hoặc user quyết định nhận trạng thái hiện tại làm baseline, kèm danh sách path và hash. |

Stop fence đã settle và writer fence chưa release có thể cùng tồn tại; projection báo riêng từng cái.

**`settle-uncertain-effect` (B13).** Dùng cho pending effect (integrate, revert, plan publication) mà **không chứng minh được** đã xảy ra hay chưa, ví dụ marker hỏng hoặc ref đã đổi, nhưng vẫn xác định được reservation, ref đích và danh sách path.
1. **Điều kiện**: publisher của reservation và writer có liên quan đã bị loại trừ khả năng còn thực hiện effect. Publisher: host đã thoát, theo đúng PID và start time. Writer: các nghĩa vụ `writer_alive_or_unknown` trên cùng path đã settle. Phải có quyết định của user.
2. **Hiệu lực**, dưới CAS và publication exclusion:
   - user xác nhận **baseline hiện tại** trên đúng ref và path đã kiểm. Record ghi lại OID của ref, hash của từng path và `user_decision_ref`;
   - reservation chuyển sang `settled_uncertain`, bất biến, replay được. Reservation và provenance lịch sử giữ nguyên;
   - **không** giả định effect đã xảy ra hay chưa; không tạo delivery; không chạy Git lần nữa; không release các nghĩa vụ fence khác.
3. Nếu reservation thuộc integrate hoặc revert của một receipt, receipt mang trạng thái `uncertain`. Debt của receipt đó (§4.4) chỉ đóng bằng một settlement thông thường do user chọn tiếp. Workflow chưa terminal được chọn mọi settlement ở §4.4. Workflow đã terminal chỉ có `accept-as-is` maintenance (danh sách ở trên).
4. Ranh giới U5: nếu **không xác định được** ref đích hoặc danh sách path của reservation, đây là mất control thiết yếu, ngoài U5. Trường hợp này báo `unsupported_live_control` và để operator cách ly. Không bao giờ âm thầm coi effect là chưa xảy ra.

## 7. Dữ liệu hỏng (B5, B13, M13, U5)

Phân loại theo **vai trò của ref trong record**, không theo loại file.

| Ref | Vai trò | Khi hỏng |
|---|---|---|
| Record attempt, boundary, claim | control | Từ chối thao tác phụ thuộc (`corrupt_control`). Cancel vẫn chạy theo **recovery anchor** bên dưới. |
| Operation chain, journal, marker | control | Như trên. Không integrate/revert theo OID do caller khai. Pending effect không xác định được thì coi là **có thể đã xảy ra**: không hủy reservation, đặt fence trên các path đã biết. |
| Stop fence | control | Coi như fence đang tồn tại. Cancel settle được nhờ quyết định user, vì identity có trong tên file. |
| Return, report, manifest, payload evidence đã seal | business | **Cách ly**: record `quarantine` gồm pointer, SHA ghi nhận, SHA quan sát được và quyết định user. Replay xác minh record quarantine và provenance, **không** xác minh lại payload; payload không bao giờ được dùng lại. (3) `invalidate` hoặc (5) chạy được. |

**Recovery anchor (B13)** dùng cho cancel khi một phần control hỏng nhưng vẫn còn trong U5, tức còn identity và preimage hiện tại.
- Cancel ghi một record `recovery_anchor` bất biến gồm:
  - SHA preimage state hiện tại;
  - danh sách control **còn xác minh được**, kèm hash;
  - danh sách ref control hỏng, kèm SHA quan sát được;
  - `operation_id` của chính cancel;
  - quyết định user.
- Sau anchor, replay **bắt đầu từ anchor**: xác minh anchor và các record sau nó. Phần chain trước anchor chỉ được dùng như bằng chứng lịch sử, không còn là điều kiện replay. Idempotency của cancel dựa trên `operation_id` trong anchor.
- Mọi protection suy ra được từ control hỏng đều được **giữ bảo thủ**: attempt có thể còn writer ⇒ fence `writer_alive_or_unknown` trên mọi allowed path đã biết; effect có thể đã xảy ra ⇒ không hủy, chỉ ghi nhận.
- Nếu không xác định được allowed paths, hoặc không xác định được effect có thể đã chạm path nào, thì đó là giới hạn U5. Control được báo `unsupported_live_control` cho tới khi operator cách ly.
- `inspect` có **degraded view**: gom lỗi độc lập, trả `corrupt_refs` kèm vai trò, không dừng ở lỗi đầu tiên. State JSON gốc không đọc được thì ngoài phạm vi.

## 8. PRE nhiều unit (M5, M14, M20)

- Verification-plan khai báo **danh sách PRE unit tuần tự**, được pin trong approval. Mỗi unit gồm:
  - `unit_id` (cũng là `work_id`), vector/check ID, selector;
  - **`inputs`**: các file/glob unit đọc;
  - `test_write_scope` (có thể rỗng);
  - `required` hoặc `optional`.
- Vector trùng giữa các unit ⇒ plan bị từ chối khi publish approval.
- Parser execution unit nhận thêm `(PRE_IMPLEMENT_TESTING, tester)`.
- Chỉ dispatch **unit hợp lệ kế tiếp**: unit đầu tiên không có kết quả hiệu lực và fresh, cũng không có `skipped`. `test_artifact_failure` quay lại đúng unit đó, cùng `work_id` và occurrence.
- **Freshness (M20)**:
  - Mỗi kết quả ghi lại **baseline quan sát được lúc chạy**: OID của checkout cộng fingerprint của `inputs` **sau** delta của chính unit (delta đã được integrate).
  - Fresh khi fingerprint hiện tại khớp. Delta của chính unit không bao giờ tự làm stale unit đó.
  - Thay đổi **sau** observation (do unit sau, hoặc remediation) ghi vào `inputs` của unit ⇒ unit stale ⇒ mở occurrence mới trong phase (§4.2).
  - Unit thiếu `inputs`: mọi ghi của PRE **sau** observation đều làm unit stale (bảo thủ).
  - **Stale do input khác với user withdrawal**: stale **không** sinh debt và không revert test đã integrate. Unit chỉ chạy lại trên baseline mới; kết quả mới thay head. Chỉ khi user invalidate hoặc revert theo §5 thì mới phát sinh debt.
- **Optional**: `skipped` cần quyết định của orchestrator, có ghi lại. Đây là kết quả hiệu lực, không phải pass, và không dispatch lại.
- **Aggregate** gồm vector ID của các unit required cộng optional đã chọn chạy. Mỗi ID có đúng một kết quả fresh. `baseline_ready` chỉ dựa trên aggregate.
- **PRE không có nghĩa vụ** (zero-obligation, `wf_feature_development/state-model.md:126-134`): vẫn bắt buộc một attempt tester với report và manifest rỗng, như hiện tại. Aggregate rỗng **không** tự thân là delivery.
- Quy tắc cho planner: reuse test và chạy theo selector; test mới chỉ cho hành vi mới hoặc edge case có tên; mỗi unit khoảng ≤ 8 vector hoặc ≤ 3 file. TESTING giữ một unit **[OC1]**.

## 9. Quyền ghi của main (V1, M9, M16, P2-T2)

- Nhánh main được xử lý **trước** grant coordination và trước kiểm tra role. Grant coordination không còn ràng buộc main.
- **Chính sách theo khả năng xác định effect**, không theo tên tool:
  - mutation xác định đủ tập đích (`edit`, `write`, `ast_edit`, `apply_patch`, `notebook_edit`, move/delete, LSP `rename`/`rename_file` có workspace edit): tính tập đích thực tế (resolve symlink, junction, alias hoa thường, path chưa tồn tại theo thư mục cha gần nhất). Có bất kỳ đích nào thuộc `runtime/**` của bất kỳ worktree nào trong repo ⇒ từ chối cả batch;
  - mutation không xác định được đích (LSP `code_actions` không preview, command adapter): chỉ cho chạy qua preview/apply có kiểm soát, nếu adapter hỗ trợ. Không có thì từ chối **[OC13]**.
- Planner lập **inventory các adapter mutation thực tế**, gồm MCP (ví dụ IntelliJ), cho biết adapter nào đi qua hook nào, và ghi giới hạn của guard hợp tác.
- Bash của main: từ chối khi lệnh chứa path runtime rõ ràng. Bash gián tiếp là giới hạn đã biết.
- Main **không** bị writer fence chặn (V1), chỉ nhận cảnh báo.
- Child giữ nguyên role, scope và grant. Main không được ghi qua đường host nội bộ.

### 9.1 Scope của child do host suy ra (W1, W2)

- **Bỏ**:
  - tool `authorize_scope` và `verify_scope`;
  - marker `DIRECT_SCOPE`/`PLAN_SCOPE` và các hàm `before`/`route` dựa trên grant;
  - hộp thoại `ctx.ui.confirm`;
  - TTL 15 phút;
  - mode `coordination` (main đã có quyền theo V1).
- **Khai báo khi dispatch (W4)**: mỗi task item của main có đúng một dòng `TARGETS: …` trong nội dung task, liệt kê path hoặc glob trong checkout. Role lấy từ field `agent` của task. Không cần xác nhận UI. Writer thiếu dòng này, có nhiều hơn một dòng, hoặc dòng không phân tích được ⇒ từ chối cả batch trước khi spawn.
- Ngay lúc dispatch, host kiểm tra:
  1. role thuộc tập writer (`implementer`, `tester`, `worker`, `planner`); các role chỉ đọc không cần khai target;
  2. mỗi target đúng loại path của role (§7.3 phase 1): implementer và worker chỉ production; tester chỉ test; planner chỉ `.agents/plans/**`;
  3. không target nào resolve vào `runtime/**` (§9);
  4. **inventory**: luật phase 1 giữ nguyên với workflow chưa terminal (§6.5). Workflow terminal thì chặn theo conflict tài nguyên. Không còn kiểm tra theo grant.
- Khi child ghi, theo luồng phase 1 (`currentChild`, `route`): path phải nằm trong `targets` đã khai **và** đúng loại path của role. Identity của child vẫn gắn với native start và session file.
- **Child thuộc workflow v6** (có claim hoặc attempt): scope lấy từ `allowed_paths` của attempt như phase 1. Không cần khai `targets` riêng.
- **Tester chạy test**: dùng bash bình thường. Kiểm tra hợp tác của bash child giữ như hiện tại (`enforce-agent-boundaries.mjs`). Không còn grant verify.
- Đây vẫn là **guard hợp tác**, không phải sandbox. Lớp chặn cuối vẫn là kiểm tra delta khi integrate (§7.4 phase 1) đối với child v6.
- **Cập nhật**: `WORKFLOW_ROUTER.md` (bỏ bước `authorize_scope` trong DIRECT), `RUNTIME_CONTRACT.md#omp-scoped-admission`, `ORCHESTRATOR.md`, `DISPATCH_CONTRACT.md`, `core-admission.md`, `KNOWLEDGE_V2_SMOKE.md`, và các test của grant (CR-001/003, `verify_scope`).

## 10. Đợt A: điểm cutover chạy được độc lập (M8)

1. Chuyển helper chung **trước** khi xóa định nghĩa:
   - helper rejection mà `knowledge_core.py:129-143,256-260`, `knowledge_transition.py:426-435,449-457`, `knowledge_transition_history.py:124-125` dùng;
   - giữ `knowledge_native.journal` (lifecycle, được dùng ở `knowledge_operations.py:1086-1088`).
2. Xóa root enrollment, router và reader profile cùng schema enum, validator, adapter và CI selector tương ứng.
3. Xóa file, sau khi đã chuyển coverage generic sang chỗ khác:
   - `knowledge-native-guard.mjs`, `knowledge_owner_recovery.py`, `knowledge_recovery_signature.mjs`;
   - appendix S, HARNESS, LEGACY;
   - `test_harness_admission.py`, `test_knowledge_native_enrollment.py`, `test_knowledge_native_guard.mjs`, `test_s_native_correction_host.mjs`, `test_knowledge_return_correction.py`, `test_knowledge_return_correction_lifecycle.py`.
4. Các module retry, correction và rejection: chỉ gỡ nhánh profile nếu v6 còn cần; phần không còn caller thì xóa. Đợt B thay chúng bằng projection.
5. Giữ trần non-S hiện tại (2) và slot hiện tại cho tới đợt B.
6. Advisor: xóa `enforce` và `observe`. Bỏ `publish_flex_native`.
7. Chứng minh riêng cho đợt A: v6 không profile chạy trọn vòng; recovery generic và checkpoint vẫn hoạt động; CI xanh.

Đợt B gồm §4–§9, §9.1 và §11.

## 11. Contract

- Thêm `RUNTIME_RECOVERY_CORRECTION.md`, thay cho `RUNTIME_APPENDIX_RECOVERY.md` và các luật S/Harness. Nội dung gồm:
  - §4–§8 của design này;
  - các thao tác generic giữ lại: `no-start`, `recover-parent`/`recover-writer`, `recover-lock`/`recover-orphan-arm`, `request-stop`, `interrupted`, `reconcile-snapshot`, `cancel`, `release-fence`, `settle-uncertain-effect`;
  - các thao tác P2-T4 mà planner chọn giữ.
- Cập nhật: `RUNTIME_CONTRACT.md`, `DISPATCH_CONTRACT.md`, `RESULT_CONTRACT.md`, `TESTING_CONTRACT.md`, `PLANNING_CONTRACT.md`, `TEST_SCOPE_SELECTOR.md`, `ORCHESTRATOR.md`, `WORKFLOW_ROUTER.md` (quyền main, grant theo conflict), `wf_*/state-model.md` (`cancelled` từ mọi state chưa terminal, `successor-rewind`, PRE nhiều unit), domain docs và CI.

## 12. Kịch bản chấp nhận (đề xuất, chưa chạy)

**Ngõ cụt và debt**

1. N1 có delta: (4) ⇒ `not_delivered` + debt; transition tiến bị từ chối `integrated_debt`. (3) `revert` ⇒ settlement `reverted` ⇒ attempt PRE mới tới `baseline_ready`.
2. N1 delta rỗng ⇒ settlement `empty`, replay xác minh được, không tạo commit.
3. N1 revert conflict ⇒ không có effect. User duyệt remediation ⇒ attempt tester gắn `debt_ref`, scope = path receipt (nhỏ hơn scope của unit), được admit dù debt còn mở. Accept ⇒ settlement `remediated` ⇒ **replay không sinh lại debt**. Invalidate delivery của remediation ⇒ debt mở lại.
4. Remediation integrate rồi không giao được ⇒ receipt của nó gia nhập lineage; remediation kế tiếp gắn cả hai `debt_ref`, cần quyết định user. Debt khác lineage vẫn chặn.
5. `accept-as-is` (V2) ⇒ `kept_as_is`, không tạo delivery, PRE vẫn chạy.
6. `integrated` + `pending` ⇒ debt đang chờ; finalize ⇒ `delivered`.
7. Revert receipt của implementation đã accepted ⇒ delivery mất hiệu lực trong cùng CAS ⇒ TESTING/review sau đó stale ⇒ rewind về IMPLEMENTATION.
8. N2: lượt 1–5 được, lượt 6 bị từ chối; (1) có quyết định ⇒ được; orchestrator tự gọi (1) ⇒ từ chối; replay ⇒ không cộng hai lần.
9. N2/M17: TESTING `production_failure` ⇒ IMPLEMENTATION; chỉ các work implementation trong phạm vi lỗi mở occurrence mới; work còn fresh không chạy lại; số lượt giữ nguyên.
10. M17: approval mới có `new_generation: true` ⇒ `work_id` mới có ngân sách mới; chỉ đổi intent digest ⇒ cùng `work_id`.
11. M21: một `not_started` ⇒ auto-retry cùng input bị từ chối; đổi input, có decision `reason_ref`, hoặc user quyết ⇒ được admit.
12. N3: cancel khi claim/boundary mở ⇒ CANCELLED ⇒ terminal không còn control ⇒ grant toàn checkout trở lại bình thường.
13. N4 stop fence ⇒ cancel settle.
14. N6 `policy` null + lock bootstrap mồ côi ⇒ `recover-lock` ⇒ cancel.
15. N9 DEFERRED không còn control ⇒ không chặn.
16. N10 pending trước Git CAS + drift ⇒ cancel hủy reservation.
17. B9: Git CAS đã xong, host chết, file đích bị đổi ⇒ cancel ghi effect + `checkout_drift` + fence; không ghi đè, không chạy Git lần hai.
18. `963f…` (fixture): (a) cancel ⇒ CANCELLED; (b) (4) [+ (1)] ⇒ attempt PRE thay thế tới `baseline_ready`.

**Cancel, fence, inventory**

19. A1: cancel khi có hold, finalization, partial recovery, planner window.
20. A6: race cancel/admission/start/terminal/callback.
21. Workflow chưa terminal ⇒ grant child toàn checkout bị chặn như phase 1; main vẫn ghi được (V1).
22. A7/U1: workflow CANCELLED có writer sống ⇒ child hoặc workflow khác cùng path bị chặn, khác path thì được; host publication có delta giao fence ⇒ từ chối; main ghi được, kèm cảnh báo.
23. M19: fence `writer_alive_or_unknown` + `checkout_drift` cùng path ⇒ xử lý drift chưa release được writer; host còn sống thì quyết định user không release được; host đã thoát + scan âm tính + drift đã xử lý ⇒ hết conflict.
24. A18/m5: legacy terminal không có control ⇒ không chặn; có lock sống ⇒ `unsupported_live_control`.

**Successor**

25. A9: invalidate A ⇒ B ⇒ invalidate B ⇒ C. Fork/cycle bị từ chối. Replay ổn định.
26. A10: (3) khi còn attempt mở ⇒ từ chối, kèm danh sách việc cần làm trước.
27. B11: invalidate PRE vừa accepted, chưa có use nào ⇒ vẫn rewind về PRE (phase tạo target). Seal và accept cùng CAS ⇒ target bị invalidate đúng. Cutoff: correction và các fact cùng CAS không bị stale. Vòng TESTING → IMPLEMENTATION → TESTING sau target ⇒ cả hai lần TESTING stale.

**PRE**

28. M20: unit 1 tạo test T và có T trong `inputs` ⇒ không tự stale. Unit 2 sửa fixture F thuộc `inputs` của unit 1 ⇒ unit 1 stale, chạy lại trên baseline mới, không sinh debt, không revert T.
29. A15: optional `skipped`; vector trùng ⇒ plan bị từ chối; PRE không có nghĩa vụ ⇒ vẫn có attempt tester với report/manifest rỗng.

**Dữ liệu hỏng, quyền main, một nhánh**

30. A13: hỏng từng loại ref theo bảng §7. Return hỏng ⇒ quarantine ⇒ invalidate ⇒ admission tiếp theo không kẹt.
31. B13: operation chain hỏng ở giữa, preimage hiện tại đọc được ⇒ cancel ghi `recovery_anchor`; replay từ anchor; replay cùng `operation_id` cho kết quả ổn định; pending không xác định ⇒ không hủy, chỉ đặt fence. Sau khi host publisher đã thoát và nghĩa vụ writer đã settle, user gọi `settle-uncertain-effect` ⇒ reservation thành `settled_uncertain`, receipt `uncertain` còn debt ⇒ user gọi `accept-as-is` maintenance trên workflow CANCELLED ⇒ receipt thành `kept_as_is`, debt đóng. Toàn bộ chuỗi không tạo delivery, không rewind, không có Git mutation ⇒ replay ổn định ⇒ hết conflict khi mọi nghĩa vụ fence đã settle. Gọi `revert` hoặc `invalidate` trên workflow terminal ⇒ từ chối. Gọi khi host publisher còn sống ⇒ từ chối. Không xác định được ref hoặc path ⇒ `unsupported_live_control`.
32. A19: quyền main theo §9.
32a. W1: main dispatch implementer với `targets` là path production, không gọi tool nào khác ⇒ child ghi được đúng target đó. Ghi ngoài target, ghi path test, hoặc ghi `runtime/**` ⇒ từ chối. Dispatch tester với target production ⇒ từ chối ngay lúc dispatch. Dispatch writer khi có workflow v6 chưa terminal ⇒ từ chối. Không còn tool `authorize_scope` hay `verify_scope`, không còn marker.
32b. W2: tester chạy test bằng bash, không qua grant.
33. A20: đợt A chạy độc lập.
34. Không lệnh nào trong (1)–(5) tạo delivery accepted hoặc tự launch.

## 13. Rủi ro và đánh đổi

- **Được:**
  - mọi ngõ cụt N1–N10 đều có đường xử lý, chứng minh qua §12;
  - một projection thay cho các reader theo nhánh;
  - khoảng 7,2k dòng **ứng viên** xóa.
- **Tiêu chí "gọn"** — chỉ còn:
  - một projection;
  - một retirement;
  - một đường Git cho integrate, revert và plan publication;
  - một thao tác successor (`invalidate`, kèm Git disposition);
  - một phép phân loại control;
  - luật grant của phase 1 giữ nguyên cho workflow chưa terminal (bỏ OC16).

  Không thêm profile hoặc service.
- **Chấp nhận:**
  - bash gián tiếp ghi được runtime;
  - main ghi được path đang bị fence (V1);
  - stale tính bảo thủ;
  - không có trần ở mức workflow;
  - các trường hợp ngoài phạm vi U5 cần operator.
- **Rủi ro cao:**
  - `work_id` và occurrence đổi cách tính slot, ảnh hưởng mọi consumer;
  - settlement của debt và recovery anchor là cơ chế mới;
  - đợt A sửa khoảng 25 file.
- **Giảm rủi ro:**
  - đợt A có chứng minh riêng;
  - mọi consumer dùng chung projection và hàm phân loại;
  - race và crash được test qua `_serve_request` thật.

## 14. Để planner/builder quyết

- Tên field và schema: ba trục trạng thái, `work_id`/`generation`, occurrence, `publication_seq`, `projection_version`, successor, settlement, quarantine, `recovery_anchor`, fence + nguyên nhân, `checkout_drift`, PRE unit `inputs`.
- Nơi đặt module, mapping caller, phân loại P2-T4.
- Inventory adapter mutation (§9).
- Cách resolve path và nhận diện path runtime trong bash.
- Cách tính fingerprint `inputs`.
- Ánh xạ coverage, thứ tự contract và CI.

## 15. Quy trình

Shadow workflow theo `progress.md`: bản nháp 4.1 → **user duyệt design** → planner (4 artifact, grant `planning`) → **user duyệt plan** → worktree từ `01ed3c0` → PRE → đợt A → chứng minh đợt A → đợt B → TESTING → review → merge → restart OMP.
