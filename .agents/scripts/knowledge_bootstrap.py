"""Read-only v6 bootstrap proposal and orchestrator-owned publication helpers.

B01 only stages initial records; no v6 execution authorization.
The publication lock coordinates callers of this helper, not arbitrary writers.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path

from check_knowledge_targets import (
    CheckError, digest_bytes, evidence_bytes, read_optional_bytes, strict_json,
    status_preview, validate_policy_snapshot, valid_workflow_id, optional_regular_path,
)
from workflow_definition import DEFAULT_ADOPTION, DEFAULT_MODE, lifecycle_kind, s_rollout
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


def retry_policy_ref(workflow):
    return f"{RUNTIME}/{workflow}-evidence/core-retry-policy.json"


def fragment(pointer, *, profile=None, retry_policy=None, retry_ref=None, worktree_identity=None):
    value={"mode": DEFAULT_MODE, "adoption_ref": DEFAULT_ADOPTION, "policy": pointer,
           "plan_check": None, "intent": None, "results": [], "outstanding_boundary": None,
           "expected_review": None, "review": None, "completion": None}
    if profile is not None:
        value["contract_profile"]=profile
        if retry_policy is not None:
            value["retry_policy"]=retry_policy
            value["retry_policy_ref"]=retry_ref
        from workflow_definition import core_contract_profile
        core_contract_profile(value)
    if worktree_identity is not None:
        value["worktree_identity"] = worktree_identity
    return value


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
    if "native_guard" not in k and "native_adoption_ref" not in k:
        from workflow_definition import core_contract_profile
        try:
            core_contract_profile(k)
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
    from workflow_definition import s_profile
    if s_profile(k):
        from knowledge_retry_policy import pinned_policy
        pinned_policy(root,k,workflow,workflow_name=state.get("workflow_name"))
    return snapshot


def initial_profile(knowledge, rollout):
    """Select only for pristine fragments; initialized replay uses the raw pin."""
    from workflow_definition import S_CONTRACT_PROFILE, fresh_core_profile, s_fresh_eligible
    if knowledge == fragment(None, profile=S_CONTRACT_PROFILE):
        if not s_fresh_eligible(rollout):
            reject("S enrollment is disabled or mixed with another writer switch")
        return S_CONTRACT_PROFILE
    return fresh_core_profile(rollout)


def propose(root, ref, state):
    proposal, _ = _propose(root, verify_initial(root, ref, state), state)
    return proposal


def _propose(root, workflow, state):
    rollout = None
    identity = None
    ref_policy = policy_ref(workflow)
    from workflow_definition import core_contract_profile
    k = state["execution"].get("project_knowledge")
    from workflow_definition import S_CONTRACT_PROFILE
    pristine_s = k == fragment(None, profile=S_CONTRACT_PROFILE)
    if k is not None and k != fragment(None) and not pristine_s:
        profile=core_contract_profile(k)
        snapshot = verify_default_policy(root, state)
        retry_policy=k.get("retry_policy")
        retry_ref=k.get("retry_policy_ref")
        identity = k.get("worktree_identity")
        initial = fragment(k["policy"],profile=profile,retry_policy=retry_policy,retry_ref=retry_ref,worktree_identity=identity)
        if "infrastructure_authority" in k:
            initial["infrastructure_authority"] = k["infrastructure_authority"]
        if k != initial:
            reject("Bootstrap cannot replace initialized execution evidence")
        raw = canonical_bytes(snapshot)
        pointer = k["policy"]
        outcome = "already_initialized"
    else:
        # No registry inspection for disabled mode; no disk writes.
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        snapshot = status["policy_snapshot"]
        raw = canonical_bytes(snapshot)
        pointer = {"ref": ref_policy, "sha256": digest_bytes(raw)}
        existing = read_optional_bytes(root, ref_policy)
        if existing is not None and existing != raw:
            reject("Existing policy differs; reserve a new workflow or review setup")
        outcome = "ready"
        rollout = s_rollout(root)
        profile = initial_profile(k, rollout)
        retry_policy=None
        retry_ref=None
        if profile == S_CONTRACT_PROFILE:
            from knowledge_retry_policy import pin_from_config
            retry_policy=pin_from_config(root,workflow,state["workflow_name"],pointer,profile=profile)
            retry_raw=canonical_bytes(retry_policy)
            retry_ref={"ref":retry_policy_ref(workflow),"sha256":digest_bytes(retry_raw)}
            existing_retry=read_optional_bytes(root,retry_ref["ref"])
            if existing_retry is not None and existing_retry!=retry_raw:
                reject("Existing retry policy differs; review partial bootstrap")
        elif read_optional_bytes(root,retry_policy_ref(workflow)) is not None:
            reject("Retained retry policy prevents fallback enrollment")
    from advisor_reconciliation_runtime import bootstrap_enrollment
    advisor_publications = bootstrap_enrollment(root, state)
    # Native journal is never created or accepted by the core bootstrap.
    if read_optional_bytes(root, f"{RUNTIME}/{workflow}-evidence/knowledge-native.json") is not None:
        reject("Unexpected native journal")
    knowledge = fragment(pointer,profile=profile,retry_policy=retry_policy,retry_ref=retry_ref,worktree_identity=identity)
    if profile == S_CONTRACT_PROFILE:
        # An external verifier may provision a public key only before initial
        # enrollment. Never select a replacement from a later failure report.
        from knowledge_owner_recovery import authority, verify_signature
        key_ref = f"{RUNTIME}/{workflow}-evidence/core-infrastructure-authority.json"
        if outcome == "ready":
            key_raw = read_optional_bytes(root, key_ref)
            if key_raw is not None:
                knowledge["infrastructure_authority"] = {"ref": key_ref, "sha256": digest_bytes(key_raw)}
        elif k.get("infrastructure_authority"):
            knowledge["infrastructure_authority"] = k["infrastructure_authority"]
        if knowledge.get("infrastructure_authority"):
            verify_signature(authority(root, workflow, knowledge)["public_key"], None)
    return {"outcome": outcome, "policy_snapshot": snapshot, "policy_bytes": raw.decode("utf-8"),
            "project_knowledge": knowledge,
            "advisor_publications": advisor_publications, "transition_authorized": False}, rollout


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


@observe_state_commit
def publish(root, ref, expected_state_sha256):
    """Explicit orchestrator helper, not called by read-only bootstrap CLI.

    Requires a pre-existing ignored runtime directory and a single writer.
    Caller must verify ignore status under the project Git contract before use.
    A retained lock after process death is a manual setup blocker.
    """
    return _publish(root, ref, expected_state_sha256, checked=False)


def _publish(root, ref, expected_state_sha256, *, checked):
    from knowledge_operations import require_publication
    require_publication(root, ref, expected_state_sha256, "bootstrap-publish", {})
    from check_knowledge_targets import ignored_runtime_ref
    from workflow_definition import S_CONTRACT_PROFILE
    raw_state = read_expected_state(root, ref, expected_state_sha256)
    state = strict_json(raw_state, ref, "knowledge_bootstrap_invalid")
    workflow = verify_initial(root, ref, state)
    if checked:
        ignored_runtime_ref(root, workflow, ref)
    runtime_path = optional_regular_path(root, ref)
    parent = runtime_path.parent
    if (parent / f"{workflow}-bootstrap.lock").exists():
        reject("Retained bootstrap lock; review before retry")
    with state_lock(runtime_path, expected_state_sha256,operation="bootstrap-publish"):
        read_expected_state(root, ref, expected_state_sha256)
        proposal, rollout = _propose(root, workflow, state)
        knowledge = proposal["project_knowledge"]
        if checked:
            ignored_runtime_ref(root, workflow, policy_ref(workflow))
            if knowledge.get("contract_profile") == S_CONTRACT_PROFILE:
                ignored_runtime_ref(root, workflow, retry_policy_ref(workflow))
        if proposal["outcome"] == "already_initialized":
            return proposal
        # Bind admission and CAS to the same control bytes, never reselect a lane.
        if s_rollout(root) != rollout:
            reject("Local S rollout changed before bootstrap publication")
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
        retry_ref = knowledge.get("retry_policy_ref")
        if retry_ref is not None:
            raw_retry = canonical_bytes(knowledge["retry_policy"])
            retry_target=root/retry_ref["ref"]
            if read_optional_bytes(root,retry_ref["ref"]) is None:
                retry_temp=_temporary(retry_target.parent,raw_retry)
                try:
                    try:
                        os.link(retry_temp,retry_target)
                    except FileExistsError:
                        pass
                    _sync_dir(retry_target.parent)
                finally:
                    retry_temp.unlink(missing_ok=True)
            evidence_bytes(root,retry_ref["ref"],retry_ref["sha256"])
        # Advisor opt-in has its own immutable identity; it never changes the
        # core profile or enrolls an initialized workflow.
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
        link_result(root, state, proposal)
        temp = _temporary(parent, canonical_bytes(state))
        try:
            read_expected_state(root, ref, expected_state_sha256)
            if s_rollout(root) != rollout:
                reject("Local S rollout changed before bootstrap commit")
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
    from check_knowledge_targets import ignored_runtime_ref
    proposal = _publish(root, ref, expected_state_sha256, checked=True)
    persisted = strict_json(evidence_bytes(root, ref), ref, "knowledge_bootstrap_invalid")
    verify_default_policy(root, persisted)
    ignored_runtime_ref(root, persisted["workflow_id"], policy_ref(persisted["workflow_id"]))
    proposal.update(state_sha256=digest_bytes(evidence_bytes(root, ref)),
                    transition_authorized=False)
    return proposal
