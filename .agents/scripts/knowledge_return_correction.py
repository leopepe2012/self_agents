"""Charged mechanical correction of a completed native return (Harness and S).

Original bytes, facts and parent attempt never move. Uncertain authorship or
workspace drift holds the correction for existing partial/interrupted recovery.
S adds exact-frontier admission, indexed/sealed immutable successors and a
return-only reviewer format correction; it never grants authority.
"""
from __future__ import annotations

import argparse
import copy
import json
import re

from check_knowledge_targets import (CheckError, canonical_digest, capture_v2_baseline,
    changed_paths_v2, digest_bytes, evidence_bytes, optional_regular_path, strict_json)
from knowledge_artifact_history import retain_bytes
from knowledge_core import attempt_identity, context, pointer, require_claim
from knowledge_lifecycle import inspect_lifecycle
from knowledge_provenance import store
from workflow_definition import harness_profile, s_profile

HARNESS_CORRECTION_LIMIT = 2
BOUNDARY = "knowledge-core-correction-boundary/v1"
RESOLUTION = "knowledge-core-correction/v1"
S_REQUEST = "knowledge-core-correction-request/v1"
S_FINDINGS = "knowledge-core-review-findings/v1"
S_MODES = ("default", "indexed", "sealed", "reviewer")
S_HARD_STOPS = frozenset(("root_exhausted", "workflow_exhausted", "slot_exhausted"))
S_REQUEST_FIELDS = frozenset(("contract", "workflow_id", "request_id", "prior_head", "parent_boundary",
                              "parent_claim", "intent_digest", "root_ids", "mode", "originals"))


def reject(code, message):
    raise CheckError(code, message)




def parent(root, state, *, outstanding=False):
    k, intent, workflow = context(root, state)
    s = s_profile(k)
    if not (harness_profile(k) or s):
        reject("correction_ineligible", "Same-instance correction requires pinned harness or S profile")
    if k.get("correction_boundary") and not outstanding:
        reject("correction_held", "Outstanding correction stays held; use parent no-start/interrupted/partial recovery")
    if k.get("expected_review"):
        if not s:
            reject("correction_not_applicable_review_boundary", "Review boundaries have no mutation baseline; use existing review/rejected-return routes")
        return review_parent(root, state, k, intent, workflow)
    active = k.get("outstanding_boundary")
    if not active:
        reject("correction_ineligible", "An active mutation boundary is required")
    boundary = pointer(root, workflow, active)
    claim = require_claim(root, workflow, k, active, boundary)
    if boundary.get("contract") != "knowledge-core-boundary/v1":
        reject("correction_ineligible", "Correction requires the parent's pinned mutation baseline and allowed paths")
    lifecycle = inspect_lifecycle(root, workflow, active, boundary, claim)
    if lifecycle["status"] != "completed":
        reject("correction_uncertain", "Parent native terminal must be completed; retain boundary for interrupted/partial recovery")
    pointer(root, workflow, boundary["baseline"])
    from knowledge_core import trusted_controls
    delta = changed_paths_v2(root, boundary["baseline"]["ref"],controls=trusted_controls(root,intent))
    if delta - set(boundary["allowed_paths"]):
        reject("correction_uncertain", "Parent delta outside allowed paths: " + ", ".join(sorted(delta - set(boundary["allowed_paths"]))))
    return k, intent, workflow, active, boundary, claim, lifecycle, delta


def review_parent(root, state, k, intent, workflow):
    """S reviewer parent: read-only boundary with a completed native terminal and no mutation baseline."""
    from knowledge_core import REVIEW
    active = k["expected_review"]
    if k.get("outstanding_boundary"):
        reject("correction_ineligible", "Ambiguous parent: both a mutation and a review boundary are pending")
    boundary = pointer(root, workflow, active)
    if boundary.get("contract") != REVIEW or boundary.get("role") != "code_reviewer":
        reject("correction_ineligible", "Reviewer correction requires the pinned review boundary")
    claim = require_claim(root, workflow, k, active, boundary)
    lifecycle = inspect_lifecycle(root, workflow, active, boundary, claim)
    if lifecycle["status"] != "completed":
        reject("correction_uncertain", "Reviewer native terminal must be completed; retain boundary for interrupted recovery")
    return k, intent, workflow, active, boundary, claim, lifecycle, set()


def dormant_parent(root, state):
    """Proof that the retained claim belongs to a completed parent whose corrections are all settled.

    Native completed lifecycle, attempt, scope and the original claim come from `parent`; every
    child must be committed and settled by `verify_lineage`. Row presence alone proves nothing,
    and live, unsettled or uncertain work raises `correction_held`.
    """
    k = state["execution"]["project_knowledge"]
    if not s_profile(k):
        reject("correction_ineligible", "Dormant parent proof requires the S profile")
    if any(k.get(key) for key in ("partial_recovery", "correction_boundary", "correction_claim")):
        reject("correction_held", "Live correction or recovery work holds the parent")
    if not k.get("dispatch_claim") or not (k.get("outstanding_boundary") or k.get("expected_review")):
        reject("correction_held", "A dormant parent needs its original claimed boundary")
    k, _, workflow, active, boundary, claim, lifecycle, _ = parent(root, state)
    lineage = k.get("correction_lineage", {}).get(boundary["dispatch_id"], [])
    if not lineage:
        reject("correction_held", "No settled correction child proves a dormant parent")
    verify_lineage(root, workflow, lineage, active, k=k)
    return {"boundary": boundary, "active": active, "claim": claim, "lifecycle": lifecycle, "lineage": lineage}


def candidate_parent(root, state):
    """Candidate-state proof for a completed parent; unlike `dormant_parent` it never admits a decision.

    Same completed-parent, original-claim and lineage checks, but one correctly bound pending
    child (armed, optionally claimed, at the current correction head) may follow a fully
    settled prefix. Any other live, stale or mismatched child is rejected.
    """
    k = state["execution"]["project_knowledge"]
    if not s_profile(k):
        reject("correction_ineligible", "Dormant parent proof requires the S profile")
    if k.get("partial_recovery"):
        reject("correction_held", "Recovery work holds the parent")
    if not k.get("dispatch_claim") or not (k.get("outstanding_boundary") or k.get("expected_review")):
        reject("correction_held", "A dormant parent needs its original claimed boundary")
    pending = k.get("correction_boundary")
    if k.get("correction_claim") and not pending:
        reject("correction_held", "A correction claim requires its armed boundary")
    k, _, workflow, active, boundary, claim, lifecycle, _ = parent(root, state, outstanding=True)
    lineage = k.get("correction_lineage", {}).get(boundary["dispatch_id"], [])
    if not lineage:
        reject("correction_held", "No correction child proves a dormant parent")
    if pending:
        last = lineage[-1]
        child = pointer(root, workflow, pending)
        if (last.get("boundary") != pending or last.get("resolution") is not None
                or child.get("contract") != BOUNDARY or child.get("parent_boundary") != active
                or child.get("index") != len(lineage) or last.get("index") != len(lineage)
                or child.get("dispatch_id") != f"{boundary['dispatch_id']}-c{len(lineage)}"
                or child.get("correction_head") != k.get("correction_head")):
            reject("correction_held", "Pending correction is not the parent's one live child at the current head")
        if k.get("correction_claim") and pointer(root, workflow, k["correction_claim"]) != {
                "contract": "knowledge-core-dispatch-claim/v1", "workflow_id": workflow, "boundary": pending,
                "dispatch_id": child["dispatch_id"], "intent_digest": child["intent_digest"]}:
            reject("correction_held", "Correction claim differs from its pending boundary")
    verify_lineage(root, workflow, lineage, active, k=k, pending_tail=bool(pending))
    return {"boundary": boundary, "active": active, "claim": claim, "lifecycle": lifecycle, "lineage": lineage}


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
    active = k.get("correction_boundary" if correcting else
                   "expected_review" if boundary.get("role") == "code_reviewer" else "outstanding_boundary")
    claim = k.get("correction_claim" if correcting else "dispatch_claim")
    if not active or observation.get("boundary") != active or pointer(root, workflow, active) != boundary:
        reject("correction_uncertain", "Context observation differs from exact current boundary")
    chain = inspect_lifecycle(root, workflow, active, boundary, claim)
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
    from check_knowledge_targets import strict_v6_git_boundary
    import knowledge_worktree as worktree
    k, intent, workflow = context(root, state)
    state_ref = f".agents/orchestration/runtime/{workflow}.json"
    evidence_bytes(root, state_ref, expected_state_sha256)
    block = state["execution"]["dispatch_return"]
    active = k.get("outstanding_boundary")
    final = s_profile(k) and state["current_state"] == "TESTING"  # S also corrects an unsealed POST report
    if (state["current_state"] != "PRE_IMPLEMENT_TESTING" and not final) or not active or k.get("partial_recovery") or k.get("correction_boundary"):
        reject("correction_uncertain", "Expected current unheld PRE mutation boundary")
    boundary = pointer(root, workflow, active)
    if (boundary.get("contract") != "knowledge-core-boundary/v1" or boundary.get("state") != state["current_state"]
            or boundary.get("role") != "tester" or state.get("active_agent") != "tester"
            or boundary.get("intent_digest") != k["intent"]["sha256"]):
        reject("correction_uncertain", "PRE boundary identity differs")
    claim = require_claim(root, workflow, k, active, boundary)
    if block.get("delivery_revision") or block.get("delivered_report") or block.get("last_verdict") == "delivered":
        # Never snapshot a changed sealed alias as an original preseal report.
        if s_profile(k):
            from knowledge_delivery_revision import current_revision
            revision = current_revision(root, state, active, boundary)
            if revision is not None:
                return {"action": "inspect_sealed_redelivery", "delivery_revision": revision,
                        "retry_safe": False, "transition_authorized": False}
        return {"action": "reconcile_sealed_delivery", "retry_safe": False, "transition_authorized": False}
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
    if final:
        facts = projection(raw, "final")
        if (report != {"ref": paths[0], "sha256": digest_bytes(raw)}
                or state["artifacts"].get("test_report") != paths[0]
                or facts.get("cycle_token") != token
                or facts.get("test_execution_plan_ref") != plan_ref["ref"]):
            reject("correction_uncertain", "Failed POST report identity differs from current plan or cycle")
        pairs = ((paths[0], raw),)
    else:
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
        pairs = tuple(zip(paths, (raw, manifest_raw)))
    originals = []
    for path, data in pairs:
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
              "inspect_harness_correction" if harness_profile(k) else
              "inspect_s_correction" if s_profile(k) else "hold_unprofiled_preseal")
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
    s = s_profile(k)
    if s and boundary.get("contract") != "knowledge-core-boundary/v1":
        return prepare_review(root, state, k, workflow, active, boundary, claim, lifecycle, request, lineage,
                              eligibility_only=eligibility_only)
    if not s and len(lineage) >= HARNESS_CORRECTION_LIMIT:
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
    indexed_row = any(isinstance(row, dict) and row.get("dispatch_id") == did for row in outputs)
    if (indexed_row or sealed_tester) and not s:
        reject("correction_ineligible", "Indexed, sealed or delivered returns require core-uncorrectable")
    mode = s_mode(boundary, indexed_row, sealed_tester) if s else None
    s_request = s_ref = None
    if s:
        s_ref, s_request = s_admission(root, state, k, workflow, active, boundary, claim, request, mode)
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
    if s_request is not None:
        if s_request["originals"] != originals:
            reject("correction_uncertain", "Correction request originals differ from the retained parent originals")
        s_capacity(root, state, k, workflow, boundary, s_request["root_ids"])
    raw = pointer(root, workflow, originals[0]["snapshot"], json=False)
    facts = projection(raw, kind)
    supersedes = index_pin = None
    if mode in ("indexed", "sealed"):
        supersedes, index_pin = s_supersedes(root, state, workflow, active, boundary, mode, request, originals, indexed_row)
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
    if mode in ("indexed", "sealed"):
        # An intact seal/index is corrected only for a provable mechanical defect; never cosmetically.
        failure = s_defect(root, state, workflow, active, boundary, kind, originals, supersedes)
        correction_policy = "mechanical"
    elif kind in ("pre", "final"):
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
    if kind == "return" and mode not in ("indexed", "sealed"):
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
             "intent_digest": boundary["intent_digest"], "parent_attempt_id": boundary["attempt_id"],
             "attempt_id": attempt_identity(workflow, dispatch["dispatch_id"]),
             "originals": originals, "kind": kind, "facts": facts, "ref_repairs": repairs, "evidence": evidence,
             "failure_diagnostic": failure if failure is not None else first["failure_diagnostic"],
             "allowed_paths": allowed, "baseline": baseline_pointer,
             "artifact_baseline": {ref: digest_bytes(evidence_bytes(root, ref)) for ref in allowed},
             "remaining_workspace_digest": canonical_digest(remaining(baseline, allowed)),
             "parent_delta": sorted(delta), "parent_lifecycle": lifecycle,
             "cycle_token": state["execution"].get("dispatch_return", {}).get("cycle_token"),
             "report_identity": identities,
             "context_observation": observation, "request": copy.deepcopy(request)}
    if s:
        value.update(mode=mode, slot_id=boundary["slot_id"], root_ids=s_request["root_ids"],
                     correction_head=k.get("correction_head"), correction=s_ref,
                     supersedes=supersedes, index_pin=index_pin)
    result = {"boundary": value, "transition_authorized": False}
    if correction_policy is not None:
        result["correction_policy"] = correction_policy
    return result


def s_mode(boundary, indexed_row, sealed_tester):
    if boundary.get("role") == "code_reviewer":
        return "reviewer"
    return "sealed" if sealed_tester else "indexed" if indexed_row else "default"


def is_name(value):
    return isinstance(value, str) and bool(value.strip())


def s_admission(root, state, k, workflow, active, boundary, claim, request, mode):
    """Exact current parent, head and mode; the request grants no authority."""
    ref = request.get("correction")
    if not isinstance(ref, dict):
        reject("correction_ineligible", "S correction requires the correction request pointer")
    value = pointer(root, workflow, ref)
    if (not isinstance(value, dict) or set(value) != S_REQUEST_FIELDS or value["contract"] != S_REQUEST
            or value["workflow_id"] != workflow or not is_name(value["request_id"])):
        reject("correction_ineligible", "Correction request fields differ from the v1 contract")
    if value["prior_head"] != k.get("correction_head"):
        reject("correction_frontier_stale", "Correction request differs from the current correction head")
    if (value["parent_boundary"] != active or value["parent_claim"] != claim
            or value["intent_digest"] != boundary["intent_digest"]):
        reject("correction_ineligible", "Correction request names a different parent, claim or intent")
    if value["mode"] not in S_MODES or value["mode"] != mode:
        reject("correction_ineligible", "Correction mode differs from the parent's delivery state")
    roots = value["root_ids"]
    if not isinstance(roots, list) or roots != sorted(set(roots)) or not all(is_name(item) for item in roots):
        reject("correction_lineage_invalid", "Targeted roots must be sorted distinct identifiers")
    if not isinstance(value["originals"], list):
        reject("correction_ineligible", "Correction request originals must be a list")
    return ref, value


def s_capacity(root, state, k, workflow, boundary, roots):
    """Admit one charged correction (C + D/E, one round per targeted root) or name every blocking stop.

    The verified projection already folds every settled and armed nested child,
    so capacity is read from it alone; a second child tally would double-charge.
    """
    from knowledge_retry_policy import pinned_policy, s_slot_capacity, verified_state_view
    policy = pinned_policy(root, k, workflow, workflow_name=state["workflow_name"])
    projection = verified_state_view(root, state)["correction"]
    capacity = s_slot_capacity(policy, {"slot_id": boundary["slot_id"], "role": boundary["role"],
                                        "category": "correction", "targeted_roots": list(roots)}, projection)
    stops = set(capacity["stops"])
    if stops:
        reject("correction_grant_required" if stops & S_HARD_STOPS else "correction_decision_required",
               "Correction admission blocked: " + ",".join(sorted(stops)))


def s_supersedes(root, state, workflow, active, boundary, mode, request, originals, indexed_row):
    """Select the immutable evidence a successor supersedes: the seal (sealed) or the index candidate."""
    from knowledge_result_lineage import matches, verified_record
    supersedes = request.get("supersedes")
    if not isinstance(supersedes, dict):
        reject("correction_ineligible", "Indexed and sealed correction must name the selected immutable evidence")
    index_pin = None
    if indexed_row:
        rows = matches(state, boundary["dispatch_id"])
        if len(rows) != 1 or not rows[0].get("candidate"):
            reject("correction_uncertain", "Correction requires exactly one protected index candidate")
        index_pin = rows[0]["candidate"]
        record = verified_record(root, workflow, boundary, index_pin, retained_only=True)
        if record["boundary"] != active:
            reject("correction_uncertain", "Index candidate belongs to another boundary")
    if mode == "sealed":
        from knowledge_delivery_revision import chain, current_revision
        revision = current_revision(root, state, active, boundary)
        if revision is None or supersedes != revision:
            reject("correction_ineligible", "Sealed correction must supersede the current delivery seal")
        if chain(root, workflow, boundary, revision)[-1][1]["report"]["ref"] != originals[0]["original"]["ref"]:
            reject("correction_uncertain", "Sealed report slot differs from the retained original")
        if indexed_row and request.get("index") != index_pin:
            reject("correction_ineligible", "A sealed correction of an indexed delivery must also bind the index")
    elif supersedes != index_pin:
        reject("correction_ineligible", "Indexed correction must supersede the current candidate")
    return supersedes, index_pin


def s_defect(root, state, workflow, active, boundary, kind, originals, supersedes):
    """Provable mechanical drift of an intact seal/index; without it a correction would be cosmetic."""
    pair = originals[0]["original"]
    if boundary["role"] == "tester":
        from knowledge_delivery_revision import chain
        sealed = chain(root, workflow, boundary, supersedes)[-1][1]["report"]
    else:
        from knowledge_result_lineage import verified_record
        sealed = verified_record(root, workflow, boundary, supersedes, retained_only=True)["return"]
    if sealed["ref"] != pair["ref"]:
        reject("correction_uncertain", "Selected evidence names a different artifact slot")
    if sealed["sha256"] == pair["sha256"]:
        reject("correction_not_needed", "Intact seal or index has no mechanical drift to correct")
    return {"code": "sealed_evidence_drift" if boundary["role"] == "tester" else "indexed_evidence_drift",
            "detail": "Live artifact differs from the selected immutable evidence", "selected": sealed}


def report_result(raw):
    """Structured return projection of the canonical review report (JSON, or one fenced block)."""
    text = raw.decode("utf-8-sig")
    if text.lstrip().startswith("{"):
        return strict_json(raw, "review report", "correction_uncertain")
    blocks = re.findall(r"^```json\s*\n([\s\S]*?)^\s*```\s*$", text, re.M)
    if len(blocks) != 1:
        reject("correction_uncertain", "Review report requires one exact structured return projection")
    return strict_json(blocks[0].encode(), "review report", "correction_uncertain")


def review_rows(result):
    """Finding facts a corrected reviewer return must reproduce, keyed by finding ID."""
    if not isinstance(result, dict):
        reject("correction_uncertain", "Review result projection unavailable")
    summary = result.get("review_summary") if isinstance(result.get("review_summary"), dict) else {}
    rows = {}
    for field in ("review_findings", "documentation_comment_findings"):
        for finding in result.get(field) or []:
            if not isinstance(finding, dict) or not is_name(finding.get("id")) or finding["id"] in rows:
                reject("correction_uncertain", "Review findings need distinct nonblank IDs")
            rows[finding["id"]] = {
                "id": finding["id"],
                "content": next((finding[key] for key in ("content", "description", "summary", "message")
                                 if isinstance(finding.get(key), str)), None),
                "severity": finding.get("level", finding.get("severity")),
                "assessment": finding.get("assessment", summary.get("assessment")),
                "disposition": finding.get("disposition", finding.get("blocking"))}
    return [rows[key] for key in sorted(rows)]


def pin_review_findings(root, state, request):
    """Independently pin the finding set a corrected reviewer return must reproduce.

    Checks `expected_review`, the original claim, cycle, readiness snapshot and
    the actual review report; the malformed envelope is never consulted.
    """
    from knowledge_core import REVIEW, reconcile, same_reconciliation
    k, intent, workflow = context(root, state)
    if not s_profile(k):
        reject("correction_ineligible", "Review findings pin requires the S profile")
    active = k.get("expected_review")
    if not active or k.get("outstanding_boundary"):
        reject("correction_ineligible", "Review findings pin requires the single pending review boundary")
    boundary = pointer(root, workflow, active)
    ref = request.get("findings")
    if boundary.get("contract") != REVIEW or not isinstance(ref, dict):
        reject("correction_uncertain", "Review boundary or findings pin unavailable")
    value = pointer(root, workflow, ref)
    keys = {"contract", "workflow_id", "boundary", "claim", "cycle", "report", "findings"}
    if (not isinstance(value, dict) or set(value) != keys or value["contract"] != S_FINDINGS
            or value["workflow_id"] != workflow or value["boundary"] != active
            or value["claim"] != k.get("dispatch_claim") or value["cycle"] != boundary["cycle"]
            or state["execution"]["review_cycle"] != boundary["cycle"]):
        reject("correction_uncertain", "Findings pin differs from the pending review boundary, claim or cycle")
    current = reconcile(root, workflow, k, intent, "review", state=state)
    if (not same_reconciliation(current, pointer(root, workflow, boundary["readiness"]))
            or current["snapshot_digest"] != boundary["snapshot_digest"]):
        reject("correction_baseline_mismatch", "Review readiness changed since the original dispatch")
    report = value["report"]
    if not isinstance(report, dict) or report.get("ref") != state["artifacts"].get("review_report"):
        reject("correction_uncertain", "Findings pin names a different review report slot")
    expected = review_rows(report_result(pointer(root, workflow, report, json=False)))
    rows = value["findings"]
    fields = {"id", "content", "severity", "assessment", "disposition", "evidence"}
    if (not isinstance(rows, list) or any(not isinstance(row, dict) or set(row) != fields or not isinstance(row["evidence"], list)
                                          for row in rows)):
        reject("correction_uncertain", "Pinned findings differ from the v1 contract")
    for row in rows:
        for item in row["evidence"]:
            pointer(root, workflow, item, json=False)
    if [{key: row[key] for key in fields - {"evidence"}} for row in sorted(rows, key=lambda row: str(row["id"]))] != expected:
        reject("correction_uncertain", "Pinned findings differ from the actual review report; no cosmetic correction")
    return {"ref": ref, "digest": canonical_digest(value), "boundary": active, "claim": value["claim"],
            "cycle": value["cycle"], "report": report, "rows": expected}


def prepare_review(root, state, k, workflow, active, boundary, claim, lifecycle, request, lineage, *, eligibility_only=False):
    """Return-only reviewer format correction: no baseline, write paths or new review cycle."""
    if lineage and lineage[-1].get("resolution") is None:
        reject("correction_held", "Unsettled correction remains charged and held")
    if lineage and pointer(root, workflow, lineage[-1]["resolution"]).get("outcome") == "corrected":
        reject("correction_held", "Correction already settled successfully; commit the verified review once")
    s_ref, s_request = s_admission(root, state, k, workflow, active, boundary, claim, request, "reviewer")
    raw_ref, ordinary_ref = request.get("raw_return"), request.get("ordinary_evidence")
    if not isinstance(raw_ref, dict) or not isinstance(ordinary_ref, dict):
        reject("correction_uncertain", "Original reviewer return and ordinary evidence are required")
    first = pointer(root, workflow, lineage[0]["boundary"]) if lineage else None
    if first is not None:
        if raw_ref != first["originals"][0]["original"] or ordinary_ref != first["request"].get("ordinary_evidence"):
            reject("correction_uncertain", "Retry must name the exact first original return and ordinary evidence")
        originals = first["originals"]
    else:
        raw = pointer(root, workflow, raw_ref, json=False)
        originals = [{"original": raw_ref, "snapshot": retain_bytes(root, workflow, raw)}]
    if s_request["originals"] != originals:
        reject("correction_uncertain", "Correction request originals differ from the retained original return")
    s_capacity(root, state, k, workflow, boundary, s_request["root_ids"])
    pinned = pin_review_findings(root, state, request)
    from check_result_contract import build_report
    from knowledge_return_rejection import checker_classification, verify_rejection_boundary_evidence
    verify_rejection_boundary_evidence(boundary, pointer(root, workflow, ordinary_ref))
    observation = request.get("context_observation")
    if not observation:
        reject("correction_uncertain", "Trusted parent context observation unavailable; retain boundary for interruption recovery")
    check_context(root, state, boundary, observation)
    original_raw = pointer(root, workflow, originals[0]["snapshot"], json=False)
    facts = projection(original_raw, "return")
    _, checker, _ = build_report(argparse.Namespace(dispatch=boundary["dispatch"]["ref"], result=originals[0]["snapshot"]["ref"],
        boundary_evidence=ordinary_ref["ref"], context_observation=observation["ref"]), root)
    _, code = checker_classification(pointer(root, workflow, boundary["dispatch"]), original_raw, checker)
    if code != "schema_invalid":
        reject("correction_ineligible", "Only a malformed reviewer envelope is correctable; use the real review route")
    if eligibility_only:
        return {"eligible": True}
    dispatch_ref = request.get("dispatch")
    if dispatch_ref is None:
        reject("correction_ineligible", "Exact correction dispatch record required")
    dispatch = pointer(root, workflow, dispatch_ref)
    did, index = boundary["dispatch_id"], len(lineage) + 1
    if (dispatch.get("dispatch_id") != f"{did}-c{index}" or dispatch.get("agent") != boundary["role"]
            or dispatch.get("receipt_policy") != "model-gate/v1" or dispatch.get("current_state") != boundary["state"]):
        reject("correction_ineligible", "Correction dispatch must identify same role/state and charged index")
    value = {"contract": BOUNDARY, "workflow_id": workflow, "parent_boundary": active, "parent_claim": claim,
             "parent_dispatch_id": did, "dispatch_id": dispatch["dispatch_id"], "dispatch": dispatch_ref,
             "index": index, "role": boundary["role"], "state": boundary["state"],
             "intent_digest": boundary["intent_digest"], "parent_attempt_id": boundary["attempt_id"],
             "attempt_id": attempt_identity(workflow, dispatch["dispatch_id"]),
             "originals": originals, "kind": "review", "facts": facts, "ref_repairs": {}, "evidence": {},
             "failure_diagnostic": {"code": code, "detail": checker}, "allowed_paths": [], "baseline": None,
             "artifact_baseline": {}, "remaining_workspace_digest": None, "parent_delta": [],
             "parent_lifecycle": lifecycle, "cycle_token": None, "report_identity": {},
             "context_observation": observation, "request": copy.deepcopy(request),
             "mode": "reviewer", "slot_id": boundary["slot_id"], "root_ids": s_request["root_ids"],
             "correction_head": k.get("correction_head"), "correction": s_ref, "supersedes": None, "index_pin": None,
             "review": {"cycle": pinned["cycle"], "findings": pinned["ref"], "findings_digest": pinned["digest"],
                        "report": pinned["report"]}}
    return {"boundary": value, "transition_authorized": False}


def arm(root, state, request):
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    value = pointer(root, workflow, request["boundary"])
    lineage = k.get("correction_lineage", {}).get(value["parent_dispatch_id"], [])
    if any(row["boundary"] == request["boundary"] for row in lineage):
        return {"outcome": "correction_already_armed", "project_knowledge": k}
    expected = prepare(root, state, value["request"],baseline_frontier=value["baseline"])["boundary"]
    # Baselines are content-addressed by their pointer bytes, not proposal names. A reviewer has none.
    if value.get("kind") != "review" and pointer(root, workflow, value["baseline"]) != pointer(root, workflow, expected["baseline"]):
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
    if s_profile(k) and boundary.get("correction_head") != k.get("correction_head"):
        reject("correction_frontier_stale", "Correction head changed after the boundary was armed")
    if boundary["kind"] in ("pre", "final"):
        verify_tester_correction_inputs(root, state, pointer(root, workflow, boundary["parent_boundary"]), boundary)
    from knowledge_core import controls_for_state
    from check_knowledge_targets import baseline_matches
    if boundary["kind"] != "review" and not baseline_matches(root,pointer(root,workflow,boundary["baseline"]),controls_for_state(root,state)):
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
    chain = inspect_lifecycle(root, workflow, active, boundary, claim_ref)
    review = boundary["kind"] == "review"
    if review:
        delta = set()  # return-only: there is no mutation baseline to compare
    else:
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
        outcome, diagnostic, successor = "corrected", None, None
        try:
            if chain["status"] != "completed":
                reject("correction_native_failed", "Correction native status " + chain["status"])
            observation = request.get("context_observation")
            if observation is None:
                reject("correction_preflight_invalid", "Correction context observation required")
            observed = check_context(root, state, boundary, observation)
            if observed.get("reason") == "correction_execution_forbidden":
                reject("correction_execution_forbidden", "Correction child executed a forbidden tool")
            mode = boundary.get("mode")
            if mode in ("indexed", "sealed", "reviewer"):
                successor = request.get("successor")
                if not isinstance(successor, dict):
                    reject("correction_invalid", "Indexed, sealed and reviewer correction must name the immutable successor")
            if review:
                corrected_raw = pointer(root, workflow, successor, json=False)
            else:
                corrected_raw = evidence_bytes(root, boundary["allowed_paths"][0])
                if successor is not None and successor != {"ref": boundary["allowed_paths"][0], "sha256": digest_bytes(corrected_raw)}:
                    reject("correction_invalid", "Successor differs from the corrected canonical artifact")
            corrected = projection(corrected_raw, "return" if review else boundary["kind"])
            same_facts(root, {**boundary, "kind": "return"} if review else boundary, corrected)
            if mode in ("indexed", "sealed"):
                same_selected_facts(root, workflow, boundary, corrected_raw)
            if review:
                from knowledge_stage_evidence import verify_review_report
                pinned = pin_review_findings(root, state, boundary["request"])
                if pinned["digest"] != boundary["review"]["findings_digest"] or review_rows(corrected.get("result")) != pinned["rows"]:
                    reject("correction_changes_fact", "Corrected review changes a pinned finding, severity, assessment or report")
                verify_review_report(pointer(root, workflow, pinned["report"], json=False), corrected["result"])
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
                    result=successor["ref"] if review else boundary["allowed_paths"][0],
                    boundary_evidence=original_request["ordinary_evidence"]["ref"],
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
    if "mode" in boundary:
        value["successor"] = successor if outcome == "corrected" else None
    return {"resolution": value, "transition_authorized": False}


def interrupt_correction(root, k, boundary, attempt, chain, proof):
    """Charge a failed correction child, never retire or relabel its parent."""
    workflow = boundary["workflow_id"]
    did = boundary["parent_dispatch_id"]
    lineage = k["correction_lineage"][did]
    if (lineage[-1] != {"index": boundary["index"], "boundary": attempt["boundary"], "resolution": None}
            or k["correction_claim"] != attempt["claim"] or boundary["index"] != len(lineage)):
        reject("correction_held", "Interruption requires the exact charged child tail")
    value = {"contract": RESOLUTION, "workflow_id": workflow, "boundary": attempt["boundary"],
             "parent_boundary": boundary["parent_boundary"], "dispatch_id": did,
             "index": boundary["index"], "outcome": "correction_failed", "native_lifecycle": chain,
             "claim": attempt["claim"], "attempt_snapshots": [], "diagnostic": {"code": "interrupted"},
             "interruption": proof, "attempt": k["attempts"][attempt["attempt_id"]],
             "context_observation": None, "delta": [], "successor": None}
    lineage[-1]["resolution"] = store(root, workflow, "correction-interrupted", value)
    k.pop("correction_claim")
    k.pop("correction_boundary")
    verify_lineage(root, workflow, lineage, boundary["parent_boundary"], k=k)
    if s_profile(k):
        from knowledge_delivery_revision import correction_limit
        parent_value = pointer(root, workflow, boundary["parent_boundary"])
        return len(lineage) < correction_limit(root, k, parent_value)
    return len(lineage) < HARNESS_CORRECTION_LIMIT


def commit(root, state, request):
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    value = pointer(root, workflow, request["resolution"])
    lineage = k.get("correction_lineage", {}).get(value["dispatch_id"], [])
    if not lineage or not 1 <= value["index"] <= len(lineage):
        reject("correction_held", "Unknown correction lineage index")
    row = lineage[value["index"] - 1]
    if s_profile(k) and pointer(root, workflow, row["boundary"]).get("correction_head") != k.get("correction_head"):
        reject("correction_frontier_stale", "Correction head changed after the boundary was armed")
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


def selected_original(root, workflow, boundary, *, historical=False):
    """Exact bytes of the immutable seal or index candidate an S successor supersedes."""
    parent_value = pointer(root, workflow, boundary["parent_boundary"], historical=historical)
    if boundary["mode"] == "sealed":
        from knowledge_delivery_revision import chain
        return chain(root, workflow, parent_value, boundary["supersedes"], historical=historical)[-1][2]
    from knowledge_result_lineage import verified_record
    record = verified_record(root, workflow, parent_value, boundary["supersedes"], historical=historical, retained_only=True)
    return pointer(root, workflow, record["raw_snapshot"], json=False, historical=historical)


def same_selected_facts(root, workflow, boundary, corrected_raw, *, historical=False):
    """A successor must reproduce the selected seal/index facts exactly, not merely the drifted alias."""
    selected = selected_original(root, workflow, boundary, historical=historical)
    if projection(selected, boundary["kind"]) != projection(corrected_raw, boundary["kind"]):
        reject("correction_changes_fact", "Successor differs from the selected immutable seal or index facts")
    if boundary["kind"] == "final":
        from knowledge_delivery_revision import equivalent
        if not equivalent("TESTING", selected, corrected_raw):
            reject("correction_changes_fact", "Successor report is not equivalent to the sealed report")


def retained_successor(root, workflow, resolution, successor, *, historical=False):
    """Exact bytes of a sealed or indexed successor from its one retained attempt snapshot.

    The canonical report slot is reusable by later cycles, so it is never read here:
    one attempt original must equal the successor by ref and digest, and its
    retained bytes must hash to that digest.
    """
    attempts = resolution.get("attempt_snapshots")
    matches = [pair for pair in attempts if isinstance(pair, dict) and pair.get("original") == successor] \
        if isinstance(attempts, list) else []
    if len(matches) != 1:
        reject("correction_lineage_invalid", "Successor is not exactly one retained attempt snapshot")
    raw = pointer(root, workflow, matches[0]["snapshot"], json=False, historical=historical)
    if digest_bytes(raw) != successor.get("sha256"):
        reject("correction_lineage_invalid", "Retained successor snapshot differs from its digest")
    return raw


def successor_selection(root, workflow, boundary, resolution, *, historical=False):
    """Prove a corrected S resolution's immutable successor; the same check serves live and retained readers."""
    mode = boundary.get("mode")
    if (mode not in S_MODES or resolution.get("outcome") != "corrected" or resolution.get("boundary") is None
            or resolution.get("workflow_id") != workflow):
        reject("correction_uncertain", "No proven corrected successor")
    successor = resolution.get("successor")
    if mode == "default":
        if successor is not None:
            reject("correction_lineage_invalid", "Default correction cannot name a successor")
        prior = None
    else:
        if not isinstance(successor, dict):
            reject("correction_lineage_invalid", "Corrected successor pointer is missing")
        if mode == "reviewer":
            raw = pointer(root, workflow, successor, json=False, historical=historical)
            pinned = pointer(root, workflow, boundary["review"]["findings"], historical=historical)
            rows = [{key: row[key] for key in ("id", "content", "severity", "assessment", "disposition")}
                    for row in sorted(pinned["findings"], key=lambda row: str(row["id"]))]
            if (canonical_digest(pinned) != boundary["review"]["findings_digest"]
                    or review_rows(projection(raw, "return").get("result")) != rows):
                reject("correction_changes_fact", "Successor differs from the pinned review findings")
            prior = None
        else:
            raw = retained_successor(root, workflow, resolution, successor, historical=historical)
            same_selected_facts(root, workflow, boundary, raw, historical=historical)
            prior = boundary["supersedes"]
    return {"mode": mode, "boundary": resolution["boundary"], "dispatch_id": resolution.get("dispatch_id"),
            "supersedes": prior, "prior_digest": prior["sha256"] if prior else boundary["originals"][0]["original"]["sha256"],
            "successor": successor, "selected_digest": successor["sha256"] if successor else None,
            "equivalent": True}


def select_s_successor(root, state, resolution):
    """Select an S correction's immutable successor only when it is proven factually equivalent.

    `resolution` is the committed correction pointer or its resolved value. The
    result names the prior and selected digests; it grants no transition.
    """
    k, _, workflow = context(root, state)
    if not s_profile(k):
        reject("correction_ineligible", "Successor selection requires the S profile")
    value = pointer(root, workflow, resolution) if isinstance(resolution, dict) and set(resolution) == {"ref", "sha256"} else resolution
    if not isinstance(value, dict) or value.get("contract") != RESOLUTION:
        reject("correction_uncertain", "Correction resolution required")
    selection = successor_selection(root, workflow, pointer(root, workflow, value["boundary"]), value)
    if selection["successor"] is not None:
        # Selecting live bytes also needs the canonical artifact to still equal the successor.
        pointer(root, workflow, selection["successor"], json=False)
    return selection


def published_seals_committed(root, workflow, k, parent_boundary, lineage, *, historical=False):
    """Where the closed S tester parent retained a delivery chain, every superseding
    revision must name a committed sealed correction of this lineage."""
    from knowledge_delivery_revision import chain
    parent_value = pointer(root, workflow, parent_boundary, historical=historical)
    committed = [row["resolution"] for row in lineage]
    for ref in k.get("boundary_history", []):
        closed_resolution = pointer(root, workflow, ref, historical=historical)
        if closed_resolution.get("boundary") != parent_boundary or not closed_resolution.get("delivery_revision"):
            continue
        for _, revision, _ in chain(root, workflow, parent_value, closed_resolution["delivery_revision"],
                                    historical=historical):
            if revision.get("supersedes") is not None and revision.get("correction_resolution") not in committed:
                reject("correction_lineage_invalid", "Retained delivery revision lacks its committed sealed correction")


def verify_lineage(root, workflow, lineage, parent_boundary, *, historical=False, k=None, pending_tail=False):
    """`pending_tail` (candidate validation only) lets the final row stay unsettled after its
    identity, parent claim and parent lifecycle checks; settlement checks never run for it."""
    s = k is not None and s_profile(k)
    if not isinstance(lineage, list) or (not s and len(lineage) > HARNESS_CORRECTION_LIMIT):
        reject("correction_lineage_invalid", "Invalid charged correction lineage")
    if not lineage:
        return lineage
    original_parent = pointer(root, workflow, parent_boundary, historical=historical)
    if s:
        from knowledge_delivery_revision import correction_limit
        if len(lineage) > correction_limit(root, k, original_parent, historical=historical):
            reject("correction_lineage_invalid", "S correction lineage exceeds the slot correction capacity")
    first = None
    for index, row in enumerate(lineage, 1):
        boundary = pointer(root, workflow, row["boundary"], historical=historical)
        if (boundary.get("contract") != BOUNDARY or boundary.get("parent_boundary") != parent_boundary
                or row.get("index") != index or boundary.get("index") != index
                or boundary.get("workflow_id") != workflow
                or boundary.get("parent_dispatch_id") != original_parent["dispatch_id"]
                or boundary.get("dispatch_id") != f"{original_parent['dispatch_id']}-c{index}"
                or any(boundary.get(field) != original_parent.get(field)
                       for field in ("role", "state", "intent_digest"))
                or boundary.get("parent_attempt_id") != original_parent["attempt_id"]
                or boundary.get("attempt_id") != attempt_identity(workflow, boundary["dispatch_id"])):
            reject("correction_lineage_invalid", "Correction parent or index differs")
        if first is None:
            first = boundary
        elif any(boundary.get(field) != first.get(field) for field in (
                "originals", "facts", "allowed_paths", "ref_repairs", "evidence",
                "kind", "parent_claim", "parent_lifecycle", "cycle_token", "report_identity",
                "mode", "supersedes", "index_pin")):
            reject("correction_lineage_invalid", "Correction retry changed the pinned original or parent evidence")
        if s and (boundary.get("mode") not in S_MODES or boundary.get("slot_id") != original_parent.get("slot_id")
                  or not isinstance(boundary.get("root_ids"), list)):
            reject("correction_lineage_invalid", "S correction boundary lacks its mode, slot or roots")
        parent_claim = pointer(root, workflow, boundary["parent_claim"], historical=historical)
        if parent_claim != {"contract": "knowledge-core-dispatch-claim/v1",
                            "workflow_id": workflow, "boundary": parent_boundary,
                            "dispatch_id": original_parent["dispatch_id"],
                            "intent_digest": original_parent["intent_digest"]}:
            reject("correction_lineage_invalid", "Correction parent claim differs")
        parent_chain = inspect_lifecycle(root, workflow, parent_boundary, original_parent,
                                         boundary["parent_claim"], historical=historical)
        if parent_chain["status"] != "completed" or boundary.get("parent_lifecycle") != parent_chain:
            reject("correction_lineage_invalid", "Correction parent lifecycle differs")
        for pair in boundary["originals"]:
            raw = pointer(root, workflow, pair["snapshot"], json=False, historical=historical)
            if digest_bytes(raw) != pair["original"]["sha256"]:
                reject("correction_lineage_invalid", "Pinned original snapshot identity differs")
        if row.get("resolution") is None:
            if pending_tail and index == len(lineage):
                continue
            reject("correction_held", "Unsettled correction remains held")
        value = pointer(root, workflow, row["resolution"], historical=historical)
        if (value.get("contract") != RESOLUTION or value.get("boundary") != row["boundary"]
                or value.get("parent_boundary") != parent_boundary or value.get("workflow_id") != workflow
                or value.get("dispatch_id") != boundary.get("parent_dispatch_id")
                or value.get("index") != index or value.get("outcome") not in ("corrected", "correction_failed", "correction_not_started")):
            reject("correction_lineage_invalid", "Correction settlement differs")
        chain = inspect_lifecycle(root, workflow, row["boundary"], boundary, value.get("claim"),
                                  historical=historical)
        if chain != value.get("native_lifecycle"):
            reject("correction_lineage_invalid", "Correction lifecycle changed")
        if value.get("interruption"):
            if (value["outcome"] != "correction_failed" or value.get("attempt_snapshots") != []
                    or value.get("diagnostic") != {"code": "interrupted"} or value.get("context_observation")
                    or value.get("successor") or value.get("delta") != []):
                reject("correction_lineage_invalid", "Interrupted child cannot supply correction evidence")
            from knowledge_operations import verify_interruption
            retained = {"attempts": {boundary["attempt_id"]: value["attempt"]}}
            verify_interruption(root, workflow, retained, boundary, value, historical=historical)
            continue
        # Attempt paths and snapshots are verified first: a sealed or indexed successor
        # is proven from these retained bytes, never from the reusable canonical slot.
        attempts = value.get("attempt_snapshots", [])
        expected_paths = [] if value["outcome"] == "correction_not_started" else boundary["allowed_paths"]
        if [pair["original"]["ref"] for pair in attempts] != expected_paths:
            reject("correction_lineage_invalid", "Correction attempt snapshot paths differ")
        for pair in attempts:
            raw = pointer(root, workflow, pair["snapshot"], json=False, historical=historical)
            if digest_bytes(raw) != pair["original"]["sha256"]:
                reject("correction_lineage_invalid", "Correction attempt snapshot identity differs")
        if value["outcome"] == "corrected":
            if index != len(lineage):
                reject("correction_lineage_invalid", "Correction continued after successful settlement")
            observed = pointer(root, workflow, value["context_observation"], historical=historical)
            if (chain["status"] != "completed" or observed.get("verdict") != "evidenced"
                    or observed.get("boundary") != row["boundary"] or observed.get("native_lifecycle") != chain):
                reject("correction_lineage_invalid", "Corrected settlement lacks evidenced completed correction")
            if s:
                successor_selection(root, workflow, boundary, value, historical=historical)
        elif value["outcome"] == "correction_not_started":
            if chain["status"] not in ("vetoed", "unclaimed") or value.get("delta"):
                reject("correction_lineage_invalid", "Correction no-start contradicts lifecycle or delta")
        elif chain["status"] not in ("completed", "failed", "aborted"):
            reject("correction_lineage_invalid", "Failed correction requires a native terminal")
    settled = lineage[:-1] if pending_tail and lineage[-1].get("resolution") is None else lineage
    if s and settled and original_parent.get("role") == "tester":
        published_seals_committed(root, workflow, k, parent_boundary, settled, historical=historical)
    return lineage


def corrected_selection(root, workflow, lineage, parent_boundary, selected, *, historical=False, k=None):
    """Bind the ordinary delivery to the last successful correction's exact bytes.

    A valid schema or a matching cycle token alone cannot authorize later
    changes to facts. Historical reads compare pointers, not mutable aliases.
    """
    if not lineage:
        return
    verify_lineage(root, workflow, lineage, parent_boundary, historical=historical, k=k)
    row = lineage[-1]
    boundary = pointer(root, workflow, row["boundary"], historical=historical)
    result = pointer(root, workflow, row["resolution"], historical=historical)
    if result["outcome"] != "corrected":
        reject("correction_held", "No successful correction settlement; retain parent for correction or uncorrectable recovery")
    # A reviewer successor is a persisted return, not a writable canonical artifact.
    expected = [result["successor"]] if boundary.get("mode") == "reviewer" else [pair["original"] for pair in result["attempt_snapshots"]]
    if selected != expected:
        reject("correction_changes_fact", "Ordinary delivery differs from settled correction artifact identity")
    if not historical:
        for ref in selected:
            pointer(root, workflow, ref, json=False)

def verified_selection(root, workflow, k, lineage, parent_boundary, selected, *, historical=False):
    """S selection: only a proven corrected successor of a verified lineage is delivered.

    Indexed and sealed corrections are proven by `successor_selection` inside the
    lineage verifier; default and reviewer corrections must also deliver the exact
    settled bytes. A lineage that did not end in a correction selects nothing.
    """
    if not lineage:
        return
    verify_lineage(root, workflow, lineage, parent_boundary, historical=historical, k=k)
    row = lineage[-1]
    if pointer(root, workflow, row["resolution"], historical=historical).get("outcome") != "corrected":
        reject("correction_held", "No successful correction settlement; retain parent for correction or uncorrectable recovery")
    if pointer(root, workflow, row["boundary"], historical=historical).get("mode") in ("indexed", "sealed"):
        return
    corrected_selection(root, workflow, lineage, parent_boundary, selected, historical=historical, k=k)


def tester_corrected_selection(root, state, report):
    k = state["execution"]["project_knowledge"]
    if not (harness_profile(k) or s_profile(k)):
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
    corrected_selection(root, workflow, lineage, active, selected, k=k)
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
