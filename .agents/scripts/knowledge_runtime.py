#!/usr/bin/env python3
"""Read-only checkpoint commands and the private host-server entry point.

Only the server accepts workflow mutations from its adapter's capability pipe.
Ordinary command-line flags can inspect or preview but cannot publish state.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from check_knowledge_targets import (
    ArgumentParser, CheckError, INTENT_CONTRACT, RECONCILE_CONTRACT,
    bind_intent, checked_paths, digest_bytes, evidence_bytes, evidence_json,
    load_intent, prospective_preview, reconcile_intent, sha_arg, strict_json,
    validate_policy_snapshot, valid_workflow_id, canonical_digest, capture_v2_baseline,
    make_scope_check, ignored_runtime_ref,
)
from knowledge_native import journal, verify_history, boundary_for, native_enrollment
from workflow_definition import (DELIVERY, TERMINAL, definition_error, requires_default,
    lifecycle_kind, phase_kind, default_live_enabled)
from knowledge_bootstrap import propose, verify_default_policy

PILOT = "knowledge-v2-pilot"
PLAN_CHECK = "knowledge-plan-check/v2"
GATE = "knowledge-runtime-gate/v1"
MUTATING = {"PREPARE_CODEBASE", "PRE_IMPLEMENT_TESTING", "IMPLEMENTATION", "TESTING", "REMEDIATION"}
PASS = {"passed", "enabled_no_capture_required", "not_enabled"}
FIELDS = {"mode", "adoption_ref", "policy", "plan_check", "intent", "results", "review", "completion"}


def refuse(message: str) -> None:
    raise CheckError("runtime_knowledge_invalid", message)


def obj(value: object, label: str) -> dict:
    if not isinstance(value, dict):
        refuse(f"{label}: expected object")
    return value


def sha(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        refuse("Expected lowercase SHA-256")
    return value


def evidence_ref(root: Path, workflow: str, pointer: object) -> tuple[str, str, dict]:
    value = obj(pointer, "Evidence pointer")
    if set(value) != {"ref", "sha256"}:
        refuse("Expected exactly ref and sha256")
    ref, digest = value["ref"], sha(value["sha256"])
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    if not isinstance(ref, str) or not ref.startswith(prefix) or not ref.endswith(".json"):
        refuse("Knowledge evidence must be in the canonical workflow evidence folder")
    return ref, digest, evidence_json(root, ref, digest)


def marker(state: dict) -> list:
    metadata = state.get("metadata")
    additional = metadata.get("additional_context") if isinstance(metadata, dict) else None
    notes = additional.get("notes") if isinstance(additional, dict) else None
    return [note for note in notes if isinstance(note, str) and note.startswith("project_knowledge=")] if isinstance(notes, list) else []


def approved_paths(state: dict) -> set[str]:
    approval = obj(state.get("approval"), "Approval")
    paths = set()
    for key in ("approved_scope", "approved_verification_scope",
                "approved_remediation_scope", "approved_remediation_verification_scope"):
        values = approval.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
            refuse(f"Pilot requires exact path strings in {key}")
        paths.update(values)
    return paths


def check_result_receipt(value: dict, workflow: str, intent_digest: str, phase: str,
                         *, pending: bool = False) -> None:
    outcomes = PASS | ({"pending"} if pending else set())
    if (value.get("reconcile_contract") != RECONCILE_CONTRACT or value.get("phase") != phase
            or value.get("workflow_id") != workflow or value.get("intent_digest") != intent_digest
            or value.get("outcome") not in outcomes or value.get("findings") != []
            or not isinstance(value.get("pending"), list)
            or bool(value["pending"]) != (value["outcome"] == "pending")
            or type(value.get("enabled")) is not bool
            or (value["outcome"] == "not_enabled") == value["enabled"]):
        refuse(f"Invalid accepted {phase} receipt")
    if value["outcome"] != "pending":
        sha(value.get("snapshot_digest"))


def inspect(root: Path, state: dict) -> dict | None:
    """Verify persisted pilot shape and hash-pinned checkpoint lineage.

    Historical terminal validation does not rerun Git or read mutable plan/docs.
    Runtime state and its expected digests are trusted orchestrator-owned data.
    """
    execution = obj(state.get("execution"), "Execution")
    notes = marker(state)
    kind = lifecycle_kind(state)
    if kind in ("core","native"):
        verify_default_policy(root, state)
        native_enrollment(state)
        refuse("Default v6 requires core adapter phases")
    if "project_knowledge" not in execution:
        if notes:
            refuse("Pilot marker exists without project_knowledge state")
        workflow = state.get("workflow_id")
        if isinstance(workflow, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", workflow):
            journal(root, state)
        return None
    knowledge = obj(execution["project_knowledge"], "Project knowledge")
    if (set(knowledge) not in (FIELDS, FIELDS | {"native_guard"}) or knowledge["mode"] != PILOT
            or state.get("workflow_name") not in DELIVERY
            or not isinstance(knowledge["adoption_ref"], str)
            or not knowledge["adoption_ref"].strip()
            or notes != [f"project_knowledge=v2_pilot; approval_ref={knowledge['adoption_ref']}"]):
        refuse("Invalid pilot enrollment or workflow")
    workflow = state.get("workflow_id")
    if not isinstance(workflow, str):
        refuse("Missing workflow ID")
    valid_workflow_id(workflow)
    _, policy_digest, policy = evidence_ref(root, workflow, knowledge["policy"])
    validate_policy_snapshot(policy, knowledge["policy"]["ref"])
    current = state.get("current_state")
    terminal = current in TERMINAL
    intent = None
    intent_digest = None
    if knowledge["plan_check"] is not None:
        _, _, plan = evidence_ref(root, workflow, knowledge["plan_check"])
        if (plan.get("contract") != PLAN_CHECK or plan.get("workflow_id") != workflow
                or plan.get("policy_digest") != policy_digest or plan.get("outcome") not in PASS
                or plan.get("findings") != [] or not isinstance(plan.get("plan_ref"), str)
                or not isinstance(plan.get("planned_paths"), list)
                or not all(isinstance(p, str) for p in plan["planned_paths"])):
            refuse("Invalid plan-check receipt")
        sha(plan.get("plan_digest"))
    else:
        plan = None
    if knowledge["intent"] is not None:
        ref, intent_digest, intent = evidence_ref(root, workflow, knowledge["intent"])
        if (intent.get("contract") != INTENT_CONTRACT or intent.get("workflow_id") != workflow
                or intent.get("policy_snapshot") != policy):
            refuse("Intent does not belong to pinned workflow policy")
        # A new plan check may coexist with the previous intent during revision.
        # Require identity equality at executable checkpoints, not while replanning.
        if not terminal:
            load_intent(root, ref, intent_digest, workflow)
    if current in MUTATING | {"CODE_REVIEW", "COMPLETED"} and (intent is None or plan is None):
        refuse("Approved plan check and intent are mandatory for this state")
    results = knowledge["results"]
    if not isinstance(results, list):
        refuse("Results must be an ordered list")
    native_entries = journal(root, state)
    accepted_native = {}
    latest = None
    latest_value = None
    seen = set()
    last_by_intent = {}
    intent_order = []
    for entry in results:
        entry = obj(entry, "Result entry")
        if (set(entry) != {"dispatch_id", "evidence"} or not isinstance(entry["dispatch_id"], str)
                or not entry["dispatch_id"].strip() or entry["dispatch_id"] in seen):
            refuse("Result dispatch identity missing or duplicated")
        seen.add(entry["dispatch_id"])
        _, _, value = evidence_ref(root, workflow, entry["evidence"])
        check_result_receipt(value, workflow, sha(value.get("intent_digest")), "result", pending=True)
        if native_entries is not None:
            accepted_native[entry["dispatch_id"]] = value
        if value.get("runtime_gate") != GATE or value.get("dispatch_id") != entry["dispatch_id"]:
            refuse("Result receipt is not bound to this dispatch")
        key = value["intent_digest"]
        last = last_by_intent.get(key)
        if value.get("latest_result_sha256") != (last["sha256"] if last else None):
            refuse("Result receipt sequence has a missing or reordered predecessor")
        if not intent_order or intent_order[-1] != key:
            if key in intent_order:
                refuse("Result sequence returns to an earlier intent")
            intent_order.append(key)
        last_by_intent[key] = entry["evidence"]
        if value.get("intent_digest") == intent_digest:
            latest = entry["evidence"]
            latest_value = value
        elif latest is not None:
            refuse("Current intent result sequence cannot return to an older intent")
    if intent and "previous_intent_ref" in intent:
        cursor = intent
        digest = intent_digest
        lineage = set()
        lineage_order = []
        while digest:
            if digest in lineage:
                refuse("Cyclic intent lineage")
            lineage.add(digest)
            lineage_order.append(digest)
            prior_digest = cursor.get("previous_intent_digest")
            prior_ref = cursor.get("previous_intent_ref")
            if bool(prior_digest) != bool(prior_ref):
                refuse("Incomplete previous intent pointer")
            if not prior_digest:
                break
            prior = evidence_ref(root, workflow, {"ref": prior_ref, "sha256": prior_digest})[2]
            if prior.get("workflow_id") != workflow or prior.get("contract") != INTENT_CONTRACT:
                refuse("Previous intent belongs to another workflow")
            last = last_by_intent.get(prior_digest)
            if (cursor.get("previous_result_ref") != (last["ref"] if last else None)
                    or cursor.get("previous_result_digest") != (last["sha256"] if last else None)):
                refuse("Revision does not pin the last accepted result of its predecessor")
            cursor, digest = prior, prior_digest
        if intent_order != [item for item in reversed(lineage_order) if item in last_by_intent]:
            refuse("Results do not follow the approved intent lineage")
    review_value = None
    review = knowledge["review"]
    if review is not None:
        review = obj(review, "Accepted review")
        if (set(review) != {"cycle", "evidence", "report_ref", "report_sha256"}
                or type(review["cycle"]) is not int or review["cycle"] < 0
                or not isinstance(review["report_ref"], str)):
            refuse("Invalid accepted review identity")
        sha(review["report_sha256"])
        _, _, review_value = evidence_ref(root, workflow, review["evidence"])
        check_result_receipt(review_value, workflow, intent_digest, "review")
        if review_value.get("runtime_gate") != GATE:
            refuse("Review readiness must come from runtime adapter")
        if not latest or review_value.get("latest_result_sha256") != latest["sha256"]:
            refuse("Accepted review readiness does not cover the latest accepted result")
    if current == "COMPLETED":
        if (not latest or latest_value["outcome"] == "pending" or not review
                or review["cycle"] != execution.get("review_cycle")):
            refuse("Completion requires current result and accepted review cycle")
        artifacts = obj(state.get("artifacts"), "Artifacts")
        if artifacts.get("review_report") != review["report_ref"]:
            refuse("Accepted review report differs from runtime artifact")
        _, _, completed = evidence_ref(root, workflow, knowledge["completion"])
        check_result_receipt(completed, workflow, intent_digest, "complete")
        if (completed.get("runtime_gate") != GATE or completed.get("review_cycle") != review["cycle"]
                or completed.get("review_receipt_sha256") != review["evidence"]["sha256"]
                or completed.get("review_report_sha256") != review["report_sha256"]
                or completed.get("snapshot_digest") != review_value.get("snapshot_digest")
                or completed.get("latest_result_sha256") != latest["sha256"]
                or plan["plan_ref"] != intent.get("plan_ref")
                or plan["plan_digest"] != intent.get("plan_digest")
                or set(plan["planned_paths"]) != set(intent.get("planned_paths", []))
                or obj(state.get("approval"), "Approval").get("knowledge_approval_ref") != intent.get("approval_ref")
                or approved_paths(state) != set(intent.get("planned_paths", []))):
            refuse("Completion evidence does not match accepted review, plan, result or approval")
    elif knowledge["completion"] is not None:
        refuse("Completion receipt belongs only to a completed state")
    verify_history(root, state, native_entries, accepted_native)
    return {"native_entries": native_entries, "knowledge": knowledge, "policy": policy, "policy_digest": policy_digest,
            "intent": intent, "intent_digest": intent_digest, "plan": plan, "latest": latest,
            "latest_value": latest_value}


def knowledge_runtime_errors(root: Path, state: dict) -> list[str]:
    # Keep legacy validation cheap; no import-time or live Git checks for v1.
    execution = state.get("execution")
    try:
        kind = lifecycle_kind(state)
        if kind in ("core","native"):
            verify_default_policy(root,state)
            native_enrollment(state)
            if kind == "native":
                refuse("Native v6 execution remains staged pending activation prerequisites")
            journal(root,state)  # A retained native journal cannot silently become core.
            if state.get("current_state") in TERMINAL:
                from knowledge_recovery import historical
                historical(root,state)
                return []
            if not default_live_enabled():
                return ["Default v6 execution is staged; activation requires later batches"]
            from knowledge_candidate_validation import candidate_errors
            return candidate_errors(root,state)
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        return [str(exc)]
    if not isinstance(execution, dict):
        return []
    if "project_knowledge" not in execution and not marker(state):
        workflow = state.get("workflow_id")
        if not isinstance(workflow, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", workflow):
            return []
        if not (root / f".agents/orchestration/runtime/{workflow}-evidence/knowledge-native.json").exists():
            return []
    try:
        inspect(root, state)
        return []
    except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return [str(exc)]


def live(root: Path, args: argparse.Namespace, state: dict, output: dict) -> None:
    error = definition_error(state, state.get("current_state") in TERMINAL)
    if error:
        refuse(error)
    context = inspect(root, state)
    if context is None:
        refuse("No enrolled v2 pilot; use v1 checkpoints")
    k = context["knowledge"]
    workflow = state["workflow_id"]
    if args.phase == "verify":
        boundary_for(root, state, context["native_entries"], "verify")
        output.update(outcome="verified")
        return
    if state.get("current_state") in TERMINAL:
        refuse("Historical state is read-only")
    boundary = boundary_for(root, state, context["native_entries"], args.phase, args.dispatch_id)
    if args.capture_boundary and (args.phase != "preflight" or context["native_entries"] is None):
        refuse("Boundary capture is native preflight only")
    if args.phase == "plan":
        if args.dispatch_id or args.dispatch_baseline or args.dispatch_baseline_sha256 or args.allow_pending:
            refuse("Dispatch arguments apply only to result")
        if args.supersede_rationale and context["intent"] is None:
            refuse("Supersession requires a prior intent")
        if not args.implementation_plan or not args.planned_path:
            refuse("Plan check requires plan and exact proposed paths")
        if obj(state.get("artifacts"), "Artifacts").get("implementation_plan") != args.implementation_plan:
            refuse("Plan reference differs from current runtime artifact")
        paths = checked_paths(root, args.planned_path)
        plan_bytes = evidence_bytes(root, args.implementation_plan)
        common = dict(implementation_plan=args.implementation_plan, planned_path=sorted(paths),
                      policy_snapshot=k["policy"]["ref"], propose_opt_in_bootstrap=args.propose_opt_in_bootstrap)
        if context["intent"] is None:
            prospective_preview(root, argparse.Namespace(**common), output)
        else:
            # Rehearse the cumulative revision against the ORIGINAL registry/baseline.
            # The candidate intent is discarded, never persisted as approval.
            prior = context["intent"]
            bind_intent(root, argparse.Namespace(**common, workflow_id=workflow,
                        approved_plan_sha256=digest_bytes(plan_bytes), approval_ref="candidate-only",
                        baseline=prior["baseline_ref"], baseline_sha256=prior["baseline_digest"],
                        policy_snapshot_sha256=k["policy"]["sha256"],
                        previous_intent=k["intent"]["ref"], previous_intent_sha256=k["intent"]["sha256"],
                        staging_ref=prior["staging_ref"], control_path=prior["control_paths"],
                        previous_result=(context["latest"] or {}).get("ref"),
                        previous_result_sha256=(context["latest"] or {}).get("sha256"),
                        supersede_rationale=args.supersede_rationale), output)
            output.pop("knowledge_intent", None)
        if output["findings"]:
            return
        output.update(contract=PLAN_CHECK, workflow_id=workflow, policy_digest=context["policy_digest"],
                      plan_ref=args.implementation_plan, plan_digest=digest_bytes(plan_bytes),
                      planned_paths=sorted(paths), previous_intent_digest=context["intent_digest"],
                      opt_in_proposal=args.propose_opt_in_bootstrap, superseded_rationales=sorted(set(args.supersede_rationale)))
        return

    if args.implementation_plan or args.planned_path or args.propose_opt_in_bootstrap or args.supersede_rationale:
        refuse("Plan arguments apply only to plan checks")
    intent = context["intent"]
    plan = context["plan"]
    if not intent or not plan:
        refuse("Missing approved plan check or intent")
    if (plan["plan_ref"] != intent["plan_ref"] or plan["plan_digest"] != intent["plan_digest"]
            or set(plan["planned_paths"]) != set(intent["planned_paths"])
            or plan.get("previous_intent_digest") != intent.get("previous_intent_digest")
            or plan.get("superseded_rationales") != intent.get("superseded_rationales")
            or (plan.get("outcome") == "not_enabled") == intent["enabled"]
            or (intent.get("previous_intent_digest") is None and context["policy"]["policy_mode"] == "opt_in"
                and context["policy"]["initial_registry_status"] == "missing"
                and bool(plan.get("opt_in_proposal")) != intent["enabled"])
            or intent["approval_ref"] == "candidate-only"
            or obj(state.get("approval"), "Approval").get("knowledge_approval_ref") != intent["approval_ref"]
            or obj(state.get("artifacts"), "Artifacts").get("implementation_plan") != intent["plan_ref"]
            or approved_paths(state) != set(intent["planned_paths"])):
        refuse("Approved intent does not match checked plan revision or runtime approval scope")
    if args.phase in ("preflight", "result") and context["native_entries"] is not None and k["review"] is not None:
        refuse("Invalidate accepted review before a new mutating dispatch")
    if args.phase in ("preflight", "result") and state.get("current_state") not in MUTATING:
        refuse("Mutating checkpoints require a mutating workflow state")
    if args.phase == "review" and state.get("current_state") not in {"TESTING", "CODE_REVIEW"}:
        refuse("Review readiness requires testing or code review state")
    if args.phase == "complete" and state.get("current_state") != "CODE_REVIEW":
        refuse("Completion check requires CODE_REVIEW")
    if args.phase == "result":
        if not args.dispatch_id or args.dispatch_id in {x["dispatch_id"] for x in k["results"]}:
            refuse("Result requires a new actual dispatch ID")
        if boundary is not None:
            expected = boundary["baseline"]
            if (args.dispatch_baseline is not None or args.dispatch_baseline_sha256 is not None) and (
                    args.dispatch_baseline != expected["ref"] or args.dispatch_baseline_sha256 != expected["sha256"]):
                refuse("Caller baseline differs from native boundary")
            args.dispatch_baseline, args.dispatch_baseline_sha256 = expected["ref"], expected["sha256"]
        if not args.dispatch_baseline or not args.dispatch_baseline_sha256:
            refuse("Result requires a hash-pinned dispatch baseline")
        if args.allow_pending:
            schedule = intent.get("staging_schedule") or {}
            writer = schedule.get("writer_dispatch_id")
            if (state.get("current_state") not in {"PREPARE_CODEBASE", "PRE_IMPLEMENT_TESTING", "IMPLEMENTATION", "REMEDIATION"}
                    or args.dispatch_id not in schedule.get("before_writer_dispatch_ids", [])
                    or writer in {x["dispatch_id"] for x in k["results"]}):
                refuse("Pending is not permitted at this stage or after the writer deadline")
    elif args.dispatch_id or args.dispatch_baseline or args.dispatch_baseline_sha256 or args.allow_pending:
        refuse("Dispatch arguments apply only to result")
    if args.phase in ("review", "complete") and (not context["latest"]
            or context["latest_value"]["outcome"] == "pending"):
        refuse("A current non-pending accepted result is required")
    if args.phase in ("review", "complete") and intent.get("staging_schedule"):
        writer = intent["staging_schedule"]["writer_dispatch_id"]
        if writer not in {x["dispatch_id"] for x in k["results"]}:
            refuse("Approved writer deadline has no accepted result")
    review = k["review"] if args.phase == "complete" else None
    if args.phase == "complete":
        if (not review or review["cycle"] != state["execution"].get("review_cycle")
                or obj(state.get("artifacts"), "Artifacts").get("review_report") != review["report_ref"]):
            refuse("No accepted review for the current cycle")
        evidence_bytes(root, review["report_ref"], review["report_sha256"])
    latest = context["latest"] or {}
    reconcile_intent(root, argparse.Namespace(
        workflow_id=workflow, intent=k["intent"]["ref"], intent_sha256=k["intent"]["sha256"], loaded_intent=intent,
        phase=args.phase, control_path=[], dispatch_baseline=args.dispatch_baseline,
        dispatch_baseline_sha256=args.dispatch_baseline_sha256, allow_pending=args.allow_pending, dispatch_id=args.dispatch_id,
        previous_result=latest.get("ref"), previous_result_sha256=latest.get("sha256"),
        review_receipt=review["evidence"]["ref"] if review else None,
        review_receipt_sha256=review["evidence"]["sha256"] if review else None), output)
    output.update(runtime_gate=GATE, dispatch_id=args.dispatch_id, latest_result_sha256=latest.get("sha256"))
    if boundary is not None:
        output.update(native_id=boundary["native_id"], native_boundary_digest=canonical_digest(boundary))
    if args.capture_boundary and not output["findings"] and output["outcome"] in ("ready", "not_enabled"):
        output["boundary_baseline"] = capture_v2_baseline(root)
    if review:
        output.update(review_cycle=review["cycle"], review_receipt_sha256=review["evidence"]["sha256"],
                      review_report_sha256=review["report_sha256"])


STOP_CODES = ("core_retry_budget_exhausted", "correction_decision_required", "correction_grant_required")


def correction_assessment(root: Path, state: dict) -> dict | None:
    """Read-only S frontier for the one decision the user is asked for; null for every other profile.

    Shows the settled roots, spend, remaining counts and next options. It grants
    nothing: each option publishes through its own guarded operation.
    """
    from workflow_definition import s_profile
    execution = state.get("execution")
    knowledge = execution.get("project_knowledge") if isinstance(execution, dict) else None
    if (not isinstance(knowledge, dict) or state.get("current_state") in TERMINAL
            or not requires_default(state) or not s_profile(knowledge)):
        return None
    from knowledge_core import closed
    from knowledge_retry_policy import pinned_policy
    from knowledge_correction_lineage import (verify_state, pending_boundary, WORKFLOW_KEY, decision_owner,
                                              action_capacity, action_stops)
    workflow = state["workflow_id"]
    policy = pinned_policy(root, knowledge, workflow, workflow_name=state.get("workflow_name"))
    records = closed(root, workflow, knowledge)
    pending = pending_boundary(root, workflow, knowledge)
    # The same verified projection admission uses: settled records, nested children and decisions.
    view = verify_state(root, workflow, knowledge, policy, records, pending=pending)
    total = view["limits"]["workflow"].get(WORKFLOW_KEY, policy["effective"][WORKFLOW_KEY])
    # One action-specific view: the owner's next action, its slot capacity and every applicable stop.
    owner = decision_owner(records, pending)
    capacity = action_capacity(policy, view, owner)
    stops = action_stops(policy, view, owner)
    options = ["request-stop"] if not stops else [
        *(["record-correction-decision:continuation"]
          if not {"root_exhausted", "workflow_exhausted", "slot_exhausted"} & set(stops) else []),
        "extend-retry-budget", "record-correction-decision:defer", "record-correction-decision:redirect",
        "record-correction-decision:classification", "request-stop"]
    return {"correction_head": knowledge.get("correction_head"), "window_id": view["window_id"],
            "stop_reasons": stops, "open_roots": view["open_roots"],
            "pending_checkpoint_root_ids": view["pending_checkpoint_root_ids"],
            "roots": {rid: {"status": root["status"], "rounds": root["rounds"], "cap": root["cap"],
                            "remaining": root["cap"] - root["rounds"], "parents": root["parents"],
                            "aliases": root["aliases"]} for rid, root in view["roots"].items()},
            "slot_spend": view["slot_spend"],
            "action": None if capacity is None else {
                "slot_id": capacity["slot_id"], "role": capacity["role"], "category": capacity["category"],
                "remaining": capacity["remaining"], "stops": capacity["stops"]},
            "workflow": {"spend": view["workflow_spend"], "limit": total, "remaining": total - view["workflow_spend"]},
            "streak": view["streak"], "deferred_keys": view["deferred_keys"], "options": options}


def _writers_settled(root, workflow, knowledge, files):
    """A removed live marker is not a handback. Pair each durable reservation with its own proof."""
    from knowledge_core import pointer
    from knowledge_operations import _attempts
    from knowledge_recovery import _worker_ref, _verify_worker_terminal
    parents = {attempt["attempt_id"]: (attempt, chain)
               for attempt, _, chain in _attempts(root, workflow, knowledge, historical=True)}
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    terminals = {name for name in files if name.startswith("core-writer-terminal-")}
    for name in files - terminals:
        ref = prefix + name
        raw = evidence_bytes(root, ref)
        writer = strict_json(raw, ref, "invalid_attempt")
        parent = parents.get(writer["attempt_id"])
        if not parent or writer["contract"] != "knowledge-core-delegated-writer/v1":
            return False
        attempt, chain = parent
        identity = canonical_digest({"attempt_id": writer["attempt_id"], "child_id": writer["child_id"]})
        if (ref != _worker_ref(workflow, writer) or writer["workflow_id"] != workflow
                or writer["role"] != "worker" or attempt["role"] != "implementer"
                or writer["claim"] != attempt["claim"] or not chain.get("started")
                or writer["parent_id"] != pointer(root, workflow, chain["started"], historical=True)["child_id"]
                or not writer["child_id"].startswith(writer["parent_id"] + ".")
                or not writer["allowed_paths"] or not set(writer["allowed_paths"]) <= set(attempt["allowed_paths"])
                or writer["workspace_record"]["attempt_id"] != identity
                or writer["workspace_record"]["path"] != writer["workspace"]):
            return False
        digest = digest_bytes(raw)
        terminal = "core-writer-terminal-" + digest + ".json"
        if terminal in terminals:
            terminals.remove(terminal)
            value = strict_json(evidence_bytes(root, prefix + terminal), prefix + terminal, "invalid_attempt")
            _verify_worker_terminal(workflow, {"ref": ref, "sha256": digest}, writer, value)
        else:
            marker = {"ref": prefix + "core-delegated-writer-live.json", "sha256": digest, "value": writer}
            if attempt["status"] != "interrupted" or marker not in attempt["retired_markers"]:
                return False
    return not terminals


def _inventory_workflow(root, path, controls, *, audit=False):
    """Separate live controls from retained terminal audit diagnostics."""
    from knowledge_transition import model
    from validate_runtime_state import validate_model_state
    from knowledge_operations import _pending_integration, _pending_interruptions, _records
    from knowledge_candidate_validation import candidate_errors
    from knowledge_core import pointer
    workflow = path.stem
    valid_workflow_id(workflow)
    ref = path.relative_to(root).as_posix()
    raw = evidence_bytes(root, ref)
    state = strict_json(raw, ref, "invalid_request")
    if (state["workflow_id"] != workflow or state.get("workflow_definition_version") != 6
            or not re.fullmatch(r"wf_[a-z0-9_]+", state["workflow_name"]) or validate_model_state(root, path)):
        refuse("Incomplete workflow model or state")
    kind = lifecycle_kind(state, bootstrap=True)
    phase = state["current_state"]
    owner, _, terminal = model(root, state["workflow_name"])[0][phase]
    reasons = list(controls)
    if not terminal or phase not in ("COMPLETED", "CANCELLED"):
        reasons.append("nonterminal" if not terminal else "deferred")
    k = state["execution"].get("project_knowledge", {})
    for key in ("outstanding_boundary", "expected_review", "dispatch_claim", "correction_boundary",
                "correction_claim", "plan_control_window", "partial_recovery"):
        if k.get(key):
            reasons.append(key)
    if _pending_integration(root, state, historical=True):
        reasons.append("pending_publication")
    claimed = {record["result"]["attempt_id"] for _, record in _records(root, state, historical=True)
               if record["status"] == "committed" and record["request"]["action"] in ("claim", "correction-claim")}
    if claimed != k.get("attempts", {}).keys():
        reasons.append("unmatched_claim")
    for aid, pin in k.get("attempts", {}).items():
        attempt = pointer(root, workflow, pin, historical=True)
        if attempt["attempt_id"] != aid or attempt["workflow_id"] != workflow:
            refuse("Attempt does not belong to this workflow")
        if attempt["status"] not in ("integrated", "rejected", "interrupted"):
            reasons.append("outstanding_attempt")
            break
    if any(_pending_interruptions(root, state, historical=True)):
        reasons.append("interruption_cleanup_pending")
    evidence = path.with_name(workflow + "-evidence")
    journals = set()
    writers = set()
    if evidence.is_dir():
        for item in evidence.iterdir():
            name = item.name
            if (name in ("core-parent-live.json", "core-delegated-writer-live.json")
                    or name.startswith("core-stop-fence-") or name.endswith(".lock")):
                reasons.append(name)
            elif name.startswith(("core-finalization-journal-", "core-finalization-indexed-hold-")):
                journals.add(item.relative_to(root).as_posix())
            elif name.startswith("core-writer-"):
                writers.add(name)
    if writers and not _writers_settled(root, workflow, k, writers):
        reasons.append("unsettled_delegated_writer")
    if journals:
        for pin in k.get("boundary_history", []):
            resolution = pointer(root, workflow, pin, historical=True)
            journal_pin = resolution.get("finalization_journal")
            if journal_pin:
                journals.discard(journal_pin["ref"])
                value = pointer(root, workflow, journal_pin, historical=True)
                if value.get("indexed_hold"):
                    journals.discard(value["indexed_hold"]["ref"])
        if journals:
            reasons.append("unresolved_finalization")
    # Historical quality is diagnostic, not a live writer. Never let this
    # audit short-circuit the independent control checks above.
    warnings = []
    if terminal and audit:
        validate = candidate_errors if kind == "core" else knowledge_runtime_errors
        warnings = ["terminal_audit_failed: " + issue for issue in validate(root, state)]
    if path.read_bytes() != raw:
        refuse("Workflow changed during inventory")
    return {"root": str(root), "workflow_id": workflow, "revision": digest_bytes(raw),
            "state": phase, "status": state["status"], "planner_permitted": owner == "planner",
            "settled": not reasons, "reasons": reasons, "warnings": warnings}


def _inventory_support(root, directory, entries, controls, result):
    """Only the host-owned sibling record can settle a support allocation."""
    import stat
    from datetime import datetime
    import knowledge_process as process

    suffix = ".delegation.json"
    files = {item.name: item for item in directory.iterdir()}
    fields = {"delegation_id", "parent_kind", "workflow_id", "attempt_id", "parent_id", "child_id",
              "host", "status", "started_at", "finished_at"}
    for name, path in files.items():
        info = path.lstat()
        if getattr(info, "st_file_attributes", 0) & 0x400 or stat.S_ISLNK(info.st_mode):
            refuse("Unsafe nested support entry")
        if stat.S_ISDIR(info.st_mode):
            if name + suffix not in files or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", name):
                refuse("Orphan nested support directory")
            continue
        did = name.removesuffix(suffix)
        if (not stat.S_ISREG(info.st_mode) or not name.endswith(suffix)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", did)):
            refuse("Unknown nested support entry")
        ref = path.relative_to(root).as_posix()
        value = strict_json(evidence_bytes(root, ref), ref, "invalid_request")
        if (not isinstance(value, dict) or set(value) != fields or value["delegation_id"] != did
                or not isinstance(value["parent_id"], str) or not value["parent_id"].strip()
                or value["child_id"] != value["parent_id"] + "." + did
                or value["parent_kind"] not in ("workflow", "request", "review")
                or value["status"] not in ("active", "finished")
                or (value["status"] == "active") != (value["finished_at"] is None)):
            refuse("Invalid nested support delegation")
        process.validate_identity(value["host"])
        started = datetime.fromisoformat(value["started_at"])
        finished = (datetime.fromisoformat(value["finished_at"]) if value["status"] == "finished" else started)
        if not started.tzinfo or not finished.tzinfo or finished < started:
            refuse("Invalid nested support timestamps")
        workflow = value["workflow_id"]
        aid = value["attempt_id"]
        if value["parent_kind"] == "workflow":
            if not isinstance(workflow, str) or workflow + ".json" not in entries:
                refuse("Unknown nested support workflow")
            valid_workflow_id(workflow)
            if aid is not None:
                state_ref = entries[workflow + ".json"].relative_to(root).as_posix()
                state = strict_json(evidence_bytes(root, state_ref), state_ref, "invalid_request")
                if not isinstance(aid, str) or aid not in state["execution"]["project_knowledge"].get("attempts", {}):
                    refuse("Unknown nested support attempt")
        elif workflow is not None or aid is not None:
            refuse("Unexpected workflow on standalone support")
        if value["status"] == "active":
            if workflow:
                controls.setdefault(workflow, []).append("nested_support_active")
                continue
            if process.liveness(value["host"])["status"] != "exited":
                result["controls"].append({"root": str(root), "delegation_id": did, "reason": "nested_support_active"})
                continue
        result["ignored"].append(str(files.get(did, path)))
    if files.keys() != {entry.name for entry in directory.iterdir()}:
        refuse("Nested support changed during inventory")


def _inventory_root(root, result, *, audit=False):
    import stat
    directory = root
    for part in (".agents", "orchestration", "runtime"):
        directory /= part
        try:
            entry = directory.lstat()
        except FileNotFoundError:
            return
        if not stat.S_ISDIR(entry.st_mode) or getattr(entry, "st_file_attributes", 0) & 0x400:
            refuse("Unsafe runtime directory")
    entries = {entry.name: entry for entry in directory.iterdir()}
    controls = {}
    for name, path in entries.items():
        entry = path.lstat()
        if stat.S_ISLNK(entry.st_mode) or getattr(entry, "st_file_attributes", 0) & 0x400:
            refuse("Unsafe runtime entry")
        if name == "__pycache__" and stat.S_ISDIR(entry.st_mode):
            continue
        if name == "nested-support" and stat.S_ISDIR(entry.st_mode):
            _inventory_support(root, path, entries, controls, result)
            continue
        if name in (".advisor-sessions", "review-evidence") and stat.S_ISDIR(entry.st_mode):
            result["ignored"].append(str(path))
            continue
        if name.endswith("-evidence") and stat.S_ISDIR(entry.st_mode):
            if name.removesuffix("-evidence") + ".json" not in entries:
                result["complete"] = False
        elif not stat.S_ISREG(entry.st_mode):
            result["complete"] = False
        elif name.endswith(("-core-update.lock", "-bootstrap.lock")):
            suffix = "-core-update.lock" if name.endswith("-core-update.lock") else "-bootstrap.lock"
            workflow = name.removesuffix(suffix)
            if workflow + ".json" not in entries:
                result["complete"] = False
            controls.setdefault(workflow, []).append("publication_lock")
        elif not name.endswith((".json", "-core-update.guard")) and name not in (".gitkeep", ".gitignore"):
            result["complete"] = False
    for name, path in entries.items():
        if name.endswith(".json"):
            try:
                result["workflows"].append(_inventory_workflow(root, path, controls.get(path.stem, ()), audit=audit))
            except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
                result["complete"] = False
    if entries.keys() != {entry.name for entry in directory.iterdir()}:
        result["complete"] = False


def inventory(root, *, audit=False):
    """Read each physical checkout independently; an ID shared across roots is not an exemption."""
    from check_knowledge_targets import git, require_git_root, evidence_membership_pass
    result = {"complete": True, "roots": [], "workflows": [], "ignored": [], "controls": []}
    try:
        root = root.resolve(strict=True)
        require_git_root(root)
        raw = git(root, "worktree", "list", "--porcelain", "-z").stdout
        if not raw.endswith(b"\0\0"):
            refuse("Incomplete worktree inventory")
        for record in raw[:-2].split(b"\0\0"):
            first, _, properties = record.partition(b"\0")
            if (not first.startswith(b"worktree ") or not properties
                    or any(item.startswith(b"prunable") for item in properties.split(b"\0"))):
                refuse("Invalid linked worktree record")
            checkout = Path(os.fsdecode(first[len(b"worktree "):])).resolve(strict=True)
            if not checkout.is_dir() or str(checkout) in result["roots"]:
                refuse("Missing or duplicate checkout")
            result["roots"].append(str(checkout))
            with evidence_membership_pass():
                _inventory_root(checkout, result, audit=audit)
        if str(root) not in result["roots"]:
            result["complete"] = False
    except (CheckError, OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError):
        result["complete"] = False
    result["unsettled"] = (not result["complete"] or bool(result["controls"])
                           or any(not row["settled"] for row in result["workflows"]))
    return result


def main(argv: list[str] | None = None) -> int:
    if "--inventory" in (sys.argv[1:] if argv is None else argv):
        parser = ArgumentParser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--inventory", action="store_true", required=True)
        parser.add_argument("--root", type=Path, required=True)
        parser.add_argument("--audit", action="store_true", help="Also report historical terminal diagnostics")
        args = parser.parse_args(argv)
        print(json.dumps(inventory(args.root, audit=args.audit)))
        return 0
    if (sys.argv[1:] if argv is None else argv) == ["--host-server"]:
        from knowledge_operations import host_server
        return host_server()
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--state", required=True)
    parser.add_argument("--core-request",help="immutable request/source evidence; use core-request-build and core-request-preflight for non-authorizing previews")
    parser.add_argument("--expected-state-sha256", type=sha_arg,help="exact canonical state preimage; conflict requires reload/reconciliation, not blind retry")
    parser.add_argument("--phase", choices=("bootstrap", "scope-plan", "plan", "preflight", "result", "review", "complete", "verify", "native-enrollment-check",
                                         "core-correction-prepare", "core-correction-resolve", "core-uncorrectable", "core-admission-refusal", "core-prepare", "core-arm", "core-resolve", "core-commit",
                                         "core-review-prepare", "core-review-arm", "core-review-resolve",
                                         "core-review-commit", "core-complete", "core-no-start", "core-recovery-status", "core-interrupted", "core-record-partial", "core-recover-parent", "core-recover-writer", "core-recover-lock", "core-recover-orphan-arm", "core-history", "core-reject-return", "core-request-build", "core-request-preflight", "activation-plan", "activation-intent"), required=True)
    parser.add_argument("--preflight-operation",choices=("transition-publish","ordinary-publish","activation-plan","activation-intent","core-prepare","core-review-prepare","amend-staging-schedule","finalize-return","record-correction-decision","replace-decision","extend-retry-budget"))
    parser.add_argument("--implementation-plan")
    parser.add_argument("--planned-path", action="append", default=[])
    parser.add_argument("--control-path", action="append", default=[])
    parser.add_argument("--staging-ref")
    parser.add_argument("--verification-revision")
    parser.add_argument("--propose-opt-in-bootstrap", action="store_true")
    parser.add_argument("--supersede-rationale", action="append", type=sha_arg, default=[])
    parser.add_argument("--dispatch-id")
    parser.add_argument("--dispatch-baseline")
    parser.add_argument("--dispatch-baseline-sha256", type=sha_arg)
    parser.add_argument("--allow-pending", action="store_true")
    parser.add_argument("--capture-boundary", action="store_true")
    output = {"outcome": "passed", "findings": [], "transition_authorized": False}
    args=root=state=None
    initial_sha=None
    stale_precheck=False
    diagnostic_details=None
    from knowledge_request_validation import validate_request
    try:
        args = parser.parse_args(argv)
        if (args.phase in ("core-request-build","core-request-preflight")) != bool(args.preflight_operation):
            refuse("Specify --preflight-operation only with core-request-build or core-request-preflight")
        root = args.root.resolve(strict=True)
        raw = evidence_bytes(root, args.state)
        initial_sha=digest_bytes(raw)
        state = obj(strict_json(raw, args.state, "runtime_knowledge_invalid"), "Runtime state")
        try:
            kind = phase_kind(state, args.phase, root=root)
        except ValueError as exc:
            refuse(str(exc))
        if kind == "core":
            # The same structured ownership check applies to every executable
            # phase, not merely persisted validation. A retained native journal
            # must not be relabelled as default core or fresh bootstrap.
            workflow=state["workflow_id"]
            valid_workflow_id(workflow)
            if args.state != f".agents/orchestration/runtime/{workflow}.json":
                refuse("Core operation requires canonical state reference")
            journal(root,state)
        if args.phase != "scope-plan" and (args.control_path or args.staging_ref or args.verification_revision):
            refuse("Scope arguments apply only to staged scope-plan")
        if (args.phase.startswith(("activation-", "core-")) and any((args.implementation_plan,
                args.planned_path, args.propose_opt_in_bootstrap, args.supersede_rationale,
                args.dispatch_id, args.dispatch_baseline, args.dispatch_baseline_sha256,
                args.allow_pending, args.capture_boundary))):
            refuse("Unexpected legacy checkpoint arguments for staged operation")
        preview_phases=("core-request-build","core-request-preflight")
        if args.expected_state_sha256:
            if args.phase not in preview_phases:
                refuse("Expected state digest requires publication or request preview")
            if args.expected_state_sha256!=initial_sha:
                stale_precheck=True
                raise CheckError("state_precondition_mismatch","Stale runtime state digest; reload before retry","$.expected_state_sha256")
        if args.phase=="core-request-build":
            from knowledge_request_validation import build_request
            if not args.core_request:
                refuse("Request build requires explicit input evidence")
            ignored_runtime_ref(root,state["workflow_id"],args.core_request)
            source=obj(strict_json(evidence_bytes(root,args.core_request),args.core_request,
                                   "runtime_knowledge_invalid"),"Request builder input")
            output.update(build_request(root,state,args.preflight_operation,source),
                          outcome="request_draft",preflight_only=True,operation=args.preflight_operation,
                          transition_authorized=False,state_mutated=False)
        elif args.phase=="core-request-preflight":
            # Exact read-only request preview, not routing or cached authority.
            # The real publisher repeats all live checks under CAS.
            if not args.core_request:
                refuse("Preflight requires immutable request evidence")
            ignored_runtime_ref(root,state["workflow_id"],args.core_request)
            request=obj(strict_json(evidence_bytes(root,args.core_request),args.core_request,
                                    "runtime_knowledge_invalid"),"Preflight request")
            operation=args.preflight_operation
            # Activation entrypoints own their shape checks for both CLI paths.
            # Transition and prepare retain their existing preview prechecks.
            if operation not in ("activation-plan","activation-intent"):
                validate_request(operation,request)
            if operation in ("transition-publish","ordinary-publish"):
                from knowledge_transition import proposal, ordinary_update, validate
                validate(root,state,root/args.state)
                preview=(proposal if operation=="transition-publish" else ordinary_update)(root,state,request)
                output.update(outcome="preflight_checked",proposed_state=preview["current_state"])
            elif operation in ("activation-plan","activation-intent"):
                from knowledge_activation import plan_check, bind_checked
                preview=(plan_check if operation=="activation-plan" else bind_checked)(root,state,request)
                output.update(outcome=preview["outcome"],findings=preview["findings"])
            elif operation=="amend-staging-schedule":
                from knowledge_staging_schedule import proposal
                output.update(proposal(root,state,request))
            elif operation in ("record-correction-decision","replace-decision","extend-retry-budget"):
                # Fold-level preview: nothing is retained; publication repeats every check under CAS.
                from knowledge_activation import record_correction_decision, replace_decision, extend_retry_budget
                preview=({"record-correction-decision":record_correction_decision,"replace-decision":replace_decision,
                          "extend-retry-budget":extend_retry_budget}[operation])(root,state,request,preview=True)
                output.update(outcome="preflight_checked",correction=preview.get("correction"))
            elif operation=="finalize-return":
                # Shape and pinned bytes only; no acceptance, journal or
                # candidate is created by preflight. Live CAS revalidates all.
                from knowledge_core import pointer, context
                k,_,workflow=context(root,state)
                active=k.get("outstanding_boundary") or k.get("expected_review")
                if active!=request["boundary"] or (k.get("outstanding_boundary") and k.get("expected_review")):
                    refuse("Finalization preflight requires exact outstanding boundary")
                from knowledge_finalization import supports_finalization, check_prepared
                if not supports_finalization(pointer(root,workflow,active)):
                    refuse("Unsupported finalization boundary")
                for ref in request.values():
                    pointer(root,workflow,ref,json=False)
                check_prepared(root,workflow,active,request,digest_bytes(raw))
                output.update(outcome="preflight_checked",validation_scope="request_and_pinned_bytes_only")
            else:
                from knowledge_core import prepare
                prepare(root,state,request,review=operation=="core-review-prepare")
                output.update(outcome="preflight_checked")
            output.update(preflight_only=True,operation=operation,transition_authorized=False,state_mutated=False)
        elif args.phase.startswith("activation-"):
            from knowledge_activation import plan_check, bind_checked
            if args.state != f".agents/orchestration/runtime/{state.get('workflow_id')}.json":
                refuse("Activation operation requires canonical state reference")
            ignored_runtime_ref(root, state["workflow_id"], args.state)
            if not args.core_request:
                refuse("Activation operation requires request evidence")
            ignored_runtime_ref(root, state["workflow_id"], args.core_request)
            request = obj(strict_json(evidence_bytes(root, args.core_request), args.core_request,
                                      "runtime_knowledge_invalid"), "Activation request")
            output.update((plan_check if args.phase == "activation-plan" else bind_checked)(root, state, request))
        elif args.phase == "core-history":
            from knowledge_recovery import historical
            if args.core_request:
                refuse("Historical audit has no caller-selected evidence")
            if args.state != f".agents/orchestration/runtime/{state.get('workflow_id')}.json":
                refuse("Historical audit requires canonical state reference")
            output.update(historical(root, state))
        elif args.phase.startswith("core-"):
            from knowledge_core import prepare, arm, resolve, commit_resolution, complete
            if args.state != f".agents/orchestration/runtime/{state.get('workflow_id')}.json":
                refuse("Core operation requires canonical state reference")
            ignored_runtime_ref(root, state["workflow_id"], args.state)
            if args.phase == "core-recovery-status":
                from knowledge_recovery import recovery_status
                if args.core_request:
                    refuse("Recovery status has no caller-selected evidence")
                output.update(recovery_status(root,state))
                assessment = correction_assessment(root, state)
                if assessment is not None:
                    output["correction_assessment"] = assessment
            elif args.phase == "core-recover-lock" and not args.core_request:
                # A crash after terminal CAS may leave no pre-existing empty request.
                from knowledge_recovery_control import retained_lock
                output.update(retained_lock(root, state, {}))
            elif args.phase == "core-complete":
                if args.core_request:
                    refuse("Completion has no caller-selected evidence")
                output.update(complete(root, state))
            else:
                if not args.core_request:
                    refuse("Core operation requires request evidence")
                ignored_runtime_ref(root, state["workflow_id"], args.core_request)
                request = obj(strict_json(evidence_bytes(root, args.core_request), args.core_request,
                                          "runtime_knowledge_invalid"), "Core request")
                validate_request(args.phase,request)
                if args.phase in ("core-correction-prepare", "core-correction-resolve", "core-uncorrectable"):
                    from knowledge_return_correction import prepare as correction_prepare, resolve as correction_resolve, uncorrectable
                    output.update({"core-correction-prepare":correction_prepare,"core-correction-resolve":correction_resolve,
                                   "core-uncorrectable":uncorrectable}[args.phase](root,state,request))
                    operation=None
                elif args.phase=="core-admission-refusal":
                    from knowledge_recovery import admission_refusal
                    output.update(admission_refusal(root,state,request))
                    operation=None
                elif args.phase=="core-reject-return":
                    from knowledge_return_rejection import proposal
                    output.update(proposal(root,state,request))
                    operation=None
                elif args.phase in ("core-recover-lock","core-recover-orphan-arm"):
                    from knowledge_recovery_control import retained_lock,orphan_arm
                    output.update({"core-recover-lock":retained_lock,
                                   "core-recover-orphan-arm":orphan_arm}[args.phase](root,state,request))
                    operation=None
                elif args.phase in ("core-no-start","core-interrupted","core-record-partial","core-recover-parent","core-recover-writer"):
                    from knowledge_recovery import no_start, interrupted, retained_parent, retained_writer, partial_mutation
                    output.update({"core-no-start":no_start,"core-interrupted":interrupted,
                                   "core-record-partial":partial_mutation,"core-recover-parent":retained_parent,"core-recover-writer":retained_writer}[args.phase](root,state,request))
                    operation = None
                else:
                    operation = args.phase.split("-")[-1]
                if operation is not None:
                    fn = {"prepare": prepare, "arm": arm, "resolve": resolve, "commit": commit_resolution}[operation]
                    output.update(fn(root, state, request, review=args.phase.startswith("core-review-")))
            output["transition_authorized"] = False
        elif args.core_request:
            refuse("Core request applies only to staged core phases")
        elif args.phase == "scope-plan":
            if not requires_default(state) or state.get("current_state") in TERMINAL:
                refuse("Scope-plan requires nonterminal v6 delivery candidate")
            if any((args.propose_opt_in_bootstrap, args.supersede_rationale, args.dispatch_id,
                    args.dispatch_baseline, args.dispatch_baseline_sha256, args.allow_pending, args.capture_boundary)):
                refuse("Unexpected checkpoint arguments for scope-plan")
            verify_default_policy(root, state)
            workflow = state["workflow_id"]
            if args.state != f".agents/orchestration/runtime/{workflow}.json":
                refuse("Scope-plan requires canonical state reference")
            ignored_runtime_ref(root, workflow, args.state)
            k = state["execution"]["project_knowledge"]
            ignored_runtime_ref(root, workflow, k["policy"]["ref"])
            if k.get("outstanding_boundary") is not None or k.get("expected_review") is not None:
                refuse("Unresolved boundary blocks scope planning")
            if not args.implementation_plan or not args.planned_path:
                refuse("Scope-plan requires plan and exact proposed paths")
            from workflow_definition import core_contract_profile
            core_contract_profile(k)
            verification_revision=None
            if args.verification_revision:
                ignored_runtime_ref(root,workflow,args.verification_revision)
                verification_revision={"ref":args.verification_revision,
                                       "sha256":digest_bytes(evidence_bytes(root,args.verification_revision))}
            output.update(scope_check=make_scope_check(root, workflow, args.implementation_plan,
                          k["policy"]["sha256"], args.planned_path, obj(state.get("artifacts"), "Artifacts"),
                          args.control_path, args.staging_ref,
                          verification_revision=verification_revision,revision_state=state), outcome="scope_checked")
        elif args.phase == "bootstrap":
            if any((args.implementation_plan, args.planned_path, args.propose_opt_in_bootstrap,
                    args.supersede_rationale, args.dispatch_id, args.dispatch_baseline,
                    args.dispatch_baseline_sha256, args.allow_pending, args.capture_boundary)):
                refuse("Unexpected checkpoint arguments for bootstrap")
            output.update(propose(root, args.state, state))
        elif args.phase == "native-enrollment-check":
            # Legacy native enrollment must pass the shared version gate
            # before creating its journal. This check is read-only.
            if kind!="pilot" or state.get("current_state") in TERMINAL or native_enrollment(state)!="legacy-native":
                refuse("Native enrollment check requires live pinned-v5 native pilot")
            if any((args.implementation_plan,args.planned_path,args.propose_opt_in_bootstrap,args.supersede_rationale,
                    args.dispatch_id,args.dispatch_baseline,args.dispatch_baseline_sha256,args.allow_pending,args.capture_boundary)):
                refuse("Native enrollment check accepts no checkpoint arguments")
            output.update(outcome="verified")
        elif kind == "core" and args.phase == "verify":
            if any((args.implementation_plan,args.planned_path,args.propose_opt_in_bootstrap,args.supersede_rationale,
                    args.dispatch_id,args.dispatch_baseline,args.dispatch_baseline_sha256,args.allow_pending,args.capture_boundary)):
                refuse("Core verification is read-only and accepts no legacy checkpoint arguments")
            issues=knowledge_runtime_errors(root,state)
            if issues:
                refuse("; ".join(issues))
            output.update(outcome="verified")
        else:
            live(root, args, state, output)
        code = 1 if output["findings"] else 0
        if code:
            output["outcome"] = "failed"
            # A returned refusal is as binding as a raised refusal. Retain
            # every original finding; this summary is not a skip authorization.
            from runtime_state_publication import failure_operation_outcome
            output["operation_outcome"] = failure_operation_outcome(
                output["findings"][0]["code"],
                publication_requested=False, publication_attempted=False,
                read_only_validation=args.phase in ("activation-plan","activation-intent",
                                                    "core-request-build","core-request-preflight"))
    except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        code = exc.exit_code if isinstance(exc, CheckError) else 2
        diagnostic_details=getattr(exc,"diagnostic_details",None)
        from runtime_state_publication import StateConflictError, failure_operation_outcome
        conflict=isinstance(exc,StateConflictError)
        finding={"code":exc.code if isinstance(exc,CheckError) else
                         "state_precondition_mismatch" if conflict else "input_unreadable",
                 "detail":str(exc)}
        if isinstance(state,dict):
            finding["current_state"]=state.get("current_state")
        if conflict or finding["code"]=="state_precondition_mismatch":
            finding.update(recovery_action="reload_runtime_state",retryable=True)
        if conflict or stale_precheck:
            finding["expected_state_sha256"]=(args.expected_state_sha256 if stale_precheck
                                                else exc.expected_state_sha256)
            finding["observed_state_sha256"]=(initial_sha if stale_precheck
                                                else exc.observed_state_sha256)
        if (isinstance(exc,CheckError) or conflict) and exc.path is not None:
            finding["path"]=exc.path
        if getattr(exc,"request_operation",None):
            finding.update(operation=exc.request_operation,expected=exc.request_expected,
                           recovery_action=exc.recovery_action,retryable=True)
        initial_conflict = (finding["code"] == "registry_conflict"
                            and getattr(exc, "finding_details", {}).get("recovery") == "successor_reapproval")
        if initial_conflict:
            finding.update(exc.finding_details)
            finding.update(recovery_action="successor_reapproval", retryable=False)
        committed_sha=getattr(exc,"committed_state_sha256",None)
        output["state_mutated"]=False
        output.update(outcome="failed" if code == 1 else "error",findings=[finding])
        if finding["code"] in STOP_CODES and root is not None and isinstance(state, dict):
            # A stop must be actionable: show the frontier instead of a bare refusal.
            try:
                assessment = correction_assessment(root, state)
            except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError):
                assessment = None
            if assessment is not None:
                output["correction_assessment"] = assessment
        if getattr(exc,"publication_diagnostic",None):
            output["publication_diagnostic"]=exc.publication_diagnostic
        if getattr(exc,"publication_diagnostic_error",None):
            output["publication_diagnostic_error"]=exc.publication_diagnostic_error
        if committed_sha is not None:
            output.update(publication_status="committed",committed_state_sha256=committed_sha)
        if hasattr(exc,"publication_retry_count"):
            output["publication_retry_count"]=exc.publication_retry_count
        retry_stop=getattr(exc,"publication_retry_stop",None)
        if retry_stop is not None:
            output["publication_retry_stop"]=retry_stop
        output["operation_outcome"] = failure_operation_outcome(
            finding["code"], publication_requested=False,
            publication_attempted=False, stale_precheck=stale_precheck,
            request_action=(exc.recovery_action if getattr(exc,"request_operation",None) else None),
            read_only_validation=(args is not None and args.phase in ("activation-plan","activation-intent",
                                                                    "core-request-build","core-request-preflight")),
            audit_ref=output.get("publication_diagnostic"),committed_sha=committed_sha,
            cleanup_failed=getattr(exc,"publication_cleanup_failed",False),retry_stop=retry_stop)
        if initial_conflict and committed_sha is None:
            # Do not infer prior execution/publication or grant permission to
            # create a successor. The required binding remains refused.
            output["operation_outcome"].update(action="successor_reapproval",
                conflict_kind="initial_registry", retry_safe=False,
                successor_requires_explicit_approval=True)
    if output.get("findings"):
        from knowledge_diagnostics import guidance
        operation=(args.preflight_operation or args.phase) if args is not None else None
        # Presentation only: do not modify the original finding list, checker
        # receipt, immutable journal or publication outcome.
        output["diagnostics"]=[guidance(finding,output.get("operation_outcome"),
            operation=operation,details=diagnostic_details if index==0 else None)
            for index,finding in enumerate(output["findings"])]
    print(json.dumps(output, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
