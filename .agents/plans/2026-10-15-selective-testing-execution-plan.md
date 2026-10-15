# Kế hoạch giảm thời gian viết và chạy test có chọn lọc

Ngày: 2026-10-15. Trạng thái: **V1 đã hoàn tất T1–T5 và được re-review chấp nhận; T6 deferred sau rollout**.

Theo yêu cầu của người dùng, tài liệu này gộp spec, implementation plan, task list và verification plan trong **một file Markdown**. Đây là ngoại lệ về cách đóng gói tài liệu cho lần planning này; không sửa quy ước planning chung của repo và không khởi tạo workflow triển khai.

## 1. Kết quả cần đạt

Giảm thời gian của các phase test bằng ba thay đổi chính:

1. Chuyển scope từ verification case xuống test method và lệnh chạy cụ thể.
2. Kiểm tra scope được chọn có khớp với các test thực sự chạy hay không.
3. Giới hạn việc viết thêm test và loại bỏ rerun trùng lặp trên cùng đầu vào.

Giữ nguyên lifecycle PRE → implementation → POST → review, ownership và nghĩa vụ bắt buộc. Một suite xanh không thay thế coverage mapping; ít test hơn không tự chứng minh selector đúng.

## 2. Hiện trạng và bằng chứng

| Phát hiện | Bằng chứng đang có | Hệ quả |
| --- | --- | --- |
| Jev được quy định ở `shadow`; `assist` cũng chưa được narrowing | [TEST_SCOPE_SELECTOR.md](/F:/CodeSource/self_agents/.agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md:413) | Chưa thể kỳ vọng Jev giảm số case chạy theo policy hiện tại. |
| `PRE-CR-002` map tới một method nhưng command chạy cả file | [base-spec-manifest.json](/F:/CodeSource/self_agents/.agents/orchestration/runtime/spec-first-two-phase-testing-20261010-base-spec-manifest.json:31) | Case selection có thể hẹp nhưng execution vẫn rộng. |
| Sau khi thêm một `subTest`, report ghi chạy 42 test của file rồi toàn bộ 107 test | [nitfix-test-report.md](/F:/CodeSource/self_agents/.agents/orchestration/runtime/spec-first-two-phase-testing-20261010-nitfix-test-report.md:32) | Có lặp execution với scope bao hàm nhau. Cần giữ lại rerun có lý do, loại bỏ rerun theo thói quen. |
| Một final report ghi 25 phút design và 174 giây runner | [test-report.md](/F:/CodeSource/self_agents/.agents/orchestration/runtime/spec-first-two-phase-testing-20261010-test-report.md:84) | Phải giảm cả assessment/test authoring; chỉ tối ưu runner là chưa đủ. |
| Đã có bounded design, reuse/extend/create và delta-based selection | [tester.md](/F:/CodeSource/self_agents/.agents/agent_instructions/tester.md:76), [TESTING_CONTRACT.md](/F:/CodeSource/self_agents/.agents/orchestration/contracts/TESTING_CONTRACT.md:238) | Tái sử dụng contract hiện có, bổ sung phần thực thi và kiểm chứng còn thiếu. |
| Selector validator kiểm tra contract markers và wiring | [validate_test_scope_selector.py](/F:/CodeSource/self_agents/.agents/scripts/validate_test_scope_selector.py:51) | Marker hợp lệ chưa chứng minh command chạy đúng test. |

Các số liệu trên là báo cáo lịch sử được đọc lại, không phải benchmark mới và không đủ để suy rộng tỷ lệ tiết kiệm cho mọi workflow.

## 3. Spec và acceptance criteria

| ID | Requirement | Điều kiện chấp nhận |
| --- | --- | --- |
| R1 | Tester xác định danh sách test để chạy | Từ nghĩa vụ đã duyệt, tester lập danh sách executable test IDs cụ thể, map về từng verification case và truyền danh sách đó vào test script run; không dùng tên full test file thay cho danh sách case. Mỗi check có lý do, execution/reuse decision và đơn vị chạy nhỏ nhất đủ chứng minh nghĩa vụ. |
| R2 | Planned scope khớp actual scope | Với runner được hỗ trợ, report có expected/resolved/executed test IDs; thiếu, thừa hoặc selector không resolve không được chấp nhận là pass. |
| R3 | Scope dựa trên ảnh hưởng thực tế | Sửa test method không mặc nhiên chạy cả file; sửa shared setup/helper hoặc production phải xét các consumer liên quan. |
| R4 | Authoring có giới hạn | Mỗi test mới có approved requirement/finding, uncovered expected outcome và liên quan tới scope phase hiện tại. Có thể hoàn tất với zero new tests. |
| R5 | Rerun và evidence đúng nghĩa | Không lặp command/test tương đương vô cớ trên cùng snapshot; repaired detecting check luôn rerun; freshness và origin evidence giữ nguyên. |
| R6 | Jev không tạo overhead vô ích | Pilot dùng deterministic selection mặc định; shadow chỉ dùng cho mục tiêu calibration có ghi nhận; không mở active narrowing. |
| R7 | Giữ quality gates và adapter parity | PRE/POST, always/trigger/risk, compile gate, ownership và cùng canonical behavior trên Codex/Claude/OMP được bảo toàn. |
| R8 | Đo được hiệu quả | Report tách assessment/authoring, runner và overhead còn lại; đếm actual invocations, duplicate execution và scope expansion có lý do. |

## 4. Phạm vi V1

- Shared policy áp dụng cho workflow dùng canonical testing contracts.
- Thực thi và đối chiếu test IDs đầu tiên chỉ hỗ trợ Python `unittest` trong repo này.
- Standalone validator, build command và Node test script tiếp tục là check nguyên khối nếu chưa có selector hẹp hơn được xác minh.
- Các runner khác được yêu cầu cung cấp scope rõ ràng và bằng chứng theo khả năng thực tế; chưa được gắn nhãn đã có cơ chế đối chiếu như `unittest`.
- Dùng execution plan, PRE manifest và test report hiện có; không tạo state hoặc dịch vụ orchestration mới.

Ngoài phạm vi: dependency mới, framework selection đa ngôn ngữ, tự xây dependency graph/coverage database, cache qua nhiều workflow, parallel test scheduling, đổi model agent, bỏ PRE/POST, sửa CI thành selective-only, hoặc kích hoạt Jev active narrowing.

## 5. Các quyết định thiết kế

### D1. Chọn theo nghĩa vụ và delta, thực thi bằng identity cụ thể

Orchestrator tiếp tục chọn verification obligations và quyết định impact/risk scope. **Tester chịu trách nhiệm xác định đúng danh sách executable test cases/methods để chạy trong scope đó**, xác minh mapping với assertion hiện có và đưa danh sách vào test script run. Runner thực thi danh sách; orchestrator kiểm tra mapping/evidence trước khi nhận gate. Không giao việc chọn case cho runner bằng cách chỉ truyền tên full test file.

Quy trình bắt buộc của tester trước mỗi lần chạy:

1. Đọc nghĩa vụ được chọn, expected outcomes và delta/impact evidence phù hợp với phase; PRE dùng spec và source snapshot, không tạo production delta giả.
2. Xác định chính xác các method cần chạy, bao gồm direct checks và impacted regression đã được chọn; không chỉ lấy các method vừa sửa hoặc thêm.
3. Map mỗi verification case cần execute tới executable IDs và assertion chứng minh expected outcome; loại trùng danh sách. Giữ riêng các case dùng valid reused evidence.
4. Ghi danh sách vào `expected_test_ids` của execution group trong manifest/plan hiện có và truyền group đó vào test script run. Đây là danh sách đầu vào được kiểm soát, không phải danh sách được runner tự chọn sau khi chạy.
5. Nếu không xác định được danh sách đúng, coverage còn thiếu hoặc phát hiện cần scope rộng hơn, trả gap/re-assessment cho orchestrator. Không thay bằng full-file discovery để tiếp tục.

| Loại delta | Scope mặc định | Khi cần mở rộng |
| --- | --- | --- |
| Chỉ sửa assertion/body một vài test method | Các method đó, cùng nghĩa vụ bắt buộc của cycle | Chạm shared state, fixture, setup hoặc mapping cho thấy ảnh hưởng rộng hơn. |
| Thêm/sửa một `subTest` trong method | Toàn bộ method chứa subTest | Không tách case nhỏ hơn bằng cách rewrite test chỉ để đạt granularity. |
| Sửa setup/fixture/helper chung | Các test sử dụng thành phần chung | Dependency không xác minh được thì chọn phạm vi bảo thủ có lý do. |
| Sửa production behavior | Direct acceptance và impacted consumer regression | Risk/contract/security/schema/shared-core hoặc evidence failure kích hoạt mở rộng. |
| Chỉ đổi tài liệu không thực thi | Check phù hợp với nội dung tài liệu và gate bắt buộc | Prompt/contract Markdown có tác động hành vi agent không tự coi là tài liệu thuần túy. |

Method → class → file → suite là thứ tự xem xét độ rộng, không phải chuỗi tự động fallback. Mọi lựa chọn rộng hơn phải có lý do và thuộc approved scope. Sửa ít dòng hoặc ít test không đủ để kết luận blast radius nhỏ.

### D2. Tách authoring scope khỏi execution scope

Mỗi dispatch ghi rõ trong các trường handoff hiện có:

- Nghĩa vụ cần chứng minh và expected outcomes đã duyệt.
- Artifact được reuse/repair/extend/create; gap cụ thể cho từng quyền sửa/viết.
- Executable test/check mapping và execution/reuse decision.
- Budget, giới hạn amendment và expansion triggers.

PRE tập trung core obligations từ spec, không có production delta hoặc Jev. POST chỉ đánh giá baseline liên quan, sửa các gap đã xác định và thực hiện final verification. Không thêm test chỉ vì thấy thêm private branch hoặc muốn tăng test count.

Tái sử dụng test artifact và tái sử dụng evidence là hai quyết định độc lập. `artifact_action: reuse` vẫn có thể đi cùng `mode: execute`.

### D3. Dùng một scoped runner nhỏ cho unittest

Đã chốt thêm `.agents/scripts/run_scoped_tests.py`, là test-only harness do tester sở hữu, kèm kiểm tra test IDs thực chạy. Dùng Python standard library và cơ chế loader/result có sẵn của unittest.

Runner nhận execution group có `expected_test_ids` do tester xác định, chỉ load các IDs được liệt kê, đối chiếu rồi chạy đúng suite đã resolve. Không nhận tên full test file hoặc wildcard làm đầu vào thay cho danh sách test, không tự discover toàn file để chọn case, và không nhận một shell command tùy ý để cố parse ngược scope. Các standalone check vẫn dùng command riêng.

Yêu cầu hành vi:

1. Xác minh plan/group, phase, working directory và nguồn test thuộc workspace. Group gắn với source snapshot và các case/obligation tương ứng.
2. Resolve exact method IDs và kiểm tra danh tính nguồn import; lỗi import, `_FailedTest`, ID không tồn tại, unexpected ID hoặc empty selection ngoài zero-obligation path phải dừng trước khi chạy test body.
3. Khi approved scope thực sự cần toàn class/file/suite, tester vẫn phải lập explicit test ID list trước khi chạy, kèm expansion reason. Có thể dùng collection để lập inventory trước execution, nhưng tester phải chọn/xác minh danh sách theo nghĩa vụ; không dùng toàn bộ kết quả discover rộng để tự hợp thức hóa scope rộng.
4. Chạy suite đã resolve một lần; ghi resolved IDs, started/executed IDs, outcomes, exit status, duration và snapshot references. Đối chiếu theo identity, không chỉ số lượng test.
5. Hai case map cùng test thì chỉ chạy test một lần và giữ mapping tới cả hai case. Duplicate test ID ngoài chủ ý được chuẩn hóa, không nhân số invocation.
6. Skip, expected failure hoặc incomplete execution không tự thỏa mandatory obligation. PRE expected-red vẫn theo phân loại PRE riêng; runner failure không tự coi là expected-red.
7. Nếu input snapshot thay đổi trong lúc chạy, evidence chưa hợp lệ cho gate; orchestrator đánh giá lại phần bị ảnh hưởng.

V1 dùng method làm đơn vị tối thiểu. Custom test-loading hoặc generated suite không thể xác minh ổn định trả capability gap; không phát triển plugin adapter trong scope này. Module import vẫn có thể có side effect; resolve không phải sandbox hay chế độ hoàn toàn không thực thi code.

### D4. Lưu metadata bổ sung trong artifact hiện có

Không sửa schema của runtime-state chỉ để thêm test IDs. Đề xuất một block có version trong execution-plan/group và execution evidence:

```yaml
scoped_execution:
  version: 1
  runner: unittest
  groups:
    - id: EXEC-001
      case_ids: [VP-001]
      cwd: <workspace-relative directory>
      granularity: method
      expected_test_ids: [<module.Class.test_method>]
      expansion_reason: null
      input_snapshot_ref: <snapshot reference>
      evidence_ref: <runner result reference>
```

`case_ids` là verification case IDs; `expected_test_ids` là danh sách executable case/method IDs do tester lập và đưa vào script. Một verification case có thể cần nhiều test methods; một method có thể chứng minh nhiều verification cases nếu assertions đủ rõ. Hai loại ID không được dùng thay cho nhau.

Runner result ghi group ID, case IDs, expected/resolved/executed IDs, per-test outcomes, timestamps/duration, snapshot identity và exit status. Report tham chiếu result, không sao chép log dài vào mọi case.

PRE có group mapping trong manifest và report PRE; POST có group mapping trong `test_execution_plan` và report POST. Dùng chung executable identity contract, không áp dụng post semantic selector cho PRE.

### D5. Gate acceptance có kiểm tra máy được

Mở rộng validator selector hiện có với chế độ kiểm tra execution artifact và runner evidence. Cần kiểm tra group identity, exact sets, case coverage, outcomes, source snapshot references và phase; không chỉ thêm các marker Markdown.

Orchestrator bắt buộc dùng kết quả kiểm tra này trước khi nhận `baseline_ready` hoặc `tests_passed` cho scoped unittest group. PRE validator kiểm tra readiness/classification, không yêu cầu tất cả test xanh. POST validator yêu cầu passed evidence cho mọi selected mandatory obligation, hoặc valid reuse theo contract.

Đây là validation tại workflow gate, không phải chặn mọi shell command của agent. Agent vẫn có thể gọi raw runner; nhưng raw execution thiếu scoped evidence không đủ để thay thế bằng chứng bắt buộc cho group V1. Việc tuân thủ dispatch/gate phải được kiểm tra thêm bằng pilot thực tế.

### D6. Rerun nhỏ nhất, bảo toàn freshness

- Deduplicate execution theo test/check identity, relevant input snapshot, runner/toolchain profile và expectation. Không deduplicate chỉ theo chuỗi command hoặc Git HEAD.
- Đầu vào đã đổi thì đánh giá lại validity; V1 dùng fingerprint file liên quan, không suy luận method-level cache validity chỉ vì dòng sửa ở method khác.
- Chạy lại detecting check sau sửa lỗi. Sau đó chạy phần impacted còn lại; không mặc nhiên lặp scope ban đầu.
- Chỉ chạy suite rộng khi có trigger. Nếu ngay từ đầu đã chọn suite rộng, dùng một execution đó để map coverage thay vì chạy lại từng phần trên cùng snapshot.
- Nếu đã chạy focused checks rồi mới phát hiện cần suite rộng, overlap có thể hợp lệ; ghi lý do expansion thay vì ghi là duplicate vô cớ.
- First POST vẫn fresh-run mọi direct base obligation. PRE observations và implementation_feedback không được dùng làm final evidence.
- Không thay đổi mặc định `fresh_required`, yêu cầu same-workflow evidence, origin metadata hoặc quy tắc môi trường mutable.
- Giữ các validator bắt buộc khi canonical contract/workflow thay đổi. Không tự bỏ chúng vì focused tests đã xanh.

### D7. Budget cho assessment và authoring

Dùng lại `design_budget`, `permitted_artifact_actions` và một amendment batch của POST. Thêm giới hạn effort tương ứng vào PRE plan constraints, không thêm một runtime budget subsystem.

Mặc định đã chốt cho thay đổi nhỏ trong pilot: 5–10 phút assessment/authoring mỗi phase, tùy gap đã biết. Đây là estimate cần hiệu chỉnh, không phải deadline bắt buộc mọi test phải chạy xong.

Hết budget, cần batch mở rộng thứ hai, harness/dependency mới hoặc consumer scope chưa xác minh: trả gap report với smallest remaining scope. Mandatory gap vẫn chặn completion; không cắt check bắt buộc để đạt estimate. Giữ budget/history khi redispatch; runner time được ghi riêng.

### D8. Jev phục vụ calibration có chủ đích

Pilot selective execution dùng mode `disabled` có sẵn, chạy deterministic policy. Chỉ chọn `shadow` khi cycle ghi rõ calibration objective và frontier đủ điều kiện. Không đổi default của các runtime record cũ hoặc giả định `assist` giảm được scope.

Đây là thay đổi policy cần sửa đồng bộ contract/workflow references và validator/tests đang pin shadow-first. Không chỉ thêm một config override rồi để canonical docs mâu thuẫn.

`active_narrowing` giữ ngoài scope. Sau pilot, chỉ xem xét nếu phần ambiguity còn lại đáng kể và có calibration evidence; Jev vẫn không quyết định dependency, mandatory cases hoặc risk overrides.

### D9. Legacy và compatibility

- Historical terminal evidence giữ nguyên, chỉ đọc; không viết lại report để tạo scoped evidence hồi tố.
- Runtime instance đang chạy chỉ dùng policy mới sau khi orchestrator chốt lại current execution plan và ghi adoption trong metadata/history hiện có. Không sửa approval/expected results hoặc các evidence cũ.
- Không âm thầm bắt legacy plan pass theo format mới. Giữ đường legacy validation rõ ràng; khi một cycle đã adopt scoped execution thì thiếu group/evidence là gap.
- Không thay state graph trong V1. Nếu implementation phát hiện phải đổi transition/version/schema, dừng phần đó để sửa plan trước khi triển khai.

## 6. Change map

Các đường dẫn dưới đây là phạm vi dự kiến, cần kiểm tra lại current diff trước implementation.

| Thành phần | Thay đổi | Owner |
| --- | --- | --- |
| `.agents/orchestration/contracts/TESTING_CONTRACT.md` | Executable groups, authoring/execution separation, dedup/freshness, gate evidence, budget và adoption policy. | implementer |
| `.agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md` | Granularity, expansion reasons, deterministic pilot và calibration-only shadow. | implementer |
| `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` | Dispatch mang exact mapping, allowed authoring scope và group references cho PRE/POST. | implementer |
| `.agents/agent_instructions/{planner,tester,implementer}.md` | Planner map existing checks đủ cụ thể; tester xác định exact test ID list, map về nghĩa vụ và truyền vào scoped harness, giữ bounded authoring; implementer chỉ execute approved baseline command như hiện tại. | implementer |
| `.agents/orchestration/wf_*/WORKFLOW.md`, `ORCHESTRATOR.md` | Chỉ sửa policy references/validation instructions liên quan; giữ topology. | implementer |
| `.agents/scripts/run_scoped_tests.py` mới | Test-only unittest execution và machine-readable evidence; không thêm dependency. | tester |
| `.agents/scripts/validate_test_scope_selector.py` | Thêm artifact/evidence validation; giữ contract-tree validation hiện có. | implementer |
| `.agents/tests/test_test_scope_selector_contract.py`, `test_contract_validators.py` | Điều chỉnh expectations bị đổi policy, thêm focused behavioral validation cases. | tester |
| `.agents/tests/test_scoped_test_execution.py` mới | Kiểm chứng runner và evidence validation bằng fixture nhỏ. | tester |
| `.github/workflows/agent-contracts.yml` | Thêm test harness mới vào CI, giữ existing regression gates. | implementer |
| `.codex/agents/*`, `.claude/agents/*`, `.omp/agents/*` | Kiểm tra parity; chỉ sửa summary thật sự mâu thuẫn, không copy canonical policy. | implementer nếu cần |
| `.omp/extensions/jev/*`, package/lock files, runtime-state schemas | Không dự kiến sửa trong V1. | ngoài scope |

Không chỉnh file plan project-gate bootstrap đang có thay đổi của người dùng. Không chỉnh historical manifests/reports để chứng minh kết quả của implementation mới.

## 7. Task list và trình tự

Main/orchestrator điều phối; implementer và tester giữ đúng write ownership. Mỗi dispatch đọc config agent hiện hành và log model/effort/access/permission thực dùng.

Theo dõi thực hiện ngày 2026-10-16: **T1–T5 hoàn tất; T6 chưa hoàn tất, deferred sau rollout**. Runtime và báo cáo cuối tại `.agents/orchestration/runtime/selective-testing-20261015-final-report.md` là nguồn evidence. Cycle2 có sáu group / 32 exact method IDs, tất cả passed và paired validation hợp lệ; 12 nghĩa vụ (VP-01–10, CR-001/002) satisfied. Re-review đóng CR-001, CR-002 và gap VP-09, không còn finding chặn. Pilot chứng minh exact method selection và mở rộng tới hai consumer thực sự của shared helper. Cycle1/evidence đã invalidated được bảo toàn; không reuse cho acceptance cycle2. Cumulative design 13 phút qua hai batch có re-scope; không mở batch thứ ba. Thời gian runner process cycle2 18.093761 giây (nội bộ 16.001490 giây), chưa phải bằng chứng mức tiết kiệm workflow. T6 cần số liệu 5–10 workflow thực tế.

| Task | Nội dung và đầu ra | Requirement | Phụ thuộc |
| --- | --- | --- | --- |
| T1 | Chốt scope, snapshot baseline và approved obligations; ghi unittest pilot và danh sách file được chạm. | R1–R8 | Review/approval kế hoạch |
| T2 | Tester tạo PRE baseline nhỏ cho exact selection, invalid selection và evidence mismatch; xác định danh sách executable test IDs của baseline; dùng fixture riêng, không chạy full suite chỉ để lấy red. | R1, R2, R5, R7 | T1 |
| T3 | Implementer cập nhật canonical policy, dispatch, artifact validation, ownership references và CI wiring. | R1–R7 | T2 baseline_ready |
| T4 | Tester xây test-only scoped harness, hoàn thiện behavioral cases, xác định exact test ID list cho selected obligations và truyền list vào script để final verification theo delta. | R1–R5, R7 | T3 compile/build evidence |
| T5 | Orchestrator thực hiện một live pilot nhỏ: vài method được sửa, exact execution được ghi; thêm một tình huống shared helper cần mở rộng. Reviewer kiểm tra diff, gates và residual risks. | R1–R8 | T4 |
| T6 | Theo dõi 5–10 workflow phù hợp bằng report hiện có; tổng hợp hiệu quả, expansion và overhead; quyết định có mở rộng runner support/Jev calibration không. | R6, R8 | T5 đạt gate |

T3/T4 không dispatch song song trên file chung. Nếu scoped runner phát hiện vấn đề ở validator/policy, tester trả classification và scope sửa cho implementer; không tự sửa production-side validator. Một final tester assessment/amendment batch mặc định; chỉ mở thêm khi có re-scope có lý do.

T5 là acceptance pilot của implementation V1. T6 là đánh giá hiệu quả sau rollout, không được báo đã hoàn tất trong PR chỉ vì đã tạo các trường telemetry.

## 8. Verification plan

Expected behavior dưới đây là nghĩa vụ; không phải yêu cầu viết một test method cho mỗi dòng. Reuse/extend check hiện có trước, một test có thể chứng minh nhiều nghĩa vụ khi assertion đủ rõ.

| Case | Hành vi cần chứng minh | Expected result | Mapping/action | Selection/freshness |
| --- | --- | --- | --- | --- |
| VP-01 | Tester map selected obligations thành hai exact method IDs trong module có thêm một method gây lỗi nếu bị chạy, rồi đưa list vào script | List có coverage mapping tới nghĩa vụ; hai exact IDs chạy một lần; method ngoài scope không chạy; report giữ được planned/actual IDs. | Harness fixture mới + live pilot mapping; create | always / fresh_required |
| VP-02 | Thiếu explicit test ID list, chỉ truyền full test file/wildcard, selector không tồn tại, import sai nguồn, hoặc resolved set thừa/thiếu | Báo selection/capability error trước test bodies; không fallback full file; không pass. | Harness/validator tests; create | always / fresh_required |
| VP-03 | Hai case cùng map một test | Một invocation, hai case mappings, coverage hợp lệ; không nhân runner count. | Gộp với fixture VP-01 nếu đủ; extend | always / fresh_required |
| VP-04 | Shared helper thay đổi hoặc risk trigger có evidence | Orchestrator chọn affected tests/expanded group có reason; thiếu relation evidence thì không được semantic narrowing. | Contract tests + live pilot; extend | impact_based / fresh_required |
| VP-05 | Evidence group thiếu ID, outcome không đủ, snapshot khác hoặc thuộc phase khác | Validator từ chối acceptance; PRE red không thỏa POST; skip không thỏa mandatory pass. | Artifact validator tests; extend | always / fresh_required |
| VP-06 | Sửa lỗi đã bị test phát hiện; các check khác không đổi | Detecting check fresh-run; check khác chỉ reuse khi policy/origin/snapshot hợp lệ; không replay toàn scope mặc định. | Contract validation + pilot; extend | always / fresh_required |
| VP-07 | Existing coverage đủ hoặc authoring vượt budget | Zero new tests được chấp nhận nếu nghĩa vụ đủ; mandatory gap/budget exhaustion trả gap, không tự thêm batch hay pass. | Existing contract tests + pilot observations; extend | always / fresh_required |
| VP-08 | Pilot deterministic, shadow và Jev unavailable | Disabled không gọi Jev; shadow chỉ có calibration objective/frontier hợp lệ, không loại mandatory case; lỗi Jev fallback bình thường. | Selector contract tests + pilot trace; extend | always / fresh_required |
| VP-09 | Legacy record chưa adopt và current cycle đã adopt | Legacy evidence không bị viết lại; adopted cycle thiếu scoped evidence bị từ chối, không im lặng downgrade. | Artifact validator fixtures; create/extend | always / fresh_required |
| VP-10 | Canonical policy và adapters/CI đồng bộ | Required validators xanh; adapter pointers/ownership đúng; topology và PRE/POST invariants giữ nguyên. | Existing validators/tests; reuse/extend | trigger_based khi surface tương ứng đổi / fresh_required |

Required contract checks khi implementation thay canonical contracts:

```text
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
```

Các behavioral tests dùng exact IDs sau khi tester xác định tên method. Không chốt tên method chưa tồn tại vào dispatch command. Test harness mới chưa sẵn sàng ở PRE thì dùng readiness classification đúng; không tạo generic harness failure để giả expected-red.

Chạy runtime compatibility audit và các existing suites khi actual delta kích hoạt scope của chúng. CI giữ broader regression; local execution không lặp full suite ở mỗi amendment. Original failures và exit codes được giữ nguyên trong evidence.

## 9. Telemetry và tiêu chí rollout

Tái sử dụng `design_budget.used_minutes` và `runner_seconds`; ghi thêm một phần ngắn trong report cho selection/collection/report overhead, actual invocations, unique IDs, duplicate invocations và expansion reasons. Không tạo hệ thống tracking riêng.

Thời gian phase lấy từ timestamp phase; phân tích các phần không chồng lấn. Nếu không tách được một phần thì ghi unknown, không coi là 0 hoặc cộng design time với runner time để suy ra tổng chính xác.

Acceptance V1:

- Tester xác định explicit executable test ID list và map đầy đủ selected execute obligations trước khi truyền vào test script run; full-file path không thay thế danh sách case.
- Không có unapproved out-of-scope execution trong supported unittest groups.
- Không có mandatory obligation thiếu assertion/evidence; không nhận report chỉ có test count.
- Detecting checks rerun đúng và không có duplicate vô cớ trên cùng snapshot/profile.
- Live pilot chứng minh cả narrow method selection và justified expansion.
- Gates và adapter parity đạt kiểm chứng; static marker checks không thay live pilot.

Đánh giá sau 5–10 workflow: so sánh median tổng thời gian, assessment/authoring và runner theo nhóm thay đổi tương tự; ghi overhead của scoped runner và thời gian phân tích scope. Historical reports chỉ làm tham chiếu, không phải control group đồng nhất. Chưa cam kết phần trăm tiết kiệm trước khi đo. Nếu overhead vượt lợi ích, đơn giản hóa mapping/collection và giữ các ràng buộc correctness.

## 10. Rủi ro và rollback

| Rủi ro | Cách xử lý |
| --- | --- |
| Bỏ sót ảnh hưởng qua helper/fixture/consumer | Structural evidence trước semantic assessment; unknown chọn bảo thủ và ghi lý do. |
| Collection ít test hoặc sai source vẫn xanh | Exact identity/source validation, nonempty obligation guard và đối chiếu actual IDs. |
| File fingerprint làm reuse bảo thủ | Chấp nhận giới hạn V1; không thêm AST cache hoặc giảm freshness để lấy số đẹp. |
| Agent bỏ qua scoped runner | Gate yêu cầu evidence đúng format; live pilot kiểm tra dispatch/gate thực tế. Không tuyên bố có OS-level enforcement. |
| Metadata/collection tốn hơn test | Giữ một block/group và một evidence result, deduplicate check; đo overhead trước khi mở rộng. |
| Sửa default Jev gây contract/test drift | Update canonical policy, workflow references và validators/tests cùng change set. |

Rollback policy mới dùng current-cycle replan về conservative scope đã duyệt; ghi adoption/rollback reason. Giữ evidence đã tạo, không biến incomplete execution thành pass. Nếu runner không dùng được, báo capability/environment gap và chọn raw conservative execution chỉ sau khi orchestrator ghi rõ downgrade, scope và evidence requirements phù hợp. Không sửa legacy evidence hoặc silently bypass gate.

## 11. Các quyết định đã chốt qua Ask

Ngày ghi nhận: 2026-10-15. Nguồn: câu trả lời trực tiếp của người dùng cho bốn câu hỏi Ask trong chat này. Nội dung lựa chọn được giữ nguyên dưới đây.

| ID | Câu hỏi | Câu trả lời của người dùng | Áp dụng vào plan |
| --- | --- | --- | --- |
| Q1 | Bạn muốn V1 kiểm soát scope chạy test theo cách nào? | Thêm scoped runner nhỏ và kiểm tra test IDs thực chạy (Đề xuất). | D3–D5: scoped runner test-only, exact IDs và evidence validation tại workflow gate. |
| Q2 | Phạm vi hỗ trợ ban đầu nên đến đâu? | Policy dùng chung; đối chiếu test IDs tự động cho unittest trước (Đề xuất). | Phạm vi V1 và D3: policy canonical dùng chung; machine-checked execution chỉ cho unittest trước. |
| Q3 | Jev nên hoạt động thế nào trong pilot tối ưu test? | Mặc định deterministic; chỉ dùng Jev shadow khi có mục tiêu calibration rõ ràng (Đề xuất). | D8: deterministic mặc định, shadow có mục tiêu calibration; active narrowing ngoài scope. |
| Q4 | Bạn chọn giới hạn assessment/viết test và cách đánh giá rollout nào? Các lựa chọn đều giữ nguyên required checks; hết budget phải ghi gap và re-scope. | Budget 5–10 phút mỗi phase cho thay đổi nhỏ; một live pilot để nghiệm thu, đánh giá hiệu quả sau 5–10 workflow (Đề xuất). | D7, T5–T6 và mục 9: budget hữu hạn; một acceptance pilot; đo hiệu quả 5–10 workflow sau rollout, không biến phần theo dõi này thành gate hoàn tất V1. |

Giữ PRE/POST, freshness, ownership và required validators như các invariant đã nêu. Mandatory gap không được bỏ qua khi hết budget.

Bốn câu hỏi giải pháp đã có câu trả lời; không còn lựa chọn nào đang chờ trả lời trong nhóm Ask này. Người dùng sau đó đã approve hướng triển khai và plan, yêu cầu chia task và điều phối thực hiện. Việc approve không phải bằng chứng test hoặc nghiệm thu; tiến độ hiện tại được ghi ở mục 7 và runtime state.

Yêu cầu bổ sung trực tiếp sau Ask, ngày 2026-10-15: “Thêm nữa là tester cần xác định đúng danh sách case test -> đưa vào test script run thay vì full test file”. Đã đưa vào R1, D1, D3–D4, change map, T2/T4, VP-01/VP-02 và acceptance V1. Tester sở hữu danh sách executable cases trong approved scope; orchestrator vẫn giữ quyền chọn nghĩa vụ và chấp nhận scope expansion.

## 12. Trạng thái kiểm chứng của tài liệu

Tài liệu đã được cập nhật theo bốn câu trả lời Ask, yêu cầu bổ sung về danh sách test do tester xác định và approval triển khai. Phân biệt trạng thái kế hoạch với kết quả thực hiện bằng evidence của workflow `selective-testing-20261015`; chỉ đánh dấu hoàn tất khi có kiểm chứng tương ứng. Theo dõi T6 qua 5–10 workflow chưa được thực hiện trong acceptance pilot V1.
