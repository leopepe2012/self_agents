"""Staged v6 core boundary primitives; orchestrator-owned evidence, not native attestation.

All operations return proposed state fragments. The caller must persist with a
single-writer compare-and-replace before dispatch or transition. No child is run.
"""
from __future__ import annotations

import argparse
import copy
import re

from check_knowledge_targets import (
    CheckError, canonical_digest, capture_v2_baseline, changed_paths_v2,
    digest_bytes, evidence_bytes, evidence_json, evidence_membership_pass, ignored_runtime_ref, load_intent,
    live_observation, no_classification, reconcile_intent, scope_matches_intent, strict_v6_git_boundary, strict_json,
)
from knowledge_bootstrap import verify_default_policy
import knowledge_worktree as worktree
from workflow_definition import requires_default, TERMINAL, b3_profile, harness_profile, s_profile
from check_result_contract import build_report, dispatch_problems, extract_payload, registry_problems, match_row, Refusal

MUTATION = "knowledge-core-boundary/v1"
REVIEW = "knowledge-core-review-boundary/v1"
RESOLUTION = "knowledge-core-resolution/v1"
ROLES = {"PREPARE_CODEBASE": "implementer", "PRE_IMPLEMENT_TESTING": "tester",
         "IMPLEMENTATION": "implementer", "TESTING": "tester", "REMEDIATION": "implementer"}
PASS = {"passed", "enabled_no_capture_required", "not_enabled"}
PREFIX = ".agents/orchestration/runtime/"


def reject(message):
    raise CheckError("core_boundary_invalid", message)


def check_pointer_identity(root, workflow, value, *, historical=False):
    """Check pointer shape and ownership/path admission, not content integrity."""
    if (not isinstance(value, dict) or set(value) != {"ref", "sha256"}
            or not isinstance(value["ref"], str) or not isinstance(value["sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", value["sha256"])
            or not value["ref"].startswith(PREFIX + workflow + "-evidence/")):
        reject("Invalid immutable workflow evidence pointer")
    if not historical:
        ignored_runtime_ref(root, workflow, value["ref"])


def pointer(root, workflow, value, *, json=True, historical=False):
    check_pointer_identity(root, workflow, value, historical=historical)
    return (evidence_json if json else evidence_bytes)(root, value["ref"], value["sha256"])


def approved_scope(state):
    approval = state.get("approval")
    if not isinstance(approval, dict):
        reject("Missing ordinary approval")
    paths = set()
    for key in ("approved_scope", "approved_verification_scope",
                "approved_remediation_scope", "approved_remediation_verification_scope"):
        values = approval.get(key, [])
        if not isinstance(values, list) or not all(isinstance(p, str) and p for p in values):
            reject("Expected exact approved path list: " + key)
        paths.update(values)
    return paths


def context(root, state):
    if not requires_default(state) or state.get("current_state") in TERMINAL:
        reject("Core operation requires live v6 delivery candidate")
    policy = verify_default_policy(root, state)
    k = state["execution"]["project_knowledge"]
    from workflow_definition import require_profile_writer
    require_profile_writer(k)
    if "native_guard" in k or "native_adoption_ref" in k:
        reject("Core/native boundary owners must remain separate")
    if k.get("plan_control_window"):
        reject("Outstanding planner window blocks core operation")
    workflow = state["workflow_id"]
    if not isinstance(k.get("results"), list):
        reject("Missing ordered result lineage")
    # load_intent itself reads exact bytes through evidence_json (SHA-256,
    # strict JSON) and validates the receipt. The separate pointer reader
    # used to repeat that same read; keep its path/ownership admission first.
    check_pointer_identity(root, workflow, k["intent"])
    intent = load_intent(root, k["intent"]["ref"], k["intent"]["sha256"], workflow)
    checked = scope_matches_intent(root, intent, current=True)
    if checked is None or checked["policy_digest"] != k["policy"]["sha256"] or intent["policy_snapshot"] != policy:
        reject("Strict checked scope and pinned policy are mandatory")
    plan = pointer(root, workflow, k["plan_check"])
    from knowledge_plan_contract import verify_live_plan
    verify_live_plan(root,k,plan,checked)
    from knowledge_plan_trace import verify_retained as verify_planning_trace
    verify_planning_trace(root,plan,state=state)
    verification=plan.get("verification_revision_identity")
    if verification and verification["original"]["ref"]!=state["artifacts"].get("verification_plan"):
        reject("Approved verification identity differs from authoritative artifact")
    approval = state["approval"]
    paths = approved_scope(state)
    if (approval.get("status") not in ("approved", "granted")
            or plan.get("workflow_id") != workflow
            or plan.get("outcome") not in PASS or plan.get("findings") != []
            or plan.get("policy_digest") != k["policy"]["sha256"]
            or plan.get("scope_check") != {"ref": intent["scope_check_ref"], "sha256": intent["scope_check_digest"]}
            or any(plan.get(key) != intent[key] for key in ("plan_ref", "plan_digest", "planned_paths", "previous_intent_digest"))
            or (plan.get("outcome") == "not_enabled") == intent["enabled"]
            or approval.get("knowledge_approval_ref") != intent["approval_ref"]
            or intent["approval_ref"] == "candidate-only" or paths != set(intent["planned_paths"])
            or state["artifacts"].get("implementation_plan") != intent["plan_ref"]):
        reject("Checked plan, approval, scope and intent disagree")
    from knowledge_execution_units import verify_retained, verify_staging_plan, verify_live_unit_revision
    verify_retained(root, plan, approval, chain=s_profile(k))
    verify_live_unit_revision(root,state,plan,intent,checked)
    if plan.get("unit_staging_candidate"):
        verify_staging_plan(plan, checked, evidence_bytes(root,plan["plan_ref"],plan["plan_digest"]))
    from workflow_definition import b4_profile
    if b4_profile(k):
        from knowledge_plan_contract import verify_bound_verification
        verify_bound_verification(root,state,plan)
        from knowledge_plan_controls import verify_current_bound
        verify_current_bound(root,state,intent,checked)
    if b3_profile(k):
        from knowledge_retry_policy import verified_state_view
        verified_state_view(root, state)
    if "staging_amendments" in k:
        from knowledge_staging_schedule import read_chain
        read_chain(root,state)
    from tester_stage import validate_abandonments
    validate_abandonments(root,state)
    return k, intent, workflow


def closed(root, workflow, k, *, historical=False):
    with evidence_membership_pass():
        return _closed(root, workflow, k, historical=historical)


def _closed(root, workflow, k, *, historical=False):
    from workflow_definition import b2_profile
    def read(value, *, json=True):
        return pointer(root, workflow, value, json=json, historical=historical)
    history = k.get("boundary_history", [])
    if not isinstance(history, list):
        reject("Invalid boundary history")
    records = []
    seen = set()
    for ref in history:
        entry = read(ref)
        from knowledge_return_rejection import RESOLUTION_V2,is_rejected
        version=entry.get("contract")
        profiled=b2_profile(k)
        expected=RESOLUTION_V2 if profiled else RESOLUTION
        if version!=expected or entry.get("workflow_id")!=workflow:
            reject("Invalid resolution lineage")
        if profiled:
            if entry.get("outcome") in ("not_started","interrupted"):
                if (entry.get("return_disposition")!="not_delivered" or "result_candidate" in entry
                        or (entry["outcome"]=="not_started" and "delivery_revision" in entry)):
                    reject("No-start/interrupted resolution must retain not-delivered disposition")
            elif entry.get("return_disposition") not in ("accepted","rejected"):
                reject("Actual result resolution requires explicit delivery disposition")
        boundary = read(entry["boundary"])
        if (boundary.get("workflow_id") != workflow or boundary.get("contract") not in (MUTATION, REVIEW)
                or boundary["dispatch_id"] in seen or entry.get("dispatch_id") != boundary["dispatch_id"]):
            reject("Repeated or mismatched boundary resolution")
        seen.add(boundary["dispatch_id"])
        if not b3_profile(k) and "retry_reservation" in boundary:
            reject("Retry reservation requires pinned B3 profile")
        if entry.get("outcome") not in (("accepted", "failed", "not_started", "interrupted", "uncorrectable_return") if harness_profile(k) else ("accepted", "failed", "not_started", "interrupted")):
            reject("Invalid boundary resolution outcome")
        normalized_ordinary=None
        if not profiled and entry.get("return") is not None:
            from knowledge_result_lineage import nonprotected_journal_projection
            normalized_ordinary=nonprotected_journal_projection(root,workflow,boundary,entry,historical=historical)
        if not (profiled and entry.get("return_disposition")=="accepted"):
            read(normalized_ordinary["ordinary_snapshot"] if normalized_ordinary else entry["diagnostic"])
        if "infrastructure_evidence" in entry and (not b3_profile(k) or entry["outcome"]!="interrupted"):
            reject("Infrastructure evidence requires a B3 interrupted resolution")
        if entry.get("partial_recovery") is not None and entry["outcome"]!="interrupted":
            reject("Partial mutation cannot be attached to an ordinary/no-start resolution")
        if entry.get("retained_disposition") is not None and entry["outcome"]!="interrupted":
            reject("Retained cancellation cannot be attached to an ordinary result")
        if entry["outcome"] == "not_started":
            diagnostic = read(entry["diagnostic"])
            if (diagnostic.get("contract") != "knowledge-core-no-start/v1"
                    or diagnostic.get("workflow_id") != workflow
                    or diagnostic.get("boundary") != entry["boundary"]
                    or diagnostic.get("dispatch_id") != boundary["dispatch_id"]
                    or diagnostic.get("outcome") != "not_started"
                    or diagnostic.get("source") not in ("cooperating-dispatch-owner","native-pre-start-veto")
                    or not isinstance(diagnostic.get("reason"), str) or not diagnostic["reason"].strip()
                    or any(entry.get(field) is not None for field in ("receipt", "return", "acceptance"))):
                reject("Invalid no-start diagnostic or fabricated result")
            native=diagnostic["source"]=="native-pre-start-veto"
            if native:
                if (entry.get("claim") is None or diagnostic.get("native_lifecycle")!=entry.get("native_lifecycle")
                        or (entry.get("native_lifecycle") or {}).get("status")!="vetoed"):
                    reject("Claimed no-start lacks exact native veto")
            elif entry.get("claim") is not None or entry.get("native_lifecycle") is not None:
                reject("Unclaimed declaration cannot close a native claim")
        elif entry["outcome"]=="interrupted":
            diagnostic=read(entry["diagnostic"])
            if (diagnostic.get("contract")!="knowledge-core-interrupted/v1"
                    or diagnostic.get("workflow_id")!=workflow or diagnostic.get("boundary")!=entry["boundary"]
                    or diagnostic.get("dispatch_id")!=boundary["dispatch_id"]
                    or diagnostic.get("native_lifecycle")!=entry.get("native_lifecycle")
                    or (not entry.get("external_cessation") and not entry.get("operator_cessation") and (entry.get("native_lifecycle") or {}).get("status") not in ("completed","failed","aborted"))
                    or diagnostic.get("outcome")!="interrupted"
                    or entry.get("claim") is None
                    or any(entry.get(field) is not None for field in ("receipt","return","acceptance"))):
                reject("Invalid interrupted execution diagnostic")
            if (diagnostic.get("external_cessation")!=entry.get("external_cessation")
                    or diagnostic.get("operator_cessation")!=entry.get("operator_cessation")):
                reject("Interrupted cessation evidence differs")
            if ("infrastructure_evidence" in diagnostic)!=("infrastructure_evidence" in entry) or diagnostic.get("infrastructure_evidence")!=entry.get("infrastructure_evidence"):
                reject("Interrupted infrastructure evidence differs")
            if profiled:
                revision=entry.get("delivery_revision")
                if diagnostic.get("delivery_revision")!=revision:
                    reject("Interrupted diagnostic differs from retained delivery revision")
                if revision:
                    from knowledge_delivery_revision import chain as delivery_chain
                    if boundary["role"]!="tester" or boundary["contract"]!=MUTATION:
                        reject("Only tester interruption can retain a sealed delivery")
                    retained=delivery_chain(root,workflow,boundary,revision,historical=historical)[-1][1]
                    if (retained["boundary"]!=entry["boundary"] or retained["claim"]!=entry["claim"]
                            or diagnostic.get("restored_baseline")!=boundary["baseline"]
                            or not isinstance(diagnostic.get("return_unavailable_reason"),str)
                            or not diagnostic["return_unavailable_reason"].strip()):
                        reject("Interrupted delivery recovery differs from original claim or restoration")
                elif "restored_baseline" in diagnostic or "return_unavailable_reason" in diagnostic:
                    reject("Unexpected sealed delivery recovery evidence")
            elif "delivery_revision" in diagnostic:
                reject("Legacy interruption cannot retain B2 delivery lineage")
            if diagnostic.get("partial_recovery")!=entry.get("partial_recovery"):
                reject("Interrupted resolution differs from partial mutation diagnostic")
            if entry.get("partial_recovery"):
                from knowledge_recovery import validate_partial
                if boundary["contract"]!=MUTATION:
                    reject("Partial recovery requires mutation boundary")
                validate_partial(root,workflow,boundary,entry,entry["partial_recovery"],historical=historical)
            if entry.get("retained_disposition") is not None:
                from knowledge_recovery import verify_retained_cancel
                if diagnostic.get("retained_disposition")!=entry["retained_disposition"]:
                    reject("Interrupted retained disposition differs from diagnostic")
                verify_retained_cancel(root,workflow,boundary,entry,historical=historical)
            elif diagnostic.get("retained_disposition") is not None:
                reject("Interrupted diagnostic has uncommitted retained disposition")
        elif entry["outcome"] == "uncorrectable_return":
            diagnostic = read(entry["diagnostic"])
            if (diagnostic.get("contract") != "knowledge-core-uncorrectable/v1"
                    or diagnostic.get("workflow_id") != workflow or diagnostic.get("boundary") != entry["boundary"]
                    or diagnostic.get("dispatch_id") != boundary["dispatch_id"]
                    or not isinstance(diagnostic.get("reason"), str) or not diagnostic["reason"].strip()
                    or not entry.get("claim") or (entry.get("native_lifecycle") or {}).get("status") != "completed"
                    or any(entry.get(field) is not None for field in ("return", "acceptance", "receipt"))
                    or diagnostic.get("correction_lineage") != entry.get("correction_lineage")):
                reject("Invalid uncorrectable return resolution")
            for pair in diagnostic["originals"]:
                snapshot = read(pair["snapshot"], json=False)
                if digest_bytes(snapshot) != pair["original"]["sha256"]:
                    reject("Uncorrectable original snapshot differs")
            from knowledge_return_correction import verify_uncorrectable_index
            verify_uncorrectable_index(root, workflow, boundary, diagnostic, historical=historical)
        elif is_rejected(entry):
            from knowledge_return_rejection import verify
            verify(root,workflow,boundary,entry,historical=historical)
        elif entry.get("return") is None or entry.get("acceptance") is None or entry.get("claim") is None:
            reject("Resolved actual dispatch lacks return/acceptance/claim")
        if entry.get("claim") is not None:
            claim = read(entry["claim"])
            if claim != {"contract": CLAIM, "workflow_id": workflow, "boundary": entry["boundary"],
                         "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}:
                reject("Historical dispatch claim differs from resolution")
        if boundary.get("native_owner") is not None and entry.get("claim") is not None and entry.get("native_lifecycle") is None:
            reject("Bound historical claim lacks native lifecycle")
        if entry.get("external_cessation") is not None or entry.get("operator_cessation") is not None:
            if entry["outcome"]!="interrupted" or entry.get("partial_recovery") is not None:
                reject("External cessation cannot establish ordinary/no-start result")
            from knowledge_owner_recovery import verify_abandoned
            verify_abandoned(root,workflow,k,boundary,entry,historical=historical)
        elif entry.get("native_lifecycle") is not None:
            from knowledge_lifecycle import verify_retained
            verify_retained(root,workflow,entry["boundary"],boundary,entry.get("claim"),
                            entry["native_lifecycle"],historical=historical)
            chain=entry["native_lifecycle"]
            if boundary.get("native_owner") is not None:
                identity=read(chain["veto"] if chain["status"]=="vetoed" else chain["admission"])
                if identity.get("owner")!=boundary["native_owner"]:
                    reject("Historical native owner differs from dispatch")
            if chain["status"]=="vetoed":
                if entry["outcome"]!="not_started":
                    reject("Native veto cannot establish an actual return")
                if diagnostic.get("reason")!=read(chain["veto"]).get("reason"):
                    reject("Historical no-start reason differs from native veto")
            if entry["outcome"]=="accepted" and entry["native_lifecycle"]["status"]!="completed":
                reject("Historical accepted result lacks completed native invocation")
        if "infrastructure_evidence" in entry:
            from knowledge_infrastructure_evidence import verify
            verify(root,workflow,k,boundary,entry,historical=historical)
        if entry["outcome"] == "accepted" and entry.get("receipt") is None:
            reject("Accepted resolution lacks receipt")
        if entry.get("receipt") is not None:
            receipt = read(entry["receipt"])
            if boundary["contract"] == MUTATION and (
                    receipt.get("boundary") != entry["boundary"]
                    or receipt.get("ordinary_return") != entry.get("return")
                    or receipt.get("ordinary_evidence") != entry["diagnostic"]
                    or receipt.get("ordinary_acceptance") != entry.get("acceptance")
                    or receipt.get("dispatch_claim") != entry.get("claim")
                    or receipt.get("dispatch_id") != boundary["dispatch_id"]
                    or receipt.get("intent_digest") != boundary["intent_digest"]
                    or receipt.get("ordinary_success") is not (entry["outcome"] == "accepted")):
                reject("Mutation receipt differs from immutable boundary resolution")
        if entry.get("receipt") is not None and boundary["contract"] == MUTATION:
            delivery = receipt.get("tester_delivery")
            if delivery is not None:
                # Canonical report is mutable across later cycles. Its digest
                # is checked at transition time, not replayed historically.
                if (not isinstance(delivery,dict) or set(delivery) != {"ref","sha256"}
                        or not isinstance(delivery["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",delivery["sha256"])
                        or delivery["ref"] not in (f"{PREFIX}{workflow}-evidence/pre-test-report.md",
                                                    f"{PREFIX}{workflow}-evidence/test-report.json")):
                    reject("Invalid tester delivery pointer")
        read(boundary["dispatch"])
        from workflow_definition import b2_profile
        if entry.get("return") is not None and b2_profile(k):
            from knowledge_result_lineage import verify_committed_candidate
            candidate=verify_committed_candidate(root,workflow,boundary,entry,historical=historical)
            if candidate.get("delivery_revision")!=entry.get("delivery_revision"):
                reject("Committed result candidate differs from selected delivery revision")
            if boundary["role"]=="tester":
                delivery=read(entry["receipt"]).get("tester_delivery") if entry.get("receipt") else None
                if bool(delivery)!=bool(entry.get("delivery_revision")):
                    reject("Committed tester delivery requires exact pinned revision")
            elif entry.get("delivery_revision") is not None:
                reject("Non-tester resolution cannot carry delivery revision")
            if entry.get("delivery_revision"):
                from knowledge_delivery_revision import chain
                revision=chain(root,workflow,boundary,entry["delivery_revision"],historical=historical)[-1][1]
                retained_receipt=read(entry["receipt"])
                if (revision["boundary"]!=entry["boundary"] or revision["claim"]!=entry["claim"]
                        or retained_receipt.get("tester_delivery")!=revision["report"]
                        or retained_receipt.get("tester_plan")!=revision["dependencies"]["plan"]
                        or retained_receipt.get("stage_dependencies")!=revision["dependencies"]):
                    reject("Committed receipt differs from selected delivery revision")
        elif not is_rejected(entry) and not (profiled and entry.get("return_disposition")=="not_delivered") and (
                "result_candidate" in entry or "return_disposition" in entry or "delivery_revision" in entry):
            reject("Result lineage differs from pinned contract profile")
        if entry.get("return") is not None:
            if entry.get("acceptance") is None:
                reject("Actual return lacks ordinary acceptance evidence")
            if not profiled:
                read(normalized_ordinary["raw_snapshot"] if normalized_ordinary else entry["return"],json=False)
                read(normalized_ordinary["acceptance_snapshot"] if normalized_ordinary else entry["acceptance"])
            # B2 verified all three immutable ordinary inputs above; do not
            # reintroduce a dependency on their mutable original aliases.
        if boundary["contract"] == MUTATION:
            read(boundary["baseline"])
            read(boundary["preflight"])
        else:
            read(boundary["readiness"])
            if "completed_review_cycle" in entry:
                if entry["completed_review_cycle"] != boundary["cycle"] + 1:
                    reject("Completed reviewer cycle differs from dispatch cycle")
                # Review report is a mutable ordinary artifact; verify its
                # pointer shape here, and actual bytes at resolve/completion.
                ref = entry.get("review_report")
                if (not isinstance(ref, dict) or set(ref) != {"ref", "sha256"}
                        or not isinstance(ref["ref"], str) or not ref["ref"].startswith(PREFIX+workflow+"-evidence/")
                        or not re.fullmatch(r"[0-9a-f]{64}", ref.get("sha256", ""))):
                    reject("Invalid completed review report pointer")
        if boundary["contract"]==MUTATION and entry.get("receipt") and "mutation_delta" in receipt:
            from workflow_definition import b4_profile
            from impact_handoff_normalization import committed_delta,ImpactError
            if not b4_profile(k):
                reject("Mutation delta pin requires staged B4")
            try:
                if committed_delta(root,workflow,boundary,entry,receipt,historical=historical) is None:
                    reject("Mutation delta pin lacks committed ordinary mutation")
            except ImpactError as exc:
                reject(str(exc))
        from knowledge_artifact_history import verify as verify_artifacts
        verify_artifacts(root,workflow,boundary,entry,receipt if entry.get("receipt") is not None and boundary["contract"]==MUTATION else None,historical=historical)
        if ("finalization_journal" in entry or ref["ref"].startswith(
                PREFIX+workflow+"-evidence/core-finalization-journaled-resolution-")):
            from knowledge_finalization import verify_committed
            journal=verify_committed(root,workflow,boundary,entry,historical=historical)
            if journal.get("contract_profile")!=k.get("contract_profile"):
                reject("Journaled finalization differs from pinned contract profile")
        if harness_profile(k):
            from knowledge_return_correction import verify_lineage
            lineage = k.get("correction_lineage", {}).get(boundary["dispatch_id"], [])
            if entry.get("correction_lineage", []) != lineage:
                reject("Committed correction lineage differs from charged indices")
            verify_lineage(root, workflow, lineage, entry["boundary"], historical=historical)
            if entry.get("return") is not None:
                if entry.get("context_observation") is None:
                    reject("Historical harness return lacks required context observation")
                observation = read(entry["context_observation"])
                if (observation.get("boundary") != entry["boundary"] or observation.get("verdict") != "evidenced"
                        or observation.get("native_lifecycle") != entry.get("native_lifecycle")
                        or observation.get("dispatch") != boundary["dispatch"]):
                    reject("Historical harness return lacks evidenced original context")
                if lineage:
                    from knowledge_return_correction import corrected_selection
                    if boundary["role"] == "tester":
                        selected = [receipt.get("tester_delivery")]
                        if boundary["state"] == "PRE_IMPLEMENT_TESTING":
                            selected.append(receipt.get("stage_dependencies", {}).get("manifest"))
                    else:
                        selected = [entry["return"]]
                    # The report may be overwritten in a later cycle; exact
                    # immutable snapshot coverage was verified above.
                    corrected_selection(root, workflow, lineage, entry["boundary"], selected, historical=True)
        elif s_profile(k):
            # S nested children are verified against their exact parent for live and retained
            # readers; the fold in `verify_state` charges them, this proves their identity.
            from knowledge_return_correction import verify_lineage, verified_selection
            lineage = k.get("correction_lineage", {}).get(boundary["dispatch_id"], [])
            verify_lineage(root, workflow, lineage, entry["boundary"], historical=historical, k=k)
            if lineage and entry.get("return") is not None:
                if boundary["role"] == "tester":
                    selected = [read(entry["receipt"]).get("tester_delivery")]
                    if boundary["state"] == "PRE_IMPLEMENT_TESTING":
                        selected.append(read(entry["receipt"]).get("stage_dependencies", {}).get("manifest"))
                else:
                    selected = [entry["return"]]
                verified_selection(root, workflow, k, lineage, entry["boundary"], selected, historical=True)
        records.append((boundary, entry))
    if b2_profile(k):
        from knowledge_delivery_revision import chain,CORRECTION_LIMIT
        counts={}
        predecessors={}
        typed=b3_profile(k)
        if typed:
            from knowledge_retry_policy import pinned_policy, replay_verified_lineage, limits, is_s_policy
            from knowledge_retry_extension import read_extensions,effective_policy
            policy=pinned_policy(root,k,workflow)
            extensions=read_extensions(root,workflow,k,historical=historical)
            active_ref=[k[key] for key in ("outstanding_boundary","expected_review") if k.get(key)]
            # An S grant on a dormant claimed parent is replayed against that pending boundary, never a caller assertion.
            dormant=read(active_ref[0]) if is_s_policy(policy) and extensions and active_ref and not historical else None
            replay_verified_lineage(root,workflow,policy,records,pending=dormant,historical=historical,extensions=extensions)
            if is_s_policy(policy):
                # Every reservation/settlement and decision must fold into one
                # coherent lineage; a live armed boundary is the sole pending one.
                from knowledge_correction_lineage import verify_state
                active=[k[key] for key in ("outstanding_boundary","expected_review") if k.get(key)]
                verify_state(root,workflow,k,policy,records,pending=read(active[0]) if active else None,
                             historical=historical)
        for ordinal,(b,e) in enumerate(records):
            slot=b["slot_id"]
            counts[slot]=counts.get(slot,0)+int(is_rejected(predecessors.get(slot,{})))
            if e.get("delivery_revision"):
                counts[slot]+=len(chain(root,workflow,b,e["delivery_revision"],historical=historical))-1
            correction_limit=limits(effective_policy(policy,b,[x for x in extensions if x["after"]<=ordinal]),b["role"])["max_delivery_corrections"] if typed else CORRECTION_LIMIT
            if counts[slot]>correction_limit:
                reject("Historical delivery correction budget exceeded")
            if is_rejected(e):
                d=read(e["diagnostic"])
                if d.get("code")=="sealed_evidence_drift" and len(d.get("artifact_mismatches",[]))==1:
                    from knowledge_delivery_revision import equivalent
                    selected=chain(root,workflow,b,e["delivery_revision"],historical=historical)[-1]
                    item=d["artifact_mismatches"][0]
                    if item["expected"]==selected[1]["report"] and counts[slot]<correction_limit:
                        try:
                            mechanical=equivalent(b["state"],selected[2],read(item["observed"],json=False))
                        except (CheckError,ValueError,UnicodeError):
                            mechanical=False
                        if mechanical:
                            reject("Historical rejection bypasses available mechanical correction")
            predecessors[slot]=e
    accepted = [(b["dispatch_id"], e["receipt"]) for b, e in records
                if b["contract"] == MUTATION and e["receipt"] is not None]
    if accepted != [(item["dispatch_id"], item["evidence"]) for item in k["results"]]:
        reject("Result history does not match boundary resolutions")
    return records


def latest(root, workflow, k):
    for item in reversed(k["results"]):
        value = pointer(root, workflow, item["evidence"])
        if value.get("intent_digest") == k["intent"]["sha256"]:
            return item["evidence"], value
    return None, None


def same_reconciliation(current, retained):
    """Compare all enforcement evidence, excluding only unobserved drift telemetry.

    Current core receipts intentionally do not inspect live policy. A retained
    bool (old reader) or null (new reader) is compatible only when every other
    field matches. The caller must already have verified the retained digest.
    Never use this for plans, baselines, intent, arbitrary evidence or history.
    """
    if not isinstance(current, dict) or not isinstance(retained, dict):
        return False
    if current == retained:
        return True
    if ("policy_drift" not in current or current["policy_drift"] is not None
            or "policy_drift" not in retained
            or (retained["policy_drift"] is not None and type(retained["policy_drift"]) is not bool)):
        return False
    return ({key: value for key, value in current.items() if key != "policy_drift"}
            == {key: value for key, value in retained.items() if key != "policy_drift"})


def observation_stop(k,schedule,boundary,records,exc,phase,**refs):
    """S earlier unit after the accepted writer: the refusal that replaces a failed reconciliation, else None.

    Only a failure tagged with an `observation` qualifies. Two origins tag it: `reconcile` when the engine
    returned findings, and the checker's live-observation classifier for a failed live workspace read (candidate
    delta, registry, accuracy/target docs, snapshot) of a verified S preflight/result. A live failure carries the
    findings/pending rows collected before it; the first-read failure carries none. Authority, evidence-admission
    and request errors stay untagged.
    """
    from knowledge_staging_schedule import failed_observation, post_writer_stop
    observation=failed_observation(exc,phase)
    if observation is None:
        return None
    return post_writer_stop(schedule,boundary,records,observation,s=s_profile(k),**refs)


def require_pending_reservation(k,schedule,preflight,did,stage,*,boundary=None,records=(),**refs):
    # A ready gate can still carry pending capture obligations. The stage
    # policy is independent of profile enrollment, matching result deferral.
    from knowledge_staging_schedule import pending_reservation_issue, post_writer_stop
    if boundary is not None and preflight.get("pending"):
        # S earlier unit (or its POST repair) after an accepted writer: stop and ask before any
        # allocation or spawn. Verified S only; other profiles keep the ordinary guard below.
        stop=post_writer_stop(schedule,boundary,records,
                              {"phase":"preflight","status":"pending","pending":preflight["pending"],
                               "findings":[],"error":None},s=s_profile(k),**refs)
        if stop:
            raise stop
    issue=pending_reservation_issue(schedule,preflight,did,stage,boundary=boundary)
    if issue:
        raise CheckError("pending_schedule_missing",issue)


STAGE_ARTIFACT_NAMES={
    "PREPARE_CODEBASE":("codebase-preparation.json","compile-validation.json","reconciliation-report.json"),
    "PRE_IMPLEMENT_TESTING":("pre-test-report.md","base-spec-test-manifest.json"),
    "IMPLEMENTATION":("implementation-report.json",),
    "TESTING":("test-report.json",),
    "CODE_REVIEW":("review-report.json",),
    "REMEDIATION":("remediation-report.json","implementation-report.json"),
}


def dispatch_artifact_allocation(workflow,did,stage,role):
    """Pinned canonical artifacts and isolated dispatch scratch namespace."""
    prefix=PREFIX+workflow+"-evidence/"
    if stage not in STAGE_ARTIFACT_NAMES:
        reject("Unknown stage artifact allocation")
    return {"contract":"knowledge-core-dispatch-artifact-allocation/v1",
            "workflow_id":workflow,"dispatch_id":did,"state":stage,"role":role,
            "exact_paths":sorted(prefix+name for name in STAGE_ARTIFACT_NAMES[stage]),
            "scratch_namespace":prefix+"dispatch-"+digest_bytes(did.encode("utf-8"))+"/"}


def require_writer_scope(schedule,preflight,did,stage,scope,*,boundary=None):
    """Non-deferred implementer must be able to settle every current obligation."""
    from knowledge_staging_schedule import writer_scope_issue
    issue=writer_scope_issue(schedule,preflight,did,stage,scope,boundary=boundary)
    if issue:
        raise CheckError("pending_writer_scope_incomplete",issue)


def trusted_controls(root,intent):
    checked=scope_matches_intent(root,intent,current=True)
    return checked["controls"] if checked else None


def controls_for_state(root,state):
    k=state.get("execution",{}).get("project_knowledge",{})
    if not k.get("intent"):
        return None
    return trusted_controls(root,pointer(root,state["workflow_id"],k["intent"]))


def controls_for_boundary(root,workflow,boundary):
    provenance=pointer(root,workflow,boundary["intent_provenance"])
    return trusted_controls(root,pointer(root,workflow,provenance["intent"]))



def reconcile(root, workflow, k, intent, phase, *, boundary=None, pending=False, review=None,state=None,
              ordinary_success=None):
    last, _ = latest(root, workflow, k)
    base = boundary["baseline"] if boundary else {}
    output = {"outcome": "passed", "findings": [], "transition_authorized": False}
    from knowledge_staging_schedule import effective_schedule, unit_schedule
    if k.get("staging_amendments") and state is None:
        reject("Amended reconciliation requires verified runtime context")
    schedule,head=effective_schedule(root,state,intent) if state else (intent.get("staging_schedule"),None)
    logical_context = None
    if unit_schedule(schedule):
        if state is None or state["execution"]["project_knowledge"] != k:
            reject("Logical reconciliation requires exact runtime context")
        if phase == "result" and (not k.get("outstanding_boundary")
                or pointer(root,workflow,k["outstanding_boundary"]) != boundary):
            reject("Logical reconciliation requires exact armed boundary")
        from knowledge_staging_schedule import logical_migration
        logical_context = (boundary, ordinary_success, logical_migration(pointer(root,workflow,k["plan_check"])))
    strict_v6_git_boundary(root,trusted_controls(root,intent))
    # Only verified S logical preflight/result opts in: the checker then tags a failed live read at the operation
    # itself (never from the error's code, text or traceback), so request, authority and evidence errors stay plain.
    reconcile_intent(root, argparse.Namespace(
        workflow_id=workflow, intent=k["intent"]["ref"], intent_sha256=k["intent"]["sha256"],
        verified_schedule=(schedule,head),
        loaded_intent=intent, phase=phase, control_path=[], dispatch_baseline=base.get("ref"),
        dispatch_baseline_sha256=base.get("sha256"), allow_pending=pending,
        dispatch_id=boundary["dispatch_id"] if boundary else None,
        previous_result=(last or {}).get("ref"), previous_result_sha256=(last or {}).get("sha256"),
        review_receipt=(review or {}).get("ref"), review_receipt_sha256=(review or {}).get("sha256")), output,
        observe_policy_drift=False, logical_context=logical_context,
        observe_live=logical_context is not None and s_profile(k) and phase in ("preflight", "result"))
    if output["findings"] or output["outcome"] not in PASS | {"ready", "pending"}:
        try:
            reject("Knowledge reconciliation failed: " + str(output["findings"]))
        except CheckError as exc:
            # Engine-returned facts: tag here so S stop surfaces keep the original observation.
            exc.observation={"findings":list(output["findings"]),"pending":list(output.get("pending",[]))}
            raise
    if state is not None and k.get("plan_check"):
        from knowledge_execution_units import current_projection, verify_writable_paths
        verify_writable_paths(current_projection(root,state), output.get("changed_paths"))
    output.update(runtime_gate="knowledge-runtime-gate/v1",
                  latest_result_sha256=(last or {}).get("sha256"))
    return output


def dispatch_identity(root, workflow, state, request, *, review=False):
    dispatch = pointer(root, workflow, request["dispatch"])
    role = "code_reviewer" if review else ROLES.get(state["current_state"])
    if (not role or state.get("active_agent") != role or dispatch_problems(dispatch)
            or dispatch.get("invocation_kind") != "workflow" or dispatch.get("workflow_id") != workflow
            or dispatch.get("current_state") != state["current_state"] or dispatch.get("agent") != role):
        reject("Dispatch envelope does not match current role/state")
    if harness_profile(state["execution"]["project_knowledge"]) and (
            dispatch.get("receipt_policy") != "model-gate/v1" or not isinstance(dispatch.get("agent_config"), dict)):
        reject("Harness dispatch requires receipt_policy model-gate/v1 and agent_config")
    problems, rows = registry_problems(root)
    if problems:
        reject("Ordinary result registry invalid: " + "; ".join(problems))
    try:
        match_row(dispatch, rows)
    except Refusal as exc:
        reject("Ordinary result variant unavailable before dispatch: " + str(exc))
    boundary = dispatch["mutation_boundary"]
    ownership = "review_reports" if review else ("test_only" if role == "tester" else "approved_production")
    if (boundary["ownership"] != ownership or boundary["baseline_required"] != (not review)
            or boundary["write_intent"] != ("none" if review else ("test_artifacts" if role == "tester" else "production"))):
        reject("Dispatch mutation ownership does not match role")
    return dispatch, role, ownership


def logical_slot(state, intent_digest, *, execution_unit_id=None, role=None):
    """Derive the stage slot from persisted entry history, not a caller-chosen name.

    Self-loops and BLOCKED resumes retain the originating stage entry.
    Ordinary topology/approval validation remains independently required.
    """
    history = state.get("history")
    stage = state.get("current_state")
    if not isinstance(history, list) or not history:
        reject("Core dispatch requires persisted transition history")
    entry = None
    previous = None
    for index, event in enumerate(history, 1):
        if (not isinstance(event, dict) or event.get("sequence") != index
                or not isinstance(event.get("from_state"), str) or not isinstance(event.get("to_state"), str)
                or (previous is not None and event["from_state"] != previous)):
            reject("Invalid ordinary transition history")
        previous = event["to_state"]
        if previous == stage and event["from_state"] not in (stage, "BLOCKED"):
            entry = index
    if previous != stage or entry is None:
        reject("No persisted entry into current dispatch stage")
    if execution_unit_id is not None:
        from knowledge_execution_units import IDENTIFIER
        if (stage != "IMPLEMENTATION" or role != "implementer"
                or not isinstance(execution_unit_id, str) or not IDENTIFIER.fullmatch(execution_unit_id)):
            reject("Invalid explicit unit slot identity")
        # Intent is pinned separately in the boundary. It must not reset
        # success or the attempt budget within the originating stage entry.
        return canonical_digest({"workflow_id": state["workflow_id"],
                                 "state_entry_sequence": entry,
                                 "role": role, "execution_unit_id": execution_unit_id})
    if role is not None:
        reject("Explicit slot role requires execution unit identity")
    return canonical_digest({"workflow_id": state["workflow_id"], "state": stage,
                             "entry_sequence": entry, "intent_digest": intent_digest})


def post_retry_eligible(k, attempt, role, stage, intent_digest, writer, records, prior):
    """REQ-001: the unreserved POST exception requires a genuine failed return.
    The caller has already validated closed records and same-slot ancestry.
    Recovery resolutions consume attempts but do not establish a return.
    The ordinal-two rule is F/Harness only; S uses `s_post_retry_eligible`.
    """
    from workflow_definition import core_contract_profile, FLEX_CONTRACT_PROFILE
    if not ((harness_profile(k) or core_contract_profile(k) == FLEX_CONTRACT_PROFILE) and attempt == 2
            and role == "tester" and stage == "TESTING" and prior):
        return False
    return qualified_post_retry(role, stage, intent_digest, writer, records, prior)


def s_post_retry_eligible(k, attempt, role, stage, intent_digest, writer, records, prior):
    """S exception to the earlier-ID schedule, independent of the attempt ordinal.

    Needs the same qualified failed tester return as the F rule; a later writer,
    mere abandonment, a rejected return or a recovery-only predecessor never
    qualifies. Same plan, scope, verification and approval are rechecked by
    `flex_retry_authority` at claim and in historical replay.
    """
    from workflow_definition import s_profile
    if not (s_profile(k) and type(attempt) is int and attempt > 1 and role == "tester"
            and stage == "TESTING" and prior):
        return False
    return qualified_post_retry(role, stage, intent_digest, writer, records, prior)


def qualified_post_retry(role, stage, intent_digest, writer, records, prior):
    previous_boundary, predecessor = prior[-1]
    # A writer accepted after the failed tester does not justify that retry.
    # Both callers supply the verified ordered prefix, excluding this attempt.
    if (previous_boundary.get("role") != role or previous_boundary.get("state") != stage
            or previous_boundary.get("intent_digest") != intent_digest):
        return False
    predecessor_index = next((i for i, (b, e) in enumerate(records)
                              if b == previous_boundary and e == predecessor), None)
    if predecessor_index is None:
        return False
    if predecessor.get("outcome") != "failed" or any(
            not predecessor.get(field) for field in ("return", "acceptance", "receipt", "claim")):
        return False
    if predecessor.get("return_disposition") == "rejected":
        return False
    return any(b["dispatch_id"] == writer and e["outcome"] == "accepted"
               and b["intent_digest"] == intent_digest
               and b["role"] == "implementer" and b["state"] == "IMPLEMENTATION"
               for b, e in records[:predecessor_index])


def check_retry_predecessor(k, boundary, prior, *, historical=False):
    """Same derived attempt and predecessor rules for live and retained lineage."""
    attempt = boundary["attempt"]
    if type(attempt) is not int or attempt != len(prior) + 1:
        raise CheckError("retry_predecessor_invalid", "Historical slot attempt or retry lineage differs" if historical
                         else "Caller cannot substitute the derived slot or attempt")
    if not b3_profile(k) and attempt not in (1, 2):
        raise CheckError("slot_attempts_exhausted", "Historical slot attempt or retry lineage differs" if historical
                         else "Logical stage slot exhausted its bounded attempts")
    if prior and (prior[-1][1]["outcome"] == "accepted" or any(
            prior[-1][0][field] != boundary[field] for field in ("state", "role", "intent_digest"))
            or prior[-1][0].get("execution_unit_id") != boundary.get("execution_unit_id")):
        raise CheckError("retry_predecessor_invalid", "Historical slot attempt or retry lineage differs" if historical
                         else "Retry requires resolved unsuccessful predecessor under same intent and role")


def flex_retry_authority(root, workflow, k, allocation, records, prior, writer, *, historical=False):
    """Retry cannot launder a revision through a new cycle or provenance pointer."""
    from knowledge_provenance import scope_identity
    from knowledge_plan_contract import retained_revision_identity
    def authority(boundary):
        provenance = pointer(root,workflow,boundary["intent_provenance"],historical=historical)
        plan = pointer(root,workflow,provenance["plan_check"],historical=historical)
        scope = pointer(root,workflow,plan["scope_check"],historical=historical)
        revision = retained_revision_identity(root,workflow,plan,historical=True)
        if revision is None:
            reject("F retry requires original verification revision identity")
        approval = boundary["approval_snapshot"]
        if (scope_identity(approval) != scope_identity(provenance["approval"])
                or approval.get("knowledge_approval_ref") != provenance["approval"].get("knowledge_approval_ref")
                or provenance["intent"]["sha256"] != boundary["intent_digest"]
                or provenance.get("contract_profile") != k["contract_profile"]):
            reject("F retry provenance differs from allocation authority")
        return {"intent": provenance["intent"], "plan_check": provenance["plan_check"],
                "approval_ref": approval.get("knowledge_approval_ref"), "scope": scope_identity(approval),
                "scope_check": plan["scope_check"], "planned_paths": plan["planned_paths"],
                "plan_ref": plan["plan_ref"], "plan_digest": plan["plan_digest"],
                "controls": scope.get("control_artifacts"), "verification": revision}
    expected = authority(allocation)
    predecessors = [b for b, e in records if b["dispatch_id"] == writer and e["outcome"] == "accepted"]
    if not predecessors or not prior or any(authority(b) != expected for b in (predecessors[-1], prior[-1][0])):
        reject("F POST retry requires unchanged writer, predecessor and current authority")
    for row in k.get("tester_abandonments", []):
        if (row["entry_sequence"] == allocation["entry_sequence"] and row["boundary_count"] <= len(records)
                and row["frontier"]["intent"]["sha256"] == allocation["intent_digest"]):
            frontier = row["frontier"]
            if authority({"intent_provenance": frontier["intent_provenance"],
                          "approval_snapshot": frontier["approval"],
                          "intent_digest": frontier["intent"]["sha256"]}) != expected:
                reject("F retry abandonment authority changed")


def require_flex_tester(root, state, records):
    from tester_stage import flex_open_frontier, ENVELOPE_NAME, RUNTIME_REL
    from check_knowledge_targets import strict_json
    k = state["execution"]["project_knowledge"]
    execution = state["execution"]
    returned = execution.get("dispatch_return", {})
    clock = execution.get("stage_clock", {})
    token = returned.get("cycle_token")
    if (not isinstance(token,str) or not token.strip() or returned.get("status") != "waiting"
            or clock.get("state") != state["current_state"] or clock.get("returned_at") is not None
            or k.get("tester_open") != flex_open_frontier(root,state)
            or any(b.get("tester_cycle_token") == token for b, _ in records)
            or any(row["cycle_token"] == token for row in k.get("tester_abandonments", []))):
        reject("F tester requires unique live opened phase and authority")
    ref = f"{RUNTIME_REL}/{state['workflow_id']}-evidence/{ENVELOPE_NAME}"
    envelope = strict_json(evidence_bytes(root,ref),ref,"core_candidate_invalid")
    if (envelope.get("cycle_token") != token or envelope.get("workflow_id") != state["workflow_id"]
            or envelope.get("current_state") != state["current_state"] or envelope.get("agent") != "tester"):
        reject("F tester envelope differs from current opened cycle")
    return token


def check_dispatch_schedule(k, schedule, boundary, records, prior, *, historical=False, plan=None, root=None, workflow=None):
    """Shared approved-schedule guard. Does not allocate or authorize a spawn."""
    if not schedule:
        return
    from knowledge_staging_schedule import unit_schedule, check_unit_frontier, logical_migration
    if unit_schedule(schedule):
        from knowledge_execution_units import staged_repair_enabled
        if boundary.get("unit_post_repair") is not None and not staged_repair_enabled(plan or {}, s=s_profile(k)):
            reject("Logical POST repair requires checked opt-in projection")
        check_unit_frontier(schedule, boundary, records,migration=logical_migration(plan),s=s_profile(k))
        if (s_profile(k) and boundary["role"] == "tester" and boundary["state"] == "TESTING"
                and boundary["attempt"] > 1):
            # S same-entry tester retry: the logical writer's physical dispatch is derived from the
            # verified prefix, so the legacy qualified-POST and authority checks apply unchanged.
            writer = next((b["dispatch_id"] for b, e in records
                           if e["outcome"] == "accepted" and b["intent_digest"] == boundary["intent_digest"]
                           and b["state"] == "IMPLEMENTATION"
                           and b.get("execution_unit_id") == schedule["writer_unit_id"]), None)
            if writer is None or not s_post_retry_eligible(
                    k, boundary["attempt"], boundary["role"], boundary["state"], boundary["intent_digest"],
                    writer, records, prior):
                raise CheckError("retry_not_eligible", "Historical retry lacks qualified POST predecessor" if historical
                                 else "Tester retry requires a genuine failed return after the accepted writer")
            if root is None or workflow is None:
                reject("S POST retry requires verified retained authority context")
            flex_retry_authority(root, workflow, k, boundary, records, prior, writer, historical=historical)
        return
    writer, earlier = schedule["writer_dispatch_id"], schedule["before_writer_dispatch_ids"]
    did, role = boundary["dispatch_id"], boundary["role"]
    if did == writer and role != "implementer":
        raise CheckError("writer_role_invalid", "Historical designated writer is not implementer" if historical
                         else "Designated writer must be implementer")
    if did in earlier and any(b["dispatch_id"] == writer for b, _ in records):
        raise CheckError("earlier_after_writer_deadline", "Historical dispatch order violates approved schedule" if historical
                         else "Earlier dispatch after writer deadline")
    if did in earlier and any(b["dispatch_id"] in earlier and earlier.index(b["dispatch_id"]) >= earlier.index(did)
                              for b, _ in records):
        raise CheckError("schedule_order_violation", "Historical dispatch order violates approved schedule" if historical
                         else "Earlier dispatch order differs from approved schedule")
    if boundary["attempt"] > 1 and did not in earlier and not (post_retry_eligible(
            k, boundary["attempt"], role, boundary["state"], boundary["intent_digest"], writer, records, prior)
            or s_post_retry_eligible(
            k, boundary["attempt"], role, boundary["state"], boundary["intent_digest"], writer, records, prior)):
        raise CheckError("retry_not_eligible", "Historical retry lacks reserved schedule ID" if historical
                         else "Scheduled retry requires reserved earlier ID or explicit reapproval")
    from workflow_definition import flex_profile
    if flex_profile(k) and boundary["attempt"] > 1 and did not in earlier:
        if root is None or workflow is None:
            reject("F retry requires verified retained authority context")
        flex_retry_authority(root,workflow,k,boundary,records,prior,writer,historical=historical)


def s_deferred_gate(root, state, boundary, resolution, *, historical=False):
    """S only: a raw non-success gate result that the verified effective gate covers.

    The raw outcome stays `failed`. It is effective only when `effective_gate`,
    evaluated against the committed return and every recorded defer decision,
    finds every shortfall individually deferred, no blocking item and an actual
    execution; partial coverage or an unreadable committed return is not enough.
    """
    k = state["execution"]["project_knowledge"]
    if (not s_profile(k) or resolution.get("outcome") != "failed" or resolution.get("return") is None
            or resolution.get("return_disposition") != "accepted"):
        return False
    from knowledge_result_lineage import committed_payload
    from knowledge_stage_evidence import effective_gate
    try:
        payload, issues = committed_payload(root, state["workflow_id"], boundary, resolution, historical=historical)
        return (not issues and isinstance(payload, dict)
                and effective_gate(root, state, boundary, resolution, payload, historical=historical) is not None)
    except CheckError:
        return False


def require_s_admission(policy, boundary, projection):
    """Refuse a charged S dispatch that any root, window, slot or total stop blocks.

    All blocking reasons are gathered at once so one decision can address them.
    Preview and replay of an exact identity never reach this charge.
    """
    from knowledge_retry_policy import s_slot_capacity
    capacity = s_slot_capacity(policy, boundary, projection)
    stops = capacity["stops"]
    if stops:
        hard = {"root_exhausted", "workflow_exhausted", "slot_exhausted"} & set(stops)
        raise CheckError("core_retry_budget_exhausted" if hard else "correction_decision_required",
                         "S dispatch blocked: " + ",".join(stops) + "; record a decision or approved grant, or stop")


def prepare(root, state, request, *, review=False):
    k, intent, workflow = context(root, state)
    from knowledge_recovery import require_unfenced
    require_unfenced(root,workflow)
    worktree.require_parent_idle(root,workflow)
    worktree.verify_identity(root, state)
    if k.get("outstanding_boundary") is not None or k.get("expected_review") is not None or k.get("dispatch_claim") is not None:
        reject("Outstanding boundary or dispatch claim must be resolved first")
    records = closed(root, workflow, k)
    dispatch, role, ownership = dispatch_identity(root, workflow, state, request, review=review)
    did = dispatch["dispatch_id"]
    if any(b["dispatch_id"] == did for b, _ in records):
        reject("Dispatch identity already used")
    from knowledge_execution_units import current_projection, dispatch_fields, slot_arguments
    plan = current_projection(root, state)
    unit_fields = dispatch_fields(root, state, plan, dispatch,
                                  request.get("allowed_paths"), records, k["intent"]["sha256"])
    slot = logical_slot(state, k["intent"]["sha256"],
                        **slot_arguments({**unit_fields, "role": role}))
    prior = [(b, e) for b, e in records if b["slot_id"] == slot]
    attempt = len(prior) + 1
    if not b3_profile(k) and attempt not in (1, 2):
        raise CheckError("slot_attempts_exhausted", "Logical stage slot exhausted its bounded attempts")
    from workflow_definition import b2_profile
    from knowledge_return_rejection import is_rejected
    if b2_profile(k):
        from knowledge_result_lineage import matches
        if matches(state,did):
            reject("Dispatch identity already present in ordinary result index")
    if b2_profile(k) and not b3_profile(k) and prior and is_rejected(prior[-1][1]):
        from knowledge_delivery_revision import correction_count,CORRECTION_LIMIT
        if correction_count(root,workflow,k,prior[-1][0],None)>=CORRECTION_LIMIT:
            reject("Logical stage slot correction budget exhausted")
    if request.get("slot_id", slot) != slot or type(request.get("attempt", attempt)) is not int or request.get("attempt", attempt) != attempt:
        reject("Caller cannot substitute the derived slot or attempt")
    from knowledge_staging_schedule import effective_schedule, staging_slot, writer_accepted, require_writer_frontier
    schedule,_ = effective_schedule(root,state,intent)
    allocation = {"dispatch_id": did, "attempt": attempt, "state": state["current_state"],
                  "role": role, "intent_digest": k["intent"]["sha256"],"entry_sequence":len(state["history"]), **unit_fields}
    from knowledge_provenance import check_live
    from workflow_definition import flex_profile
    if flex_profile(k):
        provenance,owner=check_live(root,state,intent)
        allocation.update(intent_provenance=provenance,approval_snapshot=copy.deepcopy(state["approval"]))
    if not review:
        try:
            preflight=reconcile(root,workflow,k,intent,"preflight",state=state)
        except CheckError as exc:
            stop=observation_stop(k,schedule,allocation,records,exc,"preflight")
            if stop:
                raise stop from exc
            raise
        require_pending_reservation(k,schedule,preflight,did,state["current_state"],boundary=allocation,
                                    records=records)
    check_retry_predecessor(k, allocation, prior)
    check_dispatch_schedule(k, schedule, allocation, records, prior,plan=plan,root=root,workflow=workflow)
    require_writer_frontier(root, state, plan, schedule, allocation, records)
    if not flex_profile(k):
        provenance,owner=check_live(root,state,intent)
    common = {"workflow_id": workflow, "dispatch_id": did, "slot_id": slot, "attempt": attempt,
              "role": role, "state": state["current_state"], "intent_digest": k["intent"]["sha256"],
              "dispatch": request["dispatch"], "entry_sequence": len(state["history"]),
              "approval_snapshot": copy.deepcopy(state["approval"]),
              "intent_provenance":provenance,"native_owner":owner,
              "artifact_allocation":dispatch_artifact_allocation(workflow,did,state["current_state"],role),
              **unit_fields}
    if b3_profile(k):
        from knowledge_retry_policy import pinned_policy, prepare_reservation, is_s_policy
        from knowledge_retry_extension import read_extensions
        policy=pinned_policy(root,k,workflow)
        if is_s_policy(policy):
            from knowledge_correction_lineage import verify_state
            projection=verify_state(root,workflow,k,policy,records)
            # The boundary binds the correction head it was admitted against.
            common["correction_head"]=k.get("correction_head")
            if request.get("targeted_roots"):
                common["targeted_roots"]=list(request["targeted_roots"])
        elif "targeted_roots" in request:
            reject("Targeted roots require the S profile")
        common["retry_reservation"]=prepare_reservation(root,workflow,policy,records,common,
                                                        extensions=read_extensions(root,workflow,k))
        if is_s_policy(policy):
            require_s_admission(policy,common,projection)
    if k.get("recovery_authority"):
        common["owner_epoch"]=len(k.get("owner_transfers",[]))
    if review:
        if state["current_state"] != "CODE_REVIEW":
            reject("Reviewer requires CODE_REVIEW")
        last, value = latest(root, workflow, k)
        if not value or value["outcome"] not in PASS:
            reject("Current nonpending result required")
        if schedule and not writer_accepted(schedule, records, allocation["intent_digest"]):
            reject("Successful designated writer required")
        # A verified failed test can legitimately route to implementation/remediation
        # under the ordinary state machine. Require the current final test success,
        # not a fabricated successful retry of every historical failed stage.
        if not any(b["state"] == "TESTING" and (e["outcome"] == "accepted" or s_deferred_gate(root, state, b, e))
                   and e.get("receipt") == last for b, e in records):
            reject("Latest result must be a successful final testing dispatch")
        readiness = reconcile(root, workflow, k, intent, "review",state=state)
        cycle = state["execution"]["review_cycle"]
        if type(cycle) is not int or cycle < 0:
            reject("Invalid existing review cycle")
        limit=state["execution"].get("max_review_cycles",3)
        if type(limit) is not int or limit<1 or cycle>=limit:
            reject("Review cycle limit exhausted")
        return {"boundary": {**common, "contract": REVIEW, "cycle": cycle,
                             "latest_result_sha256": last["sha256"],
                             "snapshot_digest": readiness["snapshot_digest"]},
                "readiness": readiness}
    scope = request["allowed_paths"]
    approval = state["approval"]
    keys = ("approved_verification_scope", "approved_remediation_verification_scope") if role == "tester" else (
        "approved_scope", "approved_remediation_scope")
    allowed = set().union(*(set(approval.get(key, [])) for key in keys))
    if not isinstance(scope, list) or not all(isinstance(p, str) for p in scope) or len(set(scope)) != len(scope) or not set(scope) <= allowed:
        raise CheckError("scope_exceeds_approval", "Dispatch scope exceeds role-specific approved paths")
    require_writer_scope(schedule,preflight,did,state["current_state"],scope,boundary=allocation)
    if role == "tester" and state["execution"].get("stage_clock"):
        from knowledge_stage_evidence import tester_plan
        common["tester_plan"] = tester_plan(root, state)
    from workflow_definition import flex_profile
    if role == "tester" and (b3_profile(k) or flex_profile(k)):
        token=require_flex_tester(root,state,records) if flex_profile(k) else state["execution"].get("dispatch_return",{}).get("cycle_token")
        if not isinstance(token,str) or not token.strip() or any(
                old.get("tester_cycle_token")==token for old,_ in records):
            reject("B3 tester allocation requires a unique opened cycle token")
        common["tester_cycle_token"]=token
        if flex_profile(k):
            rows=k.get("tester_abandonments",[])
            common["tester_abandonment_head"]=canonical_digest(rows[-1]) if rows else None
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    baseline = capture_v2_baseline(root,controls=controls)
    from knowledge_staging_schedule import logical_migration,validate_migration,verify_migration_baseline
    migration=logical_migration(plan)
    if migration and preflight.get("latest_result_sha256") is None:
        verify_migration_baseline(validate_migration(intent,schedule,migration),preflight,baseline,intent)
    from knowledge_execution_units import verify_handover_baseline, verify_unit_before_baseline
    verify_handover_baseline(plan,common,baseline)
    verify_unit_before_baseline(root,common,baseline)
    return {"boundary": {**common, "contract": MUTATION, "ownership": ownership,
                         "approval_ref": intent["approval_ref"], "scope_digest": canonical_digest(sorted(intent["planned_paths"])),
                         "allowed_paths": sorted(scope), "staging_slot": staging_slot(schedule, allocation)},
            "preflight": preflight, "baseline": baseline}


def arm(root, state, request, *, review=False):
    # Recompute pre-dispatch evidence before accepting pointers; no caller-selected baseline.
    proposal = prepare(root, state, request, review=review)
    k, intent, workflow = context(root, state)
    candidate = dict(proposal["boundary"])
    for name in (("readiness",) if review else ("preflight", "baseline")):
        retained = pointer(root, workflow, request[name])
        if name=="baseline":
            from check_knowledge_targets import baseline_matches
            matches=baseline_matches(root,retained,trusted_controls(root,intent))
        else:
            matches=same_reconciliation(proposal[name],retained)
        if not matches:
            reject("Pre-dispatch evidence differs from current capture: " + name)
        candidate[name] = request[name]
    retained=pointer(root,workflow,request["boundary"])
    if retained != candidate:
        keys=sorted(key for key in set(retained)|set(candidate)
                    if key not in retained or key not in candidate or retained[key]!=candidate[key])
        reject("Boundary pointer differs from prepared dispatch; differing keys: "+", ".join(keys))
    updated = copy.deepcopy(k)
    updated["expected_review" if review else "outstanding_boundary"] = request["boundary"]
    updated["review"] = updated["completion"] = None
    return {"project_knowledge": updated, "outcome": "armed"}


CLAIM = "knowledge-core-dispatch-claim/v1"


def claim_dispatch(root, state, request):
    """Claim the exact persisted boundary once immediately before a cooperating spawn.

    Claim records an attempted dispatch, not proof that a child started. A crash
    after claim is uncertain execution and cannot justify automatic redispatch.
    """
    k, intent, workflow = context(root, state)
    from knowledge_recovery import require_unfenced
    require_unfenced(root,workflow)
    records = closed(root, workflow, k)
    active = [(key, k[key]) for key in ("outstanding_boundary", "expected_review") if k.get(key)]
    if len(active) != 1 or k.get("dispatch_claim") is not None:
        reject("Exactly one unclaimed armed boundary required")
    key, ref = active[0]
    boundary = pointer(root, workflow, ref)
    if (request.get("boundary") != ref
            or boundary.get("contract") != (REVIEW if key == "expected_review" else MUTATION)
            or boundary.get("workflow_id") != workflow or boundary.get("intent_digest") != k["intent"]["sha256"]
            or boundary.get("state") != state.get("current_state")
            or boundary.get("role") != state.get("active_agent") or state.get("status") != "running"):
        reject("Dispatch claim differs from armed role/state/intent")
    from knowledge_provenance import check_live
    provenance,owner=check_live(root,state,intent)
    if boundary.get("intent_provenance")!=provenance or boundary.get("native_owner")!=owner:
        reject("Claim differs from bound approval provenance or session")
    if boundary.get("artifact_allocation")!=dispatch_artifact_allocation(
            workflow,boundary["dispatch_id"],boundary["state"],boundary["role"]):
        reject("Claim requires original exact per-dispatch artifact allocation")
    dispatch, _, _ = dispatch_identity(root, workflow, state, {"dispatch": boundary["dispatch"]},
                                       review=key == "expected_review")
    if dispatch["dispatch_id"] != boundary["dispatch_id"]:
        reject("Claim dispatch identity differs from armed boundary")
    # The armed reservation is not permission to spawn after authority or
    # allocation drift. Ordinary updates cannot rewrite these owned blocks.
    from knowledge_execution_units import current_projection, verify_boundary, slot_arguments
    plan = current_projection(root, state)
    verify_boundary(root, state, plan, dispatch, boundary, records)
    if (boundary["slot_id"] != logical_slot(state, k["intent"]["sha256"], **slot_arguments(boundary))
            or boundary.get("entry_sequence") != len(state["history"])
            or boundary.get("approval_snapshot") != state["approval"]
            or any(b["dispatch_id"] == boundary["dispatch_id"] for b, _ in records)):
        reject("Claim differs from current logical slot, approval or unused dispatch identity")
    if k.get("recovery_authority") and boundary.get("owner_epoch") != len(k.get("owner_transfers", [])):
        reject("Claim differs from current owner epoch")
    prior = [(b, e) for b, e in records if b["slot_id"] == boundary["slot_id"]]
    from knowledge_staging_schedule import effective_schedule, staging_slot, require_writer_frontier
    schedule,_ = effective_schedule(root,state,intent)
    if key=="outstanding_boundary":
        refs={"boundary_ref":ref,"preflight_ref":boundary["preflight"]}
        try:
            preflight=reconcile(root,workflow,k,intent,"preflight",state=state)
        except CheckError as exc:
            stop=observation_stop(k,schedule,boundary,records,exc,"preflight",**refs)
            if stop:
                raise stop from exc
            raise
        require_pending_reservation(k,schedule,preflight,boundary["dispatch_id"],state["current_state"],boundary=boundary,
                                    records=records,**refs)
        require_writer_scope(schedule,preflight,boundary["dispatch_id"],state["current_state"],boundary["allowed_paths"],boundary=boundary)
    check_retry_predecessor(k, boundary, prior)
    check_dispatch_schedule(k, schedule, boundary, records, prior,plan=plan,root=root,workflow=workflow)
    require_writer_frontier(root, state, plan, schedule, boundary, records)
    if key == "outstanding_boundary":
        if boundary.get("staging_slot") != staging_slot(schedule, boundary):
            reject("Claim differs from approved staging reservation")
    from workflow_definition import flex_profile, s_profile
    if s_profile(k) and boundary.get("correction_head") != k.get("correction_head"):
        reject("Claim differs from the correction head the boundary was admitted against")
    if boundary["role"] == "tester" and flex_profile(k):
        if boundary.get("tester_cycle_token") != require_flex_tester(root,state,records):
            reject("Claim differs from opened F tester token")
    if boundary["role"] == "tester" and b3_profile(k) and boundary.get("tester_cycle_token") != state["execution"].get("dispatch_return", {}).get("cycle_token"):
        reject("Claim differs from reserved tester cycle")
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    if key == "outstanding_boundary":
        if "tester_plan" in boundary:
            from knowledge_stage_evidence import tester_plan
            if tester_plan(root, state) != boundary["tester_plan"]:
                reject("Tester plan changed after arm")
        from check_knowledge_targets import baseline_matches
        if (not baseline_matches(root,pointer(root,workflow,boundary["baseline"]),controls)
                or not same_reconciliation(preflight,pointer(root,workflow,boundary["preflight"]))):
            reject("Armed mutation evidence is no longer current")
    elif (state["execution"]["review_cycle"] != boundary["cycle"]
          or not same_reconciliation(reconcile(root, workflow, k, intent, "review",state=state),
                                      pointer(root, workflow, boundary["readiness"]))):
        reject("Armed reviewer readiness is no longer current")
    value = {"contract": CLAIM, "workflow_id": workflow, "boundary": ref,
             "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}
    if pointer(root, workflow, request["claim"]) != value:
        reject("Claim evidence differs from original boundary")
    updated = copy.deepcopy(k)
    updated["dispatch_claim"] = request["claim"]
    return {"outcome": "claimed", "project_knowledge": updated, "dispatch_authorized": False}


def require_claim(root, workflow, k, active, boundary):
    ref = k.get("dispatch_claim")
    if ref is None:
        reject("Actual return requires prior durable dispatch claim")
    value = pointer(root, workflow, ref)
    if value != {"contract": CLAIM, "workflow_id": workflow, "boundary": active,
                 "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}:
        reject("Persisted claim does not match outstanding boundary")
    return ref


def indexed_acceptance(root, state, workflow, dispatch, request, report):
    """Require the ordinary persisted result index and its exact checker output."""
    raw = state.get("metadata", {}).get("raw_context", {}).get("agent_outputs", [])
    if not isinstance(raw, list):
        reject("Invalid ordinary result index")
    matches = [entry for entry in raw if isinstance(entry, dict)
               and entry.get("dispatch_id") == dispatch["dispatch_id"]]
    if len(matches) != 1:
        reject("Expected one indexed actual ordinary return")
    entry = matches[0]
    if (entry.get("result_contract") != "result-contract/v1"
            or entry.get("agent") != dispatch["agent"]
            or entry.get("variant") != dispatch["variant"]
            or entry.get("result_ref") != request["return"]["ref"]
            or entry.get("acceptance_ref") != request["acceptance"]["ref"]
            or pointer(root, workflow, request["acceptance"]) != report):
        reject("Ordinary acceptance index or pinned checker report differs")
    from workflow_definition import b2_profile
    k=state.get("execution",{}).get("project_knowledge",{})
    if b2_profile(k):
        from knowledge_result_lineage import selected_candidate
        selected_candidate(root,state,pointer(root,workflow,
            k.get("outstanding_boundary") or k.get("expected_review")),request)


def verify_stage_projection(root, state, payload):
    """Bind the declared stage projection to the current ordinary artifact slots.

    This does not evaluate canonical report content or stage-return delivery:
    the ordinary guard remains authoritative for those checks.
    """
    variant = payload["variant"]
    result = payload["result"]
    refs = {}
    if variant == "implementer.prepare":
        refs["codebase_preparation_manifest"] = result["codebase_preparation_manifest_ref"]
    elif variant in ("tester.pre", "tester.verify"):
        pre = variant == "tester.pre"
        report = result["pre_test_report" if pre else "test_report"]
        token = state.get("execution", {}).get("dispatch_return", {}).get("cycle_token")
        if not isinstance(token, str) or not token.strip() or token != report["cycle_token"]:
            reject("Tester result does not match current ordinary cycle token")
        refs["pre_test_report" if pre else "test_report"] = report["report_ref"]
        if pre:
            refs["base_spec_test_manifest"] = report["manifest_ref"]
    for slot, ref in refs.items():
        if ref is not None:
            if ref != state.get("artifacts", {}).get(slot):
                reject("Stage result differs from current artifact slot: " + slot)
            evidence_bytes(root, ref)


def normalized_variant(boundary, dispatch):
    """Exact supported core stage/role/variant combinations, not arbitrary returns."""
    lanes = {
        (MUTATION, "PREPARE_CODEBASE", "implementer"): "implementer.prepare",
        (MUTATION, "IMPLEMENTATION", "implementer"): "implementer.change",
        (MUTATION, "REMEDIATION", "implementer"): "implementer.change",
        (MUTATION, "PRE_IMPLEMENT_TESTING", "tester"): "tester.pre",
        (MUTATION, "TESTING", "tester"): "tester.verify",
        (REVIEW, "CODE_REVIEW", "code_reviewer"): "reviewer.review",
    }
    expected = lanes.get((boundary.get("contract"), boundary.get("state"), boundary.get("role")))
    return expected is not None and dispatch.get("variant") == expected


def supports_normalized_acceptance(k, boundary, dispatch):
    """Only exact core stages, with no settled harness correction to reinterpret."""
    from workflow_definition import core_contract_profile
    core_contract_profile(k)  # reject unsupported pinned profiles
    return (normalized_variant(boundary,dispatch)
            and not k.get("correction_boundary")
            and not k.get("partial_recovery")
            and not k.get("correction_lineage",{}).get(boundary.get("dispatch_id")))


def finalization_normalizes(root, workflow, k, boundary, request, prepared):
    from workflow_definition import b2_profile
    from knowledge_finalization import CONTRACT_V2, CONTRACT_V3, CONTRACT_V4
    if "acceptance" in request:
        return False
    protected=b2_profile(k)
    versions=(CONTRACT_V2,CONTRACT_V3) if protected else (CONTRACT_V4,)
    if prepared and prepared[1]["contract"] not in versions:
        return False
    dispatch=pointer(root,workflow,boundary["dispatch"])
    if not supports_normalized_acceptance(k,boundary,dispatch):
        return False
    if protected or prepared:
        return True
    # For the non-protected lanes, retain byte-identical v1 semantics for a
    # complete original envelope. Only a real omission/reference uses v4.
    if "return" not in request:
        return False
    from check_result_contract import normalize_envelope_v1
    from knowledge_stage_evidence import has_preparation_compile_reference
    try:
        raw,errors=extract_payload(pointer(root,workflow,request["return"],json=False).decode("utf-8-sig"))
        candidate,errors=normalize_envelope_v1(dispatch,raw,errors)
    except (UnicodeError,Refusal,KeyError,TypeError):
        return False
    return not errors and (candidate!=raw or has_preparation_compile_reference(candidate))


def actual_return(root, state, workflow, boundary, request, *, require_index=True, normalize=False):
    dispatch = pointer(root, workflow, boundary["dispatch"])
    raw = pointer(root, workflow, request["return"], json=False)
    evidence = pointer(root, workflow, request["ordinary_evidence"])
    k = state["execution"]["project_knowledge"]
    if harness_profile(k) and boundary["role"] != "tester":
        from knowledge_return_correction import corrected_selection
        corrected_selection(root, workflow, k.get("correction_lineage", {}).get(boundary["dispatch_id"], []),
                            k.get("outstanding_boundary") or k.get("expected_review"), [request["return"]])
    elif s_profile(k) and boundary["role"] != "tester":
        # Only the verified corrected successor of an S lineage is a deliverable return.
        from knowledge_return_correction import verified_selection
        verified_selection(root, workflow, k, k.get("correction_lineage", {}).get(boundary["dispatch_id"], []),
                           k.get("outstanding_boundary") or k.get("expected_review"), [request["return"]])
    from workflow_definition import flex_profile
    if flex_profile(k) and boundary["role"] == "tester":
        if boundary.get("tester_cycle_token") != state["execution"].get("dispatch_return",{}).get("cycle_token"):
            reject("F return differs from allocated tester cycle")
    payload, errors = extract_payload(raw.decode("utf-8-sig"))
    project_payload=None
    try:
        if normalize:
            from check_result_contract import normalize_envelope_v1
            from knowledge_lifecycle import for_resolution
            active = k.get("expected_review" if boundary["contract"] == REVIEW else "outstanding_boundary")
            if (not supports_normalized_acceptance(k, boundary, dispatch) or not active
                    or (k.get("expected_review") and k.get("outstanding_boundary"))
                    or pointer(root, workflow, active) != boundary):
                reject("Normalized acceptance requires the exact supported core boundary")
            claim = require_claim(root, workflow, k, active, boundary)
            if not for_resolution(root, workflow, active, boundary, claim):
                reject("Normalized acceptance requires actual terminal lifecycle")
            payload, errors = normalize_envelope_v1(dispatch, payload, errors)
            if not errors:
                from knowledge_stage_evidence import has_preparation_compile_reference, live_preparation_compile
                if has_preparation_compile_reference(payload):
                    project_payload=lambda value: live_preparation_compile(root,state,value)
                    payload=project_payload(payload)
        if errors or not isinstance(payload, dict) or any(payload.get(key) != dispatch.get(key)
                for key in ("dispatch_id", "agent", "workflow_id", "current_state", "invocation_kind")):
            reject("Actual ordinary return identity mismatch")
        context_observation = request.get("context_observation")
        if context_observation is not None:
            pointer(root, workflow, context_observation)
        _, report, _ = build_report(argparse.Namespace(dispatch=boundary["dispatch"]["ref"],
            result=request["return"]["ref"], boundary_evidence=request["ordinary_evidence"]["ref"],
            context_observation=(context_observation or {}).get("ref")), root, normalize=normalize,project_payload=project_payload)
    except Refusal as exc:
        reject("Ordinary result contract refused: " + str(exc))
    if report["schema"]["outcome"] != "valid":
        reject("Ordinary result schema invalid; retain outstanding boundary")
    # build_report reads named files itself; verify original pointers again
    # before using its result. Candidate indexing and resolution share this path.
    for ref in (boundary["dispatch"],request["return"],request["ordinary_evidence"]):
        pointer(root,workflow,ref,json=False)
    if context_observation is not None:
        pointer(root, workflow, context_observation)
    verify_stage_projection(root, state, payload)
    if require_index:
        indexed_acceptance(root, state, workflow, dispatch, request, report)
    return payload, evidence, report


def completed_blocked_review(root,state,boundary):
    """For an enrolled workflow use the existing persisted native marker.
    No marker is inferred from a structured blocked return alone.
    """
    advisor=state["execution"].get("advisor_reconciliation",{})
    if advisor.get("mode") not in ("checkpoint","enforce"):
        return False
    workflow=state["workflow_id"]
    ref=advisor.get("ledger_ref")
    if ref!=f"{PREFIX}{workflow}-evidence/advisor-concerns.json":
        reject("Canonical advisor ledger required for blocked reviewer")
    ledger=strict_json(evidence_bytes(root,ref),ref,"candidate_review_invalid")
    marker=ledger.get("pending_review") or {}
    if (ledger.get("workflow_id")!=workflow or marker.get("review_state")!="CODE_REVIEW"
            or marker.get("dispatch_cycle")!=boundary["cycle"]
            or not isinstance(marker.get("invocation_key"),str) or not marker["invocation_key"]):
        reject("Blocked reviewer lacks matching native completion/failure marker")
    if marker.get("state") not in ("pending","failed"):
        reject("Blocked reviewer marker is ambiguous or already consumed")
    return marker["state"]=="pending"


def resolve(root,state,request,*,review=False,normalize=False):
    proposal=_resolve(root,state,request,review=review,normalize=normalize)
    workflow=state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    if harness_profile(k):
        from knowledge_return_correction import verify_lineage
        lineage = k.get("correction_lineage", {}).get(proposal["resolution"]["dispatch_id"], [])
        verify_lineage(root, state["workflow_id"], lineage, proposal["resolution"]["boundary"])
        proposal["resolution"]["correction_lineage"] = copy.deepcopy(lineage)
        observation = request.get("context_observation")
        if observation is None:
            reject("Harness resolution requires evidenced context observation")
        observed = pointer(root, workflow, observation)
        resolution = proposal["resolution"]
        boundary = pointer(root, workflow, resolution["boundary"])
        if (observed.get("boundary") != resolution["boundary"] or observed.get("verdict") != "evidenced"
                or observed.get("native_lifecycle") != resolution.get("native_lifecycle")
                or observed.get("dispatch") != boundary["dispatch"]):
            reject("Harness resolution requires context observation of the exact original invocation")
        if lineage:
            from knowledge_return_correction import corrected_selection
            if boundary["role"] == "tester":
                receipt = proposal["receipt"]
                selected = [receipt.get("tester_delivery")]
                if boundary["state"] == "PRE_IMPLEMENT_TESTING":
                    selected.append(receipt.get("stage_dependencies", {}).get("manifest"))
            else:
                selected = [resolution["return"]]
            corrected_selection(root, workflow, lineage, resolution["boundary"], selected)
        proposal["resolution"]["context_observation"] = observation
    elif s_profile(k):
        # Native S lineage: verified child identity and corrected selection, never a forged Harness occupant.
        from knowledge_return_correction import verify_lineage, verified_selection
        resolved = proposal["resolution"]
        lineage = k.get("correction_lineage", {}).get(resolved["dispatch_id"], [])
        verify_lineage(root, workflow, lineage, resolved["boundary"], k=k)
        if lineage:
            owner = pointer(root, workflow, resolved["boundary"])
            if owner["role"] == "tester":
                receipt = proposal["receipt"]
                selected = [receipt.get("tester_delivery")]
                if owner["state"] == "PRE_IMPLEMENT_TESTING":
                    selected.append(receipt.get("stage_dependencies", {}).get("manifest"))
            else:
                selected = [resolved["return"]]
            verified_selection(root, workflow, k, lineage, resolved["boundary"], selected)
    resolution=proposal["resolution"]
    boundary=pointer(root,workflow,resolution["boundary"])
    from workflow_definition import b2_profile
    if b2_profile(state["execution"]["project_knowledge"]):
        from knowledge_result_lineage import selected_candidate
        from knowledge_return_rejection import RESOLUTION_V2
        resolution["contract"]=RESOLUTION_V2
        resolution["return_disposition"]="accepted"
        resolution["result_candidate"]=selected_candidate(root,state,boundary,request)
        if boundary["role"]=="tester":
            revision=state["execution"].get("dispatch_return",{}).get("delivery_revision")
            if revision:
                resolution["delivery_revision"]=revision
    from knowledge_artifact_history import manifest
    resolution["artifact_snapshots"]=manifest(workflow,boundary,resolution,None if review else proposal["receipt"])
    return proposal


def _resolve(root, state, request, *, review=False, normalize=False):
    k, intent, workflow = context(root, state)
    worktree.verify_identity(root, state)
    worktree.require_parent_idle(root,workflow)
    closed(root, workflow, k)
    key = "expected_review" if review else "outstanding_boundary"
    active = k.get(key)
    if not active:
        reject("No outstanding boundary")
    boundary = pointer(root, workflow, active)
    if k.get("correction_boundary"):
        reject("Outstanding correction must settle before ordinary resolution")
    if (boundary["contract"] != (REVIEW if review else MUTATION)
            or boundary["intent_digest"] != k["intent"]["sha256"]
            or boundary["state"] != state["current_state"]
            or boundary["role"] != state.get("active_agent")):
        reject("Outstanding boundary identity changed")
    if k.get("partial_recovery"):
        reject("Recorded partial mutation requires explicit interrupted recovery")
    claim = require_claim(root, workflow, k, active, boundary)
    from knowledge_lifecycle import for_resolution
    lifecycle = for_resolution(root,workflow,active,boundary,claim)
    from knowledge_execution_units import current_projection, verify_boundary, slot_arguments
    plan = current_projection(root, state)
    records = closed(root, workflow, k)
    verify_boundary(root, state, plan,
                    pointer(root, workflow, boundary["dispatch"]), boundary, records, settling=True)
    if boundary["slot_id"] != logical_slot(state, k["intent"]["sha256"], **slot_arguments(boundary)):
        reject("Outstanding boundary logical slot differs")
    payload, ordinary, report = actual_return(root, state, workflow, boundary, request, normalize=normalize)
    verified = (report["dispatch_boundary"]["outcome"] == "verified"
                and report["transition"]["in_allowed_events"] is True)
    if not verified:
        reject("Ordinary boundary or allowed event unverified; retain outstanding boundary")
    # Ordinary acceptance remains caller-owned; failed events never become success by reconciliation.
    success_events = {"PREPARE_CODEBASE": {"codebase_prepared"},
                      "PRE_IMPLEMENT_TESTING": {"baseline_ready"},
                      "IMPLEMENTATION": {"fix_ready"} if state["workflow_name"] == "wf_bug_resolving" else {"implementation_ready"},
                      "TESTING": {"tests_passed"}, "REMEDIATION": {"remediation_ready"},
                      "CODE_REVIEW": {"review_accepted"}}
    success = verified and payload.get("proposed_event") in success_events[boundary["state"]]
    if lifecycle and lifecycle["status"]!="completed" and (success or (review and payload.get("proposed_event")=="findings_found")):
        reject("Noncompleted native invocation cannot authorize ordinary success/findings")
    lifecycle_fields={"native_lifecycle":lifecycle} if lifecycle else {}
    if success and boundary["state"] in ("IMPLEMENTATION", "REMEDIATION"):
        if payload["result"]["compile_validation"]["result"] != "passed":
            reject("Successful implementation event contradicts compile validation")
        if any(gap["blocking"] for gap in payload["gaps"]):
            reject("Successful implementation event carries blocking gap")
    if review:
        if not verified or payload.get("proposed_event") not in ("review_accepted", "findings_found", "blocked"):
            reject("Reviewer did not return a verified review result")
        if boundary["cycle"] != state["execution"]["review_cycle"]:
            reject("Review cycle changed")
        readiness = pointer(root, workflow, boundary["readiness"])
        current = reconcile(root, workflow, k, intent, "review",state=state)
        if not same_reconciliation(current, readiness) or current["snapshot_digest"] != boundary["snapshot_digest"]:
            reject("Review snapshot or latest result changed")
        if payload.get("proposed_event") == "blocked" and not (
                lifecycle["status"]=="completed" if lifecycle else completed_blocked_review(root,state,boundary)):
            # Actual verified blocked reviewer, no synthetic accepted review.
            return {"review": None, "ordinary_report": report,
                    "resolution": {"contract": RESOLUTION, "workflow_id": workflow,
                        "dispatch_id": boundary["dispatch_id"], "boundary": active,
                        "outcome": "failed", "diagnostic": request["ordinary_evidence"],
                        "receipt": None, "return": request["return"], "acceptance": request["acceptance"], "claim": claim,
                        **lifecycle_fields}}
        report_ref = state["artifacts"].get("review_report")
        if not isinstance(request.get("review_report"),dict):
            reject("Completed reviewer requires exact review report pointer")
        if request["review_report"]["ref"] != report_ref:
            reject("Reviewer report differs from current artifact")
        raw_report = pointer(root, workflow, request["review_report"], json=False)
        from knowledge_stage_evidence import verify_review_report
        verify_review_report(raw_report, payload["result"])
        receipt = {"cycle": boundary["cycle"] + 1, "dispatch_cycle": boundary["cycle"], "evidence": boundary["readiness"],
                   "report_ref": report_ref, "report_sha256": request["review_report"]["sha256"],
                   "boundary": active, "return": request["return"]}
        resolution = {"contract": RESOLUTION, "workflow_id": workflow, "dispatch_id": boundary["dispatch_id"],
                      "boundary": active, "outcome": "accepted" if success else "failed", "diagnostic": request["ordinary_evidence"],
                      "receipt": boundary["readiness"], "return": request["return"], "acceptance": request["acceptance"], "claim": claim,
                      "completed_review_cycle": boundary["cycle"] + 1, "review_report": request["review_report"], **lifecycle_fields}
        return {"review": receipt if success else None, "resolution": resolution, "ordinary_report": report}
    pointer(root, workflow, boundary["baseline"])
    pointer(root, workflow, boundary["preflight"])
    if ordinary.get("baseline_ref") != boundary["baseline"]["ref"]:
        reject("Ordinary baseline differs from pinned core boundary")
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    from knowledge_staging_schedule import (effective_schedule, deferral_allowed, unit_schedule,
                                           require_writer_frontier, unit_debt_checkpoint)
    # Verified S implementation-unit settlement reads the live candidates before any reconciliation: a failed read
    # there is an unavailable result observation, so classify it and route it through the same stop as a later one.
    schedule = None
    if s_profile(k) and "execution_unit_id" in boundary:
        schedule,_ = effective_schedule(root,state,intent)
    live = live_observation() if schedule is not None and unit_schedule(schedule) else None
    try:
        actual = changed_paths_v2(root, boundary["baseline"]["ref"],controls=controls,
                                  live=live or no_classification)
    except CheckError as exc:
        stop = observation_stop(k, schedule, boundary, records, exc, "result", boundary_ref=active,
                                preflight_ref=boundary["preflight"]) if live else None
        if stop:
            raise stop from exc
        raise
    if actual - set(boundary["allowed_paths"]) or set(ordinary.get("actual_changed_paths", [])) != actual:
        reject("Actual dispatch delta differs from ordinary evidence or role scope: " + ", ".join(sorted(actual - set(boundary["allowed_paths"]) | actual.symmetric_difference(set(ordinary.get("actual_changed_paths", []))))))
    if schedule is None:
        schedule,_ = effective_schedule(root,state,intent)
    if unit_schedule(schedule):
        require_writer_frontier(root, state, plan, schedule, boundary, records, settling=True)
    pending = deferral_allowed(schedule, boundary)
    if unit_schedule(schedule):
        from knowledge_staging_schedule import dispatch_authority
        pending = pending or (dispatch_authority(schedule,boundary)[0] == "writer" and not success)
    logical_result = {"ordinary_success": success} if unit_schedule(schedule) else {}
    try:
        receipt = reconcile(root, workflow, k, intent, "result", boundary=boundary, pending=pending,state=state,
                            **logical_result)
    except CheckError as exc:
        stop = observation_stop(k, schedule, boundary, records, exc, "result", boundary_ref=active,
                                preflight_ref=boundary["preflight"])
        if stop:
            raise stop from exc
        raise
    receipt.update(boundary=active, ordinary_return=request["return"], ordinary_evidence=request["ordinary_evidence"],
                   ordinary_acceptance=request["acceptance"], ordinary_success=success, dispatch_claim=claim)
    if unit_schedule(schedule):
        previous_ref, previous = latest(root, workflow, k)
        from knowledge_staging_schedule import logical_migration
        receipt["unit_debt"] = unit_debt_checkpoint(
            intent, schedule, boundary, pointer(root, workflow, boundary["preflight"]),
            receipt, previous_ref, previous, ordinary_success=success,migration=logical_migration(plan),
            prior_records=records, s=s_profile(k), boundary_ref=active)
    from knowledge_execution_units import unit_edits, verify_unit_edits
    edits = unit_edits(root, state, boundary, actual, records)
    if edits is not None:
        receipt["unit_edits"] = edits
        verify_unit_edits(root, state, boundary, receipt, actual, records, historical=False)
    if success and "execution_unit_id" in boundary:
        from knowledge_execution_units import make_completion, verify_completion
        receipt["execution_unit_completion"] = make_completion(root, boundary, actual,
                                                               state=state,plan=plan,records=records)
        verify_completion(root, boundary, receipt, payload, actual,
                          state=state,plan=plan,records=records)
    from knowledge_execution_units import handover_checkpoint
    transfer=handover_checkpoint(root,plan,boundary,receipt,actual)
    if transfer is not None:
        receipt["unit_handover"]=transfer
    from workflow_definition import b4_profile
    if b4_profile(k):
        from impact_handoff_normalization import capture_mutation_delta,ImpactError
        try:
            receipt["mutation_delta"]=capture_mutation_delta(root,state,boundary,actual)
        except ImpactError as exc:
            reject(str(exc))
    if boundary["state"]=="PREPARE_CODEBASE" and success and state.get("execution",{}).get("max_review_cycles") is not None:
        from knowledge_stage_evidence import verify_preparation
        receipt["stage_dependencies"]=verify_preparation(root,state,payload)
    if boundary["role"] == "tester" and state["execution"].get("stage_clock"):
        from knowledge_stage_evidence import tester_plan, dependent_evidence
        if tester_plan(root, state) != boundary.get("tester_plan"):
            reject("Tester plan differs from pinned dispatch")
        receipt["tester_plan"] = boundary["tester_plan"]
        projection=payload["result"]["pre_test_report" if boundary["state"]=="PRE_IMPLEMENT_TESTING" else "test_report"]
        if success or projection.get("report_ref") or state["execution"]["dispatch_return"].get("delivered_report"):
            from knowledge_transition import delivered_report
            from knowledge_stage_evidence import validate_tester_delivery
            receipt["tester_delivery"]=delivered_report(root,state,payload)
            raw=pointer(root,workflow,receipt["tester_delivery"],json=False)
            from workflow_definition import b2_profile
            if (success and not b2_profile(k)
                    and "delivery_dependencies" not in state["execution"]["dispatch_return"]):
                # Keep existing success receipt shape for legacy sealed cycles.
                receipt["stage_dependencies"]=dependent_evidence(root,state,payload)
            else:
                receipt["stage_dependencies"]=validate_tester_delivery(root,state,raw,
                    result=projection,event=payload["proposed_event"])
    return {"receipt": receipt, "ordinary_report": report,
            "resolution": {"contract": RESOLUTION, "workflow_id": workflow, "dispatch_id": boundary["dispatch_id"],
                           "boundary": active, "outcome": "accepted" if success else "failed",
                           "diagnostic": request["ordinary_evidence"], "return": request["return"], "acceptance": request["acceptance"], "claim": claim,
                           **lifecycle_fields}}


def commit_resolution(root, state, request, *, review=False, finalization_journal=None, normalize=False):
    if normalize and finalization_journal is None:
        reject("Normalized return requires prepared finalization journal")
    proposal = resolve(root, state, request, review=review, normalize=normalize)
    k, _, workflow = context(root, state)
    resolution = proposal["resolution"]
    updated = copy.deepcopy(k)
    if review:
        updated["review"] = proposal["review"]
    else:
        if not same_reconciliation(proposal["receipt"], pointer(root, workflow, request["receipt"])):
            reject("Result receipt differs from actual reconciliation")
        resolution["receipt"] = request["receipt"]
        updated["results"].append({"dispatch_id": resolution["dispatch_id"], "evidence": request["receipt"]})
    from knowledge_finalization import read_prepared, verify_committed
    prepared = read_prepared(root, workflow, resolution["boundary"])
    if prepared or finalization_journal is not None:
        if not prepared or finalization_journal != prepared[0]:
            reject("Prepared finalization requires exact core facade; legacy commit refused")
        resolution["finalization_journal"] = finalization_journal
        verify_committed(root,workflow,pointer(root,workflow,resolution["boundary"]),resolution)
    if pointer(root, workflow, request["resolution"]) != resolution:
        reject("Resolution evidence differs from actual result")
    from knowledge_artifact_history import publish as publish_artifacts
    boundary=pointer(root,workflow,resolution["boundary"])
    publish_artifacts(root,workflow,boundary,resolution,None if review else proposal["receipt"])
    updated.setdefault("boundary_history", []).append(request["resolution"])
    updated["expected_review" if review else "outstanding_boundary"] = None
    updated.pop("dispatch_claim", None)
    closed(root, workflow, updated)
    result = {"outcome": "resolved", "project_knowledge": updated,
              "ordinary_success": resolution["outcome"] == "accepted"}
    if review and "completed_review_cycle" in resolution:
        result["completed_review_cycle"] = resolution["completed_review_cycle"]
    return result


def verify_finalization_before_cas(root,state,request,proposal,expected_sha):
    """Recheck live evidence after staging bytes, before the sole state commit."""
    from knowledge_finalization import check_prepared, verify_committed
    from knowledge_result_lineage import matches
    from knowledge_provenance import check_live
    from knowledge_lifecycle import current_binding, for_resolution
    k,intent,workflow=context(root,state)
    if k.get("outstanding_boundary") and k.get("expected_review"):
        reject("Ambiguous finalization boundaries before CAS")
    active=k.get("outstanding_boundary") or k.get("expected_review")
    if active != request["boundary"]:
        reject("Finalization boundary changed before CAS")
    boundary=pointer(root,workflow,active)
    review=boundary["contract"]==REVIEW
    claim=require_claim(root,workflow,k,active,boundary)
    prepared=check_prepared(root,workflow,active,request,expected_sha)
    if not prepared or prepared[0]!=proposal["journal"]:
        reject("Finalization preimage or journal changed before CAS")
    expected_index=[prepared[1]["index_entry"]] if "acceptance" in request else []
    if matches(state,boundary["dispatch_id"])!=expected_index:
        reject("Original ordinary index changed before CAS")
    candidate=copy.deepcopy(state)
    candidate["metadata"]["raw_context"]["agent_outputs"]=proposal["agent_outputs"]
    normalize=finalization_normalizes(root,workflow,k,boundary,request,prepared)
    fresh=resolve(root,candidate,{**request,"acceptance":proposal["acceptance"]},review=review,normalize=normalize)
    resolution=pointer(root,workflow,proposal["resolution"])
    if review:
        if (fresh["resolution"]["receipt"]!=proposal["receipt"]
                or fresh["review"]!=proposal["project_knowledge"].get("review")
                or fresh["resolution"].get("completed_review_cycle")!=proposal.get("completed_review_cycle")
                or {**fresh["resolution"],"finalization_journal":proposal["journal"]}!=resolution):
            reject("Reviewer finalization projection changed before CAS")
    elif (fresh["receipt"]!=pointer(root,workflow,proposal["receipt"])
            or {**fresh["resolution"],"receipt":proposal["receipt"],
                "finalization_journal":proposal["journal"]}!=resolution):
        reject("Finalization evidence changed before CAS")
    journal=verify_committed(root,workflow,boundary,resolution)
    if matches(candidate,boundary["dispatch_id"])!=[journal["index_entry"]]:
        reject("Finalization projection changed before CAS")
    closed(root,workflow,proposal["project_knowledge"])
    provenance,owner=check_live(root,state,intent)
    binding=current_binding(root,workflow)
    if (provenance!=boundary.get("intent_provenance") or owner!=boundary.get("native_owner")
            or (binding["session_sha256"] if binding else None)!=owner
            or (k.get("recovery_authority") and boundary.get("owner_epoch")!=len(k.get("owner_transfers",[])))):
        reject("Finalization owner or intent provenance changed before CAS")
    worktree.verify_identity(root,state)
    worktree.require_parent_idle(root,workflow)
    if for_resolution(root,workflow,active,boundary,claim)!=resolution.get("native_lifecycle"):
        reject("Finalization lifecycle changed before CAS")


def finalize_return(root, state, request, *, expected_sha):
    """Prepare one atomic index + resolution publication using the pinned profile.

    The caller holds the existing state lock. Only the returned state fragment
    is authoritative after CAS; content-addressed evidence may be left orphaned
    by a pre-CAS failure. No stage transition or agent retry is performed.
    """
    from knowledge_request_validation import validate_request
    from knowledge_result_lineage import index, matches
    from knowledge_provenance import check_live, store
    from knowledge_lifecycle import current_binding, for_resolution
    from knowledge_finalization import check_prepared, prepare as prepare_journal, committed_status, supports_finalization

    validate_request("finalize-return", request)
    k, intent, workflow = context(root, state)
    from workflow_definition import b2_profile, harness_profile
    if ("context_observation" in request)!=harness_profile(k):
        reject("Finalization context observation requires the pinned harness profile")
    worktree.verify_identity(root, state)
    worktree.require_parent_idle(root, workflow)
    if k.get("outstanding_boundary") and k.get("expected_review"):
        reject("Ambiguous outstanding finalization boundaries")
    active = k.get("outstanding_boundary") or k.get("expected_review")
    if active != request["boundary"]:
        acknowledged=committed_status(root,state,request=request)
        if acknowledged is not None:
            return {**acknowledged,"outcome":"already_committed","publication_status":"committed"}
        reject("Finalization requires the exact outstanding boundary")
    boundary = pointer(root, workflow, active)
    if not supports_finalization(boundary):
        reject("Finalization requires a supported mutation or review boundary")
    review=boundary["contract"]==REVIEW
    if not review and "review_report" in request:
        reject("Review report pointer is only valid for a reviewer boundary")
    prepared=check_prepared(root,workflow,active,request,expected_sha)
    normalize=finalization_normalizes(root,workflow,k,boundary,request,prepared)
    if k.get("correction_boundary") or k.get("partial_recovery"):
        reject("Unsettled correction or partial recovery blocks finalization")
    previous=matches(state,boundary["dispatch_id"])
    indexed="acceptance" in request
    if previous and not indexed:
        reject("Indexed return requires original-evidence reconciliation; no reindexing")
    if indexed and len(previous)!=1:
        reject("Original acceptance requires exactly one existing indexed return")
    closed(root, workflow, k)
    claim = require_claim(root, workflow, k, active, boundary)

    def fence():
        provenance, owner = check_live(root, state, intent)
        binding = current_binding(root, workflow)
        if (provenance != boundary.get("intent_provenance")
                or owner != boundary.get("native_owner")
                or (binding["session_sha256"] if binding else None) != owner
                or (k.get("recovery_authority") and
                    boundary.get("owner_epoch") != len(k.get("owner_transfers", [])))):
            reject("Finalization owner or intent provenance differs from boundary")
        worktree.require_parent_idle(root, workflow)
        return for_resolution(root, workflow, active, boundary, claim)

    lifecycle = fence()
    payload, _, report = actual_return(root, state, workflow, boundary, request, require_index=False,normalize=normalize)
    if (report["dispatch_boundary"]["outcome"] != "verified"
            or report["transition"]["in_allowed_events"] is not True):
        reject("Ordinary boundary or allowed event unverified; retain outstanding boundary")
    if indexed:
        # Legacy aliases do not establish digests. Require original explicit
        # pins supplied by the caller, never derive them from the index.
        acceptance=request["acceptance"]
        if pointer(root,workflow,acceptance)!=report:
            reject("Original indexed acceptance differs from live checker")
    else:
        acceptance=store(root,workflow,"finalization-acceptance",report)
    candidate=copy.deepcopy(state)
    entry = {
        "result_contract": "result-contract/v1", "dispatch_id": boundary["dispatch_id"],
        "agent": payload["agent"], "variant": payload["variant"],
        "result_ref": request["return"]["ref"], "acceptance_ref": acceptance["ref"],
    }
    if b2_profile(k):
        # Reuse protected candidate ingestion on a private copy, not a
        # separate state publication. Existing candidate identity is exact.
        from knowledge_result_lineage import ingest
        projection=ingest(root,state,{**request,"acceptance":acceptance},normalize=normalize)
        candidate["metadata"]["raw_context"]["agent_outputs"]=projection["agent_outputs"]
        entry={**entry,"candidate":projection["candidate"]}
        if indexed and previous!=[entry]:
            reject("Original indexed return differs from exact supplied evidence")
    elif indexed:
        if previous!=[entry]:
            reject("Original indexed return differs from exact supplied evidence")
    else:
        index(candidate).append(entry)
    # Resolve against the in-memory ordinary index, never an independently
    # published acceptance. Existing live delta, reconciliation and evidence
    # validators still run, including a second check in commit_resolution.
    resolution_request = {**request, "acceptance": acceptance}
    proposal = resolve(root, candidate, resolution_request,review=review,normalize=normalize)
    if review:
        base_resolution=proposal["resolution"]
        receipt=base_resolution["receipt"]
        if ("review_report" in request)!=("review_report" in base_resolution):
            reject("Review report pointer must match actual completed review disposition")
    else:
        receipt = store(root, workflow, "finalization-receipt", proposal["receipt"])
        base_resolution = {**proposal["resolution"], "receipt": receipt}
    journal = prepare_journal(root,workflow,boundary,request,base_resolution,entry,expected_sha,
                              profile=k.get("contract_profile"),normalize=normalize)
    resolution = store(root, workflow, "finalization-journaled-resolution",
                       {**base_resolution, "finalization_journal": journal})
    committed = commit_resolution(root, candidate,
        {**resolution_request, "receipt": receipt, "resolution": resolution},
        review=review,finalization_journal=journal,normalize=normalize)
    if fence() != lifecycle:
        reject("Native lifecycle changed during finalization")
    return {**committed, "outcome": "finalized", "agent_outputs": index(candidate),
            "acceptance": acceptance, "receipt": receipt, "resolution": resolution,
            "journal": journal, "retry_safe": False, "transition_authorized": False}


def complete(root, state):
    k, intent, workflow = context(root, state)
    records = closed(root, workflow, k)
    review = k.get("review")
    if (state["current_state"] != "CODE_REVIEW" or k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim")
            or not review or review["cycle"] != state["execution"]["review_cycle"]
            or not records or records[-1][0]["contract"] != REVIEW
            or not (records[-1][1]["outcome"] == "accepted" or s_deferred_gate(root, state, *records[-1]))
            or records[-1][1]["boundary"] != review["boundary"]):
        reject("Completion requires current actual accepted reviewer and no outstanding boundary")
    final_boundary, final_resolution = records[-1]
    if "completed_review_cycle" in final_resolution and (
            final_resolution["completed_review_cycle"] != review["cycle"]
            or review.get("dispatch_cycle") != final_boundary["cycle"]
            or final_resolution.get("review_report") != {"ref":review["report_ref"],"sha256":review["report_sha256"]}):
        reject("Current accepted review differs from committed completed cycle/report")
    evidence_bytes(root, review["report_ref"], review["report_sha256"])
    output = reconcile(root, workflow, k, intent, "complete", review=review["evidence"],state=state)
    output.update(review_boundary=review["boundary"], review_cycle=review["cycle"],
                  review_report_sha256=review["report_sha256"])
    return output
