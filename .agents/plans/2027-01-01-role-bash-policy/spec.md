# OMP bash permissions by role

Change rights by editing one file and restarting OMP. The user settled the design on 2027-01-01: `inspect` includes all view tools and CodeGraph. Proposed, pending approval.

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"Ship .omp/bash-policy.json with planner, worker and code_reviewer at inspect; implementer and tester at full. Only these five keys; reviewer accepts inspect only. Snapshot once per process including absence. Missing, unreadable, malformed, incomplete, extra role or invalid level means whole-file e29a0f1 rights and a visible main startup warning."},
  {"id":"REQ-002","disposition":"change_required","acceptance":"Live external TARGETS writers accept codegraph (existing literal explore only), inspect (also Git and views below) or full (ordinary external tester bash). Bridge denial, identity, admission recheck and runtime protections remain. Shipped settings must lose no existing allow, including literal queries mentioning runtime paths."},
  {"id":"REQ-003","disposition":"change_required","acceptance":"A depth-one code_reviewer, including managed review, keeps all existing Git and pwd accepts regardless of fields, and gains views and CodeGraph under inspect without a pin. Fallback grants only the existing accepts."},
  {"id":"REQ-004","disposition":"change_required","acceptance":"Bash policy refusals name role, effective level, .omp/bash-policy.json and remedy; warn on fallback. Give CodeGraph syntax only for commands starting with mcp__codegraph_explore. Document rights and restart."}
]}
```

**Inspect:** one literal Git inspection, `cat`, `head`, `tail`, `ls`, `wc`, `grep`, `rg`, `pwd` or CodeGraph. Allow normal view options and paths outside the checkout; refuse composition, redirection, build commands and the dangerous options in [the plan](implementation-plan.md). Accept null fields, string `i`, finite `timeout`, false `pty`/`async` and `cwd` resolving inside the checkout; no other non-null fields. Legacy reviewer accepts come first: `git diff --output=x` and `git grep -Osh x` still pass. Report this gap; do not fix it here.

No change to main, managed writers, nested agents, direct MCP, edit/write authority or `.claude/hooks`. Full is not file confinement. No extra knobs, modes or logging. Leave `.omp/config.yml` alone; no merge, push or OMP restart.
