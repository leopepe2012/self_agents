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
OPTIONAL_FIELDS = {"reuse_only_paths"}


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
        read_only = {}
        change_owners = {}
        approved = set(planned_paths)
        for row in rows:
            if not FIELDS <= set(row) or set(row) - FIELDS - OPTIONAL_FIELDS:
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
            for change in changes:
                key=change.casefold()
                if key in change_owners:
                    raise ValueError("Change ID requires one accountable unit or explicit approved partition: " + change)
                change_owners[key]=uid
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
            if "reuse_only_paths" in row:
                reused = sorted(flow_values(row["reuse_only_paths"], empty=True))
                if len({p.casefold() for p in reused}) != len(reused):
                    raise ValueError("Duplicate reuse-only path in unit " + uid)
                for path in reused:
                    if not relative_posix(path) or re.search(r"[?*\[\]]", path):
                        raise ValueError("Reuse-only path must be an exact relative file path: " + path)
                    key = path.casefold()
                    if key in read_only and read_only[key] != path:
                        raise ValueError("Ambiguous reuse-only path alias: " + path)
                    read_only[key] = path
                # Preserve old v1 receipt bytes for declarations without the field.
                units[uid]["reuse_only_paths"] = reused
        conflict = set(owners) & set(read_only)
        if conflict:
            raise ValueError("Reuse-only path cannot be writable in any execution unit: "
                             + ", ".join(read_only[key] for key in sorted(conflict)))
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


def require_supported_execution(knowledge, plan, scope):
    """Fresh sequential units; revisions and unverified profiles fail closed."""
    from knowledge_staging_schedule import unit_schedule
    schedule = scope.get("staging_schedule")
    if unit_schedule(schedule):
        proof = plan.get("unit_staging_candidate")
        projection = plan.get("execution_unit_projection")
        if ("contract_profile" in knowledge or plan.get("previous_intent_digest") is not None
                or plan.get("outcome") != "passed" or not isinstance(projection, dict)
                or not isinstance(proof, dict) or proof.get("schedule_digest") != canonical_digest(schedule)
                or proof.get("projection_digest") != projection.get("units_digest")):
            raise CheckError("unit_staging_not_enabled",
                             "Logical staging requires fresh unprofiled checked enabled unit plan")
        return
    if "unit_staging_candidate" in plan:
        reject("Unexpected logical staging proof")
    if "execution_unit_projection" not in plan:
        return
    if ("contract_profile" in knowledge or plan.get("outcome") not in ("not_enabled","enabled_no_capture_required")
            or plan.get("previous_intent_digest") is not None
            or schedule is not None or plan.get("opt_in_proposal")):
        raise CheckError("execution_units_not_enabled",
                         "Explicit units require fresh unprofiled intent without capture obligations or logical staging")


def verify_staging_plan(plan, scope, raw):
    from knowledge_staging_schedule import unit_schedule, unit_plan_feasibility
    from check_knowledge_targets import parse_v2_declaration
    from knowledge_stage_evidence import parse_preparation_declaration
    schedule = scope.get("staging_schedule")
    if not unit_schedule(schedule):
        if "unit_staging_candidate" in plan:
            reject("Unexpected logical staging proof")
        return
    _, targets, changes, _ = parse_v2_declaration(raw.decode("utf-8-sig"), plan["plan_ref"])
    expected = unit_plan_feasibility(schedule, plan.get("execution_unit_projection"), targets, changes,
        preparation_required=bool(parse_preparation_declaration(raw, plan["planned_paths"])))
    if plan.get("unit_staging_candidate") != expected:
        reject("Logical staging proof differs from approved plan bytes")


BOUNDARY_FIELDS = {"execution_unit_id", "slot_version", "execution_unit_projection_digest",
                   "execution_unit_scope_digest", "unit_dependency_receipts"}


def slot_arguments(boundary):
    if "execution_unit_id" not in boundary:
        if BOUNDARY_FIELDS.intersection(boundary):
            reject("Partial execution unit boundary identity")
        return {}
    if boundary.get("slot_version") != 2:
        reject("Explicit unit boundary requires slot version 2")
    return {"execution_unit_id": boundary["execution_unit_id"], "role": boundary["role"]}


def current_projection(root, state):
    from knowledge_core import pointer
    k = state["execution"]["project_knowledge"]
    return pointer(root, state["workflow_id"], k["plan_check"])


def by_id(plan):
    return {row["unit_id"]: row for row in plan.get("execution_unit_projection", {}).get("units", [])}


def reuse_only_paths(plan):
    """Derived only from the pinned unit projection, never agent-supplied scope."""
    return {path for unit in by_id(plan).values() for path in unit.get("reuse_only_paths", [])}


def verify_writable_paths(plan, paths):
    """Apply the global read-only exclusion to every core mutation and receipt."""
    excluded = {p.casefold(): p for p in reuse_only_paths(plan)}
    if not excluded:
        return
    if not isinstance(paths, list) or any(not isinstance(p, str) for p in paths):
        reject("Reuse-only protection requires explicit path evidence")
    forbidden = sorted({excluded[p.casefold()] for p in paths if p.casefold() in excluded})
    if forbidden:
        raise CheckError("reuse_only_mutation_forbidden",
                         "Approved reuse-only paths cannot be mutated: " + ", ".join(forbidden))


def unit_snapshot(root, paths):
    from check_knowledge_targets import baseline_entry
    return {path: baseline_entry(root, path) for path in sorted(paths)}


def make_completion(root, boundary, actual):
    if not actual:
        reject("Explicit unit success requires an actual delivery delta; no-op not approved")
    return {"unit_id": boundary["execution_unit_id"],
            "scope_digest": boundary["execution_unit_scope_digest"],
            "projection_digest": boundary["execution_unit_projection_digest"],
            "actual_paths": sorted(actual),
            "snapshot": unit_snapshot(root, boundary["allowed_paths"])}


def verify_completion(root, boundary, receipt, payload, actual, *, historical=False):
    from knowledge_staging_schedule import unit_schedule, dispatch_authority
    schedule = receipt.get("staging_schedule")
    knowledge_ok = receipt.get("outcome") in ("not_enabled","enabled_no_capture_required","passed") and receipt.get("pending") == []
    if unit_schedule(schedule):
        debt = receipt.get("unit_debt")
        kind, identity = dispatch_authority(schedule,boundary)
        if (not isinstance(debt,dict) or debt.get("ordinary_success") is not True
                or debt.get("intent_digest") != boundary["intent_digest"]
                or debt.get("schedule_digest") != canonical_digest(schedule)
                or debt.get("staging_slot") != identity
                or debt.get("dispatch_id") != boundary["dispatch_id"]):
            reject("Unit completion lacks exact logical debt proof")
        if receipt.get("outcome") == "pending":
            knowledge_ok = kind == "earlier" and debt.get("disposition") == "deferred" and bool(receipt.get("pending"))
        else:
            knowledge_ok = knowledge_ok and debt.get("disposition") == "reconciled"
    elif "unit_debt" in receipt or receipt.get("outcome") == "passed":
        knowledge_ok = False
    value = receipt.get("execution_unit_completion")
    if (not isinstance(value, dict)
            or set(value) != {"unit_id", "scope_digest", "projection_digest", "actual_paths", "snapshot"}
            or value["unit_id"] != boundary["execution_unit_id"]
            or value["scope_digest"] != boundary["execution_unit_scope_digest"]
            or value["projection_digest"] != boundary["execution_unit_projection_digest"]
            or not actual or value["actual_paths"] != sorted(set(actual))
            or not set(actual) <= set(boundary["allowed_paths"])
            or receipt.get("ordinary_success") is not True or not knowledge_ok
            or receipt.get("findings") != []
            or payload.get("result", {}).get("compile_validation", {}).get("result") != "passed"
            or any(gap.get("blocking") for gap in payload.get("gaps", []))):
        reject("Unit completion lacks substantive accepted result, compile or scope evidence")
    snapshot = value["snapshot"]
    if not isinstance(snapshot, dict) or set(snapshot) != set(boundary["allowed_paths"]):
        reject("Unit completion snapshot does not cover exact approved paths")
    for entry in snapshot.values():
        if entry is not None and (not isinstance(entry, dict) or set(entry) != {"sha256", "mode"}
                or not isinstance(entry["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
                or type(entry["mode"]) is not int or entry["mode"] < 0):
            reject("Malformed retained unit file identity")
    if not historical and snapshot != unit_snapshot(root, boundary["allowed_paths"]):
        reject("Accepted execution unit evidence is stale: " + boundary["execution_unit_id"])
    return value


def satisfied_receipts(root, state, plan, records, intent_digest, ids, *, historical=False):
    """Resolve mandatory/dependency closure from committed immutable results only."""
    from knowledge_core import logical_slot, pointer
    from knowledge_result_lineage import committed_pointer
    from check_result_contract import extract_payload
    units = by_id(plan)
    wanted = set(ids)
    pending = list(wanted)
    while pending:
        uid = pending.pop()
        if uid not in units:
            reject("Unknown dependency unit: " + uid)
        for dep in units[uid]["dependencies"]:
            if dep not in wanted:
                wanted.add(dep)
                pending.append(dep)
    workflow = state["workflow_id"]
    schedule = None
    if plan.get("unit_staging_candidate"):
        scope = pointer(root,workflow,plan["scope_check"],historical=historical)
        schedule = scope["staging_schedule"]
    result = {}
    for uid in sorted(wanted):
        unit = units[uid]
        slot = logical_slot(state, intent_digest, execution_unit_id=uid, role=unit["role"])
        matches = [(b, e) for b, e in records if b["slot_id"] == slot]
        if not matches or matches[-1][1]["outcome"] != "accepted":
            reject("Required execution unit is not satisfied: " + uid)
        b, e = matches[-1]
        if (b.get("execution_unit_id") != uid or b.get("intent_digest") != intent_digest
                or b.get("execution_unit_projection_digest") != plan["execution_unit_projection"]["units_digest"]
                or b.get("execution_unit_scope_digest") != canonical_digest(unit["paths"])
                or b.get("allowed_paths") != unit["paths"] or not e.get("receipt") or not e.get("return")):
            reject("Accepted unit differs from approved identity: " + uid)
        receipt = pointer(root, workflow, e["receipt"], historical=historical)
        from knowledge_staging_schedule import unit_schedule, unit_debt_checkpoint
        if receipt.get("intent_digest") != intent_digest or receipt.get("staging_schedule") != schedule:
            reject("Accepted unit reconciliation differs from approved intent or schedule")
        if unit_schedule(schedule):
            position = next(i for i,(old,entry) in enumerate(records) if old == b and entry == e)
            previous_ref = next((entry["receipt"] for old,entry in reversed(records[:position])
                if old["intent_digest"] == intent_digest and entry.get("receipt")
                and old.get("contract") == "knowledge-core-boundary/v1"), None)
            provenance = pointer(root,workflow,b["intent_provenance"],historical=historical)
            intent = pointer(root,workflow,provenance["intent"],historical=historical)
            preflight = pointer(root,workflow,b["preflight"],historical=historical)
            previous = pointer(root,workflow,previous_ref,historical=historical) if previous_ref else None
            proof = unit_debt_checkpoint(intent, schedule, b, preflight, receipt,
                                         previous_ref, previous, ordinary_success=True)
            if receipt.get("unit_debt") != proof:
                reject("Accepted unit debt lineage differs from committed checkpoints")
        raw = pointer(root, workflow, committed_pointer(root, workflow, b, e, "return", historical=historical),
                      json=False, historical=historical)
        payload, errors = extract_payload(raw.decode("utf-8-sig"))
        evidence = pointer(root, workflow, committed_pointer(root, workflow, b, e, "diagnostic", historical=historical),
                           historical=historical)
        if errors or not isinstance(payload, dict):
            reject("Accepted unit return evidence cannot be parsed")
        verify_completion(root, b, receipt, payload, evidence.get("actual_changed_paths", []), historical=historical)
        result[uid] = e["receipt"]
    return result


def dispatch_fields(root, state, plan, dispatch, scope, records, intent_digest, *, historical=False):
    units = by_id(plan)
    if dispatch.get("agent") != "code_reviewer":
        verify_writable_paths(plan, scope)
    if not units or state["current_state"] != "IMPLEMENTATION":
        if "execution_unit_id" in dispatch:
            reject("Explicit dispatch unit has no approved implementation mapping")
        return {}
    uid = dispatch.get("execution_unit_id")
    if not isinstance(uid, str) or uid not in units:
        reject("Dispatch requires an exact approved execution unit ID")
    unit = units[uid]
    verify_approved_scope(plan["execution_unit_projection"], state["approval"])
    if (dispatch.get("agent") != unit["role"] or not isinstance(scope, list)
            or any(not isinstance(p, str) for p in scope)
            or sorted(scope) != unit["paths"]):
        reject("Dispatch scope must equal the exact approved unit paths")
    deps = satisfied_receipts(root, state, plan, records, intent_digest, unit["dependencies"], historical=historical)
    return {"execution_unit_id": uid, "slot_version": 2,
            "execution_unit_projection_digest": plan["execution_unit_projection"]["units_digest"],
            "execution_unit_scope_digest": canonical_digest(unit["paths"]),
            "unit_dependency_receipts": deps}


def verify_boundary(root, state, plan, dispatch, boundary, records, *, historical=False):
    expected = dispatch_fields(root, state, plan, dispatch, boundary.get("allowed_paths"),
                               records, boundary["intent_digest"], historical=historical)
    if {k: boundary[k] for k in BOUNDARY_FIELDS if k in boundary} != expected:
        reject("Boundary differs from approved execution unit identity or dependencies")


def aggregate(root, state, plan, records, intent_digest, *, historical=False):
    units = by_id(plan)
    if not units:
        return None
    required = [uid for uid, unit in units.items() if unit["required"]]
    evidence = satisfied_receipts(root, state, plan, records, intent_digest, required, historical=historical)
    proof = {"projection_digest": plan["execution_unit_projection"]["units_digest"],
             "intent_digest": intent_digest, "unit_receipts": evidence}
    if plan.get("unit_staging_candidate"):
        from knowledge_core import pointer
        from knowledge_staging_schedule import unit_schedule, writer_accepted
        workflow = state["workflow_id"]
        scope = pointer(root,workflow,plan["scope_check"],historical=historical)
        schedule = scope["staging_schedule"]
        if not unit_schedule(schedule) or not writer_accepted(schedule,records,intent_digest):
            reject("Implementation exit lacks accepted logical writer")
        writer = evidence.get(schedule["writer_unit_id"])
        last = next((e["receipt"] for b,e in reversed(records) if b["intent_digest"] == intent_digest
                     and b["state"] == "IMPLEMENTATION" and e.get("receipt")), None)
        if not writer or not last:
            reject("Implementation exit lacks exact writer and latest result")
        for ref in (writer,last):
            receipt = pointer(root,workflow,ref,historical=historical)
            if (receipt.get("pending") != [] or receipt.get("findings") != []
                    or receipt.get("ordinary_success") is not True
                    or receipt.get("unit_debt",{}).get("disposition") != "reconciled"):
                reject("Implementation exit has outstanding logical knowledge debt")
        proof["knowledge_writer_receipt"] = writer
        proof["knowledge_latest_result"] = last
    return proof
