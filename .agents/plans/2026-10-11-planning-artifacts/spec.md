# Spec

- R1: Planning writes four separate Markdown files: spec, implementation plan, tasks list, verification plan.
- R2: The implementation plan contains implementation guidance and a reference to verification, not the verification plan itself.
- R3: Orchestrator writes a concise final Markdown report organized by requirement, marking completed, not completed, or open.
- R4: Shared workflow instructions and Codex/Claude/OMP summaries stay consistent.

Decisions: preserve current state transitions and runtime schema; use existing artifact/metadata references. Discover project document locations rather than hard-coding a directory. Keep quick planning compact while persisting all four documents. Preserve explicit user no-write constraints. No changes to agent models or permissions.

Goal: reviewable planning artifacts and traceable completion status without duplicated verification content.

- R5: Orchestrator uses the four documents as the framework for dispatch, dependencies, progress, blockers, evidence, resumption, and requirement-based completion.
