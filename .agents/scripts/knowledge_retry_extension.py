"""B3 bounded extensions. No new approval or retry authority is implied.

The orchestrator records actual user confirmation under the existing trusted
publisher model. A hash pointer is integrity evidence, not authentication of
the human; callers must not manufacture it from agent/advisor output.
"""
from copy import deepcopy
from check_knowledge_targets import canonical_digest, CheckError

CONTRACT = "knowledge-core-retry-extension/v1"
CONFIRMATION = "knowledge-core-retry-extension-confirmation/v1"
CONTRACT_V2 = "knowledge-core-retry-extension/v2"
CONFIRMATION_V2 = "knowledge-core-retry-extension-confirmation/v2"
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
        if ext.get("contract") == CONTRACT_V2:
            # Root-scope rows are tracked by the correction-lineage fold.
            for row in ext["changes"]:
                if row["scope"] == "workflow":
                    result["effective"][row["key"]] = row["new"]
                elif row["scope"] == "slot" and row["id"] == boundary["slot_id"]:
                    result["role_overrides"].setdefault(role, {})[row["key"]] = row["new"]
            continue
        for key, change in ext["changes"].items():
            if key == WORKFLOW:
                result["effective"][key] = change["new"]
            elif ext["slot_id"] == boundary["slot_id"]:
                result["role_overrides"].setdefault(role, {})[key] = change["new"]
    return result


def validate_at(policy, prefix, slots, previous, workflow_recovery, extensions, applied, index, entries=None):
    """Replay each grant at its recorded frontier. `entries` is the full ordered lineage (closed
    records plus any pending boundary) so an S grant on a dormant parent can verify that parent."""
    from knowledge_retry_policy import limits, DEFAULTS
    if not isinstance(extensions, (list, tuple)):
        reject("Invalid retry extension lineage")
    while len(applied) < len(extensions):
        ext = extensions[len(applied)]
        if not isinstance(ext, dict) or type(ext.get("after")) is not int or ext["after"] < index:
            reject("Invalid extension position")
        if ext["after"] > index:
            return
        from knowledge_retry_policy import is_s_policy
        if (ext.get("contract") == CONTRACT_V2) != is_s_policy(policy):
            reject("Extension contract differs from the pinned retry policy")
        if is_s_policy(policy):
            # S branches first: its owner is the last settled slot or the dormant claimed parent at this prefix.
            validate_s_at(policy, prefix, ext, applied, index, entries)
            applied.append(ext)
            continue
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
        if ext.get("contract") == CONTRACT_V2:
            if not _confirmed_v2(ext, confirmation):
                reject("Exact recorded user confirmation required")
            result.append(ext)
            continue
        expected = {"contract": CONFIRMATION, "confirmed": True,
                    "extension": {key: value for key, value in ext.items() if key != "confirmation"}}
        if confirmation != expected or confirmation.get("confirmed") is not True:
            reject("Exact recorded user confirmation required")
        result.append(ext)
    return result


def _confirmed_v2(extension, confirmation):
    """Trusted verbatim approval of the whole displayed vector, bound to the receipt."""
    return (isinstance(confirmation, dict) and set(confirmation) == {"contract", "confirmed", "user_text", "extension"}
            and confirmation["contract"] == CONFIRMATION_V2 and confirmation["confirmed"] is True
            and isinstance(confirmation["user_text"], str) and bool(confirmation["user_text"].strip())
            and confirmation["extension"] == {key: value for key, value in extension.items() if key != "confirmation"})


def _s_rows(policy, extension, cap_for, workflow_limit, roots):
    """Structural and exact-old checks shared by replay and publication.

    `cap_for(key)` is the affected slot's current effective bound,
    `workflow_limit` the current workflow total, `roots` the root cap map
    (None when roots are not visible, as in pure record replay).
    """
    from knowledge_retry_policy import S_SLOT_KEYS, WORKFLOW_KEY
    rows = extension.get("changes")
    if not isinstance(rows, list) or not rows:
        reject("Extension must identify exact limits")
    seen = set()
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"scope", "id", "key", "old", "increment", "new"}
                or row["scope"] not in ("root", "workflow", "slot")
                or any(type(row[name]) is not int for name in ("old", "increment", "new"))
                or row["increment"] < 1 or row["new"] != row["old"] + row["increment"]
                or not isinstance(row["id"], str) or not row["id"] or not isinstance(row["key"], str)):
            reject("Extension rows must be exact positive increments")
        identity = (row["scope"], row["id"], row["key"])
        if identity in seen:
            reject("Duplicate extension row")
        seen.add(identity)
        if row["scope"] == "root":
            if row["key"] != "max_root_rounds":
                reject("Root rows increase the root round cap only")
            if roots is not None and roots.get(row["id"]) != row["old"]:
                reject("Root extension differs from the current cap")
        elif row["scope"] == "workflow":
            if row["key"] != WORKFLOW_KEY or row["id"] != policy["workflow_id"] or row["old"] != workflow_limit:
                reject("Workflow extension differs from the current total")
        elif row["key"] not in S_SLOT_KEYS or row["id"] != extension.get("slot_id") or row["old"] != cap_for(row["key"]):
            reject("Slot extension differs from the affected slot's current bound")
    return rows


def _s_slot_vector(cap, rows):
    from knowledge_retry_policy import s_coherent
    vector = {**cap, **{row["key"]: row["new"] for row in rows if row["scope"] == "slot"}}
    try:
        s_coherent(vector)
    except CheckError:
        reject("Slot increase must carry E and D headroom: E >= 1+C+T and D >= E+I+N")
    return vector


def _s_owner(prefix, ext, entries, index):
    """Boundary the grant names: the last settled slot, or the dormant parent at this prefix.

    The dormant parent is read from the lineage itself (the pending or later closed entry
    at `index`), never trusted from the receipt's own assertions.
    """
    candidates = []
    if prefix and prefix[-1][1] is not None:
        candidates.append(prefix[-1][0])
    if entries is not None and index < len(entries):
        candidates.append(entries[index][0])
    for boundary in candidates:
        if boundary["dispatch_id"] == ext.get("dispatch_id"):
            return boundary
    reject("Extension owner is neither the settled predecessor nor the dormant parent at its frontier")


def validate_s_at(policy, prefix, ext, applied, index, entries=None):
    """Replay check of one v2 grant against the verified frontier it names.

    Exhaustion, spend and exact confirmation are proven by the chronological correction fold;
    an accepted predecessor does not veto a grant at an exhausted frontier.
    """
    from knowledge_retry_policy import limits, WORKFLOW_KEY
    b = _s_owner(prefix, ext, entries, index)
    fields = {"contract", "previous_extension", "reason", "window_id", "checkpoint_root_ids",
              "changes", "confirmation"} | _frame_fields()
    expected = {"contract": CONTRACT_V2, "workflow_id": policy["workflow_id"],
                "policy_digest": canonical_digest(policy), "after": index,
                "history_digest": canonical_digest(prefix), "slot_id": b["slot_id"], "role": b["role"],
                "intent_digest": b["intent_digest"], "dispatch_id": b["dispatch_id"],
                "previous_extension": canonical_digest(applied[-1]) if applied else None}
    if (not isinstance(ext, dict) or set(ext) != fields or any(ext[key] != value for key, value in expected.items())
            or not isinstance(ext["reason"], str) or not ext["reason"].strip()
            or not isinstance(ext["confirmation"], dict)):
        reject("Extension identity differs from settled retry frontier")
    current = effective_policy(policy, b, applied)
    cap = limits(current, b["role"])
    rows = _s_rows(policy, ext, lambda key: cap[key], current["effective"][WORKFLOW_KEY], None)
    _s_slot_vector(cap, rows)


def _frame_fields():
    from knowledge_correction_lineage import FRAME
    return set(FRAME)


def validate_s_extension(policy, projection, extension, confirmation):
    """Validate one S grant against the lineage projection; return its rows.

    Recomputes every blocker and bound: the vector must name exact current
    limits, carry slot E/D headroom, clear every hard stop and be verbatim
    approved by the recorded confirmation. Never mutates anything.
    """
    from knowledge_retry_policy import is_s_policy, WORKFLOW_KEY
    from knowledge_correction_lineage import slot_limits, is_pointer, action_capacity
    if not is_s_policy(policy):
        reject("S extension requires the S retry policy")
    fields = {"contract", "previous_extension", "reason", "window_id", "checkpoint_root_ids",
              "changes", "confirmation"} | _frame_fields()
    if not isinstance(extension, dict) or set(extension) != fields or extension["contract"] != CONTRACT_V2:
        reject("Extension fields differ from the v2 contract")
    head = extension["prior_head"]
    if (extension["workflow_id"] != policy["workflow_id"] or extension["policy_digest"] != canonical_digest(policy)
            or (head["sha256"] if is_pointer(head) else head) != projection["head_digest"]
            or extension["root_ids"] != projection["open_roots"]
            or extension["window_id"] != projection["window_id"]
            or extension["checkpoint_root_ids"] != projection["pending_checkpoint_root_ids"]
            or extension["previous_extension"] != projection["last_extension"]
            or not isinstance(extension["reason"], str) or not extension["reason"].strip()
            or not is_pointer(extension["confirmation"])
            or not isinstance(extension["slot_id"], str) or not isinstance(extension["role"], str)):
        reject("Extension differs from the current verified frontier")
    slot, role = extension["slot_id"], extension["role"]
    owner = {"slot_id": slot, "role": role, "dispatch_id": extension["dispatch_id"]}
    capacity = action_capacity(policy, projection, owner)
    if capacity is None:
        reject("Extension action binding is unverifiable")
    # One action-specific view: the frame must show every blocker of the action the grant serves.
    blockers = sorted(set(projection["stop_reasons"]) | set(capacity["stops"]))
    if extension["stop_reasons"] != blockers or not blockers:
        reject("Extension differs from the action's verified blockers")
    cap = slot_limits(policy, projection["limits"], slot, role)
    workflow_limit = projection["limits"]["workflow"].get(WORKFLOW_KEY, policy["effective"][WORKFLOW_KEY])
    rows = _s_rows(policy, extension, lambda key: cap[key], workflow_limit,
                   {rid: root["cap"] for rid, root in projection["roots"].items() if root["status"] == "open"})
    vector = _s_slot_vector(cap, rows)
    used = projection["slot_spend"].get(slot) or {}
    if (vector["max_execution_attempts"] < used.get("executions", 0) + used.get("reserved", 0)
            or vector["max_dispatches_per_slot"] < used.get("dispatches", 0)):
        reject("Slot increase must preserve used and reserved headroom")
    exhausted = {key for key, remaining in capacity["remaining"].items() if remaining < 0}
    for row in rows:
        # Only a limit that blocks this action may grow; E and D carry headroom for the slot vector.
        root = projection["roots"].get(row["id"]) if row["scope"] == "root" else None
        if row["scope"] == "root" and (root is None or root["status"] != "open" or root["rounds"] < root["cap"]):
            reject("Root increase names a root that is not exhausted")
        if row["scope"] == "workflow" and projection["workflow_spend"] < workflow_limit:
            reject("Workflow increase is not needed: the total is not exhausted")
        if (row["scope"] == "slot" and row["key"] not in exhausted
                and row["key"] not in ("max_execution_attempts", "max_dispatches_per_slot")):
            reject("Slot increase names a limit that does not block this action")
    # Apply the exact approved rows and the covered acknowledgment, then reprice the same action.
    prospective = deepcopy(projection)
    for row in rows:
        if row["scope"] == "root":
            prospective["limits"]["root"][row["id"]] = row["new"]
            prospective["roots"][row["id"]]["cap"] = row["new"]
        elif row["scope"] == "workflow":
            prospective["limits"]["workflow"][row["key"]] = row["new"]
        else:
            prospective["limits"]["slot"].setdefault(row["id"], {})[row["key"]] = row["new"]
    prospective["latched"], prospective["pending_checkpoint_root_ids"] = False, []
    remaining = action_capacity(policy, prospective, owner)["stops"]
    if remaining:
        reject("Extension leaves the action blocked by: " + ",".join(remaining))
    if not _confirmed_v2(extension, confirmation):
        reject("Exact recorded user confirmation required")
    return deepcopy(rows)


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
    from workflow_definition import b3_profile, s_profile
    from knowledge_core import context, closed, pointer
    from knowledge_retry_policy import pinned_policy, replay_verified_lineage
    from knowledge_worktree import require_parent_idle
    k, _, workflow = context(root, state)
    if not b3_profile(k):
        reject("Budget extension requires B3 profile")
    if s_profile(k):
        reject("S grants publish through the guarded v2 extend-retry-budget route")
    if any(k.get(key) for key in ("outstanding_boundary", "expected_review", "dispatch_claim", "partial_recovery")):
        reject("Settle or reconcile outstanding allocation before extension")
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
