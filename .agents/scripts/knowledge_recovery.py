"""Staged recovery and historical evidence checks; no runner attestation."""
from __future__ import annotations

import copy

from check_knowledge_targets import CheckError, changed_paths_v2, strict_v6_git_boundary
from knowledge_core import (pointer, closed, context, reconcile, MUTATION, REVIEW,
                            RESOLUTION, PASS)
from knowledge_bootstrap import verify_default_policy
from workflow_definition import requires_default, TERMINAL
import knowledge_worktree as worktree


def reject(message):
    raise CheckError("core_recovery_invalid", message)


def no_start(root, state, request):
    """Accept an explicit cooperating dispatch-owner declaration, not inferred absence.

    The actual runner must independently establish that execution never started.
    This helper cannot prove that declaration or authenticate its author.
    """
    k, intent, workflow = context(root, state)
    closed(root, workflow, k)
    keys = [key for key in ("outstanding_boundary", "expected_review") if k.get(key)]
    if len(keys) != 1:
        reject("Expected exactly one outstanding boundary")
    key = keys[0]
    active = k[key]
    worktree.require_owner(root, workflow, active)
    boundary = pointer(root, workflow, active)
    if (boundary["contract"] != (MUTATION if key == "outstanding_boundary" else REVIEW)
            or boundary["workflow_id"] != workflow
            or boundary["state"] != state["current_state"]
            or boundary["role"] != state.get("active_agent")
            or boundary["intent_digest"] != k["intent"]["sha256"]):
        reject("Original boundary state or intent changed")
    diagnostic = pointer(root, workflow, request["diagnostic"])
    if (set(diagnostic) != {"contract", "workflow_id", "boundary", "dispatch_id", "outcome", "source", "reason"}
            or diagnostic["contract"] != "knowledge-core-no-start/v1"
            or diagnostic["workflow_id"] != workflow or diagnostic["boundary"] != active
            or diagnostic["dispatch_id"] != boundary["dispatch_id"]
            or diagnostic["outcome"] != "not_started"
            or diagnostic["source"] != "cooperating-dispatch-owner"
            or not isinstance(diagnostic["reason"], str) or not diagnostic["reason"].strip()):
        reject("Explicit exact no-start declaration required")
    outputs = state.get("metadata", {}).get("raw_context", {}).get("agent_outputs")
    if not isinstance(outputs, list) or any(isinstance(e, dict) and e.get("dispatch_id") == boundary["dispatch_id"] for e in outputs):
        reject("Ordinary return exists or result index is unavailable")
    strict_v6_git_boundary(root)
    if key == "outstanding_boundary":
        pointer(root, workflow, boundary["baseline"])
        if changed_paths_v2(root, boundary["baseline"]["ref"]):
            reject("Workspace differs from original no-start baseline")
    else:
        if boundary["cycle"] != state["execution"]["review_cycle"] or reconcile(root, workflow, k, intent, "review") != pointer(root, workflow, boundary["readiness"]):
            reject("Reviewer readiness changed")
    if k.get("dispatch_claim") is not None:
        reject("Claimed execution is uncertain; no-start recovery requires authenticated runner evidence")
    resolution = {"contract": RESOLUTION, "workflow_id": workflow,
                  "dispatch_id": boundary["dispatch_id"], "boundary": active,
                  "outcome": "not_started", "diagnostic": request["diagnostic"],
                  "receipt": None, "return": None, "acceptance": None}
    return {"resolution": resolution, "transition_authorized": False}


def commit_no_start(root, state, request):
    proposal = no_start(root, state, request)
    k, _, workflow = context(root, state)
    if pointer(root, workflow, request["resolution"]) != proposal["resolution"]:
        reject("No-start resolution does not match current evidence")
    updated = copy.deepcopy(k)
    updated.setdefault("boundary_history", []).append(request["resolution"])
    updated["outstanding_boundary"] = updated["expected_review"] = None
    updated["review"] = updated["completion"] = None
    closed(root, workflow, updated)
    return {"outcome": "resolved", "project_knowledge": updated, "ordinary_success": False}


def committed_owner(root, state, boundary):
    """Recover only a lease whose exact boundary is already durably resolved."""
    k, _, workflow = context(root, state)
    worktree.require_owner(root, workflow, boundary)
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim"):
        reject("Cannot release lease with outstanding boundary or claim")
    records = closed(root, workflow, k)
    if not records or records[-1][1]["boundary"] != boundary:
        reject("No matching latest committed resolution; lease retained")
    return {"outcome": "lease_recovered", "project_knowledge": copy.deepcopy(k)}


def historical(root, state):
    """Read retained core resolution graph without Git replay.

    This is a staged audit, not full terminal/runtime validation or certification.
    """
    if not requires_default(state) or state.get("current_state") not in TERMINAL:
        reject("Historical audit requires terminal v6 delivery candidate")
    verify_default_policy(root, state)
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    if "native_guard" in k or "native_adoption_ref" in k:
        reject("Native history uses separate verification")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim"):
        reject("Terminal candidate retains unresolved boundary or claim")
    records = closed(root, workflow, k, historical=True)
    current = k.get("intent")
    intents = {}
    aggregate = None
    while current is not None:
        value = pointer(root, workflow, current, historical=True)
        digest = current["sha256"]
        if digest in intents or value.get("workflow_id") != workflow:
            reject("Cyclic or foreign intent lineage")
        intents[digest] = value
        baseline = {"ref": value["baseline_ref"], "sha256": value["baseline_digest"]}
        if aggregate is not None and baseline != aggregate:
            reject("Aggregate baseline changed across intent revisions")
        aggregate = baseline
        pointer(root, workflow, baseline, historical=True)
        scope = pointer(root, workflow, {"ref": value["scope_check_ref"], "sha256": value["scope_check_digest"]}, historical=True)
        if (scope.get("workflow_id") != workflow or scope.get("policy_digest") != k["policy"]["sha256"]
                or any(scope.get(field) != value.get(field) for field in
                       ("plan_ref", "plan_digest", "planned_paths", "staging_ref", "staging_digest", "staging_schedule"))):
            reject("Historical scope and intent differ")
        if value.get("staging_ref") is not None:
            pointer(root, workflow, {"ref": value["staging_ref"], "sha256": value["staging_digest"]}, historical=True)
        prior = value.get("previous_intent_ref")
        prior_digest = value.get("previous_intent_digest")
        if (prior is None) != (prior_digest is None):
            reject("Incomplete predecessor identity")
        previous_result = value.get("previous_result_ref")
        previous_digest = value.get("previous_result_digest")
        if (previous_result is None) != (previous_digest is None):
            reject("Incomplete previous result identity")
        if previous_result is not None:
            if {"ref": previous_result, "sha256": previous_digest} not in [r["evidence"] for r in k["results"]]:
                reject("Revision references unknown result")
        current = {"ref": prior, "sha256": prior_digest} if prior is not None else None
    for boundary, resolution in records:
        if boundary["intent_digest"] not in intents:
            reject("Historical dispatch references unknown intent")
    if k.get("plan_check"):
        plan = pointer(root, workflow, k["plan_check"], historical=True)
        current_intent = intents.get((k.get("intent") or {}).get("sha256"))
        if current_intent is None or plan.get("scope_check") != {"ref": current_intent["scope_check_ref"], "sha256": current_intent["scope_check_digest"]}:
            reject("Historical current plan does not bind current intent")
    if state["current_state"] == "COMPLETED":
        review = k.get("review")
        completion = k.get("completion")
        if (not review or not completion or not records or records[-1][0]["contract"] != REVIEW
                or records[-1][1]["outcome"] != "accepted" or records[-1][1]["boundary"] != review["boundary"]
                or review["cycle"] != state["execution"]["review_cycle"]):
            reject("Completed candidate lacks current accepted reviewer")
        from check_knowledge_targets import evidence_bytes
        evidence_bytes(root, review["report_ref"], review["report_sha256"])
        receipt = pointer(root, workflow, completion, historical=True)
        if (receipt.get("phase") != "complete" or receipt.get("outcome") not in PASS
                or receipt.get("intent_digest") != k["intent"]["sha256"]
                or receipt.get("review_boundary") != review["boundary"]
                or receipt.get("review_cycle") != review["cycle"]
                or receipt.get("review_report_sha256") != review["report_sha256"]):
            reject("Historical completion differs from current accepted review")
    return {"outcome": "history_checked", "resolution_count": len(records),
            "intent_count": len(intents), "transition_authorized": False}
