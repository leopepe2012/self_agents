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
from workflow_definition import s_profile

CONTRACT = "knowledge-execution-units/v1"
DECLARATION = re.compile(r"^\s*execution_units\s*:")
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,127}")
FIELDS = {"unit_id", "state", "role", "required", "dependencies", "change_ids", "paths"}
OPTIONAL_FIELDS = {"reuse_only_paths", "handover_paths", "task_ids", "allow_dependency_revalidation"}


def reject(message):
    raise CheckError("execution_unit_projection_invalid", message)


def _s(state):
    """Verified S profile of a core state; a fixture without project knowledge is legacy."""
    k = ((state or {}).get("execution") or {}).get("project_knowledge")
    return isinstance(k, dict) and s_profile(k)


def _chain_order(units, ids, marked, path):
    """Order one shared path's owners by dependency, never by declaration order or ID.

    Each owner must transitively depend on exactly the owners before it, so the
    order is unique; branching or missing edges leave it ambiguous.
    """
    if len(ids) < 2 or not all(units[uid]["required"] for uid in ids):
        raise ValueError("Shared path requires mandatory owners: " + path)
    wanted = set(ids)
    ranks = {uid: dependency_closure(units, units[uid]["dependencies"]) & wanted for uid in ids}
    order = sorted(ids, key=lambda uid: len(ranks[uid]))
    if any(ranks[uid] != set(order[:index]) for index, uid in enumerate(order)):
        raise ValueError("Shared path owners require one dependency order: " + path)
    if (set(marked) != set(order[1:])
            or any(order[index - 1] not in units[order[index]]["dependencies"] for index in range(1, len(order)))):
        raise ValueError("Every handover requires an explicit successor and direct dependency: " + path)
    return order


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


def projection(raw, planned_paths, *, chain=False):
    """Derive identity from one explicit fenced declaration, never prose.

    No declaration means legacy implicit-unit semantics. This initial slice
    accepts IMPLEMENTATION / implementer mapping with exact paths. Shared
    paths require explicit ordered two-owner handover; only a verified S
    context (`chain`) admits longer dependency-ordered handover chains.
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
        # The unprofiled shared lane has exactly two required owners. An
        # explicit successor marks the path and directly depends on its
        # predecessor. Neither overlap nor lexical ordering grants authority.
        for key, ids in owners.items():
            path = path_names[key]
            successors = [uid for uid in ids if path in units[uid].get("handover_paths", [])]
            if len(ids) == 1 and not successors:
                continue
            if chain:
                _chain_order(units, ids, successors, path)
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


def projection_receipt(raw, planned_paths, workflow, *, chain=False):
    """Review-time receipt; the content-addressed snapshot is not written here."""
    from knowledge_delivery_revision import snapshot_ref
    value = projection(raw, planned_paths, chain=chain)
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


def verify_source(plan, raw, *, chain=False):
    """Recompute the normalized mapping from original bytes, not mutable aliases."""
    expected = projection_receipt(raw, plan["planned_paths"], plan["workflow_id"], chain=chain)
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


def retain_source(root, plan, approval, *, chain=False):
    """Use the existing immutable artifact store; caller owns the state CAS."""
    if "execution_unit_projection" not in plan:
        return
    from check_knowledge_targets import evidence_bytes
    from knowledge_artifact_history import retain_bytes
    value = verify_source(plan, evidence_bytes(root, plan["plan_ref"], plan["plan_digest"]), chain=chain)
    verify_approved_scope(value, approval)
    raw = evidence_bytes(root, plan["plan_ref"], plan["plan_digest"])
    if retain_bytes(root, plan["workflow_id"], raw) != value["source_snapshot"]:
        reject("Execution unit source snapshot differs from reviewed bytes")


def verify_retained(root, plan, approval, *, historical=False, chain=False):
    """Validate retained evidence without reconstructing original plan hashes."""
    if "execution_unit_projection" not in plan:
        return None
    from knowledge_core import pointer
    raw = pointer(root, plan["workflow_id"],
                  plan["execution_unit_projection"]["source_snapshot"],
                  json=False, historical=historical)
    value = verify_source(plan, raw, chain=chain)
    verify_approved_scope(value, approval)
    return value


UNIT_REVISION_CONTRACT = "knowledge-pre-unit-revision/v1"
POST_UNIT_REVISION_CONTRACT = "knowledge-post-unit-remediation/v1"


def pre_unit_revision(root, workflow, previous_ref, previous_plan_ref, old_intent, old_plan,
                      plan, scope, records, *, historical=False):
    """Existing PRE reapproval route, with independently checked ancestors."""
    from knowledge_staging_schedule import unit_schedule
    if unit_schedule(old_intent.get("staging_schedule")) and old_intent.get("previous_intent_digest"):
        verify_pre_migration_chain(root,workflow,previous_ref,old_intent,old_plan,records)
    return _derive_pre_unit_revision(root,workflow,previous_ref,previous_plan_ref,old_intent,
                                     old_plan,plan,scope,records,historical=historical)


def _derive_pre_unit_revision(root, workflow, previous_ref, previous_plan_ref, old_intent, old_plan,
                              plan, scope, records, *, historical=False):
    """No implementation allocation may predate a PRE revision.

    A changed unallocated mapping is checked under a new approval, not an
    inherited success or an implementation retry. Retain every prior result.
    """
    from knowledge_core import pointer
    from knowledge_result_lineage import committed_payload
    from knowledge_staging_schedule import (unit_schedule, LOGICAL_MIGRATION_CONTRACT, _debt_keys,
                                            logical_migration,split_migration_prefix,validate_migration)
    schedule=old_intent.get("staging_schedule")
    prior_migration=logical_migration(old_plan)
    logical=(unit_schedule(schedule) and schedule==scope.get("staging_schedule")
             and old_intent.get("enabled") is True
             and old_plan.get("outcome")=="passed" and plan.get("outcome")=="passed"
             and bool(old_plan.get("unit_staging_candidate")) and bool(plan.get("unit_staging_candidate")))
    if logical:
        validate_migration(old_intent,schedule,prior_migration)
        if prior_migration is not None:
            _,current=split_migration_prefix(prior_migration,records,previous_ref["sha256"])
            logical=bool(current)
        else:
            logical=all(b.get("intent_digest")==previous_ref["sha256"] for b,_ in records)
    if ("execution_unit_projection" not in old_plan or "execution_unit_projection" not in plan
            or (not logical and (schedule is not None or scope.get("staging_schedule") is not None))
            or plan.get("previous_intent_digest")!=previous_ref["sha256"]
            or old_plan.get("plan_digest")!=old_intent.get("plan_digest")
            or old_plan.get("workflow_id")!=workflow or plan.get("workflow_id")!=workflow
            or (not logical and (plan.get("outcome") not in ("not_enabled","enabled_no_capture_required")
                or old_plan.get("outcome") not in ("not_enabled","enabled_no_capture_required")))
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
            or receipt.get("findings")!=[]
            or (not logical and (receipt.get("pending")!=[]
                or receipt.get("outcome") not in ("not_enabled","enabled_no_capture_required")))
            or receipt.get("ordinary_success") is not False
            or boundary.get("approval_snapshot",{}).get("knowledge_approval_ref")!=old_intent["approval_ref"]):
        reject("Unit revision requires exact reconciled debt-free PRE evidence")
    verify_retained(root,old_plan,boundary["approval_snapshot"],historical=historical)
    migration={}
    if logical:
        provenance=pointer(root,workflow,boundary["intent_provenance"],historical=historical)
        if provenance.get("intent")!=previous_ref or provenance.get("plan_check")!=previous_plan_ref:
            reject("Logical PRE revision differs from retained predecessor plan approval")
        debt=verify_retained_unit_debt(root,workflow,records,len(records)-1,receipt,schedule,historical=historical)
        pending=_debt_keys(receipt.get("pending"),set(old_intent["planned_paths"]))
        if not pending or debt["disposition"]!="deferred" or receipt.get("outcome")!="pending":
            reject("Logical PRE revision requires retained outstanding debt on a reconciled scope-change return")
        declaration=old_intent["declaration"]
        migration={"logical_debt_migration":{
            "contract":LOGICAL_MIGRATION_CONTRACT,"schedule_digest":canonical_digest(schedule),
            "declaration_digest":old_intent["declaration_digest"],
            "planned_paths":old_intent["planned_paths"],
            "pending":[list(key) for key in sorted(pending)],
            "registry_identity":canonical_digest(receipt["actual_registry"]),
            "registry_digest":receipt["registry_digest"],"snapshot_digest":receipt["snapshot_digest"],
            "fulfilled_docs":sorted(set(old_intent["fulfilled_docs"]) |
                {target["doc"] for cap,target in declaration["targets"].items()
                 if ("target_doc_pending",cap,target["doc"]) not in pending})}}
        if prior_migration is not None:
            migration["previous_migration_digest"]=canonical_digest(prior_migration)
    return {"contract":UNIT_REVISION_CONTRACT,"previous_intent":previous_ref,
            "previous_plan_check":previous_plan_ref,"previous_result":previous_result,
            "prior_projection_digest":old_plan["execution_unit_projection"]["units_digest"],
            "projection_digest":plan["execution_unit_projection"]["units_digest"],
            "closed_count":len(records),"closed_digest":canonical_digest(records),**migration}


def verify_pre_migration_chain(root,workflow,intent_ref,intent,plan,records):
    """Iteratively rederive each retained PRE debt migration, without trusting
    a claimed predecessor digest or recursively replaying an unbounded chain.
    Only the current intent may have later implementation allocations.
    """
    from knowledge_core import pointer
    from knowledge_staging_schedule import logical_migration,split_migration_prefix,validate_migration
    seen=set()
    while intent.get("previous_intent_digest") is not None:
        digest=intent_ref["sha256"]
        if digest in seen:
            reject("Logical PRE migration contains a predecessor cycle")
        seen.add(digest)
        proof=logical_migration(plan)
        validate_migration(intent,intent.get("staging_schedule"),proof)
        prefix,_=split_migration_prefix(proof,records,digest)
        predecessor_ref=proof["previous_intent"]
        predecessor_plan_ref=proof["previous_plan_check"]
        predecessor=pointer(root,workflow,predecessor_ref,historical=True)
        predecessor_plan=pointer(root,workflow,predecessor_plan_ref,historical=True)
        scope=pointer(root,workflow,plan["scope_check"],historical=True)
        expected=_derive_pre_unit_revision(root,workflow,predecessor_ref,predecessor_plan_ref,
                    predecessor,predecessor_plan,plan,scope,prefix,historical=True)
        verify_pre_migration_intent(predecessor,intent,plan)
        if proof!=expected or intent["approval_ref"]==predecessor["approval_ref"]:
            reject("Logical PRE migration ancestor differs from exact approved lineage")
        intent_ref,intent,plan,records=predecessor_ref,predecessor,predecessor_plan,prefix
    validate_migration(intent,intent.get("staging_schedule"),logical_migration(plan))
    if any(b.get("intent_digest")!=intent_ref["sha256"] for b,_ in records):
        reject("Logical PRE migration origin differs from retained first intent")


def verify_pre_migration_intent(previous,intent,plan):
    from knowledge_staging_schedule import logical_migration,validate_migration
    proof=logical_migration(plan)
    if proof is None:
        return
    anchor=validate_migration(intent,intent.get("staging_schedule"),proof)
    if (intent.get("enabled") is not True or intent.get("staging_schedule")!=previous.get("staging_schedule")
            or intent.get("declaration")!=previous.get("declaration")
            or intent.get("prospective_registry")!=previous.get("prospective_registry")
            or intent.get("accuracy_docs")!=previous.get("accuracy_docs")
            or intent.get("superseded_rationales")!=[]
            or anchor["planned_paths"]!=previous.get("planned_paths")):
        reject("Logical PRE revision must retain exact declaration, schedule and migrated obligations")


def debt_free_unit_intent(intent, outcome):
    """Only disabled or enabled no-capture intents qualify for this lane."""
    if outcome=="not_enabled":
        return intent.get("enabled") is False
    declaration=intent.get("declaration")
    return (outcome=="enabled_no_capture_required" and intent.get("enabled") is True
            and isinstance(declaration,dict) and declaration.get("targets")=={}
            and declaration.get("changes")=={} and not declaration.get("bootstrap"))


SETTLED_CAPTURE_REVISION_CONTRACT = "knowledge-settled-capture-revision/v1"


def verify_post_unit_intent(previous, intent, plan):
    """Verify the new intent against retained debt-free authority, not today's declarations."""
    proof = plan.get("unit_revision", {}).get("settled_capture")
    if proof is None:
        if not debt_free_unit_intent(intent, plan.get("outcome")):
            reject("Post-unit revision cannot introduce knowledge capture debt")
        return
    if (not isinstance(proof,dict) or proof.get("contract") != SETTLED_CAPTURE_REVISION_CONTRACT
            or plan.get("outcome") != "passed" or intent.get("enabled") is not True
            or intent.get("staging_schedule") is not None
            or intent.get("staging_ref") is not None or intent.get("staging_digest") is not None
            or intent.get("declaration") != previous.get("declaration")
            or intent.get("declaration_digest") != proof.get("declaration_digest")
            or previous.get("declaration_digest") != proof.get("declaration_digest")
            or canonical_digest(previous.get("staging_schedule")) != proof.get("schedule_digest")
            or intent.get("prospective_registry") != previous.get("prospective_registry")
            or intent.get("transition_registry") != previous.get("prospective_registry")
            or intent.get("transition_registry_digest") != proof.get("registry_digest")
            or intent.get("accuracy_docs") != previous.get("accuracy_docs")
            or intent.get("fulfilled_docs") != proof.get("fulfilled_docs")
            or intent.get("superseded_rationales") != []):
        reject("Settled capture revision must preserve fulfilled obligations and exact knowledge declaration")


def post_unit_revision(root, state, previous_ref, previous_plan_ref, old_intent,
                       old_plan, plan, scope, records, *, entry, historical=False):
    """Retain an already completed implementation across a first remediation approval.

    No prior unit is re-enrolled or declared successful under the new intent.
    Only a debt-free scope extension with unchanged unit mapping is supported.
    A previously staged capture may retire its schedule only after the exact
    writer and final testing have reconciled all obligations.
    Original aggregate proof and review route remain authoritative.
    """
    from knowledge_core import pointer
    from knowledge_result_lineage import committed_payload, committed_evidence_map
    from knowledge_transition_history import verify_entry
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    history = state["history"]
    old_projection = old_plan.get("execution_unit_projection")
    projection = plan.get("execution_unit_projection")
    from knowledge_staging_schedule import unit_schedule,logical_migration,split_migration_prefix
    from check_knowledge_targets import INDEX, is_domain_doc
    declaration = old_intent.get("declaration")
    settled_capture = (old_plan.get("outcome") == "passed"
                       and old_intent.get("enabled") is True
                       and unit_schedule(old_intent.get("staging_schedule"))
                       and bool(old_plan.get("unit_staging_candidate"))
                       and isinstance(declaration, dict)
                       and bool(declaration.get("targets") or declaration.get("changes")))
    migrated_capture=settled_capture and logical_migration(old_plan) is not None
    current_records=records
    if migrated_capture:
        verify_pre_migration_chain(root,workflow,previous_ref,old_intent,old_plan,records)
        _,current_records=split_migration_prefix(logical_migration(old_plan),records,previous_ref["sha256"])
    if ("contract_profile" in k or not old_projection or not projection
            or (old_intent.get("previous_intent_digest") is not None and not migrated_capture)
            or scope.get("staging_schedule") is not None
            or (not settled_capture and (old_intent.get("staging_schedule") is not None
                or not debt_free_unit_intent(old_intent,old_plan.get("outcome"))))
            or (settled_capture and any(path.casefold()==INDEX.casefold() or is_domain_doc(path)
                for path in set(plan["planned_paths"])-set(old_plan["planned_paths"])))
            or plan.get("outcome") != old_plan.get("outcome")
            or plan.get("previous_intent_digest") != previous_ref["sha256"]
            or old_plan.get("plan_digest") != old_intent.get("plan_digest")
            or old_plan.get("workflow_id") != workflow or plan.get("workflow_id") != workflow
            or projection["units"] != old_projection["units"]
            or (handover_owners(old_plan) and not settled_capture) or reuse_only_paths(old_plan)
            or any(not unit["required"] or unit.get("allow_dependency_revalidation")
                   for unit in by_id(old_plan).values())
            or not set(old_plan["planned_paths"]) < set(plan["planned_paths"])
            or {p.casefold() for p in set(plan["planned_paths"])-set(old_plan["planned_paths"])}
                & {p.casefold() for p in old_plan["planned_paths"]}
            or not current_records or any(b["intent_digest"] != previous_ref["sha256"] for b,_ in current_records)
            or type(entry) is not int or not 0 < entry <= len(history)
            or any(b["entry_sequence"] >= entry for b,_ in records)):
        raise CheckError("execution_unit_revision_unsupported",
                         "Post-allocation reapproval requires first debt-free disjoint remediation scope extension and unchanged unit mapping")
    route = history[entry-1]
    if (route.get("from_state"),route.get("event"),route.get("to_state")) != (
            "CODE_REVIEW","findings_found","REMEDIATION_APPROVAL"):
        reject("Post-unit revision requires actual review scope-expansion route")
    boundary,resolution = records[-1]
    if (boundary.get("state") != "CODE_REVIEW" or resolution.get("outcome") != "failed"
            or not resolution.get("completed_review_cycle") or not resolution.get("return")):
        reject("Post-unit revision requires latest completed scope-expanding review")
    payload,issues = committed_payload(root,workflow,boundary,resolution,historical=True)
    if issues or not isinstance(payload,dict) or payload.get("proposed_event") != "findings_found":
        reject("Post-unit revision review does not request findings remediation")
    transitions = [i for i,h in enumerate(history[:entry]) if h.get("ordinary_decision")]
    refs = k.get("transition_provenance",[])
    if not transitions or len(refs) < len(transitions) or transitions[-1] != entry-1:
        reject("Post-unit revision lacks retained ordinary transition provenance")
    retained = committed_evidence_map(root,workflow,records,historical=True)
    def checked_transition(i):
        ref = refs[transitions.index(i)]
        _,value = verify_entry(root,state,i,ref,strict=True,historical=True,retained=retained)
        if value.get("intent") != previous_ref or value.get("plan_check") != previous_plan_ref:
            reject("Post-unit revision transition differs from predecessor intent or plan")
        return ref,value
    review_ref,review = checked_transition(entry-1)
    if review.get("resolution") != k["boundary_history"][len(records)-1]:
        reject("Post-unit revision review transition does not use latest resolution")
    exit_index = next((i for i in reversed(transitions[:-1])
                       if history[i].get("from_state") == "IMPLEMENTATION"
                       and history[i].get("to_state") == "TESTING"),None)
    if exit_index is None:
        reject("Post-unit revision lacks an implementation aggregate transition")
    exit_ref,exit_value = checked_transition(exit_index)
    prefix = [(b,e) for b,e in records if b["entry_sequence"] <= exit_index]
    if not prefix or exit_value.get("resolution") != k["boundary_history"][len(prefix)-1]:
        reject("Post-unit revision aggregate uses a different resolution frontier")
    aggregate_proof = aggregate(root,{**state,"history":history[:exit_index],"current_state":"IMPLEMENTATION"},
                                old_plan,prefix,previous_ref["sha256"],historical=True)
    if not aggregate_proof or exit_value.get("execution_unit_aggregate") != aggregate_proof:
        reject("Post-unit revision implementation aggregate differs from retained evidence")
    if not historical:
        original_state={**state,"history":history[:exit_index],"current_state":"IMPLEMENTATION"}
        for uid, ref in aggregate_proof["unit_receipts"].items():
            snapshot=pointer(root,workflow,ref,historical=True)["execution_unit_completion"]["snapshot"]
            if settled_capture and handover_owners(old_plan):
                owner, unit_resolution=completion_record(original_state,old_plan,prefix,previous_ref["sha256"],uid)
                if unit_resolution["receipt"] != ref:
                    reject("Post-unit revision retained owner differs from aggregate")
                snapshot=_handover_frontier(root,original_state,old_plan,prefix,owner,unit_resolution,snapshot,
                                            historical=True,target_unit=None)
            if unit_snapshot(root,snapshot)!=snapshot:
                reject("Post-unit revision retained implementation snapshot is stale")
    if any(b.get("state") == "IMPLEMENTATION" for b,_ in records[len(prefix):]):
        reject("Post-unit revision has unaccounted implementation allocations")
    result_boundary,result = records[-2] if len(records) >= 2 else ({},{})
    previous_result = result.get("receipt")
    if (result_boundary.get("state") != "TESTING" or result.get("outcome") != "accepted"
            or not previous_result):
        reject("Post-unit revision requires accepted final testing before review")
    receipt = pointer(root,workflow,previous_result,historical=True)
    if (receipt.get("intent_digest") != previous_ref["sha256"]
            or receipt.get("pending") != [] or receipt.get("findings") != []
            or receipt.get("ordinary_success") is not True
            or receipt.get("outcome") != old_plan["outcome"]):
        reject("Post-unit revision cannot migrate unresolved knowledge debt")
    readiness=pointer(root,workflow,boundary["readiness"],historical=True)
    if (resolution.get("receipt")!=boundary["readiness"]
            or readiness.get("intent_digest")!=previous_ref["sha256"]
            or readiness.get("latest_result_sha256")!=previous_result["sha256"]
            or readiness.get("pending")!=[] or readiness.get("findings")!=[]):
        reject("Post-unit revision review does not retain the debt-free final test result")
    verify_retained(root,old_plan,exit_value["approval"],historical=True)
    capture_proof={}
    if settled_capture:
        schedule=old_intent["staging_schedule"]
        debt=verify_retained_unit_debt(root,workflow,records,len(records)-2,receipt,schedule,historical=True)
        if (debt["disposition"]!="reconciled" or receipt.get("staging_schedule") != schedule
                or receipt.get("unit_debt",{}).get("disposition") != "reconciled"
                or not aggregate_proof.get("knowledge_writer_receipt")
                or receipt.get("actual_registry") != old_intent["prospective_registry"]
                or not isinstance(receipt.get("registry_digest"),str)
                or receipt.get("unit_debt",{}).get("pending_after") != []):
            reject("Post-unit capture revision requires exact settled writer and final debt proof")
        capture_proof={"settled_capture":{
            "contract":SETTLED_CAPTURE_REVISION_CONTRACT,
            "schedule_digest":canonical_digest(schedule),
            "declaration_digest":old_intent["declaration_digest"],
            "registry_digest":receipt["registry_digest"],
            "fulfilled_docs":sorted(set(old_intent["fulfilled_docs"]) |
                                    {target["doc"] for target in declaration["targets"].values()})}}
    return {"contract":POST_UNIT_REVISION_CONTRACT,"previous_intent":previous_ref,
            "previous_plan_check":previous_plan_ref,"previous_result":previous_result,
            "prior_projection_digest":old_projection["units_digest"],"projection_digest":projection["units_digest"],
            "closed_count":len(records),"closed_digest":canonical_digest(records),"entry_sequence":entry,
            "aggregate_transition":exit_ref,"review_transition":review_ref,"aggregate":aggregate_proof,
            **capture_proof}


def unit_revision_approval(root, workflow, plan, approval, *, historical=False):
    """A remediation approval may extend scope, never reset implementation authority."""
    proof=plan.get("unit_revision",{})
    if proof.get("contract") != POST_UNIT_REVISION_CONTRACT:
        return
    from knowledge_core import pointer
    prior=pointer(root,workflow,proof["aggregate_transition"],historical=historical)["approval"]
    old_plan=pointer(root,workflow,proof["previous_plan_check"],historical=historical)
    added=set(plan["planned_paths"])-set(old_plan["planned_paths"])
    if (approval.get("remediation_status") not in ("approved","granted")
            or approval.get("knowledge_approval_ref") != approval.get("remediation_approval_ref")
            or any(sorted(approval.get(key,[])) != sorted(prior.get(key,[]))
                   for key in ("approved_scope","approved_verification_scope"))
            or set(approval.get("approved_remediation_scope",[])) != added
            or approval.get("approved_remediation_verification_scope",[])):
        reject("Post-unit revision approval must retain original role scope and authorize only the disjoint production extension")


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
    if proof.get("contract")==POST_UNIT_REVISION_CONTRACT:
        current=next((item for item in chain if item.get("intent")==k["intent"]),None)
        entry=current["entry_sequence"] if current else len(state["history"])
        if (current and current.get("source_state")!="REMEDIATION_APPROVAL"
                or current is None and state["current_state"]!="REMEDIATION_APPROVAL"):
            reject("Post-unit revision requires explicit remediation approval provenance")
        expected=post_unit_revision(root,state,previous_ref,proof["previous_plan_check"],
                                    previous,prior_plan,plan,scope,prefix,entry=entry)
        unit_revision_approval(root,workflow,plan,state["approval"])
        verify_post_unit_intent(previous,intent,plan)
        from knowledge_plan_trace import verify_post_unit_trace_revision
        verify_post_unit_trace_revision(root,prior_plan,plan)
    else:
        expected=pre_unit_revision(root,workflow,previous_ref,proof["previous_plan_check"],
                                   previous,prior_plan,plan,scope,prefix)
        verify_pre_migration_intent(previous,intent,plan)
    if proof!=expected or intent["approval_ref"]==previous["approval_ref"]:
        reject("Unit revision requires retained predecessor and new explicit approval")


def require_supported_execution(knowledge, plan, scope):
    """Fresh sequential units and narrow checked PRE/remediation reapproval; other lanes fail closed."""
    from knowledge_staging_schedule import unit_schedule
    from check_knowledge_targets import INDEX, is_domain_doc
    schedule = scope.get("staging_schedule")
    s = s_profile(knowledge)
    hops = handover_hops(plan)
    if not s and any(len(chain) > 2 for chain in handover_chains(plan).values()):
        raise CheckError("execution_units_not_enabled", "Handover chains require the verified S profile")
    if s and any(path == INDEX or is_domain_doc(path) for path, _, _ in hops):
        raise CheckError("execution_units_not_enabled", "Knowledge documents and registry never transfer between units")
    revalidation = any(unit.get("allow_dependency_revalidation") for unit in by_id(plan).values())
    if revalidation and ((schedule is not None and not staged_repair_enabled(plan, s=s))
                         or (hops and not shared_repair_enabled(plan, s=s))):
        raise CheckError("execution_unit_revalidation_unsupported",
                         "Dependency revalidation requires a supported disjoint or ordered shared POST repair plan")
    if unit_schedule(schedule):
        from knowledge_staging_schedule import logical_migration, LOGICAL_MIGRATION_CONTRACT
        proof = plan.get("unit_staging_candidate")
        projection = plan.get("execution_unit_projection")
        revision=logical_migration(plan)
        previous=plan.get("previous_intent_digest")
        migrated=(previous is not None and revision is not None
                  and revision.get("contract")==UNIT_REVISION_CONTRACT
                  and revision.get("previous_intent",{}).get("sha256")==previous
                  and revision.get("logical_debt_migration",{}).get("contract")==LOGICAL_MIGRATION_CONTRACT
                  and revision.get("logical_debt_migration",{}).get("schedule_digest")==canonical_digest(schedule))
        # S admits only a fresh checked plan: no earlier intent, migration or revision proof (H-1).
        if (("contract_profile" in knowledge and not s) or (s and (previous is not None or revision is not None))
                or (previous is not None and not migrated)
                or (previous is None and revision is not None)
                or plan.get("outcome") != "passed" or not isinstance(projection, dict)
                or not isinstance(proof, dict) or proof.get("schedule_digest") != canonical_digest(schedule)
                or proof.get("projection_digest") != projection.get("units_digest")):
            raise CheckError("unit_staging_not_enabled",
                             "Logical staging requires a fresh checked enabled unit plan on the unprofiled or S lane")
        # A shared production path may transfer forward (or on the same
        # side) in the checked stage frontier. A direct earlier-to-later
        # handover does not bypass the writer: check_unit_frontier and
        # reconciliation still require an accepted debt-free writer before
        # the later unit, even if the writer is not a declared dependency.
        # Projection independently requires a mandatory direct dependency.
        # Knowledge obligation paths never transfer.
        earlier = set(schedule["allowed_before_writer_units"])
        writer = schedule["writer_unit_id"]
        def frontier(uid):
            return 0 if uid in earlier else 1 if uid==writer else 2
        for path, first, successor in hops:
            if (frontier(successor) < frontier(first)
                    or path == INDEX or is_domain_doc(path)
                    or path in proof["required_writer_paths"]):
                raise CheckError("unit_staging_not_enabled",
                                 "Logical staging handover requires ordered production paths within the approved writer frontier")
        return
    if "unit_staging_candidate" in plan:
        reject("Unexpected logical staging proof")
    if "execution_unit_projection" not in plan:
        if "unit_revision" in plan:
            reject("Unexpected unit revision without projection")
        return
    proof=plan.get("unit_revision")
    previous=plan.get("previous_intent_digest")
    revision_ok=(isinstance(proof,dict) and proof.get("contract") in (UNIT_REVISION_CONTRACT,POST_UNIT_REVISION_CONTRACT)
                 and isinstance(proof.get("previous_intent"),dict)
                 and proof["previous_intent"].get("sha256")==previous
                 and proof.get("projection_digest")==plan["execution_unit_projection"]["units_digest"])
    settled_capture=(revision_ok and proof.get("contract")==POST_UNIT_REVISION_CONTRACT
                     and isinstance(proof.get("settled_capture"),dict)
                     and proof["settled_capture"].get("contract")==SETTLED_CAPTURE_REVISION_CONTRACT
                     and plan.get("outcome")=="passed")
    if (("contract_profile" in knowledge and not s)
            or (s and (previous is not None or proof is not None))
            or (plan.get("outcome") not in ("not_enabled","enabled_no_capture_required") and not settled_capture)
            or (previous is not None and not revision_ok) or (previous is None and proof is not None)
            or schedule is not None or plan.get("opt_in_proposal")):
        raise CheckError("execution_units_not_enabled",
                         "Explicit units require fresh or checked PRE/remediation reapproval without staging debt, or a fresh S plan")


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
                   "execution_unit_scope_digest", "unit_dependency_receipts", "unit_post_repair", "unit_before"}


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
    """Two-owner view for the unprofiled lane; S chains are read through `handover_hops`."""
    return {path: (chain[0], chain[1]) for path, chain in handover_chains(plan).items() if len(chain) == 2}


def _file_identity(entry):
    return (isinstance(entry, dict) and set(entry) == {"sha256", "mode"}
            and isinstance(entry["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
            and type(entry["mode"]) is int and 0 <= entry["mode"] <= 0o7777)


def _tag(entry):
    """Tagged scoped identity of a `baseline_entry` value: a regular file, or verified absence."""
    return {"kind": "absent"} if entry is None else {"kind": "file", **entry}


def _tagged_identity(value):
    return value == {"kind": "absent"} or bool(
        isinstance(value, dict) and set(value) == {"kind", "sha256", "mode"} and value["kind"] == "file"
        and _file_identity({"sha256": value["sha256"], "mode": value["mode"]}))


def scoped_identity(root, paths):
    """S pre-mutation identity of each writable unit path: exact regular file or verified absence.

    A sparse baseline omission proves neither, so this is the single preimage authority (`unit_before`).
    """
    return {path: _tag(entry) for path, entry in unit_snapshot(root, paths).items()}


def verify_unit_before_baseline(root, boundary, baseline):
    """Prepare-time drift guard: the capture must still match live bytes and every explicit baseline entry.

    An omitted baseline entry says nothing, so it is never read as absence and nothing is recaptured over drift.
    """
    before = boundary.get("unit_before")
    if before is not None and (scoped_identity(root, list(before)) != before
            or any(path in baseline["entries"] and _tag(baseline["entries"][path]) != value
                   for path, value in before.items())):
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


def _handover_frontier(root,state,plan,records,boundary,resolution,snapshot,*,historical,target_unit):
    """Advance a predecessor's shared-path freshness only through checked successor receipts."""
    from knowledge_core import logical_slot, pointer
    from knowledge_result_lineage import committed_pointer
    result = dict(snapshot)
    workflow = state["workflow_id"]
    uid = boundary["execution_unit_id"]
    # Every later owner on a chain hands this unit's bytes on, one hop at a time.
    onward = {path: chain[chain.index(uid) + 1:] for path, chain in handover_chains(plan).items()
              if uid in chain[:-1]}
    if not onward:
        return result
    schedule = None
    if plan.get("unit_staging_candidate"):
        schedule = pointer(root,workflow,plan["scope_check"],historical=historical)["staging_schedule"]
    start = next(i for i,(b,e) in enumerate(records) if b==boundary and e==resolution)
    for position,(later,closed) in enumerate(records[start+1:],start+1):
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
                or receipt.get("findings")!=[]
                or receipt.get("ordinary_success")!=(closed["outcome"]=="accepted")):
            reject("Shared successor receipt is not a reconciled ordinary outcome")
        if schedule is not None:
            if receipt.get("staging_schedule")!=schedule:
                reject("Shared successor differs from approved staging schedule")
            debt=verify_retained_unit_debt(root,workflow,records,position,receipt,schedule,s=_s(state),
                                           historical=historical)
            # A pre-writer successor may retain explicitly approved debt.
            # Re-derivation above validates its exact slot, predecessor,
            # allowed deferral and monotonic debt; a later unit may not defer.
            if receipt.get("pending") and debt["disposition"] not in ("deferred","writer_failed_pending"):
                reject("Shared successor cannot defer writer obligations")
        elif receipt.get("pending")!=[]:
            reject("Shared successor receipt has unresolved knowledge")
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


def edit_repair(state, boundary):
    """Repair attribution: the POST repair entry this boundary was allocated in, derived from verified history.

    Independent of staging; a staged proof, when present, must agree. Edits of earlier entries stay unmarked.
    """
    entry = post_repair_entry({**state, "history": state["history"][:boundary["entry_sequence"]]})
    sequence = entry["sequence"] if entry else None
    staged = boundary.get("unit_post_repair")
    if staged is not None and staged.get("entry_sequence") != sequence:
        reject("Logical POST repair proof differs from the verified re-entry")
    return sequence


def repair_intent_eligible(plan):
    """Admit fresh plans or the checked PRE-only logical migration lane.

    This predicate selects a supported combination, not dispatch authority.
    The normal bind/context and staged_repair_proof independently verify the
    complete immutable migration chain before any repair allocation.
    """
    previous=plan.get("previous_intent_digest")
    if previous is None:
        return plan.get("unit_revision") is None
    from knowledge_staging_schedule import logical_migration,LOGICAL_MIGRATION_CONTRACT
    proof=logical_migration(plan)
    anchor=(proof or {}).get("logical_debt_migration")
    candidate=plan.get("unit_staging_candidate")
    projection=plan.get("execution_unit_projection")
    projection_digest=projection.get("units_digest") if isinstance(projection,dict) else None
    schedule_digest=candidate.get("schedule_digest") if isinstance(candidate,dict) else None
    return (isinstance(previous,str) and bool(re.fullmatch(r"[0-9a-f]{64}",previous))
            and isinstance(projection_digest,str) and bool(re.fullmatch(r"[0-9a-f]{64}",projection_digest))
            and isinstance(schedule_digest,str) and bool(re.fullmatch(r"[0-9a-f]{64}",schedule_digest))
            and isinstance(candidate,dict) and isinstance(projection,dict)
            and isinstance(proof,dict) and proof.get("contract")==UNIT_REVISION_CONTRACT
            and isinstance(proof.get("previous_intent"),dict)
            and proof["previous_intent"].get("sha256")==previous
            and proof.get("projection_digest")==projection.get("units_digest")
            and candidate.get("projection_digest")==projection.get("units_digest")
            and isinstance(anchor,dict) and anchor.get("contract")==LOGICAL_MIGRATION_CONTRACT
            and anchor.get("schedule_digest")==candidate.get("schedule_digest"))


def staged_repair_enabled(plan, *, s=False):
    """Checked logical staging with opt-in; shared repair must be the bounded pair (any chain on S)."""
    return (bool(plan.get("unit_staging_candidate"))
            and repair_intent_eligible(plan)
            and (not handover_hops(plan) or shared_repair_enabled(plan, s=s))
            and any(unit.get("allow_dependency_revalidation") for unit in by_id(plan).values()))


def shared_repair_enabled(plan, *, s=False):
    """Bound shared repair to one ordered two-owner pair; S lifts the pair bound, not the opt-in."""
    hops=handover_hops(plan)
    units=by_id(plan)
    if s:
        return (repair_intent_eligible(plan) and bool(hops)
                and all(units[successor].get("allow_dependency_revalidation") for _,_,successor in hops))
    pairs=set(handover_owners(plan).values())
    return (repair_intent_eligible(plan) and len(units)==2 and len(pairs)==1
            and all(unit["required"] for unit in units.values())
            and all(units[successor].get("allow_dependency_revalidation") for _,successor in pairs))


def staged_repair_proof(root,state,plan,records,intent_digest,*,historical=False):
    """Pin the actual failed POST transition and preceding debt-free aggregate.

    The new execution entry may repair units but never revive the old deferral
    deadline. Both transition provenance and aggregate are recomputed from the
    exact earlier prefix; a caller-supplied repair flag is not authority.
    """
    if not staged_repair_enabled(plan,s=_s(state)) or not post_repair_entry(state):
        return None
    return _repair_proof(root,state,plan,records,intent_digest,historical=historical,staged=True)


def unstaged_repair_proof(root,state,plan,records,intent_digest,*,historical=False):
    """The common POST re-entry checks for S shared carry without logical staging.

    Same transition pointers, original exit aggregate and latest reconciled failed tester as the staged
    proof, but no staged writer or debt proof is fabricated. It permits carry; it never marks edits.
    """
    if not post_repair_entry(state):
        reject("Shared carry requires an actual POST production-failure re-entry")
    return _repair_proof(root,state,plan,records,intent_digest,historical=historical,staged=False)


def _repair_proof(root,state,plan,records,intent_digest,*,historical,staged):
    entry=post_repair_entry(state)
    from knowledge_core import pointer
    from knowledge_result_lineage import committed_payload,committed_evidence_map
    from knowledge_transition_history import verify_entry
    workflow=state["workflow_id"]
    history=state["history"]
    k=state["execution"]["project_knowledge"]
    index=entry["sequence"]-1
    transitions=[i for i,h in enumerate(history[:index+1]) if h.get("ordinary_decision")]
    refs=k.get("transition_provenance",[])
    exit_index=next((i for i in reversed(transitions) if i<index
                     and history[i]["from_state"]=="IMPLEMENTATION"
                     and history[i]["to_state"]=="TESTING"),None)
    prefix=[(b,e) for b,e in records if b["entry_sequence"]<=index]
    if not prefix or not transitions or transitions[-1]!=index or len(refs)<len(transitions) or exit_index is None:
        reject("Logical POST repair lacks retained aggregate and failure transition")
    retained=committed_evidence_map(root,workflow,prefix,historical=True)
    def checked(i):
        ref=refs[transitions.index(i)]
        _,value=verify_entry(root,state,i,ref,strict=True,historical=True,retained=retained)
        if (value.get("intent",{}).get("sha256")!=intent_digest
                or pointer(root,workflow,value["plan_check"],historical=True)!=plan):
            reject("Logical POST repair differs from approved intent or plan")
        return ref,value
    exit_ref,exit_value=checked(exit_index)
    failure_ref,failure=checked(index)
    if failure.get("intent")!=exit_value.get("intent"):
        reject("Logical POST repair cannot cross the settled implementation intent")
    intent_ref=exit_value["intent"]
    intent=pointer(root,workflow,intent_ref,historical=True)
    if intent.get("previous_intent_digest")!=plan.get("previous_intent_digest"):
        reject("Logical POST repair intent differs from checked migration identity")
    if intent.get("previous_intent_digest") is not None:
        verify_pre_migration_chain(root,workflow,intent_ref,intent,plan,prefix)
    b,e=prefix[-1]
    if (b["state"]!="TESTING" or b["intent_digest"]!=intent_digest
            or e["outcome"]!="failed" or not e.get("receipt") or not e.get("return")
            or failure.get("resolution")!=k["boundary_history"][len(prefix)-1]):
        reject("Logical POST repair requires actual latest failed final test")
    payload,issues=committed_payload(root,workflow,b,e,historical=True)
    receipt=pointer(root,workflow,e["receipt"],historical=True)
    if (issues or not isinstance(payload,dict) or payload.get("proposed_event")!="production_failure"
            or receipt.get("pending")!=[] or receipt.get("findings")!=[]
            or receipt.get("ordinary_success") is not False
            or receipt.get("outcome")!=("passed" if staged else plan.get("outcome"))):
        # Unstaged S plans admit only no-capture outcomes, so their receipts carry the plan's own outcome.
        reject("Logical POST repair requires debt-free reconciled production failure")
    if staged:
        schedule=pointer(root,workflow,plan["scope_check"],historical=True)["staging_schedule"]
        debt=verify_retained_unit_debt(root,workflow,prefix,len(prefix)-1,receipt,schedule,historical=True,
                                       s=_s(state))
        if debt["disposition"]!="reconciled":
            reject("Logical POST repair cannot revive knowledge debt")
    original=[(old,res) for old,res in prefix if old["entry_sequence"]<=exit_index]
    if not original or exit_value.get("resolution")!=k["boundary_history"][len(original)-1]:
        reject("Logical POST repair aggregate uses a different resolution frontier")
    prior_state={**state,"history":history[:exit_index],"current_state":"IMPLEMENTATION"}
    proof=aggregate(root,prior_state,plan,original,intent_digest,historical=True)
    if (not proof or proof!=exit_value.get("execution_unit_aggregate")
            or (staged and not proof.get("knowledge_writer_receipt"))):
        reject("Logical POST repair aggregate differs from retained writer proof")
    if not staged:
        return {"contract":"knowledge-unit-post-repair/v1","entry_sequence":entry["sequence"],
                "aggregate_transition":exit_ref,"failure_transition":failure_ref,"failure_receipt":e["receipt"]}
    from knowledge_staging_schedule import logical_migration
    migration=logical_migration(plan)
    return {"contract":"knowledge-unit-post-repair/v1","entry_sequence":entry["sequence"],
            "aggregate_transition":exit_ref,"failure_transition":failure_ref,
            "writer_receipt":proof["knowledge_writer_receipt"],"failure_receipt":e["receipt"],
            **({"migration_digest":canonical_digest(migration)} if migration is not None else {})}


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
    s = _s(state)
    if (not entry or not unit.get("allow_dependency_revalidation")
            or (plan.get("unit_staging_candidate") and
                (not staged_repair_enabled(plan, s=s) or not boundary.get("unit_post_repair")))
            or (handover_hops(plan) and not shared_repair_enabled(plan, s=s))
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
    schedule=None
    if staged_repair_enabled(plan, s=s):
        schedule=pointer(root,workflow,plan["scope_check"],historical=historical)["staging_schedule"]
        position=next(i for i,(b,e) in enumerate(records) if b==old and e==resolution)
        debt=verify_retained_unit_debt(root,workflow,records,position,prior,schedule,historical=historical,
                                       s=s)
        if debt["disposition"] not in ("deferred","reconciled"):
            reject("Dependency revalidation lacks accepted logical debt lineage")
    expected=dict(completion.get("snapshot",{}))
    shared_snapshot={}
    if shared_repair_enabled(plan, s=s):
        # Shared paths now belong to the current predecessor until the
        # successor revalidates. All other old successor bytes must be unchanged.
        for path,first,successor in handover_hops(plan):
            if successor!=uid:
                continue
            if deps.get(first)==prior_deps.get(first) or first not in deps:
                reject("Shared revalidation requires the superseding direct predecessor")
            owner,accepted=completion_record(state,plan,records,boundary["intent_digest"],first,
                                             root=root,historical=historical)
            if (accepted.get("receipt")!=deps[first] or owner.get("execution_unit_projection_digest")!=
                    boundary["execution_unit_projection_digest"]):
                reject("Shared revalidation predecessor differs from current approved completion")
            predecessor=pointer(root,workflow,deps[first],historical=historical)
            identity=predecessor.get("execution_unit_completion",{}).get("snapshot",{}).get(path)
            if (predecessor.get("intent_digest")!=boundary["intent_digest"]
                    or predecessor.get("ordinary_success") is not True
                    or predecessor.get("findings")!=[] or predecessor.get("pending")!=[]
                    or predecessor.get("execution_unit_completion",{}).get("unit_id")!=first
                    or not _file_identity(identity)):
                reject("Shared revalidation lacks current accepted predecessor snapshot")
            expected[path]=identity
            shared_snapshot[path]=identity
        handover_checkpoint(root,plan,old,prior,completion.get("actual_paths",[]),historical=True)
    if (prior.get("intent_digest") != boundary["intent_digest"]
            or prior.get("ordinary_success") is not True or prior.get("findings") != []
            or (schedule is None and prior.get("pending") != [])
            or prior.get("staging_schedule") != schedule
            or completion.get("unit_id") != uid
            or completion.get("scope_digest") != boundary["execution_unit_scope_digest"]
            or completion.get("projection_digest") != boundary["execution_unit_projection_digest"]
            or set(snapshot) != set(boundary["allowed_paths"])
            or expected != snapshot
            or any(not _file_identity(value) or baseline["entries"].get(path) != value
                   for path, value in snapshot.items())):
        reject("Dependency revalidation requires unchanged prior regular-file snapshot and pinned baseline")
    return {"contract": "knowledge-unit-dependency-revalidation/v1",
            "previous_receipt": resolution["receipt"], "previous_slot": old["slot_id"],
            "previous_dependencies": prior_deps, "current_dependencies": deps,
            "repair_entry": entry["sequence"],
            **({"shared_predecessor_snapshot":shared_snapshot} if shared_snapshot else {}),
            **({"post_repair":boundary["unit_post_repair"]} if schedule is not None else {})}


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


def completion_record(state, plan, records, intent_digest, uid, *, root=None, historical=False):
    """Select current evidence, or a prior completion on an actual POST repair entry.

    Disjoint units under the same intent and mapping may carry on the unstaged or explicitly
    enabled debt-free staged POST route. A shared owner carries only on S, where every successor
    must also have opted in to dependency revalidation (carry is permission; edit attribution is
    `edit_repair`). Any new attempt shadows the prior completion, even if unsuccessful. This is
    evidence reuse, not retry or stage authority.
    """
    from knowledge_core import logical_slot
    unit=by_id(plan)[uid]
    slot=logical_slot(state,intent_digest,execution_unit_id=uid,role=unit["role"])
    matches=[(b,e) for b,e in records if b["slot_id"]==slot]
    # The shared file identity and transfer chain are re-verified by `_handover_frontier` in `satisfied_receipts`.
    s=_s(state)
    staged=bool(plan.get("unit_staging_candidate"))
    shared=bool(handover_hops(plan))
    if not matches and (not staged or staged_repair_enabled(plan, s=s)) and (
            not shared or (s and shared_repair_enabled(plan, s=True))):
        entry=post_repair_entry(state)
        if entry:
            if shared and not staged:
                # Staged carry is proven by `staged_repair_proof`; unstaged shared carry needs the genuine re-entry.
                if root is None:
                    reject("Shared carry requires verified retained transition evidence")
                unstaged_repair_proof(root,state,plan,records,intent_digest,historical=historical)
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


def verify_retained_unit_debt(root,workflow,records,position,receipt,schedule,*,historical=False,s=False):
    """Re-derive debt from the exact receipt prefix, including failed writer attempts.

    `s` is the verified S profile of the caller's state; it, never the receipt, enables the S post-writer guard.
    """
    from knowledge_core import pointer
    from knowledge_staging_schedule import unit_debt_checkpoint
    b,e=records[position]
    previous_ref=next((entry["receipt"] for old,entry in reversed(records[:position])
        if old["intent_digest"]==b["intent_digest"] and entry.get("receipt")
        and old.get("contract")=="knowledge-core-boundary/v1"),None)
    provenance=pointer(root,workflow,b["intent_provenance"],historical=historical)
    intent=pointer(root,workflow,provenance["intent"],historical=historical)
    preflight=pointer(root,workflow,b["preflight"],historical=historical)
    previous=pointer(root,workflow,previous_ref,historical=historical) if previous_ref else None
    from knowledge_staging_schedule import logical_migration
    plan=pointer(root,workflow,provenance["plan_check"],historical=historical)
    proof=unit_debt_checkpoint(intent,schedule,b,preflight,receipt,previous_ref,previous,
                               ordinary_success=e["outcome"]=="accepted",migration=logical_migration(plan),
                               prior_records=[(old,entry) for old,entry in records[:position]
                                              if old["intent_digest"]==b["intent_digest"]],s=s)
    if receipt.get("unit_debt")!=proof:
        reject("Unit debt lineage differs from committed checkpoints")
    return proof


UNIT_EDITS_CONTRACT = "knowledge-unit-edits/v2"
EDIT_FIELDS = {"path", "unit_id", "dispatch_id", "slot_id", "attempt", "entry_sequence", "repair",
               "baseline", "before", "after"}


def _edit_head(root, workflow, records, intent_digest, *, historical):
    """Chain digest of the latest committed unit receipt of this intent; a missing one is a refusal."""
    from knowledge_core import pointer
    for b, e in reversed(records):
        if (b.get("intent_digest") == intent_digest and b.get("state") == "IMPLEMENTATION"
                and "execution_unit_id" in b and e.get("receipt")):
            value = pointer(root, workflow, e["receipt"], historical=historical).get("unit_edits")
            if not isinstance(value, dict) or not isinstance(value.get("chain"), str):
                reject("Unit receipt lacks retained edit history: " + b["execution_unit_id"])
            return value["chain"]
    return None


def unit_edits(root, state, boundary, actual, records):
    """S settlement increment: each verified edit once, bound to the previous history digest.

    Failed reconciled attempts and private paths are included; a no-op transfer adds none.
    The editor list is derived from the verified delta, never from a declaration.
    """
    if not _s(state) or "execution_unit_id" not in boundary:
        return None
    after = unit_snapshot(root, actual)
    repair = edit_repair(state, boundary)
    # `before` is the pinned tagged identity, never a sparse baseline entry or today's live file.
    edits = [{"path": path, "unit_id": boundary["execution_unit_id"], "dispatch_id": boundary["dispatch_id"],
              "slot_id": boundary["slot_id"], "attempt": boundary["attempt"],
              "entry_sequence": boundary["entry_sequence"], "repair": repair,
              "baseline": boundary["baseline"], "before": boundary["unit_before"][path], "after": after[path]}
             for path in sorted(actual)]
    previous = _edit_head(root, boundary["workflow_id"], records, boundary["intent_digest"], historical=False)
    return {"contract": UNIT_EDITS_CONTRACT, "previous": previous, "edits": edits,
            "chain": canonical_digest({"previous": previous, "edits": edits})}


def verify_unit_edits(root, state, boundary, receipt, actual, records, *, historical=True):
    """Recompute the increment's links and bindings; a truncated, reordered or altered history is refused."""
    value = receipt.get("unit_edits")
    if not _s(state) or "execution_unit_id" not in boundary:
        if value is not None:
            reject("Unexpected unit edit evidence")
        return
    previous = _edit_head(root, boundary["workflow_id"], records, boundary["intent_digest"], historical=historical)
    if (not isinstance(value, dict) or set(value) != {"contract", "previous", "edits", "chain"}
            or value["contract"] != UNIT_EDITS_CONTRACT or value["previous"] != previous
            or not isinstance(value["edits"], list)
            or value["chain"] != canonical_digest({"previous": previous, "edits": value["edits"]})
            or [edit.get("path") if isinstance(edit, dict) else None for edit in value["edits"]] != sorted(set(actual))):
        reject("Unit edit history differs from the verified delta")
    before = boundary.get("unit_before")
    if not isinstance(before, dict):
        reject("S unit boundary lacks its scoped before identities")
    repair = edit_repair(state, boundary)
    completion = receipt.get("execution_unit_completion")
    for edit in value["edits"]:
        if (set(edit) != EDIT_FIELDS or edit["unit_id"] != boundary["execution_unit_id"]
                or edit["dispatch_id"] != boundary["dispatch_id"] or edit["slot_id"] != boundary["slot_id"]
                or edit["attempt"] != boundary["attempt"] or edit["entry_sequence"] != boundary["entry_sequence"]
                or edit["repair"] != repair or edit["baseline"] != boundary["baseline"]
                or edit["before"] != before.get(edit["path"])
                or (edit["after"] is not None and not _file_identity(edit["after"]))
                or (completion is not None and completion["snapshot"].get(edit["path"]) != edit["after"])):
            reject("Unit edit differs from its dispatch, baseline or completion: " + edit.get("path", "?"))


def unit_editors(root, state, plan, records, intent_digest, *, historical=False):
    """Per-path original and latest editor plus ordered edits, derived from retained increments.

    None while no unit receipt carries increments; a mix of carrying and bare receipts is refused.
    """
    from knowledge_core import pointer
    values = []
    for b, e in records:
        if (b.get("intent_digest") == intent_digest and b.get("state") == "IMPLEMENTATION"
                and "execution_unit_id" in b and e.get("receipt")):
            values.append(pointer(root, state["workflow_id"], e["receipt"], historical=historical).get("unit_edits"))
    if all(value is None for value in values):
        return None
    previous = None
    for value in values:
        if (not isinstance(value, dict) or value.get("contract") != UNIT_EDITS_CONTRACT
                or value.get("previous") != previous
                or value.get("chain") != canonical_digest({"previous": previous, "edits": value.get("edits")})):
            reject("Unit edit history is truncated, reordered or altered")
        previous = value["chain"]
    chains = handover_chains(plan)
    paths = {}
    for uid, row in by_id(plan).items():
        for path in row["paths"]:
            paths.setdefault(path, {"original_unit": chains[path][0] if path in chains else uid,
                                    "latest_edit_unit": None, "edits": []})
    for value in values:
        for edit in value["edits"]:
            item = paths.get(edit["path"])
            if item is None:
                reject("Unit edit outside the approved unit paths: " + edit["path"])
            item["edits"].append({"unit_id": edit["unit_id"], "dispatch_id": edit["dispatch_id"],
                                  "repair": edit["repair"] is not None, "after": edit["after"]})
            item["latest_edit_unit"] = edit["unit_id"]
    # Coverage is the union of every verified edit, attributed in order, not only the last unit's delta.
    coverage = {path: [e["unit_id"] for e in item["edits"]] for path, item in paths.items() if item["edits"]}
    return {"contract": UNIT_EDITS_CONTRACT, "chain": previous, "paths": paths, "coverage": coverage}


def _stale_owner(chains, item, uid, path):
    """A unit earlier in a path's transfer chain than its latest verified editor holds no authority."""
    chain, owner = chains.get(path, []), item["latest_edit_unit"]
    return owner is not None and owner in chain and uid in chain and chain.index(uid) < chain.index(owner)


def require_editor_authority(root, state, plan, records, uid, intent_digest, *, before=None, historical=False):
    """S repair/undo authority from verified edits, enforced at prepare, claim, settlement and replay.

    The effective owner of a path is its latest verified editor or a later chain successor. A stale
    owner is refused before it can overwrite. `before` is the tagged scoped identity of every unit
    path (live at prepare/claim, the retained pin at settlement/replay, never an edited live file);
    one that differs from the latest verified edit's bytes, including a restoration to clean HEAD
    that a sparse baseline omits, is refused rather than overwritten.
    """
    if not _s(state):
        return
    view = unit_editors(root, state, plan, records, intent_digest, historical=historical)
    if view is None:
        return
    chains = handover_chains(plan)
    for path in by_id(plan)[uid]["paths"]:
        item = view["paths"][path]
        if _stale_owner(chains, item, uid, path):
            raise CheckError("unit_edit_stale_owner", f"Unit {uid} is not the effective owner of {path}; "
                             f"latest verified editor is {item['latest_edit_unit']}")
        if before is not None and item["edits"] and _tag(item["edits"][-1]["after"]) != before[path]:
            raise CheckError("unit_edit_stale_bytes", f"{path} differs from the latest verified edit by "
                             f"{item['latest_edit_unit']}; recover or reconcile before overwrite")


def editor_attribution(root, state, plan, records, uid, intent_digest, paths):
    """Read-only per-path attribution of an outstanding unit delta for the recovery assessment."""
    view = unit_editors(root, state, plan, records, intent_digest, historical=False)
    if view is None:
        return None
    chains = handover_chains(plan)
    result = {}
    for path in paths:
        item = view["paths"].get(path)
        result[path] = None if item is None else {
            "original_unit": item["original_unit"], "latest_edit_unit": item["latest_edit_unit"],
            "edit_units": view["coverage"].get(path, []), "outstanding_unit": uid,
            "stale_owner": _stale_owner(chains, item, uid, path)}
    return result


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
    repair_proofs = {}
    for uid in sorted(wanted):
        unit = units[uid]
        b,e=completion_record(state,plan,records,intent_digest,uid,root=root,historical=historical)
        selected[uid]=b
        if (b.get("execution_unit_id") != uid or b.get("intent_digest") != intent_digest
                or b.get("execution_unit_projection_digest") != plan["execution_unit_projection"]["units_digest"]
                or b.get("execution_unit_scope_digest") != canonical_digest(unit["paths"])
                or b.get("allowed_paths") != unit["paths"] or not e.get("receipt") or not e.get("return")):
            reject("Accepted unit differs from approved identity: " + uid)
        receipt = pointer(root, workflow, e["receipt"], historical=historical)
        from knowledge_staging_schedule import unit_schedule
        if receipt.get("intent_digest") != intent_digest or receipt.get("staging_schedule") != schedule:
            reject("Accepted unit reconciliation differs from approved intent or schedule")
        if unit_schedule(schedule):
            position = next(i for i,(old,entry) in enumerate(records) if old == b and entry == e)
            verify_retained_unit_debt(root,workflow,records,position,receipt,schedule,historical=historical,
                                      s=_s(state))
        payload, errors = committed_payload(root,workflow,b,e,historical=historical)
        evidence = pointer(root, workflow, committed_pointer(root, workflow, b, e, "diagnostic", historical=historical),
                           historical=historical)
        if errors or not isinstance(payload, dict):
            reject("Accepted unit return evidence cannot be parsed")
        shared = handover_hops(plan)
        actual = evidence.get("actual_changed_paths", [])
        # Replay the completion against the history and receipt prefix that
        # existed when this boundary was allocated, not today's stage entry.
        position = next(i for i, (old, entry) in enumerate(records) if old == b and entry == e)
        boundary_state = {**state, "history": state["history"][:b["entry_sequence"]],
                          "current_state": "IMPLEMENTATION"}
        if staged_repair_enabled(plan, s=_s(state)):
            entry=post_repair_entry(boundary_state)
            if entry:
                sequence=entry["sequence"]
                if sequence not in repair_proofs:
                    repair_proofs[sequence]=staged_repair_proof(root,boundary_state,plan,
                        records[:position],intent_digest,historical=historical)
                if b.get("unit_post_repair")!=repair_proofs[sequence]:
                    reject("Accepted logical POST repair differs from retained entry proof")
            elif "unit_post_repair" in b:
                reject("Unexpected POST repair proof on original implementation entry")
        completion = verify_completion(root,b,receipt,payload,actual,historical=historical or bool(shared),
                                       state=boundary_state,plan=plan,records=records[:position])
        if shared:
            expected = _handover_frontier(root,state,plan,records,b,e,completion["snapshot"],
                                          historical=historical,target_unit=target_unit)
            # The target will edit any path it inherits from this unit, directly or via a chain.
            protected = {path for path, chain in handover_chains(plan).items()
                         if uid in chain and target_unit in chain and chain.index(target_unit) > chain.index(uid)}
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
                    active_boundary=None, armed_before=None):
    units = by_id(plan)
    if plan.get("unit_revision",{}).get("contract")==POST_UNIT_REVISION_CONTRACT:
        if state["current_state"]=="IMPLEMENTATION":
            reject("Post-unit remediation intent cannot allocate implementation units again")
        if isinstance(scope,list) and {path.casefold() for path in scope if isinstance(path,str)} & {
                path.casefold() for unit in units.values() for path in unit["paths"]}:
            reject("Post-unit remediation cannot mutate retained implementation ownership")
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
                path.casefold() for path,_,_ in handover_hops(plan)}:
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
    before = None
    if _s(state):
        if active_boundary is not None:
            # Settlement and replay verify the retained pin; today's file may already hold the edit.
            before = active_boundary.get("unit_before")
            if (not isinstance(before, dict) or set(before) != set(unit["paths"])
                    or not all(_tagged_identity(value) for value in before.values())):
                reject("S unit boundary lacks its exact scoped before identities")
            from knowledge_core import pointer
            entries = pointer(root, state["workflow_id"], active_boundary["baseline"], historical=historical)["entries"]
            if any(path in entries and _tag(entries[path]) != value for path, value in before.items()):
                reject("Scoped before identity contradicts the pinned dispatch baseline")
        else:
            before = scoped_identity(root, unit["paths"])
    require_editor_authority(root, state, plan, records, uid, intent_digest, before=before, historical=historical)
    if armed_before is not None and armed_before != before:
        raise CheckError("unit_edit_stale_bytes", "Scoped unit bytes changed after the boundary was armed")
    repair=staged_repair_proof(root,state,plan,records,intent_digest,historical=historical)
    if repair:
        from knowledge_core import pointer
        schedule=pointer(root,state["workflow_id"],plan["scope_check"],historical=historical)["staging_schedule"]
        earlier=set(schedule["allowed_before_writer_units"])
        writer=schedule["writer_unit_id"]
        def rank(unit_id):
            return 0 if unit_id in earlier else 1 if unit_id==writer else 2
        for old,_ in records:
            other=old.get("execution_unit_id")
            if (other in units and other!=uid and old.get("intent_digest")==intent_digest
                    and old.get("entry_sequence",0)>=repair["entry_sequence"]
                    and (rank(other)>rank(uid) or uid in dependency_closure(units,units[other]["dependencies"]))):
                reject("Logical POST repair cannot supersede an allocated dependent or later frontier")
    deps = satisfied_receipts(root, state, plan, records, intent_digest, unit["dependencies"],
                              historical=historical, target_unit=uid, active_boundary=active_boundary)
    return {"execution_unit_id": uid, "slot_version": 2,
            "execution_unit_projection_digest": plan["execution_unit_projection"]["units_digest"],
            "execution_unit_scope_digest": canonical_digest(unit["paths"]),
            "unit_dependency_receipts": deps, **({"unit_post_repair":repair} if repair else {}),
            **({"unit_before": before} if before is not None else {})}


def verify_boundary(root, state, plan, dispatch, boundary, records, *, historical=False, settling=False):
    live = not (settling or historical)
    expected = dispatch_fields(root, state, plan, dispatch, boundary.get("allowed_paths"),
                               records, boundary["intent_digest"], historical=historical,
                               active_boundary=None if live else boundary,
                               armed_before=boundary.get("unit_before") if live else None)
    if {k: boundary[k] for k in BOUNDARY_FIELDS if k in boundary} != expected:
        reject("Boundary differs from approved execution unit identity or dependencies")


PARTIAL_UNIT_FRONTIER_CONTRACT = "knowledge-partial-unit-frontier/v1"


def partial_unit_attempts(units, slots, records, intent_digest, projection_digest):
    """Derive consumed attempts; never translate them into a new allocation."""
    if not units or set(slots)!=set(units) or len(set(slots.values()))!=len(slots):
        reject("Partial unit frontier lacks unique approved slots")
    ledger={uid:{"slot_id":slots[uid],"attempts":[],"status":"unallocated",
                 "consumed_attempts":0,"remaining_original_attempts":2}
            for uid in sorted(units)}
    seen=set()
    for b,e in records:
        if b.get("state")!="IMPLEMENTATION":
            continue
        uid=b.get("execution_unit_id")
        if (uid not in ledger or b.get("intent_digest")!=intent_digest
                or b.get("role")!="implementer" or b.get("slot_id")!=slots[uid]
                or b.get("execution_unit_projection_digest")!=projection_digest
                or b.get("execution_unit_scope_digest")!=canonical_digest(units[uid]["paths"])
                or b.get("allowed_paths")!=units[uid]["paths"]
                or not isinstance(b.get("dispatch_id"),str) or not b["dispatch_id"]
                or b["dispatch_id"] in seen or e.get("dispatch_id")!=b["dispatch_id"]
                or e.get("outcome") not in ("accepted","failed")
                or not e.get("receipt") or not e.get("return") or not e.get("boundary")):
            reject("Partial unit frontier differs from settled approved allocation")
        row=ledger[uid]
        attempt=len(row["attempts"])+1
        if row["status"]=="accepted" or attempt>2 or type(b.get("attempt")) is not int or b["attempt"]!=attempt:
            reject("Partial unit frontier has invalid consumed attempt lineage")
        seen.add(b["dispatch_id"])
        row["attempts"].append({"attempt":attempt,"dispatch_id":b["dispatch_id"],
                                "boundary":e["boundary"],"receipt":e["receipt"],"outcome":e["outcome"]})
        row["status"]=e["outcome"]
        row["consumed_attempts"]=attempt
        row["remaining_original_attempts"]=0 if row["status"]=="accepted" else 2-attempt
    return ledger


def partial_unit_frontier(root,state):
    """Read-only P1 evidence for a settled, partial disjoint implementation.

    Deliberately not a plan revision, approval, retry reservation or transition.
    A future revision route must derive its own authority from exact evidence.
    Shared, repair-entry, recovery and profile combinations remain excluded.
    """
    from knowledge_core import context, pointer, closed, logical_slot, reconcile, latest
    from knowledge_transition import settled_frontier
    from knowledge_recovery import stop_fence_status
    from knowledge_staging_schedule import unit_schedule, logical_migration, _debt_keys
    from knowledge_result_lineage import committed_payload
    from check_knowledge_targets import review_snapshot, evidence_bytes, strict_json
    if state.get("current_state")!="IMPLEMENTATION":
        reject("Partial unit frontier requires current IMPLEMENTATION")
    k,intent,workflow=context(root,state)
    plan=pointer(root,workflow,k["plan_check"])
    units=by_id(plan)
    schedule=intent.get("staging_schedule")
    if ("contract_profile" in k or not units or not unit_schedule(schedule)
            or not plan.get("unit_staging_candidate") or handover_owners(plan)
            or post_repair_entry(state) or stop_fence_status(root,workflow) is not None):
        reject("Partial unit frontier requires unfenced original disjoint logical implementation")
    state_ref=f".agents/orchestration/runtime/{workflow}.json"
    state_sha=settled_frontier(root,state)
    raw=evidence_bytes(root,state_ref,state_sha)
    if strict_json(raw,state_ref,"execution_unit_projection_invalid")!=state:
        reject("Partial unit frontier state differs from canonical snapshot")
    records=closed(root,workflow,k)
    digest=k["intent"]["sha256"]
    if logical_migration(plan):
        verify_pre_migration_chain(root,workflow,k["intent"],intent,plan,records)
    slots={uid:logical_slot(state,digest,execution_unit_id=uid,role=unit["role"])
           for uid,unit in units.items()}
    projection=plan["execution_unit_projection"]["units_digest"]
    ledger=partial_unit_attempts(units,slots,records,digest,projection)
    accepted={uid for uid,row in ledger.items() if row["status"]=="accepted"}
    required={uid for uid,unit in units.items() if unit["required"]}
    if not accepted or required<=accepted:
        reject("Partial unit frontier requires accepted units and unfinished mandatory work")
    if not records or records[-1][0].get("state")!="IMPLEMENTATION":
        reject("Partial unit frontier requires latest settled implementation return")
    for position,(b,e) in enumerate(records):
        if b.get("state")!="IMPLEMENTATION":
            continue
        provenance=pointer(root,workflow,b["intent_provenance"])
        if provenance.get("intent")!=k["intent"] or provenance.get("plan_check")!=k["plan_check"]:
            reject("Partial unit frontier differs from exact bound plan")
        original={**state,"history":state["history"][:b["entry_sequence"]],"current_state":"IMPLEMENTATION"}
        verify_boundary(root,original,plan,pointer(root,workflow,b["dispatch"]),b,records[:position],
                        historical=True)
        receipt=pointer(root,workflow,e["receipt"])
        payload,issues=committed_payload(root,workflow,b,e,historical=True)
        if (issues or not isinstance(payload,dict) or receipt.get("ordinary_success")!=(e["outcome"]=="accepted")
                or receipt.get("findings")!=[]
                or (e["outcome"]=="failed" and "execution_unit_completion" in receipt)):
            reject("Partial unit frontier requires exact reconciled ordinary outcome")
        verify_retained_unit_debt(root,workflow,records,position,receipt,schedule,historical=True)
    evidence=satisfied_receipts(root,state,plan,records,digest,accepted)
    last,receipt=latest(root,workflow,k)
    if last!=records[-1][1]["receipt"]:
        reject("Partial unit frontier latest result differs from closed lineage")
    preflight=reconcile(root,workflow,k,intent,"preflight",state=state)
    pending=_debt_keys(receipt["pending"],set(intent["planned_paths"]))
    if not pending or pending!=_debt_keys(preflight["pending"],set(intent["planned_paths"])):
        reject("Partial unit frontier requires unchanged actual outstanding debt")
    snapshot=review_snapshot(root,set(preflight["changed_paths"]),preflight["registry_digest"],intent["accuracy_docs"])
    if (snapshot!=receipt.get("snapshot_digest") or preflight["actual_registry"]!=receipt.get("actual_registry")
            or preflight["registry_digest"]!=receipt.get("registry_digest")):
        reject("Partial unit frontier workspace differs from latest reconciled result")
    declaration=intent["declaration"]
    fulfilled=sorted(set(intent["fulfilled_docs"]) |
                     {target["doc"] for cap,target in declaration["targets"].items()
                      if ("target_doc_pending",cap,target["doc"]) not in pending})
    if settled_frontier(root,state)!=state_sha:
        reject("Partial unit frontier state changed during observation")
    return {"contract":PARTIAL_UNIT_FRONTIER_CONTRACT,"workflow_id":workflow,
            "state_sha256":state_sha,"history_digest":canonical_digest(state["history"]),
            "intent":k["intent"],"plan_check":k["plan_check"],"projection_digest":projection,
            "schedule_digest":canonical_digest(schedule),"declaration_digest":intent["declaration_digest"],
            "closed_count":len(records),"closed_digest":canonical_digest(records),"latest_result":last,
            "snapshot_digest":snapshot,"registry_digest":preflight["registry_digest"],
            "registry_identity":canonical_digest(preflight["actual_registry"]),
            "pending":[list(key) for key in sorted(pending)],"fulfilled_docs":fulfilled,
            "accepted_unit_receipts":evidence,"unfinished_required_units":sorted(required-accepted),
            "unit_attempts":ledger,"writer_unit_id":schedule["writer_unit_id"],
            "revision_authorized":False,"transition_authorized":False}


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
    if _s(state):
        editors = unit_editors(root, state, plan, records, intent_digest, historical=historical)
        if editors is not None:
            if not historical:
                # Exit freshness: every verified-edited path still holds its latest editor's bytes.
                edited = sorted(editors["coverage"])
                live = unit_snapshot(root, edited)
                stale = [path for path in edited if live[path] != editors["paths"][path]["edits"][-1]["after"]]
                if stale:
                    raise CheckError("unit_edit_stale_bytes",
                                     "Verified edit history no longer matches live files: " + ", ".join(stale))
            proof["unit_editors"] = editors
    return proof
