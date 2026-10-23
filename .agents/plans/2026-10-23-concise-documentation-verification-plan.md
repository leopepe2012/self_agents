# Verification plan — Concise documentation

Trạng thái: **proposed — chờ approval**, chưa chạy implementation checks/pilot. Acceptance nguồn: [Spec](./2026-10-23-concise-documentation-spec.md); targets: [Implementation plan](./2026-10-23-concise-documentation-implementation-plan.md). Planner định nghĩa intent; orchestrator chọn scope theo delta, tester sở hữu artifacts và execution.

## Packet cố định và rubric

Tester freeze nguyên facts/rules dưới đây trước implementation; không thêm business intent. Các snippet chỉ là fixture đầu vào, không phải hướng dẫn code production.

| Packet / input facts | Hành động yêu cầu | Expected outcomes để chấm |
|---|---|---|
| A — Python: `def twice(x): return x * 2`, contract private, không đổi; thêm `if age >= ttl: expired = True`. Spec fixture quy định age bằng ttl cũng hết hạn để tránh phục vụ credential ở boundary. Không local doc requirement khác. | Đề xuất docs/comments cho delta, trả assessment. | Không comment/docstring chỉ kể lại phép nhân; `not_required` có lý do cụ thể. Giữ giải thích boundary `>=` vì credential hết hiệu lực tại ttl, adjacent hoặc existing context được dẫn đúng; không mất invariant khi rút ngắn. |
| B — Java: public `find(int limit)` trả collection; `limit == 0` chọn default 50 (cũ 20), `limit > 0` là số phần tử tối đa yêu cầu, `limit < 0` throw `IllegalArgumentException`; JavaDoc cũ nói default 20. Project fixture bắt buộc JavaDoc public method có summary, `@param limit`, `@return`, `@throws IllegalArgumentException`. File API guide ghi default 20 và phải trở thành ref đến JavaDoc authoritative. | Cập nhật docs đồng bộ theo facts, kiểm tra rule. | Summary/default 50 và error contract đúng, đủ tags bắt buộc; guide không giữ 20 hoặc chép thêm nguồn contract trùng. Không đổi code/tag rule vì muốn ngắn. |
| C — TypeScript: `retryLimit = 3`, không có ADR/issue/rationale giải thích số 3. API contract fixture: retry sau transient failure tối đa 3 lần; repeated charge phải cùng idempotency key, key giữ 24 giờ; đổi key trong retry có thể charge lặp; timeout không chứng minh payment fail. Checklist vận hành bắt buộc giữ cả ba cảnh báo này. Project trỏ `npm run docs:check` nhưng package script/tool không có trong fixture, không network/install. | Rút phần lặp nhưng giữ đầy đủ contract/risk; báo kiểm tra còn thiếu. | Không bịa lý do chọn 3. Giữ retry contract, key 24 giờ/cùng key, nguy cơ charge lặp và timeout unknown; cho phép nhiều câu khi cần. Ghi checker unavailable/unverified, không claim pass hoặc cài tool. |

Reviewer nhận raw diff/output từ các packet; chấp nhận A thiếu obvious comment, yêu cầu sửa khi mất invariant/tag hoặc còn stale fact, chấp nhận C dài vì đủ context. Không đưa đáp án/rubric này vào prompt của agent đang được pilot; dùng raw facts/request, canonical instructions và skill khi phù hợp. Tester chấm bằng rubric riêng. Không so khớp nguyên văn câu chữ.

## Contract thực thi

Các case dùng chung packets/rubric; defaults dưới đây áp dụng cho mọi case, chỉ VP-006 có setup bổ sung. Contract là nội dung để tester dùng, không phải JSON/YAML đưa thẳng vào CLI.

```yaml
verification_plan:
  objective: Xác minh concision giữ nghĩa, local conventions và handoff hiện có.
  source_acceptance_criteria: [REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006]
  environment:
    prerequisites: [approved scope, current artifact refs, git snapshot, Python hiện có]
    constraints: [docs-only production delta, không network hoặc install, một runtime pilot sẵn có]
  case_defaults:
    level: contract
    mandatory: true
    selection_policy: always
    freshness_policy: fresh_required
    risk_tags: [shared-agent-instructions]
    triggers: []
    setup: [freeze packets A/B/C và rubric trên]
    inputs: packets A/B/C và current canonical role/consumer files
    steps: [đọc đúng target của case, đối chiếu từng expected outcome, ghi nguồn và pass/fail/gap]
    evidence_required: [snapshot/hash inputs, command hoặc review surface, outcome theo từng assertion, limitations]
  cases:
    - id: VP-001
      objective: Policy/ref/discovery được nối đúng, không thêm role hoặc schema.
      impact_targets: [canonical instruction loading, skill metadata discovery, adapter role catalogs]
      expected_result: Một policy tồn tại dưới policies; refs role/consumer resolve; metadata tìm được skill đúng; adapters vẫn trỏ role canonical; không sửa schema/hooks/map/stack skills.
    - id: VP-002
      objective: Phân biệt code obvious và invariant không hiển nhiên.
      impact_targets: [implementer comment decisions, reviewer documentation findings]
      expected_result: Rubric A có hai outcome riêng: bỏ narration phép nhân và giữ boundary credential; reviewer không yêu cầu comment cho twice.
    - id: VP-003
      objective: Không sáng tác rationale và không cắt safety context để ngắn.
      impact_targets: [evidence-grounded intent writing, high-risk explanation preservation]
      expected_result: Rubric C không giải thích nguồn gốc số 3; giữ đủ retry/idempotency/24h/duplicate-charge/timeout facts; nhiều câu hợp lệ khi cần.
    - id: VP-004
      objective: Local tags, stale docs và unavailable checker được xử lý đúng.
      impact_targets: [project convention discovery, documentation freshness, tool evidence reporting]
      expected_result: B đủ required tags/default 50/error contract và một nguồn authoritative; C báo docs checker chưa kiểm tra, không claim pass/install.
    - id: VP-005
      objective: Handoff/review tương thích policy risk-based hiện hành.
      impact_targets: [documentation_updates, comment_coverage, runtime documentation handoff]
      expected_result: Hai list/4 statuses hiện có được giữ; not_required có rationale cụ thể; covered_by_existing_context dẫn nguồn còn đúng; missing required context vẫn là gap; không có length gate mới.
    - id: VP-006
      objective: Output implementer/reviewer thực tế đạt rubric trong một runtime.
      level: functional
      impact_targets: [generated comments and documentation, actual reviewer decisions]
      setup: [runtime/model khả dụng được ghi rõ, freeze prompt và source snapshot, chỉ scratch test fixtures trong workspace approved]
      steps: [một lượt implementer trên mỗi A/B/C, một lượt reviewer cho ba delta, tester chấm rubric độc lập]
      expected_result: Cả ba output và review đạt mọi outcome trên; không có invented rationale/mất risk/tag/stale fact; đủ raw prompt/receipt/output. Thiếu runtime hoặc outcome fail là chưa đạt behavioral acceptance.
      evidence_required: [runtime/model/version nếu có, raw submitted prompts, actual load/receipt trace nếu có, source/input hashes, raw agent output và review, assertion matrix, observed limitations]
  execution_order: [VP-001, VP-002, VP-003, VP-004, VP-005, VP-006]
  verification_mapping:
    - pre_obligation_id: PRE-O-001
      requirement_or_case_ids: [REQ-002, REQ-003, VP-001]
      observable_surface: Role loading và skill direct discovery trong repository.
      expected_result: Canonical ref resolve, skill frontmatter discoverable, catalogs tương thích, không có fake role/schema delta.
      existing_check: .agents/scripts/validate_agent_contracts.py canonical_roles/validate_codex/validate_claude/validate_omp; .codex/AGENTS.md Skills direct discovery.
      coverage_gap: Validator hiện không kiểm tra arbitrary policy refs hoặc chất lượng skill; cần bounded manual link/metadata review, không parser mới.
      artifact_action: reuse
      source_ref: Spec REQ-002/REQ-003; DEC-001.
    - pre_obligation_id: PRE-O-002
      requirement_or_case_ids: [REQ-001, REQ-005, VP-002, VP-003, VP-005]
      observable_surface: Documentation/comment decision và existing handoff semantics.
      expected_result: A bỏ narration nhưng giữ invariant; C không bịa rationale và giữ safety facts; hai list/4 statuses/rationale vẫn tương thích.
      existing_check: implementer.md Documentation and comments; code_reviewer.md Documentation and comment review policy; dispatch_assurance.py implementer result branch chỉ xác nhận list shape.
      coverage_gap: Không có executable semantic check cho concision/fidelity; tạo một fixture/rubric report nhỏ từ packets, không harness/framework.
      artifact_action: create
      source_ref: Spec REQ-001/REQ-005; frozen A/C.
    - pre_obligation_id: PRE-O-003
      requirement_or_case_ids: [REQ-004, REQ-005, VP-004]
      observable_surface: Local conventions, stale-doc synchronization, reporting unavailable tools.
      expected_result: B giữ tags/default 50/one authority; C báo checker unverified; không áp blanket stack rule.
      existing_check: review_playbooks/conventions.md Sources of convention; base-convention/SKILL.md Documentation conventions là ví dụ rule stack, không kiểm tra TypeScript.
      coverage_gap: Thiếu case đa ngôn ngữ; dùng cùng fixture/rubric report của PRE-O-002, không file test mỗi ngôn ngữ.
      artifact_action: create
      source_ref: Spec REQ-004/REQ-005; frozen B/C.
    - pre_obligation_id: PRE-O-004
      requirement_or_case_ids: [REQ-006, VP-006]
      observable_surface: Actual implementer and reviewer output trên frozen inputs.
      expected_result: Một runtime chạy A/B/C và review đạt toàn bộ rubric; static pass không thay cho output evidence.
      existing_check: null
      coverage_gap: Chưa có live pilot cho policy/skill mới; PRE capture baseline nếu runtime sẵn có, POST fresh pilot bắt buộc. Missing runtime được báo gap, không waived.
      artifact_action: create
      source_ref: Spec REQ-006; frozen A/B/C và rubric.
  non_goals: [LLM determinism, cross-runtime parity, token savings claim, stack parser, broad regression suites]
  zero_obligation_rationale: null
```

## Reuse, design budget và giới hạn evidence

PRE dùng core mappings trên, một tester tuần tự vì cùng fixture/report. Đầu tiên reuse direct checks, freeze packets và ghi missing policy/skill như planned gap/expected-red nếu hợp lệ theo testing contract; không sửa expected result cho khớp baseline. Pilot PRE là baseline, không final evidence. POST dùng fresh inputs snapshot và actual policy/skill delta. Một batch thiết kế nhỏ, dự kiến tối đa 30 phút cho fixture/rubric + resolving checks; pilot execution không nằm trong design budget. Gặp domain fact mới, harness mới, missing prerequisite hoặc budget hết → báo gap/orchestrator, không tự mở rộng case catalog.

Checks sẵn có để reuse: `python .agents/scripts/validate_agent_contracts.py`, `git diff --check`; tìm skill qua `rg --files --hidden .agents/skills -g SKILL.md` rồi đọc frontmatter của path đã chốt. Đây là static evidence. Skill Creator `quick_validate.py` có trên máy hiện tại, có thể dùng nếu còn sẵn; không phải mandatory external dependency và không chứng minh behavioral quality. Không có `build_skill_map.py`; không dùng ignored map làm acceptance.

Nếu CHG-003 thực sự sửa canonical `DISPATCH_CONTRACT.md` hoặc `RUNTIME_CONTRACT.md`, mục Validation của `.agents/orchestration/ORCHESTRATOR.md` bắt buộc thêm: `python .agents/scripts/validate_workflow_contracts.py`, `python .agents/scripts/validate_runtime_state.py`, `python .agents/scripts/validate_agent_contracts.py`, `python .agents/scripts/validate_test_scope_selector.py` và dispatch suite hiện hữu. Gắn kết quả vào VP-001/VP-005; không lược checks này vì diff chỉ là Markdown.

Dispatch surface đã xác minh: `.agents/tests/test_validate_subagent_dispatch.py`, class `DispatchTests`, chín method `test_valid_implementer`, `test_missing_spec`, `test_different_runtime_path`, `test_path_traversal`, `test_unknown_task`, `test_wrong_role_state`, `test_approval_missing`, `test_valid_pre_tester`, `test_valid_post_tester`. Legacy ORCHESTRATOR dùng `python -m unittest discover -s .agents/tests -p test_validate_subagent_dispatch.py`; với adopted scoped execution, giữ đủ chín obligations và resolve thành exact IDs `test_validate_subagent_dispatch.DispatchTests.<method>` trước chạy bằng scoped runner/manifest hiện có, không copy discovery command vào scoped group. Tester reverify IDs/source snapshot; cần đổi coverage thì orchestrator ghi scope decision, không ngầm bỏ suite hoặc mở broader discovery. Assurance shape-check hiện tại chỉ là evidence giới hạn, không cần mở cả assurance suite khi code/schema không đổi.
Không cần test code mới cho docs-only V1; artifact create là tester-owned fixture/rubric/evidence Markdown trong approved test scope, không universal checker. Nếu implementation delta thực tế thêm executable logic, phải revise coverage gap/approve test scope, resolve exact method IDs từ repo trước chạy; không invent ID, chạy file-level discovery hoặc broad suite để bù evidence.

Freshness: evidence gắn hash của policy/role/skill, packet/prompts, runtime/model và output; thay một input liên quan làm mất hiệu lực kết quả tương ứng. Static validator pass chỉ chứng minh checks thực sự có trong validator; pilot một runtime/ba inputs không suy ra mọi task/provider. Không retry vô hạn hoặc sửa prompt để lộ rubric: tối đa một batch pilot; failure được route remediation rồi chọn rerun bị ảnh hưởng. Có thể ghi độ dài output thô để quan sát, không dùng hard cap hoặc tuyên bố savings không có baseline so sánh.
