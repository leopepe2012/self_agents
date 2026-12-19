# Concise documentation and comment policy

This is the canonical policy for documentation and intent comments. Apply it with applicable project and directory rules; those rules control required syntax, tags, tooling, and placement.

## Keep the meaning that readers need

Document a changed public API, external/configuration contract, or observable behavior; business rule or domain decision; non-obvious invariant, precondition, state transition, or failure mode; transaction/concurrency/locking/retry/idempotency/distributed-state behavior; security/authorization/privacy/secrets/trust-boundary decision; material side effect or integration dependency; compatibility/migration/rollout/rollback/operational behavior; or complex algorithmic or error-recovery reasoning when it is not evident from the code.

State the contract, intent, constraint, or trade-off supported by available evidence. Do not replace it with a shorter statement that loses a safety, compatibility, data-handling, or operational fact. Do not invent rationale when the evidence only establishes behavior.

Do not add prose that only restates syntax, boilerplate, an obvious private mapping, a trivial accessor, or a self-evident transformation whose contract and invariants did not change. Length alone is never a reason to remove needed context, and a reviewer must not block solely on a preference for longer or shorter wording.

## Place and maintain it deliberately

Keep each fact in one authoritative location. Other locations should reference it when they need to point readers there. When behavior changes, update or remove stale documentation in the same scope; do not leave conflicting statements.

Before writing or shortening documentation:

1. Read applicable project and directory instructions, relevant skill metadata, configuration/build/checker rules, and nearby examples that solve the same problem.
2. Preserve required tags and tool-specific syntax. Do not apply one stack's conventions to another.
3. If mandatory rules conflict or a required checker/tool is unavailable, report the unresolved gap and do not claim it passed, automatically install it, alter setup outside approved scope, or silently drop the rule.

Use concise prose only after these checks. A longer explanation is correct when the contract needs it.

## Capability docs

Enabled projects keep capability docs under `.agents/domain/`. `.agents/domain/index.md` is the single authority for capability metadata; the docs carry none. Load the [project-knowledge skill](../../skills/self/project-knowledge/SKILL.md) before writing one. `documentation_updates` remains the general documentation report.

## Reporting

Implementation handoffs retain `documentation_updates` and `comment_coverage`. Each changed logic unit is `documented`, `commented`, `covered_by_existing_context`, or `not_required`; `not_required` gives a concrete rationale and `covered_by_existing_context` identifies the still-accurate source. Missing required context remains a handoff gap.
