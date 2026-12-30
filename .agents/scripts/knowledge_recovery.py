"""Publication-failure and admission-refusal checks; no runner attestation."""
from __future__ import annotations

from check_knowledge_targets import CheckError, evidence_bytes, digest_bytes, strict_json, ignored_runtime_ref
from knowledge_bootstrap import _sync_dir
from knowledge_core import approved_scope, pointer
from workflow_definition import requires_default
import knowledge_worktree as worktree


def reject(message):
    raise CheckError("core_recovery_invalid", message)


def record_publication_failure(root,state_ref,expected,operation,error):
    """Write an immutable observation, never a resolution or recovery authorization."""
    import os
    import uuid
    from knowledge_bootstrap import canonical_bytes
    from check_knowledge_targets import valid_workflow_id
    state_raw=evidence_bytes(root,state_ref)
    state=strict_json(state_raw,state_ref,"core_recovery_invalid")
    workflow=state["workflow_id"]
    valid_workflow_id(workflow)
    if not requires_default(state) or state_ref!=f".agents/orchestration/runtime/{workflow}.json":
        reject("Publication diagnostic requires canonical staged state")
    k=state.get("execution",{}).get("project_knowledge",{})
    ref=f".agents/orchestration/runtime/{workflow}-evidence/core-publication-rejected-{uuid.uuid4().hex}.json"
    ignored_runtime_ref(root,workflow,ref)
    value={"contract":"knowledge-core-publication-rejection/v1","workflow_id":workflow,
           "operation":operation,"expected_state_sha256":expected,"observed_state_sha256":digest_bytes(state_raw),
           "boundary":k.get("outstanding_boundary") or k.get("expected_review"),
           "claim":k.get("dispatch_claim"),"reason":str(error)[:500]}
    target=root/ref
    target.parent.mkdir(exist_ok=True)
    ignored_runtime_ref(root,workflow,ref)
    with target.open("xb") as handle:
        handle.write(canonical_bytes(value))
        handle.flush()
        os.fsync(handle.fileno())
    _sync_dir(target.parent)
    return {"ref":ref,"sha256":digest_bytes(canonical_bytes(value))}


def attach_publication_failure(root,state_ref,expected,operation,error):
    """Attach evidence or diagnostic-storage failure without hiding the primary error."""
    try:
        error.publication_diagnostic=record_publication_failure(root,state_ref,expected,operation,error)
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as diagnostic_error:
        error.publication_diagnostic_error=str(diagnostic_error)


def admission_codes_for_stage(stage):
    """Select refusal authority from the stage, not caller evidence.

    W01a: the unprofiled v6 implementation proves a narrow pre-spawn retry
    refusal. This is a stop-only route; it never authorizes another try.
    """
    return frozenset(("retry_predecessor_invalid",)) if stage == "IMPLEMENTATION" else frozenset()


def admission_observation(root, state, did, *, excluded=()):
    """Observe uncertainty before reproducing an error; an error is not proof of a native veto."""
    from check_knowledge_targets import review_snapshot
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    excluded = {(p["ref"], p["sha256"]) for p in excluded}
    files = {}
    for path in (root / prefix).rglob("*"):
        if path == root / prefix / "core-worktree-identity.json":
            continue
        if path.is_symlink():
            raise CheckError("core_admission_uncertain", "Symlink evidence is uncertain; inspect the reference before proceeding")
        if not path.is_file():
            continue
        ref = path.relative_to(root).as_posix()
        raw = evidence_bytes(root, ref)
        try:
            value = strict_json(raw, ref, "core_admission_uncertain")
        except CheckError:
            value = None
        files[ref] = (raw, value)
    def bound(value, seen):
        if isinstance(value, dict):
            if value.get("dispatch_id") == did:
                return True
            if set(value) == {"ref", "sha256"} and value["ref"] in files and value["ref"] not in seen:
                raw, linked = files[value["ref"]]
                if digest_bytes(raw) == value["sha256"] and bound(linked, seen | {value["ref"]}):
                    return True
            return any(bound(v, seen) for v in value.values())
        return isinstance(value, list) and any(bound(v, seen) for v in value)
    records = []
    for ref, (raw, value) in sorted(files.items()):
        pin = {"ref": ref, "sha256": digest_bytes(raw)}
        contract = value.get("contract", "") if isinstance(value, dict) else ""
        if not isinstance(contract, str):
            # Invalid contract metadata is not evidence of no execution.
            value = None
            contract = ""
        if (ref, pin["sha256"]) in excluded and contract in (
                "knowledge-core-admission-refusal/v1", "knowledge-core-admission-observation/v1", "orchestrator-transition-decision/v1"):
            continue
        uncertain = (contract.startswith("knowledge-core-native-") or contract in (
            "knowledge-core-claim-rejection/v1", "knowledge-core-lifecycle-rejection/v1",
            "knowledge-core-publication-rejection/v1", "knowledge-core-admission-refusal/v1"))
        if ((uncertain and bound(value, {ref})) or (value is None and (did in ref or did.encode() in raw))):
            records.append(pin)
    markers = {}
    for ref in (prefix + "core-parent-live.json", prefix + "core-delegated-writer-live.json"):
        observed = worktree.read_marker(root, ref)
        if observed is not None and observed[0] is None:
            raise CheckError("core_admission_uncertain", "Unreadable live marker: " + ref)
        markers[ref] = (None if observed is None or worktree.stale_marker(root, state, observed[1])
                        else digest_bytes(observed[0]))
    closed_ids = [pointer(root, workflow, pointer(root, workflow, p)["boundary"])["dispatch_id"]
                  for p in k.get("boundary_history", [])]
    return {"outstanding_boundary": k.get("outstanding_boundary"), "expected_review": k.get("expected_review"),
            "claim": k.get("dispatch_claim"), "closed_dispatch_ids": closed_ids,
            "result_index": [row for row in state.get("metadata", {}).get("raw_context", {}).get("agent_outputs", [])
                             if isinstance(row, dict) and row.get("dispatch_id") == did],
            "records": records, "markers": markers,
            "workspace_digest": review_snapshot(root, approved_scope(state), None, {})}


def admission_certain(observation, did):
    return not (observation["outstanding_boundary"] or observation["expected_review"] or observation["claim"]
                or did in observation["closed_dispatch_ids"] or observation["result_index"]
                or observation["records"] or any(observation["markers"].values()))


def admission_refusal(root, state, request, *, excluded=()):
    from check_knowledge_targets import canonical_digest
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    allowed_codes = admission_codes_for_stage(state["current_state"])
    if not allowed_codes:
        reject("Admission refusal requires an IMPLEMENTATION retry refusal")
    # The caller cannot substitute another profile or in-memory state to
    # widen refusal authority. Bind the observation to the persisted bytes.
    state_ref=f".agents/orchestration/runtime/{workflow}.json"
    source_raw=evidence_bytes(root,state_ref)
    if strict_json(source_raw,state_ref,"core_admission_uncertain")!=state:
        raise CheckError("core_admission_uncertain","Admission state differs from persisted runtime; retain original authority")
    dispatch = pointer(root, workflow, request["dispatch"])
    did = dispatch["dispatch_id"]
    observation = admission_observation(root, state, did, excluded=excluded)
    if not admission_certain(observation, did):
        raise CheckError("core_admission_uncertain", "Execution uncertain; inspect and reconcile the current attempt or prepare the same work again")
    try:
        from knowledge_core import prepare
        prepare(root, state, request)
    except CheckError as exc:
        if exc.code not in allowed_codes:
            raise
        code, message = exc.code, str(exc)
    else:
        reject("Admission refusal is not reproducible: prepare succeeds")
    if evidence_bytes(root,state_ref)!=source_raw:
        raise CheckError("core_admission_uncertain","Runtime state changed during admission observation")
    return {"contract": "knowledge-core-admission-refusal/v1", "workflow_id": workflow,
            "dispatch_id": did, "request": {"dispatch": request["dispatch"], "allowed_paths": request["allowed_paths"]},
            "dispatch": request["dispatch"], "state_sha256": digest_bytes(source_raw),
            "history_digest": canonical_digest(state["history"]), "intent": k.get("intent"),
            "boundary_history_tail": k.get("boundary_history", [])[-1:],
            "observation": observation, "observation_digest": canonical_digest(observation),
            "code": code, "message": message, "transition_authorized": False}


def verify_admission_refusal(root, state, ref, decision, *, decision_pointer=None):
    workflow = state["workflow_id"]
    saved = pointer(root, workflow, ref)
    exclusions = [ref] + ([decision_pointer] if decision_pointer is not None else [])
    observation_ref = saved.get("observation_pointer")
    if observation_ref:
        if pointer(root, workflow, observation_ref).get("observation") != saved["observation"]:
            reject("Admission refusal observation pointer differs")
        exclusions.append(observation_ref)
    actual = admission_refusal(root, state, saved["request"], excluded=exclusions)
    comparable = {key: value for key, value in saved.items() if key != "observation_pointer"}
    if comparable != actual:
        raise CheckError("core_admission_uncertain", "Admission observation mismatch; inspect and reconcile the current attempt or prepare the same work again")
    return saved
