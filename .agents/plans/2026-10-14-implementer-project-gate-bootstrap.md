# Implementer project-gate bootstrap

Trạng thái: đề xuất để review trước khi triển khai.

## Đồng bộ hiện trạng — 2026-10-18

Plan đã được review lại với checkout hiện tại; bootstrap chưa được triển khai. Lần đối chiếu này ghi nhận:

- `.codex/hooks.json` và `.claude/settings.json` chưa wire bootstrap `SubagentStart`; OMP chưa có extension bootstrap cho implementer.
- Hai SessionStart hooks vẫn gọi `.agents/skills/self/skills-discovery/scripts/build_skill_map.py`, nhưng file này không còn tồn tại. `.agents/skills/skill-map.md` vẫn còn; sự tồn tại của map chưa chứng minh nội dung còn cập nhật.
- `validate_agent_contracts.py` và `audit_runtime_compatibility.py` đều pass trong lượt review, nhưng audit hiện chỉ xác nhận SessionStart được cấu hình, chưa kiểm tra target script này tồn tại.
- Runtime adapters đang trỏ tới canonical role instruction. `CONTEXT_GATE.md` yêu cầu resolve authoritative project gate độc lập; injection phải tương thích với preflight này.
- Provider-backed delivery trên Codex, Claude và OMP đều là `not_verified`. Không dùng baseline static pass để khẳng định child đã nhận context.

Revision này xử lý sáu nhóm gap: skill-map hook bị dangling, phân biệt bootstrap với authoritative gate, role không xác định, child workspace/lifecycle, skill suggestions và evidence cho delivery. Lượt đồng bộ chỉ sửa plan; các thay đổi runtime dưới đây vẫn là công việc triển khai dự kiến.

## Mục tiêu

Đảm bảo một child agent có role `implementer` nhận được project gate ngay khi được spawn, thay vì phụ thuộc vào việc orchestrator nhớ lặp lại hướng dẫn gate trong từng dispatch prompt.

Bootstrap phải có mặt trước hành động đầu tiên của implementer, cung cấp điểm vào project rules/conventions và quy trình chọn skill. Authoritative gate, các references và deeper instructions được resolve trong preflight. Cơ chế này không chặn `Edit`/`Write`, không persist session state, không thay đổi sandbox/approval, và không dùng tool interception để ép implementer xác nhận đã đọc rule. OMP dùng latch trong bộ nhớ để tránh inject lặp trong cùng child runtime.

## Phạm vi V1

- Chỉ áp dụng runtime injection cho role `implementer`.
- Hỗ trợ adapter parity cho Codex, Claude Code và OMP.
- Dùng lại quy tắc discovery của runtime/project đã được xác nhận ở T0. Trong checkout hiện tại, các điểm vào là `.codex/AGENTS.md`, `.claude/CLAUDE.md` và `.omp/AGENTS.md`. Các path này không phải mapping authoritative gate cố định cho mọi project.
- Với Codex/Claude, T0 phải chốt precedence của root `AGENTS.md`/`CLAUDE.md`, runtime folder và deeper instructions theo contract hiện hành trước khi viết resolver; giữ đúng filename family của runtime. Không tự đặt một fallback order dùng chung nếu runtime có semantics khác nhau.
- OMP chỉ inject native OMP gate. Gate này tiếp tục là nơi duy nhất thực hiện strict model-sensitive routing sang `CLAUDE.md` hoặc `AGENTS.md`.
- Orchestrator gợi ý skills cho task; implementer xác nhận applicability theo code và scope thực tế.

## Ngoài phạm vi

- Không inject gate cho các role khác trong V1.
- Không chặn tool, không chặn production write, không thêm PreToolUse guard mới.
- Không tạo file/session registry bên ngoài workspace để theo dõi acknowledgement.
- Không preload toàn bộ skill catalog hoặc cố tự suy luận skill đúng chỉ từ hook payload.
- Không thay đổi chính sách workflow/approval/mutation-boundary hiện tại. Đặc biệt, change này không làm mạnh hơn hoặc làm yếu hơn semantics sẵn có của `context_preflight` và state transition.

## Quyết định thiết kế

### Context được inject

Với child `implementer`, bootstrap inject nguyên văn bootstrap gate được chọn theo discovery đã xác nhận, kèm metadata sau:

```yaml
project_gate_bootstrap:
  version: 1
  repository_root: <absolute resolved path>
  runtime: codex | claude | omp
  role: implementer
  bootstrap_gate_path: <repository-relative path or null>
  bootstrap_gate_sha256: <sha256 of injected UTF-8 content or null>
  status: injected | fallback
```

Ngay sau metadata, context ghi rõ thứ tự làm việc:

1. Áp dụng bootstrap đã inject và resolve/read authoritative gate theo runtime/project; với OMP, thực hiện model-sensitive routing trong `.omp/AGENTS.md`.
2. Đọc `.agents/agent_instructions/CONTEXT_GATE.md`.
3. Đọc `.agents/agent_instructions/implementer.md`.
4. Đọc nested/deeper instructions mà các file trên yêu cầu cho file thực tế được chạm tới.
5. Đọc các skills được chọn sau khi đánh giá task.

`bootstrap_gate_path` ghi đúng file được inject; `context_preflight.authoritative_gate` ghi gate thực sự được resolve sau preflight. Hai path có thể khác nhau, đặc biệt với OMP. Hash chỉ mô tả nội dung đã inject, không chứng minh references/deeper instructions đã được đọc. Không đọc lại nguyên văn file vừa inject nếu content còn hiện hành; child vẫn phải tự resolve applicability và đọc các references/deeper instructions. Cập nhật wording tương ứng trong canonical contracts để không mâu thuẫn với yêu cầu preflight hiện có.

### Fallback không chặn

| Điều kiện | Hành vi |
| --- | --- |
| Role xác nhận là implementer, root/gate hợp lệ | Inject bootstrap với `status: injected`. |
| Role xác nhận là implementer, root/gate không resolve/read được | Inject `status: fallback`, thông tin đã xác minh và nguyên nhân; yêu cầu thực hiện preflight hiện có. Không đoán root/path. |
| Role xác nhận là role khác | Không inject bootstrap implementer. |
| Role không xác định hoặc payload không parse được | Chỉ emit diagnostic qua kênh runtime hỗ trợ, không inject hướng dẫn implementer vào child chưa rõ role; delivery là `not_verified`. |

Adapter xử lý lỗi đọc/parse bằng protocol không chặn theo runtime đã probe. Hook không chạy, command không launch được hoặc timeout thì script không thể tự tạo fallback; phải phát hiện qua hook diagnostics và runtime probe. V1 không thêm policy tự động từ chối write/handoff vì bootstrap marker, đồng thời giữ semantics receipt/transition hiện hành.

### Child workspace và lifecycle

- Nguồn root ưu tiên là child workspace/cwd do runtime cung cấp và được xác nhận ở T0. Chạy Git root resolution trong workspace đó; ngoài Git dùng workspace đã xác nhận.
- Không mặc định hook process cwd hoặc thư mục chứa shared module là child workspace. Nếu chỉ có cwd của hook, T0 phải chứng minh nó trỏ vào child workspace; nếu không có nguồn đáng tin cậy thì dùng nhánh fallback.
- Worktree dùng root checkout của child, không dùng main checkout hoặc Git common directory. Resolve path thực và kiểm tra containment trước khi đọc gate.
- Hook command phải định vị được module từ context runtime đã xác nhận, quote đúng đường dẫn có khoảng trắng và không phụ thuộc vào cwd chưa xác định. Kiểm tra riêng Windows và POSIX.
- Codex/Claude inject theo event khởi tạo child đã probe. OMP inject một lần trong mỗi child extension runtime bằng latch trong bộ nhớ, kể cả trường hợp fallback; các lượt tiếp theo không append lại toàn bộ gate. Runtime mới tạo latch mới. Refresh sau compaction/model switch không nằm trong V1; vẫn giữ preflight và model-routing contract hiện có.

### Skills do orchestrator gợi ý

Orchestrator đưa suggestions vào dispatch snapshot:

```yaml
skill_suggestions:
  source: orchestrator
  items:
    - path: .agents/skills/<group>/<skill>/SKILL.md
      rationale: <task, approved-plan reference, changed module, or detected stack>
      relevance: high | medium
```

Suggestions là advisory. Implementer đọc project gate/role instruction trước, sau đó xác nhận skill có áp dụng cho scope và source code thực tế hay không. Handoff ghi lại quyết định:

```yaml
skill_decisions:
  loaded:
    - path: <skill path actually read>
  skipped:
    - path: <suggested skill path>
      reason: <not applicable, missing, or stale reference>
  discovered_additionally:
    - path: <additional skill path actually read>
      reason: <need discovered from actual scope or code>
```

`items: []` và các mảng decisions rỗng đều hợp lệ. Orchestrator kiểm tra metadata/path hiện tại trước khi gợi ý; implementer ghi rõ suggested path thiếu/stale, không báo loaded khi chưa đọc. `loaded` bao gồm mọi skill đã đọc; `discovered_additionally` giải thích subset bổ sung ngoài suggestions.

Suggestions là advisory nhưng không làm yếu trigger bắt buộc từ người dùng, approved scope, project instructions hoặc skill đang áp dụng. Khi một nguồn đó yêu cầu skill, implementer tuân thủ constraint hiện hành và báo gap nếu không tải được. Hook không chọn skills. Implementer chỉ bổ sung discovery khi scope/code thực tế cho thấy nhu cầu mới hoặc project gate yêu cầu.

## Ảnh hưởng dự kiến

| Nhóm | File / trách nhiệm |
| --- | --- |
| Shared bootstrap | Thêm `.agents/scripts/project-gate-bootstrap.mjs`; resolve child workspace, đọc bootstrap gate theo discovery đã xác nhận, dựng context/hash, và có CLI hook wrapper. |
| Skill-map prerequisite | Xác định cách duy trì `.agents/skills/skill-map.md`; sửa/gỡ dangling SessionStart command trong Codex/Claude theo quyết định T0. Không khôi phục generator lớn nếu chưa cần. |
| Codex adapter | Sửa `.codex/hooks.json` để wire `SubagentStart` tới shared bootstrap, với command Windows tương ứng. |
| Claude adapter | Sửa `.claude/settings.json` để wire `SubagentStart` và emit `hookSpecificOutput.additionalContext`. |
| OMP adapter | Thêm `.omp/extensions/project-gate-bootstrap.mjs`; wire trong `.omp/config.yml`; hook `before_agent_start` chỉ xử lý child có `ctx.agent.name === "implementer"`. |
| Canonical contracts | Cập nhật `CONTEXT_GATE.md`, `implementer.md`, `DISPATCH_CONTRACT.md`, `RUNTIME_CONTRACT.md`; rà pointer instructions trong `.codex/agents/implementer.toml`, `.claude/agents/implementer.md`, `.omp/agents/implementer.md` để thứ tự preflight nhất quán. |
| Runtime docs | Cập nhật `.agents/RUNTIME_COMPATIBILITY.md` và `.agents/runtime-compatibility.json` với hook assumptions, provenance và ngày review. |
| Static validation | Mở rộng `.agents/scripts/validate_agent_contracts.py` và `.agents/scripts/audit_runtime_compatibility.py`; cập nhật tests fixture cho hai validator. |
| Tests and CI | Thêm Node tests cho shared bootstrap/OMP adapter, sau đó wire test command vào `.github/workflows/agent-contracts.yml`. |

Không có production application code, export API, fixture nghiệp vụ, dependency mới, migration hay external integration nào bị tác động.

## Kế hoạch triển khai

### T0 — Probe compatibility thực tế

Chốt prerequisites và compatibility trước khi wire adapter production:

- Xác định skill map được duy trì bằng cách nào và còn phản ánh catalog hiện tại không. Chọn cách nhỏ nhất: dùng generator đang được hỗ trợ nếu có; nếu không, gỡ dangling SessionStart entry và tài liệu hóa map/discovery fallback hiện có. Ghi quyết định trước khi sửa, không giả định generator cũ còn hoạt động.
- Kiểm tra discovery/root precedence từ runtime docs/source và payload phiên bản cài đặt. Ghi version, child workspace/role fields, command resolution, output protocol, timeout/error semantics và giới hạn đã xác nhận.
- Dùng temporary fixture/probe hook để kiểm tra context delivery trước khi sửa wiring production; không phụ thuộc việc bootstrap production đã tồn tại. Các spawn tuân thủ role config hiện có và log config/model/effort/access/permission.

- Codex: spawn một child custom `implementer` với task read-only và xác nhận `SubagentStart` gửi context vào child.
- Claude Code: xác nhận `SubagentStart` input nhận diện đúng custom agent và output JSON được nạp vào child.
- OMP: xác nhận `before_agent_start` được gọi cho child, `ctx.agent.name` là `implementer`, và extension message đến child.
- Xác nhận coexistence với các hook khác: bootstrap không giả định nó là hook đầu/cuối, không xóa hoặc thay thế additional context khác.

Nếu thiếu role identity, áp dụng diagnostic-only; nếu đã biết implementer nhưng thiếu root/gate thì inject fallback. Model identity cần xác nhận cho OMP routing, không phải điều kiện chung để Codex/Claude inject. Ghi trạng thái từng runtime `verified | unsupported | not_verified`; runtime chưa verified không được quảng bá đã hỗ trợ delivery và chưa enable registration production. Không ghi undocumented behavior thành CI invariant.

### T1 — Shared bootstrap module

Tạo `.agents/scripts/project-gate-bootstrap.mjs` với các hàm thuần có thể test:

- Resolve root theo nguồn child workspace và discovery precedence đã chốt ở T0; Git resolution phải chạy trong child workspace.
- Codex/Claude chọn bootstrap gate theo contract runtime/project đã xác nhận, có coverage root gate và runtime-folder fallback. OMP inject native `.omp/AGENTS.md` và giữ model routing ở đó.
- Chỉ return injected context cho `implementer`.
- Resolve và kiểm tra path thực nằm dưới repository root trước khi đọc; không follow một path ra ngoài root.
- Đọc UTF-8, tính SHA-256, và dựng message theo shape chung ở phần `Context được inject`.
- Expose CLI mode đọc hook payload JSON từ stdin và emit protocol-specific `hookSpecificOutput` cho Codex/Claude.
- Chỉ return fallback context khi role đã xác nhận implementer; role khác không inject, role thiếu/invalid payload chỉ diagnostic. Không ghi diagnostics lẫn vào stdout JSON protocol.

Module không persist dữ liệu, không thay đổi Git workspace, và không ghi trực tiếp receipt; receipt vẫn do agent handoff/workflow hiện có sở hữu.

### T2 — Adapter theo runtime

#### Codex

Sửa `.codex/hooks.json`:

- Thêm `SubagentStart` command gọi shared bootstrap với `--runtime codex`.
- Cung cấp `commandWindows` theo pattern SessionStart hiện có.
- Xử lý dangling SessionStart skill-map command theo quyết định T0; bảo toàn các hook hợp lệ khác.

#### Claude Code

Sửa `.claude/settings.json`:

- Thêm `SubagentStart` command gọi shared bootstrap với `--runtime claude`.
- Shared module emit đúng `hookSpecificOutput.hookEventName: "SubagentStart"` cùng `additionalContext`.
- Xử lý dangling SessionStart skill-map command theo cùng quyết định T0.
- Không chạm các PreToolUse hooks `block-recursive-agent.js` và `enforce-agent-boundaries.js`.

#### OMP

Thêm `.omp/extensions/project-gate-bootstrap.mjs`:

- Reuse shared context-construction function thay vì tự đọc/copy gate logic.
- Register `before_agent_start`.
- Bỏ qua main agent và tất cả role khác.
- Khi role là `implementer`, trả hidden extension message theo format OMP hiện dùng trong `workflow-bootstrap-reminder.mjs`.
- Kiểm tra child identity, dùng latch trong bộ nhớ để inject một lần/runtime; role không rõ chỉ diagnostic và không tiêu thụ latch của implementer đã xác nhận.
- Không tái hiện model routing trong extension; injected `.omp/AGENTS.md` vẫn chọn route theo model thực của child.

Wire extension mới trong `.omp/config.yml`, cạnh boundary guard và workflow bootstrap reminder.

### T3 — Contracts, dispatch, và observability

Cập nhật canonical instructions:

- `CONTEXT_GATE.md`: phân biệt bootstrap gate với authoritative gate sau resolution; cho phép dùng nguyên văn injected content còn hiện hành để tránh đọc trùng, vẫn yêu cầu independent applicability/reference/deeper-instruction resolution. Bootstrap evidence không tự tạo `context_preflight.status: complete`.
- `implementer.md`: thêm thứ tự tiêu thụ injected gate và định dạng `skill_decisions` trong handoff.
- `DISPATCH_CONTRACT.md`: thêm `skill_suggestions` advisory vào self-contained state snapshot. Orchestrator phải nêu rationale cụ thể thay vì gửi một list skill không giải thích.
- `RUNTIME_CONTRACT.md`: ghi cách lưu bootstrap evidence/fallback warning trong raw/additional context mà không thay đổi transition/approval semantics hiện hành.
- `.agents/RUNTIME_COMPATIBILITY.md` và manifest: thêm public hook assumptions, static-vs-provider-backed boundary và thời điểm phải re-probe sau runtime upgrade.

Không tạo `mandatory_skill_paths` mặc định; suggestions advisory cùng tồn tại với các trigger bắt buộc hiện có từ user/approved scope/project instructions/skills đang áp dụng.

### T4 — Static validators và regression tests

Thêm các tests sau:

1. `.agents/tests/project-gate-bootstrap.test.mjs`
   - runtime/project discovery precedence đúng khi đồng thời có root gate và runtime-folder gate; giữ filename family;
   - đúng content và SHA-256 được inject;
   - non-implementer không nhận injected context;
   - unknown role/invalid JSON chỉ diagnostic; implementer đã biết nhưng thiếu gate mới nhận fallback;
   - invalid/missing root hoặc gate trả fallback an toàn;
   - Codex không inject gate Claude và ngược lại;
   - path traversal/symlink ngoài repository root bị từ chối trước khi đọc.
   - child worktree, nested cwd, ngoài Git, path có khoảng trắng và hook cwd khác child workspace không lấy nhầm root;
   - CLI stdout JSON sạch, diagnostics tách riêng; content/path/hash không bị lệch do escaping.
2. `.omp/extensions/project-gate-bootstrap.test.mjs`
   - extension chỉ register một `before_agent_start` handler;
   - main/non-implementer bị bỏ qua;
   - child implementer nhận hidden bootstrap message đúng một lần; lượt sau không lặp, extension runtime mới có latch mới;
   - fallback không làm extension throw.
3. Python regression tests cho `validate_agent_contracts.py` và `audit_runtime_compatibility.py`
   - fail nếu Codex/Claude bỏ SubagentStart wiring;
   - fail nếu OMP config không load extension;
   - fail nếu bootstrap bị mở rộng vô tình sang mọi role;
   - fail nếu runtime/gate path contract drift.
   - fail nếu command target script thuộc repository bị thiếu như dangling skill-map hook hiện tại; dùng fixture file thay vì kiểm tra text command đơn thuần.

Thêm contract fixtures cho suggestions rỗng, skill bị thiếu/stale và trigger bắt buộc vẫn được giữ. Dùng behavioral tests cho role filtering/discovery; static validators kiểm tra wiring/contract, không giả định tìm một chuỗi trong source đủ chứng minh hành vi.

Thêm các Node test mới vào `.github/workflows/agent-contracts.yml` trước validator/audit commands hiện có.

### T5 — Xác minh

Chạy tối thiểu:

```powershell
node --test .agents/tests/project-gate-bootstrap.test.mjs
node --test .omp/extensions/project-gate-bootstrap.test.mjs
node .claude/hooks/enforce-agent-boundaries.test.js
node .omp/extensions/enforce-agent-boundaries.test.mjs
python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
python -m unittest discover -s .agents/tests -p "test_runtime_compatibility_audit.py" -v
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/audit_runtime_compatibility.py
```

Sau static tests, thực hiện manual provider-backed probe cho Codex, Claude và OMP:

- Spawn implementer với task read-only, có `skill_suggestions` mẫu.
- Xác nhận bootstrap đến child trước hành động đầu tiên, không yêu cầu thứ tự hiển thị message so với task body.
- Xác nhận bootstrap path/SHA khớp nội dung workspace và authoritative gate sau preflight được resolve đúng, kể cả OMP Claude/non-Claude routes.
- Xác nhận implementer nhận suggestions như advisory và ghi `skill_decisions`.
- Xác nhận hook fallback không chặn child và không thay đổi permission/approval flow.

Lưu evidence theo từng runtime/version: hook invocation, protocol output, delivery trong child context và authoritative gate resolution. Dùng marker fixture/path/content độc lập khi probe, kết hợp runtime trace/diagnostic; receipt do child tự báo không phải bằng chứng duy nhất. Spawn probe giữ task read-only, không sử dụng `implementation_feedback` hoặc static audit để thay thế delivery evidence. Missing credentials/runtime hoặc probe chưa chạy ghi `not_verified`; capability được xác nhận không hỗ trợ ghi `unsupported` kèm nguồn.

## Acceptance criteria

- Mỗi runtime được enable có delivery evidence `verified` cho child implementer trước hành động đầu tiên; runtime `unsupported/not_verified` được báo rõ và chưa enable registration. Chỉ gọi hoàn thành parity ba runtime khi cả ba verified.
- Codex, Claude và OMP không inject nhầm filename contract của nhau.
- OMP giữ nguyên strict model-specific routing trong `.omp/AGENTS.md`.
- Bootstrap không inject cho non-implementer/unknown role trong V1; unknown role có diagnostic.
- Implementer đã xác định nhưng thiếu root/gate có fallback; lỗi launch/timeout/hook không gọi được phát hiện bằng runtime diagnostics/probe. Không thêm write blocker hoặc persisted session state.
- `skill_suggestions` đến từ orchestrator, có rationale, và không biến thành mandatory list mặc định.
- Implementer trả `skill_decisions` để review quyết định load/skip/discover skills.
- Các SessionStart entries không còn gọi target script bị thiếu; skill map/discovery có phương án duy trì đã ghi nhận. Validator có regression coverage cho gap này.
- Root/discovery và inject-once semantics được chứng minh bằng tests phù hợp; pointers và canonical preflight không yêu cầu thứ tự mâu thuẫn.
- CI static checks và direct unit tests pass; manual probes xác nhận delivery thực tế đến child contexts.

## Rollout và rollback

Tập hợp ba adapter cùng shared contract trong một change set để review parity. Chỉ enable registration runtime đã verified; ghi rõ phần deferred nếu runtime khác unsupported/not_verified. Canonical gate/preflight vẫn áp dụng khi chưa enable bootstrap. Tạo PR/commit chỉ khi được yêu cầu, không phải điều kiện bắt buộc của plan.

Rollback bootstrap bằng cách gỡ registration tương ứng, rồi các file không còn consumer và contract mới nếu cần. Sửa dangling SessionStart hook là prerequisite độc lập: không khôi phục command trỏ tới script bị thiếu khi rollback bootstrap. Không có persisted state/data migration cần cleanup.

## Rủi ro và giới hạn

- Hook injection chứng minh gate được đưa vào context, không chứng minh model luôn áp dụng chính xác một rule ngữ nghĩa. Existing reviews, compile/static checks và tester verification vẫn giữ vai trò riêng.
- Provider-backed behavior có thể thay đổi theo phiên bản runtime; static tests chỉ bảo vệ repository wiring, vì vậy manual probe là yêu cầu sau runtime upgrade đáng kể.
- Full canonical gate làm context implementer dài hơn. V1 chấp nhận chi phí này để bảo đảm availability; chỉ tối ưu/chia nhỏ nếu runtime measurement chứng minh context pressure là vấn đề thực tế.
- Skill suggestion quality phụ thuộc evidence của orchestrator. `discovered_additionally` và review giúp phát hiện trường hợp suggestion thiếu, nhưng không biến selection thành cơ chế hard block.
