# Review độc lập — Sessionless workflow authority Phase 2

**Đánh giá: `reconsider` — giữ hướng thiết kế, nhưng cần sửa trước khi duyệt.**

Một nhánh v6, năm thao tác correction/recovery, ngân sách theo slot và PRE nhiều unit là hướng hợp lý. Tuy nhiên, bản nháp chưa chứng minh được mục tiêu **không còn ngõ cụt**, và có hai quyết định làm yếu bất biến an toàn đã được user chốt: OC4 và OC8.

Tôi phân biệt **Fact** (code hoặc quyết định đã ghi nhận) và **Inference** (hệ quả suy ra từ thiết kế). Các đường dẫn code bên dưới tính từ `.agents/scripts/`, trừ khi ghi khác. `design.md` và `progress.md` là tài liệu Phase 2.

## 1. Blocker

### B1. Cancel chưa có đường đi qua toàn bộ publication gate

**Ảnh hưởng:** §3 G5.2, §6, §7, §12.3–6, §12.10.

**Fact:**

- `knowledge_operations.py:539-583`: action bị giới hạn lần lượt bởi terminal/bootstrap, outstanding attempt, stop fence, indexed hold, prepared finalization, pending integration và publication lock. Hai điều kiện cuối **ghi đè** toàn bộ tập action.
- `knowledge_operations.py:1171-1189`: `submit` từ chối mọi thao tác khác pending request, trừ `recover-lock`; pending plan publication còn phải qua `require_unfenced`.
- `knowledge_operations.py:661-683,1129-1141`: settlement và mutation vẫn bị chặn bởi partial recovery, hold, attempt chưa giải quyết.
- `knowledge_transition.py:298-319,409-416`: transition yêu cầu không có claim/boundary/planner window và parent idle.
- `knowledge_transition_history.py:68-76,101-114`: replay cũng yêu cầu cancellation tại idle frontier.
- `knowledge_recovery_control.py:32-39,50-61,93-111`: lock recovery yêu cầu guard và diagnostic chính xác; lock không quy được nguồn bị từ chối.

**Inference:** Thêm edge `cancelled` hoặc thêm `cancel` vào `allowed_actions` không đủ. Ví dụ:

1. Host đã reserve integration.
2. HEAD hoặc file đích đổi; integration trả drift.
3. Pending request vẫn tồn tại.
4. Cancel bị `submit` từ chối; retry exact request tiếp tục drift.

Một trường hợp khác là pending plan publication đồng thời có stop fence: request cần replay lại bị chính fence chặn.

**Đề xuất:** §6 cần bảng ưu tiên và điều kiện xử lý rõ ràng:

| Control | Đường xử lý trước/kèm cancel |
|---|---|
| Publication lock đang được giữ | Chờ publisher kết thúc, reload revision; không cướp lock. |
| Lock mồ côi hợp lệ | `recover-lock` theo diagnostic rồi cancel. |
| Pending Git effect chưa xảy ra | Xác nhận không có effect bằng marker/ref; ghi disposition huỷ reservation. |
| Pending Git effect đã xảy ra | Reconcile đúng effect và receipt, không chạy Git effect lần nữa; sau đó cancel. |
| Indexed/prepared hold | Retire đúng journal/hold bằng settlement có provenance; không publish delivery. |
| Partial recovery, planner window, parent/delegated writer | Retire control logic; tách quyền ghi còn sống theo §6 Phase 1. |
| Bootstrap không policy | Đường cancel riêng, không yêu cầu policy/intent/approval chưa tồn tại. |

`inspect`, `submit`, publisher và replay phải dùng cùng quy tắc. Không bypass CAS để đạt mục tiêu “luôn cancel được”.

Giới hạn cần nói rõ: nếu publisher thực sự đang giữ lock hoặc record gốc không còn xác định được workflow, không thể hứa một thao tác CAS luôn thành công tức thì.

### B2. OC4 trái P2-C4 và tạo vòng không có lối sửa

**Ảnh hưởng:** §4.2(c), §5.1–5.3, §12.1.

**Fact:**

- `progress.md:58,67,77`: user giao orchestrator quyền non-delivery (4), nhưng snapshot đã integrate phải revert bằng successor (3), cần quyết định user.
- `design.md:99,115,125-126`: (4) tự revert; (3) chỉ nhắm accepted/sealed; conflict thì implementer sửa bằng attempt mới.
- `knowledge_operations.py:1002-1014`: integration thành công đổi status thành `integrated`, nhưng không giải quyết boundary như đường reject.
- `knowledge_core.py:951-953`: boundary/claim outstanding chặn attempt mới.

**Inference:** Trường hợp N1 có thể đã integrate nhưng chưa accepted, chưa có sealed return hợp lệ. Khi revert conflict:

- (4) từ chối;
- (3) có thể không có target hợp lệ;
- (1) cần attempt đã đóng;
- attempt implementer mới chưa admit được.

Chỉ còn cancel, không có đường tiếp tục workflow như §5.3 hứa. Ngoài ra, orchestrator đang được quyền tự thay đổi nhánh đích vượt P2-R2.

**Đề xuất:** Tách hai quyết định:

1. (4) đóng delivery dưới dạng `not_delivered`, retire claim, giữ bằng chứng và ghi rõ snapshot đã integrate nếu có. Không tự sửa Git.
2. (3) cho phép target là **integration receipt bất biến**, kể cả khi return chưa accepted. User duyệt revert trước khi host thực hiện.
3. Trong thời gian còn integrated delta chưa xử lý, chặn progression/completion phụ thuộc nó. Nếu revert conflict, cho phép đường remediation được duyệt hoặc cancel; không cho retry bình thường trên baseline chưa xác định.

Snapshot có delta rỗng cần quy định riêng: không giả định luôn tạo được revert commit có thay đổi. Ghi nhận bằng chứng delta rỗng và không tạo Git effect vô nghĩa, trừ khi user yêu cầu commit audit rỗng.

### B3. OC8 coi worktree như sandbox, trái bất biến Phase 1

**Ảnh hưởng:** §3 anti-goal, §6.2, §9, §12.3–4.

**Fact:**

- Design Phase 1 `:31-33,74-89,138-144`: linked worktree **không phải** cô lập chống writer cũ; shell/process có thể ghi ra ngoài. Writer chưa xác minh dừng phải chặn ghi trên tài nguyên liên quan.
- `progress.md:59`: P2-C5 nói rõ writer sống vẫn chặn ghi theo §6.
- `knowledge_operations.py:594-610`: kiểm tra xung đột tài nguyên hiện dựa vào attempt `open` và claim.
- `knowledge-core-task-guard.mjs:473-475`: giới hạn workspace ở đường công cụ hợp tác, không phải sandbox hệ điều hành.

**Inference:** Sau cancel, đổi status thành `cancelled` làm attempt biến mất khỏi kiểm tra xung đột hiện hữu. Fence chỉ đặt ở worktree cũ không bảo vệ checkout chính, path dùng chung, delegated writer hoặc Git metadata dùng chung.

**Đề xuất:** Phân biệt:

- **Workflow settled:** không còn quyền giao output, transition, integrate hay launch lại.
- **Writer/resource unsettled:** chưa cho phép writer khác tiếp quản tài nguyên xung đột, kể cả workflow mới và DIRECT.

Giữ fence theo attempt nhưng **phạm vi là tài nguyên có nguy cơ**, không chỉ thư mục worktree. Fence có đường release qua kiểm tra §6, ghi nhận quyết định khi có descendant. Cancel không giả nhận writer đã dừng.

OC11 cần được diễn đạt cùng bất biến này: main có quyền ghi ngoài runtime theo P2-R1, nhưng quyền đó không chứng minh an toàn để sửa tài nguyên writer cũ đang chiếm.

### B4. Successor thiếu điều kiện chứng minh delivery và quy tắc rewind khi frontier đang mở

**Ảnh hưởng:** §5 toàn bộ, §8.3, §12.7–9, §12.14.

**Fact:**

- `design.md:115-132,156`: reader lấy phần tử cuối của chuỗi, `replacement_ref` có thể null; PRE chấp nhận successor hiệu lực. Chưa quy định replacement phải có bằng chứng gì.
- `knowledge_core.py:137-145,261-267`: reader hiện kiểm tra resolution, return, acceptance và claim.
- `knowledge_operations.py:467-496,1018-1047`: audit đối chiếu attempt, boundary, claim, approval, lifecycle, snapshot, operation và thứ tự PRE–TESTING–review.
- `knowledge_core.py:737-741`: predecessor accepted không được retry.
- `knowledge_transition.py:308-312`: transition thường yêu cầu frontier sạch.

**Inference:** Chỉ có pointer, SHA và quyết định user là chưa đủ để tạo delivery hợp lệ. Một successor có thể thay receipt bằng evidence không cùng attempt/approval hoặc đưa workflow về PRE trong khi tester/implementer hiện tại vẫn chạy. Callback sau đó sẽ có claim thuộc phase cũ.

**Đề xuất:**

- Successor chỉ nhắm **effective head** của cùng workflow và đối tượng logic; CAS trên revision và head. Cấm fork, cycle, target stale, target ngoại workflow.
- Phân biệt **withdraw/invalidate** với **replace bằng delivery đã được kiểm chứng**. Không cho thao tác (3) tự tạo accepted delivery.
- Không thay evidence xác thực lifecycle, claim, consent, operation receipt bằng evidence tự khai.
- Rewind chỉ khi frontier đã đóng và Git effect đã reconcile. Nếu đang mở: trả đúng lệnh cần thực hiện trước, không ngầm cancel/interrupted.
- Tách lịch sử vật lý bất biến khỏi projection hiệu lực. Replay xác minh lịch sử theo thời điểm gốc; admission, transition, aggregate, completion dùng projection hiệu lực.
- Khi successor thứ hai thay successor thứ nhất, giữ root identity và tính invalidation trên chuỗi hiệu lực; không revert lại cùng integration receipt.

Đây là bất biến thiết kế, không nên để planner tự suy diễn từ schema.

### B5. `ignored_refs[]` không giải quyết được hỏng evidence và có thể vô hiệu hóa provenance

**Ảnh hưởng:** §7, §5.2, §12.10.

**Fact:**

- `knowledge_operations.py:140-149,467-502,527-533`: trước khi có `inspect`, host đã phải đọc state, attempt, boundary, claim và lifecycle.
- `knowledge_operations.py:345-357,1157-1177`: lookup và pending check xảy ra trước xử lý action.
- `knowledge_recovery.py:33-54`: stop fence hỏng bị từ chối; admission kiểm tra cả sự tồn tại của file.
- `knowledge_runtime.py:530-558,577-586`: inventory cũng giải tham chiếu operation, attempt và journal.

**Inference:** Ref hỏng có thể khiến `inspect` chết trước khi trả `corrupt_refs`, hoặc khiến `submit` chết trước khi đọc `ignored_refs`. Ngược lại, bỏ qua tùy ý ref chứng minh claim, approval hoặc Git effect sẽ cho phép hành động không đủ căn cứ.

**Đề xuất:** Quy định hai tầng:

1. **Control tối thiểu không được bỏ qua:** workflow identity, CAS preimage, publication exclusion, operation uniqueness, thông tin cần xác định Git effect và writer đang sống.
2. **Evidence nghiệp vụ có thể cách ly:** giữ pointer và bytes hỏng, ghi diagnostic riêng. Successor chỉ thay đúng đối tượng còn xác định được; cancel không biến phần không đọc được thành đã xác minh.

`inspect` cần degraded view, tiếp tục thu thập lỗi độc lập. Nếu mất bằng chứng cessation, giữ writer fence. Nếu mất chứng cứ integration, không revert theo OID do caller tự nhập.

Nên giới hạn cam kết G5 vào lỗi LLM và corruption phục hồi được; state JSON gốc không đọc được hoặc lock không quy được nguồn không thể được xử lý an toàn chỉ bằng `ignored_refs`.

---

## 2. Major

### M1. N4/N5 vẫn có thể chặn checkout; OC12 quá rộng

**Ảnh hưởng:** §6.3–4, §10, §12.5, §12.13.

**Fact:**

- `knowledge_runtime.py:532-586`: inventory kiểm tra model trước khi phân loại; còn xét planner window, partial recovery, pending publication, unmatched claim, interruption cleanup, marker, fence, lock, delegated writer, journal.
- `knowledge_recovery.py:51-54`: `require_unfenced` chỉ kiểm tra file tồn tại.
- `knowledge-scope-guard.mjs:95-108`: inventory incomplete, controls hoặc unsettled có thể chặn grant.
- `knowledge_operations.py:594-608`: scan tài nguyên workflow khác đọc trực tiếp state và attempts, không dùng kết quả `unsupported` của inventory.
- `progress.md:56`: P2-Q4 loại S/Harness/v5, không nói mọi terminal v6 có fence đều là legacy.

**Inference:** Chỉ sửa `stop_fence_status` không đủ. `unsupported = settled` có thể vừa không giải được đường đọc khác, vừa bỏ qua writer/lock còn hoạt động. Terminal có fence không tự chứng minh là record trước Phase 2.

**Đề xuất:** Phân loại envelope tối thiểu trước validator cũ; dùng chung tiêu chí ở inventory và resource admission. Không cần legacy reader đầy đủ. `unsupported` chỉ bỏ chặn khi không còn control hoạt động hoặc đã có quyết định cách ly rõ ràng. Settlement append-only phải gắn đúng workflow, fence hash và terminal cancellation receipt; mọi consumer control dùng cùng kết quả.

### M2. Còn một ngõ cụt ngoài N1–N8: `DEFERRED`

**Ảnh hưởng:** §3 G5.2, §6, §10, §12.

**Fact:**

- `workflow_definition.py:48`: `DEFERRED` là terminal.
- `knowledge_operations.py:539-540,1089-1090`: terminal không có action nghiệp vụ.
- `knowledge_runtime.py:539-540`: terminal ngoài `COMPLETED`, `CANCELLED` bị thêm reason `deferred`.
- `.agents/orchestration/wf_quick_update/state-model.md:232,243,247,253,294`: có nhiều cạnh thực tế vào `DEFERRED`.

**Inference:** Quick workflow deferred hợp lệ, không còn writer, vẫn có thể chặn DIRECT/planning trong khi không thể cancel.

**Đề xuất:** Quy định `DEFERRED` sạch control là settled đối với checkout hoặc có thao tác handoff/settlement terminal xác định. Không cần mở lại workflow terminal. Thêm case quick → deferred → standard workflow.

### M3. OC6 dùng thứ tự hai lịch sử nhưng chưa có tổng thứ tự

**Ảnh hưởng:** §5.2–5.4, §13.

**Fact:** `knowledge_core.py:642-673,976-977` dùng stage-entry sequence từ `history`; resolution được append riêng vào `boundary_history` tại `knowledge_operations.py:731`. Không phải mọi evidence đều là transition hoặc resolution.

**Inference:** Hai PRE unit có thể hoàn tất trong cùng stage-entry; seal có thể xảy ra trước acceptance. Evidence được tạo trước acceptance nhưng phụ thuộc output đã seal vẫn có thể lọt. Approval hoặc replacement vừa tạo có thể bị chính lần successor đó đánh stale nếu không có cutoff.

**Đề xuất:** Giữ cách bảo thủ theo thứ tự thay vì dựng dependency graph tổng quát, nhưng dùng **một mốc publication có tổng thứ tự**, hoặc cặp frontier được định nghĩa chính xác, kèm cutoff trước successor. Xác định rõ:

- target là seal hay acceptance;
- target thuộc phase nào, kể cả evidence không thuộc slot;
- stale theo **lần sử dụng/receipt**, không vô hiệu mọi nơi có cùng content hash;
- invalidation không xóa provenance, ngân sách, quyết định user hoặc lịch sử vật lý;
- rewind đi tới phase sớm nhất cần thực hiện lại, gồm cả approval nếu căn cứ duyệt đã stale.

### M4. Ngân sách, `no-start` và slot identity chưa nhất quán

**Ảnh hưởng:** §4.1–4.3, §8, §12.2.

**Fact:**

- `knowledge_core.py:642-677`: explicit unit dùng entry sequence + role + unit ID; intent được pin riêng, không nằm trong digest slot đó.
- `knowledge_core.py:728-741,962-973`: số attempt là `len(prior)+1`, giới hạn cả allocation và replay.
- `knowledge_recovery.py:172-189,211-234`: `no-start` có resolution trong lịch sử, gồm cả unclaimed và claimed có veto.
- `knowledge_operations.py:739,1205-1206`: còn tính `replacement_allowed` theo `< 2` và ánh xạ lỗi thành `retry_exhausted`.
- `.agents/orchestration/wf_feature_development/state-model.md:251,257-260`: `test_artifact_failure` có self-loop; `production_failure` từ TESTING chuyển sang IMPLEMENTATION/REMEDIATION, không phải self-loop.

**Inference:** OC2 không phải chỉ “giữ quy tắc Phase 1”: miễn phí mọi no-start trong mô hình mới có thể tạo vòng vô hạn và số attempt vượt 5 trong khi spend vẫn bằng 0. Rewind tạo stage entry mới còn có thể cấp lại 5 lượt ngoài ý muốn.

**Đề xuất:**

- Tách `attempt ordinal` tăng đơn điệu khỏi `charged attempts`.
- Xác định rõ unclaimed/veto có thuộc lượt tính phí; nếu miễn thì dừng auto-retry khi cùng lỗi pre-start chưa thay đổi, yêu cầu xử lý nguyên nhân. Không thêm category cap trái P2-T3.
- Giữ ngân sách cùng logical work qua self-loop, BLOCKED resume và rewind cùng unit; không dùng thay đổi entry để reset vô tình.
- Mỗi grant +1 có subject, decision evidence và operation ID duy nhất; replay không cộng lần hai. Không dùng grant tương lai để hợp thức hóa lịch sử quá ngân sách.
- Quy định retry cần predecessor đã đóng **và** unsuccessful/effectively withdrawn, lifecycle rõ, không có pending effect hay writer conflict.

### M5. PRE nhiều unit cần contract riêng tối thiểu, không chỉ mở parser

**Ảnh hưởng:** §8, §12.11.

**Fact:** `knowledge_execution_units.py:65-95,681-696,1656-1688,1866-1873` hiện gắn projection với implementation ownership, exact scope, planning trace, handover và aggregate receipt. `knowledge_core.py:664-673` không nhận tester unit.

**Inference:** PRE chạy selector có thể không sửa file nào. Hai unit có thể dùng chung test file hoặc fixture. Union manifest đơn thuần có thể nhận hai kết quả mâu thuẫn cho cùng vector, hoặc giữ baseline của unit trước khi unit sau sửa fixture chung.

**Đề xuất:** PRE dùng danh sách tuần tự đã duyệt trong verification-plan, pin ID, selector/vector, test-write scope có thể rỗng và revision. Bắt buộc:

- chỉ dispatch unit hợp lệ kế tiếp;
- `test_artifact_failure` quay lại đúng unit, cùng slot/budget;
- unit trước không bị chạy lại nếu còn hiệu lực;
- sửa fixture ảnh hưởng unit trước phải invalidate và thực hiện lại phần bị ảnh hưởng;
- aggregate theo định danh vector/check, không trùng hoặc thiếu, có quy tắc optional/skip, freshness và artifact identity;
- `baseline_ready` chỉ dùng aggregate hiệu lực, không dùng receipt implementation hoặc bằng chứng TESTING.

Không kéo toàn bộ cơ chế dependency/handover của implementation sang PRE nếu chưa cần.

### M6. Revert CAS phải có journal và crash recovery như integration

**Ảnh hưởng:** §4.2, §5.3, §12.9.

**Fact:** `knowledge_operations.py:1114-1127` ghi pending receipt trước Git CAS. `knowledge_snapshot.py:677-730` kiểm tra scope, marker, baseline, checkout, plan, dirty paths và transaction update-ref; HEAD đúng một mình không phải chứng cứ effect.

**Inference:** “Host revert theo CAS HEAD” chưa bảo vệ tình huống Git đã revert nhưng runtime chưa ghi successor, mất acknowledgement, checkout/index dirty hoặc có hai yêu cầu revert cùng snapshot.

**Đề xuất:** Tái sử dụng nguyên tắc reserve → Git transaction có marker → settle → commit receipt. Pin target ref, snapshot OID, verified current baseline, revert OID và các path bị ảnh hưởng. Replay đúng operation trả kết quả cũ; không double revert. Conflict/drift phải giữ người dùng khỏi trạng thái working tree đang revert dở.

### M7. Callback muộn và cancel chưa có quy tắc thắng race

**Ảnh hưởng:** §4.2, §6, §12.14.

**Fact:** `knowledge_operations.py:1324-1360` xác thực admission dưới state lock; `:1386-1406` chỉ đưa sự kiện muộn của `interrupted` vào late-event. Status hợp lệ hiện bị giới hạn ở `:493-497`. `knowledge_snapshot.py:733-744` cũng giới hạn disposition khi retire.

**Inference:** Cancel thắng trước admission, cancel sau admission nhưng trước start, hoặc terminal thắng ngay trước cancel cần kết quả khác nhau. Không thể chỉ thêm `cancelled` vào enum.

**Đề xuất:** Điểm phân xử là CAS dưới cùng publication exclusion:

- Cancel thắng trước admission: reservation mất hiệu lực, không spawn.
- Admission thắng trước cancel: retire claim, giữ writer fence nếu cần.
- Terminal/integration thắng: reload, ghi trạng thái Git thực tế; không giả nhận đã reject.
- Callback start/terminal đến sau retirement: xác thực attempt/claim/child chính xác, chỉ append late evidence, không mở lại lifecycle hoặc đưa snapshot vào đường integration.
- Cleanup sau CAS bị crash phải replay được theo đúng attempt, không xóa marker của attempt thay thế.

### M8. Đợt A có nguy cơ xóa nhầm hạ tầng dùng chung của v6

**Ảnh hưởng:** §10, §13–15.

**Fact:**

- `inventory.md:3,16-19,25,34,63,142-146`: inventory chưa đầy đủ; 7.199 dòng là kích thước ứng viên, không phải net deletion.
- `knowledge_core.py:129-143,256-260`: có import helper rejection trong đường đọc chung.
- `knowledge_transition.py:426-435,449-457` và `knowledge_transition_history.py:124-125`: route verification dùng helper rejection.
- `knowledge_operations.py:1086-1088`: publisher gọi `knowledge_native.journal` trước khi xử lý action.
- `knowledge_operations.py:735-739`: nhánh trả capacity S cùng tồn tại với giới hạn non-S.
- `inventory.md:133-138`: CI có selector chung lẫn S/Harness, bao gồm Windows recovery.

**Inference:** “Gỡ nhánh profile, giữ test xanh” chưa đủ để bảo đảm đường v6 hoạt động. Xóa retry module trong A khi caller/dependency vẫn cần ở A có thể gây lỗi import hoặc mất hành vi ngay cả khi B sẽ thay.

**Đề xuất:** **Giữ A → B theo P2-S4**, nhưng A phải là điểm cutover chạy độc lập:

1. Phân loại helper generic và chuyển caller trước khi xóa định nghĩa.
2. Xóa root enrollment/router/reader profile cùng schema, validator, adapter và selector tương ứng.
3. Không xóa native lifecycle, journal, attempt recovery chỉ vì tên có `native`.
4. Giữ giới hạn non-S hiện tại tới B nếu mục tiêu A là không đổi hành vi.
5. Chuyển coverage CAS/lifecycle/approval/recovery trước khi xóa test profile; thêm phân loại `test_knowledge_return_correction_lifecycle.py`, hiện có trong inventory nhưng thiếu ở §10.
6. Chứng minh riêng A bằng các kiểm tra v6 mục tiêu; B mới đổi luật chung. Review tổng thể một lần không thay thế verification riêng của A.

### M9. Quyền main chưa bao phủ hết mutation surface

**Ảnh hưởng:** §9, §12.12.

**Fact:** `knowledge-core-task-guard.mjs:435-447` gọi scope guard trước và chặn cả `notebook_edit`, LSP rename/rename_file/code_actions có apply. `knowledge-scope-guard.mjs:392-407` còn bó buộc main khi có coordination grant sống.

**Inference:** Nới bốn tool đã nêu không đảm bảo P2-R1 trên các đường còn lại. Ngược lại, cho phép LSP refactor nhiều file chỉ dựa vào input path có thể chạm runtime gián tiếp.

**Đề xuất:** Tách nhánh main trước grant coordination, kiểm tra tập đích thực tế của mutation có thể xác định. Quy định rõ LSP, notebook, patch nhiều file, move/delete, path chưa tồn tại dưới symlink/junction, alias Windows, worktree khác và batch chứa cả runtime lẫn ngoài runtime. Không vô tình nới child hoặc cho main ghi qua đường host nội bộ.

---

## 3. Minor

### m1. Bốn đường đóng attempt không phản ánh đủ lifecycle

**Ảnh hưởng:** §3 G5.1, §4.2, §11.

**Fact:** `knowledge_recovery.py:211-234` đã có `not_started`; `knowledge_operations.py:977-1013` reject snapshot dẫn tới non-delivery; integration không đồng nghĩa accepted delivery.

**Đề xuất:** Tách bảng:

- lifecycle: unclaimed/veto, open, terminal, verified interruption;
- Git: no-delta, retained, rejected, integrated, reverted;
- delivery: accepted, failed, not-delivered, cancelled.

Không cần ba state machine mới; chỉ cần tránh dùng một status cho ba ý nghĩa khác nhau. Đặc biệt, reject snapshot không mặc nhiên được tính delivery như §4.2(a).

### m2. Mã lỗi và mô tả slot chưa khớp host

**Ảnh hưởng:** §4.1, §12.2.

**Fact:** `knowledge_operations.py:1205-1206` đổi `slot_attempts_exhausted` thành `retry_exhausted`; `knowledge_core.py:669-677` phân biệt slot explicit và implicit.

**Đề xuất:** Chọn một mã public cho inspect/submit và nêu đúng identity từng loại slot. Không quảng bá (3) như lối ra khi slot hết ngân sách nhưng chưa có accepted/sealed target.

### m3. Giá trị “gọn” chưa có tiêu chí kiểm chứng

**Ảnh hưởng:** §10, §13–14.

**Fact:** `inventory.md:144-146` chưa xác nhận số dòng xóa cuối cùng.

**Đề xuất:** Đổi “bỏ khoảng 7k dòng code profile” thành “khoảng 7,2k dòng ứng viên”. Tiêu chí gọn hữu ích hơn là: một bộ luật admission/replay; một projection hiệu lực; một quy tắc settlement; không thêm profile hoặc service mới.

---

## 4. Đánh giá N1–N8

| Ngõ cụt | Đánh giá bản nháp | Điều kiện còn thiếu |
|---|---|---|
| N1 — integrated, return sai | **Chưa đóng** | Tách non-delivery khỏi revert; target integration receipt; xử lý conflict và pending. |
| N2 — trần attempt | **Đóng một phần** | Đồng bộ allocation, replay, replacement eligibility, no-start, public error, ngân sách qua rewind. |
| N3 — cancel phải idle | **Chưa đóng** | Admission, submit, transition, replay, hold, cleanup và resource fence. |
| N4 — terminal stop fence | **Chưa đóng** | Settlement phải được mọi consumer công nhận; giữ đường phục hồi control còn sống. |
| N5 — validator từ chối record cũ | **Đóng một phần** | Phân loại trước validate; resource scan và checkout-level controls cùng tiêu chí. |
| N6 — policy null | **Đóng về ý định** | Đường publish/replay/bootstrap lock không phụ thuộc policy đã tạo. |
| N7 — PRE quá lớn | **Đóng về hướng** | Unit scope, self-loop, aggregate freshness, shared fixture, optional/reuse. |
| N8 — main không ghi được | **Đóng về hướng** | Thứ tự guard, coordination grant sống, mutation đa file và alias runtime. |

**Ngõ cụt bổ sung:** `DEFERRED` sạch vẫn unsettled; pending publication bị drift; pending plan publication gặp stop fence; indexed/prepared hold gặp outstanding attempt; cleanup sau CAS thất bại; corruption xảy ra trước admission; successor conflict khi không còn target/attempt hợp lệ.

---

## 5. Đánh giá OC1–OC12

| Quyết định | Ý kiến | Lý do / điều chỉnh |
|---|---|---|
| **OC1** — TESTING một unit | **Đồng ý** | Đúng phạm vi. TESTING có thể chạy selector nhưng vẫn là final gate độc lập. |
| **OC2** — no-start miễn phí | **Sửa** | Tách ordinal và spend; chỉ miễn với bằng chứng không chạy; không retry vô hạn cùng veto. Đây chưa phải quy tắc non-S hiện có. |
| **OC3** — retry sau khi đóng | **Sửa** | Đóng là cần, chưa đủ. Phải unsuccessful/effectively withdrawn, lifecycle rõ, không pending hoặc writer conflict. |
| **OC4** — (4) tự revert | **Thay** | Trái P2-C4/R2. Cho (4) retire non-delivery; (3) do user quyết định tác động Git. |
| **OC5** — không successor approval | **Đồng ý có điều kiện** | Approval không sửa trực tiếp, nhưng phải invalidate và quay về approval nếu căn cứ duyệt bị thay. |
| **OC6** — stale theo lịch sử | **Sửa** | Giữ invalidation bảo thủ, nhưng dùng frontier có tổng thứ tự và cutoff chính xác; không stale provenance/ngân sách. |
| **OC7** — cancel cả policy null | **Đồng ý** | Bắt buộc theo P2-C5; cần đường độc lập khỏi normal delivery prerequisites. |
| **OC8** — fence chỉ worktree | **Thay** | Trái Phase 1 D3/D4 và P2-C5. Fence theo attempt nhưng bảo vệ mọi tài nguyên xung đột. |
| **OC9** — settlement append-only | **Đồng ý có điều kiện** | Bind exact fence/terminal receipt; inventory, admission, cleanup cùng hiểu settlement. |
| **OC10** — PRE theo thứ tự plan | **Đồng ý** | Đơn giản, dễ audit; cần pin order/revision và xử lý self-loop/optional unit. |
| **OC11** — main ghi khi unsettled | **Đồng ý có điều kiện** | P2-R1 cho quyền main ngoài runtime. Không biến quyền đó thành xác nhận writer cũ đã dừng; giữ guard cho child và host integration. |
| **OC12** — unsupported = settled | **Thay** | Unsupported không chứng minh inert. Chỉ bỏ chặn legacy đã xác định/cách ly và không còn live control; không gộp v6 terminal có fence vào legacy. |

---

## 6. Phương án đơn giản hơn

Không đề xuất thêm service, dependency graph tổng quát hoặc một hệ correction lineage mới tương đương S.

Giữ năm thao tác nhưng dựa trên ba cơ chế chung:

1. **Retirement dùng chung:** `interrupted`, `not_delivered`, `cancelled` cùng logic xác định attempt/claim, ngăn delivery, ghi resolution, quản lý cleanup. Khác nhau ở điều kiện và thẩm quyền.
2. **Projection hiệu lực append-only:** lịch sử gốc không đổi; projection xác định result nào còn hiệu lực, stale frontier, lượt đã tiêu và grant. Admission, replay, transition và completion dùng chung định nghĩa.
3. **Publication Git dùng chung:** integration và revert dùng cùng nguyên tắc pending marker, CAS, reconciliation, idempotency. Không tạo đường Git riêng chỉ cho successor.

PRE dùng danh sách tuần tự đơn giản, không sao chép implementation handover graph. Cancel nên là thao tác host chuyên biệt nhưng vẫn ghi transition và audit tương thích, thay vì thêm ngoại lệ rải rác vào từng normal transition guard.

---

## 7. Kịch bản chấp nhận cần bổ sung vào §12

Ưu tiên các tình huống sau:

| # | Kịch bản | Kết quả bắt buộc |
|---|---|---|
| A1 | Cancel có indexed hold, prepared finalization, partial recovery hoặc planner window | Không nhận delivery; retire đúng control; inventory giải thích đầy đủ phần còn tồn tại. |
| A2 | Policy null + bootstrap lock mồ côi; terminal CAS thành công nhưng còn lock | Recover đúng lock rồi settle; không ghi đè publisher sống. |
| A3 | Pending integration trước Git CAS + HEAD drift | Xác định chưa có effect; huỷ reservation an toàn; cancel chạy được. |
| A4 | Crash sau Git CAS trước state CAS; mất acknowledgement | Reconcile marker, không integrate/revert hai lần; cancel không che giấu effect. |
| A5 | Pending plan publication + stop fence | Có đường xử lý xác định, không bị hai guard chặn lẫn nhau. |
| A6 | Cancel trước admission, sau admission trước start, sau terminal, đồng thời callback | Chỉ một kết quả authoritative; late event đúng attempt; không spawn lại. |
| A7 | Cancel còn writer, dispatch workflow khác cùng path và khác path | Tài nguyên xung đột bị bảo vệ đến khi qua §6; tài nguyên độc lập không bị chặn vô cớ. |
| A8 | Workflow `DEFERRED` sạch control | Checkout có đường handoff/tiếp tục hợp lệ. |
| A9 | Successor A→B→C, fork A→D, cycle và replay cùng operation | Chỉ head hợp lệ được thay; không double revert; lịch sử nguyên vẹn. |
| A10 | Successor PRE khi implementation/tester đang mở | Không rewind ngầm; host chỉ đúng settlement cần làm trước. |
| A11 | Replacement thiếu terminal, claim, receipt hoặc cùng SHA nhưng sai workflow/approval | Không được effective accepted; completion bị chặn. |
| A12 | Target đã integrate nhưng chưa accepted; revert conflict hoặc delta rỗng | Có đường non-delivery và remediation/cancel rõ ràng; orchestrator không tự revert. |
| A13 | SHA hỏng ở attempt, boundary, claim, operation chain, journal, stop fence và evidence nghiệp vụ | `inspect` degraded; chỉ bỏ qua loại cho phép; không mất writer/pending protection. |
| A14 | PRE unit 2 self-loop sau unit 1 accepted; unit 2 sửa fixture ảnh hưởng unit 1 | Đúng slot/budget; chỉ rerun phần còn thiếu/stale; aggregate không nhận bằng chứng cũ. |
| A15 | PRE selector-only, zero-write, hai unit trùng vector, optional unit bỏ qua | Không cần fake test mutation; không double-count hoặc bỏ thiếu check. |
| A16 | Nhiều no-start liên tiếp xen interrupted, attempt thật và replay +1 | Ordinal liên tục, spend đúng, không tự lặp vô hạn, grant chỉ cộng một lần. |
| A17 | Rewind sau khi hết 5 lượt; BLOCKED resume; production failure quay lại implementation | Không reset ngoài ý muốn; quyền retry đúng theo logical work. |
| A18 | Legacy unsupported có active lock/writer; v6 CANCELLED giữ journal/fence đã settle | Không nhầm unsupported với inert; không chặn vì evidence đã settle. |
| A19 | Main có coordination grant còn sống; patch đa file, rename, junction và alias runtime | Ghi ngoài runtime đúng quyền; không cho mutation runtime thông qua target phụ. |
| A20 | Điểm commit A chưa có B | V6 không profile hoàn tất được bootstrap → approval → PRE → implementation → TESTING → review; recovery generic và checkpoint còn hoạt động. |

Kịch bản §12.15 hiện dùng điều kiện “CANCELLED **hoặc** attempt PRE thay thế”. Nên tách thành hai fixture độc lập: một chứng minh đường thoát an toàn, một chứng minh **tiếp tục công việc**. Nếu chỉ cancel thành công, chưa chứng minh N1 được sửa.

---

## 8. Câu hỏi thực sự cần user quyết

Các nội dung khác có thể sửa theo quyết định đã có, không cần mở lại grilling toàn bộ.

1. **Writer sau cancel:** user có muốn checkout tiếp tục cho công việc không xung đột nhưng giữ fence trên tài nguyên writer cũ, kể cả DIRECT/workflow mới, cho đến khi qua §6 không? Đây là phương án tôi khuyến nghị để giữ P2-C5 và Phase 1.
2. **No-start:** một admission bị native veto có tiêu lượt không? Khuyến nghị không tính trường hợp chưa chạy có bằng chứng, nhưng không tự lặp cùng lỗi chưa thay đổi.
3. **Ngân sách qua rewind:** successor quay lại cùng logical work có giữ số lượt đã dùng không? Khuyến nghị giữ; chỉ cấp thêm bằng (1). Công việc khác thực sự được approval mới mới có slot mới.
4. **Khi revert conflict:** có cho phép user duyệt một đường remediation trên baseline hiện tại thay cho revert không? Cần chốt để workflow tiếp tục được thay vì chỉ còn cancel.
5. **Phạm vi chống corruption:** có đồng ý giới hạn cam kết host recovery vào workflow còn xác định được identity/CAS/control, thay vì hứa phục hồi cả state gốc hoặc lock không quy được nguồn không?

**OC4 không cần hỏi lại nếu giữ nguyên P2-C4/R2:** bỏ quyền tự revert của orchestrator. Chỉ hỏi user nếu muốn thay chính quyết định đã chốt.

---

## 9. Phạm vi và preflight

Đây là review thiết kế, không phải kết luận code review sau implementation. Tôi đã đọc tài liệu và các đoạn source liên quan; CodeGraph bị guard từ chối nên đối chiếu bằng đọc source trực tiếp. Không sửa file, không chạy test, không đọc runtime/archive hay kho snapshot. SHA bản nháp lấy theo `progress.md:103`, không tính lại độc lập.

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
  skills_loaded:
    - using-superpowers
    - project-knowledge
```

**Khuyến nghị cuối:** sửa B1–B5 và chốt semantics M1–M7 ngay trong design trước khi user duyệt. Giữ một branch, A→B, review chung; không cần tăng số lệnh hoặc mở rộng thành framework recovery mới.