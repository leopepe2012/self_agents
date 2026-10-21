#!/usr/bin/env python3
"""Opt-in PRE verification quality checks for normalized JSON; never parses plan Markdown.

The approved Markdown stays authoritative. Advisory is the default: semantic
minimality/exception judgments always require review; --strict fails on
unambiguous structural errors only. This is not a dispatch/approval gate.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

PRE_ID = re.compile(r"^PRE-O-[0-9]{3,}$")
VALID_ACTIONS = {"reuse": 0, "extend": 1, "create": 2}
MISSING = {"", "none", "null", "n/a", "unknown", "<gap or none>"}


def present(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() not in MISSING


def validate(data: Any, *, dispatch: Any = None, manifest: Any = None,
             profile: str = "new") -> dict[str, Any]:
    """Return errors (deterministic), findings (manual review), and identities."""
    errors: list[str] = []
    findings: list[str] = []
    if profile not in {"new", "legacy"}:
        return {"errors": ["unknown profile"], "findings": [], "obligation_ids": []}
    if not isinstance(data, dict):
        return {"errors": ["plan must be an object"], "findings": [], "obligation_ids": []}
    plan = data.get("verification_plan", data)
    if not isinstance(plan, dict):
        return {"errors": ["verification_plan must be an object"], "findings": [], "obligation_ids": []}
    mappings = plan.get("verification_mapping", [])
    if not isinstance(mappings, list):
        return {"errors": ["verification_mapping must be a list"], "findings": [], "obligation_ids": []}
    cases = plan.get("cases", [])
    if not isinstance(cases, list):
        return {"errors": ["cases must be a list"], "findings": [], "obligation_ids": []}
    policies: dict[str, str] = {}
    for n, case in enumerate(cases, 1):
        if not isinstance(case, dict):
            errors.append(f"cases[{n}]: must be object")
            continue
        cid = case.get("id")
        if present(cid):
            if cid in policies:
                errors.append(f"cases[{n}]: duplicate case ID {cid}")
            policies[cid] = case.get("selection_policy", "always")
        gwt = [k for k in ("given", "when", "then") if k in case]
        if gwt and (len(gwt) != 3 or any(not case[k] or not isinstance(case[k], (str, list)) for k in gwt)):
            errors.append(f"cases[{n}]: optional Given/When/Then must be complete and nonempty")

    approved = data.get("approved_core_ids", plan.get("approved_core_ids"))
    if approved is not None and (not isinstance(approved, list) or
                                any(not present(x) for x in approved) or len(set(approved)) != len(approved)):
        errors.append("approved_core_ids must be a unique nonempty-string list")
        approved = None
    elif approved is None:
        findings.append("approved_core_ids not projected; independent completeness needs review")
    ids: dict[str, dict[str, Any]] = {}
    covered: set[str] = set()
    for n, item in enumerate(mappings, 1):
        if not isinstance(item, dict):
            errors.append(f"mapping[{n}]: must be object")
            continue
        identity = item.get("pre_obligation_id")
        if identity is None:
            identity = f"PRE-LEGACY-{n:03d}"
            if profile == "new":
                findings.append(f"mapping[{n}]: missing stable PRE-O identity")
        elif not isinstance(identity, str) or not PRE_ID.fullmatch(identity):
            errors.append(f"mapping[{n}]: invalid pre_obligation_id")
            continue
        if identity in ids:
            errors.append(f"mapping[{n}]: duplicate PRE obligation {identity}")
            continue
        ids[identity] = item
        refs = item.get("requirement_or_case_ids")
        if not isinstance(refs, list) or not refs or any(not present(x) for x in refs):
            errors.append(f"{identity}: missing approved requirement_or_case_ids")
            refs = []
        else:
            if len(set(refs)) != len(refs):
                errors.append(f"{identity}: duplicate requirement/case references")
            covered.update(refs)
        if not present(item.get("expected_result")):
            errors.append(f"{identity}: missing deterministic expected_result")
        if profile == "new" and not present(item.get("observable_surface")):
            findings.append(f"{identity}: observable_surface needs review")
        if profile == "new" and not present(item.get("source_ref")):
            findings.append(f"{identity}: approved source_ref needs review")
        action = item.get("artifact_action")
        if action not in VALID_ACTIONS:
            errors.append(f"{identity}: invalid artifact_action")
        elif action == "create" and not present(item.get("coverage_gap")):
            (findings if profile == "legacy" else errors).append(
                f"{identity}: create without uncovered coverage_gap")
        if refs and all(ref.startswith("VP-") and policies.get(ref) in {"impact_based", "trigger_based"}
                        for ref in refs) and not (item.get("core_approved") is True and present(item.get("source_ref"))):
            errors.append(f"{identity}: POST-only regression cannot become PRE without independent core approval")
    if approved is not None:
        for ref in approved:
            if ref not in covered:
                errors.append(f"approved core obligation unaccounted for: {ref}")
    if not ids and not present(plan.get("zero_obligation_rationale")):
        errors.append("zero-obligation scope requires zero_obligation_rationale")

    # Optional normalized dispatch assignment: sequential or partitioned. This
    # checks exact atomic PRE IDs; it does not authorize partition dispatch.
    if dispatch is not None:
        if not isinstance(dispatch, dict):
            errors.append("dispatch must be an object")
        else:
            partitions = dispatch.get("partitions")
            if partitions is None:
                groups = [dispatch.get("obligations", [])]
            elif isinstance(partitions, list):
                groups = [p.get("obligations", []) if isinstance(p, dict) else None for p in partitions]
            else:
                groups = [None]
            observed: list[str] = []
            for group in groups:
                if not isinstance(group, list):
                    errors.append("dispatch obligations group must be a list")
                    continue
                for item in group:
                    identity = (item.get("obligation_id", item.get("pre_obligation_id"))
                                if isinstance(item, dict) else item)
                    if not isinstance(identity, str) or not identity:
                        findings.append("dispatch obligation lacks atomic ID; completeness unverified")
                    else:
                        observed.append(identity)
            for identity in set(observed):
                if observed.count(identity) != 1:
                    errors.append(f"dispatch: duplicate obligation assignment {identity}")
                if identity not in ids:
                    errors.append(f"dispatch: unknown obligation {identity}")
            if not any("lacks atomic ID" in f for f in findings):
                for identity in ids:
                    if identity not in observed:
                        errors.append(f"dispatch: missing obligation {identity}")
            if not observed and not ids and not present(plan.get("zero_obligation_rationale")):
                errors.append("dispatch: empty PRE requires zero_obligation_rationale")

    # Optional artifact proposals are explicit metadata, not inferred from
    # method names, test filenames or natural-language scenario text.
    proposals = data.get("artifact_proposals", [])
    if not isinstance(proposals, list):
        errors.append("artifact_proposals must be a list")
        proposals = []
    seen_creates: dict[tuple[str, ...], int] = {}
    for n, item in enumerate(proposals, 1):
        label = f"artifact_proposals[{n}]"
        if not isinstance(item, dict):
            errors.append(f"{label}: must be object")
            continue
        action, refs = item.get("action"), item.get("obligation_ids")
        if action not in VALID_ACTIONS or not isinstance(refs, list) or not refs or any(not isinstance(i, str) for i in refs):
            errors.append(f"{label}: action and nonempty obligation_ids required")
            continue
        if len(refs) != len(set(refs)):
            errors.append(f"{label}: duplicate obligation IDs")
        for identity in refs:
            if identity not in ids:
                errors.append(f"{label}: unknown approved obligation {identity}")
            elif ids[identity].get("artifact_action") in VALID_ACTIONS and (
                VALID_ACTIONS[action] > VALID_ACTIONS[ids[identity]["artifact_action"]]):
                errors.append(f"{label}: {action} exceeds approved artifact_action for {identity}")
        role = item.get("role", "primary_behavior")
        if role not in {"primary_behavior", "direct_component", "supporting_dependency"}:
            errors.append(f"{label}: invalid artifact role")
        if action == "create":
            if role == "supporting_dependency":
                errors.append(f"{label}: incidental supporting-method test creation forbidden")
            if not present(item.get("reason")) or not present(item.get("why_not_reuse_or_extend")):
                (findings if profile == "legacy" else errors).append(
                    f"{label}: create requires reason and why_not_reuse_or_extend")
            key = tuple(sorted(refs))
            seen_creates[key] = seen_creates.get(key, 0) + 1
        if role == "direct_component" and not present(item.get("approved_contract_ref")):
            findings.append(f"{label}: direct component exception needs approved contract/risk review")
        path = item.get("path")
        if path is not None and (not isinstance(path, str) or not path or "\\" in path or
                                 PurePosixPath(path).is_absolute() or
                                 any(x in {"", ".", ".."} for x in path.split("/"))):
            errors.append(f"{label}: unsafe artifact path")
    for refs, count in seen_creates.items():
        if count > 1:
            findings.append(f"multiple new artifacts for {refs}: review possible duplication")

    if manifest is not None:
        if not isinstance(manifest, dict) or not isinstance(manifest.get("entries"), list):
            errors.append("manifest entries must be a list")
        else:
            entries = manifest["entries"]
            if not entries and ids:
                errors.append("nonempty approved PRE scope cannot have an empty manifest")
            elif not entries and not present(plan.get("zero_obligation_rationale")):
                errors.append("empty PRE manifest requires zero_obligation_rationale")
            for n, entry in enumerate(entries, 1):
                if not isinstance(entry, dict) or not isinstance(entry.get("requirement_or_case_ids"), list):
                    errors.append(f"manifest.entries[{n}]: missing requirement/case trace")
                elif not set(entry["requirement_or_case_ids"]).issubset(covered):
                    errors.append(f"manifest.entries[{n}]: unapproved requirement/case reference")

    return {"errors": sorted(set(errors)), "findings": sorted(set(findings)),
            "obligation_ids": list(ids), "strict_eligible": not errors}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True, help="normalized verification-plan JSON")
    parser.add_argument("--dispatch", type=Path, help="optional normalized PRE assignment JSON")
    parser.add_argument("--manifest", type=Path, help="optional PRE manifest JSON")
    parser.add_argument("--profile", choices=("new", "legacy"), default="new")
    parser.add_argument("--strict", action="store_true", help="fail on structural errors; findings remain advisory")
    args = parser.parse_args()
    try:
        def load(path: Path | None) -> Any:
            return json.loads(path.read_text(encoding="utf-8")) if path else None
        result = validate(load(args.plan), dispatch=load(args.dispatch),
                          manifest=load(args.manifest), profile=args.profile)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.error(f"unable to read normalized JSON: {exc}")
    result["mode"] = "strict" if args.strict else "advisory"
    result["dispatch_authorized"] = False
    print(json.dumps(result, indent=2))
    return int(args.strict and bool(result["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
