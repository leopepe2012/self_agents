# Thiết kế: Flexible guard cho workflow execution

- Ngày: 2026-12-12
- Trạng thái: bản nháp chờ người dùng duyệt
- Vị trí lưu dự kiến: `.agents/plans/2026-12-12-flexible-guards/design.md`
- Repo: `F:/CodeSource/self_agents`

## 1. Ý định và lý do

Hiện nay các cơ chế validate state trong workflow execution vừa phức tạp vừa chồng chéo. Một lỗi nhỏ, thường xuất hiện sau `PRE_IMPLEMENT_TESTING` hoặc sau `IMPLEMENTATION`, có thể làm workflow kẹt cứng. Khi đó không retry hay correct được, phiên đang chạy bị nhốt lại, và người dùng phải mở phiên mới hoặc bỏ cả workflow. Hệ quả là triển khai workflow tốn rất nhiều token, thời gian và công sức.

Mục tiêu là **gọt dần knowledge-core v6 hiện có** để mọi lỗi đều có đường sửa tại đúng chỗ phát sinh. Khi cần, hệ thống dừng lại hỏi người dùng thay vì tự khóa. Chỉ data model giao tiếp giữa các thành phần là giữ cứng.

Cần chia việc lớn, nhất là implement, thành nhiều lượt dispatch nhỏ nối tiếp nhau. Hiện hai lượt implement trong cùng một lần vào stage có thể bị gộp vào một slot. Lượt sau bị coi là retry dù làm việc khác (`knowledge_core.py:601-636,669-682,794-810`).

**Nguyên tắc cốt lõi** (theo review của thinker): tách **gỡ được khỏi chỗ kẹt** khỏi **được phép đi tiếp**. Guard vẫn có thể từ chối một thao tác nguy hiểm, nhưng mọi lần từ chối phải kèm ít nhất một lối ra hợp lệ: sửa, retry, defer, chuyển hướng, hủy, hoặc chạy tiếp ở nơi khác.

### Các sự cố thật làm căn cứ

| Ngày | Điểm kẹt | Cơ chế gây kẹt | Trạng thái hiện tại |
|---|---|---|---|
| 28/11 | PRE | `tester_stage close` pin digest, rồi `core-resolve` mới parse report và từ chối; sửa report thì digest đổi; return đã index nên `core-interrupted` và `core-record-partial` cũng từ chối | Đã thu hẹp một phần nhờ `preseal_recovery` và RC-001 (02/12), chưa chạy lại để xác nhận |
| 29/11 | Hoàn tất | Phần ghi chấp nhận `plan_check` thừa, phần đọc lịch sử từ chối | **Đã sửa**: dùng chung `validate_decision` (`knowledge_transition.py:227,308`; `knowledge_transition_history.py:50-81`) |
| 06/12 | TESTING | `tester_stage open` chạy trước `core-prepare`; stage đã mở mà chưa dispatch thì không đóng được; phiên bị bind chỉ còn dispatch tester; retry sau implement trả `retry_not_eligible` vì đòi duyệt lại plan | Chưa sửa |
| 12/12 | Dispatch sau CANCELLED | Sau khi hủy các workflow checkpoint `wf-feat-flexguard-s1`, `wf-feat-flexguard-s1r`, `wf-bug-flexguard-s1r4`, phiên vẫn bind với workflow đã hủy. Advisor chặn mọi `task`, kể cả DIRECT (D1, xem 5.8) | Chưa sửa; phải mở phiên mới |

## 2. Mục tiêu

- **G1.** Không có trạng thái nào mà workflow vừa không retry được, vừa không correct được, vừa không hủy được, vừa không chạy tiếp ở nơi khác được.
- **G2.** Workflow đang kẹt hoặc BLOCKED không nhốt phiên OMP và không ngăn bắt đầu workflow mới. Workflow mới chạy trong phiên mới hoặc linked worktree riêng (quyết định của người dùng: dùng lại cùng checkout là việc sau).
- **G3.** Sai ở đâu sửa ở đó. Agent gây lỗi, kể cả orchestrator, được thêm lượt dispatch correction trong ngân sách ở mục 5.
- **G4.** Mỗi luật validate chỉ được định nghĩa một lần, và phần ghi lẫn phần đọc dùng cùng một bản. Bỏ việc kiểm lặp cùng một điều ở 3–4 lớp như hiện nay.
- **G5.** Giảm số lần dispatch lại và số lần hỏi duyệt lại không cần thiết.
- **G6.** Cho phép chia task thành nhiều unit chạy tuần tự, kể cả sau knowledge writer và khi sửa sau POST. Mỗi checkout vẫn chỉ có một writer hoạt động tại một thời điểm.

## 3. Phi mục tiêu

- Không xây harness mới thay cho knowledge-core.
- Không đổi data model giao tiếp: `result-contract/*.schema.json`, dạng return và handoff của các role.
- Không nới ranh giới vùng ghi của từng role (tester chỉ sửa test, implementer sửa production, reviewer không ghi). Chỉ đổi cách xử lý khi có vi phạm.
- Không bỏ giới hạn 3 cycle review (`knowledge_core.py:787-796`, có thể cấu hình). Giới hạn này tách riêng với các correction về định dạng.
- Chưa làm việc dùng lại cùng checkout cho workflow mới trong khi workflow cũ còn delta dở (để giai đoạn sau, xem slice 4b).

## 4. Phản mục tiêu (vẫn chạy được nhưng coi là thất bại)

- Hai writer cùng ghi một worktree, hoặc workflow mới nhận nhầm delta dở của workflow cũ.
- Mất thay đổi người dùng làm xen vào trong lúc hoàn tác hay khôi phục.
- Vòng sửa vô tận: ngân sách bị reset qua đổi role, replanning, hay đổi tên lỗi.
- Orchestrator tự chấm bài của mình: tự tuyên bố đã sửa xong mà không có kiểm độc lập, hoặc viết lại lịch sử đã pin.
- Dựng ra evidence chưa từng chạy, hoặc biến evidence thiếu thành "đã đạt" bằng defer.
- Defer biến việc dở dang thành COMPLETED mà không ai thấy danh sách nợ.
- Thêm một cơ chế song song với cơ chế đã có (`correction_boundary`, `preseal_recovery`, operational blocker, retry extension, idle cancellation) thay vì mở rộng cơ chế đó.
- Làm hỏng phần đọc dữ liệu v5 đã pin hoặc instance v6 đang tồn tại.

## 5. Các quyết định đã chốt

### 5.1 Phần giữ cứng (người dùng)

Data model giao tiếp giữa orchestrator và subagent, và giữa các subagent với nhau, được kiểm nghiêm ngặt và không nới. Vi phạm schema **không** đẩy workflow vào BLOCKED. Return sai được trả lại đúng agent gửi để sửa, và lượt sửa tính vào ngân sách ở 5.3.

### 5.2 Ranh giới vùng ghi (người dùng, đã điều chỉnh theo review)

- Hạn chế ghi phòng ngừa vẫn giữ: hook và adapter vẫn chặn trước những gì chặn được.
- Khi vi phạm vẫn xảy ra, **orchestrator quyết định** cách xử lý, không BLOCKED:
  - Agent vi phạm chỉ sửa trong vùng của chính nó.
  - Phần delta nằm ở vùng của role khác được chuyển cho owner của vùng đó. Owner quyết định giữ lại hay hoàn tác, và chỉ hoàn tác phần delta đã xác minh là của agent vi phạm, với điều kiện file chưa bị ai sửa thêm kể từ đó.
  - Phần chồng lên thay đổi của người dùng, hoặc không xác định được là của ai, thì người dùng quyết.
  - Không bao giờ tự động khôi phục cả file.
  - Thay đổi vượt scope đã duyệt thì hỏi người dùng.
- Mỗi quyết định ghi một bản ghi chỉ-thêm vào lịch sử workflow.

### 5.3 Ngân sách correction

- **Một file cấu hình chung (người dùng):** `.agents/orchestration/orchestration.config.json`. Dành một mục riêng cho ngân sách và retry, ví dụ `retry_policy`, giữ cấu trúc `workflows.<name>.limits` và `roles` của `pin_from_config` (`knowledge_retry_policy.py:293-311`). Chọn JSON thay vì YAML (tôi quyết) để giữ `strict_json`. Python và Node đều đọc được mà không cần thêm thư viện.
- **Giới hạn theo cấu hình (người dùng):** mở rộng `knowledge-core-retry-policy` cho profile mới. Khai báo các giới hạn trong cấu hình, không viết số cố định trong script. Các số dưới đây là mặc định: 5 vòng mỗi lỗi gốc, hỏi ở vòng 3, trần tổng 15, 5 lượt correction mỗi slot và dừng sau 2 vòng không tiến triển khi còn ít nhất 2 lỗi gốc mở.
- Chỉ đọc file khi bootstrap workflow mới rồi pin policy vào snapshot bất biến. Override ban đầu chỉ được siết giới hạn. `pinned_policy` kiểm snapshot, không đọc lại file cấu hình (`knowledge_retry_policy.py:33-38,314-325`). Muốn tăng giữa chừng thì dùng extension ở 5.4.
- **Theo lỗi gốc (người dùng):** tối đa 5 vòng. Sau vòng 3 mà vẫn sai thì dừng: agent báo orchestrator, orchestrator báo người dùng, người dùng quyết có dùng 2 vòng còn lại hay không.
- **Lỗi phát sinh (người dùng):** orchestrator phải đánh giá kỹ xem lỗi mới có phải do lần sửa trước gây ra không. Lỗi phát sinh dùng chung ngân sách và mốc vòng 3 của lỗi gốc.
- **Trần tổng (người dùng):** tối đa **15 lượt dispatch correction** cho cả workflow. Ngoài ra, nếu **2 vòng liên tiếp không giảm số lỗi gốc còn mở** thì dừng (người dùng). **Luật này chỉ áp dụng khi có từ 2 lỗi gốc đang mở trở lên** (người dùng). Khi chỉ có một lỗi gốc, lỗi đó chỉ dừng ở mốc vòng 3 của chính nó, nên không bị hỏi 2 lần liên tiếp. Chạm một trong hai điều kiện thì dừng lại hỏi người dùng, không BLOCKED.
- **Cách tính (theo review):**
  - Mỗi lỗi gốc có ID cố định, được lưu lại. Định danh gồm luật đã chuẩn hóa và nghĩa vụ hoặc artifact bị ảnh hưởng. Không dựa vào chuỗi thông báo hay số dòng.
  - Một lần dispatch correction tính **1 vòng cho mỗi lỗi gốc mà nó nhắm tới**, không tính theo từng dòng chẩn đoán. Các lỗi tương thích nên gộp vào một lần dispatch.
  - Vòng được giữ chỗ trước khi dispatch và được chốt một cách idempotent; replay không bị tính hai lần. Tái dùng cơ chế reservation và replay của B3 (`knowledge_retry_policy.py`), nhưng không giữ ngữ nghĩa +1 của nó.
  - Lỗi tái phát, hoặc lỗi bị chuyển sang role khác, giữ nguyên lineage và ngân sách cũ. Đổi role hay replanning không reset được ngân sách.
  - Quyết định "phát sinh" hay "độc lập" được ghi kèm bằng chứng: lỗi có nằm trong delta của lần sửa trước không, luật báo lỗi có liên quan vùng vừa sửa không, và so với kết quả kiểm trước đó. Mọi lần tách hoặc gộp đều phải ghi lại rõ ràng.
  - Nếu không chắc, xếp vào nhóm lỗi gốc (tôi chọn, vì cách này dừng sớm hơn). Người dùng có thể tách lại khi được hỏi ở vòng 3.
- Ngân sách này **chỉ thay** giới hạn 2 harness correction (`HARNESS_CORRECTION_LIMIT`) và phần nới +1 của B3 (`knowledge_retry_extension.py`).
- **Trần mỗi slot logic (người dùng):** thay trần 2 attempt (`knowledge_core.py:675,798`) bằng **mặc định 5 lượt correction có tính phí**, ngoài lần giao đầu. Số `attempt` chỉ dùng để định danh và sắp thứ tự, không dùng để xét trần. Ví dụ: nếu sau lần giao đầu chỉ có correction thì mặc định tối đa 6 attempt (1 lần giao đầu + 5 lượt correction). Mức người dùng duyệt cho slot luôn được ưu tiên hơn mức mặc định, kể cả khi vượt 5 lượt correction (5.4). Trần của slot áp dụng song song với ngân sách correction. Chạm giới hạn nào trước thì dừng hỏi người dùng, không BLOCKED, không từ chối cứng bằng `slot_attempts_exhausted`.
- **Chạy lại vì lỗi môi trường đã xác minh** (tôi quyết), như tool crash hay provider lỗi: vẫn ghi lại và tính vào trần tổng 15, nhưng không tính vào vòng correction của lỗi gốc. Cả lần giao đầu và các lượt chạy lại này đều không tăng bộ đếm correction của slot.
- **Một trần tổng cho profile mới:** dùng một khóa policy với mặc định 15. Có thể dùng lại `max_recovery_dispatches_per_workflow` thay cho mặc định 20 hiện nay (`knowledge_retry_policy.py:12-19,127-128`). Không áp dụng song song hai trần 20 và 15.
- **Dung lượng slot:** với profile mới, kiểm đồng thời ba khóa khi bootstrap, sau khi áp dụng override theo workflow và role, và sau mỗi lần người dùng duyệt tăng (`knowledge_retry_policy.py:12-19,87-138`):
  - `max_delivery_corrections` giới hạn số lượt correction có tính phí.
  - `max_execution_attempts` phải đủ cho 1 lần giao đầu, toàn bộ `max_delivery_corrections` và mọi `task_retry` được phép. Giữ cách tính của `settlement`: return bị reject vẫn tiêu một lượt thực thi, lỗi môi trường và `no_start` đã xác minh thì không. `require_capacity` kiểm cả lượt đã dùng và lượt đang giữ chỗ (`executions + reserved`). Giữ mặc định cũ là 2 sẽ chặn sớm khi hai return liên tiếp bị reject.
  - `max_dispatches_per_slot` phải đủ cho toàn bộ `max_execution_attempts` cộng các lượt chạy lại vì lỗi môi trường và `no_start` được phép.
- **Những dispatch tính vào vòng correction** (tôi quyết): mọi dispatch có mục đích sửa một lỗi gốc đã ghi nhận, gồm sửa định dạng hoặc envelope, implementer sửa sau khi test thất bại, owner xử lý delta vượt quyền, và orchestrator tự đính chính. **Không tính:** dispatch giao việc lần đầu, chạy lại vì lỗi môi trường đã xác minh, và cycle review. Cycle review vẫn theo giới hạn review riêng; dispatch sửa finding của review tính vào cycle review, không tính vào ngân sách correction.
- **Một "vòng" của luật không tiến triển** (tôi quyết) là một lần dispatch correction đã được chốt. Lỗi môi trường đã xác minh không làm tăng bộ đếm này.
- **Cửa sổ không tiến triển là 2 vòng liên tiếp và chỉ tính khi có từ 2 lỗi gốc đang mở trở lên** (người dùng). Nếu số lỗi gốc đang mở giảm xuống còn 1, luật không tiến triển ngừng áp dụng; lỗi còn lại chỉ theo mốc vòng 3 và trần 5 của nó.
- **Thoát khỏi điểm dừng:** khi người dùng duyệt chạy tiếp, dù sau mốc vòng 3, sau không tiến triển hay sau khi được cấp thêm vòng, hệ thống mở **đúng một cửa sổ quan sát mới** cho điều kiện không tiến triển. Số vòng đã dùng không bị reset. Cửa sổ mới cũng không được mở lại tự động; muốn mở tiếp phải có một lần duyệt mới. Sau khi duyệt, vòng tiếp theo phải chạy được. Nếu đến hết cửa sổ mới mà vẫn sai thì dừng hỏi lại.
- **Báo cáo ở vòng 3, ở trần tổng, hay khi không còn tiến triển** cần ngắn: lỗi gốc và các lỗi phát sinh, đã thử gì, vì sao vẫn sai, gợi ý bước tiếp theo.

### 5.4 Lối ra khi hết ngân sách hoặc lỗi không sửa được

Người dùng chọn một trong bốn:
1. **Cấp thêm vòng** (người dùng): áp dụng khi chạm trần của lỗi gốc, của slot, của workflow hoặc khi không tiến triển. Tái dùng extension có bằng chứng của B3 (`knowledge_retry_extension.py:22-31,133-139`), bỏ giới hạn "một lần, +1". Không sửa file cấu hình hay policy đã pin. Mức người dùng duyệt luôn ưu tiên hơn cấu hình trong đúng phạm vi đã duyệt, kể cả khi vượt 5 lượt correction của slot.
   - Mỗi lần tăng phải có quyết định mới của người dùng, không bao giờ tự động tăng. Ghi một bản ghi chỉ-thêm gồm phạm vi (lỗi gốc nào, slot nào hoặc trần tổng), mức tăng từng khóa và lời duyệt nguyên văn. Khi cấp thêm correction cho một slot, nâng cả `max_execution_attempts` và `max_dispatches_per_slot` để đủ chỗ theo 5.3 cho đúng slot đó. Duyệt một lần và ghi chung trong một extension, không hỏi riêng từng khóa.
   - Mức +2 vòng cho một lỗi gốc hoặc +5 cho trần tổng chỉ là đề xuất. Người dùng có thể chọn số khác.
2. **Defer:** ghi thành nợ rồi đi tiếp (xem 5.5).
3. **Chuyển hướng:** giao role khác hoặc quay về planning, giữ nguyên lineage. Lineage và ngân sách đi theo lỗi gốc; muốn chạy tiếp sau khi chuyển hướng vẫn phải cấp thêm vòng.
4. **Hủy workflow.**

Không lựa chọn nào dẫn tới BLOCKED. Khi workflow đang chờ quyết định này, nó không nhốt phiên và không chặn workflow mới (5.7).

### 5.5 Defer (người dùng)

- **Được defer:** nghĩa vụ test chưa đạt; finding review mức Medium hoặc Low; thiếu tài liệu hoặc comment; check phụ thuộc môi trường, ví dụ chỉ chạy được trên Linux CI.
- **Không bao giờ được defer** (theo review): envelope sai schema, thiếu quyền hoặc approval, lifecycle không xác định, evidence không toàn vẹn.
- Mỗi mục defer ghi rõ: nghĩa vụ, tác động, owner, điều kiện xem lại, và lần duyệt rõ ràng của người dùng (nguyên văn).
- Workflow có mục bị defer kết thúc ở **COMPLETED, kèm danh sách nợ trong final report** (người dùng). Danh sách nợ phải hiện trong báo cáo cuối và trong state.
- **Defer chỉ hoãn từng nghĩa vụ riêng lẻ, không bỏ qua cổng** (người dùng). Vẫn bắt buộc:
  - có baseline PRE trước khi implement;
  - có ít nhất một lần final test chạy thật trước khi hoàn tất;
  - không còn lỗi production đã xác nhận mà chưa xử lý trước khi vào review.
  Ở mỗi cổng, nghĩa vụ đã defer được coi như "không bắt buộc" khi xét điều kiện qua cổng, nhưng phần evidence thiếu hoặc sai không bao giờ được coi là "đạt".

### 5.6 Orchestrator tự đính chính (người dùng chọn phương án; chi tiết theo review)

- Đề xuất **chưa publish** thì sửa tại chỗ.
- Lỗi **đã publish** thì ghi một bản thay thế qua một contract có version. Bản này gắn digest gốc, mô tả lỗi, bản thay thế và các bản ghi phía sau bị ảnh hưởng.
- Bản thay thế **phải qua kiểm độc lập và tất định**, dùng chính validator mà phần đọc lịch sử dùng.
- **Chỉ hỏi người dùng** khi bản thay thế làm đổi quyền hoặc approval. Các trường hợp khác thì báo lại cho người dùng.
- Không viết lại lịch sử đã pin. Không dùng bản thay thế để tạo ra evidence của một lần chạy chưa từng có.
- Nếu không thể đính chính, ví dụ lịch sử không còn replay được, thì luôn còn đường kế nhiệm: chạy tiếp ở phiên hoặc worktree riêng.

### 5.7 Workflow kẹt và workflow mới (người dùng: chạy riêng trước)

- **Tách phiên khỏi workflow:** một phiên OMP rời được khỏi workflow đang kẹt, kể cả BLOCKED hay held, để làm việc khác hoặc bắt đầu workflow mới. Quyền điều khiển workflow cũ không chuyển cho ai, và nó vẫn giữ quyền recovery của mình.
- Tách phải làm **cả phía core** (`knowledge-core-task-guard.mjs` bind/release) **lẫn phía advisor checkpoint** (`advisor-reconciliation-core.mjs:219-237,512-528`). Lịch sử, các concern còn mở và review đang chờ vẫn được giữ.
- Workflow mới chạy trong phiên mới hoặc linked worktree riêng. Không bảo đảm luôn có linked worktree; đó là một lựa chọn cách ly, không phải một quyền mặc định.
- **Khi không có checkout riêng** (tôi quyết, để tránh hai writer): workflow mới có ghi phải chạy trên một checkout vật lý khác, ví dụ `git worktree add` hoặc clone. Trong checkout đang bị chiếm, phiên mới chỉ được làm việc chỉ đọc, như review, phân tích hay chẩn đoán, cùng các thao tác recovery của chính workflow cũ.
- Dùng lại cùng checkout là một dự án tương lai, không thuộc lần giao này (xem slice 4b).
- **Workflow v6 đang kẹt sẵn** (người dùng): chỉ kiểm kê, tách phiên, rồi cho hủy hoặc chạy kế nhiệm ở nơi riêng. Các cơ chế mới (hủy stage, correction mở rộng, ngân sách, defer, tự đính chính) chỉ áp dụng cho workflow tạo sau khi triển khai, theo version hoặc profile mới. Không migrate instance cũ. Tách phiên và hủy qua các đường đã có (idle cancellation, operational blocker) phải dùng được trên instance cũ.

### 5.8 Advisor reconciliation không chặn (người dùng)

**Khi dispatch `task` (người dùng):** advisor **ghi lại, cảnh báo và vẫn cho dispatch**. Bỏ chặn ở D1–D5 và bổ sung cảnh báo ở D5b. Không cần người dùng trả lời trước khi dispatch.

| Điểm | Dòng trong `.omp/extensions/advisor-reconciliation-gate.mjs` | Điều kiện và hành vi hiện tại |
|---|---|---|
| D1 | 211–214 | Workflow không còn `running` hoặc thiếu `toolCallId`: `Advisor inventory: native task identity or active workflow unavailable.` |
| D2 | 198–201 | `dispatchCheckpointVerdict` báo thiếu marker, receipt chưa reconcile hoặc chưa xác nhận, report đã đổi hay concern chưa phân loại (`advisor-reconciliation-enforcement.mjs:210-263`). |
| D3 | 187–196 | Gộp reviewer với agent khác, gọi reviewer ngoài trạng thái review đang hoạt động, hoặc lần review trước còn `pending` hay `conflict`. |
| D4 | 215–220 | Không ghi được inventory của lần dispatch. |
| D5 | 154–161 | Chặn khi binding mơ hồ (`ambiguous_main_session_binding`, `ambiguous_native_child_binding`) hoặc đã tìm được ledger nhưng `loadWorkflowRuntime` không đọc được runtime hay định danh không khớp (`advisor-reconciliation-core.mjs:237,251-257,698`). |
| D5b | 147–152 | Ledger hỏng hoặc không đọc được: `findBoundLedger` và `findBoundChildLedger` âm thầm bỏ qua lỗi `loadLedger` (`advisor-reconciliation-core.mjs:44-45,229-235,688-696`). Nếu không còn kết quả khớp thì đi theo nhánh chưa bind, advisor không chặn; chỉ cảnh báo trên console khi main gọi reviewer. |

- Cảnh báo phải đọc lại được sau khi mở lại phiên: ghi vào ledger/inventory hoặc bản ghi riêng của phiên, không chỉ in ra console. Khi không thể ghi an toàn vào ledger (nhất là D4, D5), bắt buộc ghi độc lập với ledger đó. Không đoán workflow, ghi đè review đang chờ hay gán `task` mới cho workflow đã kết thúc.
- **D5b:** vẫn cho dispatch, ghi chẩn đoán bên ngoài ledger lỗi để thấy khi kiểm kê phiên và khi hoàn tất. Không suy ra workflow sở hữu phiên từ ledger lỗi, không coi đó là bằng chứng đã bind, không sửa hay ghi lại ledger đó.
- **Ngoài phạm vi (người dùng):** D6 `knowledge.before` (dòng 166, 204; journal của native knowledge pilot trong `knowledge-native-guard.mjs`) và guard lease của core (`coreTask.before`, `guardWrite`, dòng 132–138) vẫn có quyền từ chối như cũ. Cảnh báo của advisor không bỏ qua các guard này.

**Vì sao D1 nhốt phiên:** `findBoundLedger` chỉ đối chiếu file phiên, không xét workflow đã kết thúc chưa (`advisor-reconciliation-core.mjs:219-239`). Chưa có tool release phía advisor. Bind lại workflow đã dừng gặp `checkpoint_binding_requires_running_workflow`; bind sang workflow khác đang chạy gặp `session_bound_to_other_workflow` (`advisor-reconciliation-core.mjs:516,523-524`).

Chỉ đổi cách xử lý binding cũ ở nhánh dispatch. **Không lọc bỏ mọi workflow không `running` trong `findBoundLedger`**: `session_stop` vẫn cần tìm evidence cuối kỳ (dòng 302), `bindCheckpointMainSession` phải ngăn bind kép và `knowledge_dispatch_arm` vẫn tra binding (`knowledge-native-guard.mjs:138`). Được dispatch không có nghĩa là đã tách phiên. Muốn dùng lại phiên cho workflow khác sau khi workflow cũ kết thúc vẫn phải tách theo 5.7; lưu bản ghi xác nhận tách bên ngoài evidence bất biến của workflow cũ.

**Khi hoàn tất (người dùng):** cả lúc chuyển sang `COMPLETED` lẫn tại `session_stop` (dòng 296–325, `checkpointVerdict` hoặc `completionVerdict`), advisor không chặn cứng. Nếu còn concern chưa xử lý, thiếu receipt hoặc không xác minh được, **dừng lại hỏi người dùng**: xử lý ngay hay defer từng mục đủ điều kiện theo 5.4–5.5. Không tự chọn khi chưa có trả lời, không chuyển sang BLOCKED và không khóa phiên. Defer phải ghi nợ trong state và final report, không biến kết quả thành “đạt”. Nếu đã có quyết định cho đúng mục và evidence không đổi thì không hỏi lại. `session_stop` không sửa lịch sử đã chốt.

### 5.9 Chia task thành các unit tuần tự (người dùng)

- **Chỉ profile mới** cho khai báo execution unit trong workflow có `contract_profile`. Hiện harness và flex bị từ chối bằng `unit_staging_not_enabled` hoặc `execution_units_not_enabled` (`knowledge_execution_units.py:651-718`). Profile và instance cũ giữ nguyên hành vi (5.7).
- **Mỗi unit có slot riêng.** Trong cùng một lần vào `IMPLEMENTATION`, unit B nhận việc lần đầu sau khi unit A đã được accepted không phải là retry của A. Chỉ các lượt correction của cùng unit mới trừ vào ngân sách slot đó (5.3). Chia unit không đặt lại ngân sách lỗi gốc hay trần tổng.
- **Nới thứ tự, không nới quyền ghi.** Không lấy lần thử đầu tiên của knowledge writer, kể cả lần thất bại, làm hạn chót cho các unit xếp trước. Cho unit còn lại chạy sau writer và cho repair sau POST theo scope đã duyệt (`knowledge_staging_schedule.py:332-412`). Vẫn giữ lock của parent và delegated writer. Phải giải quyết boundary và claim trước khi dispatch tiếp (`knowledge_worktree.py:434-439`, `knowledge_core.py:777-784`).
- **Một knowledge writer duy nhất** phải phủ mọi path tài liệu và registry knowledge. Không reconcile riêng từng unit. Chỉ rời `IMPLEMENTATION` khi đủ receipt của mọi unit bắt buộc và knowledge writer đã được accepted (`knowledge_staging_schedule.py:19-98,501,568`, `knowledge_execution_units.py:1537-1565`).
- **Truy được owner và các editor của mỗi path (người dùng).** Ghi riêng unit chịu trách nhiệm ban đầu (`original_unit`) và unit sửa gần nhất (`latest_edit_unit`). Giữ cả chuỗi editor theo thứ tự chỉnh sửa để truy được mọi unit từng sửa path đó. Dùng thông tin này khi xét độ phủ scope, quyền hoàn tác hoặc sửa, reconcile và freshness.
- **Path dùng chung (người dùng):** profile mới bỏ giới hạn hai unit và một lần handover trên mỗi path (`knowledge_execution_units.py:140-154`). Mỗi lần chuyển sang unit khác phải có handover tường minh theo đúng thứ tự phụ thuộc. Chuỗi editor là bản ghi chỉ-thêm. Mỗi lần sửa, kể cả repair của cùng unit, có một bản ghi riêng. Không ghi đè hay rút gọn lịch sử.
- Dispatch vẫn phải khớp paths của unit. Lịch sử sửa không tự cấp quyền ghi. Không chuyển path knowledge qua handover theo stage (`knowledge_execution_units.py:39-44,1347-1399`).

## 6. Thứ tự triển khai (người dùng chọn thứ tự của thinker)

Mỗi slice phải giao được và an toàn khi đứng riêng.

1. **Hủy và retry stage chưa dispatch.** Stage tester đã `open` nhưng chưa có arm, claim, writer hay journal xung đột (chứng minh được khi đang giữ lock) thì bỏ được và mở lại. Tái dùng cơ chế superseded-cycle (`tester_stage.py:549-557,685-713`) và idle cancellation (`RUNTIME_CONTRACT.md:617`). Slice này không đụng tới ngân sách.
   - **Retry test sau implement mà không cần duyệt lại plan** (tôi quyết): chỉ cho workflow theo profile mới. Áp dụng khi plan, scope và verification plan không đổi, và lần trước là một return thất bại thật hoặc một stage bị bỏ trước khi dispatch. Không mở rộng cho profile cũ. Nếu phần này phụ thuộc ngân sách thì chuyển sang slice 3.
2. **Tách phiên, bỏ chặn phía advisor và kiểm kê các workflow đang kẹt.**
   - Tách phiên phía core và phía advisor như 5.7. **Cùng slice 2 (người dùng):** triển khai 5.8, gồm cảnh báo khi dispatch và dừng hỏi khi hoàn tất. Giao luôn phần ghi nợ cần cho advisor; slice 3 dùng lại khi mở rộng defer.
   - Kiểm kê mọi runtime đang BLOCKED hoặc held trong `.agents/orchestration/runtime/`, rồi chỉ ra đường hợp lệ cho từng cái: resume, hủy, reconcile, hoặc kế nhiệm ở nơi riêng.
   - Tái dùng operational blocker ở những chỗ hợp lệ. Bổ sung đường ra cho `CODE_REVIEW` và `REMEDIATION`, hiện không có đường resume trực tiếp (`RUNTIME_CONTRACT.md:599`).
3. **Phân loại lỗi, lineage và ngân sách** theo 5.3–5.6, gồm defer và tự đính chính của orchestrator. Chỉ sau khi slice này xong mới mở correction rộng hơn:
   - Chuyển hẳn `pin_from_config` và test bootstrap sang `.agents/orchestration/orchestration.config.json` (`knowledge_retry_policy.py:296`, `test_knowledge_bootstrap.py:487`). Bỏ đường dẫn `.agents/orchestration/retry-policy.json`, không đọc song song. Giữ nguyên `core-retry-policy.json` vì đây là snapshot của từng workflow, không phải file cấu hình (`knowledge_bootstrap.py:41`, `knowledge-core-task-guard.mjs:292`).
   - Mở rộng policy, cấu hình và extension của B3 theo 5.3–5.4. Chỉ profile mới thay `attempt not in (1, 2)` và `HARNESS_CORRECTION_LIMIT` bằng giới hạn từ policy đã pin và các extension đã duyệt. Profile và instance cũ giữ nguyên policy đã pin và hành vi hiện có, kể cả `(1, 2)` ở nơi đang áp dụng (5.7).
   - Dùng lại các bộ đếm riêng `corrections`, `infrastructure` và `no_start` của `require_capacity` (`knowledge_retry_policy.py:121-138`). Guard xét trần correction của slot theo số lượt có tính phí, không theo `len(prior) + 1` (`knowledge_core.py:675,796-798`). Định nghĩa lại ngoại lệ retry của tester ở `TESTING` đang gắn với `attempt == 2` (`knowledge_core.py:645`) cho policy mới. Chi tiết để người triển khai quyết (mục 8).
   - Phân biệt rõ các loại: sửa định dạng, chạy lại thật, sửa lại bản đã giao (immutable delivery revision), replay journal chính xác, và provenance không phục hồi được.
   - Mở correction cho return đã index hoặc seal, tái dùng `correction_boundary` và `preseal_recovery`.
   - Thêm đường correction riêng cho return của reviewer: giữ nguyên finding và cách đếm cycle review.
   - Mở rộng correction sang luồng mặc định, không chỉ profile harness.
   - **Slice 3b — Chia task tuần tự (người dùng):** giao riêng sau slice 3, trước slice 4. Mở execution unit và tách slot theo 5.9. Điều chỉnh deadline của staging cho unit chạy sau writer và repair sau POST. Giữ một knowledge writer, kiểm scope và handover theo path, không cho hai writer chạy đồng thời.
4. **Vi phạm vùng ghi** theo 5.2.
   - **4b, ngoài phạm vi lần giao này** (theo lựa chọn "chạy riêng trước" của người dùng): dùng lại cùng checkout. Chỉ chuyển occupant khi chứng minh được writer cũ đã dừng, ownership đã được rào, và delta đã xử lý xong; việc chuyển phải nguyên tử. Cách ly do CANCELLED còn giữ delta (`knowledge_worktree.py:73-110`) đổi thành một lần người dùng quyết về phần delta đó. Ghi lại ở đây để dự án sau tiếp nối.
5. **Gộp các luật kiểm.** Gộp dần các luật thuần (schema, ngữ pháp report, định danh) về một bản dùng chung cho phần ghi, phần đọc và replay lịch sử. **Không** gộp mọi lần kiểm vào một lần chạy: quyền, freshness và evidence vẫn phải kiểm lại ở mỗi ranh giới quyền, vì chúng thay đổi theo thời gian. Các cụm đang trùng cần xử lý:
   - report PRE: schema, close, `knowledge_stage_evidence`, transition;
   - scope: trước dispatch, lúc nhận return, reconcile;
   - freshness: kiểm ở 4 chỗ.

Việc kèm theo (tôi quyết): `completionVerdict` ở enforce mode luôn thêm `omp_runtime_certification_not_implemented` (`advisor-reconciliation-enforcement.mjs:137-141`). Không hiện thực certification, không tuyên bố enforce đã pass. Kết quả `incomplete` vẫn theo 5.8: dừng hỏi, không chặn cứng.

## 7. Ràng buộc

- Giữ tương thích phần đọc: dữ liệu v5 đã pin và instance v6 đang tồn tại vẫn đọc được. Hành vi mới đi kèm version hoặc profile mới; không âm thầm migrate instance cũ.
- CI có nhiều job riêng: active v6, compatibility, harness, candidate và Windows (`.github/workflows/agent-contracts.yml`). Mỗi slice phải xanh ở các job liên quan.
- Sửa test theo contract mới, không giữ assertion chặn cứng cho hành vi đã thay, kể cả khi hết lượt (`test_harness_admission.py:522-526`).
- **Policy mới:** kiểm cả mặc định và cấu hình siết giới hạn theo workflow, role. Đổi file sau bootstrap chỉ ảnh hưởng workflow mới. Thử cấp thêm vượt cấu hình: chỉ phạm vi được duyệt thay đổi, file cấu hình và snapshot đã pin giữ nguyên. Replay không cấp trùng. Kiểm quan hệ giữa ba khóa dung lượng ở 5.3 khi bootstrap, sau override và sau khi cấp thêm.
- **Trần mỗi slot:** `test_vp004_flex_blocked_post_retry_eligibility_and_attempt_ceiling` đang kiểm trần 2 attempt (`test_harness_admission.py:802,876`). Giữ kiểm tra cũ cho profile cũ. Chỉ với profile mới, khi các giới hạn khác cho phép, kiểm ba ca:
  - Sau lần giao đầu, cho chạy đủ 5 lượt correction có tính phí. Trước khi dispatch lượt correction có tính phí thứ 6, dừng hỏi người dùng, không từ chối cứng bằng `slot_attempts_exhausted`. Khi người dùng cấp thêm cho slot đó, kiểm lượt này chạy được và hệ thống dừng hỏi theo trần mới.
  - Sau lần giao đầu, xen 1 lượt chạy lại vì lỗi môi trường đã xác minh. Lượt này vẫn được ghi lại và tính vào trần tổng 15. Cho chạy đủ 5 lượt correction có tính phí (đến attempt 7), không hỏi sớm. Chỉ dừng hỏi khi định dispatch lượt correction có tính phí thứ 6 (attempt 8).
  - Cho các return thật liên tiếp bị reject từ lần giao đầu. Cả 5 lượt correction có tính phí phải thực sự được dispatch, không gặp `core_retry_budget_exhausted` do `max_execution_attempts`. Chỉ dừng hỏi trước lượt correction thứ 6. Sau một lần người dùng duyệt tăng cho slot, lượt thứ 6 phải được dispatch mà không hỏi lại cho từng khóa.
- **Unit tuần tự (slice 3b):** chỉ giữ kỳ vọng từ chối lượt implement thành công thứ hai dùng chung slot ngầm định cho profile cũ (`test_knowledge_core.py:591-605`). Với profile mới, kiểm:
  - Dispatch lần lượt nhiều unit implement trong cùng stage, kể cả unit xếp trước nhưng chạy sau writer. Mỗi unit mới có slot riêng, không bị coi là retry. Correction chỉ trừ vào slot của unit đó. Repair sau POST vẫn dispatch được (`test_knowledge_core.py:1133-1258`, `test_knowledge_candidate_integration.py:1845-1861,1895-1903`).
  - Hai writer cùng checkout không được chạy đồng thời. Thiếu handover thì không được sửa path dùng chung. Sau handover hợp lệ vẫn xác định được unit ban đầu và unit sửa gần nhất (`test_knowledge_core.py:780-807,845-865`, `test_harness_admission.py:199-223`).
  - A sửa path P rồi handover cho B. B sửa P, sau POST lại repair trên P. Sau khi replay, chuỗi editor của P phải là `A → B → B (repair)`, với `original_unit = A` và `latest_edit_unit = B`. Repair là một lần sửa riêng. Replay hoặc gửi lại cùng request không tạo bản ghi trùng. Phải phát hiện khi chuỗi bị ghi đè hoặc rút gọn.
  - Một knowledge writer phải phủ đủ path tài liệu và registry. Thiếu path, thiếu receipt bắt buộc hoặc writer chưa được accepted thì chưa được rời `IMPLEMENTATION` (`test_knowledge_core.py:505-523,572-589,1133-1258`).
- **Dispatch:** thay assertion chặn bằng kiểm tra `task` được dispatch khi các guard khác cho phép và cảnh báo còn đọc được sau khi mở lại phiên. Trong `.agents/tests/`:
  - `test_advisor_reconciliation_f1.mjs:268-273` (review trước còn pending) và `test_advisor_reconciliation_stage3.mjs:154-164,187-192,203-211,229-236` (pending, batch lẫn reviewer, concern chưa phân loại, report đã đổi, nạp lại extension). `test_advisor_reconciliation_f3.mjs:213-223` kiểm verdict nội bộ: vẫn phát hiện receipt thiếu bằng chứng, không dùng chẩn đoán đó để cấm dispatch.
  - Bổ sung ca DIRECT sau CANCELLED, thiếu `toolCallId`, reviewer ngoài trạng thái review, `conflict` và lỗi ghi inventory. D6/core vẫn từ chối đúng phạm vi.
  - D5: kiểm riêng binding mơ hồ của main và của child; khi đã khớp ledger, kiểm runtime không đọc được và runtime sai định danh.
  - D5b: với cả main và child, cho tra ledger có JSON hỏng hoặc sai contract. Vẫn dispatch, không suy đoán binding hay chủ phiên, giữ nguyên từng byte của ledger. Chẩn đoán lưu ngoài ledger phải hiện khi kiểm kê phiên và khi hoàn tất.
  - **Không nhầm với bind:** giữ từ chối bind kép khi chưa tách (`test_advisor_reconciliation_f1.mjs:176`). `test_advisor_review_lifecycle.mjs:56-65,116-123` kiểm completion lặp, xung đột và tra binding mơ hồ, không phải assertion chặn `task`.
- **Hoàn tất:** đổi assertion chặn `session_stop` ở `test_advisor_reconciliation_stage3.mjs:213-227` và `test_advisor_reconciliation_batch_c.mjs:85-100,125-135` sang dừng hỏi, giữ evidence nguyên vẹn kể cả khi ledger bị khóa. Kiểm cả đường chuyển sang `COMPLETED`: xử lý xong thì đi tiếp; defer hợp lệ thì hiện nợ ở cả hai nơi, không hỏi lại khi dừng phiên; mục bị cấm defer không được bỏ qua.
- Bắt buộc có test chứng minh mỗi điểm dừng thoát được: sau khi người dùng duyệt chạy tiếp, vòng kế tiếp thực sự được dispatch, và nếu vẫn còn sai thì hệ thống dừng hỏi lại đúng tại điểm dừng tiếp theo, không bị kẹt.
- "Flexible" vẫn phải **tất định và test được**. Mỗi guard được mô tả bằng một bảng quyết định: profile, stage, tình trạng evidence và lifecycle, ánh xạ sang hành động được phép, mức tính ngân sách và kết quả khi replay. Bảng phải phủ cả các ca crash, sửa đồng thời và request lặp.
- Ownership theo repo: production, contract và docs do `implementer`; test do `tester`; review do `code_reviewer`. Orchestrator không tự ghi.

## 8. Để lại cho người triển khai

- Tên trường và version của contract ghi nhận owner, editor gần nhất và chuỗi editor theo từng path (5.9). Cách biểu diễn slot, thứ tự unit và repair sau POST trong contract hiện có.
- Tên mục và các khóa mới trong `orchestration.config.json`, kể cả khóa cho trần tổng, và version của contract `knowledge-core-retry-policy`.
- Giá trị cụ thể của `max_execution_attempts` và `max_dispatches_per_slot` theo 5.3, và cách xét lại ngoại lệ retry của tester ở slice 3.
- Tên trường, tên contract và version cụ thể cho: lineage lỗi, ngân sách, mục defer, bản thay thế của orchestrator, bản ghi tách phiên.
- Nơi lưu cảnh báo của phiên theo 5.8, kể cả chẩn đoán D5b, miễn ghi và đọc lại được mà không cần ledger đang lỗi.
- Cách tách các script hiện có. Ưu tiên sửa tại chỗ thay vì thêm module mới, trừ khi cần một module dùng chung cho luật kiểm.
- Ở slice 3, mỗi loại correction được thiết kế chi tiết thế nào, miễn giữ được các phản mục tiêu.
- Lỗi môi trường được xác minh bằng cách nào: tái dùng bằng chứng infrastructure và no-start hiện có của B3.
- Thứ tự file trong từng slice và cách chia commit.

## 9. Lựa chọn tôi tự quyết (người dùng cần soát)

- Đánh số slice chia task là 3b để giữ nguyên các tham chiếu tới slice 4, 4b và 5.
- Chọn JSON thay vì YAML để giữ `strict_json` và không thêm thư viện cho Python hay Node.
- Không chắc là lỗi phát sinh hay độc lập thì xếp vào nhóm lỗi gốc.
- Mỗi lần người dùng duyệt chạy tiếp mở đúng một cửa sổ quan sát mới cho luật không tiến triển, không reset số vòng đã dùng. Ngưỡng 2 vòng và điều kiện có từ 2 lỗi gốc trở lên là lựa chọn của người dùng, không thuộc mục này.
- Chạy lại vì lỗi môi trường đã xác minh vẫn được ghi lại và tính vào trần tổng, nhưng không trừ vòng correction của lỗi gốc hay lượt correction của slot.
- Retry test sau implement mà không duyệt lại plan chỉ áp dụng cho profile mới, với plan, scope và verification plan không đổi (slice 1).
- Không hiện thực certification cho enforce mode; vẫn áp dụng cách dừng hỏi ở 5.8.
- Chỉ cho defer phần đối soát advisor còn thiếu (kể cả thiếu receipt) nếu đã xác minh độc lập được lifecycle, quyền, approval và tính toàn vẹn của evidence gốc. Không defer envelope sai schema, thiếu quyền hoặc approval, lifecycle chưa rõ hay evidence mất toàn vẹn (5.5). Nếu thiếu receipt khiến không xác minh được các điều kiện này thì phải xử lý hoặc chọn lối ra khác ở 5.4. Concern chỉ được defer nếu nghĩa vụ bên dưới thuộc diện cho phép ở 5.5.
- Giao phần ghi nợ advisor từ slice 2 để không phụ thuộc slice 3; không hỏi lại ở `session_stop` cho cùng quyết định khi evidence không đổi.
- Định nghĩa dispatch nào tính vào ngân sách, và một "vòng" của luật không tiến triển là gì (5.3).
- Mức cấp thêm tôi đề xuất: +2 cho một lỗi gốc, +5 cho trần tổng (5.4).
- Khi không có checkout riêng: workflow mới có ghi phải dùng checkout vật lý khác; checkout đang bị chiếm chỉ cho làm việc chỉ đọc (5.7).
- 4b (dùng lại cùng checkout) bị đưa ra khỏi lần giao này.
- Vị trí lưu tài liệu là `.agents/plans/2026-12-12-flexible-guards/`, theo quy ước repo, không dùng `docs/superpowers/specs`. Việc ghi file do `planner` thực hiện, theo ownership của repo.

## 10. Việc còn mở sau slice 3 (xử lý bổ sung sau)

Các đường dẫn bằng chứng dưới đây tính từ `.agents/orchestration/runtime/`. `review/` là `wf-review-flexguard-s3-20261213-evidence/`, `s3d/` là `wf-feat-flexguard-s3d-20261213-evidence/`.

- **CR-008 (Medium, liên quan CR-002):** đã sửa `knowledge_candidate_validation.dormant_suffix` và `knowledge_return_correction.candidate_parent`, mới kiểm compile/import/validator. Cần test nhận child hợp lệ, từ chối child lạc, stale hoặc hỏng, rồi review lại (`review/final-report.md`, `review/handoffs/review-report-cycle2.md`).
- **VP-003..006 và VP-008..012 của slice 3:** test remediation chỉ phủ từng dạng lỗi. Cần driver lifecycle S cô lập chạy đủ claim, native start/terminal, finalize, completion commit, reviewer child, các điểm crash và hai session cạnh tranh (`s3d/handoffs/outcome-handoff.md`, `s3d/test-report.json`: `GAP-S3D-LIFECYCLE`, `GAP-S3D-LIFECYCLE-PARTIAL`).
- **VP-004 và VP-007 của remediation:** VP-004 mới giả lập ghi đè report canonical, cần chạy hai cycle tester thật và đóng cả hai parent. VP-007 dùng dormant parent, cần chạy lại với predecessor bị reject đã settle (`review/handoffs/review-report-cycle2.md`).
- **Thay thế I (signed-absence):** mới kiểm ở mức tài liệu; nhánh N đã chạy. Cần chạy test thay thế I (`review/test-report.json`: `GAP-I-REPLACEMENT`).
- **VP-014 và VP-015 của slice 3:** chưa chạy trên OMP đã cài đặt và CI cùng revision. Cần chạy đủ cả hai và lưu kết quả. Vẫn giữ rollout hold cho F/S và `S_PROFILE_WRITER_ENABLED=False`; không suy ra được phép rollout (`review/final-report.md`, `slice-3/verification-plan.md` cạnh tài liệu này).
- **Binding intent mồ côi của slice 2:** vẫn tách thành bản sửa riêng theo quyết định của người dùng, chưa làm trong slice 3 (`wf-feat-flexguard-s3c-20261213-evidence/handoffs/successor-handoff.md`).
- **Bài học vận hành:** `tester_stage` chưa hỗ trợ `wf_code_review` nên phải ghi tay cycle token. Child hay trả envelope sai định dạng; tester từng báo 15 method thay vì 13. Orchestrator phải kiểm token, định dạng envelope và đối chiếu số method với log trước khi chốt (`review/cycle-state.json`, `review/handoffs/`, `review/final-report.md`, `review/test-logs/rev-test-003/`).
