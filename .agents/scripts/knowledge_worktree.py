"""Historical lease identity reader and per-workflow lifecycle integrity checks."""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from runtime_state_publication import publication_guard


from check_knowledge_targets import (
    CheckError, optional_regular_path, valid_workflow_id, git, digest_bytes,
    evidence_bytes, strict_json, read_optional_bytes,
)

REF = ".agents/orchestration/runtime/.knowledge-core-worktree-lease.json"
OCCUPANT = ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json"


def canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")) + "\n").encode()


def current_identity(root):
    def resolved(*args):
        return str(Path(os.fsdecode(git(root, "rev-parse", *args).stdout.strip())).resolve())
    value = {"worktree": resolved("--show-toplevel"),
             "git_dir": resolved("--absolute-git-dir"),
             "common_dir": str((root / os.fsdecode(git(root, "rev-parse", "--git-common-dir").stdout.strip())).resolve())}
    if value["git_dir"] == value["common_dir"]:
        raise CheckError("linked_worktree_required", "linked_worktree_required: harness enrollment requires a separate linked worktree")
    return value


def identity_pointer(root, workflow):
    raw = canonical(current_identity(root))
    return {"ref": f".agents/orchestration/runtime/{workflow}-evidence/core-worktree-identity.json",
            "sha256": digest_bytes(raw)}


def occupant_bytes(workflow, pointer):
    return canonical({"workflow_id": workflow, "identity": pointer})


def retain_exact(root, ref, raw):
    existing = read_optional_bytes(root, ref)
    if existing is not None:
        if existing != raw:
            raise CheckError("worktree_identity_mismatch", "Retained identity or occupant differs; use a separate linked worktree")
        return
    from knowledge_bootstrap import _temporary, _sync_dir
    target = root / ref
    temporary = _temporary(target.parent, raw)
    try:
        try:
            os.link(temporary, target)
        except FileExistsError:
            pass
        if evidence_bytes(root, ref) != raw:
            raise CheckError("worktree_identity_mismatch", "Retained identity or occupant differs; use a separate linked worktree")
        _sync_dir(target.parent)
    finally:
        temporary.unlink(missing_ok=True)


def enroll(root, workflow, pointer):
    # All cooperating occupant writers share this persistent, worktree-local
    # OS guard. Workflow state locks remain per-workflow and are acquired first.
    with publication_guard(root / OCCUPANT):
        _enroll_locked(root, workflow, pointer)


def require_no_retained_cancellation(root, workflow):
    """A released cancelled workflow does not authorize a same-worktree successor.

    Existing immutable history is the quarantine evidence. No state rewriting,
    evidence pruning, new authority, or implicit rebaseline is permitted.
    """
    from knowledge_core import pointer as read_pointer
    runtime = root / ".agents/orchestration/runtime"
    for path in runtime.glob("*.json"):
        if path.name.startswith(".") or path.name == workflow + ".json":
            continue
        ref = path.relative_to(root).as_posix()
        other = strict_json(evidence_bytes(root, ref), ref, "worktree_identity_mismatch")
        if not isinstance(other, dict) or other.get("current_state") != "CANCELLED":
            continue
        original = other.get("workflow_id")
        if not isinstance(original, str) or path.name != original + ".json":
            continue
        # valid_workflow_id validates by raising; success returns None.
        valid_workflow_id(original)
        history = other.get("execution", {}).get("project_knowledge", {}).get("boundary_history", [])
        if not isinstance(history, list):
            raise CheckError("worktree_retained_cancellation", "Uncertain cancelled boundary history; use a separate linked worktree")
        for resolution_ref in history:
            resolution = read_pointer(root, original, resolution_ref, historical=True)
            if not isinstance(resolution, dict):
                raise CheckError("worktree_retained_cancellation", "Uncertain cancelled resolution; use a separate linked worktree")
            if resolution.get("retained_disposition") is not None:
                raise CheckError("worktree_retained_cancellation",
                    "Worktree quarantined by retained cancellation of " + original +
                    "; use a separate linked worktree, do not adopt the retained delta as a new baseline")


def _enroll_locked(root, workflow, pointer):
    current = current_identity(root)
    expected = identity_pointer(root, workflow)
    if pointer != expected:
        raise CheckError("worktree_identity_mismatch", "Git identity changed during bootstrap")
    require_no_retained_cancellation(root, workflow)
    runtime = root / ".agents/orchestration/runtime"
    from workflow_definition import TERMINAL
    for path in runtime.glob("*.json"):
        if path.name.startswith(".") or path.name == workflow + ".json":
            continue
        ref = path.relative_to(root).as_posix()
        other = strict_json(evidence_bytes(root, ref), ref, "worktree_identity_mismatch")
        if isinstance(other, dict) and other.get("workflow_id") and other.get("current_state") not in TERMINAL:
            raise CheckError("worktree_occupied", "Worktree contains live workflow " + other["workflow_id"] + "; resume it or use a separate linked worktree")
    occupant = read_optional_bytes(root, OCCUPANT)
    expected_occupant = occupant_bytes(workflow, pointer)
    if occupant is not None and occupant != expected_occupant:
        owner = strict_json(occupant, OCCUPANT, "worktree_identity_mismatch")
        raise CheckError("worktree_occupied", "Worktree occupied by " + str(owner.get("workflow_id")) + "; resume it or use a separate linked worktree")
    # Fresh bootstrap has not yet created the workflow evidence directory.
    optional_regular_path(root, pointer["ref"])
    (root / pointer["ref"]).parent.mkdir(exist_ok=True)
    retain_exact(root, pointer["ref"], canonical(current))
    retain_exact(root, OCCUPANT, expected_occupant)


def same_directory(left, right):
    """Mirror knowledge-core-task-guard.mjs sameDirectory; Python and JS must agree.

    Both absolute strings, both directories, nonzero file ID, equal ID and device.
    A zero ID carries no identity, so it never proves two directories are the same.
    """
    if not all(isinstance(path, str) and Path(path).is_absolute() for path in (left, right)):
        return False
    if left == right:
        return True
    if os.name != "nt":
        return False
    try:
        first, second = os.stat(left), os.stat(right)
    except OSError:
        return False
    return (stat.S_ISDIR(first.st_mode) and stat.S_ISDIR(second.st_mode)
            and first.st_ino != 0 and first.st_ino == second.st_ino and first.st_dev == second.st_dev)


def verified_identity(root, state):
    """Use the immutable pin; tolerate only equivalent derived directory spelling."""
    workflow = state["workflow_id"]
    pointer = state["execution"]["project_knowledge"].get("worktree_identity")
    expected_ref = f".agents/orchestration/runtime/{workflow}-evidence/core-worktree-identity.json"
    if not isinstance(pointer, dict) or set(pointer) != {"ref", "sha256"} or pointer["ref"] != expected_ref:
        raise CheckError("worktree_identity_mismatch", "Missing canonical pinned linked worktree identity")
    raw = evidence_bytes(root, pointer["ref"], pointer["sha256"])
    pinned = strict_json(raw, pointer["ref"], "worktree_identity_mismatch")
    actual = current_identity(root)
    if (not isinstance(pinned, dict) or set(pinned) != set(actual)
            or any(not same_directory(pinned[key], actual[key]) for key in actual)):
        raise CheckError("worktree_identity_mismatch", "Pinned linked worktree identity changed; retain bytes and use partial or quarantine-successor recovery")
    return pointer


def verify_identity(root, state):
    from workflow_definition import harness_profile
    k = state["execution"]["project_knowledge"]
    if not harness_profile(k):
        return
    pointer = verified_identity(root, state)
    if read_optional_bytes(root, OCCUPANT) != occupant_bytes(state["workflow_id"], pointer):
        raise CheckError("worktree_identity_mismatch", "Worktree occupant changed; retain bytes and use partial or quarantine-successor recovery")


def occupant_pointer(root):
    raw = read_optional_bytes(root, OCCUPANT)
    return None if raw is None else {"ref": OCCUPANT, "sha256": digest_bytes(raw)}


def expected_occupant(root, state):
    """Derive authority from the pinned workflow, never from the current occupant."""
    workflow = state["workflow_id"]
    identity = verified_identity(root, state)
    return {"ref": OCCUPANT, "sha256": digest_bytes(occupant_bytes(workflow, identity))}


def owned_occupant(root, state):
    expected = expected_occupant(root, state)
    current = occupant_pointer(root)
    if current is not None and current != expected:
        raise CheckError("occupant_replaced", "Worktree occupant replaced; nothing deleted")
    return current


def remove_occupant(root, pointer):
    with publication_guard(root / OCCUPANT):
        current = occupant_pointer(root)
        if current is None:
            return False
        if current != pointer:
            raise CheckError("occupant_replaced", "Worktree occupant replaced; nothing deleted")
        (root / OCCUPANT).unlink()
        from knowledge_bootstrap import _sync_dir
        _sync_dir((root / OCCUPANT).parent)
        return True


def recover_occupant(root, state, request):
    from workflow_definition import TERMINAL, harness_profile
    from knowledge_lifecycle import current_binding
    from knowledge_core import pointer as read_pointer
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    if not harness_profile(k) or state["current_state"] not in TERMINAL or current_binding(root, workflow) is not None:
        raise CheckError("occupant_recovery_invalid", "Resume the occupant workflow or use a separate linked worktree; terminal state without binding required")
    statuses = {"COMPLETED": "completed", "DEFERRED": "deferred", "CANCELLED": "cancelled"}
    if state.get("status") != statuses[state["current_state"]] or any(k.get(field) for field in (
            "outstanding_boundary", "expected_review", "dispatch_claim", "plan_control_window",
            "correction_boundary", "correction_claim", "partial_recovery")):
        raise CheckError("occupant_recovery_invalid", "Consistent terminal state without outstanding work required")
    require_parent_idle(root, workflow)
    # The direct CLI is a release authority too. A terminal label alone
    # cannot substitute for the audit performed by native/binding release.
    from knowledge_recovery import historical
    historical(root, state)
    if optional_regular_path(root, f".agents/orchestration/runtime/{workflow}-bootstrap.lock") is not None:
        raise CheckError("occupant_recovery_invalid", "Retained bootstrap lock; recover it before occupant release")
    identity = k.get("worktree_identity")
    expected = expected_occupant(root, state)
    owned_occupant(root, state)
    diagnostic = {"contract": "knowledge-core-occupant-recovery/v1", "workflow_id": workflow,
                  "occupant": expected, "state_sha256": digest_bytes(evidence_bytes(root, f".agents/orchestration/runtime/{workflow}.json")),
                  "identity": identity}
    if "diagnostic" in request and read_pointer(root, workflow, request["diagnostic"]) != diagnostic:
        raise CheckError("occupant_recovery_invalid", "Occupant diagnostic differs")
    return {"diagnostic": diagnostic, "transition_authorized": False}


def refuse(message):
    raise CheckError("core_worktree_lease_invalid", message)


def identity(workflow, boundary):
    valid_workflow_id(workflow)
    if (not isinstance(boundary, dict) or set(boundary) != {"ref", "sha256"}
            or not isinstance(boundary["ref"], str)
            or not boundary["ref"].startswith(f".agents/orchestration/runtime/{workflow}-evidence/")
            or not isinstance(boundary["sha256"], str)
            or len(boundary["sha256"]) != 64
            or any(c not in "0123456789abcdef" for c in boundary["sha256"])):
        refuse("Expected exact immutable boundary identity")
    return {"contract": "knowledge-core-worktree-lease/v1", "workflow_id": workflow,
            "boundary": boundary}


def publish_flex_native(root, request):
    """Serialize native authority with state CAS; never accept a destination path."""
    from runtime_state_publication import lock_path, read_expected_state
    from workflow_definition import flex_profile, requires_default
    from knowledge_core import pointer
    from knowledge_lifecycle import current_binding, lifecycle_ref
    from knowledge_bootstrap import _sync_dir
    workflow = request["workflow_id"]
    valid_workflow_id(workflow)
    state_ref = f".agents/orchestration/runtime/{workflow}.json"
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    with publication_guard(root / state_ref):
        if optional_regular_path(root, lock_path(root / state_ref).relative_to(root).as_posix()) is not None:
            refuse("Retained state publication lock; reconcile before native publication")
        state = strict_json(read_expected_state(root, state_ref, request["state_sha256"]), state_ref,
                            "core_worktree_lease_invalid")
        k = state["execution"]["project_knowledge"]
        if not requires_default(state) or not flex_profile(k) or state.get("status") != "running":
            refuse("Native publication requires pinned live F delivery")
        binding = current_binding(root, workflow)
        if not binding or binding["session_sha256"] != request["owner"]:
            refuse("Native publication differs from bound owner")
        value = request["value"]
        operation = request["operation"]
        if operation == "lifecycle":
            active, claim = k.get("outstanding_boundary") or k.get("expected_review"), k.get("dispatch_claim")
            if not active or not claim:
                refuse("Native lifecycle requires active claim")
            boundary = pointer(root, workflow, active)
            actual_claim = pointer(root, workflow, claim)
            if (actual_claim.get("boundary") != active or boundary.get("native_owner") != request["owner"]
                    or boundary["state"] != state["current_state"] or boundary["role"] != state["active_agent"]
                    or boundary.get("entry_sequence") != len(state["history"])
                    or (k.get("recovery_authority") and boundary.get("owner_epoch") != len(k.get("owner_transfers", [])))):
                refuse("Native lifecycle claim frontier changed")
            phase = request["phase"]
            ref = lifecycle_ref(workflow, active, phase)
            if phase in ("admitted", "vetoed"):
                expected = {"contract": "knowledge-core-native-" + ("admission" if phase == "admitted" else "veto") + "/v1",
                            "workflow_id": workflow, "boundary": active, "claim": claim,
                            "dispatch_id": boundary["dispatch_id"], "role": boundary["role"],
                            "state": boundary["state"], "owner": request["owner"],
                            "tool_call_id": value.get("tool_call_id"), "index": 0}
                if phase == "vetoed":
                    expected["reason"] = value.get("reason")
                if value != expected or not isinstance(value.get("tool_call_id"), str) or not value["tool_call_id"]:
                    refuse("Native admission identity differs")
            else:
                admission_ref = lifecycle_ref(workflow, active, "admitted")
                admission_raw = evidence_bytes(root, admission_ref)
                admission = {"ref": admission_ref, "sha256": digest_bytes(admission_raw)}
                if value.get("admission") != admission:
                    refuse("Native lifecycle lacks exact admission")
                if phase == "started":
                    if read_optional_bytes(root, lifecycle_ref(workflow, active, "terminal")) is not None or read_optional_bytes(root, lifecycle_ref(workflow, active, "vetoed")) is not None:
                        refuse("Native start contradicts retained terminal or veto")
                    expected = {"contract": "knowledge-core-native-start/v1", "admission": admission,
                                "child_id": value.get("child_id"), "session_sha256": value.get("session_sha256")}
                elif phase == "terminal":
                    start_ref = lifecycle_ref(workflow, active, "started")
                    raw = evidence_bytes(root, start_ref)
                    start = strict_json(raw, start_ref, "core_worktree_lease_invalid")
                    expected = {"contract": "knowledge-core-native-terminal/v1", "admission": admission,
                                "started": {"ref": start_ref, "sha256": digest_bytes(raw)},
                                "child_id": start["child_id"], "session_sha256": start["session_sha256"],
                                "status": value.get("status")}
                    if value.get("status") not in ("completed", "failed", "aborted"):
                        refuse("Invalid native terminal status")
                else:
                    refuse("Unknown native lifecycle phase")
                if (value != expected or not isinstance(value.get("child_id"), str) or not value["child_id"]
                        or not isinstance(value.get("session_sha256"), str)
                        or len(value["session_sha256"]) != 64
                        or any(c not in "0123456789abcdef" for c in value["session_sha256"])):
                    refuse("Native lifecycle identity differs")
        elif operation in ("parent", "parent-terminal"):
            ref = prefix + "core-parent-live.json"
            if operation == "parent-terminal":
                previous = read_optional_bytes(root, ref)
                if previous is None:
                    return {"published": False}
                if previous != request["raw"].encode("utf-8") or strict_json(previous, ref, "core_worktree_lease_invalid") != value:
                    refuse("Parent marker replaced; nothing removed")
                from knowledge_lifecycle import inspect_lifecycle
                if value.get("claim"):
                    b = pointer(root, workflow, value["boundary"])
                    chain = inspect_lifecycle(root, workflow, value["boundary"], b, value["claim"], owner=request["owner"])
                    if chain["status"] not in ("completed", "failed", "aborted"):
                        refuse("Parent cleanup requires terminal lifecycle")
                elif (value.get("role") != "planner" or state["active_agent"] != "planner"
                      or value.get("state") != state["current_state"] or k.get("dispatch_claim")
                      or k.get("outstanding_boundary") or k.get("expected_review")):
                    refuse("Support parent cleanup differs from idle planner frontier")
                (root / ref).unlink()
                _sync_dir((root / ref).parent)
                return {"published": True}
            from knowledge_lifecycle import inspect_lifecycle
            active = k.get("outstanding_boundary") or k.get("expected_review")
            claim = k.get("dispatch_claim")
            if value.get("boundary") != active or value.get("claim") != claim:
                refuse("Parent creation requires exact active claim")
            if active:
                b = pointer(root, workflow, active)
                chain = inspect_lifecycle(root, workflow, active, b, claim, owner=request["owner"])
                started = pointer(root, workflow, chain["started"]) if chain.get("status") == "started" else None
            else:
                if (claim or state["active_agent"] != "planner"
                        or state["current_state"] not in ("PLANNING", "QUICK_PLANNING", "QUICK_FIX_PLANNING", "FIX_PLANNING")):
                    refuse("Unclaimed parent requires sanctioned planner context")
                started = {"child_id": value.get("id"), "session_sha256": value.get("session_sha256")}
            entry = digest_bytes(json.dumps(state["history"][-1] if state["history"] else None,
                                           ensure_ascii=False, separators=(",", ":")).encode())
            expected = {"contract": "knowledge-core-parent/v1", "workflow_id": workflow,
                        "owner": request["owner"], "state": state["current_state"], "role": state["active_agent"],
                        "entry": entry, "claim": claim, "boundary": active, "id": value.get("id"),
                        "session_sha256": value.get("session_sha256"), "call_id": value.get("call_id")}
            if (value != expected or not started or started["child_id"] != value["id"]
                    or started["session_sha256"] != value["session_sha256"]
                    or not isinstance(value["id"], str) or not value["id"]
                    or not isinstance(value["session_sha256"], str) or len(value["session_sha256"]) != 64
                    or any(c not in "0123456789abcdef" for c in value["session_sha256"])):
                refuse("Parent marker differs from native start")
        elif operation in ("writer", "writer-terminal"):
            if operation == "writer":
                parent_ref = prefix + "core-parent-live.json"
                parent = strict_json(evidence_bytes(root, parent_ref), parent_ref, "core_worktree_lease_invalid")
                active = k.get("outstanding_boundary")
                if not active or parent.get("boundary") != active or parent.get("claim") != k.get("dispatch_claim"):
                    refuse("Delegation requires active parent claim")
                b = pointer(root, workflow, active)
                if (set(value) != {"contract", "workflow_id", "parent_id", "child_id", "parent_tool_call_id", "claim", "allowed_paths"}
                        or parent.get("owner") != request["owner"] or parent.get("role") != "implementer"
                        or parent.get("state") != state["current_state"] or b.get("entry_sequence") != len(state["history"])
                        or value.get("parent_id") != parent["id"] or value.get("claim") != parent["claim"]
                        or value.get("contract") != "knowledge-core-delegated-writer/v1"
                        or value.get("workflow_id") != workflow
                        or not isinstance(value.get("child_id"), str) or not value["child_id"].startswith(parent["id"] + ".")
                        or not isinstance(value.get("parent_tool_call_id"), str) or not value["parent_tool_call_id"]
                        or not isinstance(value.get("allowed_paths"), list) or not value["allowed_paths"]
                        or not set(value["allowed_paths"]) <= set(b["allowed_paths"])):
                    refuse("Delegated writer differs from parent scope")
                ref = prefix + "core-writer-" + digest_bytes(value["child_id"].encode()) + ".json"
            else:
                reservation = value["reservation"]
                ref_marker = prefix + "core-writer-" + digest_bytes(reservation["child_id"].encode()) + ".json"
                raw = evidence_bytes(root, ref_marker)
                marker = {"ref": ref_marker, "sha256": digest_bytes(raw)}
                expected = {"contract": "knowledge-core-writer-terminal/v1", "workflow_id": workflow,
                            "marker": marker, "reservation": strict_json(raw, ref_marker, "core_worktree_lease_invalid"),
                            "status": value.get("status")}
                if value != expected or value["status"] not in ("completed", "failed", "aborted"):
                    refuse("Writer terminal differs from exact reservation")
                ref = prefix + "core-writer-terminal-" + marker["sha256"] + ".json"
                retained = read_optional_bytes(root, ref)
                if retained is None:
                    active = k.get("outstanding_boundary")
                    parent_ref = prefix + "core-parent-live.json"
                    parent = strict_json(evidence_bytes(root,parent_ref),parent_ref,"core_worktree_lease_invalid")
                    if (not active or k.get("dispatch_claim") != reservation["claim"]
                            or parent.get("claim") != reservation["claim"] or parent.get("boundary") != active
                            or parent.get("id") != reservation["parent_id"] or parent.get("owner") != request["owner"]):
                        refuse("Writer terminal no longer belongs to the active parent")
        else:
            refuse("Unknown native publication operation")
        from check_knowledge_targets import ignored_runtime_ref
        ignored_runtime_ref(root, workflow, ref)
        # Keep JS's original immutable encoding, including key order.
        raw = request["raw"].encode("utf-8")
        if strict_json(raw, ref, "core_worktree_lease_invalid") != value:
            refuse("Native bytes differ from validated record")
        retain_exact(root, ref, raw)
        return {"published": True, "pointer": {"ref": ref, "sha256": digest_bytes(raw)}}


def require_parent_idle(root, workflow):
    valid_workflow_id(workflow)
    for name in ("core-parent-live.json","core-delegated-writer-live.json"):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/{name}"
        if optional_regular_path(root, ref) is not None:
            refuse("Actual core parent/delegated writer lifecycle still live or unresolved")
