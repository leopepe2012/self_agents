"""B3 bounded extensions. No new approval or retry authority is implied.

The orchestrator records actual user confirmation under the existing trusted
publisher model. A hash pointer is integrity evidence, not authentication of
the human; callers must not manufacture it from agent/advisor output.
"""
from copy import deepcopy
from check_knowledge_targets import canonical_digest, CheckError

CONTRACT = "knowledge-core-retry-extension/v1"
CONFIRMATION = "knowledge-core-retry-extension-confirmation/v1"
COUNTERS = {"max_execution_attempts": "executions", "max_infrastructure_retries": "infrastructure",
            "max_delivery_corrections": "corrections", "max_no_start_recoveries": "no_start",
            "max_dispatches_per_slot": "dispatches"}
WORKFLOW = "max_recovery_dispatches_per_workflow"


def reject(message):
    raise CheckError("core_retry_extension_invalid", message)


def effective_policy(policy, boundary, extensions):
    result = deepcopy(policy)
    role = boundary["role"]
    for ext in extensions:
        for key, change in ext["changes"].items():
            if key == WORKFLOW:
                result["effective"][key] = change["new"]
            elif ext["slot_id"] == boundary["slot_id"]:
                result["role_overrides"].setdefault(role, {})[key] = change["new"]
    return result


def validate_at(policy, prefix, slots, previous, workflow_recovery, extensions, applied, index):
    from knowledge_retry_policy import limits, DEFAULTS
    if not isinstance(extensions, (list, tuple)):
        reject("Invalid retry extension lineage")
    while len(applied) < len(extensions):
        ext = extensions[len(applied)]
        if not isinstance(ext, dict) or type(ext.get("after")) is not int or ext["after"] < index:
            reject("Invalid extension position")
        if ext["after"] > index:
            return
        if not prefix or prefix[-1][1] is None:
            reject("Extension requires settled predecessor")
        b, resolution = prefix[-1]
        slot = b["slot_id"]
        expected = {"contract": CONTRACT, "workflow_id": policy["workflow_id"],
                    "policy_digest": canonical_digest(policy), "after": index,
                    "history_digest": canonical_digest(prefix), "slot_id": slot,
                    "role": b["role"], "intent_digest": b["intent_digest"],
                    "dispatch_id": b["dispatch_id"],
                    "previous_extension": canonical_digest(applied[-1]) if applied else None,
                    "changes": ext.get("changes"), "reason": ext.get("reason"),
                    "confirmation": ext.get("confirmation")}
        if (ext != expected or resolution.get("outcome") == "accepted"
                or not isinstance(ext["reason"], str) or not ext["reason"].strip()
                or not isinstance(ext["confirmation"], dict)):
            reject("Extension identity differs from settled retry frontier")
        changes = ext["changes"]
        if not isinstance(changes, dict) or not changes or set(changes) - (set(COUNTERS) | {WORKFLOW}):
            reject("Extension must identify exact limits")
        cap = limits(effective_policy(policy, b, applied), b["role"])
        for key, change in changes.items():
            used = workflow_recovery if key == WORKFLOW else slots[slot][COUNTERS[key]]
            if (not isinstance(change, dict) or set(change) != {"old", "new"}
                    or type(change["old"]) is not int or type(change["new"]) is not int
                    or change["old"] != cap[key] or change["new"] != cap[key]+1
                    or change["new"] > DEFAULTS[key]+1 or used < cap[key]):
                reject("Extension must increase an exhausted limit by exactly one")
            if any(key in old["changes"] and (key == WORKFLOW or old["slot_id"] == slot)
                   for old in applied):
                reject("Limit already extended for this scope")
        applied.append(ext)


def read_extensions(root, workflow, k, *, historical=False):
    from knowledge_core import pointer
    refs = k.get("retry_extensions", [])
    if not isinstance(refs, list):
        reject("Invalid extension pointer lineage")
    result = []
    for ref in refs:
        ext = pointer(root, workflow, ref, historical=historical)
        if not isinstance(ext, dict):
            reject("Invalid extension receipt")
        confirmation = pointer(root, workflow, ext.get("confirmation"), historical=historical)
        expected = {"contract": CONFIRMATION, "confirmed": True,
                    "extension": {key: value for key, value in ext.items() if key != "confirmation"}}
        if confirmation != expected or confirmation.get("confirmed") is not True:
            reject("Exact recorded user confirmation required")
        result.append(ext)
    return result


def require_current_slot(state, boundary, intent_digest):
    """Resolve BLOCKED against its actual preceding stage, not a fabricated resume."""
    from knowledge_core import logical_slot
    stage=boundary["state"]
    if boundary["intent_digest"]!=intent_digest:
        reject("Extension must retain current retry intent")
    candidate=state
    if state["current_state"]=="BLOCKED":
        history=state.get("history",[])
        blocker=state.get("execution",{}).get("blocker") or {}
        if (blocker.get("resume_target")!=stage or not history
                or history[-1].get("from_state")!=stage or history[-1].get("to_state")!="BLOCKED"):
            reject("Extension BLOCKED resume target differs from settled stage")
        candidate={**state,"current_state":stage,"history":history[:-1]}
    elif state["current_state"]!=stage or state.get("active_agent")!=boundary["role"]:
        reject("Extension must retain current retry stage and role")
    if logical_slot(candidate,intent_digest)!=boundary["slot_id"]:
        reject("Extension must retain current logical retry slot")


def publish_extension(root, state, request):
    """CAS caller owns lock; no outstanding allocation or mutation permitted."""
    from workflow_definition import b3_profile
    from knowledge_core import context, closed, pointer
    from knowledge_retry_policy import pinned_policy, replay_verified_lineage
    from knowledge_worktree import require_free, require_parent_idle
    k, _, workflow = context(root, state)
    if not b3_profile(k):
        reject("Budget extension requires B3 profile")
    if any(k.get(key) for key in ("outstanding_boundary", "expected_review", "dispatch_claim", "partial_recovery")):
        reject("Settle or reconcile outstanding allocation before extension")
    require_free(root)
    require_parent_idle(root,workflow)
    records = closed(root,workflow,k)
    if not records:
        reject("Extension requires exhausted settled lineage")
    b, resolution = records[-1]
    require_current_slot(state,b,k["intent"]["sha256"])
    ref = request["extension"]
    if ref in k.get("retry_extensions", []):
        reject("Extension already recorded; no additional capacity")
    updated = deepcopy(k)
    updated.setdefault("retry_extensions", []).append(ref)
    extensions = read_extensions(root,workflow,updated)
    if extensions[-1].get("after") != len(records):
        reject("Extension must bind current committed frontier")
    view = replay_verified_lineage(root,workflow,pinned_policy(root,k,workflow),records,extensions=extensions)
    return {"outcome": "retry_budget_extended", "project_knowledge": updated,
            "retry_accounting": view, "transition_authorized": False}
