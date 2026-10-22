# Dispatch assurance patch — final report

Completed on 2026-10-23 (Asia/Bangkok). The authorized patch is implemented in English, verified with fresh exact-method evidence, and accepted after independent review and remediation. No stage or commit was performed.

## Delivered behavior

- `.agents/scripts/dispatch_assurance.py`: one standard-library local CLI with `prepare`, `bind`, `accept`; legacy validator unchanged.
- Structured dispatch and reference input drives a deterministic five-section prompt. Active context/config/runtime bytes are frozen; inactive conditional references need no file.
- Caller-held bundle/binding hashes and exact prompt byte comparison detect changed context or payload before acceptance.
- Role receipt and successful role result checks bind the handoff to the dispatch. Exact approved-path comparison detects observed added/modified/deleted tracked and nonignored files while preserving untouched pre-existing dirty bytes.
- Required unavailable controls reject; advisory controls/skills remain advisory. All responses keep `dispatch_authorized: false`.
- Three active dispatch documents updated; prompt template reduced from156 to27 lines. Pre-edit bytes, hashes and trace retained under `.agents/backups/2026-10-22-dispatch-assurance/`.

## Requirement reconciliation

| Requirement | Status | Evidence |
| --- | --- | --- |
| REQ-001 structured input/render | completed | VP001, cycle3 assurance rerun; compact template and module |
| REQ-002 frozen context and anchors | completed | VP002, cycle3 assurance rerun and current matching snapshots |
| REQ-003 bound result/receipt and scope | completed | VP003/004; CR001-003 closed in re-review |
| REQ-004 baseline/path/output checks | completed | VP004 temp-Git delta assertions, protected-path checks, final boundary audit; Windows link-execution limitation below |
| REQ-005 controls/source authority | completed | VP001/004 typed controls and required instruction checks; authorization remains false |
| REQ-006 compatibility/compactness/archive | completed | Nine exact legacy methods, VP006 static/reference/archive checks and protected baseline hashes |
| REQ-007 bounded fresh verification/honest claims | completed | Six assurance plus nine legacy exact methods passed, paired selector gates, local CLI roundtrip; optional VP007 explicitly deferred |

TASK001-004 and TASK006 completed. TASK005 was optional and intentionally deferred: no provider delivery trace was selected. Original task checkboxes remain historical coordination text; runtime and this report record the evidence-backed final disposition.

## Verification and review

Final tester report: `.agents/orchestration/runtime/2026-10-22-dispatch-assurance-cycle3-test-report.md`.
Fresh assurance evidence: `2026-10-22-dispatch-assurance-cycle3-assurance-rerun1-evidence.json`; legacy evidence: `2026-10-22-dispatch-assurance-cycle3-legacy-evidence.json` in the same runtime directory. Both have exit0, exact expected/resolved/executed IDs and matching pre/post snapshots. No prior passing evidence was substituted for final execution.

VP006 static checks: `2026-10-22-dispatch-assurance-cycle3-vp006-static-checks.json` records successful workflow/runtime/agent/scope and four-plan reference validators, scoped whitespace checks, archive byte hashes, protected legacy/config hashes. Final boundary audit: `2026-10-22-dispatch-assurance-final-boundary-audit.json`; no unexpected paths. Existing `.omp/config.yml`, legacy validator/tests and V1 history preserved.

Compile evidence: `2026-10-22-dispatch-assurance-remediation-report.md`. Documentation/comment coverage was assessed; the security-sensitive absent-work exception has a focused intent docstring. Re-review: `2026-10-22-dispatch-assurance-review2.md`, no actionable/blocking findings; CR001, CR002 and CR003 closed. Reviewer independently confirmed zero current post-input hash mismatches.

Earlier failures remain historical, including a corrected fixture error in cycle3. The initial cycle1 JSON attempt was overwritten during its fixture repair; that provenance limitation is recorded in cycle1 report. Final accepted cycle3 failed attempt and successful rerun are separate preserved artifacts. Design accounting: PRE20 + first final assessment15 + explicit review regression extension up to10 minutes; execution/rerun time is separate. These are bounded estimates, not a measured productivity claim.

## Limits and deferred verification

The CLI is opt-in and local. It does not intercept native Codex/Claude/OMP spawn calls, submit prompts, authenticate caller/provider identity, prove a child read or understood context, enforce a sandbox, lock the workspace, or attribute concurrent writes. SHA256 anchors detect drift relative to caller-held values and are not signatures. Git administrative data, ignored files and transient reverted writes are outside the observed baseline. Use a serialized caller-controlled window and retain provider trace for delivery claims.

Windows symlink creation failed with WinError1314 in final tests; link/junction runtime coverage is incomplete even though ancestor/reparse checks were reviewed. VP007 provider pilot is deferred, with no delivery/enforcement/time-savings claim. No dependency, hook/config rewrite, generic schema framework or broad test suite was added.
