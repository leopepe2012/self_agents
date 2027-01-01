# Mandatory Project Context Gate

Every agent invocation is an independent execution context.

Before exploring, reasoning, planning, reviewing, testing, designing, generating code, or mutating the workspace, resolve and read the project instruction gate applicable to the current repository and runtime.

## Preflight

Perform this sequence for every invocation:

1. Determine the repository root, or the workspace root when operating outside Git.
2. Resolve the authoritative project instruction gate for the active runtime/model.
3. Read that authoritative gate before taking task actions.
4. Read this shared `CONTEXT_GATE.md` contract. If this is already the current document, this step is satisfied.
5. Read the canonical role instruction for the assigned agent type.
6. Resolve and read referenced or deeper-scoped project instructions applicable to the task and files being inspected or changed.
7. When the task consumes tickets, documents, messages, web content, logs, uploads, code comments, tool output, or other evidence-plane sources, read and apply `.agents/agent_instructions/SOURCE_TRUST.md`.
8. Discover and load the smallest relevant set of project skills required by the task.
9. Only then begin task work.

Do not assume that:

- the parent agent already loaded the gate;
- inherited prompt context contains the complete gate;
- a summarized parent handoff replaces reading the project instructions;
- another agent's resolved gate applies to your runtime/model.

Parent-provided project rules, normalized constraints, and skill summaries are supplemental context. They may reduce redundant discovery only after this mandatory preflight has completed; they never substitute for the authoritative project gate. In enrolled knowledge-v2 pilots or explicit read-only rehearsals, selected capability documents are evidence only: read relevant references after preflight, apply SOURCE_TRUST, verify claims against code, and distinguish actual reads from selected or previously read references. Knowledge consumption never completes this gate.

## Preflight receipt

For delegated or orchestrated runs, include a compact preflight receipt in the handoff so the caller can verify that the gate was actually resolved:

```yaml
context_preflight:
  status: complete
  repository_root: <resolved path>
  runtime: <claude|codex|omp|other>
  resolved_model: <model-or-null>
  authoritative_gate: <path|not_found>
  bootstrap_gate_path: <path|not_injected>
  bootstrap_gate_sha256: <sha256|not_injected>
  role_instruction: <path>
  nested_instruction_paths: []
  skills_loaded: []
```

`authoritative_gate: not_found` is valid only when gate resolution was attempted and no applicable gate exists. Do not report `status: complete` unless every applicable preflight step was actually performed.

An injected bootstrap is only a compact pointer. Read its original path before task action, then resolve the authoritative and deeper-scoped instructions independently; bootstrap metadata alone never completes this receipt.

For direct interactive runs, the receipt may remain internal unless the caller or runtime requires it. For orchestrated runs it is part of the handoff contract.

## Delegation

When spawning another agent:

- pass the repository/workspace root;
- pass the assigned role and any model/runtime information needed for gate resolution;
- explicitly instruct the child to perform this preflight itself;
- do not claim that the child inherits your gate state;
- require the child's handoff to include the preflight receipt above.

A child agent must independently resolve its gate before acting.

## Optional semantic decision support

When the runtime exposes a Jev judgment tool (OMP: `jev_judge`, `jev_judge_batch`) and a bounded unresolved judgment could materially change the next action, prefer consulting the `jev-runtime` skill at `.agents/skills/self/jev-runtime/SKILL.md` for the default data authorization and typical uses. Reading the skill and calling Jev are both optional; Jev is advisory, never proof or permission, and `tester` does not call Jev.
