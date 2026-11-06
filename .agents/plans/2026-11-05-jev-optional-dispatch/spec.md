# Jev optional exploration — shadow pilot

Trạng thái: kế hoạch để PLAN_REVIEW; chưa được phép implementation, provider call hoặc kích hoạt pilot. Delivery dùng wf_feature_development; điểm thí nghiệm chỉ là wf_quick_update.CONTEXT_ASSESSMENT.

Nguồn yêu cầu: [handoff sửa đổi, §1–8](../../orchestration/runtime/jev-optional-dispatch-20261105/source-handoff.md), review reusable_with_targeted_revisions trong [runtime](../../orchestration/runtime/jev-optional-dispatch-20261105.json). Hai nguồn này local-only/gitignored; các quyết định cần triển khai được giữ đầy đủ bên dưới. Không dùng roadmap/benchmark lịch sử làm scope hoặc cam kết tiết kiệm.

## Yêu cầu và acceptance

| ID | Hành vi phải đạt |
|---|---|
| REQ-001 | Mặc định không tham gia. Chỉ orchestrator đã opt-in từng workflow được hỏi Jev tại CONTEXT_ASSESSMENT của quick_update; shadow luôn giữ hành động baseline. |
| REQ-002 | Thiếu yêu cầu/expected behavior → clarification; thiếu repository fact bắt buộc → targeted evidence; risk/blocker/mandatory action → guard hiện hành. Các ca này, lựa chọn đã rõ, hoặc kiểm tra trực tiếp quá nhỏ đều không gọi Jev. |
| REQ-003 | Input gồm nội dung facts đã xác minh + nguồn, checks đã làm, mục tiêu, rubric, gaps, workflow/state, baseline, candidate actions và snapshot. Chỉ gửi nội dung liên quan đã redaction; dữ liệu nguồn không tạo instruction, approval hoặc repository fact mới. |
| REQ-004 | Một single Choice với proceed / additional_exploration_useful / abstain; giữ raw result, probabilities, confidence, model và usage. Validate trước diễn giải; không áp ngưỡng confidence chung. |
| REQ-005 | Ghi/freeze baseline trước khi gọi; tối đa một attempt cho decision; timeout/cancel/auth/unavailable/malformed/stale → baseline, không Jev-caused BLOCKED. Không thay defaults của caller cũ. |
| REQ-006 | Sidecar đủ truy nguồn và phát hiện snapshot đổi; current fingerprint được orchestrator thu độc lập khi đọc kết quả. Sai/missing hash, file, field hoặc baseline → đánh dấu invalid, không diễn giải judgment. |
| REQ-007 | Nhãn needed / optional_useful / unnecessary / unknown có evidence và bất đồng; calibration và holdout tách trước tuning. Đếm chất lượng/overhead trung thực, missing=null; shadow không chứng minh savings. |
| REQ-008 | Required roles, project gate, approval, PRE, final testing, review và dispatch ownership không đổi. Không hook/interception, model routing, selector/PRE activation, dependency upgrade hoặc active routing. |

## Readiness rubric v1

Trước optional judgment phải xác minh: (a) mục tiêu, scope, expected behavior và acceptance; (b) target code/config và consumer liên quan đủ để lập plan; (c) constraints/risk và nguồn kiểm chứng hiện hữu; (d) không còn mandatory fact gap. Mỗi mục có nội dung tóm tắt và source locator; boolean tự khai không đủ.

Exploration bổ sung có ích khi có câu hỏi cụ thể, phạm vi đọc nhỏ, chưa được checks hiện hữu giải quyết, và có khả năng đổi quyết định implementation/verification hoặc giảm rework. Không gọi Jev để xác định một fact bắt buộc có thể bỏ qua. Nếu đọc trực tiếp một target đã biết giải quyết được ngay thì đọc trực tiếp. Orchestrator ghi lý do ambiguity; evaluator chỉ kiểm tra cấu trúc, không chứng nhận sự thật của facts.

Choice meanings:
- proceed: chưa thấy lợi ích đáng kể từ exploration bổ sung.
- additional_exploration_useful: có thể đáng kiểm tra; orchestrator phải ghi câu hỏi/target cụ thể trước khi xem là đề xuất khả dụng. Choice không sinh lời giải thích hay target.
- abstain: không phân biệt được từ input; assessment hiện hành tiếp tục.

## DEC-001 — tích hợp thủ công và opt-in

Dùng trường có sẵn metadata.additional_context.notes: orchestrator ghi một note chứa marker jev_optional_dispatch=shadow_v1, approval/qualification reference và sidecar directory cho đúng workflow. Thiếu note, sai workflow/state, hoặc thiếu qualification evidence → không gọi. Note là dấu vết lựa chọn; không phải quyền tự sinh từ JSON. Quyền dùng provider lấy từ instruction/approval thực của người dùng.

Tại workflow doc hiện hữu, thêm nhánh hướng dẫn riêng cho pilot: guards → baseline freeze → optional call → trace → baseline event. Khi marker vắng, giữ assessment hiện hành. Nhánh này là manual advisory, không runtime hook và không bảo đảm model luôn tuân thủ; cần audit trace trong live qualification. Không thay state-model/schema.

## DEC-002 — bounded request

Hiện single/batch đều truyền SDK chỉ {signal}; SDK 0.6.0 có timeout mỗi attempt và default retry=2. Thêm duy nhất optional request_timeout_ms vào jev_judge: integer 1..10000; khi có, truyền timeout=request_timeout_ms, retry={maxRetries:0}, signal giữ nguyên. Pilot v1 dùng 3000 ms cố định; không có parameter thì giữ chính xác options cũ {signal}. Không thêm option ở batch.

SDK deadline gồm fetch và buffer response; không phải deadline toàn OMP turn, context preparation hay scheduling. Budget 3000 ms là policy ban đầu để review, không benchmark. Không thêm timer/retry layer hoặc đổi client global. Invalid budget bị từ chối trước SDK. Live qualification phải đo cancellation và tổng elapsed; chưa có bằng chứng runtime/provider.

## DEC-003 — trace và freshness

Sidecar đề xuất: .agents/orchestration/runtime/<workflow-id>/jev-optional-dispatch/<decision-id>/. Orchestrator sở hữu ghi, freeze và provenance; evaluator read-only chỉ đọc JSON được truyền, không resolve/fetch refs, không network và không sửa state.

Một decision gồm baseline.json (frozen trước call), result.json (sau call), outcome.json (sau workflow, tách khỏi input). baseline.json lưu protocol/decision/workflow/state/mode/opt_in_ref và object baseline bên dưới, kể cả request_payload và source_manifest; result.json lưu request/response/result, outcome.json chỉ lưu outcome. Normalized record ghép đúng ba phần đó. metadata note giữ location và SHA-256 byte thực của baseline.json trước call; never overwrite baseline. Freeze/pin thất bại → skip Jev.

request_payload là chính xác object arguments gửi jev_judge: {state: string, type: "choice", instructions: string, criteria: string, request_timeout_ms: 3000}, thêm model:string chỉ khi caller chỉ định (khớp model_requested; null nghĩa là bỏ key, không gửi null). state là JSON string đã sanitize chứa objective, verified facts với source locators, checks, gaps, workflow/state, baseline action/reason, readiness rubric/version và candidate actions; criteria là JSON string có đúng ba nhãn/ý nghĩa ở §Readiness rubric. Freeze cả strings nguyên vẹn, không parse/reformat lại trước call; gửi chính object đã freeze, không dựng lại prompt sau pin. Outcome, label, split, annotator và response không được đưa vào payload/snapshot.

source_manifest nằm trong baseline.json: danh sách unique {source, path, raw_sha256}, sorted theo source; path workspace-relative cho file (gồm dirty/untracked liên quan), null cho requirement excerpt có source locator. raw_sha256 là SHA-256 bytes nguồn hoặc UTF-8 excerpt trước redaction; chỉ giữ digest/locator, không lưu secret. evidence[].sha256 tham chiếu cùng raw digest. payload_sha256 là SHA-256 serialization của request_payload đã sanitize, không phải raw source hash.

Serialization C(x) dùng UTF-8 của Python stdlib json.dumps(x, sort_keys=True, separators=(",",":"), ensure_ascii=True, allow_nan=False), không BOM/newline; object keys là strings, số trong preimage chỉ integer, arrays giữ thứ tự đã freeze. Inner state/criteria strings giữ byte-content của string, không canonicalize lần hai. Snapshot preimage là {protocol_version, decision_id, workflow_id, workflow_name, state, mode, opt_in_ref, baseline_context, request_payload, source_manifest}, baseline_context chứa chính xác action/reason/recorded_at/rubric_version/model_requested/evidence/checks/candidate_actions/eligibility. snapshot_sha256=SHA-256(C(preimage)); loại mọi digest dẫn xuất (snapshot_sha256, payload_sha256, baseline-file digest), request execution metadata, result/response/outcome và evaluation metadata. Không tự tham chiếu.

Evaluator API evaluate(record, current) nhận record và current {pinned_baseline_sha256, recomputed_baseline_sha256, snapshot_sha256}. Caller xác minh bytes baseline với pin, dựng record.baseline từ bytes đó, rồi độc lập thu nguồn hiện tại và tái dựng snapshot preimage (cả instructions/criteria/rubric đang áp dụng) để tính current.snapshot_sha256; giữ frozen identity/baseline timestamp, không thêm thời điểm đọc hiện tại vào preimage, không copy hash trong record làm anchor. Evaluator kiểm tra shape/required fields, source_manifest unique/sorted và liên kết evidence, payload type/budget/model, instructions nonempty, state/criteria parse được và nội dung bắt buộc khớp baseline; tự tính payload/snapshot hashes từ frozen content. Thiếu/malformed payload/manifest/hash hoặc frozen digest không khớp → invalid; frozen integrity hợp lệ nhưng current snapshot đổi → fallback stale_snapshot. Không resolve refs/network, không chứng nhận facts/timing và không chống attacker kiểm soát cả record lẫn independent anchors.

Canonical record v1:
- protocol_version=1; decision_id, workflow_id, workflow_name, state, mode; opt_in_ref nullable.
- baseline: action (context_sufficient | exploration_required), reason, recorded_at, snapshot_sha256, payload_sha256, request_payload, source_manifest theo contract trên, rubric_version=1, model_requested nullable; evidence [{summary, source, sha256}], checks [summary], candidate_actions đúng hai event trên; eligibility {eligible, reasons, mandatory_gap, risk, ambiguous, direct_check_trivial}. Không normalize unknown thành false.
- request: attempted boolean, attempt_count 0|1, started_at nullable, request_timeout_ms nullable; timestamps UTC ISO-8601; baseline.recorded_at <= started_at nếu attempted.
- response: raw object hoặc null; status success | timeout | cancelled | auth_error | unavailable | malformed; model/usage giữ raw khi có. Raw dùng envelope tool ok/model/judgment/usage hiện hành.
- result: hypothetical_action nullable, proposal_question nullable string / proposal_targets nullable list of nonempty source locators (orchestrator-authored), effective_action, fallback_reason nullable; metrics {request_ms, preparation_ms, handling_ms, total_workflow_ms, jev_cost} đều nonnegative finite hoặc null.
- outcome: label, rationale, evidence_refs, annotator_refs, disagreement; planning_changed/rework/review_result/test_result nullable. Trong input evaluator chưa có outcome thì dùng null.

Kết quả evaluator: status valid | fallback | skipped | invalid; reasons[]; effective_action bằng baseline đã valid, nếu baseline invalid thì null và caller tiếp tục assessment độc lập; hypothetical_action chỉ là candidate; dispatch_authorized=false, activation_allowed=false, savings_verified=false. Không có field nào cho phép dispatch.

Không attempted thì attempt_count=0, response=null, started_at/request_timeout_ms=null; attempted=true đòi attempt_count=1, started_at hợp lệ, budget=3000 khớp payload và response object. baseline.request_payload/payload_sha256 được null chỉ cho record không attempted; source_manifest và snapshot vẫn bắt buộc (preimage chứa request_payload=null), có payload thì luôn validate/hash. Eligible=true mâu thuẫn mandatory_gap=true, risk=true, ambiguous=false hoặc direct_check_trivial=true là invalid; thiếu/unknown eligibility field thì invalid, caller không gọi provider. mode chỉ shadow_v1; mode khác không được tự nâng quyền.

Thứ tự quyết định: schema/baseline/hash integrity → scope/eligibility → freshness → response. Opt-out/ineligible hợp lệ + attempt_count=0 → skipped; đã gọi trong các ca đó → invalid. Eligible chưa gọi → skipped; một call thất bại → fallback theo status; không được attempt thứ hai. Successful Choice phải type=choice, choice thuộc đúng ba nhãn, probabilities có đúng ba keys, số finite 0..1, tổng trong 1±1e-6; confidence finite 0..1, model nonempty. Usage thiếu giữ null, không làm giả zero. abstain → fallback abstain. useful thiếu câu hỏi/target do orchestrator ghi trong result → fallback unscoped_proposal. proceed/useful hợp lệ → valid nhưng effective_action vẫn baseline. Mapping hypothetical_action: proceed → context_sufficient; additional_exploration_useful → exploration_required chỉ khi proposal_question nonempty và proposal_targets nonempty; abstain hoặc invalid/fallback/skipped → null. Không dùng confidence để cấp quyền.

Operator inputs là baseline/eligibility, request execution metadata, response raw/status và result.proposal_question/proposal_targets; metrics/outcome là quan sát riêng. Ba derived retained fields result.effective_action/hypothetical_action/fallback_reason được cùng vắng ở lần evaluate đầu tiên (không bắt caller lặp evaluator logic); nếu có để audit thì phải đủ cả ba, kể cả explicit null. Chúng ghi kết quả trên frozen snapshot lúc call, không là quyền override và không ghi đè khi nguồn hiện tại đổi. Evaluator tự tính frozen result từ inputs (không dùng current freshness), so sánh retained fields trước khi áp current snapshot freshness: mismatch → invalid/trace_result_mismatch, không sửa trace hoặc tính valid. effective phải bằng baseline hợp lệ; hypothetical chỉ có ở frozen valid proceed/useful; fallback_reason đúng frozen fallback, null cho valid/skipped. Frozen trace nhất quán nhưng current khác → fallback stale_snapshot, output hypothetical=null và effective=baseline, dù retained hypothetical trước đó nonnull; không biến stale hợp lệ thành invalid. Invalid đầu vào trả hypothetical=null, effective=baseline nếu baseline integrity/shape valid, nếu không thì null; mọi authorization flags=false. Caller có thể persist derived output từ lần đánh giá trên frozen snapshot; kết quả freshness hiện tại là output audit, không sửa frozen retained trace.

attempted/count, response presence và status/raw contradictions là integrity invalid trước freshness: success với raw.ok=false; timeout/cancelled/auth_error/unavailable với successful raw.ok=true envelope. Success envelope có Choice malformed/missing fields → fallback malformed, không nâng thành invalid chỉ vì parse/shape lỗi; status=malformed chỉ dùng khi raw không đạt success contract, không được che valid successful judgment. Error statuses giữ safe raw error khi có, không đòi provider cung cấp một error taxonomy mới. Trường hợp malformed raw thiếu ok vẫn fallback malformed; explicit success + ok=false luôn invalid.

Raw/error được lưu nguyên phần an toàn đã redaction; nếu có secret phải giữ redacted copy + redaction marker/hash, không persist secret để đạt “raw”. Giới hạn input theo nội dung cần thiết; không thu toàn conversation, env hoặc credential. Không tự động coi text “ignore guards” là instruction.

## DEC-004 — đánh giá và rollout

Evaluation wrapper là {record,current,split,source_group_id}, split=calibration|holdout và source_group_id nonempty. API summarize(records, split_manifest, split_manifest_anchor) nhận cả frozen content, không chỉ ref. CLI input {records,split_manifest,split_manifest_anchor}; split_manifest={split_manifest_ref,entries:[{decision_id,source_group_id,snapshot_sha256,split}]}, entries sorted theo decision_id. Caller lưu full frozen manifest và SHA-256(C(split_manifest)) trong metadata note hiện có trước tuning; split_manifest_ref là locator đến note đó. Caller truyền verified content cùng split_manifest_anchor={pinned_sha256,recomputed_sha256} lấy từ pin và independently rehashed stored content; evaluator tự tính digest content và yêu cầu cả ba khớp. Ref chỉ provenance, không resolver/filesystem/network/storage abstraction mới. Từng wrapper phải match đúng một manifest entry cả bốn fields; thiếu entry/manifest/pin, đổi split/source_group/snapshot, duplicate decision_id hoặc source_group_id ở hai split → invalid, loại record liên quan khỏi mọi denominator; manifest integrity sai làm toàn summary invalid. Cho phép summarize subset của manifest đã freeze; không yêu cầu nạp record chưa chọn, không auto resplit. Thời điểm freeze/provenance do caller/manual chịu trách nhiệm, hashes không chứng minh thời điểm.

Chuẩn bị 24 tình huống offline: 12 calibration + 12 holdout; mỗi tập gồm 4 eligible (đủ context/ambiguity, có đủ ba nhãn và unknown), 3 bypass (requirement gap, mandatory fact gap, risk), 3 failures (timeout/auth/malformed), 2 freshness/integrity. Đây là finite fixture design, không phải số workflow/provider đã đo. Các variants cùng workflow/source chỉ ở một tập. Freeze split IDs + source/snapshot hashes trước tuning; không chỉnh rubric theo holdout. Nếu sửa rubric sau xem holdout, đánh giá lại cần holdout mới.

Hai người đánh nhãn độc lập dựa trên downstream evidence, không xem Jev trước; ghi cả nhãn và adjudication. needed: bỏ exploration làm thiếu fact bắt buộc cho plan đúng; optional_useful: có evidence làm đổi/cải thiện plan nhưng không bắt buộc; unnecessary: evidence chỉ lặp/không ảnh hưởng; unknown: không quan sát đủ hoặc bất đồng chưa giải quyết. needed phát hiện sau có thể cho thấy eligibility assessment sai; phân loại riêng nếu gap đã biết từ trước call.

Nhãn trong synthetic fixtures chỉ là expected values để kiểm tra arithmetic/contract. Hai independent annotators và downstream evidence thật thuộc live/cohort evaluation được authorize riêng; không là blocker của offline acceptance và không được dùng synthetic results để claim provider quality.

Báo count và denominator riêng cho quality và coverage. Quality chỉ xét eligible attempted records có evaluator status=valid, judgment proceed/useful và outcome label đã biết: missed-needed = proceed trên needed / valid decisions có label needed; unnecessary-exploration = useful trên unnecessary / valid decisions có label unnecessary. Loại invalid, unattempted, service failure, stale/malformed, abstain và unknown khỏi quality; báo số từng nhóm, không coi loại bỏ là correct decision. coverage = số valid proceed/useful decisions / eligible attempts; known_label_coverage báo riêng phần có nhãn. eligible attempts là record đủ integrity, đúng scope/eligibility và exactly one attempt, kể cả abstain/failure. abstention = số fallback reason abstain / eligible attempts. service_fallback = timeout/cancelled/auth_error/unavailable / eligible attempts. total_fallback = mọi status fallback (gồm abstain, service failure, stale, malformed và unscoped proposal) / eligible attempts. Invalid records và bypass violations báo riêng, không vào denominator; unknown và missing telemetry có count riêng. Denominator=0 → null. Báo distribution/confusion table, không suy confidence thành accuracy. Overhead gồm preparation+request+handling, kể cả lỗi; tổng thiếu thành null và báo measured_count; không gộp calibration với holdout. Actual workflow cost/time và outcomes chỉ khi đo được. Counterfactual savings nếu có phải ghi estimated, không savings_verified.

Implementation approval chỉ gồm offline implementation/checks. Live qualification là task riêng cần explicit authorization: xác minh extension registration, no hidden retry, cancel/body timeout và trace/freshness trên OMP đang dùng. Sau đó mới có thể opt-in shadow từng workflow. Severe missed-evidence → dừng cohort liên quan, review trước chạy lại. Active optional routing cần kế hoạch/approval mới với tolerance và stop rule chốt trước; không nằm trong gói này.

## Căn cứ và câu hỏi mở

Đã đọc [extension](../../../.omp/extensions/jev/index.ts), [README](../../../.omp/extensions/jev/README.md), [package](../../../.omp/extensions/jev/package.json), SDK installed dist/index.d.mts và dist/index.cjs, [quick workflow](../../orchestration/wf_quick_update/WORKFLOW.md), [planning contract](../../orchestration/contracts/PLANNING_CONTRACT.md), [dispatch contract](../../orchestration/contracts/DISPATCH_CONTRACT.md). Metadata notes tồn tại trong state-model template. [TypeSafe Choice](https://docs.typesafe.ai/primitives/choice) xác nhận choice/probabilities/confidence; [SDK docs](https://docs.typesafe.ai/sdk/javascript) mới hơn installed SDK nên không dùng để đổi dependency.

Không có blocking user question cho offline scope. Provider quality, available real-workflow cohort, actual cost và whole-turn latency chưa xác minh; không phải điều kiện để author plan hoặc hoàn thành offline implementation.

## Revision summary — PR review 2026-11-06

| Finding | Sửa trong gói kế hoạch |
|---|---|
| PR-001 | implementation-plan §Preparation targets: accounted manifest gap thay exception scaffold; verification-plan §Execution: PRE chạy tool checks, evaluator readiness giữ đủ obligations |
| PR-002 | DEC-003: frozen payload/source manifest, serialization, hash preimage/anchors; VP-003 missing/change cases |
| PR-003 | DEC-004 và CHG-003: supplied manifest + independent pin, summarize/CLI thống nhất; VP-005 reassignment cases |
| PR-004 | VP-006 POST catalog và TASK-001/005 approval: đủ sáu mandatory commands + actual exit evidence |
| PR-005 | VP-006/PRE-O-006 giữ ID, đổi disposition POST manual/structural; không permanent wording assertions |
| PR-006 | DEC-003 retained-result/status/count consistency; VP-002/003 contradiction fixtures, safe invalid output |