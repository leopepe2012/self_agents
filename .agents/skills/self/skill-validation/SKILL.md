---
name: skill-validation
description: Validate one explicit SKILL.md directory structurally before sharing or reusing a skill.
---

# Skill validation

Use this when a skill needs a quick structural check. It validates frontmatter, required fields, supported root keys, and unfinished standalone TODO scaffolds. It does not assess instruction quality, links, or whether the skill will make good decisions.

From this file's directory, `../../../scripts/validate_skill.py` and `../../../scripts/requirements-skill-validation.txt` resolve to the bundled runtime files. For an isolated setup, create a venv, then choose `"<venv>/Scripts/python.exe"` on Windows or `"<venv>/bin/python"` on POSIX:

```powershell
& "<python>" -m venv "<venv>"
```

With the chosen interpreter, set it up once and run the script against one explicit skill directory:

```powershell
& "<python>" -m pip install -r "../../../scripts/requirements-skill-validation.txt"
& "<python>" "../../../scripts/validate_skill.py" "<skill-directory>"
```

Use the same chosen interpreter for both commands. The `../../../scripts/` paths assume the current directory is this `SKILL.md` parent; from another directory, resolve them from this entrypoint and use the resulting absolute paths. The target path is resolved by the caller's current directory. Quote paths with spaces.

Exit `0` means the target is structurally valid. Exit `1` means the target cannot be read or fails validation. Exit `2` means incorrect CLI usage or missing PyYAML setup. Validation reads only the explicit target and never installs dependencies or uses the network.

To reuse it in another repository, copy exactly these three files while preserving the `.agents` layout: this entrypoint, `../../../scripts/validate_skill.py`, and `../../../scripts/requirements-skill-validation.txt`.
