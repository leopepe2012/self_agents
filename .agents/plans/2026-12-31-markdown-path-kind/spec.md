# External writer ownership of `test_*.md`

The [bug brief](../../orchestration/runtime/wf_bug_resolving-868039aab5cb7772545945c42c0d442a-evidence/core-input-bug-brief-acbca3b0849d6742afa84e0c8a2b1d2bcdb577b082265c0c42b54de757038e41.md) records the user's decision: a `test_` prefix alone does not make a Markdown document a test. Apply this only to external OMP `TARGETS:` declarations.

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"AC-1: Outside plan and test locations, a test_ basename ending in .md is production unless it contains .test. or .spec. Match case-insensitively. With no workflow running, admit implementer and worker; refuse tester with wrong path kind."},
  {"id":"REQ-002","disposition":"regression_only","acceptance":"AC-2–5: Keep test, tests, __tests__, spec and specs path segments, .test. and .spec. filename markers, and non-Markdown test_ names as tests. The .agents/plans/ prefix still takes precedence."},
  {"id":"REQ-003","disposition":"change_required","acceptance":"AC-6–7: Apply the same rule to each glob match. Admit all-production matches, refuse a mixed batch whole. A started implementer can write only the exact declaration or the files matched at dispatch."}
]}
```

Only the final `.md` suffix qualifies, not `.markdown`, `.mdx` or `.md.py`. Leave `staticTarget`, managed v6 ownership, workflow conflicts, declaration grammar and other guards unchanged. No open questions. Explicit approval precedes test or production edits.
