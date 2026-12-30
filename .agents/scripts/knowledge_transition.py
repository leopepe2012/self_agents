"""Candidate ordinary publication: orchestrator owns semantic guard decisions.

State-model topology and mechanically verifiable core/ordinary evidence are
checked under one CAS lock. Natural-language business predicates remain the
orchestrator's responsibility; a declared decision is not authenticated approval.
"""
import copy
from datetime import datetime, timezone
import re

from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes, evidence_bytes, ignored_runtime_ref,
                                     strict_json, DOC_OBLIGATIONS, INDEX, INDEX_OBLIGATIONS, RECONCILE_CONTRACT)
from knowledge_bootstrap import canonical_bytes, _temporary, _sync_dir
from knowledge_core import (context, closed, matches, pointer, logical_slot, ROLES, REVIEW, PASS, complete,
                            same_reconciliation, require_progress, current_delivery, ceiling_warnings)
from workflow_definition import (requires_default, TERMINAL, default_live_enabled, reject_retired_knowledge,
                                 state_model_name, state_model_states, state_model_edges)
from runtime_state_publication import (state_lock, replace_locked, read_expected_state,
                                       StateConflictError, observe_state_commit)
import knowledge_worktree as worktree


CORE = set(ROLES) | {"CODE_REVIEW"}


def reject(message):
    raise CheckError("candidate_transition_invalid", message)


def model(root, name):
    text = evidence_bytes(root, f".agents/orchestration/{name}/state-model.md").decode("utf-8-sig").replace("\r\n", "\n")
    states = state_model_states(text)
    edges = state_model_edges(text)
    if state_model_name(text) != name or not states or not edges:
        reject("Authoritative workflow topology unavailable")
    return states, edges


def validate(root, value, source_path, *, knowledge=True):
    # Reuse the actual structural validator, not the test-only smoke harness.
    import validate_runtime_state as validator
    validator.configure_root(root)
    schema_path = validator.workflow_schema_path(value["workflow_name"])
    schema = validator.load_schema(schema_path)
    name, states, _ = validator.parse_state_model(root / ".agents/orchestration" / value["workflow_name"] / "state-model.md")
    if schema is None or name != value["workflow_name"]:
        reject("Workflow schema/model unavailable")
    validator.validate_value(value, schema, schema_path, "$")
    if knowledge:
        validator.validate_semantics(value, name, states, source_path, persisted=True, candidate_v6=True)
    else:
        # Schema, model, identity and definition policy only; no knowledge evidence is read.
        validator._validate_semantics(value, name, states, source_path, persisted=True, model_only=True)
    if validator.errors:
        reject("; ".join(validator.errors))


def current_return(root, state, event, *, accepted_review=False):
    """Latest return of this stage. `accepted_review` lets a verified advisor or missing-knowledge
    route leave an accepted review on `findings_found`."""
    k, _, workflow = context(root, state)
    records = closed(root, workflow, k)
    if not records:
        reject("Transition requires actual reconciled dispatch")
    boundary, resolution = records[-1]
    from knowledge_execution_units import slot_arguments
    if (boundary["slot_id"] != logical_slot(state, k["intent"]["sha256"], **slot_arguments(boundary))
            or boundary["state"] != state["current_state"]
            or boundary["intent_digest"] != k["intent"]["sha256"]
            or resolution["outcome"] in ("not_started","not_delivered")
            or not current_delivery(root, state, records)):
        reject("Latest resolution does not belong to current stage slot")
    if resolution["event"] != event and not (
            accepted_review and state["current_state"] == "CODE_REVIEW" and event == "findings_found"
            and resolution["event"] == "review_accepted" and resolution["outcome"] == "accepted"):
        reject("Ordinary accepted return differs from proposed event")
    return boundary, resolution


def delivered_report(root, state, event, *, result=None):
    """Sealed report of the current tester stage. `result` is the return being accepted; a stage exit has none,
    because the receipt already pins the report."""
    phase = state["current_state"]
    block = state["execution"].get("dispatch_return") or {}
    clock = state["execution"].get("stage_clock") or {}
    ref = block.get("delivered_report")
    if (block.get("last_verdict") != "delivered" or not clock.get("returned_at") or clock.get("state") != phase
            or not ref or (result is not None and (block.get("cycle_token") != result["cycle_token"]
                                                   or ref.get("ref") != result["report_ref"]))):
        reject("Current tester stage has not closed with matching report evidence")
    raw = pointer(root, state["workflow_id"], ref, json=False)
    from knowledge_stage_evidence import validate_tester_delivery
    validate_tester_delivery(root,state,raw,result=result,event=event)
    return ref


def verify_advisor_after_review(root,state,*,allow_outstanding):
    # Reuse the existing read-only CLI: never collect, decide or synthesize
    # an acknowledgement here. The current CODE_REVIEW state is persisted.
    mode=(state["execution"].get("advisor_reconciliation") or {}).get("mode")
    if mode!="checkpoint":
        return
    import subprocess
    import json
    script=root/".agents/scripts/advisor-reconcile.mjs"
    try:
        result=subprocess.run(["node",str(script),"check","--root",str(root),"--workflow-id",state["workflow_id"]],
            cwd=root,capture_output=True,text=True,encoding="utf-8",timeout=20,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        report=json.loads(result.stdout)
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        reject("Advisor checkpoint check unavailable: "+str(exc))
    allowed={"pass","needs_resolution"} if allow_outstanding else {"pass"}
    if (report.get("workflow_id")!=state["workflow_id"] or report.get("status") not in allowed
            or report.get("problems")!=[] or (report.get("status")=="pass" and result.returncode!=0)):
        reject("Current advisor checkpoint is not acknowledged or valid")
    return report


def advisor_routing(root,state,decision):
    """Require an explicit immutable routing decision matching a fresh check.
    Scope/classification of the actual concerns remains the ordinary guard's job.
    """
    report=verify_advisor_after_review(root,state,allow_outstanding=True)
    if not report or report.get("status")!="needs_resolution":
        reject("Advisor-only remediation requires current material concerns")
    ids=report.get("outstanding")
    if not isinstance(ids,list) or not ids or any(not isinstance(x,str) or not x for x in ids) or len(ids)!=len(set(ids)):
        reject("Invalid advisor concern identity")
    ref=decision.get("advisor_check")
    if not ref or ref not in decision["evidence"]:
        reject("Advisor routing requires immutable checkpoint evidence")
    pinned=pointer(root,state["workflow_id"],ref)
    if (pinned.get("workflow_id")!=state["workflow_id"] or pinned.get("status")!="needs_resolution"
            or pinned.get("problems")!=[] or pinned.get("outstanding")!=ids or pinned.get("mode")!=report.get("mode")):
        reject("Advisor routing evidence differs from current checkpoint")
    if decision.get("advisor_concern_ids")!=ids:
        reject("Advisor routing must account for all current material concerns")
    return report


def reject_decision(message):
    raise CheckError("core_transition_history_invalid",message)


def validate_decision(d, workflow, entry, *, strict):
    """Pure decision identity/field checks shared by the draft builder and the publisher."""
    if (not isinstance(d,dict) or d.get("contract")!="orchestrator-transition-decision/v1"
            or d.get("workflow_id")!=workflow
            or any(d.get(key)!=entry.get(key) for key in ("from_state","event","to_state","guard"))
            or not isinstance(d.get("rationale"),str) or not d["rationale"].strip()
            or not isinstance(d.get("evidence"),list) or not d["evidence"]):
        reject_decision("Ordinary decision differs from transition or lacks actual guard evidence")
    if entry["event"]=="cancelled" or entry["to_state"]=="CANCELLED" or "cancel_confirmation" in d:
        reject_decision("Only the host cancel action can cancel")
    if "operational_blocker" in d:
        if (entry["from_state"] not in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","IMPLEMENTATION","TESTING")
                or entry["to_state"]!="BLOCKED"
                or not d["operational_blocker"] or d["operational_blocker"] not in d["evidence"]
                or any(d.get(key) is not None for key in ("admission_refusal","recovery_resolution","advisor_check","advisor_concern_ids","cancel_confirmation"))):
            reject_decision("Operational blocker requires original resumable BLOCKED route and exclusive diagnostic evidence")
    if "advisor_decision" in d:
        if (entry["from_state"] != "CODE_REVIEW" or entry["event"] != "review_accepted"
                or entry["to_state"] != "COMPLETED" or not d["advisor_decision"]
                or d["advisor_decision"] not in d["evidence"]
                or any(d.get(k) is not None for k in ("cancel_confirmation", "operational_blocker",
                    "admission_refusal", "recovery_resolution", "advisor_check", "advisor_concern_ids"))):
            reject_decision("Advisor completion decision is exclusive to review_accepted completion")
    if "failure_scope" in d:
        scope=d["failure_scope"]
        if (entry["from_state"],entry["event"],entry["to_state"])!=("TESTING","production_failure","IMPLEMENTATION"):
            reject_decision("Failure scope applies only to a production failure returning to IMPLEMENTATION")
        if (not isinstance(scope,dict) or set(scope)!={"resolution","intent","projection_digest","unit_ids"}
                or any(scope[key] not in d["evidence"] for key in ("resolution","intent"))
                or not isinstance(scope["projection_digest"],str)
                or not re.fullmatch(r"[0-9a-f]{64}",scope["projection_digest"])
                or not isinstance(scope["unit_ids"],list) or not scope["unit_ids"]
                or any(not isinstance(uid,str) for uid in scope["unit_ids"])
                or scope["unit_ids"]!=sorted(set(scope["unit_ids"]))):
            reject_decision("Failure scope requires cited resolution and intent, the projection digest and sorted distinct unit IDs")
    if "completion" in d:
        reject_decision("completion belongs to the transition request, not the ordinary decision")
    if entry["to_state"]!="PLAN_REVIEW":
        if "plan_check" in d:
            reject_decision("decision.plan_check is permitted only on entry to PLAN_REVIEW")
    elif strict and (not d.get("plan_check") or d["plan_check"] not in d["evidence"]):
        reject_decision("Entering PLAN_REVIEW requires the mandatory preapproval plan check")


BLOCKED_EVENTS={"PREPARE_CODEBASE":"preparation_blocked",
                "PRE_IMPLEMENT_TESTING":"pre_testing_blocked",
                "IMPLEMENTATION":"blocked","REMEDIATION":"blocked",
                "TESTING":"testing_blocked","CODE_REVIEW":"blocked"}


def verify_blocked_route(source,event,target,blocker):
    """Non-delivery evidence (admission refusal, operational blocker)
    may take only the source stage's own BLOCKED edge, with a recorded blocker that
    resumes exactly that stage."""
    if (target!="BLOCKED" or event!=BLOCKED_EVENTS.get(source) or not isinstance(blocker,dict)
            or blocker.get("resume_target")!=source or not isinstance(blocker.get("reason"),str)
            or not blocker["reason"].strip()):
        raise CheckError("core_return_rejection_invalid",
                         "Rejected return requires exact original BLOCKED route and recorded blocker")


def verify_operational_blocker(root,workflow,decision,history,intent,resolutions,source_sha,blocker):
    """Bind a recorded operational observation to the exact settled frontier.

    This is cooperating orchestrator evidence, not independent attestation of
    an external failure or permission to charge/exempt an execution attempt.
    """
    verify_blocked_route(decision["from_state"],decision["event"],decision["to_state"],blocker)
    value=pointer(root,workflow,decision["operational_blocker"])
    expected={"contract":"knowledge-core-operational-blocker/v1","workflow_id":workflow,
              "from_state":decision["from_state"],"classification":"environment_or_tooling",
              "reason":blocker["reason"],"state_sha256":source_sha,
              "history_digest":canonical_digest(history),"intent":intent,
              "boundary_history_digest":canonical_digest(resolutions)}
    if (not isinstance(source_sha,str) or not re.fullmatch(r"[0-9a-f]{64}",source_sha)
            or not isinstance(value,dict) or set(value)!=set(expected)|{"diagnostic"}
            or any(value.get(key)!=item for key,item in expected.items())
            or value.get("diagnostic")==decision["operational_blocker"]
            or value.get("diagnostic") not in decision["evidence"]
            or not pointer(root,workflow,value["diagnostic"],json=False).strip()):
        reject_decision("Operational blocker differs from exact idle frontier or lacks diagnostic")
    return value


MISSING_KNOWLEDGE_EDGE=("CODE_REVIEW","findings_found","REMEDIATION")


def verify_missing_knowledge(root,workflow,decision,value):
    """Sorted documents that an accepted review left missing, proved by its pinned `complete` receipt.

    `value` holds the `completion`, `resolution`, `intent` and `plan_check` pointers of the edge. This is
    the only edge that applies an accepted review as findings; the reviewer's own return stays unchanged.
    Paths come from the approved declaration, never from the wording of a finding.
    """
    completion,ref=value["completion"],value.get("resolution")
    if ((decision["from_state"],decision["event"],decision["to_state"])!=MISSING_KNOWLEDGE_EDGE
            or any(key in decision for key in ("advisor_check","advisor_concern_ids","advisor_decision","recovery_resolution"))
            or completion not in decision["evidence"] or ref not in decision["evidence"]):
        reject_decision("Missing knowledge reopens only CODE_REVIEW to REMEDIATION, citing its receipt and the final review resolution")
    def read(item):
        return pointer(root,workflow,item)
    receipt,resolution,intent,plan=read(completion),read(ref),read(value["intent"]),read(value["plan_check"])
    boundary=read(resolution["boundary"])
    if (boundary.get("contract")!=REVIEW or resolution.get("outcome")!="accepted"
            or boundary.get("intent_digest")!=value["intent"]["sha256"]
            or plan.get("plan_digest")!=intent["plan_digest"]
            or plan.get("scope_check")!={"ref":intent["scope_check_ref"],"sha256":intent["scope_check_digest"]}):
        reject_decision("Missing knowledge requires the accepted review of the bound intent and plan")
    readiness=read(boundary["readiness"])
    expected={"reconcile_contract":RECONCILE_CONTRACT,"runtime_gate":"knowledge-runtime-gate/v1",
              "phase":"complete","workflow_id":workflow,"intent_digest":value["intent"]["sha256"],
              "enabled":True,"outcome":"failed","transition_authorized":False,
              "review_boundary":resolution["boundary"],"review_cycle":resolution["completed_review_cycle"],
              "review_report_sha256":resolution["review_report"]["sha256"],
              "latest_result_sha256":boundary["latest_result_sha256"],
              **{key:readiness.get(key) for key in ("snapshot_digest","changed_paths","registry_digest","actual_registry")}}
    findings=receipt.get("findings")
    if (any(receipt.get(key)!=item for key,item in expected.items())
            or not isinstance(findings,list) or not findings):
        reject_decision("Missing-knowledge receipt differs from the final reconciliation of the accepted review")
    targets,changes=intent["declaration"]["targets"],intent["declaration"]["changes"]
    paths=set()
    for item in findings:
        code,cap=item.get("code"),item.get("capability")
        owed=(INDEX if code in INDEX_OBLIGATIONS and cap in changes
              else targets[cap]["doc"] if code in DOC_OBLIGATIONS and cap in targets else None)
        if owed is None or item.get("path")!=owed or not item.get("detail"):
            reject_decision("Missing-knowledge finding differs from the approved declaration")
        paths.add(owed)
    return sorted(paths)


def verify_failure_scope(state,decision,plan):
    """Direct repair scope of the current production failure (contract effective-work).

    The declared units must be completed units of the aggregate that entered the failed test, under
    the same intent and projection. The host proves identity and membership; which units the failure
    affects stays the orchestrator's recorded judgment.
    """
    from knowledge_execution_units import implementation_exit
    scope=decision["failure_scope"]
    k=state["execution"]["project_knowledge"]
    digest=plan["execution_unit_projection"]["units_digest"]
    entry=implementation_exit(state["history"])
    if entry is None:
        reject_decision("Failure scope requires explicit units and their implementation exit")
    aggregate=entry["execution_unit_aggregate"]
    if (scope["resolution"]!=k["boundary_history"][-1] or scope["intent"]!=k["intent"]
            or entry["intent"]!=k["intent"] or scope["projection_digest"]!=digest
            or aggregate["projection_digest"]!=digest
            or not set(scope["unit_ids"])<=set(aggregate["unit_receipts"])):
        reject_decision("Failure scope differs from the failed test, its intent or the completed implementation aggregate")


def transition_edge(root,state,event,target):
    """Select exactly one edge from the authoritative model, never caller guard text."""
    states,edges=model(root,state["workflow_name"])
    matches=[edge for edge in edges if (edge[0],edge[1],edge[3])==(state["current_state"],event,target)]
    if len(matches)!=1:
        reject("Event/target not uniquely defined in authoritative state model")
    return states,matches[0][2]


def build_decision(root,state,event,target,fields):
    """Return a draft from explicit orchestrator evidence; no semantic decision or approval."""
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Decision draft requires a live staged v6 delivery workflow")
    _retired_refusal(state["execution"]["project_knowledge"])
    _,guard=transition_edge(root,state,event,target)
    allowed={"rationale","evidence","plan_check","approval_ref","advisor_check",
             "advisor_concern_ids","advisor_decision","recovery_resolution","admission_refusal","entry_sequence","operational_blocker","failure_scope"}
    if not isinstance(fields,dict) or set(fields)-allowed:
        reject("Decision draft requires explicit ordinary fields, not identity or completion overrides")
    if "advisor_decision" in fields and (state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")!="advisor-completion/v1":
        reject("Advisor completion decision requires fresh creation-pinned A enrollment")
    decision={**copy.deepcopy(fields),"contract":"orchestrator-transition-decision/v1",
              "workflow_id":state["workflow_id"],"from_state":state["current_state"],
              "event":event,"to_state":target,"guard":guard}
    validate_decision(decision,state["workflow_id"],decision,strict=default_live_enabled())
    for ref in decision["evidence"]:
        pointer(root,state["workflow_id"],ref,json=False)
    if "explicit_user" in guard:
        ref_key,status_key={"DESIGN_REVIEW":("design_approval_ref","status"),
                            "REMEDIATION_APPROVAL":("remediation_approval_ref","remediation_status")
                           }.get(state["current_state"],("knowledge_approval_ref","status"))
        approval=state["approval"]
        if (approval.get(status_key) not in ("approved","granted") or not decision.get("approval_ref")
                or decision["approval_ref"]!=approval.get(ref_key)):
            reject("Decision draft requires caller-supplied recorded approval identity")
        if state["current_state"] in ("PLAN_REVIEW","REMEDIATION_APPROVAL") and event=="approved":
            check=state["execution"]["project_knowledge"].get("plan_check")
            if not check or check not in decision["evidence"]:
                reject("Decision draft requires explicit bound plan-check evidence")
    return decision


def _retired_refusal(k):
    try:
        reject_retired_knowledge(k)
    except ValueError as exc:
        reject(str(exc))


def settled_frontier(root,state):
    """Shared idle-stop precondition; never settle, redispatch or release here."""
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    if any(k.get(key) for key in ("outstanding_boundary","expected_review","dispatch_claim")):
        reject("Idle stop requires settled core work")
    worktree.require_parent_idle(root,workflow)
    return digest_bytes(evidence_bytes(root,f".agents/orchestration/runtime/{workflow}.json"))


def implementation_exit_aggregate(root,state):
    """Live mandatory-unit gate for implementation exit; reuse-only paths are reconciled once more."""
    from knowledge_execution_units import aggregate, current_projection, reuse_only_paths
    k=state["execution"]["project_knowledge"]
    workflow=state["workflow_id"]
    plan=current_projection(root,state)
    proof=aggregate(root,state,plan,closed(root,workflow,k),k["intent"]["sha256"])
    if proof is not None and reuse_only_paths(plan):
        from knowledge_core import reconcile
        current_k,intent,current_workflow=context(root,state)
        reconcile(root,current_workflow,current_k,intent,"preflight",state=state)
    return proof


def proposal(root, state, request, *, audit=None):
    if audit is None:
        audit={}
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Only live staged v6 delivery can publish")
    k = state["execution"]["project_knowledge"]
    _retired_refusal(k)
    workflow = state["workflow_id"]
    from advisor_reconciliation_runtime import enrollment_errors
    advisor_issues = enrollment_errors(root, state)
    if advisor_issues:
        reject("; ".join(advisor_issues))
    if any(k.get(key) for key in ("outstanding_boundary", "expected_review", "dispatch_claim")):
        reject("Resolve outstanding core work before transition")
    worktree.require_parent_idle(root,workflow)
    source = state["current_state"]
    from knowledge_request_validation import validate_request
    validate_request("transition-publish",request)
    event, target = request["event"], request["target"]
    missing_knowledge = target != "COMPLETED" and "completion" in request
    if missing_knowledge and source != "CODE_REVIEW":
        reject("Missing-knowledge evidence applies only to CODE_REVIEW")
    if target not in ("BLOCKED","CANCELLED"):
        # Design §4.4: debt or a pending integrated return blocks every forward move, so a
        # direct or preflight proposal never approves what the publisher refuses.
        require_progress(root,state)
    if target == "BLOCKED" and (not isinstance(state["execution"].get("blocker"), dict)
            or state["execution"]["blocker"].get("resume_target") != source):
        reject("Record execution.blocker with ordinary-publish before BLOCKED publication")
    states,guard=transition_edge(root,state,event,target)
    decision = pointer(root, workflow, request["decision"])
    # A decision is the actual orchestrator's recorded ordinary evaluation,
    # never a result-checker pass or a generic guard_satisfied boolean.
    validate_decision(decision,workflow,
                      {"from_state":source,"event":event,"to_state":target,"guard":guard},
                      strict=default_live_enabled())
    if "advisor_decision" in decision and (state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")!="advisor-completion/v1":
        reject("Advisor completion decision cannot grant new legacy authority")
    for ref in decision["evidence"]:
        pointer(root, workflow, ref, json=False)
    # Kept on the new entry: what later work needs and no boundary, resolution or publication already holds.
    facts = ({key: k[key] for key in ("intent", "plan_check") if k.get(key)}
             if source in CORE or event in ("approved", "plan_revision_ready") else {})
    if default_live_enabled() and target=="PLAN_REVIEW":
        # The user must see the exact reviewed declaration/scope, not a
        # prospective check produced after their approval.
        from knowledge_activation import plan_check
        reviewed=decision.get("plan_check")
        if not reviewed or reviewed not in decision["evidence"]:
            reject("Entering PLAN_REVIEW requires the successful preapproval plan check")
        receipt=pointer(root,workflow,reviewed)
        from knowledge_plan_contract import plan_request
        actual=plan_check(root,state,plan_request(receipt),retained_receipt=receipt)
        if (receipt!=actual or receipt.get("findings")!=[] or receipt.get("outcome") not in PASS
                or receipt.get("plan_ref")!=state["artifacts"].get("implementation_plan")):
            reject("Preapproval plan check differs from current reviewed plan")
    if default_live_enabled() and source=="PLAN_REVIEW" and event=="approved":
        last=state.get("history",[])[-1:]
        if not last or last[0].get("to_state")!="PLAN_REVIEW":
            reject("Approval requires an actual checked plan-review entry")
        # A successor rewind into review cites no checked plan: its basis went stale (§5.4).
        if not last[0].get("ordinary_decision"):
            reject("Approval after a successor rewind requires a freshly checked plan-review entry")
        original=pointer(root,workflow,last[0]["ordinary_decision"])
        if original.get("plan_check")!=k.get("plan_check") or not k.get("plan_check"):
            reject("Bound approval must use the exact plan check presented for review")
    if source in ("PLAN_REVIEW","REMEDIATION_APPROVAL") and event=="approved" and k.get("intent"):
        # A baseline first published in this phase is withdrawn without a rewind.
        from knowledge_activation import require_effective_baseline
        intent=pointer(root,workflow,k["intent"])
        require_effective_baseline(root,state,{"ref":intent["baseline_ref"],"sha256":intent["baseline_digest"]})
    if "explicit_user" in guard:
        approval = state["approval"]
        ref_key, status_key = {
            "DESIGN_REVIEW": ("design_approval_ref","status"),
            "PLAN_REVIEW": ("knowledge_approval_ref","status"),
            "REMEDIATION_APPROVAL": ("remediation_approval_ref","remediation_status"),
        }.get(source, ("knowledge_approval_ref","status"))
        if (approval.get(status_key) not in ("approved","granted")
                or not decision.get("approval_ref") or decision["approval_ref"] != approval.get(ref_key)):
            reject("Recorded stage-specific approval identity must match ordinary decision")
        if source in ("PLAN_REVIEW","REMEDIATION_APPROVAL") and event=="approved" and k.get("plan_check") not in decision["evidence"]:
            reject("Ordinary approval must reference the bound plan check")
    if source == "BLOCKED" and event.startswith("resume_"):
        blocker = state["execution"].get("blocker")
        if not isinstance(blocker, dict) or blocker.get("resume_target") != target:
            reject("Resume must match recorded blocker resume_target")
    if source == "TESTING" and event == "production_failure":
        expected_target = {"IMPLEMENTATION":"IMPLEMENTATION","REMEDIATION":"REMEDIATION",
                           "TEST_REMEDIATION":"REMEDIATION"}.get(state["testing"].get("source_state"))
        if target != expected_target:
            reject("Production failure route differs from testing source")
    if target in CORE:
        context(root, state)
    if source == "TESTING" and event == "production_failure":
        checked = pointer(root, workflow, k["plan_check"])
        if target == "IMPLEMENTATION" and checked.get("execution_unit_projection"):
            # Explicit units: only main's declared direct scope may reopen work (contract effective-work).
            if "failure_scope" not in decision:
                reject("Declare failure_scope: name the units the verified failure directly affects, or clarify first")
            verify_failure_scope(state,decision,checked)
            facts["failed_units"]=decision["failure_scope"]["unit_ids"]
        elif "failure_scope" in decision:
            reject("Failure scope requires explicit execution units; a default target already names its one work")
    if source=="PLAN_REVIEW" and event=="approved":
        from knowledge_stage_evidence import preparation_targets
        targets=preparation_targets(root,state)
        if bool(targets)!=(target=="PREPARE_CODEBASE"):
            reject("Approval route differs from current preparation declaration")
    pending_revision=k.get("direct_revision")
    if event=="plan_revision_ready" and target=="PRE_IMPLEMENT_TESTING":
        from knowledge_stage_evidence import preparation_targets
        if preparation_targets(root,state):
            reject("Direct revision cannot bypass required preparation")
        if pending_revision != {"decision":request["decision"],"intent":k["intent"],
                                "entry_sequence":len(state["history"])}:
            reject("Direct revision transition requires the exact decision used for rebind")
    elif pending_revision and target in CORE:
        reject("Pending direct revision cannot authorize another core entry")
    if source == "REMEDIATION_APPROVAL" and event == "approved":
        if target=="TESTING":
            from knowledge_execution_units import missing_knowledge_repair
            if missing_knowledge_repair(state) is not None:
                reject("Test-only remediation cannot replace an open missing-knowledge repair")
        approval=state["approval"]
        if approval.get("remediation_status") not in ("approved", "granted"):
            reject("Recorded remediation approval required")
        if default_live_enabled() and (not approval.get("remediation_plan_check")
                or approval["remediation_plan_check"]!=k.get("plan_check")
                or approval.get("remediation_approval_ref")!=approval.get("knowledge_approval_ref")):
            reject("Remediation approval must use the exact presented plan check")
    # CANCELLED is refused by request validation: only the host `cancel` action reaches it.
    if decision.get("operational_blocker") is not None:
        verify_operational_blocker(root,workflow,decision,state["history"],k.get("intent"),
                                   k.get("boundary_history",[]),settled_frontier(root,state),
                                   state["execution"].get("blocker"))
    elif source in CORE and decision.get("admission_refusal") is not None:
        from knowledge_recovery import verify_admission_refusal
        if decision.get("recovery_resolution") is not None or decision["admission_refusal"] not in decision["evidence"]:
            reject("Admission refusal cannot mix with recovery resolution and must be decision evidence")
        verify_blocked_route(source,event,target,state["execution"].get("blocker"))
        verify_admission_refusal(root,state,decision["admission_refusal"],decision,
                                 decision_pointer=request["decision"])
    elif source in CORE:
        if missing_knowledge:
            facts["missing_knowledge"]=verify_missing_knowledge(root,workflow,decision,{
                "completion":request["completion"],"resolution":(k.get("boundary_history") or [None])[-1],
                "intent":k["intent"],"plan_check":k["plan_check"]})
        advisor_route=source=="CODE_REVIEW" and event=="findings_found" and "advisor_check" in decision
        if advisor_route:
            advisor_routing(root,state,decision)
        recovery_ref=decision.get("recovery_resolution")
        if recovery_ref is not None:
            # A recovered attempt is not an ordinary agent return. Only the
            # existing stage-specific BLOCKED edge may consume this evidence.
            if target!="BLOCKED" or recovery_ref not in decision["evidence"] or not k.get("boundary_history") or recovery_ref!=k["boundary_history"][-1]:
                reject("Recovery decision requires latest resolved attempt and original BLOCKED edge")
            b,resolution=closed(root,workflow,k)[-1]
            from knowledge_execution_units import slot_arguments
            if (resolution["outcome"] not in ("not_started","not_delivered") or b["state"]!=source
                    or b["intent_digest"]!=k["intent"]["sha256"] or b["slot_id"]!=logical_slot(state,k["intent"]["sha256"],**slot_arguments(b))
                    or state["execution"].get("blocker",{}).get("resume_target")!=source):
                reject("Recovery BLOCKED decision differs from original logical slot or blocker")
        else:
            _, resolution = current_return(root, state, event, accepted_review=advisor_route or missing_knowledge)
        facts["resolution"]=k["boundary_history"][-1]
        if source=="IMPLEMENTATION" and target=="TESTING":
            proof=implementation_exit_aggregate(root,state)
            if proof is not None:
                facts["execution_unit_aggregate"]=proof
        if source=="PREPARE_CODEBASE" and event=="codebase_prepared":
            from knowledge_stage_evidence import verify_preparation
            dependencies=verify_preparation(root,state)
            receipt=pointer(root,workflow,resolution["receipt"])
            if receipt.get("stage_dependencies")!=dependencies:
                reject("Preparation dependencies changed since resolution")
        advisor_profile=(state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")
        if source=="CODE_REVIEW" and event in ("review_accepted","findings_found") and not advisor_route:
            if not (advisor_profile=="advisor-completion/v1" and event=="review_accepted" and target=="COMPLETED"):
                verify_advisor_after_review(root,state,allow_outstanding=event=="findings_found")
        if source=="CODE_REVIEW" and event=="blocked" and "completed_review_cycle" in resolution:
            verify_advisor_after_review(root,state,allow_outstanding=True)
        if source in ("PRE_IMPLEMENT_TESTING","TESTING") and (
                resolution["outcome"]=="accepted" or "tester_report" in resolution):
            receipt=pointer(root,workflow,resolution["receipt"])
            delivered=delivered_report(root,state,event)
            from knowledge_stage_evidence import tester_plan,dependent_evidence,validate_tester_delivery
            if (resolution["outcome"]=="accepted"
                    and "delivery_dependencies" not in state["execution"]["dispatch_return"]):
                dependencies=dependent_evidence(root,state)
            else:
                dependencies=validate_tester_delivery(root,state,pointer(root,workflow,delivered,json=False),event=event)
            if (receipt.get("tester_delivery")!=delivered or receipt.get("tester_plan")!=tester_plan(root,state)
                    or receipt.get("stage_dependencies")!=dependencies):
                reject("Tester evidence differs from accepted resolution")
        if target == "COMPLETED" and resolution["outcome"] != "accepted":
            reject("Failed resolution cannot authorize completion")
    elif decision.get("recovery_resolution") is not None:
        reject("Only an original core stage may consume recovery resolution")
    result = copy.deepcopy(state)
    if event=="plan_revision_ready" and target=="PRE_IMPLEMENT_TESTING":
        result["execution"]["project_knowledge"].pop("direct_revision",None)
    if target == "COMPLETED" or missing_knowledge:
        # One final reconciliation decides both ways: only a pass completes, only a failure reopens.
        settled_frontier(root,state)
        receipt = complete(root,state)
        if (not same_reconciliation(receipt, pointer(root,workflow,request["completion"]))
                or (receipt.get("outcome") in PASS) == missing_knowledge):
            reject("Current completion evidence differs or does not support this transition")
    if target == "COMPLETED":
        result["execution"]["project_knowledge"]["completion"] = request["completion"]
        if (state["execution"].get("advisor_reconciliation") or {}).get("completion_profile")=="advisor-completion/v1":
            from advisor_reconciliation_runtime import prepare_completion
            projection, observed = prepare_completion(root,state,decision)
            result["execution"]["advisor_reconciliation"].update(projection)
            audit["advisor_assessment"] = observed
    agent, approval_required, terminal = states[target]
    result.update(previous_state=source,current_state=target,active_agent=agent,
                  status={"COMPLETED":"completed","CANCELLED":"cancelled","DEFERRED":"deferred","BLOCKED":"blocked"}.get(target,"running"))
    result["approval"]["required"] = approval_required
    if approval_required:
        if target=="REMEDIATION_APPROVAL":
            result["approval"]["remediation_status"]="pending"
            if default_live_enabled():
                result["approval"].pop("remediation_plan_check",None)
        else:
            result["approval"]["status"]="pending"
    if target == "PRE_IMPLEMENT_TESTING" and source != "BLOCKED":
        result["testing"]["pre_implementation"].update(status="not_started",source_state="implementation")
    if target=="BLOCKED":
        blocker=state["execution"].get("blocker")
        if not isinstance(blocker,dict) or not blocker.get("resume_target"):
            reject("Blocked transition requires recorded blocker and resume_target")
    if source == "BLOCKED" and event.startswith("resume_"):
        result["execution"]["blocker"] = None
    if source == "PRE_IMPLEMENT_TESTING" and event == "pre_testing_blocked":
        result["testing"]["pre_implementation"]["status"] = "blocked"
    if source == "PRE_IMPLEMENT_TESTING" and event == "baseline_ready":
        from knowledge_execution_units import require_pre_aggregate, pre_exit_proof
        require_pre_aggregate(root, state)
        skips = pre_exit_proof(root, state)
        if skips:
            facts["pre_skips"] = skips
        result["testing"]["pre_implementation"]["status"] = "baseline_ready"
    if target == "TESTING" and source in ("IMPLEMENTATION","REMEDIATION"):
        result["testing"]["source_state"] = source
    elif target == "TESTING" and source in ("CODE_REVIEW","REMEDIATION_APPROVAL"):
        result["testing"]["source_state"] = "TEST_REMEDIATION"
    if target=="TESTING" and source!="BLOCKED":
        result["testing"]["cycle"]+=1
    if source == "TESTING":
        result["testing"]["last_result"] = "passed" if event == "tests_passed" else (
            "blocked" if event == "testing_blocked" else "failed")
    stamp = datetime.now(timezone.utc).isoformat()
    result["metadata"]["updated_at"] = stamp
    result["history"].append({"sequence":len(result["history"])+1,"from_state":source,"event":event,
        "guard":guard,"to_state":target,"at":stamp,"ordinary_decision":request["decision"],**facts})
    return result


REWIND_EVENT="successor-rewind"


def successor_rewind(root, state, target, successor):
    """Host `successor-rewind` (design §5.4): move `state` in place to `target` for one correction.

    Only the successor handler calls this, under its state lock and after it proved the frontier
    closed. The entry cites the successor record instead of an ordinary decision. An
    approval phase returns to pending because its basis went stale; nothing is redispatched.
    Only schema and model are checked: the withdrawn payload may be unreadable, and the next
    operation judges the evidence it uses.
    """
    states,_=model(root,state["workflow_name"])
    if target not in states or target in TERMINAL or state["current_state"] in TERMINAL:
        reject("Successor rewind needs a live workflow and a non-terminal model phase")
    source=state["current_state"]
    agent,approval_required,_=states[target]
    state.update(previous_state=source,current_state=target,active_agent=agent,status="running")
    state["approval"]["required"]=approval_required
    if approval_required:
        if target=="REMEDIATION_APPROVAL":
            state["approval"]["remediation_status"]="pending"
        else:
            state["approval"]["status"]="pending"
    if target=="PRE_IMPLEMENT_TESTING":
        state["testing"]["pre_implementation"].update(status="not_started",source_state="implementation")
    stamp=datetime.now(timezone.utc).isoformat()
    state["metadata"]["updated_at"]=stamp
    state["history"].append({"sequence":len(state["history"])+1,"from_state":source,"event":REWIND_EVENT,
                             "guard":"host","to_state":target,"at":stamp,"successor":dict(successor)})
    validate(root,state,root/f".agents/orchestration/runtime/{state['workflow_id']}.json",knowledge=False)


def host_cancel(root, state, record):
    """Record the user-consented host edge without validating the damaged prefix."""
    from knowledge_operations import HOST_CANCEL_EVENT
    if state["current_state"] in TERMINAL:
        reject("Cancellation needs a live workflow")
    states,guard=transition_edge(root,state,HOST_CANCEL_EVENT,"CANCELLED")
    source=state["current_state"]
    agent,approval_required,_=states["CANCELLED"]
    state.update(previous_state=source,current_state="CANCELLED",active_agent=agent,status="cancelled")
    for field in ("approval", "metadata"):
        if not isinstance(state.get(field), dict):
            state[field]={}
    state["approval"]["required"]=approval_required
    stamp=datetime.now(timezone.utc).isoformat()
    state["metadata"]["updated_at"]=stamp
    if not isinstance(state.get("history"), list):
        # The cancel record retains the unreadable original; this edge certifies only cancellation.
        state["history"]=[]
    state["history"].append({"sequence":len(state["history"])+1,"from_state":source,"event":HOST_CANCEL_EVENT,
                             "guard":guard,"to_state":"CANCELLED","at":stamp,"cancel":dict(record),
                             "user_decision_ref":dict(pointer(root,state["workflow_id"],record)["user_decision_ref"])})


def decision_facts(root, state, request):
    """Publication facts of a transition: its request pointers, then the evidence its decision cites.

    The decision record is the first publication to recognize evidence sealed outside the log
    (design §4.5), so a later reference of the same pointer is a use the cutoff can stale.
    """
    from knowledge_projection import request_facts
    decision=pointer(root,state["workflow_id"],request["decision"])
    return request_facts(request)+request_facts(decision)


def ordinary_update(root,state,request):
    """Same-state ordinary evidence publication, not a transition escape hatch."""
    if not requires_default(state) or state["current_state"] in TERMINAL:
        reject("Only live staged v6 delivery can update ordinary evidence")
    workflow=state["workflow_id"]
    from knowledge_request_validation import validate_request
    validate_request("ordinary-publish",request)
    updated=pointer(root,workflow,request["candidate"])
    if state["current_state"] in ("PLAN_REVIEW", "REMEDIATION_APPROVAL"):
        from knowledge_plan_controls import PLAN_SLOTS
        if any(state["artifacts"].get(slot) != updated["artifacts"].get(slot) for slot in PLAN_SLOTS):
            reject("Present a new planning package for review before changing its artifact slots")
    allowed={"request","artifacts","approval","testing","execution","metadata",
             "quick_update","bug","design","analysis","planning"}
    if any(state.get(key)!=updated.get(key) for key in set(state)|set(updated) if key not in allowed):
        reject("Ordinary update cannot change runtime identity, state, status, or history")
    if state.get("planning")!=updated.get("planning") and (state["workflow_name"]!="wf_bug_resolving"
            or state["current_state"] not in ("COMPLEXITY_ASSESSMENT","QUICK_FIX_PLANNING","FIX_PLANNING")):
        reject("Bug planning classification may change only in its planning states")
    old=state["execution"]
    new=updated["execution"]
    for key in ("project_knowledge","stage_clock","dispatch_return","advisor_reconciliation","review_cycle","max_review_cycles","retry_count"):
        if old.get(key)!=new.get(key):
            reject("Ordinary update cannot replace independently owned execution block: "+key)
    for key in ("cycle","max_cycles","source_state"):
        if state["testing"].get(key)!=updated["testing"].get(key):
            reject("Ordinary update cannot change testing source, testing cycle or budget")
    k=old["project_knowledge"]
    _retired_refusal(k)
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if active:
        boundary=pointer(root,workflow,active)
        if matches(updated,boundary["dispatch_id"])!=matches(state,boundary["dispatch_id"]):
            reject("Core return must be indexed only by finalize-return")
        if state.get("artifacts")!=updated.get("artifacts"):
            from knowledge_stage_evidence import verify_stage_artifact_update
            verify_stage_artifact_update(root,state,updated,pointer(root,workflow,active))
        for key in ("approval","testing","request","planning"):
            if state.get(key)!=updated.get(key):
                reject("Outstanding dispatch prevents changing "+key)
        if old!=new:
            reject("Outstanding dispatch prevents ordinary execution mutation")
    # Updating approval outside plan/approval states would rewrite current authority.
    if state["approval"]!=updated["approval"] and state["current_state"] not in (
            "PLAN_REVIEW","PLANNING","QUICK_PLANNING","QUICK_FIX_PLANNING","FIX_PLANNING",
            "REMEDIATION_APPROVAL","DESIGN_REVIEW"):
        reject("Approval change outside planning/approval stage")
    if default_live_enabled():
        old_approval,new_approval=state["approval"],updated["approval"]
        old_check=old_approval.get("remediation_plan_check")
        new_check=new_approval.get("remediation_plan_check")
        in_remediation=state["current_state"]=="REMEDIATION_APPROVAL"
        if old_check!=new_check:
            if (not in_remediation or old_approval.get("remediation_status")!="pending"
                    or new_approval.get("remediation_status")!="pending" or not new_check):
                reject("Record the remediation plan check while approval is pending")
            verify_remediation_plan(root,updated,new_check)
        if in_remediation and new_approval.get("remediation_status") in ("approved","granted"):
            if (not old_check or old_check!=new_check
                    or not new_approval.get("remediation_approval_ref")
                    or new_approval["remediation_approval_ref"]!=new_approval.get("knowledge_approval_ref")):
                reject("Remediation approval requires a previously presented plan check and matching approval identity")
            # Check against the old intent only before its replacement is bound.
            if new_approval!=old_approval:
                verify_remediation_plan(root,updated,new_check)
    return updated


def verify_remediation_plan(root,state,ref):
    from knowledge_activation import plan_check
    receipt=pointer(root,state["workflow_id"],ref)
    from knowledge_plan_contract import plan_request
    actual=plan_check(root,state,plan_request(receipt),retained_receipt=receipt)
    if (receipt!=actual or receipt.get("findings")!=[] or receipt.get("outcome") not in PASS
            or receipt.get("plan_ref")!=state["artifacts"].get("implementation_plan")):
        reject("Presented remediation plan check differs from current plan")


def _retry_preimage(root, ref, original, seen, conflict, *, update):
    """Conservative same-invocation equivalence; never merge arbitrary state."""
    latest=evidence_bytes(root,ref)
    sha=digest_bytes(latest)
    if sha in seen or sha!=conflict.observed_state_sha256:
        conflict.publication_retry_stop="no_progress_or_unobserved_change"
        raise conflict
    before=strict_json(original,ref,"candidate_transition_invalid")
    after=strict_json(latest,ref,"candidate_transition_invalid")
    # Only transition regenerates its own timestamp. An ordinary candidate
    # is immutable, so even a timestamp-only concurrent change must hold.
    if not update and isinstance(before.get("metadata"),dict) and isinstance(after.get("metadata"),dict):
        if "updated_at" in before["metadata"] and "updated_at" in after["metadata"]:
            before["metadata"]["updated_at"]=after["metadata"]["updated_at"]
    if canonical_bytes(before)!=canonical_bytes(after):
        conflict.publication_retry_stop="operation_preimage_changed"
        raise conflict
    return sha


def publish(root, ref, expected, request, *, update=False, _source_raw=None, _request_snapshot=None):
    """One publication attempt; classify CAS refusal without minting retry credit.

    C02's preimage check remains useful, but the existing immutable publication
    rejection records do not bind an exact logical operation and all attempts
    across calls/crashes. Even an equivalent fresh preimage cannot establish
    remaining budget or previous commit status. Hold until durable proof is
    available; no new persisted identity, automatic rebase, or dispatch.
    """
    from knowledge_operations import require_publication
    require_publication(root, ref, expected, "ordinary-publish" if update else "transition-publish", request)
    try:
        try:
            original=read_expected_state(root,ref,expected) if _source_raw is None else _source_raw
        except StateConflictError as conflict:
            conflict.publication_retry_stop="original_preimage_unavailable"
            raise
        if digest_bytes(original)!=expected:
            reject("Publication preimage does not match expected state digest")
        request=copy.deepcopy(request)
        try:
            return _publish(root,ref,expected,request,update=update)
        except StateConflictError as conflict:
            if getattr(conflict,"committed_state_sha256",None) or not getattr(conflict,"publication_precommit",False):
                conflict.publication_retry_stop="unproved_precommit"
                raise
            if _request_snapshot is not None:
                evidence_bytes(root,*_request_snapshot)
            # No-progress and semantic-drift checks are read-only, and retain
            # the original refusal. Never advance expected from this result.
            _retry_preimage(root,ref,original,{expected},conflict,update=update)
            conflict.publication_retry_stop="durable_retry_budget_unverified"
            raise
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as error:
        # Invocation-local telemetry, not a reset of the logical operation's
        # durable retry accounting or an assertion of unused retry credit.
        error.publication_retry_count=0
        from knowledge_recovery import attach_publication_failure
        attach_publication_failure(root,ref,expected,"ordinary-publish" if update else "transition-publish",error)
        raise


@observe_state_commit
def _publish(root, ref, expected, request, *, update=False):
    from knowledge_operations import require_publication
    require_publication(root, ref, expected, "ordinary-publish" if update else "transition-publish", request)
    boundary="read"
    try:
        state = strict_json(read_expected_state(root,ref,expected),ref,"candidate_transition_invalid")
        workflow = state["workflow_id"]
        if ref != f".agents/orchestration/runtime/{workflow}.json":
            reject("Expected canonical runtime state")
        ignored_runtime_ref(root,workflow,ref)
        target = root / ref
        boundary="lock"
        from advisor_reconciliation_runtime import completion_fence
        with state_lock(target,expected), completion_fence(root,state,request,update=update):
            boundary="validation"
            validate(root,state,target)
            audit={}
            updated = ordinary_update(root,state,request) if update else proposal(root,state,request,audit=audit)
            validate(root,updated,target)
            from knowledge_operations import link_result
            result = {"outcome": "ordinary_updated" if update else "transition_published",
                      "current_state": updated["current_state"], "transition_authorized": False}
            if not update and updated["current_state"] == "TESTING" and state["current_state"] != "BLOCKED":
                result.update(ceiling_warnings(updated))
            if update and updated["approval"] != state["approval"]:
                from knowledge_operations import publish_approval
                expected = publish_approval(root, updated, expected, result)
            link_result(root, updated, result, facts=None if update else decision_facts(root, state, request))
            committed_bytes=canonical_bytes(updated)
            staged = _temporary(target.parent,committed_bytes)
            try:
                # RT32: state CAS alone cannot detect live unit evidence drift.
                # Revalidate the original stage against the exact staged proof
                # under the existing publication lock, before state replacement.
                aggregate_proof=None if update else updated["history"][-1].get("execution_unit_aggregate")
                if aggregate_proof is not None:
                    worktree.require_parent_idle(root,workflow)
                    if implementation_exit_aggregate(root,state)!=aggregate_proof:
                        reject("Implementation exit aggregate changed before CAS")
                if audit.get("advisor_assessment"):
                    from advisor_reconciliation_runtime import verify_live_completion
                    verify_live_completion(root,state,updated["execution"]["advisor_reconciliation"],audit["advisor_assessment"])
                if not update and "completion" in request:
                    # The final report may have changed since `complete` read it.
                    pointer(root,workflow,state["execution"]["dispatch_return"]["delivered_report"],json=False)
                boundary="replace"
                replace_locked(staged,target,expected)
                boundary="cleanup"
                _sync_dir(target.parent)
            finally:
                staged.unlink(missing_ok=True)
            return {**result, "state_sha256":digest_bytes(committed_bytes),"publication_status":"committed"}
    except StateConflictError as conflict:
        # Only the shared CAS checks at read, lock entry or pre-replacement
        # may establish a pre-commit refusal. A validator or cleanup error
        # never enables replay. Cleanup failure masks the conflict and holds.
        conflict.publication_precommit=(boundary in ("read","lock","replace")
                                       and conflict.expected_state_sha256==expected)
        raise
