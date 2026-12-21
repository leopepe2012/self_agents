# Review độc lập lượt 3 — Phase 2

**Verdict: `reconsider` — giữ kiến trúc, chưa đủ điều kiện giao planner lập implementation-ready plan.**

Bản 3 giải quyết phần lớn vấn đề trước. Còn **4 blocker và 5 major**, chủ yếu ở tương tác giữa projection, Git disposition, admission và maintenance. Không cần mở lại V1/V2.

**SHA-256 bản nháp 3:** `e9f154019ee28eee717c7caf3a3f16b4adc6d7daf4e9aeac29dd2fbea6a28506` — theo `progress.md:109`. **Chưa xác minh độc lập**: guard read-only từ chối lệnh `Get-FileHash`; công cụ đọc hiện có không cung cấp digest nội dung. Không coi giá trị này là checksum đã tự tính.

`Fact` dưới đây là dữ kiện design/source; `[Inference]` là hệ quả suy ra. Đường dẫn code tương đối với `.agents/scripts/`.

## 1. Trạng thái finding cũ

### Lượt 2

| ID | Trạng thái | Design v3 | Nhận xét |
|---|---|---|---|
| B6 | partial | §4.4, §5.2 | Đã mở admission remediation; predicate debt chưa phản ánh settlement bằng remediation. |
| B7 | closed | §4.2, §5.1 | Bỏ `replace`; delivery mới qua attempt thường. |
| B8 | partial | §4.2, §8 | Đã tách work/occurrence; identity khi đổi intent và occurrence trong cùng phase còn mâu thuẫn. |
| B9 | closed | §6.2b, §12.15 | Ghi nhận effect độc lập checkout, bao gồm plan publication. |
| M10 | partial | §6.3–6.5 | Đã chốt V1; thiếu reservation của writer đang hoạt động và grant ngoài workflow. |
| M11 | partial | §6.6 | Có maintenance nhưng điều kiện release chưa bảo toàn §6 Phase 1. |
| M12 | partial | §4.5, §5.4 | Có cutoff; thiếu invalidation cùng CAS và rewind về phase tạo target. |
| M13 | partial | §7 | Quarantine payload đúng hướng; hỏng operation chain chưa có replay an toàn. |
| M14 | partial | §8 | Có input fingerprint và skip; invalidation của unit integrated và PRE rỗng chưa khép kín. |
| M15 | closed | §4.4 | Bỏ mixed snapshot, giữ role/kind. |
| M16 | closed | §9 | Policy theo effect, adapter inventory thuộc planner. |
| m4 | closed | §4.2 | Grant sau retirement, bind quyết định và operation. |
| m5 | closed | §6.5 | Có discriminator `projection_version`. |
| m6 | closed | §5.3, §6.2b | Revert đã xảy ra đóng debt. |
| m7 | closed | §3, §13 | Không còn cam kết tuyệt đối ngoài U5. |

### Lượt 1 — các mục trước đây còn partial

| ID | Trạng thái | Design v3 | Phần còn lại |
|---|---|---|---|
| B1 | partial | §6.1–6.6, §7 | Cancel/replay khi control hỏng. |
| B2 | partial | §4.4, §5.3 | Settlement remediation và nhiều debt. |
| B3 | partial | §6.3–6.6 | Writer hiện hành, grant, release. |
| B4 | partial | §5.1–5.4 | Invalidation và rewind. |
| B5 | partial | §7 | Operation chain hỏng. |
| M1 | partial | §6.5–6.6 | Inventory chưa bao quát control đang hoạt động. |
| M3 | partial | §4.5, §5.4 | Cutoff cùng publication. |
| M4 | partial | §4.2 | Identity và pre-start. |
| M5 | partial | §8 | PRE occurrence, freshness và zero-obligation. |
| M9 | closed | §9 | Đã có policy main theo tập đích. |
| m2 | partial | §4.2 | Mã lỗi thống nhất; identity chưa hoàn chỉnh. |

### A1–A20

| ID | Trạng thái | Mục design / ghi chú |
|---|---|---|
| A1 | closed | §6.2a, §12.17 |
| A2 | closed | §6.2a, §6.6, §12.12 |
| A3 | closed | §6.2a, §12.14 |
| A4 | closed | §6.2b, §12.15 |
| A5 | closed | §6.2a–b, §12.15 |
| A6 | closed | §6.4, §12.18 |
| A7 | partial | §6.3–6.6; release và grant đang sống |
| A8 | closed | §6.5, §12.13 |
| A9 | closed | §5.1, §12.23; chuỗi invalidate → admit → accept khả đạt |
| A10 | closed | §5.4, §12.24 |
| A11 | closed | §5.1; không còn replacement tự tạo delivery |
| A12 | partial | §4.4, §12.1–6; settlement remediation |
| A13 | partial | §7, §12.29; hỏng chain/control |
| A14 | partial | §4.2, §8, §12.27; occurrence và Git effect |
| A15 | closed | §8, §12.28 |
| A16 | partial | §4.2, §12.9; quy tắc pre-start mâu thuẫn |
| A17 | partial | §4.2, §12.8; intent mới và việc cũ |
| A18 | partial | §6.5–6.6; phân biệt control sống với journal đã settle |
| A19 | closed | §9, §12.30 |
| A20 | closed | §10, §12.31 |

Không có finding cũ hoàn toàn `open`. `closed` ở đây là đóng ở mức thiết kế, không phải đã kiểm chứng bằng implementation.

## 2. Blocker

### B10 — Remediation thành công nhưng debt vẫn còn theo chính predicate của projection

**§4.4, §5.2, §12.3; U4.**

**Fact:** Debt được tính từ receipt chưa `reverted`/`kept_as_is` có delivery thất bại hoặc bị invalidate. Remediation accepted được liệt kê là cách đóng debt, nhưng không làm mất bất kỳ điều kiện nào trong predicate. `knowledge_operations.py:1002–1014` xác nhận integration và delivery là hai sự kiện riêng.

**[Inference]** A integrated, không giao được → B remediation accepted. Khi replay, A vẫn là receipt integrated với `not_delivered`; projection lại sinh debt. Nếu B cũng integrated rồi không giao được, tồn tại hai debt cùng work; ngoại lệ chỉ vượt được debt của chính mình nên cả hai có thể chặn nhau.

**Sửa:** Định nghĩa debt là **effect chưa được settlement hiệu lực**. Remediation acceptance tạo settlement gắn đúng receipt gốc; nếu acceptance đó bị invalidate thì tính lại settlement. Quy định thứ tự xử lý hoặc remediation chung cho các debt cùng lineage, không cho phép bỏ qua debt không liên quan. Delta rỗng cũng phải có settlement xác minh được khi replay.

### B11 — Revert receipt có thể giữ nguyên delivery đã accepted; rewind có thể bỏ qua phase cần làm lại

**§5.1–5.4, §12.23–26; P2-R4.**

**Fact:** Integration receipt là target độc lập. §5.4 chỉ stale các *use* có sequence lớn hơn target, rewind về phase sớm nhất có use stale. §5.2 chỉ mô tả chiều delivery → debt.

**[Inference]** Có hai phản ví dụ:

- User revert receipt của implementation đã accepted. Nếu acceptance không trực tiếp tham chiếu receipt theo định nghĩa `use`, delivery có thể vẫn hiệu lực dù code đã bị revert.
- Invalidate PRE delivery vừa accepted, lần sử dụng tiếp theo nằm ở IMPLEMENTATION hoặc chưa có use nào. Quy tắc hiện tại không bắt buộc quay về PRE như §12.25. Tương tự, seal và acceptance cùng publication không thỏa `seq > target.seq`.

**Sửa:** Invalidate chính target và các kết quả nghiệp vụ gắn trực tiếp với nó, kể cả cùng publication; Git revert phải làm mất hiệu lực delivery tương ứng. Rewind lấy phase tạo/cần tái lập target **cùng** các phase sử dụng bị stale, không chỉ downstream use. Phân biệt CAS tạo target với CAS correction hiện tại. Không để Git disposition của debt vô tình làm stale lần nữa các kết quả không phụ thuộc.

### B12 — OC16 chưa bảo vệ writer đang hoạt động và grant ngoài workflow

**§6.3–6.5, §12.19–22; U1, Phase 1 D4.**

**Fact:** Danh sách `live_controls` ở §6.5 chỉ nêu lock, pending effect, fence và delegated writer; không nêu attempt/claim **đang chạy bình thường**, quyền ghi của planner hay DIRECT đang thực thi.

Code hiện tại:

- `knowledge_operations.py:594–610,1108–1112`: kiểm tra attempt mở dưới exclusion lúc claim.
- `knowledge_runtime.py:542–586`: còn xét claim, planner window, partial recovery, pending cleanup và journal.
- `knowledge-scope-guard.mjs:265–290,292–308,423–436`: grant lưu trong registry của process; revalidate khi edit/verify.

**[Inference]** Workflow A đang viết X nhưng chưa retire nên chưa có fence. Nếu bỏ blanket unsettled và áp dụng danh sách mới nguyên văn, DIRECT X có thể được cấp. Chiều ngược lại: DIRECT X đã bắt đầu, workflow B claim X mà không thấy grant trong inventory. Hai lần kiểm tra độc lập không tạo exclusion chung.

**Sửa:** Xác định quyền ghi còn hiệu lực là reservation tài nguyên từ lúc admission/grant đến khi release hoặc chuyển thành fence. Bao gồm attempt, delegated writer, planner và DIRECT đang thực thi. Quy định kiểm tra và chiếm tài nguyên nguyên tử giữa các host; không tự xung đột với reservation hợp lệ của chính thao tác. Không cần giữ lock toàn checkout suốt thời gian làm việc. **V1 vẫn giữ nguyên.**

### B13 — Hỏng operation chain trong U5 chưa có đường cancel/replay bảo toàn CAS

**§4.5, §6.1, §7, §12.29; P2-S2, U5.**

**Fact:** §7 cho phép cancel khi operation chain hỏng bằng cách áp dụng cùng quy tắc writer fence. Nhưng `knowledge_operations.py:323–369,1155–1177` duyệt chuỗi để xác định operation trùng, pending effect và replay trước khi xử lý action.

**[Inference]** Một operation lịch sử hỏng, nhưng workflow identity, preimage hiện tại, writer và pending effect vẫn xác định được. Trường hợp này còn trong U5. Thêm writer fence không giải quyết việc chain không thể duyệt; bỏ qua chain tùy ý lại làm mất idempotency và provenance. Tương tự, marker không xác định được effect không thể được xử lý như chỉ mất allowed paths.

**Sửa:** Chốt tập control tối thiểu phải xác minh được cho từng action. Cho cancel có recovery anchor bất biến trên preimage hiện tại và các control còn xác minh được, bảo toàn định danh operation và trạng thái pending; replay không phụ thuộc payload lịch sử đã cách ly. Nếu chính dữ liệu cần thiết để xác định effect/control đã mất thì ghi rõ đó là giới hạn U5, giữ protection thay vì giả định effect chưa xảy ra.

## 3. Major

### M17 — `work_id` và occurrence chưa biểu diễn được toàn bộ các trường hợp được phép

**§4.2, §8; OC15, U3.**

**Fact:** Work không unit có khóa `(workflow, role, phase)` nhưng intent mới được duyệt có thể tạo work mới. Occurrence lấy theo phase-entry, trong khi §8 mở occurrence mới ngay trong cùng PRE khi input stale. Implementation không có explicit unit vẫn tồn tại (`knowledge_execution_units.py:1673–1679`).

**[Inference]** Hai việc khác nhau có cùng khóa; hai occurrence của PRE có cùng định danh. Ngoài ra, áp dụng quy tắc “head cũ chỉ còn lịch sử” cho mọi unit khi re-entry có thể bắt chạy lại cả unit còn fresh.

**Sửa:** Work identity là định danh bất biến do approval xác nhận, có generation cho việc thực sự mới; không suy diễn việc mới chỉ từ thay intent digest. Occurrence phân biệt được cả invalidation nội phase; re-entry chỉ mở lại các work cần làm lại, giữ kết quả còn đủ điều kiện của work khác. Không reset spend.

### M18 — Scope remediation có thể bị chính admission topology từ chối

**§4.2, §4.4; U4, OC14.**

**Fact:** §4.4 yêu cầu scope đúng các path của receipt. `knowledge_execution_units.py:1680–1688` yêu cầu scope bằng toàn bộ path của unit đã duyệt; `:1659–1664` còn hạn chế remediation trên retained ownership.

**[Inference]** Unit được duyệt `{X,Y}` nhưng receipt chỉ đổi X. Remediation `{X}` đúng design lại không đạt exact-unit scope. Approval ban đầu có thể đã stale do rewind. Ngoại lệ vượt debt không tự giải quyết hai điều kiện này.

**Sửa:** Chốt remediation là occurrence đặc biệt được user duyệt trên baseline mới, chỉ kế thừa work/budget và role/kind; authority scope là tập path receipt đã kiểm, không yêu cầu bằng toàn bộ scope cũ. Ghi rõ phase có quyền dispatch và điều kiện cần tái duyệt nếu approval gốc stale. Không miễn lifecycle, fence hay final gates.

### M19 — `release-fence` dùng điều kiện OR cho các loại nguy cơ không tương đương

**§6.2b, §6.3, §6.6, §12.20; Phase 1 §6.**

**Fact:** Phase 1 §6 yêu cầu OMP host đã thoát trước khi xét descendant hoặc quyết định user trên danh sách descendant. §6.6 bản 3 cho release nếu có quyết định user trên danh sách hoặc bằng chứng xử lý drift, không ràng buộc theo nguyên nhân fence.

**[Inference]** Writer còn sống đồng thời path bị drift. Sửa drift có thể release luôn writer fence; hoặc host đã thoát có thể release drift chưa giải quyết. User quyết trên descendant cũng có thể bị diễn giải thành bỏ qua kiểm tra host sống.

**Sửa:** Tách nghĩa vụ theo nguyên nhân. Writer cần host đã thoát **và** scan âm tính hoặc quyết định trên descendant sau khi host thoát. Drift cần bằng chứng xử lý drift. Cùng tài nguyên có nhiều nghĩa vụ thì chỉ hết conflict sau khi tất cả đã settle. Không mở ngoại lệ mới ngoài V1.

### M20 — PRE freshness chưa định nghĩa tác động Git, trường hợp không có nghĩa vụ và fallback tự stale

**§4.4, §8, §12.27–28.**

**Fact:** §8 quy định mọi ghi PRE làm stale unit thiếu inputs. §4.4 chỉ sinh debt khi delivery bị invalidate theo §5. Workflow feature vẫn yêu cầu PRE với empty manifest khi zero-obligation (`.agents/orchestration/wf_feature_development/state-model.md:126–134`).

**[Inference]**

- Unit PRE vừa tạo test và thiếu input đầy đủ có thể tự stale bởi chính delta vừa được accept.
- Unit 1 integrated test, unit 2 sửa fixture làm unit 1 stale: chưa rõ có sinh debt/revert test của unit 1 hay chỉ cần chạy lại trên baseline mới.
- Plan không có vector hoặc toàn optional skipped có thể tạo aggregate rỗng mà không có tester report/manifest bắt buộc.

**Sửa:** Freshness tính trên baseline thực sự quan sát lúc chạy; fallback áp dụng cho thay đổi sau observation, không mặc nhiên tự invalidate. Phân biệt stale do input với user withdrawal của Git effect. Giữ PRE zero-obligation có tester report và manifest rỗng, không coi aggregate rỗng tự thân là delivery.

### M21 — Luật `prestart_repeat` chưa có điều kiện khả thi để nhận biết đã sửa nguyên nhân

**§4.2, §12.9; U2.**

**Fact:** §4.2 cấm ngay khi lần trước cùng lý do/input; §12.9 lại cho hai lần `not_started` rồi mới chặn lần ba. `knowledge_recovery.py:172–197` cho thấy reason của veto/no-start chỉ có sau sự kiện.

**[Inference]** Admission kế tiếp không biết trước reason của một veto tương lai. Nếu chỉ so request input, lỗi môi trường đã sửa nhưng request không đổi vẫn có thể bị chặn; nếu chờ veto tiếp theo lại cho phép tự lặp.

**Sửa:** Sau một no-start có bằng chứng, chặn **auto-retry** cho đến khi có thay đổi input liên quan hoặc bằng chứng nguyên nhân đã được xử lý. Không yêu cầu đổi intent hay cấp work mới để thoát. Đồng bộ expected result §12.9 với luật này.

## 4. Các điểm đã đủ, không mở lại

- **§6.2b:** phân biệt effect với checkout drift là hướng đúng, phù hợp `knowledge_snapshot.py:211–225,651–702`.
- **§9/OC13:** đủ về policy. Không yêu cầu design liệt kê từng adapter; guard cần xét toàn bộ effect của thao tác thư mục, rename và batch.
- **V1:** quyền main ngoài runtime là ngoại lệ đã được user chấp thuận, không phải finding.
- **V2:** giữ `accept-as-is` bằng quyết định riêng; không tạo delivery.
- **§10:** cutover A độc lập đủ ở mức thiết kế. Inventory caller, schema, CI và chuyển coverage thuộc planner.

## 5. Điều kiện giao planner

**Chưa implementation-ready.** Cần bổ sung đúng các semantics sau trước khi giao:

1. Phép tính debt sau settlement, remediation thất bại và nhiều debt cùng lineage.
2. Quan hệ hai chiều receipt ↔ delivery, invalidation cùng CAS và phase rewind.
3. Reservation của writer/grant đang sống và nguyên tắc phân xử xung đột nguyên tử.
4. Recovery anchor khi chain hỏng nhưng còn đủ control theo U5.
5. Identity của việc mới, occurrence nội phase và preservation của unit không bị ảnh hưởng.
6. Authority/topology riêng của remediation và release theo từng nguyên nhân fence.
7. PRE stale so với Git withdrawal, empty manifest và pre-start admission.

**Câu hỏi cần user quyết:** Không có câu hỏi chính sách mới bắt buộc. Các điểm trên có thể khép kín từ U1–U6, V1–V2 và các bất biến Phase 1 đã chốt.

---

Phạm vi: chỉ đọc design, progress, hai review trước, Phase 1 và source liên quan; không sửa file, chạy test hay truy cập runtime/archive/snapshot. CodeGraph bị guard từ chối nên đối chiếu bằng source trực tiếp.

```yaml
context_preflight:
  status: complete
  repository_root: F:/CodeSource/self_agents
  runtime: omp
  resolved_model: openai-codex/gpt-6.3-astra
  authoritative_gate: .codex/AGENTS.md
  bootstrap_gate_path: not_injected
  bootstrap_gate_sha256: not_injected
  role_instruction: .agents/agent_instructions/thinker.md
  nested_instruction_paths: []
  skills_loaded: [using-superpowers, codebase-design, project-knowledge]
```