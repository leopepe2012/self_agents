---
name: jev-runtime
description: Use when an agent or orchestrator needs a bounded semantic judgment from Jev, chooses between Jev tools, or handles uncertain results and conservative fallbacks in any compatible agent harness.
---

# Jev runtime decisions

Use Jev for **typed semantic signals**, not execution authorization. This is a portable skill: discover what tools the current harness actually exposes; do not assume OMP APIs exist in another environment. For building TypeSafe integrations, also read the official integration skill, currently mirrored at `.agents/skills/community/typesafe-ai/SKILL.md`.

## Operating loop

1. **Deterministic first:** apply repository facts, explicit policy, freshness checks and permissions. Skip Jev when exact logic already resolves the decision.
2. **Bound context:** give Jev only sanitized, current, verified facts necessary for one human-answerable question. Do not infer missing dependencies or send secrets, cookies, credentials, private-page dumps, or unapproved user data.
3. **Choose a primitive:** `noul` for independent truth conditions, `choice` for mutually exclusive labels, `score` for a rubric, `box` for a target in an explicitly authorized image. Ask a separate Noul for presence when a Choice or Box might have no valid target.
4. **Bundle when appropriate:** independent questions over identical state belong in one batch, but cannot see each other's answers. Never use a batched answer as if it were chain-of-thought reasoning.
5. **Reduce through policy:** preserve raw probabilities and model/usage provenance. Choice confidence indicates distribution concentration, not correctness. Avoid fabricated combined confidence or hard-coded universal thresholds.
6. **Fallback:** on missing evidence, unknowns, stale context, malformed results, cancellation or provider errors, keep the existing deterministic/conservative path; request targeted exploration or deeper reasoning only when necessary.

## Runtime adapters (discover, do not assume)

- OMP in this repository: `jev_judge` (single), `jev_judge_batch` (shared-state), `browser_decide` (sanitized DOM target, no clicks), `jev_image_judge` (explicit experimental PNG/JPEG or Box).
- Other hosts: choose only an installed, authorized TypeSafe SDK/HTTP/MCP adapter; no implicit tool substitution, package install, or API key use.
- The image adapter requires an explicit per-call opt-in, a permitted non-sensitive image up to 3 MB and SDK 0.7.0 on Node 22+. Box produces normalized image coordinates, not browser selectors.
- No Jev output can approve a plan, expand scope, override safety gates, execute browser actions, change workflow state or decide final tests. The orchestrator applies policy, and the tester follows its final plan.

For concrete tool schemas, offline validation and error semantics see `.omp/extensions/jev/README.md`. For current API contracts read https://docs.typesafe.ai/llms.txt. Live API testing requires explicit user permission, a budget and permitted input data.
