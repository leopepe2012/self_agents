---
name: concise-documentation
description: Write, shorten, or review code documentation and intent comments while preserving required contracts, risks, and project-specific conventions.
---

# Concise documentation

Use this skill for code-adjacent documentation or comments. The mandatory [canonical policy](../../../agent_instructions/policies/CONCISE_DOCUMENTATION.md) controls required context; this skill helps apply it.

1. Read applicable project and directory rules first. Then inspect relevant skill metadata, build/checker configuration, and nearby examples for the target stack.
2. Does the change alter a contract, invariant, safety boundary, side effect, compatibility, or operational behavior? If yes, keep the fact that a reader needs. If the reason is unknown, state the known contract without inventing one.
3. Is the context already correct in an authoritative nearby location? Reference it instead of duplicating it. Otherwise, put the fact where readers need it and update stale copies.
4. Remove wording that only narrates visible syntax. Preserve required tags, safety facts, and tool-specific conventions. Report a missing or conflicting mandatory rule or unavailable checker.

Examples:

- Python: Bad: `# Increment retry count` before `retries += 1`. Remove it. Good: explain a non-obvious authorization boundary when the rule is not otherwise visible.
- Java: If local rules permit, remove `/** Returns active users. */` on `List<User> activeUsers()` because it repeats the signature. When a summary or tags are mandatory, retain that structure and write the shortest accurate contract. Good: `/** @throws IllegalStateException when removal would leave no owner. */` when that invariant is not evident from the signature.
- TypeScript: Bad: `// Set enabled to true` before `enabled = true`. Remove it. Good: `// Keep the request token through retries so the receiver can de-duplicate.` when retry behavior would otherwise lose that constraint.

Use the project’s required documentation checker when available. Do not automatically install a missing tool or alter setup outside approved scope, and do not claim that an unavailable check passed.
