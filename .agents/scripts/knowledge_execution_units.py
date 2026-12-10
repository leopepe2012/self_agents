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
OPTIONAL_FIELDS = {"reuse_only_paths", "handover_paths", "task_ids", "allow_dependency_revalidation"}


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
    accepts IMPLEMENTATION / implementer mapping with exact paths. Shared
    paths require explicit ordered two-owner handover.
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
        path_names = {}
        read_only = {}
        change_owners = {}
        task_owners = {}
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
                if key in path_names and path_names[key] != path:
                    raise ValueError("Ambiguous writable path alias: " + path)
                path_names[key] = path
                owners.setdefault(key, []).append(uid)
            units[uid] = {"unit_id": uid, "state": stage, "role": role,
                          "required": required == "true", "dependencies": deps,
                          "change_ids": changes, "paths": paths}
            if "allow_dependency_revalidation" in row:
                if _scalar(row["allow_dependency_revalidation"]) != "true" or not deps:
                    raise ValueError("Dependency revalidation requires explicit true and declared dependencies")
                units[uid]["allow_dependency_revalidation"] = True
            tasks = _ids(row["task_ids"]) if "task_ids" in row else [uid]
            if "task_ids" in row:
                if any(not re.fullmatch(r"TASK-(?!000)[0-9]{3}", task) for task in tasks):
                    raise ValueError("Task groups require canonical TASK-NNN IDs")
                if any(not re.fullmatch(r"CHG-(?!000)[0-9]{3}", change) for change in changes):
                    raise ValueError("Task groups require canonical CHG-NNN IDs")
                units[uid]["task_ids"] = tasks
            if uid.startswith("TASK-") and uid not in tasks:
                raise ValueError("Task-named unit must own its own task")
            for task in tasks:
                key = task.casefold()
                if key in task_owners:
                    raise ValueError("Task requires one accountable execution unit: " + task)
                task_owners[key] = uid
            if "handover_paths" in row:
                transferred = sorted(flow_values(row["handover_paths"]))
                if not set(transferred) <= set(paths):
                    raise ValueError("Handover path must be in successor writable paths")
                units[uid]["handover_paths"] = transferred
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
        # The first supported shared lane has exactly two required owners.
        # An explicit successor marks the path and directly depends on its
        # predecessor. Neither overlap nor lexical ordering grants authority.
        for key, ids in owners.items():
            path = path_names[key]
            successors = [uid for uid in ids if path in units[uid].get("handover_paths", [])]
            if len(ids) == 1 and not successors:
                continue
            if len(ids) != 2 or len(successors) != 1:
                raise ValueError("Shared path requires exactly two owners and one explicit successor: " + path)
            successor = successors[0]
            predecessor = next(uid for uid in ids if uid != successor)
            if (predecessor not in units[successor]["dependencies"]
                    or not units[predecessor]["required"] or not units[successor]["required"]):
                raise ValueError("Handover requires two mandatory owners and direct dependency: " + path)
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


UNIT_REVISION_CONTRACT = "knowledge-pre-unit-revision/v1"


def pre_unit_revision(root, workflow, previous_ref, previous_plan_ref, old_intent, old_plan,
                      plan, scope, records, *, historical=False):
    """Narrow existing PRE -> planning -> new approval route.

    No implementation allocation may predate this revision. A genuinely
    changed unit mapping is a new checked plan, not a retry or inherited
    success. The old PRE receipt/history and original aggregate baseline
    remain authoritative through the existing intent binder.
    """
    from knowledge_core import pointer
    from knowledge_result_lineage import committed_payload
    if ("execution_unit_projection" not in old_plan or "execution_unit_projection" not in plan
            or old_intent.get("staging_schedule") is not None or scope.get("staging_schedule") is not None
            or plan.get("previous_intent_digest")!=previous_ref["sha256"]
            or old_plan.get("plan_digest")!=old_intent.get("plan_digest")
            or old_plan.get("workflow_id")!=workflow or plan.get("workflow_id")!=workflow
            or plan.get("outcome") not in ("not_enabled","enabled_no_capture_required")
            or old_plan.get("outcome") not in ("not_enabled","enabled_no_capture_required")
            or not records or any(b.get("state") not in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING")
                                  or b.get("execution_unit_id") for b,_ in records)):
        raise CheckError("execution_unit_revision_unsupported",
                         "Unit reapproval supports PRE revision before any implementation allocation, without staging debt")
    boundary,resolution=records[-1]
    if (boundary.get("state")!="PRE_IMPLEMENT_TESTING" or boundary.get("intent_digest")!=previous_ref["sha256"]
            or resolution.get("outcome")!="failed" or not resolution.get("receipt") or not resolution.get("return")):
        reject("Unit revision requires the latest reconciled PRE scope-change return")
    previous_result=resolution["receipt"]
    receipt=pointer(root,workflow,previous_result,historical=historical)
    payload,issues=committed_payload(root,workflow,boundary,resolution,historical=historical)
    if (issues or payload.get("proposed_event")!="spec_or_scope_change_required"
            or payload.get("dispatch_id")!=boundary["dispatch_id"]
            or receipt.get("intent_digest")!=previous_ref["sha256"]
            or receipt.get("findings")!=[] or receipt.get("pending")!=[]
            or receipt.get("outcome") not in ("not_enabled","enabled_no_capture_required")
            or receipt.get("ordinary_success") is not False
            or boundary.get("approval_snapshot",{}).get("knowledge_approval_ref")!=old_intent["approval_ref"]):
        reject("Unit revision requires exact reconciled debt-free PRE evidence")
    verify_retained(root,old_plan,boundary["approval_snapshot"],historical=historical)
    return {"contract":UNIT_REVISION_CONTRACT,"previous_intent":previous_ref,
            "previous_plan_check":previous_plan_ref,"previous_result":previous_result,
            "prior_projection_digest":old_plan["execution_unit_projection"]["units_digest"],
            "projection_digest":plan["execution_unit_projection"]["units_digest"],
            "closed_count":len(records),"closed_digest":canonical_digest(records)}


def verify_live_unit_revision(root,state,plan,intent,scope):
    proof=plan.get("unit_revision")
    if proof is None:
        return
    from knowledge_core import pointer,closed
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    previous_ref={"ref":intent["previous_intent_ref"],"sha256":intent["previous_intent_digest"]}
    if (proof["previous_intent"]!=previous_ref
            or proof["previous_result"]!={"ref":intent["previous_result_ref"],"sha256":intent["previous_result_digest"]}):
        reject("Unit revision differs from bound intent predecessor")
    previous=pointer(root,workflow,previous_ref)
    prior_plan=pointer(root,workflow,proof["previous_plan_check"])
    # Context during binding precedes capture of the new provenance. Locate
    # the exact predecessor in the existing immutable provenance chain.
    chain=[pointer(root,workflow,ref) for ref in k.get("intent_provenance",[])]
    if not any(item.get("intent")==previous_ref and item.get("plan_check")==proof["previous_plan_check"]
               for item in chain):
        reject("Unit revision lacks exact predecessor plan provenance")
    records=closed(root,workflow,k)
    prefix=[(b,e) for b,e in records if b["intent_digest"]!=k["intent"]["sha256"]]
    expected=pre_unit_revision(root,workflow,previous_ref,proof["previous_plan_check"],
                               previous,prior_plan,plan,scope,prefix)
    if proof!=expected or intent["approval_ref"]==previous["approval_ref"]:
        reject("Unit revision requires retained predecessor and new explicit approval")


def require_supported_execution(knowledge, plan, scope):
    """Fresh sequential units and narrow checked PRE reapproval; other lanes fail closed."""
    from knowledge_staging_schedule import unit_schedule
    schedule = scope.get("staging_schedule")
    revalidation = any(unit.get("allow_dependency_revalidation") for unit in by_id(plan).values())
    if revalidation and (schedule is not None or handover_owners(plan)):
        raise CheckError("execution_unit_revalidation_unsupported",
                         "Dependency revalidation requires disjoint units without knowledge staging")
    if unit_schedule(schedule):
        if any(unit.get("handover_paths") for unit in by_id(plan).values()):
            raise CheckError("unit_staging_not_enabled",
                             "Shared handover with logical knowledge staging is not enabled")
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
        if "unit_revision" in plan:
            reject("Unexpected unit revision without projection")
        return
    proof=plan.get("unit_revision")
    previous=plan.get("previous_intent_digest")
    revision_ok=(isinstance(proof,dict) and proof.get("contract")==UNIT_REVISION_CONTRACT
                 and isinstance(proof.get("previous_intent"),dict)
                 and proof["previous_intent"].get("sha256")==previous
                 and proof.get("projection_digest")==plan["execution_unit_projection"]["units_digest"])
    if ("contract_profile" in knowledge or plan.get("outcome") not in ("not_enabled","enabled_no_capture_required")
            or (previous is not None and not revision_ok) or (previous is None and proof is not None)
            or schedule is not None or plan.get("opt_in_proposal")):
        raise CheckError("execution_units_not_enabled",
                         "Explicit units require fresh or checked PRE reapproval without staging debt or unverified profile")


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


def handover_owners(plan):
    units = by_id(plan)
    return {path: (next(other for other, row in units.items()
                        if other != uid and path in row["paths"]), uid)
            for uid, unit in units.items() for path in unit.get("handover_paths", [])}


def _file_identity(entry):
    return (isinstance(entry, dict) and set(entry) == {"sha256", "mode"}
            and isinstance(entry["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
            and type(entry["mode"]) is int and 0 <= entry["mode"] <= 0o7777)


def verify_handover_baseline(plan, boundary, baseline):
    """Do not arm a successor that cannot produce a retained file identity."""
    paths=by_id(plan).get(boundary.get("execution_unit_id"),{}).get("handover_paths",[])
    if paths and any(not _file_identity(baseline["entries"].get(path)) for path in paths):
        reject("Shared handover requires all transferred files in the pinned dispatch baseline")


def handover_checkpoint(root, plan, boundary, receipt, actual, *, historical=False):
    """Verify the exact successor baseline/result chain, including failed returns.

    The predecessor remains satisfied only at a verified ordered ownership
    frontier. Failed successors retain their actual file identity, not success.
    Deletion/recreation and more than two owners are outside this lane.
    """
    from knowledge_core import pointer
    paths = sorted(path for path, (_, successor) in handover_owners(plan).items()
                   if successor == boundary.get("execution_unit_id"))
    if not paths:
        if "unit_handover" in receipt:
            reject("Unexpected shared ownership receipt")
        return None
    workflow = boundary["workflow_id"]
    predecessors = {path: boundary["unit_dependency_receipts"][handover_owners(plan)[path][0]]
                    for path in paths}
    baseline = pointer(root,workflow,boundary["baseline"],historical=historical)
    verify_handover_baseline(plan,boundary,baseline)
    before = {path: baseline["entries"][path] for path in paths}
    value = receipt.get("unit_handover")
    if historical and not isinstance(value,dict):
        reject("Missing retained shared handover proof")
    after = value.get("after") if historical else unit_snapshot(root,paths)
    if (not isinstance(after,dict) or set(after)!=set(paths)
            or any(not _file_identity(entry) for entry in [*before.values(), *after.values()])
            or any((before[path]!=after[path]) != (path in actual) for path in paths)):
        reject("Shared handover requires exact regular-file baseline and actual delta")
    expected = {"contract":"knowledge-unit-handover/v1",
                "intent_digest":boundary["intent_digest"], "slot_id":boundary["slot_id"],
                "dispatch_id":boundary["dispatch_id"],"attempt":boundary["attempt"],
                "predecessors":predecessors,"baseline":boundary["baseline"],
                "before":before,"after":after}
    if historical and value!=expected:
        reject("Retained shared handover differs from approved successor evidence")
    completion = receipt.get("execution_unit_completion")
    if completion is not None and any(completion["snapshot"].get(path)!=after[path] for path in paths):
        reject("Shared handover differs from accepted completion snapshot")
    return expected


def _handover_frontier(root,state,plan,records,boundary,resolution,snapshot,*,historical,target_unit):
    """Advance a predecessor's shared-path freshness only through checked successor receipts."""
    from knowledge_core import logical_slot, pointer
    from knowledge_result_lineage import committed_pointer
    result = dict(snapshot)
    workflow = state["workflow_id"]
    uid = boundary["execution_unit_id"]
    pairs = handover_owners(plan)
    paths = {path for path,(first,_) in pairs.items() if first==uid}
    if not paths:
        return result
    start = next(i for i,(b,e) in enumerate(records) if b==boundary and e==resolution)
    for later,closed in records[start+1:]:
        successor = later.get("execution_unit_id")
        transferred = sorted(path for path in paths if pairs[path][1]==successor)
        if not transferred:
            continue
        if (later.get("intent_digest")!=boundary["intent_digest"]
                or later.get("slot_id")!=logical_slot(state,boundary["intent_digest"],
                    execution_unit_id=successor,role="implementer")
                or later.get("execution_unit_projection_digest")!=boundary["execution_unit_projection_digest"]
                or later.get("allowed_paths")!=by_id(plan)[successor]["paths"]
                or later.get("unit_dependency_receipts",{}).get(uid)!=resolution["receipt"]):
            reject("Shared successor does not retain predecessor ownership identity")
        # Unstarted/recovered attempts cannot advance an ownership snapshot.
        # Existing recovery authority validates their no-mutation evidence.
        if not closed.get("receipt"):
            continue
        receipt=pointer(root,workflow,closed["receipt"],historical=historical)
        evidence=pointer(root,workflow,committed_pointer(root,workflow,later,closed,"diagnostic",historical=historical),
                         historical=historical)
        if (receipt.get("intent_digest")!=boundary["intent_digest"]
                or receipt.get("findings")!=[] or receipt.get("pending")!=[]
                or receipt.get("ordinary_success")!=(closed["outcome"]=="accepted")):
            reject("Shared successor receipt is not a reconciled ordinary outcome")
        proof=handover_checkpoint(root,plan,later,receipt,evidence.get("actual_changed_paths",[]),historical=True)
        for path in transferred:
            if proof["before"][path]!=result[path]:
                reject("Shared successor baseline breaks predecessor file lineage: "+path)
            result[path]=proof["after"][path]
        if closed["outcome"]!="accepted" and successor!=target_unit:
            # A failed successor owns its actual reconciled bytes for retry
            # only. A dependent cannot consume that incomplete handover.
            if not any(b.get("slot_id")==later["slot_id"] and e["outcome"]=="accepted"
                       for b,e in records[start+1:]):
                reject("Shared handover is incomplete after unsuccessful successor")
    return result


def unit_snapshot(root, paths):
    from check_knowledge_targets import baseline_entry
    return {path: baseline_entry(root, path) for path in sorted(paths)}


def post_repair_entry(state):
    entry = next((item for item in reversed(state["history"])
                  if item["to_state"] == "IMPLEMENTATION"
                  and item["from_state"] not in ("IMPLEMENTATION", "BLOCKED")), None)
    if entry and entry["from_state"] == "TESTING" and entry.get("event") == "production_failure":
        return entry
    return None


def dependency_revalidation(root, state, plan, records, boundary, snapshot, *, historical=False):
    """Authorize zero delta only against a prior completion and changed dependency receipts.

    The existing dispatch baseline is sparse. Require every unit path to have
    a retained regular-file identity; do not infer a missing entry from Git
    at replay time. The ordinary compile and reconciliation gates still apply.
    """
    from knowledge_core import logical_slot, pointer
    uid = boundary["execution_unit_id"]
    unit = by_id(plan).get(uid, {})
    entry = post_repair_entry(state)
    if (not entry or not unit.get("allow_dependency_revalidation")
            or plan.get("unit_staging_candidate") or handover_owners(plan)
            or boundary["slot_id"] != logical_slot(state, boundary["intent_digest"],
                                                    execution_unit_id=uid, role="implementer")):
        reject("Explicit unit success requires a delivery delta or approved POST dependency revalidation")
    previous = [(b, e) for b, e in records if b.get("execution_unit_id") == uid
                and b.get("intent_digest") == boundary["intent_digest"]
                and b.get("state") == "IMPLEMENTATION" and b.get("role") == "implementer"
                and type(b.get("entry_sequence")) is int
                and 1 <= b["entry_sequence"] < entry["sequence"]]
    if not previous:
        reject("Dependency revalidation requires prior accepted unit evidence")
    old, resolution = previous[-1]
    original = {**state, "history": state["history"][:old["entry_sequence"]],
                "current_state": "IMPLEMENTATION"}
    deps = boundary.get("unit_dependency_receipts", {})
    prior_deps = old.get("unit_dependency_receipts", {})
    if (resolution.get("outcome") != "accepted" or not resolution.get("receipt")
            or old["slot_id"] != logical_slot(original, boundary["intent_digest"],
                                               execution_unit_id=uid, role="implementer")
            or old.get("execution_unit_projection_digest") != boundary["execution_unit_projection_digest"]
            or old.get("execution_unit_scope_digest") != boundary["execution_unit_scope_digest"]
            or old.get("allowed_paths") != boundary["allowed_paths"]
            or not deps or set(deps) != set(prior_deps) or deps == prior_deps):
        reject("Dependency revalidation requires superseded dependency receipts and unchanged approved unit")
    workflow = boundary["workflow_id"]
    prior = pointer(root, workflow, resolution["receipt"], historical=historical)
    completion = prior.get("execution_unit_completion", {})
    baseline = pointer(root, workflow, boundary["baseline"], historical=historical)
    if (prior.get("intent_digest") != boundary["intent_digest"]
            or prior.get("ordinary_success") is not True or prior.get("findings") != []
            or prior.get("pending") != [] or prior.get("staging_schedule") is not None
            or completion.get("unit_id") != uid
            or completion.get("scope_digest") != boundary["execution_unit_scope_digest"]
            or completion.get("projection_digest") != boundary["execution_unit_projection_digest"]
            or set(snapshot) != set(boundary["allowed_paths"])
            or completion.get("snapshot") != snapshot
            or any(not _file_identity(value) or baseline["entries"].get(path) != value
                   for path, value in snapshot.items())):
        reject("Dependency revalidation requires unchanged prior regular-file snapshot and pinned baseline")
    return {"contract": "knowledge-unit-dependency-revalidation/v1",
            "previous_receipt": resolution["receipt"], "previous_slot": old["slot_id"],
            "previous_dependencies": prior_deps, "current_dependencies": deps,
            "repair_entry": entry["sequence"]}


def make_completion(root, boundary, actual, *, state=None, plan=None, records=()):
    snapshot = unit_snapshot(root, boundary["allowed_paths"])
    proof = None
    if not actual:
        if state is None or plan is None:
            reject("Explicit unit success requires an actual delivery delta; no-op not approved")
        proof = dependency_revalidation(root, state, plan, records, boundary, snapshot)
    return {"unit_id": boundary["execution_unit_id"],
            "scope_digest": boundary["execution_unit_scope_digest"],
            "projection_digest": boundary["execution_unit_projection_digest"],
            "actual_paths": sorted(actual),
            "snapshot": snapshot, **({"revalidation": proof} if proof is not None else {})}


def verify_completion(root, boundary, receipt, payload, actual, *, historical=False,
                      state=None, plan=None, records=()):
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
            or set(value) != ({"unit_id", "scope_digest", "projection_digest", "actual_paths", "snapshot"}
                              | ({"revalidation"} if not actual else set()))
            or value["unit_id"] != boundary["execution_unit_id"]
            or value["scope_digest"] != boundary["execution_unit_scope_digest"]
            or value["projection_digest"] != boundary["execution_unit_projection_digest"]
            or value["actual_paths"] != sorted(set(actual))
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
    if not actual:
        if state is None or plan is None or value["revalidation"] != dependency_revalidation(
                root, state, plan, records, boundary, snapshot, historical=historical):
            reject("Dependency revalidation differs from approved prior completion")
    if not historical and snapshot != unit_snapshot(root, boundary["allowed_paths"]):
        reject("Accepted execution unit evidence is stale: " + boundary["execution_unit_id"])
    return value


def dependency_closure(units, ids):
    wanted=set(ids)
    pending=list(wanted)
    while pending:
        uid=pending.pop()
        if uid not in units:
            reject("Unknown dependency unit: "+uid)
        for dep in units[uid]["dependencies"]:
            if dep not in wanted:
                wanted.add(dep)
                pending.append(dep)
    return wanted


def completion_record(state, plan, records, intent_digest, uid):
    """Select current evidence, or a prior completion on an actual POST repair entry.

    Only disjoint, unstaged units under the same intent and mapping can be
    carried forward. Any new attempt shadows the prior completion, even if
    unsuccessful. This is evidence reuse, not a retry slot or stage authority.
    """
    from knowledge_core import logical_slot
    unit=by_id(plan)[uid]
    slot=logical_slot(state,intent_digest,execution_unit_id=uid,role=unit["role"])
    matches=[(b,e) for b,e in records if b["slot_id"]==slot]
    if not matches and not plan.get("unit_staging_candidate") and not handover_owners(plan):
        entry=post_repair_entry(state)
        if entry:
            matches=[(b,e) for b,e in records
                     if b.get("execution_unit_id")==uid and b.get("intent_digest")==intent_digest
                     and b.get("state")=="IMPLEMENTATION" and b.get("role")==unit["role"]
                     and type(b.get("entry_sequence")) is int
                     and 1<=b["entry_sequence"]<entry["sequence"]]
            if matches:
                b,_=matches[-1]
                original={**state,"history":state["history"][:b["entry_sequence"]],
                          "current_state":"IMPLEMENTATION"}
                if b["slot_id"]!=logical_slot(original,intent_digest,execution_unit_id=uid,role=unit["role"]):
                    reject("Carried unit completion differs from original logical entry")
    if not matches or matches[-1][1]["outcome"]!="accepted":
        reject("Required execution unit is not satisfied: "+uid)
    return matches[-1]


def verify_dependency_lineage(units, selected, result):
    """A new dependency receipt invalidates prior dependent satisfaction."""
    for uid,boundary in selected.items():
        expected={dep:result[dep] for dep in sorted(dependency_closure(units,units[uid]["dependencies"]))}
        if boundary.get("unit_dependency_receipts")!=expected:
            reject("Accepted execution unit dependency evidence was superseded: "+uid)


def satisfied_receipts(root, state, plan, records, intent_digest, ids, *, historical=False,
                       target_unit=None, active_boundary=None):
    """Resolve mandatory/dependency closure from committed immutable results only."""
    from knowledge_core import pointer
    from knowledge_result_lineage import committed_pointer, committed_payload
    units=by_id(plan)
    wanted=dependency_closure(units,ids)
    workflow = state["workflow_id"]
    schedule = None
    if plan.get("unit_staging_candidate"):
        scope = pointer(root,workflow,plan["scope_check"],historical=historical)
        schedule = scope["staging_schedule"]
    result = {}
    selected = {}
    for uid in sorted(wanted):
        unit = units[uid]
        b,e=completion_record(state,plan,records,intent_digest,uid)
        selected[uid]=b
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
        payload, errors = committed_payload(root,workflow,b,e,historical=historical)
        evidence = pointer(root, workflow, committed_pointer(root, workflow, b, e, "diagnostic", historical=historical),
                           historical=historical)
        if errors or not isinstance(payload, dict):
            reject("Accepted unit return evidence cannot be parsed")
        shared = handover_owners(plan)
        actual = evidence.get("actual_changed_paths", [])
        # Replay the completion against the history and receipt prefix that
        # existed when this boundary was allocated, not today's stage entry.
        position = next(i for i, (old, entry) in enumerate(records) if old == b and entry == e)
        boundary_state = {**state, "history": state["history"][:b["entry_sequence"]],
                          "current_state": "IMPLEMENTATION"}
        completion = verify_completion(root,b,receipt,payload,actual,historical=historical or bool(shared),
                                       state=boundary_state,plan=plan,records=records[:position])
        if shared:
            expected = _handover_frontier(root,state,plan,records,b,e,completion["snapshot"],
                                          historical=historical,target_unit=target_unit)
            protected = {path for path,(first,successor) in shared.items()
                         if first==uid and successor==target_unit}
            if active_boundary is not None and protected:
                baseline = pointer(root,workflow,active_boundary["baseline"],historical=historical)["entries"]
                if any(baseline.get(path)!=expected[path] for path in protected):
                    reject("Armed shared successor baseline differs from ownership frontier")
            if not historical:
                # During settlement only the active successor's explicitly
                # handed-over paths may differ from its pinned baseline.
                live_paths = set(expected) - (protected if active_boundary is not None else set())
                if unit_snapshot(root,live_paths)!={path:expected[path] for path in live_paths}:
                    reject("Accepted execution unit evidence is stale: " + uid)
        result[uid] = e["receipt"]
    verify_dependency_lineage(units,selected,result)
    return result


def dispatch_fields(root, state, plan, dispatch, scope, records, intent_digest, *, historical=False,
                    active_boundary=None):
    units = by_id(plan)
    if plan.get("planning_trace"):
        from knowledge_plan_trace import verify_retained,verify_dispatch
        graph=verify_retained(root,plan,historical=historical,
                              state=None if historical else state,approval=state["approval"])
        verify_dispatch(graph,plan,state["current_state"],dispatch.get("agent"),scope,
                        unit_id=dispatch.get("execution_unit_id"))
    if dispatch.get("agent") != "code_reviewer":
        verify_writable_paths(plan, scope)
    if not units or state["current_state"] != "IMPLEMENTATION":
        if isinstance(scope,list) and {p.casefold() for p in scope if isinstance(p,str)} & {
                p.casefold() for p in handover_owners(plan)}:
            reject("Shared implementation path requires its approved implementation owner")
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
    deps = satisfied_receipts(root, state, plan, records, intent_digest, unit["dependencies"],
                              historical=historical, target_unit=uid, active_boundary=active_boundary)
    return {"execution_unit_id": uid, "slot_version": 2,
            "execution_unit_projection_digest": plan["execution_unit_projection"]["units_digest"],
            "execution_unit_scope_digest": canonical_digest(unit["paths"]),
            "unit_dependency_receipts": deps}


def verify_boundary(root, state, plan, dispatch, boundary, records, *, historical=False, settling=False):
    expected = dispatch_fields(root, state, plan, dispatch, boundary.get("allowed_paths"),
                               records, boundary["intent_digest"], historical=historical,
                               active_boundary=boundary if settling or historical else None)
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
