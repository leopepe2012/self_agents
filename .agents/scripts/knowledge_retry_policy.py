"""B3/S staged retry accounting: derive reservations and charges from verified lineage.

No mutable counter ledger. Callers must supply boundaries/resolutions already
verified by the core. This module does not authenticate native events, authorize
dispatch, publish state, or infer infrastructure exemptions from result text.
`knowledge-core-retry-policy/v2` (S) adds workflow-wide root and observation
settings, an own task-retry allowance and coherent slot capacity; B3/B4 keep v1.
"""
from copy import deepcopy
import re
from check_knowledge_targets import CheckError, canonical_digest
from workflow_definition import S_CONTRACT_PROFILE

CONTRACT = "knowledge-core-retry-policy/v1"
CONTRACT_V2 = "knowledge-core-retry-policy/v2"
CONFIG_REF = ".agents/orchestration/orchestration.config.json"
DEFAULTS = {
    "max_execution_attempts": 2,
    "max_infrastructure_retries": 2,
    "max_delivery_corrections": 2,
    "max_no_start_recoveries": 1,
    "max_dispatches_per_slot": 5,
    "max_recovery_dispatches_per_workflow": 20,
}
ROLES = {"implementer", "tester", "code_reviewer"}
WORKFLOWS = {"wf_feature_development", "wf_bug_resolving", "wf_quick_update"}
SLOT_LIMITS = set(DEFAULTS) - {"max_recovery_dispatches_per_workflow"}
WORKFLOW_KEY = "max_recovery_dispatches_per_workflow"
S_SLOT_KEYS = frozenset(("max_delivery_corrections", "max_task_retries", "max_infrastructure_retries",
                         "max_no_start_recoveries", "max_execution_attempts", "max_dispatches_per_slot"))
S_KEYS = frozenset(("max_root_rounds", "root_checkpoint", "max_no_progress_rounds", "min_open_roots",
                    WORKFLOW_KEY)) | S_SLOT_KEYS
S_NONNEGATIVE = frozenset(("max_delivery_corrections", "max_task_retries",
                           "max_infrastructure_retries", "max_no_start_recoveries"))
# Slot vector key -> projected counter; E and D are checked separately.
S_COUNTER = {"max_delivery_corrections": "corrections", "max_task_retries": "task_retries",
             "max_infrastructure_retries": "infrastructure", "max_no_start_recoveries": "no_start"}


def reject(message):
    raise CheckError("core_retry_policy_invalid", message)


def is_s_policy(policy):
    return isinstance(policy, dict) and policy.get("contract") == CONTRACT_V2


def s_minimum(key):
    return 0 if key in S_NONNEGATIVE else 2 if key == "min_open_roots" else 1


def s_coherent(values):
    """One slot vector must fit its own bounds: E >= 1+C+T and D >= E+I+N."""
    executions, dispatches = values["max_execution_attempts"], values["max_dispatches_per_slot"]
    if (executions < 1 + values["max_delivery_corrections"] + values["max_task_retries"]
            or dispatches < executions + values["max_infrastructure_retries"] + values["max_no_start_recoveries"]):
        reject("Incoherent retry capacity: require E >= 1+C+T and D >= E+I+N")


def s_checked_defaults(defaults):
    if not isinstance(defaults, dict) or set(defaults) != S_KEYS:
        reject("S retry policy requires complete configured defaults")
    for key, value in defaults.items():
        if type(value) is not int or value < s_minimum(key):
            reject("Invalid S retry default: " + key)
    if defaults["root_checkpoint"] > defaults["max_root_rounds"]:
        reject("Root checkpoint cannot exceed the root round cap")
    s_coherent(defaults)
    return dict(defaults)


def s_checked_overrides(value, allowed, bounds):
    if not isinstance(value, dict) or set(value) - allowed:
        reject("Unsupported retry policy override")
    for key, limit in value.items():
        # Initial overrides tighten only; growth is an approved extension.
        if type(limit) is not int or not s_minimum(key) <= limit <= bounds[key]:
            reject("Invalid or unapproved retry limit: " + key)
    return dict(value)


def s_pin(workflow, workflow_name, knowledge_policy, *, defaults, workflow_overrides=None, role_overrides=None):
    check_identity(workflow, workflow_name, knowledge_policy)
    defaults = s_checked_defaults(defaults)
    overrides = s_checked_overrides({} if workflow_overrides is None else workflow_overrides,
                                    S_KEYS - {"min_open_roots"}, defaults)
    effective = {**defaults, **overrides}
    if effective["root_checkpoint"] > effective["max_root_rounds"]:
        reject("Root checkpoint cannot exceed the root round cap")
    s_coherent(effective)
    roles = {} if role_overrides is None else role_overrides
    if not isinstance(roles, dict) or set(roles) - ROLES:
        reject("Unsupported retry policy role")
    checked_roles = {role: s_checked_overrides(values, S_SLOT_KEYS, effective) for role, values in roles.items()}
    for values in checked_roles.values():
        s_coherent({**effective, **values})
    return {"contract": CONTRACT_V2, "workflow_id": workflow, "workflow_name": workflow_name,
            "profile": S_CONTRACT_PROFILE, "knowledge_policy": deepcopy(knowledge_policy),
            "defaults": defaults, "workflow_overrides": overrides,
            "role_overrides": checked_roles, "effective": effective}


def check_identity(workflow, workflow_name, knowledge_policy):
    if not isinstance(workflow, str) or not workflow or workflow_name not in WORKFLOWS:
        reject("Retry policy requires exact workflow identity")
    if (not isinstance(knowledge_policy, dict) or set(knowledge_policy) != {"ref", "sha256"}
            or not isinstance(knowledge_policy["ref"], str) or not knowledge_policy["ref"]
            or not isinstance(knowledge_policy["sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", knowledge_policy["sha256"])):
        reject("Retry policy requires pinned knowledge policy")


def checked_overrides(value, allowed):
    if not isinstance(value, dict) or set(value) - allowed:
        reject("Unsupported retry policy override")
    for key, limit in value.items():
        # Initial policy overrides may tighten defaults only. Increasing a
        # bound is a separate authorized extension (B3-T03).
        if type(limit) is not int or not (0 if key in (
                "max_infrastructure_retries", "max_delivery_corrections",
                "max_no_start_recoveries", "max_recovery_dispatches_per_workflow") else 1) <= limit <= DEFAULTS[key]:
            reject("Invalid or unapproved retry limit: " + key)
    return dict(value)


def pin(workflow, workflow_name, knowledge_policy, *, workflow_overrides=None, role_overrides=None):
    check_identity(workflow, workflow_name, knowledge_policy)
    overrides = checked_overrides({} if workflow_overrides is None else workflow_overrides, set(DEFAULTS))
    roles = {} if role_overrides is None else role_overrides
    if not isinstance(roles, dict) or set(roles) - ROLES:
        reject("Unsupported retry policy role")
    checked_roles = {role: checked_overrides(values, SLOT_LIMITS) for role, values in roles.items()}
    effective = {**DEFAULTS, **overrides}
    for values in checked_roles.values():
        if any(limit > effective[key] for key, limit in values.items()):
            reject("Role override cannot relax workflow bound")
    value = {"contract": CONTRACT, "workflow_id": workflow, "workflow_name": workflow_name,
             "knowledge_policy": deepcopy(knowledge_policy), "workflow_overrides": overrides,
             "role_overrides": checked_roles, "effective": effective}
    return value


def verify_policy(value, workflow, workflow_name, knowledge_policy):
    if not isinstance(value, dict):
        reject("Missing pinned retry policy")
    if value.get("contract") == CONTRACT_V2:
        expected = s_pin(workflow, workflow_name, knowledge_policy, defaults=value.get("defaults"),
                         workflow_overrides=value.get("workflow_overrides"),
                         role_overrides=value.get("role_overrides"))
    else:
        expected = pin(workflow, workflow_name, knowledge_policy,
                       workflow_overrides=value.get("workflow_overrides"),
                       role_overrides=value.get("role_overrides"))
    if value != expected:
        reject("Pinned retry policy identity or effective limits differ")
    return expected


def limits(policy, role):
    if role not in ROLES:
        reject("Unsupported retry role")
    return {**policy["effective"], **policy["role_overrides"].get(role, {})}


def empty_counts(policy=None):
    counts = {"dispatches": 0, "executions": 0, "reserved": 0,
              "infrastructure": 0, "corrections": 0, "no_start": 0}
    if is_s_policy(policy):
        counts["task_retries"] = 0
    return counts


def settlement(resolution):
    """Only positively verified core evidence releases E.

    Infrastructure evidence is authenticated by core.closed before replay.
    Unknown terminal, rejected return, owner retirement, and unclaimed
    declarations consume E; unresolved allocations stay reserved.
    """
    if (resolution.get("outcome") == "interrupted"
            and resolution.get("return_disposition") == "not_delivered"
            and resolution.get("infrastructure_evidence")):
        return "verified_infrastructure"
    if (resolution.get("outcome") == "not_started"
            and resolution.get("return_disposition") == "not_delivered"
            and resolution.get("claim")
            and (resolution.get("native_lifecycle") or {}).get("status") == "vetoed"
            and (resolution.get("native_lifecycle") or {}).get("veto")):
        return "verified_no_start"
    return "execution"


def allocation_category(previous, targeted=False):
    """Purpose of the next dispatch. `targeted` (S only) is verified repair of
    named causal roots: it uses a correction, never a disguised task retry, and
    may be the first dispatch of a new slot."""
    if previous is None:
        return "correction" if targeted else "initial"
    if previous.get("outcome") == "accepted":
        reject("Accepted predecessor cannot retry")
    if previous.get("return_disposition") == "rejected":
        return "correction"
    # A replacement of an unexecuted original carries its purpose and uses its
    # own category, so the original purpose is never charged twice.
    if settlement(previous) == "verified_no_start":
        return "no_start"
    if settlement(previous) == "verified_infrastructure":
        return "infrastructure"
    return "correction" if targeted else "task_retry"


def require_capacity(counts, workflow_recovery, policy, role, category):
    cap = limits(policy, role)
    checks = [
        ("max_dispatches_per_slot", counts["dispatches"]),
        ("max_execution_attempts", counts["executions"] + counts["reserved"]),
    ]
    if category != "initial":
        checks.append(("max_recovery_dispatches_per_workflow", workflow_recovery))
    fields = {"no_start": ("max_no_start_recoveries", "no_start"),
              "correction": ("max_delivery_corrections", "corrections"),
              "infrastructure": ("max_infrastructure_retries", "infrastructure")}
    if is_s_policy(policy):
        fields["task_retry"] = ("max_task_retries", "task_retries")
    if category in fields:
        key, counter = fields[category]
        checks.append((key, counts[counter]))
    for key, used in checks:
        if used >= cap[key]:
            raise CheckError("core_retry_budget_exhausted", f"{key}: {used}/{cap[key]}; explicit bounded extension or stop required")


def reservation(policy, counts, workflow_recovery, boundary, previous):
    s_policy = is_s_policy(policy)
    roots = boundary.get("targeted_roots", []) if s_policy else []
    if s_policy and (not isinstance(roots, list) or any(not isinstance(r, str) or not r for r in roots)
                     or roots != sorted(set(roots))):
        reject("Targeted roots must be sorted distinct root IDs")
    category = allocation_category(previous, bool(roots))
    require_capacity(counts, workflow_recovery, policy, boundary["role"], category)
    if type(boundary["attempt"]) is not int or boundary["attempt"] != counts["dispatches"] + 1:
        reject("Dispatch ordinal differs from allocated lineage")
    value = {"contract": "knowledge-core-retry-reservation/v1",
             "policy_digest": canonical_digest(policy), "workflow_id": policy["workflow_id"],
             "slot_id": boundary["slot_id"], "dispatch_id": boundary["dispatch_id"],
             "ordinal": boundary["attempt"], "role": boundary["role"],
             "intent_digest": boundary["intent_digest"], "category": category,
             "execution_reserved": 1}
    if s_policy:
        value["contract"] = "knowledge-core-retry-reservation/v2"
        value["roots"] = list(roots)
    return value


def replay(policy, records, *, pending=None, revision_count=None, extensions=()):
    """Return derived view of verified ordered closed boundaries plus optional arm.

    revision_count(boundary, resolution) must count verified effective sealed
    successors, never caller-supplied mutable counters. Pending revisions are
    supplied using the same callback with resolution=None.
    """
    slots = {}
    previous = {}
    identities = {}
    seen = set()
    tester_cycles = set()
    workflow_recovery = 0
    entries = list(records)
    if any(resolution is None for _, resolution in entries):
        reject("Unsettled allocation cannot appear in closed lineage")
    if pending is not None:
        entries.append((pending, None))
    from knowledge_retry_extension import validate_at, effective_policy
    applied = []
    for index, (boundary, resolution) in enumerate(entries):
        validate_at(policy, entries[:index], slots, previous, workflow_recovery,
                    extensions, applied, index, entries)
        slot = boundary["slot_id"]
        current_policy = effective_policy(policy, boundary, applied)
        if boundary.get("workflow_id") != policy["workflow_id"] or boundary["dispatch_id"] in seen:
            reject("Repeated or foreign retry allocation")
        seen.add(boundary["dispatch_id"])
        # Production core pins a cycle token on actual tester boundaries.
        # The pure accounting fixtures deliberately have no boundary contract.
        if boundary.get("contract") and boundary["role"]=="tester":
            token=boundary.get("tester_cycle_token")
            if not isinstance(token,str) or not token.strip() or token in tester_cycles:
                reject("Missing or repeated B3 tester cycle token")
            tester_cycles.add(token)
        identity = (boundary["role"], boundary["state"], boundary["intent_digest"])
        if slot in identities and identities[slot] != identity:
            reject("Retry slot identity changed")
        identities[slot] = identity
        counts = slots.setdefault(slot, empty_counts(policy))
        # A grant on this dormant parent was published after the parent was reserved (DEC-004/005):
        # its own reservation keeps the price it was made at; the grant governs later actions.
        reserved_at = (effective_policy(policy, boundary,
                                        [x for x in applied if x.get("dispatch_id") != boundary["dispatch_id"]])
                       if any(x.get("dispatch_id") == boundary["dispatch_id"] for x in applied)
                       else current_policy)
        expected = reservation(reserved_at, counts, workflow_recovery, boundary, previous.get(slot))
        if boundary.get("retry_reservation") != expected:
            reject("Persisted retry reservation differs from derived allocation")
        category = expected["category"]
        counts["dispatches"] += 1
        counts["reserved"] += 1
        if category != "initial":
            workflow_recovery += 1
        counter = {"no_start": "no_start", "correction": "corrections", "infrastructure": "infrastructure",
                   **({"task_retry": "task_retries"} if is_s_policy(policy) else {})}.get(category)
        if counter:
            counts[counter] += 1
        if revision_count is None and resolution is not None and resolution.get("delivery_revision"):
            reject("Sealed delivery requires verified correction lineage")
        corrections = revision_count(boundary, resolution) if revision_count else 0
        if type(corrections) is not int or corrections < 0:
            reject("Invalid verified delivery correction count")
        counts["corrections"] += corrections
        if counts["corrections"] > limits(current_policy, boundary["role"])["max_delivery_corrections"]:
            reject("Delivery correction budget exceeded")
        if resolution is not None:
            if resolution.get("dispatch_id") != boundary["dispatch_id"]:
                reject("Settlement differs from allocated dispatch")
            outcome = resolution.get("outcome")
            disposition = resolution.get("return_disposition")
            if (outcome not in ("accepted", "failed", "not_started", "interrupted")
                    or (outcome == "accepted" and disposition != "accepted")
                    or (outcome == "failed" and disposition not in ("accepted", "rejected"))
                    or (outcome in ("not_started", "interrupted") and disposition != "not_delivered")):
                reject("Resolution outcome/disposition differs from typed accounting contract")
            counts["reserved"] -= 1
            if settlement(resolution) == "execution":
                counts["executions"] += 1
            previous[slot] = resolution
    if pending is None:
        validate_at(policy, entries, slots, previous, workflow_recovery,
                    extensions, applied, len(entries), entries)
    if len(applied) != len(extensions):
        reject("Retry extension is outside committed lineage")
    return {"slots": slots, "workflow_recovery": workflow_recovery}


def verified_revision_count(root, workflow, boundary, revision, *, historical=False):
    """Count only effective B2 immutable successors, not the first seal.

    The core must already have validated boundary, claim and resolution (or
    current active revision). The shared B2 reader rechecks the exact chain;
    a bad/missing snapshot is an error, never a zero-correction fallback.
    """
    if revision is None:
        return 0
    if boundary.get("role") != "tester":
        reject("Only a tester allocation may retain a delivery revision")
    from knowledge_delivery_revision import chain
    return len(chain(root, workflow, boundary, revision, historical=historical)) - 1


def replay_verified_lineage(root, workflow, policy, records, *,
                            pending=None, pending_revision=None, historical=False, extensions=()):
    """B3/RC05 bridge over core-verified B2 revision and resolution lineage.

    This is a read-only projection; it neither establishes live authority
    nor changes the B2 profile. Pass only the current authoritative pending
    boundary and its verified active revision. No caller-supplied counts.
    """
    if workflow != policy.get("workflow_id"):
        reject("Retry policy belongs to another workflow")
    if pending is None and pending_revision is not None:
        reject("Pending delivery revision without an allocated boundary")
    if historical and pending is not None:
        reject("Terminal retry history cannot retain a pending allocation")
    def corrections(boundary, resolution):
        revision = resolution.get("delivery_revision") if resolution is not None else pending_revision
        return verified_revision_count(root, workflow, boundary, revision, historical=historical)
    return replay(policy, records, pending=pending, revision_count=corrections, extensions=extensions)


def prepare_reservation(root, workflow, policy, records, boundary, *, extensions=()):
    """Derive a proposal against closed, core-verified lineage without charging.

    A publisher must recompute under its existing lock/CAS at arm and compare
    the complete immutable boundary. Outstanding boundary/claim/lease checks
    remain the caller's independent authority.
    """
    records = list(records)
    from knowledge_retry_extension import effective_policy
    view = replay_verified_lineage(root, workflow, policy, records, extensions=extensions)
    slot = boundary["slot_id"]
    previous = next((r for b, r in reversed(records) if b["slot_id"] == slot), None)
    if boundary.get("workflow_id") != workflow or any(
            b["dispatch_id"] == boundary["dispatch_id"] for b, _ in records):
        reject("Repeated or foreign retry allocation")
    candidate = reservation(effective_policy(policy, boundary, extensions), view["slots"].get(slot, empty_counts(policy)),
                            view["workflow_recovery"], boundary, previous)
    # Reuse replay to enforce exact role/stage/intent continuity as well as
    # category limits before returning the unallocated proposal.
    replay_verified_lineage(root, workflow, policy, records,
                            pending={**boundary, "retry_reservation": candidate}, extensions=extensions)
    return candidate


def pin_from_config(root, workflow, workflow_name, knowledge_policy, *, profile=None):
    """The single retry-policy source, read only at fresh bootstrap.

    `retry_policy.defaults` feeds S alone and must be complete there; B3/B4
    keep their v1 defaults and take only permitted tightening from
    `retry_policy.workflows`, never S-only defaults.
    """
    from check_knowledge_targets import read_optional_bytes, strict_json
    raw = read_optional_bytes(root, CONFIG_REF)
    config = {} if raw is None else strict_json(raw, CONFIG_REF, "core_retry_policy_invalid")
    if not isinstance(config, dict) or set(config) - {"retry_policy"}:
        reject("Unsupported orchestration configuration")
    section = config.get("retry_policy", {})
    if not isinstance(section, dict) or set(section) - {"defaults", "workflows"}:
        reject("Unsupported retry policy configuration")
    workflows = section.get("workflows", {})
    if not isinstance(workflows, dict) or set(workflows) - WORKFLOWS:
        reject("Unsupported retry policy workflow override")
    s_selected = profile == S_CONTRACT_PROFILE
    if s_selected and "defaults" not in section:
        reject("S retry policy requires complete configured defaults")
    def build(name, item):
        if not isinstance(item, dict) or set(item) - {"limits", "roles"}:
            reject("Unsupported workflow retry override fields")
        if s_selected:
            return s_pin(workflow, name, knowledge_policy, defaults=section["defaults"],
                         workflow_overrides=item.get("limits"), role_overrides=item.get("roles"))
        return pin(workflow, name, knowledge_policy,
                   workflow_overrides=item.get("limits"), role_overrides=item.get("roles"))
    # Every configured workflow is validated, not only the enrolled one.
    policies = {name: build(name, item) for name, item in workflows.items()}
    return policies.get(workflow_name) or build(workflow_name, {})


def pinned_policy(root, k, workflow, *, workflow_name=None):
    from knowledge_bootstrap import retry_policy_ref, canonical_bytes
    from check_knowledge_targets import evidence_bytes, digest_bytes
    policy = k.get("retry_policy")
    if not isinstance(policy, dict):
        reject("Missing pinned retry policy")
    verified = verify_policy(policy, workflow, workflow_name if workflow_name is not None else policy.get("workflow_name"), k.get("policy"))
    from workflow_definition import s_profile
    if is_s_policy(verified) != s_profile(k):
        reject("Pinned retry policy contract differs from the pinned profile")
    raw=canonical_bytes(verified)
    expected={"ref":retry_policy_ref(workflow),"sha256":digest_bytes(raw)}
    if k.get("retry_policy_ref")!=expected or evidence_bytes(root,expected["ref"],expected["sha256"])!=raw:
        reject("Pinned retry policy differs from immutable bootstrap snapshot")
    return verified


def verified_state_view(root, state, *, records=None):
    """Project authoritative closed and current pending lineage, without writes."""
    from knowledge_core import closed, pointer
    from knowledge_delivery_revision import current_revision
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    policy = pinned_policy(root,k,workflow,workflow_name=state["workflow_name"])
    if records is None:
        records = closed(root, workflow, k)
    active = [k[key] for key in ("outstanding_boundary", "expected_review") if k.get(key)]
    if len(active) > 1 or (not active and k.get("dispatch_claim")):
        reject("Ambiguous pending retry allocation")
    boundary = pointer(root, workflow, active[0]) if active else None
    revision = current_revision(root, state, active[0], boundary) if boundary else None
    from knowledge_retry_extension import read_extensions
    view = replay_verified_lineage(root, workflow, policy, records, pending=boundary,
                                   pending_revision=revision, extensions=read_extensions(root,workflow,k))
    if is_s_policy(policy):
        from knowledge_correction_lineage import verify_state
        view = {**view, "correction": verify_state(root, workflow, k, policy, records, pending=boundary)}
    return view


def s_slot_capacity(policy, boundary, projection):
    """Used, reserved and proposed cost of one slot against its effective vector.

    `projection` is the correction-lineage fold; `boundary` names `slot_id`,
    `role`, the proposed `category` (or a `retry_reservation`) and optional
    `targeted_roots`. Delivery-revision successors are counted by `replay`.
    Returns remaining capacity per applicable key and every applicable stop.
    """
    if not is_s_policy(policy):
        reject("Slot capacity requires the S retry policy")
    from knowledge_correction_lineage import slot_limits, blocking, CATEGORIES, SLOT_COUNTER
    slot, role = boundary["slot_id"], boundary["role"]
    category = boundary.get("category") or (boundary.get("retry_reservation") or {}).get("category")
    if category not in CATEGORIES:
        reject("Slot capacity requires the proposed purpose")
    cap = slot_limits(policy, projection["limits"], slot, role)
    used = {"dispatches": 0, "executions": 0, "reserved": 0, "corrections": 0, "task_retries": 0,
            "infrastructure": 0, "no_start": 0, **(projection["slot_spend"].get(slot) or {})}
    remaining = {"max_dispatches_per_slot": cap["max_dispatches_per_slot"] - used["dispatches"] - 1,
                 "max_execution_attempts": cap["max_execution_attempts"] - used["executions"] - used["reserved"] - 1}
    if category in SLOT_COUNTER:
        key = next(k for k, c in S_COUNTER.items() if c == SLOT_COUNTER[category])
        remaining[key] = cap[key] - used[SLOT_COUNTER[category]] - 1
    stops = set(blocking(policy, projection, category, list(boundary.get("targeted_roots", []))))
    if any(value < 0 for value in remaining.values()):
        stops.add("slot_exhausted")
    return {"slot_id": slot, "role": role, "category": category, "limits": cap, "used": used,
            "remaining": remaining, "stops": sorted(stops)}



def tester_telemetry(root,state):
    """Read-only per-dispatch projection, never derive capacity from metrics."""
    from workflow_definition import b3_profile, TERMINAL
    from knowledge_core import closed, pointer
    k=state.get("execution",{}).get("project_knowledge") or {}
    if not b3_profile(k):
        return None
    workflow=state["workflow_id"]
    terminal=state["current_state"] in TERMINAL
    if terminal:
        from knowledge_recovery import historical
        historical(root,state)
    records=closed(root,workflow,k,historical=terminal)
    policy=pinned_policy(root,k,workflow,workflow_name=state["workflow_name"])
    from knowledge_retry_extension import read_extensions
    if terminal:
        view=replay_verified_lineage(root,workflow,policy,records,historical=True,
            extensions=read_extensions(root,workflow,k,historical=True))
    else:
        view=verified_state_view(root,state,records=records)
        ref=k.get("outstanding_boundary") or k.get("expected_review")
        if ref:
            records=[*records,(pointer(root,workflow,ref),None)]
    attempts=[]
    for b,r in records:
        if b["role"]!="tester":
            continue
        reservation=b["retry_reservation"]
        attempts.append({"cycle_token":b["tester_cycle_token"],"phase":b["state"],
            "slot_id":b["slot_id"],"dispatch_id":b["dispatch_id"],"dispatch_ordinal":b["attempt"],
            "policy_digest":reservation["policy_digest"],"allocation_category":reservation["category"],
            "settlement_category":settlement(r) if r is not None else "pending",
            "slot_counts_as_of_state":view["slots"][b["slot_id"]]})
    return {"attempts":attempts,"workflow_recovery_as_of_state":view["workflow_recovery"]}
