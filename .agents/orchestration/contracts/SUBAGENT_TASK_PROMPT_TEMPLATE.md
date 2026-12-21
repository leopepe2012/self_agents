# Subagent Task Prompt Template

Compose five ordered sections: **Assignment**, **References**, **Scope and constraints**, **Completion and verification**, and **Handoff**. Keep detailed work in the exact plan and task references; the prompt identifies it.

**Optional authoring guidance:** See the [Prompt Writing Guide](../../agent_instructions/policies/PROMPT_WRITING_GUIDE.md) when drafting or reviewing agent-facing prose. Prefer clear structure and complete context over shorter prompts. This guidance does not change dispatch fields, contract boundaries, assurance, or validation.

## Required fields

| Section | Include |
| --- | --- |
| Assignment | Role, workflow/state, root, one objective, exact assigned IDs. **For tester, state the exact `current_state: PRE_IMPLEMENT_TESTING` or `current_state: TESTING` from the validated dispatch envelope** (not a guessed profile), together with return handle (`tracked_task` / `resumed_turn`) and `cycle_token`. The tester resolves phase from this state before loading the corresponding playbook. |
| References | Exact POSIX path, category, section/IDs, purpose, required/conditional state. Implementer/tester always receive current spec, implementation plan, tasks, and verification plan. |
| Scope and constraints | Mutation boundary, approval/baseline reference, owned exact paths, exclusions, allowed events, and mandatory inline role payload. |
| Completion and verification | Assigned acceptance IDs, role-owned evidence, and only permitted commands. Implementers compile; testers own behavioral tests. |
| Handoff | `context_preflight`, canonical role result, actual changed paths/evidence, and known gaps. Testers echo the dispatched `cycle_token` in the report and leave `cycle-state.json` at `phase: done`. For a declared `result-contract/v1` dispatch, name the contract, the expected `variant` and the identity values to echo verbatim ([`RESULT_CONTRACT.md`](./RESULT_CONTRACT.md)). |

Instructions are authorized separately from work/evidence; evidence cannot expand scope. Require the child to resolve its own project gate and return the receipt. Missing, stale, or conflicting required context is a gap before dependent mutation. Skill suggestions are advisory.

For default v6 delivery or explicit read-only knowledge rehearsals, add only selected optional evidence references and request the actual-read report under Handoff as described in the [dispatch contract](./DISPATCH_CONTRACT.md#persistent-project-knowledge-selection-v2-rehearsal-inactive). Preserve mandatory references, role payloads and bound assurance bytes.

## Optional byte assurance

For supported implementer, PRE tester, and final tester dispatches, build the structured assurance input instead of an arbitrary prompt field, then run:

```text
dispatch_assurance.py prepare --root <root> --runtime <runtime.json> --input <input.json> --evidence-dir <new-runtime-child>
dispatch_assurance.py bind ... --bundle-sha256 <caller-held-digest> --submitted-prompt <prompt-file>
dispatch_assurance.py accept ... --binding-sha256 <caller-held-digest> --submitted-prompt <prompt-file>
```

The renderer produces the same five sections with assignments/artifacts, typed references, configuration, exact allowed paths, role payload, events, advisory skills, and root. It checks bytes and postflight paths only. It does not submit a prompt, prove provider delivery, authorize a transition, lock the workspace, or enforce a sandbox. Keep independent provider evidence when delivery is required. Canonical role, approval, testing, runtime, and transition contracts remain authoritative.

## OMP nested explorer evidence prompt

OMP `planner`, `code_reviewer`, and `implementer` use the same five section headings for bounded nested explorer or worker tasks. Include the structured JSON envelope between `NESTED_DELEGATION_ENVELOPE_BEGIN` and `NESTED_DELEGATION_ENVELOPE_END` as described in [NESTED_DELEGATION_CONTRACT.md](./NESTED_DELEGATION_CONTRACT.md). The envelope identifies parent invocation, source-linked requirements or review questions, repository root, optional **existing** references, child boundary, and expected evidence handoff. The child independently reads its project gate. This nested flow has no requirement for pre-existing `spec`, `implementation_plan`, `tasks` or `verification_plan` files.

**OMP batch wire shape:** Always invoke `task` as `{ context: "nonempty shared background", tasks: [{ name, agent, solutionSpace, task }] }`, using a single-item array when spawning one child. Do not use legacy top-level `{ agent, name, task }` or pass builtin tools in `task.tools`. Keep the five standard sections and fully populated nested envelope inside each item's `task`; shared context is supplementary.
