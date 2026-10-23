# code_reviewer playbook: project conventions and clean-code discipline

Load this playbook when the repository defines coding/project conventions that apply to the changed files, or when the diff materially diverges from an established local pattern and that divergence can affect correctness, maintainability, consistency, reviewability, or operational safety.

Do not use this playbook to enforce personal taste or generic style preferences that are neither project rules nor tied to a concrete engineering risk.

## Sources of convention

Resolve convention authority in this order:

1. applicable repository/project instruction files and directory-scoped rules;
2. explicit coding standards, review guides, architecture rules, contribution guidance, lint/static-analysis configuration, and project skills;
3. stable conventions demonstrated consistently by neighboring code in the same module when no explicit rule exists;
4. generic clean-code principles only when they expose a concrete maintainability/correctness risk.

For explicit-rule findings, cite the exact rule path and section/heading when available.

A neighboring pattern is evidence of convention, not an absolute rule. Verify that the compared code solves the same kind of problem before declaring a violation.

## Convention rule strength and violation degree

Classify each convention finding by both authority and degree.

`rule_strength`:
- `mandatory`: explicit MUST/required/prohibited rule, enforced architecture boundary, lint/static-analysis rule, security/data rule, or equivalent hard project contract;
- `established`: consistent project/module pattern with strong repository evidence but no explicit mandatory wording;
- `advisory`: clean-code guidance supported by a concrete maintainability or reviewability risk.

`violation_degree`:
- `minor`: localized deviation with limited impact and straightforward remediation;
- `material`: meaningful departure from a mandatory/established convention or clean-code invariant that increases defect, maintenance, consistency, or reviewability risk;
- `severe`: substantial breach of an architecture/safety/contract boundary or a convention failure that undermines the design discipline across the changed scope.

`violation_degree` measures how far the change departs from the applicable convention. It is distinct from finding severity, which measures engineering/runtime impact, and from prevalence, which measures repetition.

Do not create a finding for an `advisory` preference without explaining the actual risk.

## What to review

Check applicable project conventions including:

- architecture/layer/module dependency boundaries;
- package/module placement and ownership;
- naming when it encodes domain meaning or project-specific semantics;
- error/exception/result handling;
- logging, telemetry, sensitive-data handling, and observability conventions;
- validation and null/optional handling patterns;
- transaction/repository/service/controller boundaries;
- dependency injection, lifecycle, and resource ownership;
- configuration and feature-flag patterns;
- API/DTO/domain separation;
- test organization and test naming where changed tests are in scope;
- duplication of business logic that should remain centralized by project rule or established ownership;
- dead code, misleading abstractions, mixed responsibilities, hidden side effects, or excessive branching/complexity when they create a concrete maintenance/correctness risk;
- repository-required documentation/comment conventions under the [canonical concise documentation and comment policy](../policies/CONCISE_DOCUMENTATION.md).

## Repetition and prevalence assessment

Before reporting a convention issue, inspect enough of the changed scope to determine whether it is isolated or repeated.

For every convention finding record:

- `rule_strength`: `mandatory`, `established`, or `advisory`;
- `violation_degree`: `minor`, `material`, or `severe`;
- `occurrence_count`: exact count within the reviewed changed scope when practical; otherwise a conservative lower bound such as `>=4`;
- `prevalence`: `isolated`, `repeated`, or `systemic_in_changed_scope`;
- `representative_positions`: the smallest useful set of locations proving the pattern.

Use:
- `isolated`: one occurrence;
- `repeated`: the same rule is violated in multiple changed locations but not throughout most applicable changed code;
- `systemic_in_changed_scope`: the violation is pervasive across most applicable changed units or appears to come from a repeated implementation pattern/template.

Group repeated violations of the same rule and same remediation pattern into one finding. Do not emit one finding per line/file unless the impacts or fixes are materially different.

## Severity

Use the core `Critical|High|Medium|Low` severity model based on engineering impact, not rule wording or occurrence count alone.

Guidance:

- A mandatory convention that protects security, data integrity, compatibility, transaction correctness, architecture isolation, or operational safety may justify Medium/High/Critical according to actual runtime impact.
- A repeated/systemic mandatory or established-rule violation with meaningful maintenance or defect-propagation risk may justify Medium even when one isolated occurrence would be Low.
- An isolated clean-code/readability issue normally stays Low and must still have a concrete future-failure or maintenance impact.
- Repetition increases blast radius and remediation priority, but must not automatically inflate severity.
- Pure formatting or subjective preference remains non-actionable unless the repository explicitly treats it as a required gate and the current change violates that gate.

## Review output

Use the normal `CR-xxx` finding format. Convention findings must additionally include, within `evidence` or immediately after it:

- `rule_reference`: explicit project rule or representative established-pattern evidence;
- `rule_strength`;
- `violation_degree`;
- `occurrence_count`;
- `prevalence`;
- `representative_positions`.

When several occurrences are grouped, the primary `position` should point to the clearest representative changed line and the evidence should list the remaining representative locations.

Recommend the smallest remediation that restores the applicable convention. For systemic cases, distinguish the currently reviewed violations from broader pre-existing cleanup; do not expand remediation outside the approved change scope without orchestrator approval.
