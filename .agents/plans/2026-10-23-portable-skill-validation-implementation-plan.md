# Portable skill validation implementation plan

Implements [spec](2026-10-23-portable-skill-validation-spec.md); sequencing belongs to [tasks](2026-10-23-portable-skill-validation-tasks.md), checks to [verification plan](2026-10-23-portable-skill-validation-verification-plan.md).

| ID | Action / target | Intended result | Requirements |
| --- | --- | --- | --- |
| CHG-001 | Create `.agents/scripts/validate_skill.py` | Self-contained single-target Python CLI; UTF-8/universal-newline file reading, anchored frontmatter delimiters, PyYAML safe loading with duplicate root-key rejection, structural/scaffold rules, deterministic exits and clean expected-failure diagnostics. No imports from repository helpers or Codex home. | REQ-001, REQ-002, REQ-003 |
| CHG-002 | Create `.agents/scripts/requirements-skill-validation.txt` | Explicit `PyYAML>=6.0,<7`; dependency installed only by the operator/setup step into their chosen environment. | REQ-003 |
| CHG-003 | Create `.agents/skills/self/skill-validation/SKILL.md` | Concise portable entrypoint matching REQ-004; relative resource links and concrete invocation/setup examples with quoted paths, independent of caller cwd. | REQ-003, REQ-004 |
| CHG-004 | Create `.agents/tests/test_validate_skill.py` (tester ownership) | Four compatible behavioral groups: accepted YAML, invalid input/scaffold, CLI/setup failures, copied-bundle portability. Temporary fixtures only; subprocess assertions check exit/diagnostic/no traceback. | REQ-001, REQ-002, REQ-003, REQ-004 |

Keep optional field values unconstrained beyond safe YAML and root-key policy; required strings are checked after trimming. Treat empty/nonstring/mixed/unhashable root keys and typed required values as invalid input without sorting/type crashes. Safe loading must reject unsafe constructors; root duplicates cannot silently overwrite. Body fence handling follows inspected upstream semantics, not a general Markdown lint framework.

The validation command reads targets only and never installs dependencies. Setup guidance names the chosen interpreter for pip and execution. New runtime capability needs no consumer/config/export changes beyond its skill; do not connect it to hooks, workflows or catalogs.

Rollout: create the three runtime files and test artifact, compile-check the Python, then focused tester evidence and changed-code review. Remove only these new scoped artifacts to roll back; preserve existing dirty files. Baseline: `.agents/orchestration/runtime/2026-10-23-portable-skill-validation-evidence/baseline.json`. No system Python changes; bundled Python supports an isolated venv for authorized dependency setup.
