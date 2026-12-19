"""Historical lease identity reader and per-workflow lifecycle integrity checks."""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from runtime_state_publication import publication_guard


from check_knowledge_targets import (
    CheckError, optional_regular_path, valid_workflow_id, digest_bytes,
    evidence_bytes, strict_json, read_optional_bytes,
)

REF = ".agents/orchestration/runtime/.knowledge-core-worktree-lease.json"
OCCUPANT = ".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json"


def retain_exact(root, ref, raw):
    existing = read_optional_bytes(root, ref)
    if existing is not None:
        if existing != raw:
            raise CheckError("evidence_conflict", "Retained evidence differs: " + ref)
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
            raise CheckError("evidence_conflict", "Retained evidence differs: " + ref)
        _sync_dir(target.parent)
    finally:
        temporary.unlink(missing_ok=True)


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


def _pending_correction(workflow, k):
    pending = None
    lineage = k.get("correction_lineage", {})
    if not isinstance(lineage, dict):
        refuse("Invalid native correction lineage")
    for dispatch, rows in lineage.items():
        if not isinstance(rows, list):
            refuse("Invalid native correction lineage")
        for index, row in enumerate(rows, 1):
            if (not isinstance(row, dict) or set(row) != {"index", "boundary", "resolution"}
                    or type(row["index"]) is not int or row["index"] != index):
                refuse("Invalid native correction row")
            if row["resolution"] is not None:
                identity(workflow, row["resolution"])
                continue
            if pending or index != len(rows):
                refuse("Native correction requires a unique unresolved tail")
            pending = (dispatch, index, row["boundary"])
    if "correction_boundary" in k or "correction_claim" in k or pending:
        if (not pending or not k.get("correction_boundary") or not k.get("correction_claim")
                or pending[2] != k["correction_boundary"]):
            refuse("Native correction requires the exact armed and claimed tail")
    return pending


def _native_claim(root, workflow, state, k, attempt_id, pending):
    from knowledge_core import CLAIM, MUTATION, REVIEW, pointer, require_claim
    from knowledge_lifecycle import inspect_lifecycle

    mutation, review = k.get("outstanding_boundary"), k.get("expected_review")
    if (mutation is None) == (review is None):
        refuse("Native publication requires exactly one original boundary")
    active = mutation if mutation is not None else review
    boundary = pointer(root, workflow, active)
    claim = require_claim(root, workflow, k, active, boundary)
    # A correction has a distinct physical attempt and inherits only its parent's approval.
    if (boundary.get("contract") != (MUTATION if mutation is not None else REVIEW)
            or boundary.get("workflow_id") != workflow or boundary.get("approval_snapshot") != state["approval"]
            or boundary["state"] != state["current_state"] or boundary["role"] != state["active_agent"]
            or (review is not None) != (boundary["role"] == "code_reviewer")
            or type(boundary.get("entry_sequence")) is not int or boundary["entry_sequence"] != len(state["history"])
            or (not pending and boundary.get("attempt_id") != attempt_id)):
        refuse("Native lifecycle claim frontier changed")
    chain = inspect_lifecycle(root, workflow, active, boundary, claim)
    if pending:
        from knowledge_return_correction import BOUNDARY
        dispatch, index, child_ref = pending
        child = pointer(root, workflow, child_ref)
        if (child.get("contract") != BOUNDARY or child.get("workflow_id") != workflow
                or child.get("parent_boundary") != active or child.get("parent_claim") != claim
                or dispatch != boundary["dispatch_id"] or child.get("parent_dispatch_id") != dispatch
                or type(child.get("index")) is not int or child["index"] != index
                or child.get("dispatch_id") != f"{dispatch}-c{index}"
                or not boundary.get("slot_id")
                or any(child.get(field) != boundary[field]
                       for field in ("role", "state", "intent_digest", "slot_id"))
                or child.get("parent_attempt_id") != boundary["attempt_id"] or child.get("attempt_id") != attempt_id
                or "correction_head" not in child or child["correction_head"] != k.get("correction_head")
                or chain["status"] != "completed" or child.get("parent_lifecycle") != chain):
            refuse("Native correction differs from completed parent or charged lineage")
        if child["correction_head"] is not None:
            pointer(root, workflow, child["correction_head"])
        active, boundary, claim = child_ref, child, k["correction_claim"]
        if pointer(root, workflow, claim) != {"contract": CLAIM, "workflow_id": workflow, "boundary": active,
                                              "dispatch_id": child["dispatch_id"], "intent_digest": child["intent_digest"]}:
            refuse("Native correction claim differs from charged child")
        chain = inspect_lifecycle(root, workflow, active, boundary, claim)
    return active, boundary, claim, chain


def _parent_record(state, attempt_id, active, claim, started, call_id):
    if claim and state["active_agent"] not in ("implementer", "code_reviewer"):
        refuse("Claimed role cannot hold a parent marker")
    entry = digest_bytes(json.dumps(state["history"][-1] if state["history"] else None,
                                    ensure_ascii=False, separators=(",", ":")).encode())
    return {"contract": "knowledge-core-parent/v1", "workflow_id": state["workflow_id"],
            "attempt_id": attempt_id, "state": state["current_state"], "role": state["active_agent"],
            "entry": entry, "claim": claim, "boundary": active, "id": started["child_id"],
            "session_sha256": started["session_sha256"], "call_id": call_id}


def publish_flex_native(root, request):
    """Serialize native authority with state CAS; never accept a destination path."""
    from contextlib import ExitStack
    from runtime_state_publication import lock_path, read_expected_state
    from workflow_definition import s_profile, requires_default
    from knowledge_core import pointer
    from knowledge_lifecycle import lifecycle_ref
    from knowledge_bootstrap import _sync_dir
    workflow = request["workflow_id"]
    valid_workflow_id(workflow)
    state_ref = f".agents/orchestration/runtime/{workflow}.json"
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    with ExitStack() as guard:
        try:
            guard.enter_context(publication_guard(root / state_ref))
        except FileExistsError as exc:
            # The guard's python -c bridge truncates stderr before recording the refusal.
            import sys
            if sys.argv[0] == "-c":
                raise SystemExit(str(exc)) from None
            raise
        if optional_regular_path(root, lock_path(root / state_ref).relative_to(root).as_posix()) is not None:
            refuse("Retained state publication lock; reconcile before native publication")
        state = strict_json(read_expected_state(root, state_ref, request["state_sha256"]), state_ref,
                            "core_worktree_lease_invalid")
        k = state["execution"]["project_knowledge"]
        if (state.get("workflow_id") != workflow or not requires_default(state)
                or not s_profile(k) or state.get("status") != "running"):
            refuse("Native publication requires pinned live S delivery")
        attempt_id = request.get("attempt_id")
        if not isinstance(attempt_id, str) or not attempt_id.strip():
            refuse("Native publication requires an exact attempt")
        value = request["value"]
        operation = request["operation"]
        if operation == "parent-terminal":
            ref = prefix + "core-parent-live.json"
            previous = read_optional_bytes(root, ref)
            if previous is None:
                return {"published": False}
            if previous != request["raw"].encode("utf-8") or strict_json(previous, ref, "core_worktree_lease_invalid") != value:
                refuse("Parent marker replaced; nothing removed")
            pending = _pending_correction(workflow, k)
            if pending:
                # The guard echoes the marker it read, so byte equality alone cannot prove its origin.
                active, _, claim, chain = _native_claim(root, workflow, state, k, attempt_id, pending)
                if not chain.get("terminal"):
                    refuse("Parent cleanup requires terminal correction lifecycle")
                admission = pointer(root, workflow, chain["admission"])
                started = pointer(root, workflow, chain["started"])
                if value != _parent_record(state, attempt_id, active, claim, started, admission["tool_call_id"]):
                    refuse("Parent cleanup differs from correction invocation")
            elif value.get("claim"):
                from knowledge_lifecycle import inspect_lifecycle
                boundary = pointer(root, workflow, value["boundary"])
                if value.get("attempt_id") != attempt_id or boundary.get("attempt_id") != attempt_id:
                    refuse("Parent cleanup differs from the original attempt")
                chain = inspect_lifecycle(root, workflow, value["boundary"], boundary, value["claim"])
            elif (value.get("role") != "planner" or state["active_agent"] != "planner"
                  or value.get("state") != state["current_state"] or k.get("dispatch_claim")
                  or k.get("outstanding_boundary") or k.get("expected_review")):
                refuse("Support parent cleanup differs from idle planner frontier")
            if value.get("claim") and chain["status"] not in ("completed", "failed", "aborted"):
                refuse("Parent cleanup requires terminal lifecycle")
            if read_optional_bytes(root, ref) != previous:
                refuse("Parent marker replaced; nothing removed")
            (root / ref).unlink()
            _sync_dir((root / ref).parent)
            return {"published": True}
        pending = _pending_correction(workflow, k)
        if operation == "lifecycle":
            active, boundary, claim, chain = _native_claim(root, workflow, state, k, attempt_id, pending)
            phase = request["phase"]
            ref = lifecycle_ref(workflow, active, phase)
            if phase in ("admitted", "vetoed"):
                expected = {"contract": "knowledge-core-native-" + ("admission" if phase == "admitted" else "veto") + "/v1",
                            "workflow_id": workflow, "boundary": active, "claim": claim,
                            "dispatch_id": boundary["dispatch_id"], "role": boundary["role"],
                            "state": boundary["state"], "attempt_id": attempt_id,
                            "tool_call_id": value.get("tool_call_id"), "index": 0}
                if phase == "vetoed":
                    if (chain["status"] not in ("unknown", "vetoed")
                            or not isinstance(value.get("reason"), str) or not value["reason"].strip()):
                        refuse("Native veto requires a reason and no admission")
                    expected["reason"] = value["reason"]
                elif chain["status"] == "vetoed":
                    refuse("Native admission contradicts retained veto")
                if (value != expected or type(value.get("index")) is not int
                        or not isinstance(value.get("tool_call_id"), str) or not value["tool_call_id"].strip()):
                    refuse("Native admission identity differs")
            else:
                admission = chain.get("admission")
                if not admission or value.get("admission") != admission:
                    refuse("Native lifecycle lacks exact admission")
                if phase == "started":
                    if chain["status"] not in ("admitted", "started"):
                        refuse("Native start contradicts retained terminal or veto")
                    expected = {"contract": "knowledge-core-native-start/v1", "admission": admission,
                                "child_id": value.get("child_id"), "session_sha256": value.get("session_sha256")}
                elif phase == "terminal":
                    if not chain.get("started"):
                        refuse("Native terminal requires exact start")
                    start = pointer(root, workflow, chain["started"])
                    expected = {"contract": "knowledge-core-native-terminal/v1", "admission": admission,
                                "started": chain["started"],
                                "child_id": start["child_id"], "session_sha256": start["session_sha256"],
                                "status": value.get("status")}
                    if value.get("status") not in ("completed", "failed", "aborted"):
                        refuse("Invalid native terminal status")
                else:
                    refuse("Unknown native lifecycle phase")
                if (value != expected or not isinstance(value.get("child_id"), str) or not value["child_id"].strip()
                        or not isinstance(value.get("session_sha256"), str)
                        or len(value["session_sha256"]) != 64
                        or any(c not in "0123456789abcdef" for c in value["session_sha256"])):
                    refuse("Native lifecycle identity differs")
        elif operation == "parent":
            ref = prefix + "core-parent-live.json"
            if pending or k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim"):
                active, _, claim, chain = _native_claim(root, workflow, state, k, attempt_id, pending)
                if chain["status"] != "started":
                    refuse("Parent creation requires started lifecycle")
                started = pointer(root, workflow, chain["started"])
                call_id = pointer(root, workflow, chain["admission"])["tool_call_id"]
            else:
                active = claim = None
                if (state["active_agent"] != "planner"
                        or state["current_state"] not in ("PLANNING", "QUICK_PLANNING", "QUICK_FIX_PLANNING", "FIX_PLANNING")):
                    refuse("Unclaimed parent requires sanctioned planner context")
                started = {"child_id": value.get("id"), "session_sha256": value.get("session_sha256")}
                call_id = value.get("call_id")
            expected = _parent_record(state, attempt_id, active, claim, started, call_id)
            if (value != expected
                    or not isinstance(value["id"], str) or not value["id"]
                    or not isinstance(value["session_sha256"], str) or len(value["session_sha256"]) != 64
                    or any(c not in "0123456789abcdef" for c in value["session_sha256"])):
                refuse("Parent marker differs from native start")
        elif operation in ("writer", "writer-terminal"):
            if pending:
                refuse("Correction children cannot delegate writers")
            if operation == "writer":
                parent_ref = prefix + "core-parent-live.json"
                parent = strict_json(evidence_bytes(root, parent_ref), parent_ref, "core_worktree_lease_invalid")
                active = k.get("outstanding_boundary")
                if not active or parent.get("boundary") != active or parent.get("claim") != k.get("dispatch_claim"):
                    refuse("Delegation requires active parent claim")
                b = pointer(root, workflow, active)
                if (set(value) != {"contract", "workflow_id", "parent_id", "child_id", "parent_tool_call_id", "claim", "allowed_paths"}
                        or parent.get("attempt_id") != attempt_id or b.get("attempt_id") != attempt_id
                        or parent.get("role") != "implementer"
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
                            or parent.get("id") != reservation["parent_id"] or parent.get("attempt_id") != attempt_id):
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
