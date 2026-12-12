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
from knowledge_core import arm, commit_resolution, context, latest, pointer, closed, approved_scope, claim_dispatch, complete, same_reconciliation
from workflow_definition import requires_default, TERMINAL, default_live_enabled
import knowledge_worktree as worktree
from runtime_state_publication import state_lock, replace_locked, read_expected_state, observe_state_commit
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


def revision_feasibility(root,state,intent,*,plan=None):
    """Read-only candidate preflight, using the original aggregate baseline.

    No candidate intent, result or receipt is published. The digest is only
    the ephemeral identity for this calculation, not an approval pointer.
    """
    from check_knowledge_targets import canonical_digest, reconcile_intent
    from knowledge_staging_schedule import revision_reservation_issue, logical_migration
    from knowledge_stage_evidence import parse_preparation_declaration
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    if not intent["enabled"]:
        return []
    preview={"outcome":"passed","findings":[],"transition_authorized":False}
    reconcile_intent(root,argparse.Namespace(workflow_id=workflow,
        intent=None,intent_sha256=canonical_digest(intent),loaded_intent=intent,
        phase="preflight",control_path=[],dispatch_baseline=None,dispatch_baseline_sha256=None,
        allow_pending=False,dispatch_id=None,previous_result=None,previous_result_sha256=None,
        review_receipt=None,review_receipt_sha256=None),preview,observe_policy_drift=False,
        logical_context=(None,None,logical_migration(plan)) if logical_migration(plan) else None)
    if preview["findings"]:
        return preview["findings"]
    if logical_migration(plan):
        # The checked logical schedule and exact migrated debt were rederived
        # before preview; physical dispatch reservation rules do not apply.
        return []
    if not preview["pending"]:
        return []
    # The same history is checked on bind. Do not infer future identity from
    # naming conventions; the ordered reservation count is a necessary check.
    used=[b["dispatch_id"] for b,_ in closed(root,workflow,k)]
    remediation=state["current_state"]=="REMEDIATION_APPROVAL"
    preparation=parse_preparation_declaration(evidence_bytes(root,intent["plan_ref"],intent["plan_digest"]),
                                             intent["planned_paths"])
    count=0 if remediation else 1+bool(preparation)
    issue=revision_reservation_issue(intent["staging_schedule"],preview["pending"],used,
                                     before_writer_count=count)
    if issue:
        return [{"code":"staging_schedule_required","path":intent["plan_ref"],"detail":issue}]
    return []


def plan_check(root, state, request, *, retained_receipt=None):
    """Combine exact scope evidence with actual semantic preview before approval."""
    from knowledge_request_validation import validate_request
    validate_request("activation-plan",request)
    k, workflow = candidate(root, state)
    if state["current_state"] not in REVIEW_ENTRY_STATES:
        reject("Plan check requires planning, supplied-plan review or approval state")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim") or k.get("plan_control_window"):
        reject("Resolve outstanding boundary before planning")
    revision=None
    if request.get("verification_revision"):
        from knowledge_plan_contract import verification_revision_details
        draft=pointer(root,workflow,request["verification_revision"]).get("approval") is None
        revision=verification_revision_details(root,state,request["verification_revision"],draft=draft)
        if draft:
            return {"outcome":"verification_revision_approval_required","findings":[],
                    "verification_revision":revision,"transition_authorized":False}
    scope_pointer = request["scope_check"]
    pointer(root, workflow, scope_pointer)
    checked = read_scope_check(root, workflow, scope_pointer["ref"], scope_pointer["sha256"])
    from knowledge_plan_controls import current_registration
    registration=current_registration(root,state)
    actual = make_scope_check(root, workflow, checked["plan_ref"], k["policy"]["sha256"],
                              checked["planned_paths"], state["artifacts"], list(checked["controls"]),
                              checked["staging_ref"],registration=registration,retained_controls=checked["controls"],
                              verification_revision=request.get("verification_revision"),revision_state=state)
    if actual != checked:
        reject("Scope check differs from current plan, policy, controls or schedule")
    from knowledge_stage_evidence import parse_preparation_declaration
    from knowledge_plan_contract import preparation_identity
    from workflow_definition import plan_check_contract
    contract=plan_check_contract(k)
    preparation_issue=None
    preparation=None
    preparation_declared=False
    try:
        raw=evidence_bytes(root,checked["plan_ref"],checked["plan_digest"])
        if contract in ("knowledge-plan-check/v3","knowledge-plan-check/v4"):
            preparation=preparation_identity(raw,checked["planned_paths"])
            preparation_declared=bool(preparation["declaration"]["targets"])
        else:
            preparation_declared=bool(parse_preparation_declaration(raw,checked["planned_paths"]))
    except (CheckError,ValueError) as exc:
        preparation_issue={"code":"preparation_declaration_invalid","detail":str(exc),
                           "path":checked["plan_ref"]}
    opt_in = request.get("propose_opt_in_bootstrap", False)
    if type(opt_in) is not bool:
        reject("Expected boolean opt-in proposal")
    previous = k.get("intent")
    output = {"outcome": "passed", "findings": [], "transition_authorized": False}
    from knowledge_staging_schedule import unit_schedule, unit_plan_feasibility
    logical_staging = unit_schedule(checked["staging_schedule"])
    logical_revision_plan=None
    common = dict(implementation_plan=checked["plan_ref"], planned_path=checked["planned_paths"],
                  policy_snapshot=k["policy"]["ref"], propose_opt_in_bootstrap=opt_in)
    superseded = request.get("supersede_rationale", [])
    if not isinstance(superseded, list) or (superseded and not previous):
        reject("Supersession requires a prior intent")
    if previous:
        old = load_intent(root, previous["ref"], previous["sha256"], workflow)
        last, _ = latest(root, workflow, k)
        if logical_staging:
            try:
                if opt_in or superseded or preparation_issue or state["current_state"] not in ("PLANNING","PLAN_REVIEW"):
                    raise CheckError("unit_staging_not_enabled","Logical revision requires checked PRE reapproval")
                from knowledge_execution_units import projection_receipt, pre_unit_revision, require_supported_execution
                from check_knowledge_targets import parse_v2_declaration
                projected=projection_receipt(raw,checked["planned_paths"],workflow)
                _, targets, changes, _ = parse_v2_declaration(raw.decode("utf-8-sig"),checked["plan_ref"])
                logical_revision_plan={"workflow_id":workflow,"outcome":"passed","plan_ref":checked["plan_ref"],
                    "plan_digest":checked["plan_digest"],"planned_paths":checked["planned_paths"],
                    "scope_check":scope_pointer,"previous_intent_digest":previous["sha256"],
                    "execution_unit_projection":projected,
                    "unit_staging_candidate":unit_plan_feasibility(checked["staging_schedule"],projected,
                        targets,changes,preparation_required=preparation_declared)}
                logical_revision_plan["unit_revision"]=pre_unit_revision(root,workflow,previous,k["plan_check"],
                    old,pointer(root,workflow,k["plan_check"]),logical_revision_plan,checked,closed(root,workflow,k))
                require_supported_execution(k,logical_revision_plan,checked)
            except CheckError as exc:
                output.update(outcome="failed",findings=[{"code":exc.code,"detail":str(exc),"path":checked["plan_ref"]}])
                return output
        bind_intent(root, argparse.Namespace(**common, workflow_id=workflow,
                    approved_plan_sha256=checked["plan_digest"], approval_ref="candidate-only",
                    baseline=old["baseline_ref"], baseline_sha256=old["baseline_digest"],
                    policy_snapshot_sha256=k["policy"]["sha256"],
                    previous_intent=previous["ref"], previous_intent_sha256=previous["sha256"],
                    previous_result=(last or {}).get("ref"), previous_result_sha256=(last or {}).get("sha256"),
                    staging_ref=checked["staging_ref"], control_path=list(checked["controls"]),
                    scope_check=scope_pointer["ref"], scope_check_sha256=scope_pointer["sha256"],
                    supersede_rationale=superseded), output,logical_plan=logical_revision_plan,
                    logical_preview=logical_revision_plan is not None)
        proposed=output.pop("knowledge_intent",None)
        if proposed and not output["findings"]:
            output["findings"].extend(revision_feasibility(root,state,proposed,plan=logical_revision_plan))
            if output["findings"]:
                output["outcome"]="failed"
    else:
        prospective_preview(root, argparse.Namespace(**common), output,
                            initial_policy_sha256=k["policy"]["sha256"])
    from knowledge_staging_schedule import plan_reservation_issue
    from workflow_definition import harness_profile
    # Fresh delivery necessarily crosses tester-owned PRE before the writer.
    # Revision debt is checked from the candidate aggregate above, not inferred
    # from declarations that may already have been fulfilled.
    if not logical_staging and not output["findings"] and (output.get("enabled") or opt_in):
        from check_knowledge_targets import parse_v2_declaration
        _, targets, changes, _ = parse_v2_declaration(
            evidence_bytes(root, checked["plan_ref"], checked["plan_digest"]).decode("utf-8-sig"),
            checked["plan_ref"])
        issue=plan_reservation_issue(targets,changes,checked["staging_schedule"],
                                     fresh=not previous,harness=harness_profile(k),
                                     before_writer_count=1+int(preparation_declared))
        if issue:
            output["findings"].append({"code":"staging_schedule_required","path":checked["plan_ref"],
                                       "detail":issue})
            output["outcome"]="failed"
    if preparation_issue:
        output["findings"].append(preparation_issue)
        output["outcome"]="failed"
    from knowledge_execution_units import projection_receipt
    unit_projection=None
    try:
        unit_projection=projection_receipt(evidence_bytes(root,checked["plan_ref"],checked["plan_digest"]),
                                           checked["planned_paths"], workflow)
    except CheckError as exc:
        output["findings"].append({"code":exc.code,"detail":str(exc),"path":checked["plan_ref"]})
        output["outcome"]="failed"
    if logical_staging and not output["findings"]:
        try:
            if not (output.get("enabled") or opt_in):
                raise CheckError("unit_staging_invalid", "Logical staging requires enabled knowledge obligations")
            from check_knowledge_targets import parse_v2_declaration
            _, targets, changes, _ = parse_v2_declaration(
                evidence_bytes(root, checked["plan_ref"], checked["plan_digest"]).decode("utf-8-sig"),
                checked["plan_ref"])
            output["unit_staging_candidate"] = unit_plan_feasibility(
                checked["staging_schedule"], unit_projection, targets, changes,
                preparation_required=preparation_declared)
            # Feasibility remains a non-authorizing diagnostic. Binding and
            # live/historical readers independently rederive the exact proof.
        except CheckError as exc:
            output["findings"].append({"code":exc.code,"detail":str(exc),"path":checked["staging_ref"]})
            output["outcome"]="failed"
            return output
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
    if unit_projection is not None:
        output["execution_unit_projection"]=unit_projection
    from knowledge_execution_units import (require_supported_execution, pre_unit_revision, post_unit_revision,
        POST_UNIT_REVISION_CONTRACT, debt_free_unit_intent, verify_post_unit_intent, verify_pre_migration_intent)
    try:
        if previous:
            prior_plan=pointer(root,workflow,k["plan_check"])
            if "execution_unit_projection" in output or "execution_unit_projection" in prior_plan:
                records=closed(root,workflow,k)
                if state["current_state"]=="REMEDIATION_APPROVAL":
                    # Intent binding reports "passed" for enabled intent creation;
                    # this new lane needs the actual no-capture semantic class.
                    # Keep legacy receipt outcomes untouched outside this lane.
                    if (prior_plan.get("outcome")=="enabled_no_capture_required"
                            and proposed and debt_free_unit_intent(proposed,"enabled_no_capture_required")):
                        output["outcome"]="enabled_no_capture_required"
                    output["unit_revision"]=post_unit_revision(root,state,previous,k["plan_check"],
                        old,prior_plan,output,checked,records,entry=len(state["history"]))
                    verify_post_unit_intent(old,proposed,output)
                else:
                    output["unit_revision"]=pre_unit_revision(root,workflow,previous,k["plan_check"],
                        old,prior_plan,output,checked,records)
                    verify_pre_migration_intent(old,proposed,output)
                    if logical_revision_plan and output["unit_revision"]!=logical_revision_plan["unit_revision"]:
                        reject("Logical migration preview differs from final checked proof")
        require_supported_execution(k, output, checked)
    except CheckError as exc:
        output["findings"].append({"code":exc.code,"detail":str(exc),"path":checked["plan_ref"]})
        output["outcome"]="failed"
        return output
    if verification is not None:
        output["verification_plan"]=verification
    if retained_receipt is None or "verification_revision_identity" in retained_receipt:
        from knowledge_plan_contract import revision_identity
        output["verification_revision_identity"]=revision_identity(root,state)
    if revision is not None:
        output["verification_revision"]=revision
    from knowledge_plan_trace import live_projection
    try:
        trace=live_projection(root,state,checked_plan=output)
        if previous and pointer(root,workflow,k["plan_check"]).get("planning_trace") and trace is None:
            raise CheckError("planning_trace_invalid","An approved versioned planning trace cannot be silently dropped")
        if trace is not None:
            output["planning_trace"]=trace
        if output.get("unit_revision",{}).get("contract")==POST_UNIT_REVISION_CONTRACT:
            from knowledge_plan_trace import verify_post_unit_trace_revision
            verify_post_unit_trace_revision(root,prior_plan,output,preview=True)
    except (CheckError,ValueError,OSError,UnicodeError) as exc:
        output["findings"].append({"code":"planning_trace_invalid","detail":str(exc)})
        output["outcome"]="failed"
        return output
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
    from knowledge_result_lineage import committed_payload, committed_pointer
    payload, issues = committed_payload(root,workflow,boundary,resolution)
    acceptance = pointer(root,workflow,committed_pointer(root,workflow,boundary,resolution,"acceptance"))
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
    from knowledge_request_validation import validate_request
    validate_request("activation-intent",request)
    k, workflow = candidate(root, state)
    worktree.verify_identity(root, state)
    if state["current_state"] not in PLAN_STATES:
        reject("Binding requires planning/approval state")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim") or k.get("plan_control_window"):
        reject("Unresolved boundary blocks intent binding")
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
    from knowledge_plan_contract import plan_request
    if plan != plan_check(root, state, plan_request(plan),retained_receipt=plan):
        reject("Semantic plan receipt is stale or inconsistent")
    if plan["findings"] or plan["outcome"] not in {"passed", "not_enabled", "enabled_no_capture_required"}:
        reject("Semantic plan has not passed")
    from knowledge_execution_units import require_supported_execution, verify_approved_scope
    approval = state["approval"]
    approval_ref = approval.get("knowledge_approval_ref")
    if not isinstance(approval_ref, str) or not approval_ref.strip() or approval_ref == "candidate-only":
        reject("Recorded ordinary approval identity required")
    if approval.get("status") not in ("approved", "granted"):
        reject("Ordinary plan approval is not granted")
    approved = approved_scope(state)
    if approved != set(plan["planned_paths"]):
        reject("Approval scope differs from checked plan")
    verify_approved_scope(plan.get("execution_unit_projection"), approval)
    from knowledge_stage_evidence import preparation_targets
    preparation_targets(root,state)
    checked = read_scope_check(root, workflow, plan["scope_check"]["ref"], plan["scope_check"]["sha256"])
    require_supported_execution(k, plan, checked)
    if k.get("intent") and ("execution_unit_projection" in plan
            or "execution_unit_projection" in pointer(root, workflow, k["plan_check"])):
        previous_intent=pointer(root,workflow,k["intent"])
        from knowledge_execution_units import POST_UNIT_REVISION_CONTRACT, unit_revision_approval
        proof=plan.get("unit_revision",{})
        required_state=("REMEDIATION_APPROVAL" if proof.get("contract")==POST_UNIT_REVISION_CONTRACT else "PLAN_REVIEW")
        if (not proof or state["current_state"]!=required_state
                or approval_ref==previous_intent["approval_ref"] or "revision_decision" in request):
            reject("Explicit unit revision requires new explicit approval at checked "+required_state)
        unit_revision_approval(root,workflow,plan,approval)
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
    if previous and approval_ref==old["approval_ref"]:
        from knowledge_plan_trace import verify_same_approval_revision
        verify_same_approval_revision(pointer(root,workflow,k["plan_check"]),plan,direct=direct_revision)
    if previous and plan.get("verification_revision") and (direct_revision or approval_ref==old["approval_ref"]):
        reject("Verification revision requires separate new ordinary plan approval")
    if previous:
        from knowledge_staging_schedule import effective_schedule,validate_schedule
        effective,amendment_head=effective_schedule(root,state,old)
        if amendment_head is not None:
            validate_schedule(checked["staging_schedule"])
            old_ids=effective["before_writer_dispatch_ids"]
            if (checked["staging_schedule"]["writer_dispatch_id"]!=effective["writer_dispatch_id"]
                    or [did for did in checked["staging_schedule"]["before_writer_dispatch_ids"] if did in old_ids]!=old_ids):
                reject("New approved intent must retain effective staging reservations")
    if previous and not direct_revision and approval_ref==old["approval_ref"] and plan["contract"]=="knowledge-plan-check/v4":
        prior=pointer(root,workflow,k["plan_check"])
        if prior.get("verification_plan")!=plan["verification_plan"]:
            reject("Same approval cannot silently revise verification plan")
    last, _ = latest(root, workflow, k) if previous else (None, None)
    from check_knowledge_targets import baseline_matches
    strict_v6_git_boundary(root,checked["controls"])
    if not previous and not baseline_matches(root,baseline_value,checked["controls"]):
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
                supersede_rationale=plan["superseded_rationales"]), output, direct_revision=direct_revision,
                logical_plan=plan if "unit_staging_candidate" in plan else None)
    if previous and output.get("knowledge_intent") and not output["findings"]:
        from knowledge_execution_units import POST_UNIT_REVISION_CONTRACT, verify_post_unit_intent
        if plan.get("unit_revision",{}).get("contract")==POST_UNIT_REVISION_CONTRACT:
            verify_post_unit_intent(old,output["knowledge_intent"],plan)
        output["findings"].extend(revision_feasibility(root,state,output["knowledge_intent"],plan=plan))
        if output["findings"]:
            output["outcome"]="failed"
            output.pop("knowledge_intent",None)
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
    plan=pointer(root,workflow,request["plan_check"])
    from knowledge_execution_units import retain_source
    retain_source(root, plan, state["approval"])
    from knowledge_plan_trace import verify_retained as verify_planning_trace
    verify_planning_trace(root,plan,state=state,retain=True)
    if plan.get("verification_revision_identity"):
        from knowledge_artifact_history import retain_bytes
        from knowledge_plan_contract import revision_identity,retained_revision_identity
        if revision_identity(root,state)!=plan["verification_revision_identity"]:
            reject("Verification revision identity changed before binding")
        identity=plan["verification_revision_identity"]
        if retain_bytes(root,workflow,evidence_bytes(root,identity["original"]["ref"],identity["original"]["sha256"]))!=identity["snapshot"]:
            reject("Verification revision snapshot retention differs")
        retained_revision_identity(root,workflow,plan)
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
    if not same_reconciliation(result, pointer(root, workflow, request["completion"])):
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
        if operation == "recover-occupant":
            state = strict_json(read_expected_state(root,state_ref,expected_sha),state_ref,"activation_integration_invalid")
            if state_ref != f".agents/orchestration/runtime/{state.get('workflow_id')}.json":
                reject("Expected canonical state reference")
            ignored_runtime_ref(root,state["workflow_id"],state_ref)
            with state_lock(root/state_ref,expected_sha,operation=operation):
                proposal = worktree.recover_occupant(root,state,request)
                if "diagnostic" not in request:
                    reject("Persist occupant recovery diagnostic before publication")
                removed = worktree.remove_occupant(root,proposal["diagnostic"]["occupant"])
                return {"outcome":"occupant_recovered" if removed else "occupant_already_recovered",
                        "diagnostic":request["diagnostic"],"transition_authorized":False}
        if operation in ("recover-lock","recover-binding"):
            from knowledge_recovery_control import recover_lock,recover_binding
            return {"recover-lock":recover_lock,"recover-binding":recover_binding}[operation](root,state_ref,expected_sha,request)
        return _publish_update(root,state_ref,expected_sha,operation,request)
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as error:
        from knowledge_recovery import attach_publication_failure
        attach_publication_failure(root,state_ref,expected_sha,operation,error)
        raise


@observe_state_commit
def _publish_update(root, state_ref, expected_sha, operation, request):
    """CAS state publication for cooperating staged core callers.

    The per-runtime state lock and expected digest prevent stale overwrite.
    Other workflows and source-file writers are not excluded.
    """
    raw = read_expected_state(root, state_ref, expected_sha)
    state = strict_json(raw, state_ref, "activation_integration_invalid")
    _, workflow = candidate(root, state)
    if state_ref != f".agents/orchestration/runtime/{workflow}.json":
        reject("Expected canonical state reference")
    ignored_runtime_ref(root, workflow, state_ref)
    target = root / state_ref
    with state_lock(target, expected_sha,operation=operation,boundary=request.get("boundary")) as guard:
        read_expected_state(root, state_ref, expected_sha)
        from knowledge_owner_recovery import enroll
        from knowledge_result_lineage import ingest
        from knowledge_core import finalize_return
        from knowledge_delivery_revision import redeliver
        from knowledge_return_rejection import commit as reject_return
        from knowledge_retry_extension import publish_extension
        from knowledge_staging_schedule import proposal as amend_schedule
        from knowledge_plan_controls import publish_declaration,publish_registration,publish_supplied,publish_recovery
        from knowledge_return_correction import arm as correction_arm, claim as correction_claim, commit as correction_commit, commit_uncorrectable
        operations = {
            "amend-staging-schedule": amend_schedule,
            "correction-arm": correction_arm,
            "correction-claim": correction_claim,
            "correction-commit": correction_commit,
            "uncorrectable": commit_uncorrectable,
            "register-supplied-plan": publish_supplied,
            "recover-plan-controls": publish_recovery,
            "declare-plan-controls": publish_declaration,
            "register-plan-controls": publish_registration,
            "extend-retry-budget": publish_extension,
            "reject-return": reject_return,
            "index-result": ingest,
            "finalize-return": lambda r,s,q: finalize_return(r,s,q,expected_sha=expected_sha),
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
        if operation=="request-stop":
            from knowledge_recovery import record_stop_fence
            return record_stop_fence(root,state,request,expected=expected_sha)
        if operation in ("record-indexed-hold","record-finalization-hold"):
            from knowledge_indexed_hold import record_hold
            return record_hold(root,state,request,expected=expected_sha,operation=operation)
        if operation=="recover-orphan-arm":
            from knowledge_recovery_control import recover_orphan_arm
            return recover_orphan_arm(root,state,request,guard=guard)
        if operation=="recover-writer":
            return recover_writer(root,state,request)
        if operation=="recover-parent":
            # The durable exact terminal and pre-persisted diagnostic authorize cleanup.
            return recover_parent(root,state,request)
        if operation not in operations:
            reject("Unsupported state publication operation")
        if operation in ("correction-arm","correction-claim"):
            from knowledge_recovery import require_unfenced
            require_unfenced(root,workflow)
        if operation not in ("claim","correction-claim","recover-plan-controls"):
            worktree.require_parent_idle(root, workflow)
        k = state["execution"]["project_knowledge"]
        if operation not in ("finalize-return","recover-lease"):
            from knowledge_finalization import require_unprepared
            require_unprepared(root,state,operation)
        if k.get("plan_control_window") and operation not in ("register-plan-controls","recover-plan-controls"):
            reject("Outstanding planner window blocks unrelated publication")
        arming = operation in ("arm", "review-arm")
        if arming:
            if k.get("outstanding_boundary") or k.get("expected_review"):
                reject("Cannot arm another unresolved boundary")
            pointer(root, workflow, request.get("boundary"))
        proposal = operations[operation](root, state, request)
        if operation=="recover-lease":
            read_expected_state(root,state_ref,expected_sha)
            proposal.update(state_sha256=expected_sha,transition_authorized=False)
            return proposal
        if proposal.get("outcome") in ("correction_already_armed","correction_already_committed","result_already_indexed","delivery_already_current","already_committed"):
            # Exact replay is a true state-byte no-op, not another publication.
            read_expected_state(root,state_ref,expected_sha)
            proposal.update(state_sha256=expected_sha,transition_authorized=False)
            return proposal
        state["execution"]["project_knowledge"] = proposal["project_knowledge"]
        if operation in ("index-result","redeliver","reject-return","finalize-return"):
            state["metadata"]["raw_context"]["agent_outputs"]=proposal["agent_outputs"]
        if operation=="redeliver":
            state["execution"]["dispatch_return"]=proposal["dispatch_return"]
        if operation in ("review-commit","finalize-return") and "completed_review_cycle" in proposal:
            cycle = proposal["completed_review_cycle"]
            if cycle != state["execution"]["review_cycle"] + 1:
                reject("Review completion must advance the dispatch cycle exactly once")
            state["execution"]["review_cycle"] = cycle
        committed_bytes=canonical_bytes(state)
        temp = _temporary(target.parent, committed_bytes)
        try:
            original=read_expected_state(root,state_ref,expected_sha)
            if operation=="finalize-return":
                from knowledge_core import verify_finalization_before_cas
                verify_finalization_before_cas(root,strict_json(original,state_ref,"activation_integration_invalid"),
                                               request,proposal,expected_sha)
            if operation=="interrupted" and request.get("retained_disposition") is not None:
                from knowledge_recovery import interrupted
                fresh=interrupted(root,strict_json(original,state_ref,"activation_integration_invalid"),request)
                if fresh.get("resolution")!=pointer(root,workflow,request["resolution"]):
                    reject("Retained cancellation changed before state CAS")
            replace_locked(temp, target, expected_sha)
            _sync_dir(target.parent)
        finally:
            temp.unlink(missing_ok=True)
        proposal.update(state_sha256=digest_bytes(committed_bytes), publication_status="committed",
                        transition_authorized=False)
        return proposal
