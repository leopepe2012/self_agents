"""B04 staged orchestration integration, not workflow transition authority."""
from __future__ import annotations

import argparse
import copy
import os
from pathlib import Path

from check_knowledge_targets import (
    CheckError, bind_intent, capture_v2_baseline, digest_bytes, evidence_bytes, ignored_runtime_ref,
    load_intent, make_scope_check, prospective_preview, read_scope_check,
    strict_json, strict_v6_git_boundary,
)
from knowledge_bootstrap import canonical_bytes, verify_default_policy, _temporary, _sync_dir
from knowledge_core import arm, commit_resolution, context, latest, pointer, closed, approved_scope, claim_dispatch, complete
from workflow_definition import requires_default, TERMINAL
import knowledge_worktree as worktree
from knowledge_recovery import commit_no_start, committed_owner

PLAN_STATES = {"PLANNING", "QUICK_PLANNING", "QUICK_FIX_PLANNING", "FIX_PLANNING",
               "PLAN_REVIEW", "REMEDIATION_APPROVAL"}


def reject(message):
    raise CheckError("activation_integration_invalid", message)


def candidate(root, state):
    if not requires_default(state) or state.get("current_state") in TERMINAL:
        reject("Expected live staged v6 delivery workflow")
    verify_default_policy(root, state)
    k = state["execution"]["project_knowledge"]
    if "native_guard" in k or "native_adoption_ref" in k:
        reject("Native activation is separate")
    return k, state["workflow_id"]


def plan_check(root, state, request):
    """Combine exact scope evidence with actual semantic preview before approval."""
    k, workflow = candidate(root, state)
    if state["current_state"] not in PLAN_STATES:
        reject("Plan check requires planning or approval state")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim"):
        reject("Resolve outstanding boundary before planning")
    scope_pointer = request["scope_check"]
    pointer(root, workflow, scope_pointer)
    checked = read_scope_check(root, workflow, scope_pointer["ref"], scope_pointer["sha256"])
    actual = make_scope_check(root, workflow, checked["plan_ref"], k["policy"]["sha256"],
                              checked["planned_paths"], state["artifacts"], list(checked["controls"]),
                              checked["staging_ref"])
    if actual != checked:
        reject("Scope check differs from current plan, policy, controls or schedule")
    opt_in = request.get("propose_opt_in_bootstrap", False)
    if type(opt_in) is not bool:
        reject("Expected boolean opt-in proposal")
    previous = k.get("intent")
    output = {"outcome": "passed", "findings": [], "transition_authorized": False}
    common = dict(implementation_plan=checked["plan_ref"], planned_path=checked["planned_paths"],
                  policy_snapshot=k["policy"]["ref"], propose_opt_in_bootstrap=opt_in)
    superseded = request.get("supersede_rationale", [])
    if not isinstance(superseded, list) or (superseded and not previous):
        reject("Supersession requires a prior intent")
    if previous:
        old = load_intent(root, previous["ref"], previous["sha256"], workflow)
        last, _ = latest(root, workflow, k)
        bind_intent(root, argparse.Namespace(**common, workflow_id=workflow,
                    approved_plan_sha256=checked["plan_digest"], approval_ref="candidate-only",
                    baseline=old["baseline_ref"], baseline_sha256=old["baseline_digest"],
                    policy_snapshot_sha256=k["policy"]["sha256"],
                    previous_intent=previous["ref"], previous_intent_sha256=previous["sha256"],
                    previous_result=(last or {}).get("ref"), previous_result_sha256=(last or {}).get("sha256"),
                    staging_ref=checked["staging_ref"], control_path=list(checked["controls"]),
                    scope_check=scope_pointer["ref"], scope_check_sha256=scope_pointer["sha256"],
                    supersede_rationale=superseded), output)
        output.pop("knowledge_intent", None)
    else:
        prospective_preview(root, argparse.Namespace(**common), output)
    if output["findings"]:
        return output
    output.update(contract="knowledge-plan-check/v2", workflow_id=workflow,
                  policy_digest=k["policy"]["sha256"], scope_check=scope_pointer,
                  plan_ref=checked["plan_ref"], plan_digest=checked["plan_digest"],
                  planned_paths=checked["planned_paths"], previous_intent_digest=(previous or {}).get("sha256"),
                  opt_in_proposal=opt_in, superseded_rationales=sorted(set(superseded)))
    return output


def bind_checked(root, state, request):
    """Produce intent only from checked plan and recorded ordinary approval."""
    k, workflow = candidate(root, state)
    if state["current_state"] not in PLAN_STATES:
        reject("Binding requires planning/approval state")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim"):
        reject("Unresolved boundary blocks intent binding")
    plan_ptr = request["plan_check"]
    plan = pointer(root, workflow, plan_ptr)
    if plan != plan_check(root, state, {"scope_check": plan["scope_check"],
                "propose_opt_in_bootstrap": plan["opt_in_proposal"],
                "supersede_rationale": plan["superseded_rationales"]}):
        reject("Semantic plan receipt is stale or inconsistent")
    if plan["findings"] or plan["outcome"] not in {"passed", "not_enabled", "enabled_no_capture_required"}:
        reject("Semantic plan has not passed")
    approval = state["approval"]
    approval_ref = approval.get("knowledge_approval_ref")
    if not isinstance(approval_ref, str) or not approval_ref.strip() or approval_ref == "candidate-only":
        reject("Recorded ordinary approval identity required")
    if approval.get("status") not in ("approved", "granted"):
        reject("Ordinary plan approval is not granted")
    approved = approved_scope(state)
    if approved != set(plan["planned_paths"]):
        reject("Approval scope differs from checked plan")
    checked = read_scope_check(root, workflow, plan["scope_check"]["ref"], plan["scope_check"]["sha256"])
    baseline = request["baseline"]
    baseline_value = pointer(root, workflow, baseline)
    previous = k.get("intent")
    if previous:
        old = load_intent(root, previous["ref"], previous["sha256"], workflow)
        if baseline != {"ref": old["baseline_ref"], "sha256": old["baseline_digest"]}:
            reject("Revision must preserve original aggregate baseline")
    last, _ = latest(root, workflow, k) if previous else (None, None)
    strict_v6_git_boundary(root)
    if not previous and baseline_value != capture_v2_baseline(root):
        reject("Initial aggregate baseline differs from current capture")
    if previous:
        closed(root, workflow, k)
    output = {"outcome": "passed", "findings": [], "transition_authorized": False}
    bind_intent(root, argparse.Namespace(workflow_id=workflow, implementation_plan=plan["plan_ref"],
                approved_plan_sha256=plan["plan_digest"], planned_path=plan["planned_paths"],
                approval_ref=approval_ref, baseline=baseline["ref"], baseline_sha256=baseline["sha256"],
                policy_snapshot=k["policy"]["ref"], policy_snapshot_sha256=k["policy"]["sha256"],
                propose_opt_in_bootstrap=plan["opt_in_proposal"], staging_ref=checked["staging_ref"],
                control_path=list(checked["controls"]), scope_check=plan["scope_check"]["ref"],
                scope_check_sha256=plan["scope_check"]["sha256"],
                previous_intent=(previous or {}).get("ref"), previous_intent_sha256=(previous or {}).get("sha256"),
                previous_result=(last or {}).get("ref"), previous_result_sha256=(last or {}).get("sha256"),
                supersede_rationale=plan["superseded_rationales"]), output)
    return output


def bind_fragment(root, state, request):
    output = bind_checked(root, state, request)
    if output["findings"] or "knowledge_intent" not in output:
        reject("Intent binding failed")
    k, workflow = candidate(root, state)
    if pointer(root, workflow, request["intent"]) != output["knowledge_intent"]:
        reject("Pinned intent differs from checked binding")
    updated = copy.deepcopy(k)
    updated.update(plan_check=request["plan_check"], intent=request["intent"], review=None, completion=None)
    candidate_state = copy.deepcopy(state)
    candidate_state["execution"]["project_knowledge"] = updated
    context(root, candidate_state)
    return {"outcome": "bound", "project_knowledge": updated}


def completion_fragment(root, state, request):
    result = complete(root, state)
    k, _, workflow = context(root, state)
    if pointer(root, workflow, request["completion"]) != result:
        reject("Completion evidence differs from current review reconciliation")
    updated = copy.deepcopy(k)
    updated["completion"] = request["completion"]
    # Ordinary transition must still pass its independent guards.
    return {"outcome": "completion_pinned", "project_knowledge": updated}


def publish_update(root, state_ref, expected_sha, operation, request):
    """CAS state publication for cooperating staged core callers.

    State lock protects CAS; persistent worktree lease covers cooperating armed
    mutation/review lifetimes. A crash or failed resolution retains the lease.
    Neither lock intercepts independent runners or direct filesystem writes.
    """
    raw = evidence_bytes(root, state_ref, expected_sha)
    state = strict_json(raw, state_ref, "activation_integration_invalid")
    _, workflow = candidate(root, state)
    if state_ref != f".agents/orchestration/runtime/{workflow}.json":
        reject("Expected canonical state reference")
    ignored_runtime_ref(root, workflow, state_ref)
    target = root / state_ref
    lock = target.parent / (workflow + "-core-update.lock")
    with lock.open("xb"):
        pass
    try:
        evidence_bytes(root, state_ref, expected_sha)
        operations = {
            "bind": bind_fragment,
            "claim": claim_dispatch,
            "complete": completion_fragment,
            "arm": arm,
            "commit": commit_resolution,
            "review-arm": lambda r, s, q: arm(r, s, q, review=True),
            "review-commit": lambda r, s, q: commit_resolution(r, s, q, review=True),
            "no-start": commit_no_start,
            "recover-lease": lambda r, s, q: committed_owner(r, s, q["boundary"]),
        }
        if operation not in operations:
            reject("Unsupported state publication operation")
        k = state["execution"]["project_knowledge"]
        arming = operation in ("arm", "review-arm")
        resolving = operation in ("commit", "review-commit", "no-start", "recover-lease")
        key = "expected_review" if operation.startswith("review-") else "outstanding_boundary"
        boundary = request.get("boundary") if arming or operation == "recover-lease" else k.get(key) if resolving else None
        if operation == "no-start":
            boundary = k.get("outstanding_boundary") or k.get("expected_review")
        if arming:
            if k.get("outstanding_boundary") or k.get("expected_review"):
                reject("Cannot acquire another lease with an unresolved boundary")
            # Validate pointer before acquiring; recompute baseline under the lease.
            pointer(root, workflow, boundary)
            worktree.acquire(root, workflow, boundary)
        elif resolving:
            worktree.require_owner(root, workflow, boundary)
        elif operation == "claim":
            worktree.require_owner(root, workflow, request["boundary"])
        else:
            # Binding remains a read/check + state update, not dispatch authority.
            # It must not proceed while another cooperating dispatch owns the worktree.
            worktree.require_free(root)
        try:
            proposal = operations[operation](root, state, request)
        except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError):
            # A rejected arm before state publication never admits a cooperating task.
            # Only release our exact lease if the original state is still unchanged.
            if arming:
                evidence_bytes(root, state_ref, expected_sha)
                worktree.release(root, workflow, boundary)
            raise
        state["execution"]["project_knowledge"] = proposal["project_knowledge"]
        temp = _temporary(target.parent, canonical_bytes(state))
        try:
            evidence_bytes(root, state_ref, expected_sha)
            os.replace(temp, target)
            _sync_dir(target.parent)
        finally:
            temp.unlink(missing_ok=True)
        proposal.update(state_sha256=digest_bytes(evidence_bytes(root, state_ref)), transition_authorized=False)
        if resolving:
            worktree.release(root, workflow, boundary)
        if arming:
            proposal["worktree_lease"] = worktree.REF
        return proposal
    finally:
        lock.unlink()
