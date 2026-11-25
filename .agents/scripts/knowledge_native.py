"""Read-only verification of the OMP knowledge boundary journal.

The OMP hook owns capture and native lifecycle correlation. This is a local
trust boundary, not a sandbox, provider attestation, or approval source.
"""
from __future__ import annotations

from check_knowledge_targets import CheckError, evidence_json, evidence_bytes, strict_json, canonical_digest
import re

NATIVE = "knowledge-native/v1"
DEFAULT_ADOPTION = "workflow-definition:6/default-knowledge-v2"


def refuse(message):
    raise CheckError("native_knowledge_invalid", message)


def native_enrollment(state):
    """Classify enrollment without creating a journal or enabling advisor policy."""
    execution = state.get("execution", {})
    k = execution.get("project_knowledge") or {}
    version = state.get("workflow_definition_version")
    if version != 6:
        if "native_adoption_ref" in k:
            refuse("Separate native adoption identity requires definition 6")
        return "legacy-native" if "native_guard" in k else "manual"
    if "native_guard" not in k and "native_adoption_ref" not in k:
        return "manual"
    if (state.get("workflow_name") not in {"wf_feature_development", "wf_bug_resolving", "wf_quick_update"}
            or k.get("mode") != "knowledge-v2" or k.get("adoption_ref") != DEFAULT_ADOPTION):
        refuse("Native adoption requires default v6 delivery enrollment")
    workflow = state.get("workflow_id")
    if not isinstance(workflow, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", workflow):
        refuse("Invalid native workflow identity")
    if k.get("native_guard") != f".agents/orchestration/runtime/{workflow}-evidence/knowledge-native.json":
        refuse("Native adoption requires canonical journal reference")
    native = k.get("native_adoption_ref")
    advisor = execution.get("advisor_reconciliation") or {}
    approval = state.get("approval") or {}
    independent = advisor.get("approval_ref")
    refs = (native, independent)
    if (not all(isinstance(ref, str) and ref.strip() == ref and ref
                and ref != DEFAULT_ADOPTION and ref != "candidate-only" for ref in refs)
            or native == independent or advisor.get("mode") != "checkpoint"
            or native != approval.get("knowledge_native_approval_ref")
            or independent != approval.get("advisor_checkpoint_approval_ref")
            or advisor.get("ledger_ref") != f".agents/orchestration/runtime/{workflow}-evidence/advisor-concerns.json"):
        refuse("Independent recorded native and advisor checkpoint approvals required")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim") or k.get("boundary_history") or k.get("results") or k.get("review") or k.get("completion"):
        refuse("Staged native enrollment cannot take over existing core evidence")
    return "staged-native"


def journal(root, state):
    enrollment = native_enrollment(state)
    if enrollment == "staged-native":
        refuse("Native v6 execution remains staged pending activation prerequisites")
    k = state.get("execution", {}).get("project_knowledge") or {}
    workflow = state["workflow_id"]
    ref = f".agents/orchestration/runtime/{workflow}-evidence/knowledge-native.json"
    if "native_guard" not in k:
        # A retained journal is evidence that this workflow was native-enrolled.
        from check_knowledge_targets import read_optional_bytes
        if read_optional_bytes(root, ref) is not None:
            refuse("Native enrollment was removed")
        return None
    if k["native_guard"] != ref:
        refuse("Invalid native journal reference")
    raw = evidence_bytes(root, ref)
    data = strict_json(raw, ref, "native_knowledge_invalid")
    if (not isinstance(data, dict) or set(data) != {"contract", "workflow_id", "entries"}
            or data["contract"] != NATIVE or data["workflow_id"] != workflow
            or not isinstance(data["entries"], list)):
        refuse("Invalid native journal")
    seen = set()
    native_ids = set()
    for item in data["entries"]:
        if (not isinstance(item, dict) or set(item) != {"dispatch_id", "native_id", "role", "phase",
                "intent_digest", "state", "baseline", "readiness", "status", "prompt_sha256"}
                or not isinstance(item["dispatch_id"], str) or not item["dispatch_id"]
                or item["dispatch_id"] in seen or not isinstance(item["native_id"], str)
                or not re.fullmatch(r"native_[0-9a-f]{32}", item["native_id"])
                or item["native_id"] in native_ids
                or item["phase"] not in ("result", "review")
                or item["status"] not in ("expected", "started", "completed", "failed", "aborted")
                or not isinstance(item["intent_digest"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["intent_digest"])
                or not isinstance(item["prompt_sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["prompt_sha256"])):
            refuse("Malformed or duplicate native boundary")
        roles = {"PREPARE_CODEBASE": "implementer", "IMPLEMENTATION": "implementer",
                 "REMEDIATION": "implementer", "PRE_IMPLEMENT_TESTING": "tester", "TESTING": "tester",
                 "CODE_REVIEW": "code_reviewer"}
        if roles.get(item["state"]) != item["role"] or (item["phase"] == "review") != (item["role"] == "code_reviewer"):
            refuse("Native boundary role/state mismatch")
        if item["phase"] == "result" and item["readiness"] is not None:
            refuse("Unexpected review readiness on mutation")
        if item["phase"] == "review" and item["baseline"] is not None:
            refuse("Unexpected baseline on reviewer")
        pointer = item["baseline"] if item["phase"] == "result" else item["readiness"]
        if (not isinstance(pointer, dict) or set(pointer) != {"ref", "sha256"}
                or not isinstance(pointer["ref"], str)
                or not pointer["ref"].startswith(ref.removesuffix("knowledge-native.json") + "native-")
                or not isinstance(pointer["sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", pointer["sha256"])):
            refuse("Invalid boundary evidence pointer")
        seen.add(item["dispatch_id"])
        native_ids.add(item["native_id"])
    return data["entries"]


def verify_history(root, state, entries, accepted):
    if entries is None:
        return
    mutations = {e["dispatch_id"]: e for e in entries if e["phase"] == "result"}
    for dispatch, value in accepted.items():
        entry = mutations.get(dispatch)
        if (not entry or entry["status"] not in ("completed", "failed", "aborted")
                or entry["intent_digest"] != value.get("intent_digest")
                or value.get("native_boundary_digest") != canonical_digest(entry)
                or value.get("native_id") != entry["native_id"]):
            refuse("Accepted result lacks matching terminal native boundary")
        evidence_bytes(root, entry["baseline"]["ref"], entry["baseline"]["sha256"])
    k = state["execution"]["project_knowledge"]
    if k["review"] is not None:
        reviewers = [e for e in entries if e["phase"] == "review"]
        last = reviewers[-1] if reviewers else None
        if (not last or last["status"] != "completed" or last["readiness"] != k["review"]["evidence"]
                or last["intent_digest"] != k["intent"]["sha256"]):
            refuse("Accepted review lacks matching native reviewer readiness and completion")
    if state.get("current_state") == "COMPLETED":
        if not k["review"]:
            refuse("Native completion requires accepted review")
        if set(mutations) != set(accepted) or any(e["status"] in ("expected", "started") for e in entries):
            refuse("Completion has unresolved native dispatches")


def boundary_for(root, state, entries, phase, dispatch_id=None):
    if entries is None:
        return None
    k = state["execution"]["project_knowledge"]
    accepted = {item["dispatch_id"] for item in k["results"]}
    open_mutations = [e for e in entries if e["phase"] == "result" and e["dispatch_id"] not in accepted]
    active = [e for e in entries if e["status"] in ("expected", "started")]
    if phase == "result":
        if (len(open_mutations) != 1 or active or open_mutations[0]["dispatch_id"] != dispatch_id
                or open_mutations[0]["intent_digest"] != k["intent"]["sha256"]
                or open_mutations[0]["state"] != state["current_state"]):
            refuse("Result must reconcile the outstanding terminal native dispatch in its original state")
        entry = open_mutations[0]
        evidence_bytes(root, entry["baseline"]["ref"], entry["baseline"]["sha256"])
        return entry
    if open_mutations or active:
        refuse("Reconcile outstanding native dispatch before routing another checkpoint")
    return None
