# Implementer project-gate bootstrap

Trạng thái: đề xuất để review trước khi triển khai.

## Mục tiêu

Đảm bảo một child agent có role `implementer` nhận được project gate ngay khi được spawn, thay vì phụ thuộc vào việc orchestrator nhớ lặp lại hướng dẫn gate trong từng dispatch prompt.

Gate phải đưa được các quy tắc/convention của project vào context đầu tiên của implementer và chỉ đến quy trình chọn skill. Cơ chế này là context bootstrap, không phải firewall: nó không chặn `Edit`/`Write`, không giữ session state, không thay đổi sandbox/approval, và không dùng tool interception để ép implementer xác nhận đã đọc rule.

## Phạm vi V1

- Chỉ áp dụng runtime injection cho role `implementer`.
- Hỗ trợ adapter parity cho Codex, Claude Code và OMP.
- Dùng lại các gate canonical hiện có, không tạo registry rules/routing mới:
  - Codex: `.codex/AGENTS.md`.
  - Claude Code: `.claude/CLAUDE.md`.
  - OMP: `.omp/AGENTS.md`.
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

Với child `implementer`, bootstrap inject nguyên văn gate canonical tương ứng runtime kèm metadata sau:

```yaml
project_gate_bootstrap:
  version: 1
  repository_root: <absolute resolved path>
  runtime: codex | claude | omp
  role: implementer
  authoritative_gate: <repository-relative path>
  gate_sha256: <sha256 of injected content>
  status: injected | fallback
```

Ngay sau metadata, context ghi rõ thứ tự làm việc:

1. Áp dụng nội dung gate đã inject.
2. Đọc `.agents/agent_instructions/CONTEXT_GATE.md`.
3. Đọc `.agents/agent_instructions/implementer.md`.
4. Đọc nested/deeper instructions mà các file trên yêu cầu cho file thực tế được chạm tới.
5. Đọc các skills được chọn sau khi đánh giá task.

Gate content được inject nguyên văn để implementer thực sự có project gate trong initial context. Bootstrap không tóm tắt, diễn giải, hoặc sao chép rules sang nguồn khác.

### Fallback không chặn

Nếu adapter không xác định được role, repository root hoặc không đọc được gate canonical, nó không fail tool call. Nó chỉ inject một fallback marker với path dự kiến, nguyên nhân và yêu cầu implementer thực hiện preflight hiện có. Receipt/handoff có thể báo `status: fallback` để quan sát, nhưng V1 không thêm policy tự động từ chối write/handoff vì marker này.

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
  loaded: []
  skipped: []
  discovered_additionally: []
```

Một skill vẫn là bắt buộc khi người dùng chỉ định trực tiếp hoặc approved scope ghi rõ yêu cầu đó; đây là constraint của task, không phải `skill_suggestions` thông thường.

## Ảnh hưởng dự kiến

| Nhóm | File / trách nhiệm |
| --- | --- |
| Shared bootstrap | Thêm `.agents/scripts/project-gate-bootstrap.mjs`; resolve root, đọc gate đúng runtime/role, dựng injected context, tạo SHA-256, và có CLI hook wrapper. |
| Codex adapter | Sửa `.codex/hooks.json` để wire `SubagentStart` tới shared bootstrap, với command Windows tương ứng. |
| Claude adapter | Sửa `.claude/settings.json` để wire `SubagentStart` và emit `hookSpecificOutput.additionalContext`. |
| OMP adapter | Thêm `.omp/extensions/project-gate-bootstrap.mjs`; wire trong `.omp/config.yml`; hook `before_agent_start` chỉ xử lý child có `ctx.agent.name === "implementer"`. |
| Canonical contracts | Cập nhật `CONTEXT_GATE.md`, `implementer.md`, và `DISPATCH_CONTRACT.md` để mô tả injected context, `skill_suggestions`, `skill_decisions`, và fallback observability. |
| Runtime docs | Cập nhật `.agents/RUNTIME_COMPATIBILITY.md` và `.agents/runtime-compatibility.json` với hook assumptions, provenance và ngày review. |
| Static validation | Mở rộng `.agents/scripts/validate_agent_contracts.py` và `.agents/scripts/audit_runtime_compatibility.py`; cập nhật tests fixture cho hai validator. |
| Tests and CI | Thêm Node tests cho shared bootstrap/OMP adapter, sau đó wire test command vào `.github/workflows/agent-contracts.yml`. |

Không có production application code, export API, fixture nghiệp vụ, dependency mới, migration hay external integration nào bị tác động.

## Kế hoạch triển khai

### T0 — Probe compatibility thực tế

Trước khi sửa adapter, thực hiện provider-backed probe nhỏ cho từng runtime.

- Codex: spawn một child custom `implementer` với task read-only và xác nhận `SubagentStart` gửi context vào child.
- Claude Code: xác nhận `SubagentStart` input nhận diện đúng custom agent và output JSON được nạp vào child.
- OMP: xác nhận `before_agent_start` được gọi cho child, `ctx.agent.name` là `implementer`, và extension message đến child.
- Xác nhận coexistence với các hook khác: bootstrap không giả định nó là hook đầu/cuối, không xóa hoặc thay thế additional context khác.

Nếu runtime không công bố một trường role/model ổn định, adapter fail soft bằng fallback marker và tài liệu compatibility phải nêu limitation. Không ghi undocumented behavior thành CI invariant.

### T1 — Shared bootstrap module

Tạo `.agents/scripts/project-gate-bootstrap.mjs` với các hàm thuần có thể test:

- Resolve workspace/repository root bằng Git khi có thể, hoặc cwd khi ngoài Git.
- Map runtime sang canonical gate của repository này: Codex -> `.codex/AGENTS.md`; Claude -> `.claude/CLAUDE.md`; OMP -> `.omp/AGENTS.md`.
- Chỉ return injected context cho `implementer`.
- Resolve và kiểm tra path thực nằm dưới repository root trước khi đọc; không follow một path ra ngoài root.
- Đọc UTF-8, tính SHA-256, và dựng message theo shape chung ở phần `Context được inject`.
- Expose CLI mode đọc hook payload JSON từ stdin và emit protocol-specific `hookSpecificOutput` cho Codex/Claude.
- Return fallback context có nguyên nhân rõ ràng thay vì throw khi không thể inject.

Module không persist dữ liệu, không thay đổi Git workspace, và không ghi trực tiếp receipt; receipt vẫn do agent handoff/workflow hiện có sở hữu.

### T2 — Adapter theo runtime

#### Codex

Sửa `.codex/hooks.json`:

- Thêm `SubagentStart` command gọi shared bootstrap với `--runtime codex`.
- Cung cấp `commandWindows` theo pattern SessionStart hiện có.
- Giữ nguyên SessionStart skill-map hook; bootstrap chỉ bổ sung context cho child implementer.

#### Claude Code

Sửa `.claude/settings.json`:

- Thêm `SubagentStart` command gọi shared bootstrap với `--runtime claude`.
- Shared module emit đúng `hookSpecificOutput.hookEventName: "SubagentStart"` cùng `additionalContext`.
- Không chạm các PreToolUse hooks `block-recursive-agent.js` và `enforce-agent-boundaries.js`.

#### OMP

Thêm `.omp/extensions/project-gate-bootstrap.mjs`:

- Reuse shared context-construction function thay vì tự đọc/copy gate logic.
- Register `before_agent_start`.
- Bỏ qua main agent và tất cả role khác.
- Khi role là `implementer`, trả hidden extension message theo format OMP hiện dùng trong `workflow-bootstrap-reminder.mjs`.
- Không tái hiện model routing trong extension; injected `.omp/AGENTS.md` vẫn chọn route theo model thực của child.

Wire extension mới trong `.omp/config.yml`, cạnh boundary guard và workflow bootstrap reminder.

### T3 — Contracts, dispatch, và observability

Cập nhật canonical instructions:

- `CONTEXT_GATE.md`: mô tả rằng runtime bootstrap có thể inject authoritative gate; field `project_gate_bootstrap` là runtime evidence bổ sung, không thay thế preflight/deeper-instruction resolution.
- `implementer.md`: thêm thứ tự tiêu thụ injected gate và định dạng `skill_decisions` trong handoff.
- `DISPATCH_CONTRACT.md`: thêm `skill_suggestions` advisory vào self-contained state snapshot. Orchestrator phải nêu rationale cụ thể thay vì gửi một list skill không giải thích.
- `RUNTIME_CONTRACT.md`: ghi cách lưu bootstrap evidence/fallback warning trong raw/additional context mà không thay đổi transition/approval semantics hiện hành.
- `.agents/RUNTIME_COMPATIBILITY.md` và manifest: thêm public hook assumptions, static-vs-provider-backed boundary và thời điểm phải re-probe sau runtime upgrade.

Không tạo `mandatory_skill_paths` mặc định. Skills chỉ thành constraint khi trực tiếp do người dùng hoặc approved scope yêu cầu.

### T4 — Static validators và regression tests

Thêm các tests sau:

1. `.agents/tests/project-gate-bootstrap.test.mjs`
   - runtime -> gate mapping đúng;
   - đúng content và SHA-256 được inject;
   - non-implementer không nhận injected context;
   - invalid/missing root hoặc gate trả fallback an toàn;
   - Codex không inject gate Claude và ngược lại;
   - path traversal/symlink ngoài repository root bị từ chối trước khi đọc.
2. `.omp/extensions/project-gate-bootstrap.test.mjs`
   - extension chỉ register một `before_agent_start` handler;
   - main/non-implementer bị bỏ qua;
   - child implementer nhận hidden bootstrap message;
   - fallback không làm extension throw.
3. Python regression tests cho `validate_agent_contracts.py` và `audit_runtime_compatibility.py`
   - fail nếu Codex/Claude bỏ SubagentStart wiring;
   - fail nếu OMP config không load extension;
   - fail nếu bootstrap bị mở rộng vô tình sang mọi role;
   - fail nếu runtime/gate path contract drift.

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
- Xác nhận bootstrap xuất hiện trước task body.
- Xác nhận gate path/SHA khớp file workspace.
- Xác nhận implementer nhận suggestions như advisory và ghi `skill_decisions`.
- Xác nhận hook fallback không chặn child và không thay đổi permission/approval flow.

## Acceptance criteria

- Mỗi runtime hỗ trợ inject canonical gate vào child `implementer` qua lifecycle hook của chính runtime.
- Codex, Claude và OMP không inject nhầm filename contract của nhau.
- OMP giữ nguyên strict model-specific routing trong `.omp/AGENTS.md`.
- Bootstrap không inject cho non-implementer trong V1.
- Hook failure/missing gate tạo fallback observability, không chặn tool hoặc tạo session state mới.
- `skill_suggestions` đến từ orchestrator, có rationale, và không biến thành mandatory list mặc định.
- Implementer trả `skill_decisions` để review quyết định load/skip/discover skills.
- CI static checks và direct unit tests pass; manual probes xác nhận delivery thực tế đến child contexts.

## Rollout và rollback

Rollout theo một PR, vì ba adapter dùng một shared bootstrap contract và thay đổi từng runtime riêng lẻ sẽ tạo parity drift. Nếu một runtime không hỗ trợ injection như expected, giữ các adapter còn lại và disable riêng adapter đó bằng cách gỡ hook/extension registration; canonical gate và preflight hiện có vẫn là fallback.

Rollback chỉ cần gỡ `SubagentStart` entries/OMP extension registration và các file bootstrap liên quan. Không có state, data migration, dependency hay project rule source bị thay đổi nên rollback không cần cleanup dữ liệu.

## Rủi ro và giới hạn

- Hook injection chứng minh gate được đưa vào context, không chứng minh model luôn áp dụng chính xác một rule ngữ nghĩa. Existing reviews, compile/static checks và tester verification vẫn giữ vai trò riêng.
- Provider-backed behavior có thể thay đổi theo phiên bản runtime; static tests chỉ bảo vệ repository wiring, vì vậy manual probe là yêu cầu sau runtime upgrade đáng kể.
- Full canonical gate làm context implementer dài hơn. V1 chấp nhận chi phí này để bảo đảm availability; chỉ tối ưu/chia nhỏ nếu runtime measurement chứng minh context pressure là vấn đề thực tế.
- Skill suggestion quality phụ thuộc evidence của orchestrator. `discovered_additionally` và review giúp phát hiện trường hợp suggestion thiếu, nhưng không biến selection thành cơ chế hard block.
