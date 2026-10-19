#!/usr/bin/env python3
"""Check normalized JSON PRE proposal mapping; NEVER prove parallel safety."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

OBLIGATION = re.compile(r"^PRE-O-[0-9]{3,}$")
PARTITION = re.compile(r"^PRE-P[0-9]{2,}$")

def validate(data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    plan = data.get("verification_plan", data)
    if not isinstance(plan, dict):
        return {}, ["verification_plan must be an object"]
    mapping = plan.get("verification_mapping", [])
    if not isinstance(mapping, list):
        return {}, ["verification_mapping must be an array"]
    digest = hashlib.sha256(json.dumps(mapping, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    errors: list[str] = []
    obligations: list[dict[str, Any]] = []
    ids: set[str] = set()
    for index, entry in enumerate(mapping, 1):
        if not isinstance(entry, dict):
            errors.append(f"mapping[{index}] must be an object")
            continue
        explicit = entry.get("pre_obligation_id")
        oid = explicit if explicit is not None else f"PRE-LEGACY-{index:03d}"
        if explicit is not None and (not isinstance(explicit, str) or not OBLIGATION.fullmatch(explicit)):
            errors.append(f"mapping[{index}] invalid pre_obligation_id: {explicit!r}")
            continue
        if oid in ids:
            errors.append(f"duplicate obligation ID: {oid}")
        ids.add(oid)
        refs = entry.get("requirement_or_case_ids", [])
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
            errors.append(f"mapping[{index}] requires nonempty requirement_or_case_ids")
            refs = []
        obligations.append({"obligation_id": oid, "requirement_or_case_ids": refs,
                            "existing_check": entry.get("existing_check"),
                            "artifact_action": entry.get("artifact_action")})
    proposal = plan.get("pre_test_partition_proposal")
    result = {"mapping_fingerprint": digest, "obligations": obligations,
              "proposal_status": "sequential_default" if proposal is None else "candidate_only",
              "parallel_safety": "not_verified"}
    if proposal is None:
        return result, errors
    if not isinstance(proposal, dict):
        return result, errors + ["pre_test_partition_proposal must be an object"]
    parts = proposal.get("partitions")
    if not isinstance(parts, list) or not 1 <= len(parts) <= 2:
        return result, errors + ["proposal requires one or two partitions"]
    seen: dict[str, str] = {}
    part_ids: set[str] = set()
    for index, part in enumerate(parts, 1):
        if not isinstance(part, dict):
            errors.append(f"partition[{index}] must be an object")
            continue
        pid = part.get("id")
        if not isinstance(pid, str) or not PARTITION.fullmatch(pid):
            errors.append(f"partition[{index}] invalid id")
            continue
        if pid in part_ids:
            errors.append(f"duplicate partition ID: {pid}")
        part_ids.add(pid)
        assigned = part.get("obligation_ids")
        if not isinstance(assigned, list) or not assigned:
            errors.append(f"{pid} must contain obligation_ids")
            continue
        for oid in assigned:
            if not isinstance(oid, str) or oid not in ids:
                errors.append(f"{pid} references unknown obligation {oid!r}")
                continue
            if oid in seen:
                errors.append(f"obligation {oid} assigned more than once ({seen[oid]}, {pid})")
            seen[oid] = pid
    missing = ids - seen.keys()
    if missing:
        errors.append(f"unassigned obligations: {', '.join(sorted(missing))}")
    vp_owner: dict[str, str] = {}
    shared: dict[str, list[tuple[str, str]]] = {}
    for item in obligations:
        owner = seen.get(item["obligation_id"])
        if not owner:
            continue
        for ref in item["requirement_or_case_ids"]:
            if ref.startswith("VP-") and ref in vp_owner and vp_owner[ref] != owner:
                errors.append(f"VP {ref} split across partitions without verified isolation")
            if ref.startswith("VP-"):
                vp_owner[ref] = owner
        path = item["existing_check"]
        if isinstance(path, str) and path.strip():
            shared.setdefault(path, []).append((owner, item["artifact_action"]))
    for path, uses in shared.items():
        if len({owner for owner, _ in uses}) > 1 and any(action in {"extend", "create"} for _, action in uses):
            errors.append(f"mutable existing_check {path} has cross-partition owners")
    return result, errors

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path, help="Normalized JSON verification plan")
    args = parser.parse_args()
    result, errors = validate(json.loads(args.plan.read_text(encoding="utf-8")))
    print(json.dumps({"normalization": result, "errors": errors}, indent=2))
    return 1 if errors else 0

if __name__ == "__main__":
    raise SystemExit(main())
