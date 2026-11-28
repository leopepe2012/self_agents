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
from check_result_contract import extract_payload
from workflow_definition import requires_default, TERMINAL, default_live_enabled
import knowledge_worktree as worktree
from runtime_state_publication import state_lock, replace_locked
from knowledge_recovery import commit_no_start, committed_owner, commit_interrupted, recover_parent, recover_writer, commit_partial

PLAN_STATES = {"PLANNING", "QUICK_PLANNING", "QUICK_FIX_PLANNING", "FIX_PLANNING",
               "PLAN_REVIEW", "REMEDIATION_APPROVAL"}


REVIEW_ENTRY_STATES = PLAN_STATES | {"CODEBASE_EXPLORATION", "DESIGN_REVIEW", "COMPLEXITY_ASSESSMENT"}


def reject(message):
    raise CheckError("activation_integration_invalid", message)


def candidate(root, state):
    if not requires_default(state) or state.get("current_state") in TERMINAL:
        reject("Expected live staged v6 delivery workflow")
    verify_default_policy(root, state)
    k = state["execution"]["project_knowledge"]
    from workflow_definition import require_profile_writer
    require_profile_writer(k)
    if "native_guard" in k or "native_adoption_ref" in k:
        reject("Native activation is separate")
    return k, state["workflow_id"]


def plan_check(root, state, request):
    """Combine exact scope evidence with actual semantic preview before approval."""
    k, workflow = candidate(root, state)
    if state["current_state"] not in REVIEW_ENTRY_STATES:
        reject("Plan check requires planning, supplied-plan review or approval state")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim") or k.get("plan_control_window"):
        reject("Resolve outstanding boundary before planning")
    from knowledge_request_validation import validate_request
    validate_request("activation-plan",request)
    scope_pointer = request["scope_check"]
    pointer(root, workflow, scope_pointer)
    checked = read_scope_check(root, workflow, scope_pointer["ref"], scope_pointer["sha256"])
    from knowledge_plan_controls import current_registration
    registration=current_registration(root,state)
    actual = make_scope_check(root, workflow, checked["plan_ref"], k["policy"]["sha256"],
                              checked["planned_paths"], state["artifacts"], list(checked["controls"]),
                              checked["staging_ref"],registration=registration)
    if actual != checked:
        reject("Scope check differs from current plan, policy, controls or schedule")
    from knowledge_stage_evidence import parse_preparation_declaration
    from knowledge_plan_contract import preparation_identity
    from workflow_definition import plan_check_contract
    contract=plan_check_contract(k)
    preparation_issue=None
    preparation=None
    try:
        raw=evidence_bytes(root,checked["plan_ref"],checked["plan_digest"])
        if contract in ("knowledge-plan-check/v3","knowledge-plan-check/v4"):
            preparation=preparation_identity(raw,checked["planned_paths"])
        else:
            parse_preparation_declaration(raw,checked["planned_paths"])
    except (CheckError,ValueError) as exc:
        preparation_issue={"code":"preparation_declaration_invalid","detail":str(exc),
                           "path":checked["plan_ref"]}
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
    if preparation_issue:
        output["findings"].append(preparation_issue)
        output["outcome"]="failed"
    verification=None
    if contract=="knowledge-plan-check/v4":
        from knowledge_plan_contract import verification_identity
        try:
            verification=verification_identity(root,state)
        except (CheckError,ValueError,OSError,TypeError) as exc:
            output["findings"].append({"code":"verification_plan_identity_invalid","detail":str(exc),
                                       "path":state["artifacts"].get("verification_plan")})
            output["outcome"]="failed"
    if output["findings"]:
        return output
    output.update(contract=contract, workflow_id=workflow,
                  policy_digest=k["policy"]["sha256"], scope_check=scope_pointer,
                  plan_ref=checked["plan_ref"], plan_digest=checked["plan_digest"],
                  planned_paths=checked["planned_paths"], previous_intent_digest=(previous or {}).get("sha256"),
                  opt_in_proposal=opt_in, superseded_rationales=sorted(set(superseded)))
    if verification is not None:
        output["verification_plan"]=verification
    if preparation is not None:
        output["preparation"]=preparation
        from knowledge_plan_contract import verify_plan_contract
        verify_plan_contract(k,output,checked)
    return output


def authorize_direct_revision(root, state, request, old, checked):
    """Verify recorded ordinary guard decision before a same-approval rebind.

    The orchestrator owns the semantic comparison of expected behavior and
    public contracts. This is not an authenticated user approval or a new
    semantic engine; the mechanical scope exception is checked separately.
    """
    k, workflow = candidate(root, state)
    decision_ref = request["revision_decision"]
    decision = pointer(root, workflow, decision_ref)
    from knowledge_transition import model
    from knowledge_stage_evidence import preparation_targets
    _, edges = model(root, state["workflow_name"])
    source = state["current_state"]
    matches = [edge for edge in edges if (edge[0], edge[1], edge[3]) ==
               (source, "plan_revision_ready", "PRE_IMPLEMENT_TESTING")]
    history = state.get("history") or []
    entry = history[-1] if history else {}
    if (len(matches) != 1 or entry.get("from_state") != "PRE_IMPLEMENT_TESTING"
            or entry.get("event") != "spec_or_scope_change_required" or entry.get("to_state") != source
            or entry.get("sequence") != len(history)
            or state["testing"]["pre_implementation"].get("source_state") != "implementation"):
        reject("Direct revision requires actual PRE revision entry")
    prior_decision = pointer(root, workflow, entry["ordinary_decision"])
    if (prior_decision.get("contract") != "orchestrator-transition-decision/v1"
            or prior_decision.get("workflow_id") != workflow
            or prior_decision.get("event") != "spec_or_scope_change_required"
            or prior_decision.get("from_state") != "PRE_IMPLEMENT_TESTING"
            or prior_decision.get("to_state") != source
            or prior_decision.get("guard") != entry.get("guard")
            or ("PRE_IMPLEMENT_TESTING", "spec_or_scope_change_required", entry.get("guard"), source) not in edges):
        reject("Invalid prior PRE revision decision")
    records = closed(root, workflow, k)
    if not records:
        reject("Direct revision requires resolved PRE return")
    boundary, resolution = records[-1]
    payload, issues = extract_payload(pointer(root,workflow,resolution["return"],json=False).decode("utf-8-sig"))
    acceptance = pointer(root,workflow,resolution["acceptance"])
    if (issues or boundary["state"] != "PRE_IMPLEMENT_TESTING"
            or boundary["intent_digest"] != k["intent"]["sha256"] or resolution["outcome"] != "failed"
            or payload.get("dispatch_id") != boundary["dispatch_id"]
            or payload.get("proposed_event") != "spec_or_scope_change_required"
            or acceptance["schema"]["outcome"] != "valid"
            or acceptance["dispatch_boundary"]["outcome"] != "verified"
            or acceptance["transition"]["in_allowed_events"] is not True):
        reject("Direct revision requires verified PRE scope-change return")
    evidence = decision.get("evidence")
    if (decision.get("contract") != "orchestrator-transition-decision/v1"
            or decision.get("workflow_id") != workflow or decision.get("from_state") != source
            or decision.get("event") != "plan_revision_ready" or decision.get("to_state") != "PRE_IMPLEMENT_TESTING"
            or decision.get("guard") != matches[0][2] or decision.get("approval_ref") != old["approval_ref"]
            or decision.get("entry_sequence") != len(history)
            or not isinstance(decision.get("rationale"),str) or not decision["rationale"].strip()
            or not isinstance(evidence,list)
            or any(ref not in evidence for ref in (k["intent"], request["plan_check"], k["boundary_history"][-1], entry["ordinary_decision"]))):
        reject("Direct revision requires exact ordinary revision decision and current evidence")
    for ref in evidence:
        pointer(root, workflow, ref, json=False)
    from check_knowledge_targets import direct_plan_content_only, scope_matches_intent
    if not direct_plan_content_only(scope_matches_intent(root,old),checked):
        reject("Direct revision cannot change scope, controls, ownership, mode or schedule")
    if preparation_targets(root,state):
        reject("Direct revision cannot bypass required preparation")
    return decision_ref


def bind_checked(root, state, request):
    """Produce intent only from checked plan and recorded ordinary approval."""
    k, workflow = candidate(root, state)
    if state["current_state"] not in PLAN_STATES:
        reject("Binding requires planning/approval state")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim") or k.get("plan_control_window"):
        reject("Unresolved boundary blocks intent binding")
    from knowledge_request_validation import validate_request
    validate_request("activation-intent",request)
    plan_ptr = request["plan_check"]
    if default_live_enabled() and state["current_state"]=="PLAN_REVIEW":
        last=state.get("history",[])[-1:]
        if not last or last[0].get("to_state")!="PLAN_REVIEW":
            reject("Binding requires actual checked plan-review entry")
        original=pointer(root,workflow,last[0]["ordinary_decision"])
        if original.get("plan_check")!=plan_ptr or plan_ptr not in original.get("evidence",[]):
            reject("Binding requires the exact plan check presented for review")
    if default_live_enabled() and state["current_state"]=="REMEDIATION_APPROVAL":
        approval=state["approval"]
        if (approval.get("remediation_status") not in ("approved","granted")
                or approval.get("remediation_plan_check")!=plan_ptr
                or not approval.get("remediation_approval_ref")
                or approval["remediation_approval_ref"]!=approval.get("knowledge_approval_ref")):
            reject("Remediation binding requires the exact presented plan check and recorded remediation approval")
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
    from knowledge_stage_evidence import preparation_targets
    preparation_targets(root,state)
    checked = read_scope_check(root, workflow, plan["scope_check"]["ref"], plan["scope_check"]["sha256"])
    baseline = request["baseline"]
    baseline_value = pointer(root, workflow, baseline)
    previous = k.get("intent")
    if previous:
        old = load_intent(root, previous["ref"], previous["sha256"], workflow)
        if baseline != {"ref": old["baseline_ref"], "sha256": old["baseline_digest"]}:
            reject("Revision must preserve original aggregate baseline")
    direct_revision = False
    if "revision_decision" in request:
        if not previous or approval_ref != old["approval_ref"] or plan["superseded_rationales"]:
            reject("Direct revision must retain the prior approval without supersession")
        authorize_direct_revision(root,state,request,old,checked)
        direct_revision = True
    if previous and not direct_revision and approval_ref==old["approval_ref"] and plan["contract"]=="knowledge-plan-check/v4":
        prior=pointer(root,workflow,k["plan_check"])
        if prior.get("verification_plan")!=plan["verification_plan"]:
            reject("Same approval cannot silently revise verification plan")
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
                supersede_rationale=plan["superseded_rationales"]), output, direct_revision=direct_revision)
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
    updated.pop("direct_revision",None)
    if "revision_decision" in request:
        updated["direct_revision"] = {"decision":request["revision_decision"], "intent":request["intent"],
                                      "entry_sequence":len(state["history"])}
    from workflow_definition import b4_profile
    plan_snapshot=None
    if b4_profile(k):
        from knowledge_plan_contract import verify_bound_verification
        verify_bound_verification(root,state,pointer(root,workflow,request["plan_check"]),retain=True)
        from knowledge_plan_controls import snapshot_for_binding
        plan_snapshot=snapshot_for_binding(root,state,request)
        updated.setdefault("plan_control_snapshots",[]).append(plan_snapshot)
    from knowledge_provenance import capture
    if plan_snapshot is not None:
        # B4 checks exact snapshot/provenance coverage in context. Both
        # immutable receipts must exist before the state CAS publishes them.
        updated.setdefault("intent_provenance",[]).append(capture(root,state,request,plan_snapshot=plan_snapshot))
    candidate_state = copy.deepcopy(state)
    candidate_state["execution"]["project_knowledge"] = updated
    context(root, candidate_state)
    if plan_snapshot is None:
        updated.setdefault("intent_provenance",[]).append(capture(root,state,request))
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
    """Preserve a rejection diagnostic without granting retry or transition authority."""
    try:
        if operation in ("recover-owner","recover-owner-cleanup"):
            from knowledge_owner_recovery import publish
            return publish(root,state_ref,expected_sha,operation,request)
        if operation in ("recover-lock","recover-binding"):
            from knowledge_recovery_control import recover_lock,recover_binding
            return {"recover-lock":recover_lock,"recover-binding":recover_binding}[operation](root,state_ref,expected_sha,request)
        return _publish_update(root,state_ref,expected_sha,operation,request)
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as error:
        from knowledge_recovery import attach_publication_failure
        attach_publication_failure(root,state_ref,expected_sha,operation,error)
        raise


def _publish_update(root, state_ref, expected_sha, operation, request):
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
    with state_lock(target, expected_sha,operation=operation,boundary=request.get("boundary")) as guard:
        evidence_bytes(root, state_ref, expected_sha)
        from knowledge_owner_recovery import enroll
        from knowledge_result_lineage import ingest
        from knowledge_delivery_revision import redeliver
        from knowledge_return_rejection import commit as reject_return
        from knowledge_retry_extension import publish_extension
        from knowledge_plan_controls import publish_declaration,publish_registration,publish_supplied,publish_recovery
        operations = {
            "register-supplied-plan": publish_supplied,
            "recover-plan-controls": publish_recovery,
            "declare-plan-controls": publish_declaration,
            "register-plan-controls": publish_registration,
            "extend-retry-budget": publish_extension,
            "reject-return": reject_return,
            "index-result": ingest,
            "redeliver": redeliver,
            "enroll-recovery-authority": enroll,
            "bind": bind_fragment,
            "claim": claim_dispatch,
            "complete": completion_fragment,
            "arm": arm,
            "commit": commit_resolution,
            "review-arm": lambda r, s, q: arm(r, s, q, review=True),
            "review-commit": lambda r, s, q: commit_resolution(r, s, q, review=True),
            "no-start": commit_no_start,
            "interrupted": commit_interrupted,
            "record-partial": commit_partial,
            "recover-lease": lambda r, s, q: committed_owner(r, s, q["boundary"]),
        }
        if operation=="recover-orphan-arm":
            from knowledge_recovery_control import recover_orphan_arm
            return recover_orphan_arm(root,state,request,guard=guard)
        if operation=="recover-writer":
            return recover_writer(root,state,request)
        if operation=="recover-parent":
            # No state transition or lease release. The durable exact terminal
            # and pre-persisted recovery diagnostic authorize marker cleanup.
            return recover_parent(root,state,request)
        if operation not in operations:
            reject("Unsupported state publication operation")
        if operation not in ("claim","recover-plan-controls"):
            worktree.require_parent_idle(root, workflow)
        k = state["execution"]["project_knowledge"]
        if k.get("plan_control_window") and operation not in ("register-plan-controls","recover-plan-controls"):
            reject("Outstanding planner window blocks unrelated publication")
        arming = operation in ("arm", "review-arm")
        resolving = operation in ("commit", "review-commit", "no-start", "interrupted", "recover-lease","reject-return")
        key = "expected_review" if operation.startswith("review-") else "outstanding_boundary"
        boundary = request.get("boundary") if arming or operation == "recover-lease" else k.get(key) if resolving else None
        if operation in ("no-start","interrupted","reject-return"):
            boundary = k.get("outstanding_boundary") or k.get("expected_review")
        if arming:
            if k.get("outstanding_boundary") or k.get("expected_review"):
                reject("Cannot acquire another lease with an unresolved boundary")
            # Validate pointer before acquiring; recompute baseline under the lease.
            pointer(root, workflow, boundary)
            worktree.acquire(root, workflow, boundary)
        elif resolving and operation!="recover-lease":
            worktree.require_owner(root, workflow, boundary)
        elif operation=="recover-lease":
            # committed_owner verifies exact resolved boundary and either the
            # original lease or an already-free worktree under this lock.
            pass
        elif operation == "claim":
            worktree.require_owner(root, workflow, request["boundary"])
        elif operation == "record-partial":
            worktree.require_owner(root,workflow,k.get("outstanding_boundary"))
        elif operation in ("index-result","redeliver"):
            worktree.require_owner(root,workflow,k.get("outstanding_boundary") or k.get("expected_review"))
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
        if operation=="recover-lease":
            # Lease cleanup does not rewrite an already committed state.
            evidence_bytes(root,state_ref,expected_sha)
            if proposal["outcome"]=="lease_recovered":
                worktree.release(root,workflow,boundary)
            proposal.update(state_sha256=expected_sha,transition_authorized=False)
            return proposal
        if proposal.get("outcome") in ("result_already_indexed","delivery_already_current") and operation in ("index-result","redeliver"):
            # Exact replay is a true state-byte no-op, not another publication.
            evidence_bytes(root,state_ref,expected_sha)
            proposal.update(state_sha256=expected_sha,transition_authorized=False)
            return proposal
        state["execution"]["project_knowledge"] = proposal["project_knowledge"]
        if operation in ("index-result","redeliver","reject-return"):
            state["metadata"]["raw_context"]["agent_outputs"]=proposal["agent_outputs"]
        if operation=="redeliver":
            state["execution"]["dispatch_return"]=proposal["dispatch_return"]
        if operation == "review-commit" and "completed_review_cycle" in proposal:
            cycle = proposal["completed_review_cycle"]
            if cycle != state["execution"]["review_cycle"] + 1:
                reject("Review completion must advance the dispatch cycle exactly once")
            state["execution"]["review_cycle"] = cycle
        temp = _temporary(target.parent, canonical_bytes(state))
        try:
            evidence_bytes(root, state_ref, expected_sha)
            replace_locked(temp, target, expected_sha)
            _sync_dir(target.parent)
        finally:
            temp.unlink(missing_ok=True)
        proposal.update(state_sha256=digest_bytes(evidence_bytes(root, state_ref)), transition_authorized=False)
        if resolving:
            worktree.release(root, workflow, boundary)
        if arming:
            proposal["worktree_lease"] = worktree.REF
        return proposal
