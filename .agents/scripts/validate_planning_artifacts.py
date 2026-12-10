#!/usr/bin/env python3
"""Optional, read-only ID/reference check for a four-file planning package.

Versioned owner declarations (planning_trace_version: 1) use the same
canonical trace projection as activation-plan. This CLI does not approve
scope, check a native claim, or authorize any mutation.

Example:
  python .agents/scripts/validate_planning_artifacts.py \
    --spec spec.md --implementation-plan implementation-plan.md \
    --tasks tasks.md --verification-plan verification-plan.md

Use --profile legacy for an approved/supplied/historical package with existing
IDs; legacy mode checks readability only. This is not an approval/readiness gate,
and it intentionally does not parse Markdown headings or assess plan quality.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

OWNERS = {
    "REQ": "spec", "CHG": "implementation_plan", "TASK": "tasks",
    "VP": "verification_plan", "DEC": "implementation_plan",
}
ID_TOKEN = re.compile(r"(?<![\w-])(REQ|CHG|TASK|VP|DEC)-([A-Za-z0-9]+)(?![\w-])")
RATIONALE = re.compile(r"(?im)^[ \t]*(?:zero_obligation_rationale|zero-obligation rationale)[ \t]*:[ \t]*(.+?)[ \t]*$")


def validate(files: dict[str, str], *, profile: str = "new") -> list[str]:
    """Return deterministic errors; legacy artifacts are intentionally untouched."""
    if profile not in {"new", "legacy"}:
        return [f"unknown profile: {profile}"]
    if profile == "legacy":
        return []

    # Share the runtime trace validator for explicitly versioned packages.
    # Do not demand redundant prose REQ mentions when an accountable task
    # already traces via exact CHG/VP edges.
    from knowledge_plan_trace import projection
    from check_knowledge_targets import CheckError
    try:
        trace = projection({name: value.encode("utf-8") for name, value in files.items()})
    except (CheckError,ValueError,UnicodeError) as exc:
        return [str(exc)]
    if trace is not None:
        from knowledge_stage_evidence import parse_preparation_declaration
        try:
            parse_preparation_declaration(files["implementation_plan"].encode("utf-8"),projection=True)
        except (CheckError,ValueError) as exc:
            return [f"implementation_plan: {exc}"]
        return []

    found: dict[str, dict[str, set[str]]] = {}
    errors: list[str] = []
    for name, contents in files.items():
        found[name] = {kind: set() for kind in OWNERS}
        for match in ID_TOKEN.finditer(contents):
            kind, digits = match.groups()
            token = f"{kind}-{digits}"
            if len(digits) != 3 or not digits.isdigit() or digits == "000":
                errors.append(f"{name}: invalid canonical ID {token} (expected {kind}-NNN, 001-999)")
            else:
                found[name][kind].add(token)

    # Intentionally shallow: a mention in the owning artifact counts as an ID.
    # Semantic definition/completeness remains an orchestrator review concern.
    for kind, owner in OWNERS.items():
        definitions = found[owner][kind]
        for name, by_type in found.items():
            for token in sorted(by_type[kind] - definitions):
                errors.append(f"{name}: unresolved {token} (not found in {owner})")

    for kind in ("REQ", "CHG", "TASK"):
        owner = OWNERS[kind]
        if not found[owner][kind]:
            errors.append(f"{owner}: missing {kind}-NNN ID")
    for name in ("implementation_plan", "tasks"):
        if not found[name]["REQ"]:
            errors.append(f"{name}: missing REQ-NNN requirement reference")

    if not found["verification_plan"]["VP"]:
        rationale = RATIONALE.search(files["verification_plan"])
        value = rationale.group(1).strip(' \t\'"') if rationale else ""
        if not value or value.lower() in {"null", "none", "~", "<string or null>"}:
            errors.append("verification_plan: missing VP-NNN case or explicit zero_obligation_rationale")
    # Shape only; exact proposed scope is checked by activation-plan.
    from knowledge_stage_evidence import parse_preparation_declaration
    from check_knowledge_targets import CheckError
    try:
        parse_preparation_declaration(files["implementation_plan"].encode("utf-8"),projection=True)
    except (CheckError,ValueError) as exc:
        errors.append(f"implementation_plan: {exc}")
    return sorted(set(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("spec", "implementation-plan", "tasks", "verification-plan"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--profile", choices=("new", "legacy"), default="new",
                        help="new: versioned trace or canonical ID checks; legacy: readability only (no approval)")
    args = parser.parse_args()
    paths = {
        "spec": args.spec,
        "implementation_plan": args.implementation_plan,
        "tasks": args.tasks,
        "verification_plan": args.verification_plan,
    }
    contents: dict[str, str] = {}
    for name, path in paths.items():
        try:
            contents[name] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            parser.error(f"{name}: cannot read {path}: {exc}")
    errors = validate(contents, profile=args.profile)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(f"Planning artifact references OK ({args.profile} profile; no semantic readiness assessment).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
