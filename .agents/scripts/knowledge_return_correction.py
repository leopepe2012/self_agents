"""Harness-only, charged mechanical correction of a completed native return.

Original bytes, facts and parent attempt never move. Uncertain authorship or
workspace drift holds the correction for existing partial/interrupted recovery.
"""
from __future__ import annotations

import argparse
import copy
import json
import re

from check_knowledge_targets import (CheckError, canonical_digest, capture_v2_baseline,
    changed_paths_v2, digest_bytes, evidence_bytes, optional_regular_path, strict_json)
from knowledge_artifact_history import retain_bytes
from knowledge_core import context, pointer, require_claim
from knowledge_lifecycle import inspect_lifecycle
from knowledge_provenance import store
from workflow_definition import harness_profile

HARNESS_CORRECTION_LIMIT = 2
BOUNDARY = "knowledge-core-correction-boundary/v1"
RESOLUTION = "knowledge-core-correction/v1"


def reject(code, message):
    raise CheckError(code, message)


def parent(root, state, *, outstanding=False):
    k, intent, workflow = context(root, state)
    if not harness_profile(k):
        reject("correction_ineligible", "Same-instance correction requires pinned harness profile")
    import knowledge_worktree
    knowledge_worktree.verify_identity(root, state)
    if k.get("correction_boundary") and not outstanding:
        reject("correction_held", "Outstanding correction stays held; use parent no-start/interrupted/partial recovery")
    if k.get("expected_review"):
        reject("correction_not_applicable_review_boundary", "Review boundaries have no mutation baseline; use existing review/rejected-return routes")
    active = k.get("outstanding_boundary")
    if not active:
        reject("correction_ineligible", "An active mutation boundary is required")
    boundary = pointer(root, workflow, active)
    claim = require_claim(root, workflow, k, active, boundary)
    if boundary.get("contract") != "knowledge-core-boundary/v1":
        reject("correction_ineligible", "Correction requires the parent's pinned mutation baseline and allowed paths")
    lifecycle = inspect_lifecycle(root, workflow, active, boundary, claim, owner=boundary.get("native_owner"))
    if lifecycle["status"] != "completed":
        reject("correction_uncertain", "Parent native terminal must be completed; retain boundary for interrupted/partial recovery")
    pointer(root, workflow, boundary["baseline"])
    from knowledge_core import trusted_controls
    delta = changed_paths_v2(root, boundary["baseline"]["ref"],controls=trusted_controls(root,intent))
    if delta - set(boundary["allowed_paths"]):
        reject("correction_uncertain", "Parent delta outside allowed paths: " + ", ".join(sorted(delta - set(boundary["allowed_paths"]))))
    return k, intent, workflow, active, boundary, claim, lifecycle, delta


def split_flow(text):
    parts, start, quote, depth = [], 0, None, 0
    escaped = False
    for index, char in enumerate(text):
        if quote:
            if char == quote and not escaped:
                quote = None
            escaped = char == "\\" and not escaped
        elif char in "\"'":
            quote = char
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[start:index].strip())
            start = index + 1
    if quote or depth:
        reject("correction_ineligible", "Original report projection cannot be recovered")
    parts.append(text[start:].strip())
    return parts


def normalize_pre_rows(raw):
    """Build an in-memory format-only candidate; never write the report."""
    text = raw.decode("utf-8-sig")
    lines = []
    for line in text.splitlines():
        match = re.fullmatch(r"(\s*)-\s*\{(.*)\}\s*", line)
        if match:
            fields = split_flow(match[2])
            for index, field in enumerate(fields):
                lines.append(match[1] + ("- " if index == 0 else "  ") + field)
        else:
            lines.append(line)
    return ("\n".join(lines) + "\n").encode()


def pre_facts(raw):
    """Recover only canonical flat fields or their mechanically equivalent flow row."""
    from knowledge_stage_evidence import pre_projection, yaml_ids, yaml_scalar
    lines = [line for line in normalize_pre_rows(raw).decode("utf-8").splitlines()
             if not re.fullmatch(r"\s+reason:\s*(?:' *'|\" *\")?\s*", line)]
    report = pre_projection(("\n".join(lines) + "\n").encode())
    for key in ("observations", "blockers", "artifact_changes"):
        if key in report:
            report[key] = [{field: yaml_ids(value) if value.strip().startswith("[") else yaml_scalar(value)
                            for field, value in row.items()} for row in report[key]]
    return report


def projection(raw, kind):
    if kind == "pre":
        return pre_facts(raw)
    if kind == "final":
        value = strict_json(raw, "original report", "correction_ineligible")
    else:
        from check_result_contract import extract_payload
        value, errors = extract_payload(raw.decode("utf-8-sig"))
        if errors:
            reject("correction_ineligible", "Original return projection cannot be recovered")
    if not isinstance(value, dict):
        reject("correction_ineligible", "Original projection must be recoverable as an object")
    return value


def refs_in(value, key=""):
    result = set()
    if isinstance(value, dict):
        for field, item in value.items():
            result.update(refs_in(item, field))
    elif isinstance(value, list):
        for item in value:
            result.update(refs_in(item, key))
    elif isinstance(value, str) and (key.endswith("_ref") or key.endswith("_refs")):
        result.add(value)
    return result


def repair_pins(root, facts):
    repairs, evidence = {}, {}
    for ref in sorted(refs_in(facts)):
        cleaned = "".join(char for char in ref if ord(char) >= 32 and ord(char) != 127)
        suffix = re.fullmatch(r"(.+?):\d+(?::\d+)?", cleaned)
        if suffix and not (root / cleaned).is_file():
            cleaned = suffix[1]
        try:
            target = optional_regular_path(root, cleaned)
        except CheckError:
            target = None
        if target is not None:
            evidence[cleaned] = digest_bytes(evidence_bytes(root, cleaned))
            if ref != cleaned:
                repairs[ref] = {"ref": cleaned, "sha256": evidence[cleaned]}
    return repairs, evidence


def canonical_artifacts(state, boundary, request):
    workflow = state["workflow_id"]
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    if boundary["state"] == "PRE_IMPLEMENT_TESTING":
        return "pre", [prefix + "pre-test-report.md", state["artifacts"].get("base_spec_test_manifest")]
    if boundary["state"] == "TESTING":
        return "final", [prefix + "test-report.json"]
    ref = request.get("raw_return") or request.get("return")
    if not isinstance(ref, dict):
        reject("correction_uncertain", "Original ordinary return pointer required")
    return "return", [ref["ref"]]


def remaining(baseline, allowed):
    return {**baseline, "entries": {path: value for path, value in baseline["entries"].items() if path not in allowed}}


def check_context(root, state, boundary, observation_ref, payload=None):
    from check_result_contract import Findings, context_findings
    workflow = state["workflow_id"]
    observation = pointer(root, workflow, observation_ref)
    k = state["execution"]["project_knowledge"]
    correcting = boundary.get("contract") == BOUNDARY
    active = k.get("correction_boundary" if correcting else "outstanding_boundary")
    claim = k.get("correction_claim" if correcting else "dispatch_claim")
    if not active or observation.get("boundary") != active or pointer(root, workflow, active) != boundary:
        reject("correction_uncertain", "Context observation differs from exact current boundary")
    chain = inspect_lifecycle(root, workflow, active, boundary, claim, owner=boundary.get("native_owner"))
    if observation.get("native_lifecycle") != chain:
        reject("correction_uncertain", "Context observation differs from exact native lifecycle")
    dispatch = pointer(root, workflow, boundary["dispatch"])
    if payload is None:
        epochs = observation.get("epochs", [])
        payload = {"context_preflight": {"resolved_model": observation.get("final_actual_model"),
                    "authoritative_gate": epochs[-1].get("selected_gate") if epochs else None}}
    found = Findings()
    verdict = context_findings(payload, dispatch, observation, root, found)
    if correcting and verdict == "violated" and "correction_execution_forbidden" in found.codes():
        reject("correction_execution_forbidden", "Correction child executed a forbidden tool")
    if (verdict == "violated" and found.outcome() == "violated") or (
            verdict == "evidenced" and found.codes() == ["gate_selection_mismatch"]):
        reject("correction_preflight_invalid", "Receipt/context observation is not correctable; completed parent requires core-uncorrectable")
    if verdict != "evidenced" or found.outcome() != "verified":
        reject("correction_uncertain", "Receipt/context evidence is not verified; retain parent for integrity review")
    return observation


def retain_preseal_failure(root, state, report, raw, expected_state_sha256):
    """Preserve exact unsealed PRE evidence; no correction/acceptance authority.

    The ordinary close failure remains a refusal. A recoverable projection is
    needed to identify the report, not to infer that its assertions are valid.
    """
    from knowledge_stage_evidence import tester_plan
    from knowledge_lifecycle import for_resolution
    from workflow_definition import b2_profile
    from check_knowledge_targets import strict_v6_git_boundary
    import knowledge_worktree as worktree
    k, intent, workflow = context(root, state)
    state_ref = f".agents/orchestration/runtime/{workflow}.json"
    evidence_bytes(root, state_ref, expected_state_sha256)
    block = state["execution"]["dispatch_return"]
    active = k.get("outstanding_boundary")
    if state["current_state"] != "PRE_IMPLEMENT_TESTING" or not active or k.get("partial_recovery") or k.get("correction_boundary"):
        reject("correction_uncertain", "Expected current unheld PRE mutation boundary")
    boundary = pointer(root, workflow, active)
    if (boundary.get("contract") != "knowledge-core-boundary/v1" or boundary.get("state") != state["current_state"]
            or boundary.get("role") != "tester" or state.get("active_agent") != "tester"
            or boundary.get("intent_digest") != k["intent"]["sha256"]):
        reject("correction_uncertain", "PRE boundary identity differs")
    claim = require_claim(root, workflow, k, active, boundary)
    if block.get("delivery_revision") or block.get("delivered_report") or block.get("last_verdict") == "delivered":
        # Never snapshot a changed sealed alias as an original preseal report.
        if b2_profile(k):
            from knowledge_delivery_revision import current_revision
            revision = current_revision(root, state, active, boundary)
            if revision is not None:
                return {"action": "inspect_sealed_redelivery", "delivery_revision": revision,
                        "retry_safe": False, "transition_authorized": False}
        return {"action": "reconcile_sealed_delivery", "retry_safe": False, "transition_authorized": False}
    worktree.verify_identity(root, state)
    worktree.require_parent_idle(root, workflow)
    lifecycle = for_resolution(root, workflow, active, boundary, claim)
    if not lifecycle or lifecycle.get("status") != "completed":
        reject("correction_uncertain", "Positive completed parent lifecycle required for preseal recovery")
    from knowledge_core import trusted_controls
    controls=trusted_controls(root,intent)
    strict_v6_git_boundary(root,controls)
    pointer(root, workflow, boundary["baseline"])
    if changed_paths_v2(root, boundary["baseline"]["ref"],controls=controls) - set(boundary["allowed_paths"]):
        reject("correction_uncertain", "PRE delta outside parent scope")
    plan_ref = tester_plan(root, state)
    if plan_ref != boundary.get("tester_plan"):
        reject("correction_uncertain", "PRE plan differs from parent boundary")
    plan = pointer(root, workflow, plan_ref)
    token = block.get("cycle_token")
    if not token or boundary.get("tester_cycle_token", token) != token:
        reject("correction_uncertain", "PRE cycle differs from parent boundary")
    _, paths = canonical_artifacts(state, boundary, {})
    facts = pre_facts(raw)
    if (report != {"ref": paths[0], "sha256": digest_bytes(raw)}
            or state["artifacts"].get("pre_test_report") != paths[0]
            or facts.get("cycle_token") != token
            or facts.get("pre_test_execution_plan_ref") != plan_ref["ref"]
            or facts.get("manifest_ref") != paths[1]
            or facts.get("source_snapshot_ref") != plan.get("source_snapshot_ref")):
        reject("correction_uncertain", "Failed PRE report identity differs from current plan or cycle")
    if not isinstance(paths[1], str):
        reject("correction_uncertain", "Exact PRE manifest unavailable")
    manifest_raw = evidence_bytes(root, paths[1])
    manifest = strict_json(manifest_raw, paths[1], "correction_uncertain")
    if (not isinstance(manifest, dict) or manifest.get("workflow_id") != workflow
            or manifest.get("verification_plan_ref") != plan.get("verification_plan_ref")
            or manifest.get("source_snapshot_ref") != plan.get("source_snapshot_ref")):
        reject("correction_uncertain", "PRE manifest identity differs from current plan")
    originals = []
    for path, data in zip(paths, (raw, manifest_raw)):
        original = {"ref": path, "sha256": digest_bytes(data)}
        if pointer(root, workflow, original, json=False) != data:
            reject("correction_uncertain", "PRE original changed before retention")
        originals.append({"original": original, "snapshot": retain_bytes(root, workflow, data)})
    evidence_bytes(root, state_ref, expected_state_sha256)
    outputs = state.get("metadata", {}).get("raw_context", {}).get("agent_outputs", [])
    if not isinstance(outputs, list):
        reject("correction_uncertain", "PRE result index unavailable")
    indexed = any(isinstance(row, dict) and row.get("dispatch_id") == boundary["dispatch_id"] for row in outputs)
    action = ("reconcile_indexed_return" if indexed else
              "inspect_harness_correction" if harness_profile(k) else "hold_unprofiled_preseal")
    return {"action": action, "workflow_id": workflow, "boundary": active, "claim": claim,
            "dispatch": boundary["dispatch"], "dispatch_id": boundary["dispatch_id"], "cycle_token": token,
            "native_lifecycle": lifecycle, "originals": originals,
            "retry_safe": False, "transition_authorized": False}


def verify_tester_correction_inputs(root, state, parent_boundary, correction=None, *, child_editable=()):
    """Recheck live pins at every correction boundary; never infer freshness.

    Phase, cycle and plan drift always holds. `child_editable` paths are
    artifacts the correction child may rewrite; their pinned digests are judged
    by same_facts (resolve) or retained_attempt_drift (retry), not as drift here.
    """
    from knowledge_stage_evidence import tester_plan
    token = state["execution"].get("dispatch_return", {}).get("cycle_token")
    if (parent_boundary.get("role") != "tester" or parent_boundary.get("state") != state["current_state"]
            or not isinstance(token, str) or not token
            or parent_boundary.get("tester_cycle_token", token) != token
            or (correction is not None and correction.get("cycle_token") != token)):
        reject("correction_uncertain", "Tester correction phase or cycle changed")
    try:
        unchanged = tester_plan(root, state) == parent_boundary.get("tester_plan")
        if correction is not None:
            for ref, digest in correction["evidence"].items():
                if ref not in child_editable:
                    evidence_bytes(root, ref, digest)
    except (CheckError, ValueError, OSError, KeyError, TypeError) as exc:
        reject("correction_uncertain", "Tester correction evidence or freshness drift; retain boundary: " + str(exc))
    if not unchanged:
        reject("correction_uncertain", "Tester plan or dependency drift; retain boundary")


def certainly_unpinnable(root, kind, raw, facts, unpinned):
    """True only when no correction can ever make every unpinned ref resolve.

    A ref is certain only if the delivery validator always resolves it through
    dependency_pointer AND its raw value is non-POSIX (never pinnable) or a
    POSIX path with an absent component. Unsafe pins, unreadable paths and refs
    outside the validator's evidence fields stay unproved; OSError propagates.
    """
    from check_knowledge_targets import relative_posix
    from knowledge_stage_evidence import pre_projection, tester_report_evidence_paths
    try:
        required = tester_report_evidence_paths(pre_projection(raw) if kind == "pre" else facts, pre=kind == "pre")
    except (CheckError, ValueError, KeyError, TypeError, AttributeError):
        return False  # projection unavailable: unproved, so hold
    for ref in unpinned:
        if ref not in required:
            return False
        if relative_posix(ref):
            try:
                if optional_regular_path(root, ref) is not None:
                    return False  # reappeared: classification changes, hold
            except CheckError:
                return False  # symlink/reparse/non-regular: unsafe, not absent
    return True


def tester_failure_policy(root, state, raw, kind, facts, repairs, evidence, error):
    """Classify a refused delivery, not the underlying execution verdict."""
    from knowledge_stage_evidence import validate_tester_delivery
    # Unpinned original evidence cannot be repaired by formatting or repinning:
    # same_facts keeps its raw value, so the validator's result never changes.
    unpinned = [ref for ref in refs_in(facts) if ref not in evidence and ref not in repairs]
    if unpinned:
        return ("missing_original_evidence" if certainly_unpinnable(root, kind, raw, unpinned=unpinned, facts=facts)
                else "invalid_or_stale_evidence")
    if kind == "pre":
        normalized = normalize_pre_rows(raw)
        try:
            if normalized != raw and pre_facts(normalized) == facts:
                validate_tester_delivery(root, state, normalized)
                return "mechanical"
        except (CheckError, ValueError):
            pass
        # The existing producer may supply a missing reason only when it is
        # supported by the retained original/pinned evidence (same_facts).
        # The final validator must still pass; this is not proof of freshness.
        if ("not_executed requires a stated readiness exception reason" in str(error)
                and any(row.get("observation") == "not_executed" and not row.get("reason")
                        for row in facts.get("observations", []))):
            return "targeted_producer_correction"
    else:
        # Probe only exact existing-file ref repairs, preserving all other
        # JSON values. No write, result synthesis, or rerun is authorized.
        def repair(value, key=""):
            if isinstance(value, dict):
                return {field: repair(item, field) for field, item in value.items()}
            if isinstance(value, list):
                return [repair(item, key) for item in value]
            if isinstance(value, str) and (key.endswith("_ref") or key.endswith("_refs")) and value in repairs:
                return repairs[value]["ref"]
            return value
        candidate = repair(facts)
        if candidate != facts:
            from knowledge_bootstrap import canonical_bytes
            try:
                validate_tester_delivery(root, state, canonical_bytes(candidate))
                return "targeted_producer_correction"
            except (CheckError, ValueError):
                pass
    return "invalid_or_stale_evidence"


def retained_attempt_drift(root, workflow, lineage, first, repairs, evidence):
    """True only when pinned-evidence drift is exactly a failed attempt's own output.

    Every drifted ref must lie in the first boundary's allowed paths and hold the
    digest recorded in the last correction_failed resolution's attempt_snapshots.
    Deletion, key changes or any other drift is not proved, so it stays held.
    """
    if set(evidence) != set(first["evidence"]) or set(repairs) != set(first["ref_repairs"]):
        return False
    if any(repairs[ref]["ref"] != first["ref_repairs"][ref]["ref"] for ref in repairs):
        return False
    drifted = {ref for ref, digest in evidence.items() if digest != first["evidence"][ref]}
    if not drifted or not drifted <= set(first["allowed_paths"]):
        return False
    last = pointer(root, workflow, lineage[-1]["resolution"])
    if last.get("outcome") != "correction_failed":
        return False
    retained = {pair["original"]["ref"]: pair["original"]["sha256"] for pair in last.get("attempt_snapshots", [])}
    return all(retained.get(ref) == evidence[ref] for ref in drifted)


def prepare(root, state, request, *, eligibility_only=False, baseline_frontier=None):
    k, _, workflow, active, boundary, claim, lifecycle, delta = parent(root, state)
    lineage = k.get("correction_lineage", {}).get(boundary["dispatch_id"], [])
    if len(lineage) >= HARNESS_CORRECTION_LIMIT:
        reject("correction_limit_exhausted", "Correction budget exhausted; use core-uncorrectable")
    if lineage and lineage[-1].get("resolution") is None:
        reject("correction_held", "Unsettled correction remains charged and held")
    if lineage and pointer(root, workflow, lineage[-1]["resolution"]).get("outcome") == "corrected":
        reject("correction_held", "Correction already settled successfully; continue original delivery with exact corrected evidence")
    did = boundary["dispatch_id"]
    outputs = state.get("metadata", {}).get("raw_context", {}).get("agent_outputs", [])
    block = state["execution"].get("dispatch_return", {})
    # A completed PRE tester transport can remain in runtime state during
    # IMPLEMENTATION. Its seal must not disqualify the implementer's return.
    sealed_tester = boundary["role"] == "tester" and (
        block.get("delivered_report") or block.get("last_verdict") == "delivered")
    if any(isinstance(row, dict) and row.get("dispatch_id") == did for row in outputs) or sealed_tester:
        reject("correction_ineligible", "Indexed, sealed or delivered returns require core-uncorrectable")
    kind, allowed = canonical_artifacts(state, boundary, request)
    if any(not isinstance(path, str) or not path.startswith(f".agents/orchestration/runtime/{workflow}-evidence/") for path in allowed):
        reject("correction_uncertain", "Correction artifacts must be canonical workflow artifacts")
    if kind == "return":
        requested = request.get("raw_return") or request.get("return")
        if lineage:
            first = pointer(root, workflow, lineage[0]["boundary"])
            if requested != first["originals"][0]["original"] or allowed != first["allowed_paths"]:
                reject("correction_uncertain", "Retry must name the exact first original return")
        else:
            pointer(root, workflow, requested, json=False)
    originals = []
    for ref in allowed:
        raw = evidence_bytes(root, ref)
        originals.append({"original": {"ref": ref, "sha256": digest_bytes(raw)}, "snapshot": retain_bytes(root, workflow, raw)})
    # A retry always compares to the parent's first original, never failed edits.
    if lineage:
        first = pointer(root, workflow, lineage[0]["boundary"])
        originals = first["originals"]
    if "preseal_originals" in request:
        if kind != "pre" or request["preseal_originals"] != originals:
            reject("correction_uncertain", "PRE correction differs from retained failed-close originals")
    raw = pointer(root, workflow, originals[0]["snapshot"], json=False)
    facts = projection(raw, kind)
    if kind == "return":
        dispatch = pointer(root, workflow, boundary["dispatch"])
        if any(key in facts and facts[key] != dispatch[key] for key in (
                "result_contract", "dispatch_id", "workflow_id", "current_state", "invocation_kind", "agent", "variant")):
            reject("correction_identity_mismatch", "A contradictory original dispatch identity is not correctable")
    observation = request.get("context_observation")
    if boundary["role"] == "tester":
        verify_tester_correction_inputs(root, state, boundary, first if lineage else None,
                                        child_editable=set(first["allowed_paths"]) if lineage else ())
    if not observation:
        reject("correction_uncertain", "Trusted parent context observation unavailable; retain boundary for interruption recovery")
    check_context(root, state, boundary, observation, facts if kind == "return" else None)
    repairs, evidence = repair_pins(root, facts)
    if lineage and (repairs != first["ref_repairs"] or evidence != first["evidence"]):
        if retained_attempt_drift(root, workflow, lineage, first, repairs, evidence):
            reject("correction_ineligible", "Pinned evidence holds a failed correction attempt's own output; no retry can pass; use core-uncorrectable")
        reject("correction_changes_fact", "Pinned original correction evidence changed between attempts")
    failure = None
    correction_policy = None
    if kind in ("pre", "final"):
        try:
            from knowledge_stage_evidence import validate_tester_delivery
            validate_tester_delivery(root, state, raw)
        except (CheckError, ValueError) as exc:
            failure = {"code": getattr(exc, "code", "report_grammar_invalid"), "detail": str(exc)}
            correction_policy = tester_failure_policy(root, state, raw, kind, facts, repairs, evidence, exc)
            if correction_policy == "missing_original_evidence":
                reject("correction_ineligible", "Original tester evidence is certainly missing or unpinnable; no correction can supply it; use core-uncorrectable")
            if correction_policy == "invalid_or_stale_evidence":
                reject("correction_uncertain", "unclassified_or_unproved: tester evidence is invalid/stale or repair equivalence is unproved; retain the parent and use existing parent partial/interrupted recovery "
                       "(core-recovery-status; core-record-partial and exact baseline restoration when unreconciled_paths exist; then core-interrupted; quarantine-successor when ownership cannot be verified)")
    if kind == "return":
        from check_result_contract import build_report
        from knowledge_return_rejection import (checker_classification, verify_rejection_boundary_evidence,
                                                verify_claimed_delta)
        ordinary = request.get("ordinary_evidence")
        if not ordinary:
            reject("correction_uncertain", "Ordinary boundary evidence is unavailable; retain the parent boundary")
        if lineage and ordinary != first["request"].get("ordinary_evidence"):
            reject("correction_uncertain", "Retry must retain the original ordinary boundary evidence")
        ordinary_value = pointer(root, workflow, ordinary)
        verify_rejection_boundary_evidence(boundary, ordinary_value, verified_delta=True)
        if set(ordinary_value["actual_changed_paths"]) != delta:
            reject("correction_uncertain", "Ordinary boundary evidence differs from actual parent delta")
        verify_claimed_delta(raw, ordinary_value, boundary)
        # The live alias may contain a previous failed correction. Classify
        # the first immutable original, never the most recent attempted edit.
        _, checker, _ = build_report(argparse.Namespace(dispatch=boundary["dispatch"]["ref"], result=originals[0]["snapshot"]["ref"],
            boundary_evidence=ordinary["ref"], context_observation=observation["ref"]), root)
        category, code = checker_classification(pointer(root, workflow, boundary["dispatch"]), raw, checker)
        if code != "schema_invalid":
            reject("correction_ineligible", "Only recoverable serialization/projection failures are correctable")
        failure = {"code": code, "detail": checker}
    if failure is None and not lineage:
        reject("correction_not_needed", "Original artifact has no canonical grammar or serialization refusal")
    if eligibility_only:
        return {"eligible": True}
    from knowledge_core import controls_for_state
    baseline = capture_v2_baseline(root,controls=controls_for_state(root,state),frontier=baseline_frontier)
    baseline_pointer = store(root, workflow, "correction-baseline", baseline)
    dispatch_ref = request.get("dispatch")
    if dispatch_ref is None:
        reject("correction_ineligible", "Exact correction dispatch record required")
    dispatch = pointer(root, workflow, dispatch_ref)
    index = len(lineage) + 1
    if (dispatch.get("dispatch_id") != f"{did}-c{index}" or dispatch.get("agent") != boundary["role"]
            or dispatch.get("receipt_policy") != "model-gate/v1" or dispatch.get("current_state") != boundary["state"]):
        reject("correction_ineligible", "Correction dispatch must identify same role/state and charged index")
    identities = {}
    if kind in ("pre", "final"):
        plan = pointer(root, workflow, boundary["tester_plan"])
        identities["cycle_token"] = state["execution"]["dispatch_return"]["cycle_token"]
        if kind == "pre":
            identities.update(pre_test_execution_plan_ref=boundary["tester_plan"]["ref"],
                manifest_ref=state["artifacts"].get("base_spec_test_manifest"), source_snapshot_ref=plan.get("source_snapshot_ref"))
        else:
            identities.update(test_execution_plan_ref=boundary["tester_plan"]["ref"],
                verification_plan_ref=state["artifacts"].get("verification_plan"), source_change_ref=plan.get("source_change_ref"))
    value = {"contract": BOUNDARY, "workflow_id": workflow, "parent_boundary": active, "parent_claim": claim,
             "parent_dispatch_id": did, "dispatch_id": dispatch["dispatch_id"], "dispatch": dispatch_ref,
             "index": index, "role": boundary["role"], "state": boundary["state"],
             "intent_digest": boundary["intent_digest"], "native_owner": boundary.get("native_owner"),
             "originals": originals, "kind": kind, "facts": facts, "ref_repairs": repairs, "evidence": evidence,
             "failure_diagnostic": failure if failure is not None else first["failure_diagnostic"],
             "allowed_paths": allowed, "baseline": baseline_pointer,
             "artifact_baseline": {ref: digest_bytes(evidence_bytes(root, ref)) for ref in allowed},
             "remaining_workspace_digest": canonical_digest(remaining(baseline, allowed)),
             "parent_delta": sorted(delta), "parent_lifecycle": lifecycle,
             "cycle_token": state["execution"].get("dispatch_return", {}).get("cycle_token"),
             "report_identity": identities,
             "context_observation": observation, "request": copy.deepcopy(request)}
    result = {"boundary": value, "transition_authorized": False}
    if correction_policy is not None:
        result["correction_policy"] = correction_policy
    return result


def arm(root, state, request):
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    value = pointer(root, workflow, request["boundary"])
    lineage = k.get("correction_lineage", {}).get(value["parent_dispatch_id"], [])
    if any(row["boundary"] == request["boundary"] for row in lineage):
        return {"outcome": "correction_already_armed", "project_knowledge": k}
    expected = prepare(root, state, value["request"],baseline_frontier=value["baseline"])["boundary"]
    # Baselines are content-addressed by their pointer bytes, not proposal names.
    if pointer(root, workflow, value["baseline"]) != pointer(root, workflow, expected["baseline"]):
        reject("correction_baseline_mismatch", "Correction proposal workspace changed; retain bytes")
    expected["baseline"] = value["baseline"]
    if expected != value:
        reject("correction_ineligible", "Correction boundary differs from current proposal")
    updated = copy.deepcopy(k)
    updated["correction_boundary"] = request["boundary"]
    updated.setdefault("correction_lineage", {}).setdefault(value["parent_dispatch_id"], []).append(
        {"index": value["index"], "boundary": request["boundary"], "resolution": None})
    return {"outcome": "correction_armed", "project_knowledge": updated}


def claim(root, state, request):
    k, _, workflow, *_ = parent(root, state, outstanding=True)
    active = k.get("correction_boundary")
    if not active or request["boundary"] != active or k.get("correction_claim"):
        reject("correction_held", "Exactly one correction task may claim the charged boundary")
    boundary = pointer(root, workflow, active)
    if boundary["kind"] in ("pre", "final"):
        verify_tester_correction_inputs(root, state, pointer(root, workflow, boundary["parent_boundary"]), boundary)
    from knowledge_core import controls_for_state
    from check_knowledge_targets import baseline_matches
    if not baseline_matches(root,pointer(root,workflow,boundary["baseline"]),controls_for_state(root,state)):
        reject("correction_baseline_mismatch", "Workspace changed before correction claim")
    if any(digest_bytes(evidence_bytes(root, ref)) != digest for ref, digest in boundary["artifact_baseline"].items()):
        reject("correction_baseline_mismatch", "Canonical artifact changed before correction claim")
    expected = {"contract": "knowledge-core-dispatch-claim/v1", "workflow_id": workflow, "boundary": active,
                "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}
    if pointer(root, workflow, request["claim"]) != expected:
        reject("correction_ineligible", "Correction claim differs from exact boundary")
    updated = copy.deepcopy(k)
    updated["correction_claim"] = request["claim"]
    return {"outcome": "claimed", "project_knowledge": updated}




def same_facts(root, boundary, corrected):
    originals = boundary["facts"]
    raw = pointer(root, boundary["workflow_id"], boundary["originals"][0]["snapshot"], json=False).decode("utf-8-sig")
    evidence_text = raw
    for ref, digest in boundary["evidence"].items():
        try:
            data = evidence_bytes(root, ref, digest)
        except CheckError:
            reject("correction_changes_fact", "Pinned correction evidence changed: " + ref)
        evidence_text += "\n" + data.decode("utf-8-sig", errors="replace")
    def compare(old, new, key=""):
        if isinstance(old, dict) and isinstance(new, dict):
            missing = set(new) - set(old)
            if missing - {"reason"}:
                return False
            for field in missing:
                if not isinstance(new[field], str) or not new[field].strip() or new[field] not in evidence_text:
                    return False
            if set(old) - set(new):
                return False
            return all(compare(item, new[field], field) for field, item in old.items())
        if isinstance(old, list) and isinstance(new, list):
            return len(old) == len(new) and all(compare(a, b, key) for a, b in zip(old, new))
        if key == "reason" and (old is None or not str(old).strip()):
            return isinstance(new, str) and bool(new.strip()) and new in evidence_text
        if isinstance(old, str) and (key.endswith("_ref") or key.endswith("_refs")) and old in boundary["ref_repairs"]:
            pin = boundary["ref_repairs"][old]
            return new == pin["ref"] and boundary["evidence"].get(pin["ref"]) == pin["sha256"]
        return type(old) is type(new) and old == new
    if boundary["kind"] == "return":
        dispatch = pointer(root, boundary["workflow_id"], pointer(root, boundary["workflow_id"], boundary["parent_boundary"])["dispatch"])
        originals = copy.deepcopy(originals)
        for key in ("result_contract", "dispatch_id", "workflow_id", "current_state", "invocation_kind", "agent", "variant"):
            if key not in originals and corrected.get(key) == dispatch.get(key):
                originals[key] = dispatch[key]
        if "executor_agent" not in originals and corrected.get("executor_agent") == dispatch["agent"]:
            originals["executor_agent"] = dispatch["agent"]
    elif boundary["kind"] in ("pre", "final"):
        originals = copy.deepcopy(originals)
        for field, value in boundary["report_identity"].items():
            if field not in originals and corrected.get(field) == value:
                originals[field] = value
    if not compare(originals, corrected):
        reject("correction_changes_fact", "Correction changes a pinned fact, case, reason or evidence identity")


def resolve(root, state, request):
    k, _, workflow, _, _, _, _, _ = parent(root, state, outstanding=True)
    active = k.get("correction_boundary")
    if not active:
        reject("correction_held", "No outstanding correction")
    boundary = pointer(root, workflow, active)
    if boundary["kind"] in ("pre", "final"):
        verify_tester_correction_inputs(root, state, pointer(root, workflow, boundary["parent_boundary"]), boundary,
                                        child_editable=set(boundary["allowed_paths"]))
    claim_ref = k.get("correction_claim")
    chain = inspect_lifecycle(root, workflow, active, boundary, claim_ref, owner=boundary.get("native_owner"))
    from knowledge_core import controls_for_state
    controls=controls_for_state(root,state)
    current = capture_v2_baseline(root,controls=controls,frontier=boundary["baseline"])
    baseline = pointer(root, workflow, boundary["baseline"])
    delta = changed_paths_v2(root, boundary["baseline"]["ref"],controls=controls)
    if delta - set(boundary["allowed_paths"]) or canonical_digest(remaining(current, boundary["allowed_paths"])) != boundary["remaining_workspace_digest"]:
        reject("correction_baseline_mismatch", "Correction delta or remaining workspace changed; retain boundary and use parent interrupted/partial recovery")
    no_start = chain["status"] == "vetoed" or (chain["status"] == "unclaimed" and not claim_ref)
    if no_start:
        if delta or any(digest_bytes(evidence_bytes(root, ref)) != digest for ref, digest in boundary["artifact_baseline"].items()):
            reject("correction_held", "No-start requires an empty correction delta")
        outcome, diagnostic, attempts = "correction_not_started", {"code": "not_started"}, []
    elif chain["status"] not in ("completed", "failed", "aborted"):
        reject("correction_held", "Correction native terminal missing; retain boundary for parent interrupted/partial recovery")
    else:
        attempts = [{"original": {"ref": ref, "sha256": digest_bytes(evidence_bytes(root, ref))},
                     "snapshot": retain_bytes(root, workflow, evidence_bytes(root, ref))} for ref in boundary["allowed_paths"]]
        outcome, diagnostic = "corrected", None
        try:
            if chain["status"] != "completed":
                reject("correction_native_failed", "Correction native status " + chain["status"])
            observation = request.get("context_observation")
            if observation is None:
                reject("correction_preflight_invalid", "Correction context observation required")
            observed = check_context(root, state, boundary, observation)
            if observed.get("reason") == "correction_execution_forbidden":
                reject("correction_execution_forbidden", "Correction child executed a forbidden tool")
            corrected_raw = evidence_bytes(root, boundary["allowed_paths"][0])
            corrected = projection(corrected_raw, boundary["kind"])
            same_facts(root, boundary, corrected)
            for pair in boundary["originals"][1:]:
                original = strict_json(pointer(root, workflow, pair["snapshot"], json=False), pair["snapshot"]["ref"], "correction_ineligible")
                corrected_artifact = strict_json(evidence_bytes(root, pair["original"]["ref"]), pair["original"]["ref"], "correction_invalid")
                same_facts(root, {**boundary, "kind": "manifest", "facts": original,
                                  "originals": [pair]}, corrected_artifact)
            if boundary["kind"] in ("pre", "final"):
                from knowledge_stage_evidence import validate_tester_delivery
                validate_tester_delivery(root, state, corrected_raw)
            else:
                from check_result_contract import build_report
                original_request = boundary["request"]
                parent_boundary = pointer(root, workflow, boundary["parent_boundary"])
                pointer(root, workflow, original_request["ordinary_evidence"])
                pointer(root, workflow, boundary["context_observation"])
                code, _, _ = build_report(argparse.Namespace(dispatch=parent_boundary["dispatch"]["ref"],
                    result=boundary["allowed_paths"][0], boundary_evidence=original_request["ordinary_evidence"]["ref"],
                    context_observation=boundary["context_observation"]["ref"]), root)
                if code:
                    reject("correction_checker_failed", "Corrected return still fails result checker")
        except (CheckError, ValueError) as exc:
            outcome, diagnostic = "correction_failed", {"code": getattr(exc, "code", "correction_invalid"), "detail": str(exc)}
    value = {"contract": RESOLUTION, "workflow_id": workflow, "boundary": active,
             "parent_boundary": boundary["parent_boundary"], "dispatch_id": boundary["parent_dispatch_id"],
             "index": boundary["index"], "outcome": outcome, "native_lifecycle": chain,
             "claim": claim_ref, "attempt_snapshots": attempts, "diagnostic": diagnostic,
             "context_observation": request.get("context_observation"), "delta": sorted(delta)}
    return {"resolution": value, "transition_authorized": False}


def commit(root, state, request):
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    value = pointer(root, workflow, request["resolution"])
    lineage = k.get("correction_lineage", {}).get(value["dispatch_id"], [])
    if not lineage or not 1 <= value["index"] <= len(lineage):
        reject("correction_held", "Unknown correction lineage index")
    row = lineage[value["index"] - 1]
    if row.get("resolution") is not None:
        if row["resolution"] != request["resolution"]:
            reject("correction_held", "Settled correction cannot select a different resolution")
        return {"outcome": "correction_already_committed", "project_knowledge": k}
    if row["boundary"] != k.get("correction_boundary") or resolve(root, state, request)["resolution"] != value:
        reject("correction_held", "Correction resolution differs from current settlement")
    updated = copy.deepcopy(k)
    updated["correction_lineage"][value["dispatch_id"]][value["index"] - 1]["resolution"] = request["resolution"]
    updated.pop("correction_boundary", None)
    updated.pop("correction_claim", None)
    return {"outcome": "correction_committed", "project_knowledge": updated}


def verify_lineage(root, workflow, lineage, parent_boundary, *, historical=False):
    if not isinstance(lineage, list) or len(lineage) > HARNESS_CORRECTION_LIMIT:
        reject("correction_lineage_invalid", "Invalid charged correction lineage")
    if not lineage:
        return lineage
    original_parent = pointer(root, workflow, parent_boundary, historical=historical)
    first = None
    for index, row in enumerate(lineage, 1):
        boundary = pointer(root, workflow, row["boundary"], historical=historical)
        if (boundary.get("contract") != BOUNDARY or boundary.get("parent_boundary") != parent_boundary
                or row.get("index") != index or boundary.get("index") != index
                or boundary.get("workflow_id") != workflow
                or boundary.get("parent_dispatch_id") != original_parent["dispatch_id"]
                or boundary.get("dispatch_id") != f"{original_parent['dispatch_id']}-c{index}"
                or any(boundary.get(field) != original_parent.get(field)
                       for field in ("role", "state", "intent_digest", "native_owner"))):
            reject("correction_lineage_invalid", "Correction parent or index differs")
        if first is None:
            first = boundary
        elif any(boundary.get(field) != first.get(field) for field in (
                "originals", "facts", "allowed_paths", "ref_repairs", "evidence",
                "kind", "parent_claim", "parent_lifecycle", "cycle_token", "report_identity")):
            reject("correction_lineage_invalid", "Correction retry changed the pinned original or parent evidence")
        parent_claim = pointer(root, workflow, boundary["parent_claim"], historical=historical)
        if parent_claim != {"contract": "knowledge-core-dispatch-claim/v1",
                            "workflow_id": workflow, "boundary": parent_boundary,
                            "dispatch_id": original_parent["dispatch_id"],
                            "intent_digest": original_parent["intent_digest"]}:
            reject("correction_lineage_invalid", "Correction parent claim differs")
        parent_chain = inspect_lifecycle(root, workflow, parent_boundary, original_parent,
                                         boundary["parent_claim"], historical=historical,
                                         owner=original_parent.get("native_owner"))
        if parent_chain["status"] != "completed" or boundary.get("parent_lifecycle") != parent_chain:
            reject("correction_lineage_invalid", "Correction parent lifecycle differs")
        for pair in boundary["originals"]:
            raw = pointer(root, workflow, pair["snapshot"], json=False, historical=historical)
            if digest_bytes(raw) != pair["original"]["sha256"]:
                reject("correction_lineage_invalid", "Pinned original snapshot identity differs")
        if row.get("resolution") is None:
            reject("correction_held", "Unsettled correction remains held")
        value = pointer(root, workflow, row["resolution"], historical=historical)
        if (value.get("contract") != RESOLUTION or value.get("boundary") != row["boundary"]
                or value.get("parent_boundary") != parent_boundary or value.get("workflow_id") != workflow
                or value.get("dispatch_id") != boundary.get("parent_dispatch_id")
                or value.get("index") != index or value.get("outcome") not in ("corrected", "correction_failed", "correction_not_started")):
            reject("correction_lineage_invalid", "Correction settlement differs")
        chain = inspect_lifecycle(root, workflow, row["boundary"], boundary, value.get("claim"),
                                  historical=historical, owner=boundary.get("native_owner"))
        if chain != value.get("native_lifecycle"):
            reject("correction_lineage_invalid", "Correction lifecycle changed")
        if value["outcome"] == "corrected":
            if index != len(lineage):
                reject("correction_lineage_invalid", "Correction continued after successful settlement")
            observed = pointer(root, workflow, value["context_observation"], historical=historical)
            if (chain["status"] != "completed" or observed.get("verdict") != "evidenced"
                    or observed.get("boundary") != row["boundary"] or observed.get("native_lifecycle") != chain):
                reject("correction_lineage_invalid", "Corrected settlement lacks evidenced completed correction")
        elif value["outcome"] == "correction_not_started":
            if chain["status"] not in ("vetoed", "unclaimed") or value.get("delta"):
                reject("correction_lineage_invalid", "Correction no-start contradicts lifecycle or delta")
        elif chain["status"] not in ("completed", "failed", "aborted"):
            reject("correction_lineage_invalid", "Failed correction requires a native terminal")
        attempts = value.get("attempt_snapshots", [])
        expected_paths = [] if value["outcome"] == "correction_not_started" else boundary["allowed_paths"]
        if [pair["original"]["ref"] for pair in attempts] != expected_paths:
            reject("correction_lineage_invalid", "Correction attempt snapshot paths differ")
        for pair in attempts:
            raw = pointer(root, workflow, pair["snapshot"], json=False, historical=historical)
            if digest_bytes(raw) != pair["original"]["sha256"]:
                reject("correction_lineage_invalid", "Correction attempt snapshot identity differs")
    return lineage


def corrected_selection(root, workflow, lineage, parent_boundary, selected, *, historical=False):
    """Bind the ordinary delivery to the last successful correction's exact bytes.

    A valid schema or a matching cycle token alone cannot authorize later
    changes to facts. Historical reads compare pointers, not mutable aliases.
    """
    if not lineage:
        return
    verify_lineage(root, workflow, lineage, parent_boundary, historical=historical)
    row = lineage[-1]
    boundary = pointer(root, workflow, row["boundary"], historical=historical)
    result = pointer(root, workflow, row["resolution"], historical=historical)
    if result["outcome"] != "corrected":
        reject("correction_held", "No successful correction settlement; retain parent for correction or uncorrectable recovery")
    if selected != [pair["original"] for pair in result["attempt_snapshots"]]:
        reject("correction_changes_fact", "Ordinary delivery differs from settled correction artifact identity")
    if not historical:
        for ref in selected:
            pointer(root, workflow, ref, json=False)

def tester_corrected_selection(root, state, report):
    k = state["execution"]["project_knowledge"]
    if not harness_profile(k):
        return
    active = k.get("outstanding_boundary")
    if not active:
        return
    workflow = state["workflow_id"]
    boundary = pointer(root, workflow, active)
    lineage = k.get("correction_lineage", {}).get(boundary["dispatch_id"], [])
    if not lineage:
        return
    selected = [report]
    if boundary["state"] == "PRE_IMPLEMENT_TESTING":
        manifest = state["artifacts"]["base_spec_test_manifest"]
        selected.append({"ref": manifest, "sha256": digest_bytes(evidence_bytes(root, manifest))})
    corrected_selection(root, workflow, lineage, active, selected)
    correction = pointer(root, workflow, lineage[-1]["boundary"])
    verify_tester_correction_inputs(root, state, boundary, correction)


def indexed_uncorrectable(root, state, boundary):
    """Preserve, rather than delete or accept, a previously indexed return."""
    workflow = state["workflow_id"]
    outputs = state.get("metadata", {}).get("raw_context", {}).get("agent_outputs", [])
    if not isinstance(outputs, list):
        reject("correction_uncertain", "Ordinary result index is not readable")
    matches = [row for row in outputs if isinstance(row, dict)
               and row.get("dispatch_id") == boundary["dispatch_id"]]
    if not matches:
        return None
    if len(matches) != 1:
        reject("correction_uncertain", "Ambiguous ordinary result index; retain parent boundary")
    row = copy.deepcopy(matches[0])
    dispatch = pointer(root, workflow, boundary["dispatch"])
    if any(row.get(field) != dispatch.get(field) for field in
           ("result_contract", "agent", "variant", "dispatch_id")):
        reject("correction_uncertain", "Indexed result identity differs from parent dispatch")
    snapshots = []
    for field in ("result_ref", "acceptance_ref"):
        ref = row.get(field)
        if not isinstance(ref, str):
            reject("correction_uncertain", "Missing exact indexed return or acceptance")
        raw = evidence_bytes(root, ref)
        original = {"ref": ref, "sha256": digest_bytes(raw)}
        pointer(root, workflow, original, json=False)
        snapshots.append({"original": original, "snapshot": retain_bytes(root, workflow, raw)})
    return {"entry": row, "snapshots": snapshots}


def verify_uncorrectable_index(root, workflow, boundary, diagnostic, *, historical=False):
    value = diagnostic.get("indexed_return")
    if value is None:
        return None
    row = value["entry"]
    dispatch = pointer(root, workflow, boundary["dispatch"], historical=historical)
    if any(row.get(field) != dispatch.get(field) for field in
           ("result_contract", "agent", "variant", "dispatch_id")):
        reject("correction_lineage_invalid", "Uncorrectable index identity differs")
    snapshots = value["snapshots"]
    if len(snapshots) != 2 or [p["original"]["ref"] for p in snapshots] != [
            row.get("result_ref"), row.get("acceptance_ref")]:
        reject("correction_lineage_invalid", "Uncorrectable index snapshot paths differ")
    for pair in snapshots:
        raw = pointer(root, workflow, pair["snapshot"], json=False, historical=historical)
        digest = pair["original"]["sha256"]
        if digest_bytes(raw) != digest or pair["snapshot"] != {
                "ref": f".agents/orchestration/runtime/{workflow}-evidence/core-artifact-{digest}.bin",
                "sha256": digest}:
            reject("correction_lineage_invalid", "Uncorrectable index snapshot digest differs")
    return row


def uncorrectable(root, state, request):
    k, _, workflow, active, boundary, claim_ref, lifecycle, delta = parent(root, state)
    lineage = k.get("correction_lineage", {}).get(boundary["dispatch_id"], [])
    verify_lineage(root, workflow, lineage, active)
    if lineage and pointer(root, workflow, lineage[-1]["resolution"]).get("outcome") == "corrected":
        reject("correction_held", "Successful correction requires exact ordinary delivery, not uncorrectable settlement")
    reason = request.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        reject("correction_ineligible", "Certain ineligibility or exhaustion reason required")
    first = pointer(root, workflow, lineage[0]["boundary"]) if lineage else None
    raw_return = request.get("raw_return") or request.get("return")
    # Validate supplied identities even if prepare exits early for an indexed
    # or sealed return. Never replace a stale caller pin with fresh bytes.
    if boundary["role"] != "tester":
        if first:
            if raw_return is not None and raw_return != first["originals"][0]["original"]:
                reject("correction_uncertain", "Original return differs from first correction pin")
        else:
            pointer(root, workflow, raw_return, json=False)
    for field in ("ordinary_evidence", "context_observation"):
        supplied = request.get(field)
        if supplied is not None:
            if first and supplied != first["request"].get(field):
                reject("correction_uncertain", "Original evidence differs from first correction pin: " + field)
            pointer(root, workflow, supplied)
    # A known index or seal cannot excuse contradictory supplied evidence.
    # Validate these before prepare's early certain-ineligibility branch.
    ordinary = request.get("ordinary_evidence")
    if boundary["role"] != "tester" and ordinary is not None:
        from knowledge_return_rejection import verify_rejection_boundary_evidence, verify_claimed_delta
        evidence = pointer(root, workflow, ordinary)
        verify_rejection_boundary_evidence(boundary, evidence, verified_delta=True)
        if set(evidence["actual_changed_paths"]) != delta:
            reject("correction_uncertain", "Ordinary evidence differs from actual parent delta")
        original = pointer(root, workflow, first["originals"][0]["snapshot"] if first else raw_return, json=False)
        verify_claimed_delta(original, evidence, boundary)
    observed = request.get("context_observation")
    if observed is not None:
        try:
            check_context(root, state, boundary, observed)
        except CheckError as exc:
            if exc.code != "correction_preflight_invalid":
                raise
    if len(lineage) < HARNESS_CORRECTION_LIMIT:
        try:
            prepare(root, state, request, eligibility_only=True)
        except CheckError as exc:
            # Only explicitly classified, certain ineligibility may consume
            # the parent. Unknown errors, missing bytes and digest mismatches
            # must keep the original claim held.
            if exc.code not in ("correction_ineligible", "correction_identity_mismatch",
                                "correction_preflight_invalid"):
                raise
        else:
            reject("correction_ineligible", "Eligible correction remains; cannot discard a correctable return")
    originals = first["originals"] if first else []
    if not originals:
        _, refs = canonical_artifacts(state, boundary, request)
        for ref in refs:
            if not isinstance(ref, str):
                reject("correction_uncertain", "Missing canonical original artifact reference")
            raw = evidence_bytes(root, ref)
            original = {"ref": ref, "sha256": digest_bytes(raw)}
            if boundary["role"] != "tester" and original != raw_return:
                reject("correction_uncertain", "Original return bytes changed during settlement")
            pointer(root, workflow, original, json=False)
            originals.append({"original": original, "snapshot": retain_bytes(root, workflow, raw)})
        if not originals:
            reject("correction_uncertain", "No original return/report bytes remain; retain the boundary")
    diagnostic = {"contract": "knowledge-core-uncorrectable/v1", "workflow_id": workflow,
                  "boundary": active, "dispatch_id": boundary["dispatch_id"], "reason": reason,
                  "originals": originals, "correction_lineage": lineage, "delta": sorted(delta)}
    indexed = indexed_uncorrectable(root, state, boundary)
    if indexed is not None:
        if boundary["role"] != "tester" and originals[0]["original"] != indexed["snapshots"][0]["original"]:
            reject("correction_uncertain", "Uncorrectable original differs from indexed return")
        diagnostic["indexed_return"] = indexed
    diagnostic_pointer = store(root, workflow, "uncorrectable", diagnostic)
    resolution = {"contract": "knowledge-core-resolution/v1", "workflow_id": workflow, "boundary": active,
                  "dispatch_id": boundary["dispatch_id"], "outcome": "uncorrectable_return", "claim": claim_ref,
                  "native_lifecycle": lifecycle, "diagnostic": diagnostic_pointer, "receipt": None,
                  "return": None, "acceptance": None, "correction_lineage": lineage}
    return {"diagnostic": diagnostic, "resolution": resolution, "transition_authorized": False}


def commit_uncorrectable(root, state, request):
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    saved = pointer(root, workflow, request["resolution"])
    result = uncorrectable(root, state, request)
    actual = result["resolution"]
    if pointer(root, workflow, saved["diagnostic"]) != result["diagnostic"]:
        reject("correction_ineligible", "Uncorrectable diagnostic changed")
    actual["diagnostic"] = saved["diagnostic"]
    if actual != saved:
        reject("correction_ineligible", "Uncorrectable resolution changed")
    updated = copy.deepcopy(k)
    updated.setdefault("boundary_history", []).append(request["resolution"])
    updated["outstanding_boundary"] = None
    updated.pop("dispatch_claim", None)
    return {"outcome": "resolved", "project_knowledge": updated, "ordinary_success": False}
