# Change trace

This archive maps the pre-edit source sections to the active additions. It is
historical only and is never an active validator input.

## DISPATCH_CONTRACT.md

- `Workflow Dispatch Contract`: retained; additive link to the canonical template.
- `Agent Dispatch Contract`: retained; additive prompt-composition guidance at the top of the section.
- `Implementer / tester artifact reference preflight`: retained; template clarifies that JSON paths remain pure relative file paths and section references remain prompt-only.
- `PRE partition worker dispatch (Stage 3)`: retained; no prompt-policy duplicate added.
- `Child Context Gate Invariant`: retained; template references its existing child-gate receipt requirement.
- `Mutation Boundary Invariant`: retained; template requests the existing descriptor without redefining it.
- `Baseline capture policy`: retained; template references the existing baseline rule without redefining it.
- `Code Generation and Mutation Boundary`: retained; no ownership changes.

## SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md

- `Subagent Dispatch Artifact Guard`: retained; additive link to the canonical template.
- `Dispatch envelope`: retained; additive clarification that artifact fields remain pure relative file paths.
- `Required preflight`: retained; additive separation of prompt references from envelope paths.
- `Validation`: retained; no validator behavior changes.

## New active source

- `SUBAGENT_TASK_PROMPT_TEMPLATE.md`: new; no predecessor. It supplies prompt composition only and links to existing policy owners.

## Restore instructions

Use the archive only as a byte-verified comparison source. After inspecting the
current worktree and dependent links, reverse only this rollout's two scoped
contract additions with a context-checked patch and remove the new template only
when current edits permit it. Verify archive hashes against `MANIFEST.md` and
review the resulting diff. Never copy whole archived files or recursively
restore this archive because either action can overwrite later or unrelated
changes.
