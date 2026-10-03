# Patch 1 — Tái sử dụng bằng chứng compile/test

Trạng thái: patch 1 hoàn tất ngày 2026-10-03; testing và review đã pass.
Approval: “Oke điều phối thực thi patch 1”. Main model tiếp tục sở hữu thinking/planning theo yêu cầu của người dùng.
Người lập: main model. Phạm vi: các workflow dùng chung trong self_agents.

## Mục tiêu và giới hạn

Một verification plan hoặc cycle mới không tự động yêu cầu chạy lại compile/test. Mỗi nghĩa vụ được chọn phải có kết quả thành công còn hiệu lực: chạy mới hoặc tái sử dụng có căn cứ.

Patch đầu tiên sửa contract hướng dẫn agent và kiểm tra tính nhất quán của contract. Giữ nguyên state, event, approval, quyền sở hữu production/test và đường đi IMPLEMENTATION/REMEDIATION → TESTING → REVIEW. Tester vẫn xác nhận bằng chứng trong TESTING, kể cả khi không có lệnh cần chạy.

Không xây cache engine, dependency analyzer, bộ thực thi workflow, cache giữa các workflow, hoặc nhánh bỏ tester. Không đổi model/permission. Không thay chiến lược sinh test trong patch này.

## Hiện trạng đã kiểm tra

- ORCHESTRATOR đã chọn test theo delta và consumer; thiếu quyết định execute/reuse cho từng nghĩa vụ.
- Planner định nghĩa always là phải chứng minh lại mỗi cycle; tester yêu cầu selected case được thực thi thành công; implementer yêu cầu chạy compile/static trước handoff. Các câu này cần đổi đồng bộ.
- Bốn workflow và state model lặp lại yêu cầu compile/test trước review; phải giữ gate nhưng cập nhật ý nghĩa bằng chứng hợp lệ.
- Runtime schema hiện coi artifacts là object, chưa xác thực nội dung bằng chứng. Smoke harness nhận guard_satisfied từ caller, không tự đánh giá tính hợp lệ của compile/test evidence.
- Có thay đổi sẵn tại .omp/config.yml; ngoài phạm vi patch.

## Quyết định thiết kế

### 1. Chọn nghĩa vụ trước, quyết định chạy sau

Giữ selected_cases/excluded_cases và impact selection. Thêm quyết định execute hoặc reuse cho mỗi selected case. always vẫn bắt buộc được chọn, nhưng không đồng nghĩa fresh execution.

Thêm freshness_policy: reuse_if_valid | fresh_required cho verification case. Thiếu trường này được hiểu bảo thủ là fresh_required để không âm thầm nới plan cũ. Plan mới phải khai báo rõ; chỉ áp dụng reuse trong scope đã được chấp thuận.

Compile đánh giá độc lập với behavioral test. Implementer sở hữu compile_validation; orchestrator chọn execution/reuse của test; tester kiểm tra lại quyết định và trả report. Nếu bằng chứng reuse thiếu hoặc không hợp lệ, chuyển sang execute trong scope hiện có; không thể chạy thì blocked.

### 2. Điều kiện reuse

Chỉ reuse kết quả thực thi thành công có nguồn gốc truy xuất được trong cùng workflow instance. Lần đầu hoặc kết quả cũ thiếu metadata cần thiết phải chạy mới. Bản ghi reuse luôn trỏ về lần thực thi gốc; không đổi thời điểm thực thi gốc hoặc tạo chuỗi tham chiếu vòng.

Mỗi bằng chứng ghi command/check identity, scope, kỳ vọng đã chứng minh, kết quả/exit code/log reference, snapshot đầu vào liên quan và environment/toolchain/profile phù hợp. Snapshot phải bao gồm dirty tracked files, untracked inputs liên quan, thêm/xóa/đổi tên; HEAD đơn lẻ không đủ. Lưu fingerprint/tham chiếu an toàn, không lưu giá trị secret.

Mỗi quyết định reuse ghi delta từ snapshot gốc đến hiện tại, lý do không ảnh hưởng, nguồn bằng chứng và mapping nghĩa vụ hiện tại. Đổi case ID hoặc diễn đạt không tự vô hiệu hóa bằng chứng; đổi kỳ vọng phải đánh giá lại coverage, không suy ra tương đương từ ID.

Ưu tiên thông tin build/dependency có sẵn. Chỉ thu hẹp phạm vi khi có căn cứ; không biết dependency/đầu vào thì chạy lại phạm vi bảo thủ. Trước khi chấp nhận gate, xác nhận snapshot liên quan chưa thay đổi trong lúc kiểm chứng; nếu có, đánh giá lại phần bị ảnh hưởng.

Không reuse khi đầu vào liên quan thay đổi, bằng chứng thiếu/không truy xuất được, kết quả fail/blocked/unknown/flaky, finding làm mất độ tin cậy của assertion, hoặc yêu cầu fresh_required. Lỗi vừa được sửa phải được chạy lại tại check phát hiện lỗi; không lấy pass cũ trước lần fail để kết luận đã sửa.

Test phụ thuộc dịch vụ ngoài/môi trường mutable mặc định fresh_required trong patch 1. Chỉ cho reuse nếu plan cho phép và danh tính phiên bản/trạng thái môi trường cần thiết xác minh được. Compile reuse không tự chứng minh startup, packaging hoặc runtime behavior.

### 3. Mở rộng artifact hiện có

- test_execution_plan: bổ sung per-case decision, reason, evidence_ref và validity assessment; giữ selection metadata.
- compile_validation: giữ result passed/failed/blocked; thêm mode executed/reused và bằng chứng nguồn/phạm vi hiệu lực.
- test_report.case_results: giữ result; thêm evidence_mode executed/reused và origin reference/validity rationale.
- execution counters chỉ đếm test thực sự chạy; thêm reused_cases và satisfied_cases riêng. Ví dụ 2 execute + 3 reuse: executed=2, reused=3, satisfied=5.
- commands của cycle chỉ chứa lệnh thực sự chạy; lệnh gốc nằm trong origin evidence, không trình bày như vừa chạy.
- Không ghi đè bằng chứng cũ khiến evidence_ref mất đích. Giữ bản ghi gốc theo cycle trong artifact/report hiện có; không tạo database riêng.

Gate thành công: mọi selected required case và conditional case đã kích hoạt đều có bằng chứng passed còn hiệu lực; compile gate tương tự. Reuse không phải skipped. Selected obligation thiếu bằng chứng không được chuyển sang review/completion.

## Change map

| File/nhóm | Thay đổi |
| --- | --- |
| .agents/orchestration/ORCHESTRATOR.md | Contract execute/reuse, invalidation, freshness, handoff và completion semantics |
| .agents/agent_instructions/planner.md | always/freshness_policy và expected evidence trong cả hai template plan |
| .agents/agent_instructions/implementer.md | Compile assessment và report executed/reused; giữ quyền production |
| .agents/agent_instructions/tester.md | Xác nhận reuse, fallback execute, report/counts, tiêu chí passed |
| .agents/orchestration/wf_{feature_development,bug_resolving,code_review,quick_update}/WORKFLOW.md và state-model.md | Đồng bộ mô tả state/guard/handoff; giữ topology, event và artifact keys hiện có |
| .codex/AGENTS.md và .claude/CLAUDE.md | Đồng bộ catalog tóm tắt compile/testing với contract mới |
| .agents/scripts/validate_workflow_contracts.py | Kiểm tra contract reuse/freshness và guard semantics được khai báo nhất quán; không giả lập đánh giá dependency |
| .agents/tests/test_contract_validators.py | Một nhóm regression nhỏ với fixture hợp lệ và contract thiếu yêu cầu an toàn phải bị từ chối |

Kiểm tra adapter Claude/Codex/OMP và reviewer instructions để phát hiện mâu thuẫn; chỉ sửa câu tóm tắt trực tiếp mâu thuẫn nếu có, không đổi metadata hay runtime boundaries. Không sửa backup state-model.yaml.bak. Không đổi runtime schema version/JSON schema vì không thêm field top-level bắt buộc; không sửa smoke harness để giả làm evidence engine.

## Verification plan

| ID | Tình huống | Kết quả bắt buộc | Cách kiểm tra patch 1 |
| --- | --- | --- | --- |
| VP-01 | Contract đầy đủ; topology không đổi | Validator pass, lifecycle hiện có pass | Contract tests và lifecycle smoke hiện có |
| VP-02 | Fixture bỏ freshness/origin/invalidation requirement | Validator reject với lỗi đúng nguyên nhân | Regression trong test_contract_validators.py |
| VP-03 | Chỉ đổi wording plan; evidence đầy đủ, reuse được phép | Reuse; không khai báo có command mới | Walkthrough contract/report mẫu |
| VP-04 | Source/test/config/dependency hoặc dirty/untracked input liên quan đổi | Execute check bị ảnh hưởng; không reuse dựa trên HEAD | Walkthrough các lớp invalidation |
| VP-05 | Evidence cũ thiếu metadata, fresh_required, fail/flaky, môi trường không xác minh được | Execute; blocked nếu không chạy được | Walkthrough decision rules |
| VP-06 | 2 case chạy mới + 3 case reuse hợp lệ | executed=2, reused=3, satisfied=5; gate pass | Walkthrough report và kiểm tra contract |
| VP-07 | Một selected required case thiếu evidence | Không pass hoặc chuyển review/completed | Walkthrough gate; lifecycle kiểm tra routing, không chứng minh evidence validity |
| VP-08 | Có fail rồi remediation | Check lỗi phải chạy lại, không dùng pass cũ | Walkthrough failure precedence |
| VP-09 | Resume plan cũ thiếu freshness metadata | Fresh execution mặc định; không vỡ cấu trúc runtime | Schema/compatibility tests hiện có và walkthrough |

Chạy một lần sau khi patch ổn định: agent/workflow validators; test_contract_validators.py; test_runtime_state_schema.py; test_workflow_lifecycle_smoke.py; test_runtime_compatibility_audit.py. Dùng lệnh Python theo CI hiện có. Nếu sửa tiếp, chỉ chạy lại check bị ảnh hưởng; không chạy full suite sau mỗi file. Không chạy boundary hook suites nếu runtime adapters/boundaries không đổi.

Giới hạn bằng chứng: validator xác minh contract tĩnh; smoke xác minh lifecycle/schema. Chúng không chứng minh agent thật luôn chọn reuse đúng hoặc xác minh được toàn bộ dependency. Trước khi khẳng định hiệu quả thực tế, cần một pilot workflow có ít nhất một reuse hợp lệ và một invalidation bắt buộc rerun; ghi số lệnh/thời gian thực tế, không cam kết tỷ lệ tiết kiệm trước đo.

## Thứ tự triển khai và definition of done

1. Sau approval: cập nhật contract chung và role instructions.
2. Đồng bộ bốn workflow/state model và catalog; bổ sung validator regression nhỏ.
3. Chạy checks nêu trên, review diff và kiểm tra các tình huống VP.
4. Báo cáo patch, giới hạn static verification và hướng pilot; chưa tuyên bố đã giảm thời gian runtime nếu chưa đo.

Hoàn tất khi contract không còn bắt buộc fresh execution vô điều kiện, bằng chứng reuse có nguồn gốc và invalidation rõ ràng, thiếu evidence vẫn chặn gate, workflow topology/quyền/approval được giữ nguyên và checks liên quan pass. Người dùng review kế hoạch này trước patch; tài liệu này không phải approval triển khai.

## Kết quả triển khai

- 16 file production/documentation/test được cập nhật trong change map; không đổi workflow topology hoặc runtime schema version.
- Python compile/static check và diff check pass. Hai standalone validators pass.
- 64/64 test pass: contract 25, runtime schema 11, lifecycle smoke 17, compatibility audit 11. VP-01 đến VP-09 được đối chiếu; các walkthrough chỉ xác minh contract tĩnh.
- Bổ sung rõ nghĩa các bộ đếm report theo VP-06. Đây là thay đổi prose sau suite runs; tester đọc lại walkthrough mà không chạy lại toàn bộ suite.
- Reviewer gpt-6.1-sol/medium trả về không có actionable finding; không chạy lại suite trong review.
- Bằng chứng chi tiết: `.agents/orchestration/runtime/verification-evidence-reuse-patch1-test-report.md` và `verification-evidence-reuse-patch1-review-report.md`.
- Compatibility audit mất 320.485 giây trong lượt test này; chưa điều tra hoặc sửa hiệu năng audit vì nằm ngoài scope patch 1. Không khẳng định tỷ lệ tiết kiệm runtime; pilot valid reuse + invalidation vẫn là bước đo lường tiếp theo.
- Giữ nguyên các thay đổi cấu hình ngoài phạm vi. Người dùng yêu cầu commit patch 1 ngày 2026-10-03; không yêu cầu push.
