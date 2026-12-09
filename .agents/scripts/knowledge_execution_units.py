"""W04: deterministic projection of explicitly declared implementation units.

The checked implementation plan is the authority; a normalized projection
is a receipt, not another editable task registry. No dispatch is enabled
by this module alone.
"""
import re

from check_knowledge_targets import (
    CheckError, canonical_digest, digest_bytes, fenced_parts, flow_values,
    parse_fields, relative_posix, scalar, COMMENT,
)

CONTRACT = "knowledge-execution-units/v1"
DECLARATION = re.compile(r"^\s*execution_units\s*:")
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,127}")
FIELDS = {"unit_id", "state", "role", "required", "dependencies", "change_ids", "paths"}


def reject(message):
    raise CheckError("execution_unit_projection_invalid", message)


def _scalar(value):
    result, rest = scalar(value)
    if COMMENT.sub("", rest).strip():
        raise ValueError("Unexpected scalar suffix")
    return result


def _ids(value, *, empty=False):
    result = flow_values(value, empty=empty)
    if any(not IDENTIFIER.fullmatch(item) for item in result):
        raise ValueError("Expected stable explicit IDs")
    return sorted(result)


def projection(raw, planned_paths):
    """Derive identity from one explicit fenced declaration, never prose.

    No declaration means legacy implicit-unit semantics. This initial slice
    accepts only IMPLEMENTATION / implementer mapping, with disjoint exact
    paths. Broader scope, shared ownership, and activation require the
    downstream execution guards.
    """
    try:
        blocks = [(lines, closed) for lines, closed in fenced_parts(raw.decode("utf-8-sig"))
                  if closed is not None and any(DECLARATION.match(line) for line in lines)]
        if not blocks:
            return None
        if len(blocks) != 1 or not blocks[0][1]:
            raise ValueError("Expected exactly one closed execution_units declaration")
        rows = parse_fields(blocks[0][0], ("execution_units",))["execution_units"]
        if not rows:
            raise ValueError("Explicit execution_units must be nonempty")
        units = {}
        owners = {}
        approved = set(planned_paths)
        for row in rows:
            if set(row) != FIELDS:
                raise ValueError("Execution unit requires fields: " + ", ".join(sorted(FIELDS)))
            uid = _scalar(row["unit_id"])
            if not IDENTIFIER.fullmatch(uid) or uid in units or uid.casefold() in {x.casefold() for x in units}:
                raise ValueError("Duplicate or invalid execution unit ID: " + uid)
            stage, role = _scalar(row["state"]), _scalar(row["role"])
            if (stage, role) != ("IMPLEMENTATION", "implementer"):
                raise ValueError("Explicit execution units currently support IMPLEMENTATION / implementer only")
            required = _scalar(row["required"])
            if required not in ("true", "false"):
                raise ValueError("required must be true or false")
            deps = _ids(row["dependencies"], empty=True)
            changes = _ids(row["change_ids"])
            paths = sorted(flow_values(row["paths"]))
            for path in paths:
                if (not relative_posix(path) or re.search(r"[?*\[\]]", path)
                        or path not in approved):
                    raise ValueError("Unit path is not an exact checked delivery path: " + path)
                key = path.casefold()
                if key in owners:
                    raise ValueError("Shared unit path requires supported explicit ownership mapping: " + path)
                owners[key] = uid
            units[uid] = {"unit_id": uid, "state": stage, "role": role,
                          "required": required == "true", "dependencies": deps,
                          "change_ids": changes, "paths": paths}
        if not any(unit["required"] for unit in units.values()):
            raise ValueError("Explicit implementation projection requires a mandatory unit")
        for uid, unit in units.items():
            if uid in unit["dependencies"] or not set(unit["dependencies"]) <= units.keys():
                raise ValueError("Unknown or self dependency for " + uid)
        # Iterative topological check: do not recurse through caller input.
        remaining = set(units)
        while remaining:
            ready = {uid for uid in remaining if not set(units[uid]["dependencies"]) & remaining}
            if not ready:
                raise ValueError("Cyclic execution unit dependencies")
            remaining -= ready
        declaration = [units[uid] for uid in sorted(units)]
        return {"contract": CONTRACT, "plan_digest": digest_bytes(raw),
                "scope_digest": canonical_digest(sorted(approved)),
                "units": declaration, "units_digest": canonical_digest(declaration)}
    except (ValueError, KeyError, TypeError) as exc:
        reject(str(exc))


def require_legacy_execution(plan):
    """Until the slot, scope, staging and aggregate guards are integrated,
    a checked explicit declaration is not executable approval.
    """
    if "execution_unit_projection" in plan:
        raise CheckError("execution_units_not_enabled",
                         "Explicit execution units require integrated W04 dispatch and stage guards")


def projection_receipt(raw, planned_paths, workflow):
    """Review-time receipt; the content-addressed snapshot is not written here."""
    from knowledge_delivery_revision import snapshot_ref
    value = projection(raw, planned_paths)
    if value is not None:
        value["source_snapshot"] = snapshot_ref(workflow, value["plan_digest"])
    return value


def verify_identity(plan, scope):
    """Verify the receipt header against the exact checked plan and scope."""
    from knowledge_delivery_revision import snapshot_ref
    if "execution_unit_projection" not in plan:
        return None
    value = plan["execution_unit_projection"]
    paths = plan.get("planned_paths")
    if (not isinstance(value, dict)
            or set(value) != {"contract", "plan_digest", "scope_digest", "units",
                              "units_digest", "source_snapshot"}
            or value["contract"] != CONTRACT
            or not isinstance(paths, list)
            or any(not isinstance(p, str) for p in paths)
            or paths != scope.get("planned_paths")
            or value["scope_digest"] != canonical_digest(sorted(paths))
            or value["plan_digest"] != plan.get("plan_digest")
            or value["plan_digest"] != scope.get("plan_digest")
            or plan.get("workflow_id") != scope.get("workflow_id")
            or not isinstance(plan.get("workflow_id"), str)
            or not isinstance(value["plan_digest"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", value["plan_digest"])
            or not isinstance(value["units"], list) or not value["units"]
            or value["units_digest"] != canonical_digest(value["units"])
            or value["source_snapshot"] != snapshot_ref(plan["workflow_id"], value["plan_digest"])):
        reject("Execution unit receipt differs from checked plan or scope")
    return value


def verify_source(plan, raw):
    """Recompute the normalized mapping from original bytes, not mutable aliases."""
    expected = projection_receipt(raw, plan["planned_paths"], plan["workflow_id"])
    if expected != plan.get("execution_unit_projection"):
        reject("Execution unit projection differs from original plan bytes")
    return expected


def verify_approved_scope(value, approval):
    """Only the recorded implementer approval can authorize these paths."""
    if value is None:
        return
    role_paths = approval.get("approved_scope", [])
    if not isinstance(role_paths, list) or any(not isinstance(p, str) for p in role_paths):
        reject("Invalid role-specific approval")
    for unit in value["units"]:
        if not set(unit["paths"]) <= set(role_paths):
            reject("Unit path exceeds recorded implementation approval: " + unit["unit_id"])


def retain_source(root, plan, approval):
    """Use the existing immutable artifact store; caller owns the state CAS."""
    if "execution_unit_projection" not in plan:
        return
    from check_knowledge_targets import evidence_bytes
    from knowledge_artifact_history import retain_bytes
    value = verify_source(plan, evidence_bytes(root, plan["plan_ref"], plan["plan_digest"]))
    verify_approved_scope(value, approval)
    raw = evidence_bytes(root, plan["plan_ref"], plan["plan_digest"])
    if retain_bytes(root, plan["workflow_id"], raw) != value["source_snapshot"]:
        reject("Execution unit source snapshot differs from reviewed bytes")


def verify_retained(root, plan, approval, *, historical=False):
    """Validate retained evidence without reconstructing original plan hashes."""
    if "execution_unit_projection" not in plan:
        return None
    from knowledge_core import pointer
    raw = pointer(root, plan["workflow_id"],
                  plan["execution_unit_projection"]["source_snapshot"],
                  json=False, historical=historical)
    value = verify_source(plan, raw)
    verify_approved_scope(value, approval)
    return value
