"""W04: deterministic projection of explicitly declared implementation units.

The checked implementation plan is the authority; a normalized projection
is a receipt, not another editable task registry. No dispatch is enabled
by this module alone.
"""
import fnmatch
import os
import re
import stat
from itertools import takewhile
from pathlib import Path

from check_knowledge_targets import (
    CheckError, canonical_digest, digest_bytes, fenced_parts, flow_values,
    link_ancestor, parse_fields, relative_posix, scalar, COMMENT,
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
                if (not relative_posix(path) or re.search(r"[?*]", path)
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
                    if not relative_posix(path) or re.search(r"[?*]", path):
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
        # The unprofiled shared lane has exactly two required owners. An
        # explicit successor marks the path and directly depends on its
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
    from knowledge_delivery_revision import retain_bytes
    value = verify_source(plan, evidence_bytes(root, plan["plan_ref"], plan["plan_digest"]))
    verify_approved_scope(value, approval)
    raw = evidence_bytes(root, plan["plan_ref"], plan["plan_digest"])
    if retain_bytes(root, plan["workflow_id"], raw) != value["source_snapshot"]:
        reject("Execution unit source snapshot differs from reviewed bytes")


def verify_retained(root, plan, approval):
    """Validate retained evidence without reconstructing original plan hashes."""
    if "execution_unit_projection" not in plan:
        return None
    from knowledge_core import pointer
    raw = pointer(root, plan["workflow_id"],
                  plan["execution_unit_projection"]["source_snapshot"], json=False)
    value = verify_source(plan, raw)
    verify_approved_scope(value, approval)
    return value


UNIT_REVISION_CONTRACT = "knowledge-pre-unit-revision/v1"
POST_UNIT_REVISION_CONTRACT = "knowledge-post-unit-remediation/v1"


def declared_outcome(intent):
    """The reconciliation outcome this intent's own declaration gives."""
    if intent.get("enabled") is not True:
        return "not_enabled"
    declaration = intent["declaration"]
    return "passed" if declaration["targets"] or declaration["changes"] else "enabled_no_capture_required"


def pre_unit_revision(workflow, previous_ref, previous_plan_ref, old_intent, old_plan, plan, records):
    """No implementation allocation may predate a PRE revision.

    A changed unallocated mapping is checked under a new approval, not an
    inherited success or an implementation retry. Retain every prior result.
    """
    from knowledge_core import PASS
    if ("execution_unit_projection" not in old_plan or "execution_unit_projection" not in plan
            or plan.get("previous_intent_digest")!=previous_ref["sha256"]
            or old_plan.get("plan_digest")!=old_intent.get("plan_digest")
            or old_plan.get("workflow_id")!=workflow or plan.get("workflow_id")!=workflow
            or plan.get("outcome") not in PASS or old_plan.get("outcome") not in PASS
            or not records or any(b.get("state") not in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING")
                                  or b.get("execution_unit_id") for b,_ in records)):
        raise CheckError("execution_unit_revision_unsupported",
                         "Unit reapproval supports PRE revision before any implementation allocation")
    boundary,resolution=records[-1]
    if (boundary.get("state")!="PRE_IMPLEMENT_TESTING" or boundary.get("intent_digest")!=previous_ref["sha256"]
            or resolution.get("outcome")!="failed" or not resolution.get("receipt")
            or resolution.get("event")!="spec_or_scope_change_required"):
        reject("Unit revision requires the latest reconciled PRE scope-change return")
    return {"contract":UNIT_REVISION_CONTRACT,"previous_intent":previous_ref,
            "previous_plan_check":previous_plan_ref,"previous_result":resolution["receipt"],
            "prior_projection_digest":old_plan["execution_unit_projection"]["units_digest"],
            "projection_digest":plan["execution_unit_projection"]["units_digest"],
            "closed_count":len(records)}


def verify_post_unit_intent(root, previous, intent, plan):
    """The extension keeps the capture decision and continues the registry its last result really saw."""
    outcome = declared_outcome(previous)
    if declared_outcome(intent) != outcome or plan.get("outcome") != outcome:
        reject("Post-unit revision cannot change knowledge capture")
    if outcome != "passed":
        return
    from knowledge_core import pointer
    result = pointer(root, plan["workflow_id"], plan["unit_revision"]["previous_result"])
    if (any(intent.get(key) != previous.get(key) for key in ("declaration", "prospective_registry", "accuracy_docs"))
            or intent.get("transition_registry") != result["actual_registry"]
            or intent.get("transition_registry_digest") != result["registry_digest"]
            or intent.get("superseded_rationales") != []):
        reject("Post-unit revision must keep the exact knowledge declaration and the last reconciled registry")


def implementation_exit(history):
    """Latest entry that left IMPLEMENTATION with a completed unit aggregate, else None."""
    return next((entry for entry in reversed(history) if entry.get("execution_unit_aggregate")), None)


def _verify_retained_snapshot(root, state, plan, records, exit_entry, intent_digest, *, repaired=frozenset()):
    """Files the units delivered at `exit_entry` still hold their bytes; a verified repair may change `repaired`."""
    from knowledge_core import pointer
    original = {**state, "history": state["history"][:exit_entry["sequence"] - 1], "current_state": "IMPLEMENTATION"}
    prefix = [row for row in records if row[0]["entry_sequence"] < exit_entry["sequence"]]
    for uid, ref in exit_entry["execution_unit_aggregate"]["unit_receipts"].items():
        snapshot = pointer(root, state["workflow_id"], ref)["execution_unit_completion"]["snapshot"]
        if handover_owners(plan):
            owner, resolution = completion_record(original, plan, prefix, intent_digest, uid)
            if resolution["receipt"] != ref:
                reject("Post-unit revision retained owner differs from aggregate")
            snapshot = _handover_frontier(root, original, plan, prefix, owner, resolution, snapshot,
                                          target_unit=None)
        snapshot = {path: identity for path, identity in snapshot.items() if path not in repaired}
        if unit_snapshot(root, snapshot) != snapshot:
            reject("Post-unit revision retained implementation snapshot is stale")


def post_unit_revision(root, state, previous_ref, previous_plan_ref, old_intent, old_plan, plan, records):
    """Retain an already completed implementation across a first remediation approval.

    No prior unit is re-enrolled or declared successful under the new intent.
    Only a scope extension with unchanged unit mapping is supported. Records of
    earlier PRE approvals are split off by the frontier the prior plan pinned.
    The aggregate of the last implementation exit and the review route remain authoritative.
    """
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    history = state["history"]
    old_projection = old_plan.get("execution_unit_projection")
    projection = plan.get("execution_unit_projection")
    from check_knowledge_targets import INDEX, is_domain_doc
    outcome = declared_outcome(old_intent)
    added = set(plan["planned_paths"])-set(old_plan["planned_paths"])
    earlier = old_plan.get("unit_revision", {}).get("closed_count", 0)
    current_records = records[earlier:]
    if (not old_projection or not projection or not repair_intent_eligible(old_plan)
            or (outcome == "passed" and any(path.casefold()==INDEX.casefold() or is_domain_doc(path) for path in added))
            or plan.get("outcome") != outcome
            or plan.get("previous_intent_digest") != previous_ref["sha256"]
            or old_plan.get("plan_digest") != old_intent.get("plan_digest")
            or old_plan.get("workflow_id") != workflow or plan.get("workflow_id") != workflow
            or projection["units"] != old_projection["units"]
            or reuse_only_paths(old_plan)
            or any(not unit["required"] or unit.get("allow_dependency_revalidation")
                   for unit in by_id(old_plan).values())
            or not set(old_plan["planned_paths"]) < set(plan["planned_paths"])
            or {p.casefold() for p in added} & {p.casefold() for p in old_plan["planned_paths"]}
            or not current_records or any(b["intent_digest"] != previous_ref["sha256"] for b,_ in current_records)):
        raise CheckError("execution_unit_revision_unsupported",
                         "Post-allocation reapproval requires first disjoint remediation scope extension and unchanged unit mapping")
    route = history[-1]
    if (route.get("from_state"),route.get("event"),route.get("to_state")) != (
            "CODE_REVIEW","findings_found","REMEDIATION_APPROVAL"):
        reject("Post-unit revision requires actual review scope-expansion route")
    boundary,resolution = records[-1]
    if (boundary.get("state") != "CODE_REVIEW" or resolution.get("outcome") != "failed"
            or not resolution.get("completed_review_cycle") or resolution.get("event") != "findings_found"
            or route.get("resolution") != k["boundary_history"][-1]):
        reject("Post-unit revision requires latest completed scope-expanding review")
    exit_entry = implementation_exit(history)
    if exit_entry is None:
        reject("Post-unit revision lacks an implementation aggregate transition")
    if any(entry.get("intent") != previous_ref or entry.get("plan_check") != previous_plan_ref
           for entry in (route, exit_entry)):
        reject("Post-unit revision transition differs from predecessor intent or plan")
    _verify_retained_snapshot(root,state,old_plan,records,exit_entry,previous_ref["sha256"])
    if any(b["state"] == "IMPLEMENTATION" and b["entry_sequence"] >= exit_entry["sequence"] for b,_ in records):
        reject("Post-unit revision has unaccounted implementation allocations")
    result_boundary,result = records[-2] if len(records) >= 2 else ({},{})
    previous_result = result.get("receipt")
    if (result_boundary.get("state") != "TESTING" or result.get("outcome") != "accepted"
            or boundary["latest_result_sha256"] != previous_result["sha256"]):
        reject("Post-unit revision requires accepted final testing before review")
    return {"contract":POST_UNIT_REVISION_CONTRACT,"previous_intent":previous_ref,
            "previous_plan_check":previous_plan_ref,"previous_result":previous_result,
            "prior_projection_digest":old_projection["units_digest"],"projection_digest":projection["units_digest"],
            "closed_count":len(records),"entry_sequence":len(history),
            "aggregate":exit_entry["execution_unit_aggregate"]}


def unit_revision_approval(root, state, plan):
    """A remediation approval may extend scope, never reset implementation authority."""
    proof=plan.get("unit_revision",{})
    if proof.get("contract") != POST_UNIT_REVISION_CONTRACT:
        return
    from knowledge_core import pointer
    workflow,approval=state["workflow_id"],state["approval"]
    resolution=pointer(root,workflow,implementation_exit(state["history"])["resolution"])
    prior=pointer(root,workflow,resolution["boundary"])["approval_snapshot"]
    old_plan=pointer(root,workflow,proof["previous_plan_check"])
    added=set(plan["planned_paths"])-set(old_plan["planned_paths"])
    if (approval.get("remediation_status") not in ("approved","granted")
            or approval.get("knowledge_approval_ref") != approval.get("remediation_approval_ref")
            or any(sorted(approval.get(key,[])) != sorted(prior.get(key,[]))
                   for key in ("approved_scope","approved_verification_scope"))
            or set(approval.get("approved_remediation_scope",[])) != added
            or approval.get("approved_remediation_verification_scope",[])):
        reject("Post-unit revision approval must retain original role scope and authorize only the disjoint production extension")


REVIEW_VERDICTS=("findings_found","review_accepted")


def _last_departure(history,source,events=None):
    """Index of the latest ordinary departure from `source`, by one of `events` when given, else None."""
    return next((i for i in reversed(range(len(history))) if history[i]["from_state"]==source
                 and (events is None or history[i]["event"] in events)
                 and history[i].get("ordinary_decision")),None)


def missing_knowledge_repair(state):
    """Exact paths of the open missing-knowledge repair at the end of `state["history"]`, else None.

    The latest ordinary review verdict (`findings_found` or `review_accepted`) decides. A blocked
    review gives no verdict, so it, like approval and failed-test re-entries, neither widens nor
    drops the repair; the next verdict replaces it.
    """
    from knowledge_core import _require_role_scope
    history=state.get("history",[])
    i=_last_departure(history,"CODE_REVIEW",REVIEW_VERDICTS)
    paths=None if i is None else history[i].get("missing_knowledge")
    if paths is not None:
        # The edge is immutable; the approval belongs to each boundary.
        _require_role_scope(state["approval"],"implementer",paths)
    return paths


def _failed_test_returned(root,state):
    """Whether a delivered `failed` test report sent the open missing-knowledge repair back to REMEDIATION.

    Only the latest ordinary departure from TESTING after the repair edge counts. The status is the one its
    resolution received, never the live report, `testing.last_result` or the outcome.
    """
    history=state["history"]
    i=_last_departure(history,"TESTING")
    if (i is None or i<_last_departure(history,"CODE_REVIEW",REVIEW_VERDICTS)
            or (history[i]["event"],history[i]["to_state"])!=("production_failure","REMEDIATION")):
        return False
    from knowledge_core import pointer
    resolution=pointer(root,state["workflow_id"],history[i]["resolution"])
    return resolution.get("tester_report",{}).get("status")=="failed"


def repair_scope(root,state,scope,*,remediation_paths=None,boundary=None,graph=None):
    """The one writer scope of a missing-knowledge repair dispatch, or None when ordinary scope rules apply.

    Dispatch, claim, resolution and the live snapshot check all derive it here,
    each from its own history prefix and approval. An attempt writes every missing
    document. After a delivered `failed` test it may add approved production code: any part of it, or
    under the planning trace `graph` exactly the code of the REMEDIATION tasks. A debt
    remediation writes the path union of its bound receipts instead, inside that same
    authority: `remediation_paths` at prepare, else the committed arm of the recorded `boundary`.
    """
    if state["current_state"]!="REMEDIATION":
        return None
    documents=missing_knowledge_repair(state)
    if documents is None:
        return None
    if not isinstance(scope,list) or any(not isinstance(p,str) for p in scope):
        raise CheckError("core_transition_history_invalid","Missing-knowledge repair requires an exact path list")
    from knowledge_operations import _writer_scope, remediation_scope
    from knowledge_plan_trace import is_knowledge_path, verify_dispatch
    if remediation_paths is None and boundary is not None:
        remediation_paths=remediation_scope(root,state,boundary)
    debt=remediation_paths is not None
    code=({p for p in (remediation_paths if debt else scope) if not is_knowledge_path(p)}
          if _failed_test_returned(root,state) else set())
    required=remediation_paths if debt else sorted({*documents,*code})
    if not required or not set(required)<={*documents,*code}:
        raise CheckError("core_transition_history_invalid",
                         "Debt remediation must stay inside the missing-knowledge repair: "+", ".join(documents))
    if sorted(scope)!=required:
        raise CheckError("core_transition_history_invalid",
                         "Missing-knowledge repair must write exactly: "+", ".join(required))
    if code:
        _writer_scope(state,{"role":"implementer","allowed_paths":sorted(code)})
    verify_dispatch(graph,None,"REMEDIATION","implementer",required,
                    repair=set(required)-code,partial=debt)
    return required


def _refuse_retained_code(plan,scope,repair_paths):
    """After a post-unit revision a repair finishes documents the retained unit already owned, never its code."""
    from knowledge_plan_trace import is_knowledge_path
    documents={path for path in repair_paths or () if is_knowledge_path(path)}
    if isinstance(scope,list) and {path.casefold() for path in scope
                                   if isinstance(path,str) and path not in documents} & {
            path.casefold() for unit in by_id(plan).values() for path in unit["paths"]}:
        reject("Post-unit remediation cannot mutate retained implementation ownership")


def _repaired_paths(root,state,plan,records,intent_digest,graph):
    """Files a missing-knowledge repair under this intent wrote, or may be writing in the open boundary.

    Each boundary proves its own scope from its own prefix. A closed one counts only what it really
    changed, failed attempts and integrated work without a return included. `graph` is the planning
    trace the caller already verified for the current plan and approval, or None without one.
    """
    from knowledge_core import pointer
    workflow=state["workflow_id"]
    k=state["execution"]["project_knowledge"]
    active=k.get("outstanding_boundary")
    result=set()
    for b,e in [*records,*([(pointer(root,workflow,active),None)] if active else [])]:
        if b["intent_digest"]!=intent_digest or b["state"]!="REMEDIATION":
            continue
        paths=repair_scope(root,{**state,"history":state["history"][:b["entry_sequence"]],
                                 "current_state":"REMEDIATION","approval":b["approval_snapshot"]},
                           b["allowed_paths"],boundary=b,graph=graph)
        if paths is None:
            continue
        _refuse_retained_code(plan,b["allowed_paths"],paths)
        if e is None:
            changed=paths
        elif e.get("return") is not None:
            changed=pointer(root,workflow,e["receipt"])["actual_changed_paths"]
        else:
            attempt=k.get("attempts",{}).get(b["attempt_id"])
            receipt=pointer(root,workflow,attempt).get("receipt") if attempt else None
            changed=pointer(root,workflow,receipt)["paths"] if receipt else ()
        result.update(set(paths)&set(changed))
    return result


def verify_live_unit_revision(root,state,plan,graph):
    """Retained implementation of a post-unit revision stays untouched; binding already checked its proof."""
    proof=plan.get("unit_revision")
    if proof is None or proof["contract"]!=POST_UNIT_REVISION_CONTRACT:
        return
    from knowledge_core import pointer,closed
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    records=closed(root,workflow,k)
    _verify_retained_snapshot(root,state,pointer(root,workflow,proof["previous_plan_check"]),records,
                              implementation_exit(state["history"]),proof["previous_intent"]["sha256"],
                              repaired=_repaired_paths(root,state,plan,records,k["intent"]["sha256"],graph))
    unit_revision_approval(root,state,plan)


def _revised_by(plan, contract):
    """Whether a `contract` proof names the plan's exact predecessor intent and unit projection."""
    proof = plan.get("unit_revision")
    previous = plan.get("previous_intent_digest")
    return (previous is not None and isinstance(proof, dict) and proof.get("contract") == contract
            and isinstance(proof.get("previous_intent"), dict)
            and proof["previous_intent"].get("sha256") == previous
            and proof.get("projection_digest") == plan["execution_unit_projection"]["units_digest"])


def require_supported_execution(plan):
    """Fresh sequential units and narrow checked PRE/remediation reapproval; other lanes fail closed."""
    from check_knowledge_targets import INDEX, is_domain_doc
    from knowledge_core import PASS
    hops = handover_hops(plan)
    if any(len(chain) > 2 for chain in handover_chains(plan).values()):
        raise CheckError("execution_units_not_enabled", "Handover chains longer than one ordered pair are unsupported")
    if any(path == INDEX or is_domain_doc(path) for path, _, _ in hops):
        raise CheckError("execution_units_not_enabled", "Knowledge documents never transfer between implementation units")
    revalidation = any(unit.get("allow_dependency_revalidation") for unit in by_id(plan).values())
    if revalidation and hops and not shared_repair_enabled(plan):
        raise CheckError("execution_unit_revalidation_unsupported",
                         "Dependency revalidation requires a supported disjoint or ordered shared POST repair plan")
    if "execution_unit_projection" not in plan:
        if "unit_revision" in plan:
            reject("Unexpected unit revision without projection")
        return
    if (plan.get("outcome") not in PASS
            or not (repair_intent_eligible(plan) or _revised_by(plan, POST_UNIT_REVISION_CONTRACT))):
        raise CheckError("execution_units_not_enabled",
                         "Explicit units require a fresh plan or checked PRE/remediation reapproval")


BOUNDARY_FIELDS = {"execution_unit_id", "slot_version", "execution_unit_projection_digest",
                   "execution_unit_scope_digest", "unit_dependency_receipts", "unit_before"}


def slot_arguments(boundary):
    if "execution_unit_id" not in boundary:
        if BOUNDARY_FIELDS.intersection(boundary):
            reject("Partial execution unit boundary identity")
        return {"pre_unit_id": boundary["pre_unit"]["unit_id"]} if "pre_unit" in boundary else {}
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


def handover_chains(plan):
    """{shared path: owners in dependency order}; rank is the count of owners it depends on."""
    units = by_id(plan)
    marked = {path for row in units.values() for path in row.get("handover_paths", [])}
    result = {}
    for path in sorted(marked):
        ids = [uid for uid, row in units.items() if path in row["paths"]]
        ranks = {uid: len(dependency_closure(units, units[uid]["dependencies"]) & set(ids)) for uid in ids}
        result[path] = sorted(ids, key=lambda uid: ranks[uid])
    return result


def handover_hops(plan):
    """Every direct transfer as (path, predecessor, successor)."""
    return sorted((path, chain[index - 1], chain[index])
                  for path, chain in handover_chains(plan).items() for index in range(1, len(chain)))


def handover_owners(plan):
    """Two-owner view of each shared path."""
    return {path: (chain[0], chain[1]) for path, chain in handover_chains(plan).items() if len(chain) == 2}


def _file_identity(entry):
    return (isinstance(entry, dict) and set(entry) == {"sha256", "mode"}
            and isinstance(entry["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
            and type(entry["mode"]) is int and 0 <= entry["mode"] <= 0o7777)


def verify_unit_before_baseline(root, boundary, baseline):
    """Scoped before identities belonged to the retired S edit ledger; a boundary carrying one is refused."""
    if boundary.get("unit_before") is not None:
        raise CheckError("unit_edit_stale_bytes", "Scoped unit bytes changed between capture and dispatch baseline")


def verify_handover_baseline(plan, boundary, baseline):
    """Do not arm a successor that cannot produce a retained file identity."""
    paths=by_id(plan).get(boundary.get("execution_unit_id"),{}).get("handover_paths",[])
    if paths and any(not _file_identity(baseline["entries"].get(path)) for path in paths):
        reject("Shared handover requires all transferred files in the pinned dispatch baseline")


def handover_checkpoint(root, plan, boundary, receipt, actual, *, historical=False):
    """Verify the exact successor baseline/result chain, including failed returns.

    The predecessor remains satisfied only at a verified ordered ownership
    frontier. Failed successors retain their actual file identity, not success.
    Deletion/recreation is outside this lane; each hop is checked on its own.
    """
    from knowledge_core import pointer
    direct = {path: first for path, first, successor in handover_hops(plan)
              if successor == boundary.get("execution_unit_id")}
    paths = sorted(direct)
    if not paths:
        if "unit_handover" in receipt:
            reject("Unexpected shared ownership receipt")
        return None
    workflow = boundary["workflow_id"]
    predecessors = {path: boundary["unit_dependency_receipts"][direct[path]] for path in paths}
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


def _handover_frontier(root,state,plan,records,boundary,resolution,snapshot,*,target_unit):
    """Advance a predecessor's shared-path freshness only through checked successor receipts."""
    from knowledge_core import logical_slot, pointer
    result = dict(snapshot)
    workflow = state["workflow_id"]
    uid = boundary["execution_unit_id"]
    # Every later owner on a chain hands this unit's bytes on, one hop at a time.
    onward = {path: chain[chain.index(uid) + 1:] for path, chain in handover_chains(plan).items()
              if uid in chain[:-1]}
    if not onward:
        return result
    start = next(i for i,(b,e) in enumerate(records) if b==boundary and e==resolution)
    for later,closed in records[start+1:]:
        successor = later.get("execution_unit_id")
        transferred = sorted(path for path, owners in onward.items() if successor in owners)
        if not transferred:
            continue
        # A successor from an earlier stage entry (carried across a POST repair) derives its slot
        # from its own history prefix, like `completion_record`, not from today's entry.
        later_entry=later.get("entry_sequence")
        if type(later_entry) is not int or not 1<=later_entry<=len(state["history"]):
            reject("Shared successor lacks its exact stage entry")
        later_state={**state,"history":state["history"][:later_entry],"current_state":"IMPLEMENTATION"}
        if (later.get("intent_digest")!=boundary["intent_digest"]
                or later.get("slot_id")!=logical_slot(later_state,boundary["intent_digest"],
                    execution_unit_id=successor,role="implementer")
                or later.get("execution_unit_projection_digest")!=boundary["execution_unit_projection_digest"]
                or later.get("execution_unit_scope_digest")!=canonical_digest(by_id(plan)[successor]["paths"])
                or later.get("unit_dependency_receipts",{}).get(uid)!=resolution["receipt"]):
            reject("Shared successor does not retain predecessor ownership identity")
        # Unstarted/recovered attempts cannot advance an ownership snapshot.
        # Existing recovery authority validates their no-mutation evidence.
        if not closed.get("receipt"):
            continue
        receipt=pointer(root,workflow,closed["receipt"])
        if (receipt.get("intent_digest")!=boundary["intent_digest"]
                or receipt.get("findings")!=[]
                or receipt.get("ordinary_success")!=(closed["outcome"]=="accepted")):
            reject("Shared successor receipt is not a reconciled ordinary outcome")
        proof=handover_checkpoint(root,plan,later,receipt,receipt["actual_changed_paths"],historical=True)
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


def implementation_entry(state):
    """Latest stage entry into IMPLEMENTATION; self-loops and BLOCKED resumes keep it."""
    return next((item for item in reversed(state["history"])
                 if item["to_state"] == "IMPLEMENTATION"
                 and item["from_state"] not in ("IMPLEMENTATION", "BLOCKED")), None)


def post_repair_entry(state):
    entry = implementation_entry(state)
    if entry and entry["from_state"] == "TESTING" and entry.get("event") == "production_failure":
        return entry
    return None


def repair_intent_eligible(plan):
    """A fresh plan or a checked PRE revision, never a remediation revision.

    This predicate selects a supported combination, not dispatch authority:
    binding and context independently verify the retained lineage.
    """
    if plan.get("previous_intent_digest") is None:
        return plan.get("unit_revision") is None
    return _revised_by(plan, UNIT_REVISION_CONTRACT)


def shared_repair_enabled(plan):
    """Bound shared repair to one ordered two-owner pair."""
    units=by_id(plan)
    pairs=set(handover_owners(plan).values())
    return (repair_intent_eligible(plan) and len(units)==2 and len(pairs)==1
            and all(unit["required"] for unit in units.values())
            and all(units[successor].get("allow_dependency_revalidation") for _,successor in pairs))


def dependency_revalidation(root, state, plan, records, boundary, snapshot):
    """Authorize zero delta only against a prior completion and changed dependency receipts.

    The existing dispatch baseline is sparse. Require every unit path to have
    a retained regular-file identity; do not infer a missing entry from Git.
    The ordinary compile and reconciliation gates still apply.
    """
    from knowledge_core import logical_slot, pointer
    uid = boundary["execution_unit_id"]
    unit = by_id(plan).get(uid, {})
    entry = post_repair_entry(state)
    if (not entry or not unit.get("allow_dependency_revalidation")
            or (handover_hops(plan) and not shared_repair_enabled(plan))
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
            or not deps or set(deps) != set(prior_deps) or deps == prior_deps):
        reject("Dependency revalidation requires superseded dependency receipts and unchanged approved unit")
    workflow = boundary["workflow_id"]
    prior = pointer(root, workflow, resolution["receipt"])
    completion = prior.get("execution_unit_completion", {})
    baseline = pointer(root, workflow, boundary["baseline"])
    expected=dict(completion.get("snapshot",{}))
    shared_snapshot={}
    if shared_repair_enabled(plan):
        # Shared paths now belong to the current predecessor until the
        # successor revalidates. All other old successor bytes must be unchanged.
        for path,first,successor in handover_hops(plan):
            if successor!=uid:
                continue
            if deps.get(first)==prior_deps.get(first) or first not in deps:
                reject("Shared revalidation requires the superseding direct predecessor")
            owner,accepted=completion_record(state,plan,records,boundary["intent_digest"],first)
            if (accepted.get("receipt")!=deps[first] or owner.get("execution_unit_projection_digest")!=
                    boundary["execution_unit_projection_digest"]):
                reject("Shared revalidation predecessor differs from current approved completion")
            predecessor=pointer(root,workflow,deps[first])
            identity=predecessor.get("execution_unit_completion",{}).get("snapshot",{}).get(path)
            if (predecessor.get("intent_digest")!=boundary["intent_digest"]
                    or predecessor.get("ordinary_success") is not True
                    or predecessor.get("findings")!=[]
                    or predecessor.get("execution_unit_completion",{}).get("unit_id")!=first
                    or not _file_identity(identity)):
                reject("Shared revalidation lacks current accepted predecessor snapshot")
            expected[path]=identity
            shared_snapshot[path]=identity
        handover_checkpoint(root,plan,old,prior,completion.get("actual_paths",[]),historical=True)
    if (prior.get("intent_digest") != boundary["intent_digest"]
            or prior.get("ordinary_success") is not True or prior.get("findings") != []
            or completion.get("unit_id") != uid
            or completion.get("scope_digest") != boundary["execution_unit_scope_digest"]
            or completion.get("projection_digest") != boundary["execution_unit_projection_digest"]
            or set(snapshot) != set(unit["paths"])
            or expected != snapshot
            or any(not _file_identity(value) or baseline["entries"].get(path) != value
                   for path, value in snapshot.items())):
        reject("Dependency revalidation requires unchanged prior regular-file snapshot and pinned baseline")
    return {"contract": "knowledge-unit-dependency-revalidation/v1",
            "previous_receipt": resolution["receipt"], "previous_slot": old["slot_id"],
            "previous_dependencies": prior_deps, "current_dependencies": deps,
            "repair_entry": entry["sequence"],
            **({"shared_predecessor_snapshot":shared_snapshot} if shared_snapshot else {})}


def make_completion(root, boundary, actual, *, state=None, plan=None, records=()):
    """Completion of the whole approved unit, also when a debt remediation could write only part of it."""
    if not actual and (state is None or plan is None):
        reject("Explicit unit success requires an actual delivery delta; no-op not approved")
    snapshot = unit_snapshot(root, by_id(plan)[boundary["execution_unit_id"]]["paths"])
    proof = None
    if not actual:
        proof = dependency_revalidation(root, state, plan, records, boundary, snapshot)
    return {"unit_id": boundary["execution_unit_id"],
            "scope_digest": boundary["execution_unit_scope_digest"],
            "projection_digest": boundary["execution_unit_projection_digest"],
            "actual_paths": sorted(actual),
            "snapshot": snapshot, **({"revalidation": proof} if proof is not None else {})}


def verify_completion(root, boundary, receipt, payload, actual, *, historical=False,
                      state=None, plan=None, records=()):
    """`payload` is the return being accepted, None for a closed delivery whose receipt it already passed."""
    from knowledge_core import PASS
    value = receipt.get("execution_unit_completion")
    if (not isinstance(value, dict)
            or set(value) != ({"unit_id", "scope_digest", "projection_digest", "actual_paths", "snapshot"}
                              | ({"revalidation"} if not actual else set()))
            or value["unit_id"] != boundary["execution_unit_id"]
            or value["scope_digest"] != boundary["execution_unit_scope_digest"]
            or value["projection_digest"] != boundary["execution_unit_projection_digest"]
            or value["actual_paths"] != sorted(set(actual))
            or not set(actual) <= set(boundary["allowed_paths"])
            or receipt.get("ordinary_success") is not True or receipt.get("outcome") not in PASS
            or receipt.get("findings") != []
            or (payload is not None
                and (payload.get("result", {}).get("compile_validation", {}).get("result") != "passed"
                     or any(gap.get("blocking") for gap in payload.get("gaps", []))))):
        reject("Unit completion lacks substantive accepted result, compile or scope evidence")
    snapshot = value["snapshot"]
    # The scope digest names every path of the unit; `allowed_paths` is only what this attempt could write.
    if not isinstance(snapshot, dict) or canonical_digest(sorted(snapshot)) != boundary["execution_unit_scope_digest"]:
        reject("Unit completion snapshot does not cover exact approved paths")
    for entry in snapshot.values():
        if entry is not None and (not isinstance(entry, dict) or set(entry) != {"sha256", "mode"}
                or not isinstance(entry["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
                or type(entry["mode"]) is not int or entry["mode"] < 0):
            reject("Malformed retained unit file identity")
    if not actual:
        if state is None or plan is None or value["revalidation"] != dependency_revalidation(
                root, state, plan, records, boundary, snapshot):
            reject("Dependency revalidation differs from approved prior completion")
    if not historical and snapshot != unit_snapshot(root, snapshot):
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
    """Select current evidence, or a prior completion on an actual POST repair or rewind entry.

    Disjoint units under the same intent and mapping may carry on the POST repair route and on a
    `successor-rewind`; a shared owner never carries. Any new attempt shadows the prior completion,
    even if unsuccessful. This is evidence reuse, not retry or stage authority: `satisfied_receipts`
    still requires the effective head.
    The work identity is stable across stage entries, so records of this work are split by
    `entry_sequence`: only those of the current entry select directly; earlier ones carry
    solely under the rules above.
    """
    from knowledge_core import logical_slot
    unit=by_id(plan)[uid]
    slot=logical_slot(state,intent_digest,execution_unit_id=uid,role=unit["role"])
    opened=implementation_entry(state)
    entry=opened["sequence"]
    work=[(b,e) for b,e in records if b["slot_id"]==slot]
    matches=[(b,e) for b,e in work if b["entry_sequence"]>=entry]
    if not matches and not handover_hops(plan) and (opened.get("successor") or post_repair_entry(state)):
        matches=[(b,e) for b,e in work
                 if b.get("intent_digest")==intent_digest
                 and type(b.get("entry_sequence")) is int and 1<=b["entry_sequence"]<entry]
    if not matches or matches[-1][1]["outcome"]!="accepted":
        reject("Required execution unit is not satisfied: "+uid)
    return matches[-1]


def verify_dependency_lineage(units, selected, result):
    """A new dependency receipt invalidates prior dependent satisfaction."""
    for uid,boundary in selected.items():
        expected={dep:result[dep] for dep in sorted(dependency_closure(units,units[uid]["dependencies"]))}
        if boundary.get("unit_dependency_receipts")!=expected:
            reject("Accepted execution unit dependency evidence was superseded: "+uid)


def satisfied_receipts(root, state, plan, records, intent_digest, ids, *, target_unit=None, active_boundary=None):
    """Resolve mandatory/dependency closure from committed immutable results only.

    A head that a declared failure scope or a correction withdrew satisfies nothing until it is
    replaced.
    """
    from knowledge_core import effective_work, pointer
    units=by_id(plan)
    wanted=dependency_closure(units,ids)
    workflow = state["workflow_id"]
    result = {}
    selected = {}
    works = None
    k = (state.get("execution") or {}).get("project_knowledge") or {}
    if wanted and (post_repair_entry(state) or any(
            fact["kind"] == "successor" for group in k.get("publications") or [] for fact in group["facts"])):
        works = effective_work(root, state, records)
    for uid in sorted(wanted):
        unit = units[uid]
        b,e=completion_record(state,plan,records,intent_digest,uid)
        if works is not None:
            head = works[b["slot_id"]]["head"]
            if head is None or records[head][0]["dispatch_id"] != b["dispatch_id"]:
                reject("Required execution unit is not satisfied: "+uid)
        selected[uid]=b
        if (b.get("execution_unit_id") != uid or b.get("intent_digest") != intent_digest
                or b.get("execution_unit_projection_digest") != plan["execution_unit_projection"]["units_digest"]
                or b.get("execution_unit_scope_digest") != canonical_digest(unit["paths"])
                or not e.get("receipt") or not e.get("return")):
            reject("Accepted unit differs from approved identity: " + uid)
        receipt = pointer(root, workflow, e["receipt"])
        if receipt.get("intent_digest") != intent_digest:
            reject("Accepted unit reconciliation differs from approved intent")
        shared = handover_hops(plan)
        # Replay the completion against the history and receipt prefix that
        # existed when this boundary was allocated, not today's stage entry.
        position = next(i for i, (old, entry) in enumerate(records) if old == b and entry == e)
        boundary_state = {**state, "history": state["history"][:b["entry_sequence"]],
                          "current_state": "IMPLEMENTATION"}
        completion = verify_completion(root,b,receipt,None,receipt["actual_changed_paths"],
                                       historical=bool(shared),
                                       state=boundary_state,plan=plan,records=records[:position])
        if shared:
            expected = _handover_frontier(root,state,plan,records,b,e,completion["snapshot"],
                                          target_unit=target_unit)
            # The target will edit any path it inherits from this unit, directly or via a chain.
            protected = {path for path, chain in handover_chains(plan).items()
                         if uid in chain and target_unit in chain and chain.index(target_unit) > chain.index(uid)}
            if active_boundary is not None and protected:
                baseline = pointer(root,workflow,active_boundary["baseline"])["entries"]
                if any(baseline.get(path)!=expected[path] for path in protected):
                    reject("Armed shared successor baseline differs from ownership frontier")
            # During settlement only the active successor's explicitly
            # handed-over paths may differ from its pinned baseline.
            live_paths = set(expected) - (protected if active_boundary is not None else set())
            if unit_snapshot(root,live_paths)!={path:expected[path] for path in live_paths}:
                reject("Accepted execution unit evidence is stale: " + uid)
        result[uid] = e["receipt"]
    verify_dependency_lineage(units,selected,result)
    return result


def dispatch_fields(root, state, plan, dispatch, scope, records, intent_digest, *,
                    active_boundary=None, armed_before=None, remediation_paths=None, boundary=None):
    """Unit identity fields of a dispatch; its scope must equal the exact approved unit paths.

    `remediation_paths` is the sorted path union of the integration receipts a validated
    remediation binds (design §4.4); only then the scope is that union inside the unit, or inside
    the implementer tasks of default work, instead.
    `boundary` is the recorded boundary under verification; `repair_scope` reads its arm evidence.
    """
    from knowledge_plan_trace import verify_dispatch, verify_retained as verify_planning_trace
    units = by_id(plan)
    graph = verify_planning_trace(root, plan, state=state) if plan.get("planning_trace") else None
    repair_paths = repair_scope(root, state, scope, remediation_paths=remediation_paths,
                                boundary=boundary, graph=graph)
    if plan.get("unit_revision",{}).get("contract")==POST_UNIT_REVISION_CONTRACT:
        if state["current_state"]=="IMPLEMENTATION":
            reject("Post-unit remediation intent cannot allocate implementation units again")
        _refuse_retained_code(plan,scope,repair_paths)
    if repair_paths is None:
        verify_dispatch(graph,plan,state["current_state"],dispatch.get("agent"),scope,
                        unit_id=dispatch.get("execution_unit_id"),
                        partial=remediation_paths is not None and sorted(scope)==remediation_paths)
    if dispatch.get("agent") != "code_reviewer":
        verify_writable_paths(plan, scope)
    if not units or state["current_state"] != "IMPLEMENTATION":
        if isinstance(scope,list) and {p.casefold() for p in scope if isinstance(p,str)} & {
                path.casefold() for path,_,_ in handover_hops(plan)}:
            reject("Shared implementation path requires its approved implementation owner")
        if "execution_unit_id" in dispatch:
            reject("Explicit dispatch unit has no approved implementation mapping")
        if state["current_state"] == PRE_UNIT_STATE and dispatch.get("agent") == "tester":
            return pre_unit_fields(root, state, scope, records, intent_digest, retained=active_boundary,
                                   remediation_paths=remediation_paths)
        return {}
    uid = dispatch.get("execution_unit_id")
    if not isinstance(uid, str) or uid not in units:
        reject("Dispatch requires an exact approved execution unit ID")
    unit = units[uid]
    verify_approved_scope(plan["execution_unit_projection"], state["approval"])
    if remediation_paths is not None and (not remediation_paths or not set(remediation_paths) <= set(unit["paths"])):
        reject("Remediation scope must lie within its approved unit paths")
    if (dispatch.get("agent") != unit["role"] or not isinstance(scope, list)
            or any(not isinstance(p, str) for p in scope)
            or sorted(scope) != (unit["paths"] if remediation_paths is None else remediation_paths)):
        reject("Dispatch scope must equal the exact approved unit paths or bound remediation receipt paths")
    # Scoped before identities belonged to the retired S edit ledger; an armed one has no reader.
    if armed_before is not None:
        raise CheckError("unit_edit_stale_bytes", "Scoped unit bytes changed after the boundary was armed")
    deps = satisfied_receipts(root, state, plan, records, intent_digest, unit["dependencies"],
                              target_unit=uid, active_boundary=active_boundary)
    return {"execution_unit_id": uid, "slot_version": 2,
            "execution_unit_projection_digest": plan["execution_unit_projection"]["units_digest"],
            "execution_unit_scope_digest": canonical_digest(unit["paths"]),
            "unit_dependency_receipts": deps}


def verify_boundary(root, state, plan, dispatch, boundary, records, *, settling=False):
    expected = dispatch_fields(root, state, plan, dispatch, boundary.get("allowed_paths"),
                               records, boundary["intent_digest"],
                               active_boundary=boundary if settling else None,
                               armed_before=None if settling else boundary.get("unit_before"),
                               remediation_paths=_remediation_paths(root, state, plan, boundary),
                               boundary=boundary)
    if {k: boundary[k] for k in (*BOUNDARY_FIELDS, "pre_unit") if k in boundary} != expected:
        reject("Boundary differs from approved execution unit identity or dependencies")


def _remediation_paths(root, state, plan, boundary):
    """Bound receipt-path union of a named PRE or unit boundary narrower than its unit, or of a traced
    default implementer boundary; else None.

    Claim and resolution read the committed, validated remediation arm
    of this exact boundary; any other narrowed boundary keeps the full-scope refusal.
    """
    if "pre_unit" in boundary:
        if boundary.get("allowed_paths") == _pre_scope(boundary["pre_unit"], state["approval"]):
            return None
        from knowledge_operations import remediation_scope
        return remediation_scope(root, state, boundary)
    uid = boundary.get("execution_unit_id")
    unit = by_id(plan).get(uid) if isinstance(uid, str) else None
    if boundary.get("role") != "implementer" or (
            boundary.get("allowed_paths") == unit["paths"] if unit else not plan.get("planning_trace")):
        return None
    from knowledge_operations import remediation_scope
    return remediation_scope(root, state, boundary)


def aggregate(root, state, plan, records, intent_digest):
    units = by_id(plan)
    if not units:
        return None
    required = [uid for uid, unit in units.items() if unit["required"]]
    evidence = satisfied_receipts(root, state, plan, records, intent_digest, required)
    entry = implementation_entry(state)
    if entry.get("successor"):
        # Carried results alone never exit: a required unit, or the optional one the correction withdrew,
        # is delivered in this entry. Only a withdrawn result can have been delivered twice.
        accepted = [(b["execution_unit_id"], b["entry_sequence"] >= entry["sequence"]) for b, e in records
                    if b.get("execution_unit_id") and e["outcome"] == "accepted"]
        earlier = {uid for uid, current in accepted if not current}
        if not any(current and (uid in evidence or uid in earlier) for uid, current in accepted):
            reject("Implementation exit after a correction requires a current unit delivery")
    return {"projection_digest": plan["execution_unit_projection"]["units_digest"],
            "intent_digest": intent_digest, "unit_receipts": evidence}


# --- PRE units: (PRE_IMPLEMENT_TESTING, tester), separate from implementation units ---
# The PRE execution plan pins an ordered ``pre_units`` list. The ledger lives in
# ``execution.dispatch_return.pre_units`` and records one observation per closed
# occurrence; freshness is always recomputed on the current checkout. In core
# delivery that ledger only selects the next unit: heads come from accepted named
# boundaries, their sealed close observation and the pre-arm fingerprints each
# boundary pins, so a replay never reads today's files.
PRE_UNIT_STATE = "PRE_IMPLEMENT_TESTING"
PRE_UNIT_FIELDS = frozenset({"unit_id", "vector_ids", "selector", "test_write_scope", "required"})
PRE_UNIT_OPTIONAL = frozenset({"inputs"})
PRE_OBSERVATION_CONTRACT = "knowledge-pre-unit-observation/v1"
# Control and Git metadata never belong to a unit's observable inputs.
PRE_EXCLUDED = frozenset({".git", ".agents/orchestration/runtime"})
_GLOB = re.compile(r"[*?]")


def _pre_path(value):
    return (isinstance(value, str) and value and "\\" not in value and not value.startswith("/")
            and ":" not in value.split("/")[0]
            and all(segment not in {"", ".", ".."} for segment in value.split("/")))


def pre_units(plan):
    """Return ``(units, errors)``; ``units`` is None for a legacy single-unit PRE plan.

    Every defect is collected so one refusal names them all; a duplicated vector is
    named explicitly because a vector must have exactly one owning unit.
    """
    if not isinstance(plan, dict) or "pre_units" not in plan:
        return None, []
    units = plan["pre_units"]
    if not isinstance(units, list):
        return None, ["pre_units: ordered list required"]
    errors, seen, owner = [], set(), {}
    for index, unit in enumerate(units):
        label = f"pre_units[{index}]"
        if (not isinstance(unit, dict) or not PRE_UNIT_FIELDS <= set(unit)
                or set(unit) - PRE_UNIT_FIELDS - PRE_UNIT_OPTIONAL):
            errors.append(label + ": requires unit_id, vector_ids, selector, test_write_scope, required"
                          " and optional inputs only")
            continue
        uid = unit["unit_id"]
        if not isinstance(uid, str) or not IDENTIFIER.fullmatch(uid) or uid in seen:
            errors.append(label + ": invalid or duplicate unit_id")
            uid = label
        seen.add(uid)
        vectors = unit["vector_ids"]
        if (not isinstance(vectors, list) or not vectors or len(set(map(str, vectors))) != len(vectors)
                or any(not isinstance(v, str) or not v.strip() for v in vectors)):
            errors.append(label + ": vector_ids must be distinct nonempty IDs")
        else:
            for vector in vectors:
                if vector in owner:
                    errors.append(f"PRE vector {vector} is declared by more than one unit: {owner[vector]}, {uid}")
                else:
                    owner[vector] = uid
        if not isinstance(unit["selector"], str) or not unit["selector"].strip():
            errors.append(label + ": selector required")
        if type(unit["required"]) is not bool:
            errors.append(label + ": required must be boolean")
        for field in ("test_write_scope", "inputs"):
            values = unit.get(field, [])
            if (not isinstance(values, list) or len(set(map(str, values))) != len(values)
                    or not all(_pre_path(value) for value in values)):
                errors.append(f"{label}: {field} must list distinct workspace-relative paths")
    obligations = plan.get("obligations")
    declared = ({row.get("pre_obligation_id", row.get("obligation_id")) for row in obligations
                 if isinstance(row, dict)} if isinstance(obligations, list) else set())
    if not errors and set(owner) != declared:
        errors.append("pre_units must cover exactly the PRE obligations: "
                      + ", ".join(sorted(map(str, set(owner) ^ declared))))
    return units, errors


def _pre_join(directory, name):
    return name if directory == "." else directory + "/" + name


def _pre_workspace(root, base):
    """Every non-control file path below `base`, including dirty, untracked and ignored ones.

    Links and nested repositories are listed, never entered; a `base` inside a repository opens that one.
    """
    if any((base + "/").startswith(excluded + "/") for excluded in PRE_EXCLUDED):
        return []
    found = []
    for current, dirs, files in os.walk(root / base):
        directory = Path(current).relative_to(root).as_posix()
        kept = []
        for name in dirs:
            rel = _pre_join(directory, name)
            if name == ".git" or rel in PRE_EXCLUDED:
                continue
            path = Path(current, name)
            if path.is_symlink() or path.is_junction() or os.path.lexists(path / ".git"):
                found.append(rel)
            else:
                kept.append(name)
        dirs[:] = sorted(kept)
        found.extend(_pre_join(directory, name) for name in files)
    return sorted(found)


def _pre_entry(root, rel, overrides=None):
    if overrides and rel in overrides:
        info = overrides[rel]
        return {"kind": "file", "mode": 0o755 if info["mode"] & 0o100 else 0o644, "sha256": info["sha256"]}
    link = link_ancestor(root, rel)
    if link:
        # Record the link itself, also for a path behind it; never read through it.
        target = os.readlink(root / link).replace("\\", "/")
        inside = Path(os.path.realpath(root / link)).is_relative_to(root)
        return {"kind": "symlink", "target": target, "escapes": not inside}
    path = root / rel
    try:
        info = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return {"kind": "missing"}
    if stat.S_ISREG(info.st_mode):
        return {"kind": "file", "mode": 0o755 if info.st_mode & 0o100 else 0o644,
                "sha256": digest_bytes(path.read_bytes())}
    return {"kind": "directory" if stat.S_ISDIR(info.st_mode) else "other"}


def pre_inputs_sha256(root, scope, inputs, *, overrides=None):
    """Canonical fingerprint of a unit's own files and declared inputs on the current checkout.

    ``scope`` paths are literal; only ``inputs`` (None or empty adds nothing) follow the glob and
    directory rules. A pattern with no match keeps an explicit sentinel, so add, delete and rename
    all change the digest. A pattern whose literal prefix passes a link is that link.
    Checkout OID is provenance only and is not hashed.
    """
    root = Path(root).resolve()
    listings = {}
    patterns = {}
    for pattern in sorted(set(inputs or ())):
        base = "/".join(takewhile(lambda part: not _GLOB.search(part), pattern.split("/")))
        link = link_ancestor(root, base)
        if link:
            matched = [link]
        elif base != pattern or (root / pattern).is_dir():
            if base not in listings:
                listings[base] = _pre_workspace(root, base)
            prefix = pattern.rstrip("/") + "/"
            literal = pattern.replace("[", "[[]")  # brackets are file names here, not fnmatch classes
            matched = [rel for rel in listings[base]
                       if fnmatch.fnmatchcase(rel, literal) or rel.startswith(prefix)]
        else:
            matched = [pattern]
        patterns[pattern] = {rel: _pre_entry(root, rel, overrides) for rel in matched} or {"": "no_match"}
    return canonical_digest({"scope": {rel: _pre_entry(root, rel, overrides) for rel in sorted(set(scope))},
                             "inputs": patterns})


def pre_unit_sha256(root, unit):
    return pre_inputs_sha256(root, unit["test_write_scope"], unit.get("inputs"))


def pre_ledger(units, prior):
    """Carry the ledger only while it belongs to the same pinned unit declaration."""
    digest = canonical_digest(units)
    if isinstance(prior, dict) and prior.get("units_digest") == digest:
        return {"units_digest": digest, "results": dict(prior.get("results") or {}),
                "skipped": list(prior.get("skipped") or [])}
    return {"units_digest": digest, "results": {}, "skipped": []}


def withdrawn_heads(root, state):
    """Head keys a correction withdrew, with its publication; none without a publication log."""
    from knowledge_core import pointer
    from knowledge_projection import fold, has_envelope
    k = (state.get("execution") or {}).get("project_knowledge") or {}
    if not has_envelope(k):
        return {}
    return fold(k, lambda ref: pointer(root, state["workflow_id"], ref, historical=True))["invalidated"]


def _pre_exit(root, state):
    """Unit declaration the latest PRE exit closed on and its skip decisions; `({}, [])` before a named one."""
    from knowledge_core import pointer
    history, workflow = state["history"], state["workflow_id"]
    index = _last_departure(history, PRE_UNIT_STATE, ("baseline_ready",))
    if index is None:
        return {}, []
    resolution = pointer(root, workflow, history[index]["resolution"], historical=True)
    boundary = pointer(root, workflow, resolution["boundary"], historical=True)
    return boundary.get("pre_unit", {}), history[index].get("pre_skips", [])


def declared_inputs(root, state, receipt=None):
    """Input patterns of the PRE units in force now, or when the retained result `receipt` was taken.

    Only the declaration is read: hashes observed in PRE never judge later code.
    """
    from knowledge_core import pointer
    returned = (state.get("execution") or {}).get("dispatch_return") or {}
    boundary = None
    if receipt is not None:
        boundary = pointer(root, state["workflow_id"], receipt["boundary"], historical=True)
        state = {**state, "current_state": boundary["state"], "history": state["history"][:boundary["entry_sequence"]]}
    units = None
    if state["current_state"] != PRE_UNIT_STATE:
        units = _pre_exit(root, state)[0].get("units")
    elif boundary is not None:
        units = (boundary.get("pre_unit") or {}).get("units")
    elif isinstance(returned.get("pre_units"), dict):
        from knowledge_stage_evidence import tester_plan
        units, errors = pre_units(pointer(root, state["workflow_id"], tester_plan(root, state)))
        if errors:
            reject("Named PRE units changed after open: " + "; ".join(errors))
    return sorted({pattern for unit in units or () for pattern in unit.get("inputs") or ()})


def _pre_exit_skips(root, state, units, records):
    """Skip rows of the latest PRE exit; none once the declaration changed."""
    digest = canonical_digest(units)
    last = next((b for b, _ in reversed(records) if b["state"] == PRE_UNIT_STATE), {})
    if (last.get("pre_unit") or {}).get("units_digest") != digest:
        return []
    declared, skips = _pre_exit(root, state)
    if declared.get("units_digest") != digest:
        return []
    vectors = {unit["unit_id"]: unit["vector_ids"] for unit in units}
    return [{**row, "vector_ids": vectors[row["unit_id"]]} for row in skips]


def _pre_skip_ledger(root, state, units, prior, records):
    """The unit ledger with its effective skips only.

    Opening TESTING replaces the live ledger; its skips then come from the retained PRE exit. A skip
    whose decision a correction withdrew counts in neither.
    """
    ledger = pre_ledger(units, prior)
    if not isinstance(prior, dict):
        ledger["skipped"] = _pre_exit_skips(root, state, units, records)
    if ledger["skipped"]:
        from knowledge_projection import head_key
        withdrawn = withdrawn_heads(root, state)
        ledger["skipped"] = [row for row in ledger["skipped"]
                             if head_key({"kind": "evidence", "ref": row["decision_ref"]}) not in withdrawn]
    return ledger


def pre_work_id(workflow, unit_id):
    return [workflow, "tester", PRE_UNIT_STATE, unit_id]


def pre_fresh(root, unit, result):
    return (isinstance(result, dict)
            and result["observation"]["inputs_sha256"] == pre_unit_sha256(root, unit))


def pre_next_unit(root, units, ledger):
    """First unit in plan order without an effective fresh result or recorded skip."""
    skipped = {row["unit_id"] for row in ledger["skipped"]}
    for unit in units:
        if unit["unit_id"] not in skipped and not pre_fresh(root, unit, ledger["results"].get(unit["unit_id"])):
            return unit
    return None


def pre_dispatch(workflow, unit, ledger, occurrence=None):
    """Identity of the next occurrence; an unclosed retry keeps the same occurrence.

    `occurrence` is the one derived from core records; without them the ledger decides.
    """
    work = pre_work_id(workflow, unit["unit_id"])
    result = ledger["results"].get(unit["unit_id"])
    if occurrence is None:
        occurrence = result["occurrence"] + 1 if result else 1
    return {"unit_id": unit["unit_id"], "work_id": work, "occurrence_id": [work, occurrence]}


def pre_aggregate(root, units, ledger):
    """Required plus selected (unskipped) optional vectors, each needing exactly one fresh result.

    A skip is effective but never a pass; an empty aggregate is not itself a delivery.
    """
    skipped = {row["unit_id"] for row in ledger["skipped"]}
    vector_ids, results = [], {}
    for unit in units:
        if unit["unit_id"] in skipped:
            continue
        vector_ids.extend(unit["vector_ids"])
        result = ledger["results"].get(unit["unit_id"])
        if pre_fresh(root, unit, result):
            for vector in unit["vector_ids"]:
                results.setdefault(vector, []).append(
                    {"status": "fresh", "unit_id": unit["unit_id"], "occurrence": result["occurrence"],
                     "observation": result["observation"]})
    return {"vector_ids": vector_ids, "results": results, "skipped": list(ledger["skipped"]),
            "complete": all(len(results.get(vector, [])) == 1 for vector in vector_ids)}


def require_pre_aggregate(root, state):
    """``baseline_ready`` gate for a ``pre_units`` plan; a legacy PRE plan returns None.

    The aggregate is recomputed on the current checkout, so a unit staled by a later
    input write blocks the transition until it is rerun. The tester delivery itself is
    still checked separately: an empty aggregate is never a delivery.
    """
    import json
    from check_knowledge_targets import evidence_bytes
    plan = json.loads(evidence_bytes(root, state["artifacts"]["pre_test_execution_plan"]))
    units, errors = pre_units(plan)
    if units is None:
        return None
    if errors:
        raise CheckError("pre_aggregate_incomplete", "; ".join(errors))
    returned = state["execution"].get("dispatch_return") or {}
    ledger, _ = pre_effective(root, state, units, returned.get("pre_units"))
    value = pre_aggregate(root, units, ledger)
    missing = [vector for vector in value["vector_ids"] if len(value["results"].get(vector, [])) != 1]
    if missing:
        raise CheckError("pre_aggregate_incomplete",
                         "PRE aggregate lacks exactly one fresh result for: " + ", ".join(missing))
    return value


# --- Named PRE units in core delivery (contract effective-work) ---


def _pre_unit(value):
    return next(unit for unit in value["units"] if unit["unit_id"] == value["unit_id"])


def _reject_pre_scope(value, detail=""):
    reject("Named PRE dispatch scope must equal the approved write scope of unit " + value["unit_id"] + detail)


def _pre_scope(value, approval):
    """Write paths the dispatched unit declares, `[]` included; its dispatch must name exactly these.

    A declaration outside the tester approval is refused whole, never reduced to its approved part.
    """
    approved = {path for key in ("approved_verification_scope", "approved_remediation_verification_scope")
                for path in approval.get(key) or []}
    declared = sorted(_pre_unit(value)["test_write_scope"])
    foreign = [path for path in declared if path not in approved]
    if foreign:
        _reject_pre_scope(value, "; it declares unapproved paths: " + ", ".join(foreign))
    return declared


def seal_pre_unit(root, workflow, active, boundary, observation):
    """Retain the first post-integration observation of one armed named unit; returns its pointer."""
    from knowledge_bootstrap import store
    return store(root, workflow, "pre-unit-observation", _pre_seal(workflow, active, boundary, observation))


def _pre_seal(workflow, active, boundary, observation):
    unit = boundary["pre_unit"]
    return {"contract": PRE_OBSERVATION_CONTRACT, "workflow_id": workflow, "boundary": active,
            "cycle_token": boundary["tester_cycle_token"], "unit_id": unit["unit_id"],
            "occurrence": unit["occurrence"], "units_digest": unit["units_digest"],
            "vector_ids": _pre_unit(unit)["vector_ids"], "observation": observation}


def pre_sealed(root, workflow, active, boundary, receipt):
    """Observation an accepted named delivery pins; anything else is no head."""
    from knowledge_core import pointer
    value = pointer(root, workflow, receipt.get("pre_unit_observation"), historical=True)
    observation = value.get("observation")
    if (not isinstance(observation, dict) or set(observation) != {"checkout_oid", "inputs_sha256", "publication_seq"}
            or value != _pre_seal(workflow, active, boundary, observation)):
        reject("Accepted named PRE result lacks its exact sealed close observation")
    return value


def _pre_slot(state, unit):
    from knowledge_core import logical_slot
    return logical_slot(state, None, pre_unit_id=unit["unit_id"])


def _pre_heads(root, state, units, records):
    """Effective accepted result per unit: its sealed pointer and record."""
    from knowledge_core import effective_work, pointer
    workflow = state["workflow_id"]
    works = effective_work(root, state, records)
    heads = {}
    for unit in units:
        index = works.get(_pre_slot(state, unit), {}).get("head")
        if index is None:
            continue
        boundary, resolution = records[index]
        receipt = pointer(root, workflow, resolution["receipt"], historical=True)
        value = pre_sealed(root, workflow, resolution["boundary"], boundary, receipt)
        heads[unit["unit_id"]] = {"sealed": receipt["pre_unit_observation"], "value": value}
    return heads


def _pre_settled(row, head, digest):
    """Skipped, or fresh: same declaration and the fingerprint its close sealed."""
    return row["skip"] is not None or (
        head is not None and head["value"]["units_digest"] == digest
        and head["value"]["observation"]["inputs_sha256"] == row["inputs_sha256"])


def _pre_occurrence(state, unit, records):
    from knowledge_projection import opens_occurrence
    slot = _pre_slot(state, unit)
    prior = [(b, e) for b, e in records if b["slot_id"] == slot]
    if not prior:
        return 1
    boundary, resolution = prior[-1]
    visited = [entry["to_state"] for entry in state["history"][boundary["entry_sequence"]:]]
    return boundary["pre_unit"]["occurrence"] + opens_occurrence(
        PRE_UNIT_STATE, resolution["outcome"] == "accepted", visited)


def _pre_observe(root, state, units, records, skips, *, complete=False):
    """Host-computed rows on this checkout, up to the first open unit or over every unit."""
    digest = canonical_digest(units)
    heads = _pre_heads(root, state, units, records)
    decisions = {row["unit_id"]: row["decision_ref"] for row in skips}
    rows = []
    for unit in units:
        head, skip = heads.get(unit["unit_id"]), decisions.get(unit["unit_id"])
        rows.append({"unit_id": unit["unit_id"], "result": (head or {}).get("sealed"), "skip": skip,
                     "inputs_sha256": None if skip else pre_unit_sha256(root, unit)})
        if not complete and not _pre_settled(rows[-1], head, digest):
            break
    return {"units": units, "units_digest": digest, "observations": rows}


def verify_pre_rows(root, state, value, records, *, complete=False):
    """Judge pinned observations against the sealed results, never today's files.

    A dispatch covers the ordered prefix through the first unit without a fresh result or recorded
    skip; a `complete` exit covers every unit and leaves none open.
    """
    from knowledge_core import pointer
    from knowledge_projection import head_key
    units, rows = value["units"], value["observations"]
    if (canonical_digest(units) != value["units_digest"] or not rows
            or [row["unit_id"] for row in rows] != [unit["unit_id"] for unit in units[:len(rows)]]):
        reject("Named PRE observations differ from their unit declaration")
    heads = _pre_heads(root, state, units, records)
    withdrawn = withdrawn_heads(root, state) if any(row.get("skip") is not None for row in rows) else {}
    settled = []
    for unit, row in zip(units, rows):
        head = heads.get(unit["unit_id"])
        if (set(row) != {"unit_id", "result", "skip", "inputs_sha256"} or row["result"] != (head or {}).get("sealed")
                or (row["skip"] is None) != isinstance(row["inputs_sha256"], str)
                or (row["skip"] is not None and unit["required"])):
            reject("Named PRE observation differs from its retained result or skip: " + unit["unit_id"])
        if row["skip"] is not None:
            if head_key({"kind": "evidence", "ref": row["skip"]}) in withdrawn:
                reject("Named PRE observation rests on a withdrawn skip decision: " + unit["unit_id"])
            pointer(root, state["workflow_id"], row["skip"], json=False, historical=True)
        settled.append(_pre_settled(row, head, value["units_digest"]))
    if complete:
        if len(rows) != len(units) or not all(settled):
            reject("Named PRE exit lacks a fresh result or recorded skip for every unit")
        return
    if not all(settled[:-1]) or rows[-1]["unit_id"] != value["unit_id"]:
        reject("Named PRE dispatch must select the first missing or stale unit")
    if settled[-1]:
        raise CheckError("retry_predecessor_invalid", "PRE unit already has a fresh result or recorded skip: "
                         + value["unit_id"])
    if value["occurrence"] != _pre_occurrence(state, _pre_unit(value), records):
        reject("Named PRE occurrence differs from its retained attempts")


def pre_unit_fields(root, state, scope, records, intent_digest, *, retained=None, remediation_paths=None):
    """Named PRE identity of a tester dispatch with its pinned pre-arm observations; {} for a default PRE.

    Arm and claim observe the live ledger and checkout. Settlement passes the `retained`
    boundary, because its own delta has changed the files since.
    """
    from knowledge_core import pointer
    returned = (state.get("execution") or {}).get("dispatch_return") or {}
    value = None
    if retained is not None:
        value = retained.get("pre_unit")
    elif isinstance(returned.get("pre_units"), dict):
        from knowledge_stage_evidence import tester_plan
        units, errors = pre_units(pointer(root, state["workflow_id"], tester_plan(root, state)))
        if errors or units is None:
            reject("Named PRE units changed after open: " + "; ".join(errors or ["pre_units removed"]))
        if units:
            value = _pre_observe(root, state, units, records,
                                 _pre_skip_ledger(root, state, units, returned["pre_units"], records)["skipped"])
            current = returned.get("pre_unit") or {}
            value["unit_id"] = value["observations"][-1]["unit_id"]
            value["occurrence"] = _pre_occurrence(state, _pre_unit(value), records)
            if [current.get("unit_id"), (current.get("occurrence_id") or [None])[-1]] != [
                    value["unit_id"], value["occurrence"]]:
                reject("Opened PRE unit is no longer the next one; open the tester stage again")
    # Another declaration under the same intent would relabel closed work as new work.
    digest = None if value is None else value["units_digest"]
    if any(b["state"] == PRE_UNIT_STATE and b.get("intent_digest") == intent_digest
           and (b.get("pre_unit") or {}).get("units_digest") != digest for b, _ in records):
        reject("Changing the PRE unit declaration requires an approved plan revision")
    if value is None:
        return {}
    verify_pre_rows(root, state, value, records)
    declared = _pre_scope(value, state["approval"])
    # Only a verified nonempty receipt union inside the declaration may narrow it (design §4.4).
    narrowed = remediation_paths is not None
    if (not isinstance(scope, list) or sorted(scope) != (remediation_paths if narrowed else declared)
            or (narrowed and not (remediation_paths and set(remediation_paths) <= set(declared)))):
        _reject_pre_scope(value)
    return {"pre_unit": value}


def pre_effective(root, state, units, prior):
    """The unit ledger with core results taken only from accepted named heads, and the next occurrences.

    Without a named core boundary (a non-core stage, a default or a legacy PRE) its results are unchanged.
    """
    k = (state.get("execution") or {}).get("project_knowledge") or {}
    records = []
    if k.get("boundary_history"):
        from knowledge_core import closed
        records = closed(root, state["workflow_id"], k)
    ledger = _pre_skip_ledger(root, state, units, prior, records)
    if not any("pre_unit" in boundary for boundary, _ in records):
        return ledger, {}
    ledger["results"] = {
        uid: {"occurrence": head["value"]["occurrence"], "vector_ids": head["value"]["vector_ids"],
              "observation": head["value"]["observation"], "sealed": head["sealed"]}
        for uid, head in _pre_heads(root, state, units, records).items()
        if head["value"]["units_digest"] == ledger["units_digest"]}
    return ledger, {unit["unit_id"]: _pre_occurrence(state, unit, records) for unit in units}


def pre_exit_proof(root, state):
    """Skip decisions of a complete named PRE exit; none when the closing dispatch named no unit."""
    from knowledge_core import closed
    k = state["execution"]["project_knowledge"]
    records = closed(root, state["workflow_id"], k)
    if not records or "pre_unit" not in records[-1][0]:
        return []
    units = records[-1][0]["pre_unit"]["units"]
    skips = _pre_skip_ledger(root, state, units, state["execution"]["dispatch_return"].get("pre_units"),
                             records)["skipped"]
    value = _pre_observe(root, state, units, records, skips, complete=True)
    verify_pre_rows(root, state, value, records, complete=True)
    return [{"unit_id": row["unit_id"], "decision_ref": row["skip"]}
            for row in value["observations"] if row["skip"] is not None]
