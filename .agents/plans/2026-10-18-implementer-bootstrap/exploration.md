# T0 exploration — implementer project-gate bootstrap

Ngày kiểm tra: 2026-10-18  
Workspace: `F:/CodeSource/self_agents`  
Phạm vi: đọc và xác minh contract/runtime; không bật hook production, không sửa test/production code, không chạy provider-backed spawn.

## Preflight

```yaml
context_preflight:
  status: complete
  repository_root: F:/CodeSource/self_agents
  runtime: codex
  resolved_model: gpt-5.6-luna
  role: explorer
  authoritative_gate: .codex/AGENTS.md
  role_instruction: .agents/agent_instructions/explorer.md
  shared_constraints:
    - .agents/agent_instructions/CONTEXT_GATE.md
    - .agents/agent_instructions/SOURCE_TRUST.md
  nested_instruction_paths: []
  skills_loaded: []
  skill_suggestions: []
```

Đã đọc toàn bộ `explorer.md`, `CONTEXT_GATE.md`, `SOURCE_TRUST.md` và `.codex/AGENTS.md` trước khi đọc các file khác. Không có `AGENTS.md` sâu hơn trong checkout. Các file `.claude/CLAUDE.md` và `.omp/AGENTS.md` là gate riêng theo runtime; không dùng chúng thay cho gate của Codex trong preflight này.

## Skill-map và dangling SessionStart

- `.codex/hooks.json` và `.claude/settings.json` hiện gọi
  `.agents/skills/self/skills-discovery/scripts/build_skill_map.py`.
- Cả thư mục `.agents/skills/self/skills-discovery/` và script đều không tồn tại.
- `.agents/skills/skill-map.md` vẫn tồn tại trong máy nhưng bị ignore bởi dòng đầu của `.gitignore`, không được Git quản lý và không có lịch sử Git hiện tại. File có khoảng 95 KB, mốc sửa cuối 2026-10-09, gồm 209 dòng skill (54 `project`, 9 `user`, 145 `plugin-cache`), trong khi checkout hiện có 51 `SKILL.md`. Đây là snapshot hữu ích để tham khảo, không phải nguồn authoritative hay bằng chứng map còn mới.
- Git history xác nhận generator bị xóa có chủ đích trong commit `9cf6b13` (`feat(omp): Remove unused skill-discovery`), gồm `SKILL.md`, `build_skill_map.py`, test và OMP extension. Các SessionStart entries không được xóa cùng commit nên đang dangling.
- Quyết định T0 nhỏ nhất: **gỡ hai SessionStart commands dangling**, không khôi phục generator cũ. Tài liệu hóa `.agents/skills/**/SKILL.md` và runtime catalogs là nguồn discovery hiện hành; map ignored nếu còn xuất hiện chỉ là cache/snapshot advisory. Nếu sau này cần map, phải thêm generator mới có contract/version và test riêng, không trỏ lại commit đã xóa.
- Validator hiện chỉ kiểm tra `SessionStart` là list không rỗng (`audit_runtime_compatibility.py:241-247`), chưa kiểm tra command target tồn tại. Sau khi gỡ hook, validator phải được sửa để kiểm tra contract mới hoặc không yêu cầu SessionStart skill-map; nên có regression fixture phát hiện target file thiếu nếu một command nội bộ lại được thêm.

## Runtime đã cài và mức xác minh

```text
Codex: codex-cli 0.153.2  (C:\Users\leope\AppData\Local\Programs\OpenAI\Codex\bin\codex.exe)
Claude Code: 2.1.296      (C:\Users\leope\.local\bin\claude.exe)
OMP: omp/18.11.3, Bun 1.4.3 (C:\Users\leope\AppData\Local\omp\omp.exe)
```

Help của cả ba binary xác nhận command/agent options, nhưng không đủ mô tả hook payload. Không có source bundle local để đối chiếu. Vì vậy các capability dưới đây được chia thành docs/source evidence và provider-backed delivery; trạng thái delivery thực tế vẫn là `not_verified` cho cả ba runtime. Không được dùng static config pass để kết luận child đã nhận context.

## Protocol và root mapping đã xác minh từ docs/source

### Codex

- `SubagentStart` matcher chạy trên `agent_type`; payload có `agent_type`, `cwd`, `model` cùng các trường phiên/turn.
- JSON stdout nên dùng:

  ```json
  {
    "hookSpecificOutput": {
      "hookEventName": "SubagentStart",
      "additionalContext": "..."
    }
  }
  ```

  `additionalContext` được đưa vào developer context của child. `continue: false` không phải cơ chế chặn child cho event này.
- Hook command chạy với session `cwd`; không được tự suy luận child root từ cwd của process/module. Resolver nên đọc `cwd` từ payload và chạy Git root discovery trong chính cwd đó. Worktree root của child là checkout cần dùng; không dùng Git common directory/main checkout.
- Kích thước output có giới hạn mặc định khoảng 2.500 tokens. Output lớn có thể bị ghi ra `hook_outputs/...` và model chỉ nhận preview đầu-cuối + path; nếu hook không ghi được file thì preview bị truncate. `additionalContextLimit` dương có thể đặt ngưỡng; `0` cho phép truyền trực tiếp toàn bộ nhưng chỉ an toàn khi script đã có hard cap output.
- Hệ quả: không coi việc đọc nguyên văn toàn bộ `.codex/AGENTS.md` (hiện khoảng 11.212 bytes/1.355 words) là payload luôn được inject trọn vẹn. V1 nên emit bootstrap pointer/summary ngắn có path, root, hash, thứ tự đọc và yêu cầu child mở file; nếu muốn emit full content phải có cap đo được và test oversized behavior.

Nguồn chính: [Codex hooks](https://learn.chatgpt.com/docs/hooks) (trang developers redirect hiện tại).

### Claude Code

- `SubagentStart` chạy khi Claude spawn/resume subagent và khi agent team nhận message; `agent_type` là custom agent `name` trong frontmatter (ví dụ `implementer`), không suy từ tên file.
- Output JSON dùng cùng shape `hookSpecificOutput.hookEventName = "SubagentStart"` và `additionalContext`; context được chèn trước prompt đầu tiên của child.
- Input có `cwd`. `cwd` theo worktree/child checkout; `${CLAUDE_PROJECT_DIR}` là project root của main session. Do đó command có thể dùng `${CLAUDE_PROJECT_DIR}` để locate shared adapter, nhưng adapter phải resolve/read gate theo `cwd` từ payload. Không dùng `${CLAUDE_PROJECT_DIR}` làm gate root trong child worktree.
- Claude có giới hạn context hook khoảng 10.000 characters; output lớn sẽ được ghi vào session directory và child chỉ nhận path + preview khoảng 2.000 characters. Full `CLAUDE.md` hiện khoảng 14.437 bytes/1.782 words, nên cũng cần bootstrap summary/pointer hoặc cap rõ ràng.
- Runtime có behavior copy/dedupe cho SubagentStart và có thể inject lại sau auto-compaction. Không cần tự dựng latch cho Claude trong V1; chỉ cần đảm bảo mỗi event trả protocol hợp lệ và không giả định copy là authoritative preflight.

Nguồn chính: [Claude Code hooks](https://code.claude.com/docs/en/hooks) (trang docs.anthropic.com redirect hiện tại).

### OMP

- Local config dùng ESM extension factory; extension hiện hành `workflow-bootstrap-reminder.mjs` register `before_agent_start` và trả `{message: ...}`. Đây là shape tương thích với OMP hiện tại.
- OMP context/source hiện có `ctx.cwd` và `ctx.agent` gồm `kind`, `id`, `name`, `depth`, `parentId`; child custom agent có thể nhận diện bằng `ctx.agent.name === "implementer"`, còn main agent có `kind === "main"`.
- `before_agent_start` là prompt-policy event trước một batch prompt, không phải một spawn notification duy nhất. Nó có thể chạy nhiều lần cho prompt/batch và có thể re-enter khi system prompt base thay đổi; handler trả `systemPrompt` là replacement, còn `message` được tích lũy. Vì vậy chưa có bằng chứng local/provider cho claim “một latch trong factory luôn đúng một lần mỗi child”. Module/factory scope, child rebind và behavior sau compaction phải được probe trước khi đóng thành invariant.
- OMP source hiện cũng có `before_subagent_spawn` với `agent`/`invocationKind`/`modelRole`/`spawnKey`, nhưng đây là event ở parent trước khi spawn và không thay thế child `before_agent_start` cho việc inject context. Có thể dùng cho diagnostics sau này, không cần thêm vào V1.
- OMP task docs xác nhận task `agent` là agent type; non-isolated task thường giữ parent cwd, isolated task chạy workspace riêng. Adapter phải luôn lấy `ctx.cwd` của session đang xử lý, không lấy main checkout. OMP native `.omp/AGENTS.md` tiếp tục làm nơi model-sensitive route sang `CLAUDE.md`/`AGENTS.md`; extension không nên lặp lại routing.
- Docs/source được đọc từ upstream `main`, trong khi binary là 18.11.3. Các field/event trên là evidence để thiết kế probe, chưa phải invariant CI cho local binary nếu chưa có provider-free/runtime probe.

Nguồn chính: [OMP extensions](https://github.com/can1357/oh-my-pi/blob/main/docs/extensions.md), [OMP task tool](https://github.com/can1357/oh-my-pi/blob/main/docs/tools/task.md), và source `packages/coding-agent/src/extensibility/types.ts`/`runner.ts` trên upstream. Cần ghi rõ upstream-vs-installed version trong compatibility manifest.

## Điều chỉnh bắt buộc cho plan trước khi wire

1. Thay wording “inject nguyên văn bootstrap gate” bằng contract có giới hạn: context bắt buộc phải là payload nhỏ, có `repository_root`, `runtime`, `role`, `bootstrap_gate_path`, hash và câu lệnh đọc gate trước hành động; full gate chỉ là tối ưu khi kích thước dưới hard cap. Metadata/hash không chứng minh child đã đọc references/deeper instructions.
2. Tách `adapter_script_root` và `target_workspace_root`: Codex/Claude command locate shared script từ project/config root đã biết; resolver dùng `cwd` payload. OMP dùng `ctx.cwd`. Test hook cwd khác child cwd, nested cwd, worktree và path có khoảng trắng.
3. Giữ `fallback` fail-soft khi implementer đã xác nhận nhưng gate/root không resolve được; unknown/malformed role chỉ diagnostic và không inject implementer instructions. Không trộn diagnostics vào stdout JSON.
4. Để OMP latch là `not_verified` cho đến provider-free/local runtime probe. Nếu chưa chứng minh được one-shot scope, adapter nên return deterministic compact bootstrap on each accepted `before_agent_start` event hoặc dùng marker/dedupe contract đã được source/runtime chứng minh; không đóng đinh `let injected = false` như CI invariant chỉ dựa trên extension factory.
5. Claude không cần custom inject-once latch vì runtime đã định nghĩa SubagentStart copy/dedupe và reinjection sau compaction; adapter chỉ chịu trách nhiệm protocol/context cap.
6. T0 có thể kết thúc an toàn với trạng thái `verified` cho static protocol/docs, `not_verified` cho provider delivery, và `deferred` cho temporary provider probes. Tester sở hữu provider probes; production hook registration chưa được bật trong lượt exploration này.

## References trong checkout

- `.codex/hooks.json` — dangling SessionStart, chưa có `SubagentStart`.
- `.claude/settings.json` — dangling SessionStart; các `PreToolUse` guards hiện có phải giữ nguyên.
- `.omp/config.yml` — chỉ load `enforce-agent-boundaries.mjs` và `workflow-bootstrap-reminder.mjs`.
- `.omp/extensions/workflow-bootstrap-reminder.mjs` — top-level-only `before_agent_start` reminder hiện tại; không phải implementer gate.
- `.agents/RUNTIME_COMPATIBILITY.md`, `.agents/runtime-compatibility.json` — static/live audit boundary và assumptions cần cập nhật sau implementation.
- `.agents/scripts/audit_runtime_compatibility.py:241-247` — validator hiện đang yêu cầu SessionStart thay vì kiểm tra target tồn tại/contract mới.

