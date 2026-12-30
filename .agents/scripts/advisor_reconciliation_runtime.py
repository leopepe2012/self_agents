"""Small structural adapter for runtime validation; JS collector remains semantic authority.

Batch B deliberately cannot certify real OMP session lineage or advisor settlement.
`checkpoint` is the only advisor mode; an unenrolled workflow has no ledger. Retired
`observe`/`enforce` records fail closed with no reader.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
import subprocess
import json
from check_knowledge_targets import CheckError, canonical_digest, digest_bytes, evidence_bytes, strict_json


PROFILE = "advisor-completion/v1"
DELIVERY = {"wf_feature_development", "wf_bug_resolving", "wf_quick_update"}


def enrollment_ref(workflow):
    return f".agents/orchestration/runtime/{workflow}-evidence/advisor-completion-policy.json"


def enrollment_errors(root, state, *, allow_pristine=False):
    from check_knowledge_targets import evidence_bytes, strict_json, read_optional_bytes, digest_bytes
    workflow = state.get("workflow_id")
    block = state.get("execution", {}).get("advisor_reconciliation") or {}
    profile = block.get("completion_profile")
    if allow_pristine and block and block.get("mode") != "checkpoint":
        return ["Only checkpoint mode is supported for new advisor enrollment"]
    ref = enrollment_ref(workflow)
    try:
        retained = read_optional_bytes(root, ref)
        if profile is None:
            if retained is not None or any(k in block for k in ("completion_policy", "completion_decision", "debt")):
                return ["advisor completion enrollment cannot be removed or mixed"]
            return []
        if (profile != PROFILE or state.get("workflow_definition_version") != 6
                or state.get("workflow_name") not in DELIVERY or block.get("mode") != "checkpoint"):
            return ["unsupported or mixed advisor completion identity"]
        if block.get("ledger_ref") != f".agents/orchestration/runtime/{workflow}-evidence/advisor-concerns.json":
            return ["advisor completion requires canonical ledger"]
        allowed = {"mode", "ledger_ref", "approval_ref", "completion_profile", "completion_policy",
                   "completion_decision", "debt"}
        if set(block) - allowed:
            return ["unknown advisor completion fields"]
        if state.get("current_state") != "COMPLETED" and any(
                k in block for k in ("completion_decision", "debt")):
            return ["advisor terminal disposition is completion-only"]
        pin = block.get("completion_policy")
        if pin is None:
            knowledge = state.get("execution", {}).get("project_knowledge") or {}
            if (allow_pristine and not state.get("history") and not knowledge.get("policy")
                    and state.get("previous_state") is None):
                return []
            return ["advisor completion requires immutable fresh bootstrap pin"]
        if not isinstance(pin, dict) or set(pin) != {"ref", "sha256"} or pin["ref"] != ref:
            return ["invalid advisor completion policy pointer"]
        policy = strict_json(evidence_bytes(root, ref, pin["sha256"]), ref, "advisor_policy_invalid")
        source = policy.get("initial_state")
        initial_raw = evidence_bytes(root, source["ref"], source["sha256"])
        initial = strict_json(initial_raw, source["ref"], "advisor_policy_invalid")
        original = initial.get("execution", {}).get("advisor_reconciliation", {})
        if (set(policy) != {"contract", "workflow_id", "workflow_name", "workflow_definition_version", "mode", "ledger_ref", "completion_profile", "initial_state"}
                or policy["contract"] != "advisor-completion-policy/v1"
                or any(policy[k] != state.get(k) for k in ("workflow_id", "workflow_name", "workflow_definition_version"))
                or any(policy[k] != block.get(k) for k in ("mode", "ledger_ref", "completion_profile"))
                or source["ref"] != ref.replace("policy.json", "initial-state.json")
                or initial.get("history") != [] or initial.get("previous_state") is not None
                or any(initial.get(k) != state.get(k) for k in ("workflow_id", "workflow_name", "workflow_definition_version"))
                or initial.get("current_state") != {"wf_feature_development": "REQUIREMENT_ANALYSIS",
                    "wf_bug_resolving": "BUG_ANALYSIS", "wf_quick_update": "QUICK_ANALYSIS"}[state["workflow_name"]]
                or initial.get("status") != "running" or initial.get("active_agent") != "req_analyzer"
                or initial.get("metadata", {}).get("raw_context", {}).get("agent_outputs") != []
                or initial.get("execution", {}).get("project_knowledge", {}).get("policy")
                or original.get("completion_profile") != PROFILE or "completion_policy" in original
                or any(original.get(k) != block.get(k) for k in ("mode", "ledger_ref"))
                or digest_bytes(initial_raw) != source["sha256"]):
            return ["advisor policy differs from pristine creation identity"]
        return []
    except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return ["advisor enrollment evidence unavailable: " + type(exc).__name__]


def bootstrap_enrollment(root, state):
    from knowledge_bootstrap import canonical_bytes
    from check_knowledge_targets import digest_bytes, read_optional_bytes
    block = state["execution"].get("advisor_reconciliation") or {}
    issues = enrollment_errors(root, state, allow_pristine=True)
    if issues:
        raise ValueError("; ".join(issues))
    if not block or block.get("completion_policy"):
        return {"files": []}
    workflow = state["workflow_id"]
    ledger_ref = f".agents/orchestration/runtime/{workflow}-evidence/advisor-concerns.json"
    if block.get("ledger_ref") != ledger_ref:
        raise ValueError("checkpoint requires an explicit canonical ledger_ref")
    ref = enrollment_ref(workflow)
    source_ref = ref.replace("policy.json", "initial-state.json")
    initial_raw = canonical_bytes(state)
    ledger = {"contract": "advisor-reconciliation/v1", "workflow_id": workflow, "mode": "checkpoint",
              "inventory": {"attestation": "unverified", "sessions_root": None, "expected_dispatch_ids": [], "sessions": []},
              "scan": {"watermarks": {}, "issues": []}, "concerns": [],
              "checkpoint": {"status": "pending", "review_ref": None, "review_digest": None}}
    files = [{"ref": ledger_ref, "bytes": canonical_bytes(ledger).decode()}]
    result = {"files": files}
    # Basic checkpoint opt-in needs the ledger, not the optional completion policy.
    if block.get("completion_profile") == PROFILE:
        policy = {"contract": "advisor-completion-policy/v1",
                  **{k: state[k] for k in ("workflow_id", "workflow_name", "workflow_definition_version")},
                  **{k: block[k] for k in ("mode", "ledger_ref", "completion_profile")},
                  "initial_state": {"ref": source_ref, "sha256": digest_bytes(initial_raw)}}
        policy_raw = canonical_bytes(policy)
        files.extend([{"ref": source_ref, "bytes": initial_raw.decode()},
                      {"ref": ref, "bytes": policy_raw.decode()}])
        result["policy"] = {"ref": ref, "sha256": digest_bytes(policy_raw)}
    for item in files:
        old = read_optional_bytes(root, item["ref"])
        if old is not None and old != item["bytes"].encode():
            raise ValueError("divergent advisor bootstrap publication")
    return result


def advisor_reconciliation_errors(root: Path, state: dict[str, Any], *, allow_pristine=False) -> list[str]:
    execution = state.get('execution')
    checkpoint = execution.get('advisor_reconciliation') if isinstance(execution, dict) else None
    if checkpoint is None:
        return enrollment_errors(root, state, allow_pristine=allow_pristine)
    if not isinstance(checkpoint, dict):
        return ['execution.advisor_reconciliation must be an object']
    if checkpoint.get('mode') != 'checkpoint':
        # Retired observe/enforce records have no reader at any stage.
        return ['execution.advisor_reconciliation.mode must be checkpoint (observe and enforce are retired)']
    workflow_id = state.get('workflow_id')
    if not isinstance(workflow_id, str) or not workflow_id.isascii() or not workflow_id or \
       any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in workflow_id) or len(workflow_id) > 80:
        return ['workflow_id must be a safe ledger identity']
    expected = f'.agents/orchestration/runtime/{workflow_id}-evidence/advisor-concerns.json'
    ledger_ref = checkpoint.get('ledger_ref')
    if ledger_ref is not None and ledger_ref != expected:
        return ['execution.advisor_reconciliation.ledger_ref must equal the canonical workflow evidence path']
    enrollment = enrollment_errors(root, state, allow_pristine=allow_pristine)
    if enrollment:
        return enrollment
    if ledger_ref != expected:
        return ['checkpoint requires an explicit canonical ledger_ref']
    if state.get('status') != 'completed' and state.get('current_state') != 'COMPLETED':
        return []  # Nonterminal records may opt in without creating a false-green.
    if checkpoint.get("completion_profile") == PROFILE:
        return []  # Judged once under the publication lock, before the terminal CAS.
    # Run the shared JS engine only for an opted-in terminal candidate.
    # No shell, Windows child window hidden; no duplicate JSONL parser in Python.
    script = root / '.agents' / 'scripts' / 'advisor-reconcile.mjs'
    if not script.is_file():
        return ['shared enforcement CLI unavailable']
    try:
        result = subprocess.run(
            ['node', str(script), 'check', '--root', str(root), '--workflow-id', workflow_id],
            cwd=root, shell=False, capture_output=True, text=True, timeout=20,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f'shared enforcement check unavailable: {type(exc).__name__}']
    if result.returncode != 0:
        try:
            report = json.loads(result.stdout)
            reasons = (report.get('problems') or []) + (report.get('outstanding') or [])
            return ['terminal reconciliation denied: ' + ', '.join(map(str, reasons[:8]))]
        except (ValueError, AttributeError, TypeError):
            return [f'terminal reconciliation check failed with exit {result.returncode}']
    try:
        report = json.loads(result.stdout)
    except ValueError:
        return ['terminal reconciliation produced invalid verdict']
    if report.get('status') != 'pass' or report.get('workflow_id') != workflow_id:
        return ['terminal reconciliation did not return a verified pass']
    return []


from contextlib import contextmanager


@contextmanager
def completion_fence(root, state, request, *, update=False):
    """Lock order is runtime then ledger; a stale writer lock is not removed."""
    import os
    from check_knowledge_targets import optional_regular_path
    block = state.get("execution", {}).get("advisor_reconciliation") or {}
    if update or block.get("completion_profile") != PROFILE or request.get("target") != "COMPLETED":
        yield
        return
    lock = optional_regular_path(root, block["ledger_ref"] + ".lock")
    if lock is None:
        lock = root / (block["ledger_ref"] + ".lock")
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.write(fd, b"advisor-completion/v1\n")
        os.fsync(fd)
        yield
    finally:
        os.close(fd)
        lock.unlink()


def assessment(root, state):
    """Shared JS semantics. Tool unavailability is not an empty assessment."""
    workflow = state["workflow_id"]
    result = subprocess.run(
        ["node", str(root / ".agents/scripts/advisor-reconcile.mjs"),
         "completion-assessment", "--root", str(root), "--workflow-id", workflow],
        cwd=root, shell=False, capture_output=True, text=True, encoding="utf-8", timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    value = json.loads(result.stdout)
    if (result.returncode or value.get("contract") != "advisor-completion-assessment/v1"
            or value.get("workflow_id") != workflow or not isinstance(value.get("items"), list)):
        raise ValueError("shared completion assessment unavailable")
    return value


def _pointer(root, workflow, value):
    from knowledge_core import pointer
    return pointer(root, workflow, value)


def _report(raw):
    """JSON reports or an explicit fenced machine-readable projection in Markdown."""
    import re
    try:
        value = json.loads(raw)
    except ValueError:
        text = raw.decode("utf-8")
        blocks = re.findall(r"```json\s*\n([\s\S]*?)\n```", text)
        values = []
        for block in blocks:
            try:
                candidate = json.loads(block)
                if candidate.get("contract") == "advisor-completion-report/v1":
                    values.append(candidate)
            except (ValueError, AttributeError):
                pass
        if len(values) != 1:
            raise ValueError("final report requires one advisor-completion-report/v1 projection")
        value = values[0]
    if value.get("contract") != "advisor-completion-report/v1":
        value = value.get("advisor_completion")
    if not isinstance(value, dict) or value.get("contract") != "advisor-completion-report/v1":
        raise ValueError("final report advisor projection missing")
    return value


def check_independent_proof(root, workflow, proofs, forbidden):
    """Proof must be intact immutable evidence distinct from any decision or approval."""
    from knowledge_core import pointer
    for proof in proofs:
        if proof in forbidden:
            raise ValueError("independent evidence cannot be a completion decision or approval")
        pointer(root, workflow, proof, json=False)


def assessment_identity(value):
    # Prompt/session presentation is not approval identity. The complete item
    # projection and raw evidence frontier still have to match.
    return {k: value.get(k) for k in ("contract", "workflow_id", "completion_profile", "profile_pin",
            "boundary", "raw_verdict", "observations", "items", "ledger_sha256")}


def validate_disposition(root, state, report, decision_pointer, *, history_digest):
    workflow = state["workflow_id"]
    block = state["execution"]["advisor_reconciliation"]
    items = report["items"]
    keys = [i["key"] for i in items]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate advisor item")
    if not items:
        if decision_pointer is not None:
            raise ValueError("clean completion must not invent a debt decision")
        return []
    if decision_pointer is None:
        raise CheckError("advisor_completion_decision_required", json.dumps(report, ensure_ascii=True))
    decision = _pointer(root, workflow, decision_pointer)
    if (decision.get("contract") != "advisor-completion-decision/v1"
            or decision.get("workflow_id") != workflow
            or decision.get("profile_pin") != block["completion_policy"]
            or decision.get("source_history_digest") != history_digest
            or assessment_identity(_pointer(root, workflow, decision.get("assessment"))) != assessment_identity(report)
            or set(decision) != {"contract", "workflow_id", "profile_pin", "source_history_digest", "assessment", "items"}):
        raise ValueError("completion decision differs from current assessment/frontier")
    entries = decision.get("items")
    if not isinstance(entries, list) or len(entries) != len(items):
        raise ValueError("each remaining item needs an individual decision")
    by_key = {e["key"]: e for e in entries}
    if len(by_key) != len(entries) or set(by_key) != set(keys):
        raise ValueError("duplicate, missing or extra advisor decisions")
    debt = []
    for item in items:
        entry = by_key[item["key"]]
        if (not item.get("eligible") or entry.get("action") != "defer"
                or entry.get("evidence_digest") != item["evidence_digest"]
                or entry.get("obligation_type") != item.get("obligation_type")
                or entry.get("independent_evidence_refs") != item.get("independent_evidence_refs")):
            raise ValueError("unproven, ineligible or changed advisor item cannot be deferred")
        fields = ("obligation", "impact", "owner", "revisit_condition", "approval_verbatim")
        if any(not isinstance(entry.get(k), str) or not entry[k].strip() for k in fields):
            raise ValueError("defer requires all five nonempty debt fields")
        approval_pointer = entry.get("approval_ref")
        if approval_pointer in (decision_pointer, decision.get("assessment")):
            raise ValueError("decision/assessment cannot approve itself")
        approval = _pointer(root, workflow, approval_pointer)
        expected = {"contract": "advisor-item-approval/v1", "workflow_id": workflow,
                    "profile_pin": block["completion_policy"], "key": item["key"],
                    "evidence_digest": item["evidence_digest"], "action": "defer",
                    "source": "user", "user_message": entry["approval_verbatim"],
                    **{k: entry[k] for k in fields if k != "approval_verbatim"}}
        if approval != expected:
            raise ValueError("approval must record the exact user's individual item choice and terms")
        check_independent_proof(root, workflow, entry["independent_evidence_refs"],
                                (decision_pointer, approval_pointer, decision.get("assessment")))
        debt.append({"key": item["key"], "id": item["id"], "evidence_digest": item["evidence_digest"],
                     "obligation_type": entry["obligation_type"], "approval_ref": approval_pointer,
                     "independent_evidence_refs": entry["independent_evidence_refs"],
                     **{k: entry[k] for k in fields}})
    return debt


def prepare_completion(root, state, decision):
    """Called under runtime then ledger locks; no conversation wait or raw-pass override.

    Returns the state projection and the in-memory observation `verify_live_completion` rechecks.
    """
    workflow = state["workflow_id"]
    current = assessment(root, state)
    if current.get("profile_pin") != state["execution"]["advisor_reconciliation"]["completion_policy"]:
        raise ValueError("assessment enrollment differs")
    source_history = canonical_digest(state["history"])
    selected = decision.get("advisor_decision")
    debt = validate_disposition(root, state, current, selected, history_digest=source_history)
    report_ref = state.get("artifacts", {}).get("final_report")
    if not isinstance(report_ref, str):
        raise ValueError("advisor completion requires artifacts.final_report")
    raw_report = evidence_bytes(root, report_ref)
    projected = _report(raw_report)
    if (projected.get("workflow_id") != workflow or projected.get("debt") != debt
            or projected.get("raw_verdict") != current["raw_verdict"]
            or projected.get("open_obligations") != [i["id"] for i in current["items"]]):
        raise ValueError("final report must show exact raw verdict, all open obligations and identical debt")
    return {"completion_decision": selected, "debt": debt}, {
        "assessment": current, "source_history_digest": source_history,
        "report": {"ref": report_ref, "sha256": digest_bytes(raw_report)}}


def verify_live_completion(root, state, projection, observed):
    if assessment(root, state) != observed["assessment"]:
        raise ValueError("advisor evidence changed before terminal CAS")
    report = observed["report"]
    if digest_bytes(evidence_bytes(root, report["ref"])) != report["sha256"]:
        raise ValueError("final report changed before terminal CAS")
    validate_disposition(root, state, observed["assessment"], projection["completion_decision"],
                         history_digest=observed["source_history_digest"])
