"""Read-only v6 bootstrap proposal and orchestrator-owned publication helpers.

B01 only stages initial records; no v6 execution authorization.
The publication lock coordinates callers of this helper, not arbitrary writers.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import tempfile
from pathlib import Path

from check_knowledge_targets import (
    CheckError, digest_bytes, evidence_bytes, ignored_runtime_ref, read_optional_bytes, strict_json,
    status_preview, validate_policy_snapshot, valid_workflow_id, optional_regular_path,
)
from workflow_definition import DEFAULT_ADOPTION, DEFAULT_MODE, lifecycle_kind, reject_retired_knowledge
from knowledge_projection import (
    ENVELOPE_FIELDS, configured_slot_attempts, envelope, envelope_errors, has_envelope, is_pristine,
)
from runtime_state_publication import state_lock, replace_locked, read_expected_state, observe_state_commit

RUNTIME = ".agents/orchestration/runtime"
INITIAL = {"wf_feature_development": "REQUIREMENT_ANALYSIS",
           "wf_bug_resolving": "BUG_ANALYSIS", "wf_quick_update": "QUICK_ANALYSIS"}


def reject(message):
    raise CheckError("knowledge_bootstrap_invalid", message)


def canonical_bytes(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def policy_ref(workflow):
    return f"{RUNTIME}/{workflow}-evidence/knowledge-policy.json"


def fragment(pointer):
    """The only v6 enrollment shape: unprofiled, with no retry pin or worktree identity.

    Excludes the projection log fields, which `knowledge_projection.envelope` owns.
    """
    return {"mode": DEFAULT_MODE, "adoption_ref": DEFAULT_ADOPTION, "policy": pointer,
            "plan_check": None, "intent": None, "results": [], "outstanding_boundary": None,
            "expected_review": None, "review": None, "completion": None}


def verify_initial(root, ref, state):
    workflow = state.get("workflow_id")
    if not isinstance(workflow, str):
        reject("Missing workflow ID")
    valid_workflow_id(workflow)
    if ref != f"{RUNTIME}/{workflow}.json" or lifecycle_kind(state,bootstrap=True)!="core":
        reject("Bootstrap requires canonical fresh v6 delivery state")
    name = state["workflow_name"]
    if (state.get("runtime_schema_version") != 1 or state.get("current_state") != INITIAL[name]
            or state.get("previous_state") is not None or state.get("status") != "running"
            or state.get("active_agent") != "req_analyzer" or state.get("history") != []):
        reject("Bootstrap requires pristine initial state")
    # Compare authoritative initial template for stateful slots, not request text.
    model_ref = f".agents/orchestration/{name}/state-model.md"
    model = evidence_bytes(root, model_ref).decode("utf-8-sig")
    match = re.search(r"## Runtime state template[\s\S]*?\x60\x60\x60json\n([\s\S]*?)\n\x60\x60\x60", model.replace("\r\n", "\n"))
    if match is None:
        reject("Missing authoritative workflow template")
    template = json.loads(match[1])
    for key in ("approval", "testing", "artifacts"):
        if state.get(key) != template[key]:
            reject(f"Bootstrap requires pristine {key}")
    execution = state.get("execution")
    if not isinstance(execution, dict):
        reject("Missing execution")
    expected = {k: v for k, v in template["execution"].items() if k != "project_knowledge"}
    # Independent advisor opt-in is allowed only at fresh initialization.
    # Preserve it; never infer enrollment from knowledge mode.
    advisor = execution.get("advisor_reconciliation")
    if advisor is not None and "advisor_reconciliation" not in expected:
        from advisor_reconciliation_runtime import advisor_reconciliation_errors
        issues = advisor_reconciliation_errors(root, state, allow_pristine=True)
        if issues or set(advisor) - {"mode", "ledger_ref", "approval_ref", "completion_profile", "completion_policy"}:
            reject("Invalid initial independent advisor enrollment")
        expected["advisor_reconciliation"] = advisor
    if {k: v for k, v in execution.items() if k != "project_knowledge"} != expected:
        reject("Bootstrap requires pristine execution")
    metadata = state.get("metadata")
    if not isinstance(metadata, dict) or not metadata.get("updated_at"):
        reject("Missing materialized metadata")
    raw = metadata.get("raw_context")
    additional = metadata.get("additional_context")
    if (not isinstance(raw, dict) or raw.get("agent_outputs") != []
            or not isinstance(additional, dict) or not isinstance(additional.get("notes"), list)
            or any(isinstance(n, str) and n.startswith("project_knowledge=")
                   for n in additional["notes"])):
        reject("Prior output or contradictory enrollment marker")
    return workflow


def verify_default_policy(root, state):
    workflow = state.get("workflow_id")
    if not isinstance(workflow, str):
        reject("Missing workflow ID")
    valid_workflow_id(workflow)
    k = state.get("execution", {}).get("project_knowledge")
    if not isinstance(k, dict) or k.get("mode") != DEFAULT_MODE or k.get("adoption_ref") != DEFAULT_ADOPTION:
        reject("Missing or incompatible default enrollment")
    try:
        reject_retired_knowledge(k)
    except ValueError as exc:
        reject(str(exc))
    pointer = k.get("policy")
    if (not isinstance(pointer, dict) or set(pointer) != {"ref", "sha256"}
            or pointer["ref"] != policy_ref(workflow) or not isinstance(pointer["sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", pointer["sha256"])):
        reject("Invalid canonical policy pointer")
    raw = evidence_bytes(root, pointer["ref"], pointer["sha256"])
    snapshot = validate_policy_snapshot(strict_json(raw, pointer["ref"], "policy_snapshot_invalid"), pointer["ref"])
    if raw != canonical_bytes(snapshot):
        reject("Policy snapshot bytes are not canonical")
    from advisor_reconciliation_runtime import enrollment_errors
    advisor_issues = enrollment_errors(root, state)
    if advisor_issues:
        reject("; ".join(advisor_issues))
    return snapshot


def propose(root, ref, state):
    return _propose(root, verify_initial(root, ref, state), state)


def _propose(root, workflow, state):
    ref_policy = policy_ref(workflow)
    k = state["execution"].get("project_knowledge")
    base = None if k is None else {f: v for f, v in k.items() if f not in ENVELOPE_FIELDS}
    if base is not None and base != fragment(None):
        snapshot = verify_default_policy(root, state)
        # An initialized record replays only as the exact unprofiled fragment plus its own log.
        if base != fragment(k["policy"]) or envelope_errors(k):
            reject("Bootstrap cannot replace initialized execution evidence")
        raw = canonical_bytes(snapshot)
        knowledge = copy.deepcopy(k)
        outcome = "already_initialized"
    else:
        # Keep a creation-time budget pin; only a workflow created without one pins it here.
        if k is not None and has_envelope(k) and not is_pristine(k):
            reject("Bootstrap requires a pristine projection log")
        log = k if k is not None and has_envelope(k) else envelope(configured_slot_attempts(root))
        # No registry inspection for disabled mode; no disk writes.
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        snapshot = status["policy_snapshot"]
        raw = canonical_bytes(snapshot)
        pointer = {"ref": ref_policy, "sha256": digest_bytes(raw)}
        existing = read_optional_bytes(root, ref_policy)
        if existing is not None and existing != raw:
            reject("Existing policy differs; reserve a new workflow or review setup")
        knowledge = {**fragment(pointer), **{f: copy.deepcopy(log[f]) for f in ENVELOPE_FIELDS}}
        outcome = "ready"
    from advisor_reconciliation_runtime import bootstrap_enrollment
    advisor_publications = bootstrap_enrollment(root, state)
    # Native journal is never created or accepted by the core bootstrap.
    if read_optional_bytes(root, f"{RUNTIME}/{workflow}-evidence/knowledge-native.json") is not None:
        reject("Unexpected native journal")
    return {"outcome": outcome, "policy_snapshot": snapshot, "policy_bytes": raw.decode("utf-8"),
            "project_knowledge": knowledge,
            "advisor_publications": advisor_publications, "transition_authorized": False}


def _sync_dir(path):
    # Windows cannot portably open directories for fsync.
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _temporary(parent, data):
    fd, name = tempfile.mkstemp(prefix=".knowledge-bootstrap-", dir=parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise
    return Path(name)


def store(root,workflow,kind,value,*,identity=None):
    """No-clobber canonical evidence; content addressed unless an exact slot is supplied."""
    raw=canonical_bytes(value)
    digest=digest_bytes(raw)
    if identity is not None and (not isinstance(identity,str) or len(identity)!=64
            or any(c not in "0123456789abcdef" for c in identity)):
        raise CheckError("core_provenance_invalid","Invalid immutable evidence slot identity")
    ref=f".agents/orchestration/runtime/{workflow}-evidence/core-{kind}-{identity or digest}.json"
    ignored_runtime_ref(root,workflow,ref)
    target=root/ref
    temp=_temporary(target.parent,raw)
    try:
        try:
            os.link(temp,target)
        except FileExistsError:
            pass
        evidence_bytes(root,ref,digest)
        _sync_dir(target.parent)
    finally:
        temp.unlink(missing_ok=True)
    return {"ref":ref,"sha256":digest}


@observe_state_commit
def publish(root, ref, expected_state_sha256):
    """Explicit orchestrator helper, not called by read-only bootstrap CLI.

    Requires a pre-existing ignored runtime directory and a single writer.
    Caller must verify ignore status under the project Git contract before use.
    """
    return _publish(root, ref, expected_state_sha256, checked=False)


def _publish(root, ref, expected_state_sha256, *, checked):
    from knowledge_operations import require_publication
    require_publication(root, ref, expected_state_sha256, "bootstrap-publish", {})
    raw_state = read_expected_state(root, ref, expected_state_sha256)
    state = strict_json(raw_state, ref, "knowledge_bootstrap_invalid")
    workflow = verify_initial(root, ref, state)
    if checked:
        ignored_runtime_ref(root, workflow, ref)
    runtime_path = optional_regular_path(root, ref)
    parent = runtime_path.parent
    with state_lock(runtime_path, expected_state_sha256):
        read_expected_state(root, ref, expected_state_sha256)
        proposal = _propose(root, workflow, state)
        knowledge = proposal["project_knowledge"]
        if checked:
            ignored_runtime_ref(root, workflow, policy_ref(workflow))
        if proposal["outcome"] == "already_initialized":
            return proposal
        pointer = knowledge["policy"]
        raw = proposal["policy_bytes"].encode("utf-8")
        target = root / pointer["ref"]
        target.parent.mkdir(exist_ok=True)
        # Recheck ancestors after directory creation (stable workspace assumption).
        existing = read_optional_bytes(root, pointer["ref"])
        if existing is None:
            temp = _temporary(target.parent, raw)
            try:
                try:
                    os.link(temp, target)
                except FileExistsError:
                    pass
                _sync_dir(target.parent)
            finally:
                temp.unlink(missing_ok=True)
        evidence_bytes(root, pointer["ref"], pointer["sha256"])
        # Advisor opt-in has its own immutable identity; it never enrolls an initialized workflow.
        for item in proposal["advisor_publications"].get("files", []):
            advisor_target = root / item["ref"]
            advisor_target.parent.mkdir(exist_ok=True)
            existing_advisor = read_optional_bytes(root, item["ref"])
            advisor_raw = item["bytes"].encode("utf-8")
            if existing_advisor is not None and existing_advisor != advisor_raw:
                reject("Divergent partial advisor bootstrap")
            if existing_advisor is None:
                advisor_temp = _temporary(advisor_target.parent, advisor_raw)
                try:
                    try:
                        os.link(advisor_temp, advisor_target)
                    except FileExistsError:
                        pass
                    _sync_dir(advisor_target.parent)
                finally:
                    advisor_temp.unlink(missing_ok=True)
            evidence_bytes(root, item["ref"], digest_bytes(advisor_raw))
        if proposal["advisor_publications"].get("policy"):
            state["execution"]["advisor_reconciliation"]["completion_policy"] = proposal["advisor_publications"]["policy"]
        state["execution"]["project_knowledge"] = knowledge
        from knowledge_operations import link_result
        # The request is empty; the group records the policy evidence it enrolls.
        link_result(root, state, proposal, facts=[{"kind": "policy", "ref": dict(pointer)}])
        temp = _temporary(parent, canonical_bytes(state))
        try:
            read_expected_state(root, ref, expected_state_sha256)
            replace_locked(temp, runtime_path, expected_state_sha256)
            _sync_dir(parent)
        finally:
            temp.unlink(missing_ok=True)
        verify_default_policy(root, state)
        return proposal


def publish_checked(root, ref, expected_state_sha256):
    from knowledge_operations import require_publication
    require_publication(root, ref, expected_state_sha256, "bootstrap-publish", {})
    try:
        return _publish_checked(root,ref,expected_state_sha256)
    except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as error:
        from knowledge_recovery import attach_publication_failure
        attach_publication_failure(root,ref,expected_state_sha256,"bootstrap-publish",error)
        raise


@observe_state_commit
def _publish_checked(root, ref, expected_state_sha256):
    """Orchestrator entry: validate canonical ignored storage before publication."""
    proposal = _publish(root, ref, expected_state_sha256, checked=True)
    persisted = strict_json(evidence_bytes(root, ref), ref, "knowledge_bootstrap_invalid")
    verify_default_policy(root, persisted)
    ignored_runtime_ref(root, persisted["workflow_id"], policy_ref(persisted["workflow_id"]))
    proposal.update(state_sha256=digest_bytes(evidence_bytes(root, ref)),
                    transition_authorized=False)
    return proposal
