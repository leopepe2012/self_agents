# Portable skill validation — final report

Hoàn tất ngày 2026-10-23 (Asia/Bangkok). User đã cho phép đưa script và skill vào project để dùng lại ở nhiều project. Không stage/commit.

## Delivered bundle

Copy ba file sau sang repo khác, giữ layout:
- [validate_skill.py](../scripts/validate_skill.py)
- [requirements-skill-validation.txt](../scripts/requirements-skill-validation.txt)
- [skill-validation/SKILL.md](../skills/self/skill-validation/SKILL.md)

Script nhận một thư mục skill rõ ràng, đọc SKILL.md UTF-8/CRLF, dùng YAML safe loading, từ chối root key trùng/sai kiểu, kiểm tra field/name/description và TODO scaffold cơ bản. Exit0 valid;exit1 invalid/read error;exit2 usage/missing PyYAML. Không tự cài, không network, không ghi target, không phụ thuộc home Codex hoặc helper repo.

Skill hướng dẫn tạo venv, dùng cùng interpreter cho pip và validation, resolve resource theo vị trí entrypoint, copy bundle và giới hạn kiểm tra. Dependency duy nhất: PyYAML>=6.0,<7.

## Requirement reconciliation

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 CLI/UTF8/exits | completed | VP001/VP003; exact unittest evidence |
| REQ-002 YAML/fields/scaffold | completed | VP001/VP002; safe/duplicate/typed/boundary fixtures |
| REQ-003 portable3files | completed | VP003/VP004; copied root with spaces/Unicode and foreign cwd |
| REQ-004 skill/setup/actual compatibility | completed | VP005 actual4local/upstream commands; reviewed entrypoint |

TASK001..004 completed based on tester evidence and accepted source review.

## Evidence

Local runtime evidence: [.agents/orchestration/runtime/2026-10-23-portable-skill-validation-evidence](../orchestration/runtime/2026-10-23-portable-skill-validation-evidence/).
- [Final tester report](../orchestration/runtime/2026-10-23-portable-skill-validation-evidence/final-test-report.md): executed5 cases,reused0,satisfied5,no gaps.
- [Scoped execution](../orchestration/runtime/2026-10-23-portable-skill-validation-evidence/scoped-execution-evidence.json):4 exact expected/resolved/executed methods,all pass,exit0,matching pre/post snapshots;paired selector validation passed.
- [Actual validation commands](../orchestration/runtime/2026-10-23-portable-skill-validation-evidence/vp005-commands.txt):local script and actual upstream quick_validate.py each run against new skill-validation and unchanged concise-documentation;all4 exit0.
- [Source review](../orchestration/runtime/2026-10-23-portable-skill-validation-evidence/source-review.md):accepted,no actionable findings;independently matching current hashes.

Isolated environment:Python3.12.14/PyYAML6.0.3 under runtime evidence .venv; system Python untouched. The prior concise-documentation files/reports and every preexisting dirty file match baseline hashes. Its historical missing-PyYAML limitation is preserved; this new report records the subsequently available isolated environment and successful upstream run.

## Reuse

At target repo root, after selecting a Python interpreter with pip/venv:
1. Create a private virtual environment and choose its Python.
2. Install dependency from .agents/scripts/requirements-skill-validation.txt into that environment.
3. Run that same Python with .agents/scripts/validate_skill.py and an explicit skill-directory argument.
4. From another cwd use resolved absolute script/requirements paths. See the skill for concrete commands.

## Limits

Verified on Windows. No Linux/POSIX execution, semantic quality/link validation, full schema validation or adversarial resource-exhaustion guarantee. Range dependency is portable setup guidance, not a fully locked reproducible environment. No hook/workflow integration added.

Runtime JSON and raw evidence are Git-ignored local artifacts per current repo convention; production script/requirements/skill/test plus planning/final report are reviewable working-tree files, not yet committed.

Runtime: [2026-10-23-portable-skill-validation.json](../orchestration/runtime/2026-10-23-portable-skill-validation.json).
