#!/usr/bin/env python3
"""Read-only checkpoint commands and the private host-server entry point.

Only the server accepts workflow mutations from its adapter's capability pipe.
Ordinary command-line flags can inspect or preview but cannot publish state.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from check_knowledge_targets import (
    ArgumentParser, CheckError, digest_bytes, evidence_bytes, sha_arg, strict_json,
    valid_workflow_id, make_scope_check, ignored_runtime_ref,
)
from knowledge_native import journal
from workflow_definition import (TERMINAL, requires_default, lifecycle_kind, phase_kind,
    default_live_enabled, reject_retired_knowledge)
from knowledge_bootstrap import propose, verify_default_policy


def refuse(message: str) -> None:
    raise CheckError("runtime_knowledge_invalid", message)


def obj(value: object, label: str) -> dict:
    if not isinstance(value, dict):
        refuse(f"{label}: expected object")
    return value


def knowledge_runtime_errors(root: Path, state: dict) -> list[str]:
    """Core v6 runs the candidate reader; legacy envelopes carry no knowledge reader.

    The definition-version resume gate for legacy records belongs to the runtime
    validator. A retired pilot, profile or native journal is returned as an error.
    """
    try:
        kind = lifecycle_kind(state)
        if kind == "core":
            verify_default_policy(root,state)
            journal(root,state)  # A retained native journal cannot silently become core.
            if state.get("current_state") in TERMINAL:
                from knowledge_recovery import historical
                historical(root,state)
                return []
            if not default_live_enabled():
                return ["Default v6 execution is staged; activation requires later batches"]
            from knowledge_candidate_validation import candidate_errors
            return candidate_errors(root,state)
        workflow = state.get("workflow_id")
        if kind == "legacy" and isinstance(workflow, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", workflow):
            journal(root, state)
        return []
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        return [str(exc)]


def main(argv: list[str] | None = None) -> int:
    if (sys.argv[1:] if argv is None else argv) == ["--host-server"]:
        from knowledge_operations import host_server
        return host_server()
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--state", required=True)
    parser.add_argument("--core-request",help="immutable request/source evidence; use core-request-build and core-request-preflight for non-authorizing previews")
    parser.add_argument("--expected-state-sha256", type=sha_arg,help="exact canonical state preimage; conflict requires reload/reconciliation, not blind retry")
    parser.add_argument("--phase", choices=("bootstrap", "scope-plan", "verify",
                                         "core-admission-refusal", "core-prepare", "core-arm", "core-resolve", "core-commit",
                                         "core-review-prepare", "core-review-arm", "core-review-resolve",
                                         "core-review-commit", "core-complete", "core-no-start", "core-recovery-status", "core-interrupted", "core-record-partial", "core-recover-parent", "core-recover-writer", "core-recover-lock", "core-recover-orphan-arm", "core-history", "core-request-build", "core-request-preflight", "activation-plan", "activation-intent"), required=True)
    parser.add_argument("--preflight-operation",choices=("transition-publish","ordinary-publish","activation-plan","activation-intent","core-prepare","core-review-prepare","amend-staging-schedule","finalize-return"))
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
            phase_kind(state, args.phase)
        except ValueError as exc:
            refuse(str(exc))
        # phase_kind admits only core v6 for every remaining phase. The same structured
        # ownership check applies to every executable phase, not merely persisted
        # validation: a retained native journal must not be relabelled as core.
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
                if args.phase=="core-admission-refusal":
                    from knowledge_recovery import admission_refusal
                    output.update(admission_refusal(root,state,request))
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
            try:
                reject_retired_knowledge(k)
            except ValueError as exc:
                refuse(str(exc))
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
        else:  # verify; phase_kind admitted core v6 only
            if any((args.implementation_plan,args.planned_path,args.propose_opt_in_bootstrap,args.supersede_rationale,
                    args.dispatch_id,args.dispatch_baseline,args.dispatch_baseline_sha256,args.allow_pending,args.capture_boundary)):
                refuse("Core verification is read-only and accepts no legacy checkpoint arguments")
            issues=knowledge_runtime_errors(root,state)
            if issues:
                refuse("; ".join(issues))
            output.update(outcome="verified")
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
