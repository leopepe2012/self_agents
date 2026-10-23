# Portable skill validation specification

Approved source: user request to put script and skill in the project for reuse across projects; bounded approach supplied in dispatch. Authorization covers implementation after this package; no new approval question.

| ID | Required outcome / acceptance |
| --- | --- |
| REQ-001 | A single explicit skill-directory target is checked by `.agents/scripts/validate_skill.py`; UTF-8 LF/CRLF `SKILL.md` with delimited YAML mapping is required. Exit 0 = valid; 1 = invalid/unreadable target; 2 = usage/setup error. Diagnostics are concise and contain no traceback for expected failures. |
| REQ-002 | Safely load full YAML; allow only root keys `name`, `description`, `license`, `allowed-tools`, `metadata`; support nested metadata, reject duplicate root keys and malformed/unsafe/nonmapping YAML. `name`/`description` must be nonblank strings after trimming. Name is lowercase letters/digits/hyphens, at most 64 characters, without leading/trailing/double hyphens. Description is at most 1024 characters, contains no angle brackets, and cannot start with `[TODO:`. Reject standalone `[TODO: ...]` body lines outside code fences using upstream scaffold semantics; ordinary TODO mentions and fenced examples pass. |
| REQ-003 | Runtime bundle consists only of script, `.agents/scripts/requirements-skill-validation.txt` (`PyYAML>=6.0,<7`), and `.agents/skills/self/skill-validation/SKILL.md`. Copy these preserving layout into any repo; invoke the script by explicit path from any working directory, targeting any explicit skill directory. No Codex-home/repository-policy dependency, validation-time network access or automatic installation. |
| REQ-004 | New skill explains trigger, dependency setup with the chosen Python, path resolution relative to its own location (`../../../scripts/`), single-target invocation, exit meanings, copying the three files, and structural-validation limits. Both new skill and unchanged concise-documentation pass local and actual upstream validators in an isolated environment. |

Verified evidence: local `validate_agent_contracts.py:parse_frontmatter` extracts regex fields and cannot provide YAML validation; existing tests use stdlib unittest; upstream `skill-creator/scripts/quick_validate.py` uses PyYAML and the allowed keys/rules above but does not reject blanks/duplicate root keys or consistently handle file/setup errors. Adapt behavior, do not blindly vendor it.

Scope excludes semantic quality/link checking, recursive/all-skill scans, global installs, role/contract/hook/map changes, and edits to concise-documentation or its completed report. No blocking questions. Delivery evidence must distinguish local results from actual upstream runs.
