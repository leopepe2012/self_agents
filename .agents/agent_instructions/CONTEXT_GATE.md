# Mandatory Project Context Gate

Every agent invocation is an independent execution context.

Before exploring, reasoning, planning, reviewing, testing, designing, generating code, or mutating the workspace, resolve and read the project instruction gate applicable to the current repository and runtime.

## Preflight

1. Determine the repository root, or the workspace root when operating outside Git.
2. Resolve the applicable project instruction file for the active runtime/model.
3. Read that file before taking task actions.
4. Follow every referenced project rule, workflow rule, skill, and nested instruction applicable to the files being inspected or changed.
5. When entering a deeper directory, check for more-specific applicable instruction files before operating there.

Do not assume that:

- the parent agent already loaded the gate;
- inherited prompt context contains the complete gate;
- a summarized parent handoff replaces reading the project instructions;
- another agent's resolved gate applies to your runtime/model.

Parent-provided project rules are supplemental context, not a substitute for loading the authoritative project gate.

## Delegation

When spawning another agent:

- pass the repository/workspace root;
- explicitly instruct the child to perform this preflight itself;
- do not claim that the child inherits your gate state.

A child agent must independently resolve its gate before acting.
