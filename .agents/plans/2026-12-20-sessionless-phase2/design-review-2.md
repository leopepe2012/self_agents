# Review độc lập lượt 2 — Sessionless workflow authority Phase 2

**Verdict: `reconsider` — giữ kiến trúc tổng thể, sửa một số bất biến trước khi duyệt và giao planner.**

Bản 2 tiến bộ rõ rệt: bỏ OC4/OC8/OC12, phân biệt retirement với delivery, đưa cancel thành thao tác host riêng, có projection chung và cutover A độc lập. Tuy nhiên, vẫn còn **4 blocker**, chủ yếu do các luật mới tương tác với nhau. Đáng chú ý nhất là có trường hợp thiết kế vừa yêu cầu vừa cấm cùng một attempt remediation.

Đây là đánh giá thiết kế, không phải kết luận code review. `Fact` là dữ kiện từ source hoặc quyết định đã ghi; `[Inference]` là hệ quả suy ra. Đường dẫn code dưới đây tương đối với `.agents/scripts/`.

## 1. Trạng thái finding lượt 1

`closed` nghĩa là thiết kế đã giải quyết đầy đủ vấn đề ở mức kiến trúc, chưa phải đã kiểm chứng bằng implementation.

| ID | Trạng thái | Mục bản 2 | Phần còn thiếu |
|---|---|---|---|
| B1 | partial | §6.1–6.5 | Pending đã có effect nhưng drift; terminal cleanup và lock bootstrap. |
| B2 | partial | §4.3–4.4, §5.3 | Debt chặn chính remediation; withdrawal kết quả đã integrate. |
| B3 | partial | §6.3–6.5, §9 | Conflict toàn checkout, quyền main và đường release. |
| B4 | partial | §4.5, §5 | `replace` không có nguồn hợp lệ khả đạt; invalidation chưa khép kín. |
| B5 | partial | §7 | Chưa định nghĩa replay sau quarantine và phân loại ref chồng lấn. |
| M1 | partial | §6.2–6.5 | Terminal có control tồn dư; chưa có quy tắc nhận diện v6 cũ không profile. |
| M2 | closed | §6.5, §12.9 | — |
| M3 | partial | §4.5, §5.4 | Tổng thứ tự đã có; thiếu semantics cho seal, use, cutoff và phase quay vòng. |
| M4 | partial | §4.2 | Identity còn phụ thuộc stage-entry; U2/U3 chưa được thực thi đầy đủ. |
| M5 | partial | §8 | Freshness của selector-only, optional skip, redispatch sau stale. |
| M6 | closed | §5.3 | — |
| M7 | closed | §6.4 | — |
| M8 | closed | §10 | — |
| M9 | partial | §9 | OC13 và các mutation adapter ngoài danh sách. |
| m1 | closed | §4.1–4.3 | — |
| m2 | partial | §4.2 | Mã lỗi đã thống nhất; identity còn mâu thuẫn U3. |
| m3 | closed | §13 | — |

**Tổng: 5 closed, 12 partial, 0 open.** Không còn finding nào bị bỏ quên hoàn toàn; `partial` phản ánh cả những vòng kẹt mới phát sinh từ cách sửa.

## 2. Trạng thái A1–A20

| ID | Trạng thái | Mục bản 2 | Ghi chú nếu chưa đóng |
|---|---|---|---|
| A1 | closed | §6.2, §12.12 | |
| A2 | partial | §6.2, §12.8 | Thiếu terminal CAS thành công nhưng còn lock. |
| A3 | closed | §6.2, §12.10 | |
| A4 | partial | §5.3, §6.2, §12.13 | Marker đúng nhưng HEAD/index/worktree đã đổi. |
| A5 | partial | §6.2, §12.10 | Phải phân biệt plan publication trước/sau Git CAS. |
| A6 | closed | §6.4, §12.14 | |
| A7 | partial | §6.3–6.5, §12.15 | Grant độc lập, shared ref và main. |
| A8 | closed | §6.5, §12.9 | |
| A9 | partial | §5.1–5.4, §12.16 | Chưa có chuỗi successor hợp lệ thực sự tạo được. |
| A10 | closed | §5.4, §12.17 | |
| A11 | closed | §5.1–5.2, §12.18 | Điều kiện từ chối đã rõ; tính khả đạt của `replace` xét riêng A9. |
| A12 | partial | §4.4, §5.3, §12.1–3 | Remediation bị admission chặn. |
| A13 | partial | §7, §12.24 | Thiếu kết quả cụ thể theo từng ref và replay sau cách ly. |
| A14 | partial | §8, §12.22 | Input fixture không nằm trong write scope; accepted predecessor trở thành stale. |
| A15 | partial | §8, §12.23 | Optional skip chưa có semantics dispatch/aggregate. |
| A16 | partial | §4.2, §12.20 | Chống lặp mới áp dụng cho veto. |
| A17 | partial | §4.2, §12.21 | Không có identity bền qua entry mới. |
| A18 | partial | §6.5, §12.25 | Thiếu xử lý v6 cũ không profile và journal terminal tồn dư. |
| A19 | partial | §9, §12.26 | Guard chưa xác định mọi tập đích mutation. |
| A20 | closed | §10, §12.27 | |

## 3. Finding mới — Blocker

### B6. Integrated-debt chặn chính đường trả debt

**§4.2–4.4, §5.3, §12.1–3; P2-C4, U4, OC14.**

**Fact:** §4.4 cấm admission cùng logical work khi debt mở. §5.3 yêu cầu remediation cùng logical work để đóng debt. `knowledge_operations.py:1002–1014` cho thấy integration và đóng delivery là hai thời điểm khác nhau.

**[Inference]** Sau revert conflict, remediation hợp lệ vẫn bị `integrated_debt`. Ngoài ra, định nghĩa `delivery ≠ accepted` bao gồm cả `pending`: đường integration bình thường cũng có thể tạo debt trước khi finalize. Bản 2 chưa nêu finalize hợp lệ sẽ giải quyết debt này thế nào.

Một chiều ngược lại cũng thiếu: `withdraw` delivery đã accepted và integrated làm kết quả mất hiệu lực nhưng delta vẫn nằm ở Git. Nếu xét delivery vật lý thì không phát sinh debt; nếu xét delivery hiệu lực thì chưa có quy tắc liên kết withdrawal với receipt.

**Sửa:**

- Phân biệt `integrated + pending` đang chờ finalize với debt sau retirement không giao hoặc withdrawal.
- Cho phép **duy nhất remediation có quyết định user, bind đúng debt, baseline và scope**, vượt điều kiện chặn admission của chính debt đó; vẫn kiểm tra budget, lifecycle và fence.
- Mọi withdrawal làm mất hiệu lực delivery integrated phải định đoạt Git effect tương ứng, không chỉ thay pointer.
- Quy định remediation thất bại hoặc lại integrate nhưng return sai: debt gốc không mất; effect mới phải được theo dõi, không tạo đường bypass.
- Bổ sung case integration bình thường → finalize hợp lệ → không còn debt.

### B7. `replace` gần như không thể tạo; stale không đồng nghĩa đủ điều kiện chạy lại

**§4.2, §4.5, §5.1–5.4, §8.**

**Fact:** `knowledge_core.py:728–741` cấm retry predecessor accepted. Bản 2 giữ điều kiện đó, chỉ nới nếu đã bị successor rút lại. §5.2 yêu cầu `replacement_ref` là delivery accepted của attempt khác cùng logical work.

**[Inference]** Với head A đã accepted:

1. Không thể admit B vì A còn accepted.
2. Phải withdraw A để chạy B.
3. Khi B accepted, A không còn là head hợp lệ để `replace(A,B)`.

Tương tự, PRE unit 1 bị stale vì unit 2 sửa fixture: unit 1 chưa từng bị `withdraw`, predecessor vật lý vẫn accepted. §8 yêu cầu chạy lại nhưng §4.2 không cho phép.

**Sửa gọn nhất:** bỏ `replace` trực tiếp, giữ `withdraw/invalidate` → admission bình thường → acceptance mới trở thành head tiếp theo của chuỗi. Không cần tạo delivery bằng successor. Phân biệt rõ predecessor **accepted còn hiệu lực** với predecessor historical đã stale/withdrawn. Viết lại A9 theo chuỗi khả đạt này.

Nếu vẫn giữ `replace`, design phải chỉ ra một đường hợp lệ tạo được hai delivery accepted cùng logical work mà không phá admission.

### B8. Slot identity chưa đáp ứng U3; workflow hợp lệ có thể không tiếp tục được

**§4.2, §5.4, §8, §12.21; U2/U3.**

**Fact:** `knowledge_core.py:648–677` đưa entry sequence vào cả explicit và implicit slot; implicit còn chứa intent digest. `:953–967` tìm predecessor bằng `slot_id`. Workflow feature có `TESTING → IMPLEMENTATION` khi `production_failure` (`.agents/orchestration/wf_feature_development/state-model.md:255–260`).

**[Inference]** Không thể đồng thời “giữ `logical_slot` Phase 1” và giữ nguyên ngân sách qua mọi rewind/re-entry. Nếu đổi entry thì reset; nếu bỏ entry nhưng giữ predecessor accepted thì attempt sửa production sau TESTING thất bại lại không được admit.

**Sửa:** tách hai định danh:

- **Work identity** bền, dùng cho ordinal, spend, grant; chỉ tạo mới khi có approval xác nhận công việc khác.
- **Execution occurrence** theo phase-entry, dùng kiểm tra topology, approval, intent và freshness.

Transition yêu cầu làm lại hoặc invalidation hợp lệ mở occurrence mới của cùng work, không reset budget và không cần user tự withdraw một kết quả chỉ vì workflow đi theo failure route bình thường.

Áp dụng `prestart_repeat` cho cả `unclaimed/not_started` và veto có cùng nguyên nhân chưa đổi (`knowledge_recovery.py:172–197`), không chỉ `vetoed`.

### B9. Cancel vẫn có thể kẹt sau Git CAS khi checkout drift

**§5.3, §6.2, §7; A4/A5, U5.**

**Fact:** `knowledge_snapshot.py:651–671` yêu cầu target, plan, index và files phù hợp để settle. `:695–702` có marker vẫn có thể trả drift. Plan publication cũng kiểm tra marker, staged edits và approved bytes tại `:211–225`. `knowledge_operations.py:232–245,248–278` lưu proposal rồi mới publish và recover approval.

**[Inference]** Tình huống còn trong U5:

1. Git CAS thành công, marker hợp lệ.
2. Host chết trước state CAS.
3. Main hoặc thao tác khác thay đổi HEAD/index/file đích.
4. Cancel bắt buộc reconcile trước, nhưng settlement hiện hữu từ chối.

Identity, preimage và effect vẫn xác định được. Chỉ checkout không còn đúng postimage. Đây không phải corruption ngoài U5.

Dòng “pending plan publication + stop fence ⇒ hủy reservation” cũng không đúng nếu plan commit đã xảy ra.

**Sửa:** phân biệt **ghi nhận effect đã xảy ra** với **đồng bộ checkout**. Khi marker chứng minh effect nhưng checkout drift, ghi receipt effect và diagnostic/fence tài nguyên cần xử lý; không overwrite thay đổi mới, không chạy Git lần hai, không tự approve proposal. Cho cancel logical workflow và giữ protection tương ứng. Chỉ huỷ reservation khi chắc chắn chưa có effect. Áp dụng chung cho integrate, revert và plan publication.

## 4. Finding mới — Major

### M10. U1 chưa được bảo toàn xuyên suốt inventory, grant và main

**§6.3–6.5, §9, §12.6/15; OC11.**

**Fact:** `knowledge-scope-guard.mjs:95–108` chặn DIRECT khi có bất kỳ workflow unsettled. `knowledge_operations.py:594–610` hiện so path của attempt open; `:1108–1112` claim có exclusion tài nguyên riêng.

**[Inference]** §6.5 coi workflow có writer fence là unsettled; nếu giữ semantics grant hiện tại thì việc độc lập vẫn không chạy. Ngược lại, §9 cho main ghi lên cả path đang fenced. Nếu Git ref đích luôn là tài nguyên bị chiếm thì hai writer khác path cùng target ref cũng có thể bị chặn toàn bộ.

**Sửa:**

- Tách `workflow_terminal`, `live_controls` và `conflicts(requested_resources)`. Không dùng một boolean settled làm policy cho mọi grant.
- Phân biệt tài nguyên writer thật sự ghi được với ref chỉ host được phép publish; kiểm tra conflict tại admission, trước write/grant và trước Git publication dưới exclusion thích hợp.
- Ghi rõ thứ tự ưu tiên U1 và P2-R1 đối với main.
- §12.6 phải giả định writer đã an toàn; nếu không thì kết quả theo §12.15.

### M11. Terminal cleanup và fence release chưa có thao tác khả dụng

**§6.2–6.5, §11; A2/A7/A18.**

**Fact:** `knowledge_operations.py:539–540,1089–1090` hiện terminal chỉ còn ngoại lệ lock recovery ở publisher. `knowledge_recovery_control.py:64–78,93–110` có phân biệt bootstrap lock và normal lock. `knowledge_runtime.py:559–586` còn tính cleanup, marker, delegated writer và journal.

**[Inference]** “Release qua §6” là điều kiện, chưa phải interface để CAS release sau CANCELLED. Settlement OC9 cần cancellation receipt, nhưng control tồn dư sau terminal hoặc crash trước cleanup chưa có đường general settlement rõ ràng.

**Sửa:** định nghĩa nhóm maintenance được phép sau terminal: recover exact lock kể cả bootstrap, replay cleanup, settle/release writer fence có chứng cứ §6. Không mở lại business action. Ghi rõ trạng thái stop fence đã settle và writer fence chưa release có thể đồng thời tồn tại.

### M12. Projection có tổng thứ tự nhưng thiếu quy tắc invalidation xác định

**§4.5, §5.1–5.4.**

**Fact:** `knowledge_operations.py:289–320` link operation/postimage qua CAS; `knowledge_recovery.py:57–60` có stop record được ghi mà không đổi state preimage. Workflow có loop quay về phase trước.

**[Inference]** `publication_seq` của publication không tự xác định phase và thời điểm sử dụng của evidence seal bên ngoài publication. “Các phase từ phase target trở về sau” cũng mơ hồ khi TESTING quay lại IMPLEMENTATION. Chưa rõ receipt nào stale khi một CAS vừa withdraw, vừa ghi quyết định, vừa rewind.

**Sửa:** định nghĩa projection fold theo thứ tự CAS, gắn seal/use vào publication đầu tiên công nhận nó, cutoff là frontier ngay trước correction. Invalidate trên **lần sử dụng sau target theo dòng thực thi**, kể cả loop; loại trừ control/provenance/grant/decision và correction hiện tại. Nếu nhiều fact cùng CAS thì coi là một nhóm nguyên tử hoặc có thứ tự con xác định. Không cần dependency graph.

### M13. Hai tầng corruption chưa đủ để bảo đảm tiếp tục sau `withdraw`

**§4.5, §7, §12.24.**

**Fact:** `knowledge_operations.py:323–342,360–369` duyệt operation chain trước mutation; `:467–501` giải attempt, boundary, claim và lifecycle. `knowledge_recovery.py:33–54` chặn cả stop fence hỏng.

**[Inference]** §7 cho phép quarantine business evidence, nhưng §4.5 yêu cầu replay xác minh từng record gốc. Nếu return đã hỏng, withdraw thành công hôm nay nhưng lần inspect/admission tiếp theo vẫn replay pointer hỏng thì lại kẹt. “Receipt nội dung” cũng có thể nằm trong operation record chứa quyền control.

**Sửa:** dùng phân loại theo **vai trò của từng ref**, không chỉ tên loại file. Replay phải xác minh provenance và việc quarantine mà không đòi xác minh lại payload đã cách ly; không tái dùng payload đó. Nêu rõ kết quả cho attempt, boundary, claim, operation chain, journal, stop fence, return và manifest. `corrupt_control` chỉ ngoài cam kết khi thực sự không xác định được control cần thiết theo U5.

### M14. PRE freshness không thể suy ra từ `test_write_scope`

**§8, §12.22–23.**

**Fact:** Bản 2 cho phép `test_write_scope=[]` khi chạy selector. Đường implementation hiện có exact ownership và aggregate riêng (`knowledge_execution_units.py:1656–1688,1866–1873`).

**[Inference]** Unit 1 chỉ chạy selector, đọc fixture F nhưng không ghi gì. Unit 2 sửa F. Theo §8, unit 1 không stale vì F không nằm trong write scope của unit 1. Aggregate có thể dùng kết quả sai baseline.

Optional skip cũng chưa khép kín: unit bị skip không có head accepted nên vẫn là “unit đầu tiên chưa accepted”; aggregate lại yêu cầu mỗi ID có kết quả.

**Sửa:** tách input/freshness khỏi write scope. Reuse theo fingerprint đầu vào đã khai báo; khi không xác định được ảnh hưởng thì invalidate bảo thủ các kết quả PRE liên quan. `skipped` là disposition hiệu lực cho optional, không phải pass, không bị dispatch lại vô hạn; định nghĩa aggregate trên required IDs và optional IDs đã chọn.

### M15. OC14 thêm trường hợp mixed snapshot trái với Phase 1

**§5.3, §12.3; Phase 1 §7.3–7.4.**

**Fact:** `knowledge_snapshot.py:419–438` từ chối từng path có `path_kinds` khác kind của role, kể cả khi path nằm trong allowed scope.

**[Inference]** Một snapshot implementer chứa cả test và production hợp lệ không phải trường hợp được phép theo invariant hiện tại. Nới để hỗ trợ nó sẽ thay đổi role ownership. Hai remediation khác role trong cùng slot còn xung đột với identity và predecessor.

**Sửa:** bỏ nhánh mixed snapshot. Mỗi integration receipt hợp lệ có một role/kind; remediation dùng role hợp lệ của loại path, giữ ngân sách work gốc. Nếu phát hiện receipt mixed bất hợp lệ thì không tự biến nó thành hai authorization hợp lệ.

### M16. OC13 cần contract theo khả năng xác định effect, không theo tên tool

**§9, §14; P2-R1/T2.**

**Fact:** `knowledge-core-task-guard.mjs:435–447` hiện nhận diện một số mutation bằng tên tool; `knowledge-scope-guard.mjs:392–407` có nhánh coordination riêng. Phiên hiện tại còn có các adapter IntelliJ tạo/sửa file, rename, format và execute command.

**[Inference]** Danh sách §9 không bao quát mọi đường mutation. Giới hạn LSP `code_actions` vào input file chỉ an toàn nếu adapter thực sự giới hạn được edit; cùng vấn đề tồn tại ở `rename`, `rename_file` và refactor đa file. Chưa có bằng chứng mọi MCP adapter đều đi qua hook này.

**Sửa:** chốt policy chung: mutation biết đầy đủ đích → kiểm tra toàn bộ; mutation không xác định được đích → chỉ thực hiện qua preview/apply có kiểm soát hoặc từ chối. Planner lập inventory adapter thực tế và ghi giới hạn cooperative guard, không tự lựa chọn mức bảo vệ thấp hơn.

## 5. Minor và điểm cần làm rõ

- **m4 — §4.3, §11:** (1) cần predecessor đã settle theo P2-Q2; nêu trực tiếp điều kiện cấp grant và bind `work_id + decision + operation_id`, không chỉ kiểm tra lúc admit. Không dùng grant tương lai để hợp thức hóa lịch sử.
- **m5 — §6.5, §10:** thêm discriminator cho record v6 không profile được tạo trước Phase 2 nhưng không có projection/sequence mới. Không cần migrate hoặc reader đầy đủ; cần quy tắc envelope và cách ly rõ ràng để tránh tái phát N5.
- **m6 — §12.13:** crash sau revert đã thực hiện không mặc nhiên tạo debt như crash sau integration. Expected result phải theo Git effect thực tế.
- **m7 — §13:** bỏ khẳng định “không còn trạng thái kẹt trong phạm vi U5” cho tới khi các trường hợp B6–B9 có semantics và acceptance rõ ràng.

**Đợt A:** §10 đã đủ tốt ở mức thiết kế. Việc rà caller còn lại, chuyển coverage, phân loại module và selector CI thuộc planner; không cần thêm một vòng thiết kế riêng cho A.

## 6. Có thể làm gọn hơn

| Hiện tại | Đề xuất |
|---|---|
| `withdraw`, `replace`, `revert`, `accept-as-is` cùng nhiều điều kiện chéo | Một đường invalidate head; delivery mới luôn qua attempt bình thường. Git disposition xử lý trên integration receipt. |
| Mixed snapshot và hai remediation khác role | Bỏ; giữ một role/kind cho mỗi receipt. |
| Debt là trạng thái độc lập dễ lệch delivery | Tính debt từ integration receipt còn hiệu lực, delivery disposition và settlement trong projection. |
| `cancel_plan` có nguy cơ trở thành một recovery engine thứ hai | Là kết quả đọc của cùng hàm phân loại control mà `submit` dùng; không persist thêm kế hoạch có authority riêng. |
| Freshness PRE có thể kéo theo dependency graph | Pin input/fingerprint tối thiểu; fallback invalidation bảo thủ khi thiếu thông tin. |
| Mỗi guard tự diễn giải settled | Một phép phân loại control và một phép xác định conflict theo tài nguyên yêu cầu. |

Giữ năm thao tác, một projection, một retirement và một đường publication Git. Không cần thêm profile, service hoặc framework correction lineage mới.

## 7. Đã đủ giao planner chưa?

**Chưa đủ để lập implementation-ready plan.** Planner có thể tiếp tục khảo sát inventory, nhưng không nên phải tự quyết các semantics sau:

1. Debt mở/đóng, remediation admission, withdrawal của kết quả integrated.
2. Successor khả đạt và điều kiện redispatch kết quả stale.
3. Work identity qua re-entry, failure route và approval mới.
4. Cancel sau effect đã xảy ra nhưng checkout drift; maintenance sau terminal.
5. Conflict theo tài nguyên và quyền main.
6. Replay sau quarantine, cutoff và PRE freshness.

**Để planner quyết:** tên field/schema, đặt module, mapping caller, phân loại P2-T4, adapter inventory, cách resolve path, implementation của projection, thứ tự chuyển coverage và CI. Đây là chi tiết triển khai sau khi các bất biến trên đã được chốt.

## 8. Câu hỏi thực sự cần user quyết

Chỉ còn **hai câu hỏi chính sách**; các điểm khác có thể sửa từ quyết định hiện có.

1. **U1 và P2-R1:** main có bị chặn ghi trực tiếp lên tài nguyên đang có writer fence không? Khuyến nghị **có**, chỉ với tài nguyên xung đột; main vẫn không cần grant ngoài runtime. Nếu user muốn quyền main tuyệt đối, phải ghi rõ đó là ngoại lệ có chủ ý đối với U1 và Phase 1 D4.
2. **`accept-as-is` (§4.4):** user có đồng ý cho phép giữ delta integrated làm baseline dù delivery không được chấp nhận, thay vì bắt buộc revert/remediation theo P2-C4/S1 không? Khuyến nghị chỉ cho phép bằng quyết định riêng, gắn đúng receipt; không tạo delivery, không bỏ qua PRE/TESTING/review.

---

**Phạm vi:** đọc design v2, review 1, progress, inventory, bất biến Phase 1 và source liên quan. CodeGraph bị guard từ chối nên đối chiếu bằng source trực tiếp. SHA theo `progress.md`, không tính lại độc lập. Không sửa file, chạy test hay truy cập runtime/archive/snapshot.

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

**Khuyến nghị cuối:** sửa bản 2 theo B6–B9 và các semantics liên quan, hỏi user hai câu trên rồi duyệt design. Không cần thay hướng kiến trúc hoặc mở lại toàn bộ grilling.