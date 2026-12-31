# Literal brackets in delivery paths

A Next.js route is a directory name, not a character class. Apply the [bug brief](../../orchestration/runtime/wf_bug_resolving-0f27d1dc7806032fefaec098f06db3c7-evidence/core-input-bug-brief-a4d6fbfddbb6e0ba8a45ef69a24e0ff9ba3310ffea59af3d2a3520812e3b5f1d.md) to `src/app/[id]/page.tsx`, `src/app/[...slug]/page.tsx` and `src/app/[[...slug]]/page.tsx`. Both brackets are ordinary characters, including individually. Never interpret `[id]` as `i` or `d`.

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"AC-1: strict scope, impact identity, trace and unit writable/reuse paths accept exact bracket spellings, existing or not yet created."},
  {"id":"REQ-002","disposition":"change_required","acceptance":"AC-2: exact TARGETS binds the started child only to the named file, never a sibling."},
  {"id":"REQ-003","disposition":"change_required","acceptance":"AC-3: src/app/[id]/page*.tsx binds only existing matches in that literal directory at dispatch."},
  {"id":"REQ-004","disposition":"change_required","acceptance":"AC-4: impact_paths and test_globs match the literal route and its wildcard descendants, not src/app/i/page.tsx. Keep case-sensitive whole-path * and ? semantics including slash crossing."},
  {"id":"REQ-005","disposition":"change_required","acceptance":"AC-5: editing a bracket file changes its PRE file and matching glob fingerprints; editing the i sibling does not."},
  {"id":"REQ-006","disposition":"regression_only","acceptance":"AC-6: retain every other refusal at exactly its current boundary, including for bracket paths."},
  {"id":"REQ-007","disposition":"change_required","acceptance":"AC-7: no approved_scope_not_file for a bracket file; still report it for directories and * or ? entries."}
]}
```

Keep traversal, absolute, drive, backslash, exact `*`/`?`, alias, protected-path, link, control-character, ownership and TARGETS grammar checks where they apply. In particular, do not add runtime protection to impact identity. No pattern language expansion, schema changes or new dependencies. No open questions; implementation requires explicit approval.