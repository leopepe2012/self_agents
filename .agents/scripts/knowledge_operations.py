"""Workflow-addressed operations. A reservation is never permission to replay a launch.

The adapter authenticates the caller and user decisions. The private pipe gives
channel integrity, not launcher authentication: an independently launched
server has its own parent identity and capability. State CAS links immutable
receipts; unlinked files cannot establish a successful operation. Native callbacks
are correlated separately and never act as main submissions.
"""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time

from check_knowledge_targets import (CheckError, canonical_digest, digest_bytes, evidence_bytes,
    evidence_membership_pass, git, ignored_runtime_ref, optional_regular_path, require_git_root, strict_json)
from knowledge_bootstrap import canonical_bytes, _temporary, _sync_dir
import knowledge_core as core
from knowledge_lifecycle import inspect_lifecycle, lifecycle_ref
import knowledge_process as process
from knowledge_plan_controls import PLAN_SLOTS, publication_slot
from knowledge_provenance import store
from knowledge_request_validation import PUBLISH_OPERATIONS, validate_request
import knowledge_snapshot as snapshot
from runtime_state_publication import (lock_path, publication_guard, replace_locked, state_lock,
                                       StateConflictError)
from workflow_definition import TERMINAL, lifecycle_kind, phase_kind, s_profile

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
SHA = re.compile(r"[a-f0-9]{64}")
ACTIONS = frozenset(PUBLISH_OPERATIONS) | {"bootstrap-publish", "ordinary-publish", "transition-publish", "reconcile-snapshot"}
_REQUEST = ContextVar("workflow_operation", default=None)
_DISPATCH = ContextVar("authenticated_host_dispatch", default=None)
_SCAFFOLD = object()


class OperationError(CheckError):
    def __init__(self, code, message, operation_id=None, expected_revision=None, actual_revision=None, details=None):
        super().__init__(code, message)
        self.operation_id = operation_id
        self.expected_revision = expected_revision
        self.actual_revision = actual_revision
        self.details = details or {}

    def record(self):
        return {"code": self.code, "message": str(self), "operation_id": self.operation_id,
                "expected_revision": self.expected_revision, "actual_revision": self.actual_revision,
                "details": self.details}


def _workflow(operation_id):
    parts = operation_id.split(":") if isinstance(operation_id, str) else []
    if len(parts) != 2 or not all(ID.fullmatch(part) for part in parts):
        raise OperationError("invalid_request", "Use workflow_id:unique_component", operation_id)
    return parts[0]


def _main(root, host, operation_id=None):
    if host.actor() != {"kind": "main"}:
        raise OperationError("not_authorized", "Submit from the main host, not a child", operation_id)
    if not isinstance(root, Path) or root.resolve(strict=True) != root:
        raise OperationError("invalid_request", "Use the canonical target checkout", operation_id)
    require_git_root(root)


@contextmanager
def _scaffold_authority(root):
    """Cooperative test-only fixture setup, not a security boundary.

    The first publisher supplies the workflow, revision, action and payload
    for one synthetic main request. Use real dispatch for admission, attempt
    handling and receipts that submit writes after the publisher returns.
    """
    if _DISPATCH.get() is not None or _REQUEST.get() is not None:
        raise OperationError("not_authorized", "Cannot nest fixture or host authority")
    root = Path(root).resolve(strict=True)
    host = _BridgeHost(None, {"kind": "main"}, root)
    token = _DISPATCH.set((_SCAFFOLD, host))
    request_token = _REQUEST.set(None)
    try:
        yield
    finally:
        _REQUEST.reset(request_token)
        _DISPATCH.reset(token)


def _authority(root):
    active = _DISPATCH.get()
    if active is None or active[1].root != root or active[1].actor() != {"kind": "main"}:
        raise OperationError("not_authorized", "Use the authenticated host dispatcher")
    return active


def require_dispatch(root, method, host=None):
    active = _authority(root)
    if active[0] is _SCAFFOLD or active[0] != method or (host is not None and active[1] is not host):
        raise OperationError("not_authorized", "Use the authenticated host dispatcher")


def _publisher_authority(root):
    """Only low-level fixture publishers may substitute for a dispatched submit."""
    method, _ = _authority(root)
    if method is _SCAFFOLD:
        return True
    if method != "submit":
        raise OperationError("not_authorized", "Use the authenticated host dispatcher")
    return False


def require_publication(root, ref, expected, action, payload):
    scaffold = _publisher_authority(root)
    request = _REQUEST.get()
    if scaffold and request is None:
        # These legacy fixture publishers do not produce the dispatcher's
        # attempt records. Linking their results would break operation replay.
        if action in ("claim", "correction-claim", "interrupted"):
            return
        workflow = ref.removeprefix(core.PREFIX).removesuffix(".json")
        if not ID.fullmatch(workflow) or ref != core.PREFIX + workflow + ".json":
            raise OperationError("invalid_request", "Use the canonical workflow state reference")
        request = {"workflow_id": workflow, "expected_revision": expected,
                   "operation_id": f"{workflow}:scaffold-{secrets.token_hex(16)}",
                   "action": action, "payload": payload}
        _REQUEST.set(request)
    if (request is None or ref != core.PREFIX + request["workflow_id"] + ".json"
            or request["expected_revision"] != expected or request["action"] != action
            or request["payload"] != payload):
        raise OperationError("not_authorized", "Publication must match the admitted operation and revision")
    return request


def _load(root, workflow):
    if not isinstance(workflow, str) or not ID.fullmatch(workflow):
        raise OperationError("invalid_request", "Supply a safe workflow ID")
    ref = core.PREFIX + workflow + ".json"
    ignored_runtime_ref(root, workflow, ref)
    raw = evidence_bytes(root, ref)
    state = strict_json(raw, ref, "invalid_request")
    if state.get("workflow_id") != workflow or lifecycle_kind(state, bootstrap=True) != "core":
        raise OperationError("not_authorized", "Select the exact default v6 workflow")
    return ref, state, digest_bytes(raw)


def authorization(root, workflow, action):
    """Bind pre-dispatch evidence to the input revision, never a future child."""
    request = _REQUEST.get()
    if request is not None:
        if request["workflow_id"] != workflow or request["action"] != action:
            raise CheckError("invalid_request", "Wrong operation for this workflow frontier")
        return {"operation_id": request["operation_id"], "revision": request["expected_revision"]}
    revision = digest_bytes(evidence_bytes(root, core.PREFIX + workflow + ".json"))
    return {"operation_id": f"{workflow}:{action}-{revision}", "revision": revision}


def verify_authorization(workflow, value):
    if (not isinstance(value, dict) or set(value) != {"operation_id", "revision"}
            or _workflow(value["operation_id"]) != workflow or not isinstance(value["revision"], str)
            or not SHA.fullmatch(value["revision"])):
        raise CheckError("invalid_request", "Missing exact operation and revision provenance")


def approved_artifacts(state, plan=None):
    """Approval covers the declared planning package, never production scope."""
    declared = state["artifacts"]
    slots = {key: declared[key] for key in PLAN_SLOTS if declared.get(key) is not None}
    names = list(slots.values())
    if any(not isinstance(name, str) for name in names) or len(set(names)) != len(names):
        raise OperationError("invalid_plan_artifacts", "Planning artifacts must name distinct paths")
    try:
        wrong_slot = any(publication_slot(name) != slot for slot, name in slots.items())
    except CheckError as exc:
        raise OperationError("invalid_plan_artifacts", str(exc)) from exc
    if wrong_slot:
        raise OperationError("invalid_plan_artifacts", "A planning artifact occupies the wrong slot")
    paths = set(names)
    manifest = state["approval"].get("approved_plan_artifacts")
    if "approved_plan_artifacts" not in state["approval"] and paths == {declared.get("implementation_plan")} and plan:
        manifest = [{"path": plan["plan_ref"], "sha256": plan["plan_digest"]}]
    pins = snapshot._plan_manifest(manifest) if manifest else {}
    if not paths or set(pins) != paths or not declared.get("implementation_plan"):
        raise OperationError("invalid_plan_artifacts", "Approve every declared planning artifact and no other path",
                             details={"missing_paths": sorted(paths - pins.keys()), "extra_paths": sorted(pins.keys() - paths)})
    if plan and (declared["implementation_plan"] != plan["plan_ref"]
                 or pins[plan["plan_ref"]] != plan["plan_digest"]):
        raise OperationError("plan_artifact_changed", "Implementation plan differs from the approved plan check")
    if plan and "planning_slots" in plan and plan["planning_slots"] != {
            slot: {"path": name, "sha256": pins[name]} for slot, name in slots.items()}:
        raise OperationError("plan_artifact_changed", "Planning package differs from the reviewed slot identities")
    return manifest


def publish_approval(root, state, expected, result, *, plan=None):
    """Reserve the Git effect on the preimage, never on an uncommitted approval."""
    workflow = state["workflow_id"]
    request = _REQUEST.get()
    if request is None:
        require_dispatch(root, "submit")
        raise OperationError("not_authorized", "Plan publication requires an admitted approval")
    require_publication(root, core.PREFIX + workflow + ".json", expected,
                        "bind" if plan is not None else "ordinary-publish", request["payload"])
    if plan is None:
        approval = state["approval"]
        if (approval.get("status") not in ("approved", "granted") or not approval.get("knowledge_approval_ref")):
            return expected
        if state["current_state"] == "REMEDIATION_APPROVAL":
            if approval.get("remediation_status") not in ("approved", "granted"):
                return expected
            plan = core.pointer(root, workflow, approval["remediation_plan_check"])
        elif state["current_state"] == "PLAN_REVIEW" and state["history"]:
            decision = core.pointer(root, workflow, state["history"][-1]["ordinary_decision"])
            if decision.get("plan_check"):
                plan = core.pointer(root, workflow, decision["plan_check"])
        if (not plan and "approved_plan_artifacts" not in approval
                and not any(state["artifacts"].get(key) for key in ("spec", "tasks", "verification_plan"))):
            # Single-plan flows pin the checked digest at bind.
            return expected
    if (not plan or plan.get("workflow_id") != workflow or plan.get("findings") != []
            or not plan.get("planning_slots") or plan.get("outcome") not in core.PASS):
        raise OperationError("invalid_plan_artifacts", "Present the exact checked planning package before publication")
    manifest = approved_artifacts(state, plan)
    target = git(root, "symbolic-ref", "-q", "HEAD").stdout.decode().strip()
    base = git(root, "rev-parse", "HEAD").stdout.decode().strip()

    def reserve(intent):
        nonlocal expected
        ref, before, revision = _load(root, workflow)
        if revision != expected:
            raise OperationError("stale_revision", "Reload the original plan approval")
        proposal = store(root, workflow, "plan-proposal", {"state": state, "result": result})
        _commit(root, root / ref, before, expected,
                {"effect": "plan-publication", "plan_publication": intent, "proposal": proposal}, status="pending")
        expected = digest_bytes(canonical_bytes(before))
        state["operation_head"] = before["operation_head"]

    result["plan_publication"] = snapshot.publish_plan(
        root, target, base, manifest, operation_id=request["operation_id"], reserve=reserve)
    return expected


def _recover_plan(root, ref, state, revision, pending):
    """Resume only the reserved proposal; lock cleanup may have changed the receipt head."""
    require_dispatch(root, "submit")
    require_publication(root, ref, revision, pending["request"]["action"], pending["request"]["payload"])
    workflow = state["workflow_id"]
    intent = pending["result"]["plan_publication"]
    before = core.pointer(root, workflow, pending["postimage"])
    if (intent["operation_id"] != pending["request"]["operation_id"]
            or before.get("operation_head") != pending["previous"]
            or {**before, "operation_head": state["operation_head"]} != state):
        raise OperationError("plan_publication_pending", "Restore the exact pending approval frontier")
    proposal = core.pointer(root, workflow, pending["result"]["proposal"])
    updated = proposal["state"]
    result = proposal["result"]
    action = pending["request"]["action"]
    payload = pending["request"]["payload"]
    phase_kind(state, "ordinary-publish" if action == "ordinary-publish" else "activation-publish", root=root)
    with state_lock(root / ref, revision, operation=action):
        from knowledge_native import journal
        journal(root, state)
        if action == "ordinary-publish":
            if core.pointer(root, workflow, payload["candidate"]) != updated:
                raise OperationError("plan_publication_pending", "The original approval candidate changed")
        elif action == "bind":
            for field in ("plan_check", "baseline", "intent"):
                core.pointer(root, workflow, payload[field])
        else:
            raise OperationError("plan_publication_pending", "Unexpected plan publication operation")
        updated["operation_head"] = state["operation_head"]
        result["plan_publication"] = snapshot.recover_plan(root, intent)
        _commit(root, root / ref, updated, revision, result)
    return result


def _request_digest(request):
    """Fingerprint public intent only; the immutable receipt also pins adapter evidence."""
    if request["action"] == "interrupted" and isinstance(request["payload"], dict):
        request = {**request, "payload": {k: v for k, v in request["payload"].items() if k != "consent"}}
    return canonical_digest(request)


def link_result(root, state, result, *, status="committed", error=None):
    """Called inside the publisher's existing lock immediately before serialization.

    Saving the postimage without its new head avoids a circular SHA. Reattaching
    that exact pointer reproduces the committed revision after later writes.
    """
    scaffold = _publisher_authority(root)
    request = _REQUEST.get()
    if request is None:
        if scaffold:
            return
        raise OperationError("not_authorized", "Publication requires an admitted operation")
    workflow = state["workflow_id"]
    if request["workflow_id"] != workflow:
        raise CheckError("invalid_request", "Publication crossed workflows")
    reservation = None
    if state.get("operation_head"):
        previous = core.pointer(root, workflow, state["operation_head"])
        if previous["status"] == "pending" and previous["request"] == request:
            reservation = state["operation_head"]
            if previous["previous"] is None:
                state.pop("operation_head")
            else:
                state["operation_head"] = previous["previous"]
    postimage = store(root, workflow, "operation-state", state)
    record = {"contract": "knowledge-operation/v1", "request": request,
              "request_sha256": _request_digest(request), "postimage": postimage,
              "status": status, "result": result, "error": error,
              "previous": state.get("operation_head")}
    if reservation:
        record["reservation"] = reservation
    state["operation_head"] = store(root, workflow, "operation", record)


def _records(root, state, *, historical=False):
    workflow = state["workflow_id"]
    head = state.get("operation_head")
    seen = set()
    while head is not None:
        record = core.pointer(root, workflow, head, historical=historical)
        request = record["request"]
        oid = request["operation_id"]
        if (record.get("contract") != "knowledge-operation/v1" or request["workflow_id"] != workflow
                or _workflow(oid) != workflow or oid in seen or request["action"] not in ACTIONS
                or _request_digest(request) != record["request_sha256"]
                or record["status"] not in ("committed", "pending", "refused")):
            raise OperationError("invalid_request", "Inspect damaged operation lineage", oid)
        if record.get("reservation"):
            pending = core.pointer(root, workflow, record["reservation"], historical=historical)
            if pending["request"] != request or pending["status"] != "pending" or pending["previous"] != record["previous"]:
                raise OperationError("invalid_request", "Operation reservation differs", oid)
        seen.add(oid)
        yield head, record
        head = record["previous"]


def _pending_integration(root, state, *, historical=False):
    """A lock receipt, refusal or drift report never settles an earlier Git effect."""
    for _, record in _records(root, state, historical=historical):
        if record["status"] == "pending":
            return record
        if record["status"] == "refused" or record["request"]["action"] == "recover-lock":
            continue
        if (record["request"]["action"] == "reconcile-snapshot"
                and record["result"].get("disposition") not in ("integrated", "already_integrated")):
            continue
        # No other business operation can commit across a pending integration.
        break
    return None


def _lookup(root, state, oid, request=None):
    found = None
    for head, record in _records(root, state):
        if record["request"]["operation_id"] == oid:
            found = head, record
    if not found:
        return None
    head, record = found
    original = record["request"]
    if request is not None and _request_digest(request) != record["request_sha256"]:
        raise OperationError("operation_conflict", "Use a new ID for changed content", oid)
    workflow = state["workflow_id"]
    postimage = core.pointer(root, workflow, record["postimage"])
    if postimage.get("operation_head") != record["previous"] or postimage.get("workflow_id") != workflow:
        raise OperationError("invalid_request", "Operation postimage differs from its predecessor", oid)
    if record["error"]:
        raise OperationError(**record["error"])
    if original["action"] in ("claim", "correction-claim"):
        aid = record["result"]["attempt_id"]
        retained = postimage["execution"]["project_knowledge"].get("attempts", {}).get(aid)
        initial = core.pointer(root, workflow, retained)
        if (initial.get("operation_id") != oid or initial.get("attempt_id") != aid
                or initial.get("status") != "open" or initial.get("workspace") != record["result"]["workspace"]
                or any(initial.get(key) != original["payload"][key] for key in ("boundary", "claim"))):
            raise OperationError("invalid_attempt", "Claim result differs from its recorded attempt", oid)
    revision = digest_bytes(canonical_bytes({**postimage, "operation_head": head}))
    result = record["result"]
    action = original["action"]
    if record["status"] == "committed" and action not in ("claim", "interrupted", "reconcile-snapshot"):
        result["state_sha256"] = revision
        if action != "bootstrap-publish":
            result.setdefault("publication_status", "committed")
        result.setdefault("transition_authorized", False)
    return {"workflow_id": workflow, "operation_id": oid, "action": action,
            "status": record["status"], "revision": revision, "result": result}


def matches_lock_recovery(root, state, raw, source, diagnostic):
    """Allow only the exact pre-CAS state or its single matching cleanup receipt."""
    if digest_bytes(raw) == source:
        return True
    head, record = next(_records(root, state), (None, None))
    if not record or record["status"] != "committed" or record["error"] is not None or "reservation" in record:
        return False
    request = record["request"]
    if (request["action"] != "recover-lock" or request["expected_revision"] != source
            or request["payload"] != {"diagnostic": diagnostic}
            or record["result"] != {"outcome": "publication_lock_recovered", "diagnostic": diagnostic,
                                    "transition_authorized": False}
            or record["postimage"]["sha256"] != source):
        return False
    # recover-lock changes no business fields: the pinned postimage before
    # attaching its receipt must still be the original lock preimage.
    before = core.pointer(root, state["workflow_id"], record["postimage"])
    if before.get("operation_head") != record["previous"]:
        return False
    before["operation_head"] = head
    return before == state and canonical_bytes(before) == raw


def same_frontier(root, workflow, source, current):
    """Walk only receipts which provably left the entire business preimage intact."""
    if source == current:
        return True
    _, state, revision = _load(root, workflow)
    if revision != current:
        return False
    for head, record in _records(root, state):
        if (record["status"] != "refused" and record["request"]["action"] not in
                ("record-indexed-hold", "record-finalization-hold", "recover-lock", "request-stop")):
            return False
        before = core.pointer(root, workflow, record["postimage"])
        if (before.get("operation_head") != record["previous"] or
                {**before, "operation_head": head} != state):
            return False
        if record["request"]["expected_revision"] == source:
            return True
        state = before
    return False


def operation(root, operation_id, *, host):
    # Direct read-only lookup remains available outside a request.
    if _DISPATCH.get() is not None:
        require_dispatch(root, "operation", host)
    _main(root, host, operation_id)
    workflow = _workflow(operation_id)
    with evidence_membership_pass():
        _, state, _ = _load(root, workflow)
        result = _lookup(root, state, operation_id)
    if result is None:
        raise OperationError("operation_not_found", "Inspect workflow history before resubmitting", operation_id)
    return result


def _probe(host, identity):
    # Liveness and ancestry must see exactly the same process enumeration.
    observed = []
    def rows():
        if not observed:
            observed.append(host.rows())
        return observed[0]
    live = process.liveness(identity, rows=rows)
    scan = process.scan_descendants(identity, rows=rows) if live["status"] == "exited" else None
    return {"liveness": live, "scan": scan, "observed_at": datetime.now(timezone.utc).isoformat()}


def _attempts(root, workflow, k, *, historical=False):
    for aid, ref in k.get("attempts", {}).items():
        attempt = core.pointer(root, workflow, ref, historical=historical)
        boundary = core.pointer(root, workflow, attempt["boundary"], historical=historical)
        claim = core.pointer(root, workflow, attempt["claim"], historical=historical)
        if (aid != attempt.get("attempt_id") or attempt.get("workflow_id") != workflow
                or boundary.get("workflow_id") != workflow or aid != boundary.get("attempt_id")
                or aid != core.attempt_identity(workflow, boundary["dispatch_id"])
                or any(attempt.get(key) != boundary.get(key) for key in ("role", "dispatch_id", "baseline"))
                or attempt["phase"] != boundary["state"] or _workflow(attempt["operation_id"]) != workflow
                or claim != {"contract": core.CLAIM, "workflow_id": workflow, "boundary": attempt["boundary"],
                             "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}):
            raise CheckError("invalid_attempt", "Inspect changed boundary, attempt or claim evidence")
        chain = inspect_lifecycle(root, workflow, attempt["boundary"], boundary, attempt["claim"], historical=historical)
        parent = core.pointer(root, workflow, boundary["parent_boundary"], historical=historical) if boundary.get("parent_boundary") else boundary
        workspace = attempt.get("workspace_record")
        if ((boundary["contract"] == core.MUTATION) != bool(workspace)
                or (workspace and (workspace["attempt_id"] != aid or workspace["path"] != attempt["workspace"]))
                or (attempt["status"] == "integrated" and workspace and (
                    attempt.get("snapshot", {}).get("attempt_id") != aid
                    or attempt["snapshot"]["oid"] != attempt["disposition"]["oid"]
                    or attempt["snapshot"]["base_oid"] != workspace["base_oid"]))):
            raise CheckError("invalid_attempt", "Workspace or integration differs from its claimed baseline")
        if (attempt["slot_id"] != parent["slot_id"] or attempt["approval_ref"] != parent["approval_snapshot"]["knowledge_approval_ref"]
                or (parent is not boundary and boundary["parent_attempt_id"] != parent["attempt_id"])
                or attempt["allowed_paths"] != boundary.get("allowed_paths", [])
                or attempt["status"] not in ("open", "interrupted", "integrated", "rejected")
                or (attempt.get("native_lifecycle") and attempt["native_lifecycle"] != chain)):
            raise CheckError("invalid_attempt", "Attempt differs from its approved parent or terminal")
        if attempt["status"] == "interrupted" and chain.get("terminal"):
            raise CheckError("invalid_attempt", "A late event cannot replace the interrupted lifecycle")
        for event in attempt["late_events"]:
            value = core.pointer(root, workflow, event, historical=historical)
            if value.get("attempt_id") != aid or value.get("claim") != attempt["claim"]:
                raise CheckError("invalid_attempt", "Foreign late callback")
        yield attempt, boundary, chain


def _view(root, workflow, attempt, chain, host):
    started = core.pointer(root, workflow, chain["started"]) if chain.get("started") else {}
    result = {**attempt, "child_id": started.get("child_id"), "terminal": chain.get("terminal"),
              "outstanding": attempt["status"] == "open"}
    result.pop("workspace_record", None)
    result.pop("reservation_sha256", None)
    if result["outstanding"] and result["terminal"] and not attempt.get("native_lifecycle"):
        workspace = attempt["workspace_record"]
        if workspace:
            frozen, _ = snapshot.terminal_snapshot(root, workspace, chain["terminal"])
            result["snapshot"] = frozen
            result["settlement"] = "snapshot_retained" if frozen else "snapshot_unavailable"
            if not frozen:
                result["recovery"] = _terminal_recovery(attempt, chain)
        else:
            result["settlement"] = "no_delta"
            result["recovery"] = _terminal_recovery(attempt, chain)
    if result["outstanding"] and not result["terminal"] and not chain.get("veto"):
        result["probe"] = _probe(host, attempt["host"])
    return result


def inspect(root, workflow_id, *, host):
    _main(root, host)
    with evidence_membership_pass():
        ref, state, revision = _load(root, workflow_id)
        k = state["execution"].get("project_knowledge") or {}
        attempts = [_view(root, workflow_id, a, chain, host) for a, _, chain in _attempts(root, workflow_id, k)]
        outstanding = [a["attempt_id"] for a in attempts if a["outstanding"]]
        blockers = []
        if any(a["status"] == "interrupted" for a in attempts):
            blockers.extend("interruption_cleanup_pending:" + aid
                            for aid, _ in _pending_interruptions(root, state))
        actions = set(ACTIONS)
        if state["current_state"] in TERMINAL:
            actions.clear()
        elif not k.get("policy"):
            actions = {"bootstrap-publish"}
        else:
            actions.discard("bootstrap-publish")
            if not (k.get("outstanding_boundary") or k.get("expected_review")):
                actions -= {"claim", "commit", "review-commit", "finalize-return", "no-start"}
            else:
                actions -= {"arm", "review-arm", "transition-publish", "complete", "bind"}
            if k.get("dispatch_claim"):
                actions.discard("claim")
            if not outstanding:
                actions -= {"interrupted", "reconcile-snapshot"}
            for item in attempts:
                if not item["outstanding"]:
                    continue
                blockers.append("outstanding_attempt:" + item["attempt_id"])
                actions &= {"request-stop", "no-start", "recover-parent", "recover-writer",
                            "reconcile-snapshot" if item["terminal"] else "interrupted"}
        from knowledge_recovery import stop_fence_status
        if stop_fence_status(root, workflow_id):
            blockers.append("stop_fence")
            actions &= {"recover-parent", "recover-writer", "request-stop", "no-start", "interrupted",
                        "reconcile-snapshot", "transition-publish", "record-indexed-hold", "record-finalization-hold"}
        active = k.get("outstanding_boundary") or k.get("expected_review")
        if active:
            from knowledge_indexed_hold import load_hold
            from knowledge_finalization import read_prepared
            if load_hold(root, workflow_id, active):
                blockers.append("indexed_hold")
                actions &= {"request-stop", "finalize-return", "record-finalization-hold", "record-indexed-hold"}
            if read_prepared(root, workflow_id, active):
                blockers.append("prepared_finalization")
                actions &= {"request-stop", "finalize-return", "record-finalization-hold"}
        for marker in ("core-parent-live.json", "core-delegated-writer-live.json"):
            if optional_regular_path(root, core.PREFIX + workflow_id + "-evidence/" + marker) is not None:
                blockers.append(marker)
        pending = _pending_integration(root, state)
        if pending:
            blockers.append("pending:" + pending["request"]["operation_id"])
            actions = {pending["request"]["action"]}
        if lock_path(root / ref).exists():
            blockers.append("publication_lock")
            actions = {"recover-lock"}
        return {"workflow_id": workflow_id, "revision": revision, "phase": state["current_state"],
                **({"pending_request": pending["request"]} if pending else {}),
                "attempts": attempts, "outstanding_attempt_ids": outstanding,
                "blockers": blockers, "allowed_actions": sorted(actions)}


def _save_attempt(root, k, attempt):
    k.setdefault("attempts", {})[attempt["attempt_id"]] = store(root, attempt["workflow_id"], "attempt", attempt)


def _resources(root, workflow, boundary):
    requested = {p.casefold() for p in boundary.get("allowed_paths", [])}
    if not requested:
        return
    for path in (root / core.PREFIX).glob("*.json"):
        if path.name.startswith(".") or path.stem == workflow:
            continue
        raw = evidence_bytes(root, path.relative_to(root).as_posix())
        other = strict_json(raw, path.name, "resource_unknown")
        if other.get("workflow_id") != path.stem:
            raise CheckError("resource_unknown", "Inspect ambiguous workflow state before dispatch")
        k = other.get("execution", {}).get("project_knowledge") or {}
        for attempt, armed, _ in _attempts(root, path.stem, k):
            if attempt["status"] == "open" and requested.intersection(p.casefold() for p in armed.get("allowed_paths", [])):
                raise CheckError("slot_busy", "Reconcile the conflicting workflow attempt first")
        if k.get("dispatch_claim") and not k.get("attempts"):
            raise CheckError("resource_unknown", "Inspect the unresolved foreign claim")


def _claim(root, state, request, host):
    require_dispatch(root, "submit", host)
    workflow = state["workflow_id"]
    payload = request["payload"]
    k = state["execution"]["project_knowledge"]
    correction = request["action"] == "correction-claim"
    if k.get("correction_claim" if correction else "dispatch_claim"):
        raise CheckError("slot_busy", "Reconcile the occupied dispatch slot first")
    if correction:
        from knowledge_return_correction import claim
    else:
        claim = core.claim_dispatch
    proposal = claim(root, state, payload)
    boundary = core.pointer(root, workflow, payload["boundary"])
    parent = core.pointer(root, workflow, boundary["parent_boundary"]) if correction else boundary
    aid = boundary["attempt_id"]
    if aid in k.get("attempts", {}):
        raise CheckError("slot_busy", "Use a fresh approved dispatch identity")
    identity = process.host_identity(host.host_pid(), rows=host.rows)
    core.worktree.require_parent_idle(root, workflow)
    if isinstance(host, _BridgeHost) and identity != host.identity:
        raise CheckError("process_unknown", "The original host instance changed before claim")
    _resources(root, workflow, boundary)
    workspace = None
    if boundary["contract"] == core.MUTATION:
        _writer_scope(state, boundary)
        target = git(root, "symbolic-ref", "-q", "HEAD").stdout.decode().strip()
        base = git(root, "rev-parse", "HEAD").stdout.decode().strip()
        plan = core.pointer(root, workflow, k["plan_check"])
        workspace = snapshot.provision(root, aid, target, base, allowed_paths=boundary["allowed_paths"],
                                       approved_plan_artifacts=approved_artifacts(state, plan))["workspace"]
    attempt = {"workflow_id": workflow, "attempt_id": aid, "dispatch_id": boundary["dispatch_id"],
               "slot_id": parent["slot_id"], "operation_id": request["operation_id"], **payload,
               "role": boundary["role"], "phase": boundary["state"], "approval_ref": parent.get("approval_ref") or
               state["approval"]["knowledge_approval_ref"], "host": identity, "workspace_record": workspace,
               "workspace": workspace["path"] if workspace else None, "baseline": boundary.get("baseline"),
               "status": "open", "late_events": [], "probe": None}
    attempt["allowed_paths"] = boundary.get("allowed_paths", [])
    if isinstance(host, _BridgeHost):
        # Only the first bridge invocation sees the one-use launch secret.
        # It is not part of the operation result or a user-facing tool argument.
        host.reservation = secrets.token_hex(32)
        attempt["reservation_sha256"] = digest_bytes(host.reservation.encode())
    state["execution"]["project_knowledge"] = proposal["project_knowledge"]
    _save_attempt(root, proposal["project_knowledge"], attempt)
    return {"outcome": "claimed", **{key: attempt[key] for key in ("dispatch_id", "slot_id", "attempt_id", "workspace")}}


def _active(root, state, aid, *, interrupt=False):
    k, intent, workflow = core.context(root, state)
    code = "attempt_not_interruptible" if interrupt else "invalid_attempt"
    for attempt, boundary, chain in _attempts(root, workflow, k):
        if attempt["attempt_id"] != aid:
            continue
        parent_ref = k.get("outstanding_boundary") or k.get("expected_review")
        correction = bool(k.get("correction_boundary"))
        parent = core.pointer(root, workflow, parent_ref) if correction else boundary
        if (attempt["status"] != "open" or attempt["boundary"] != (k.get("correction_boundary") or parent_ref)
                or attempt["claim"] != k.get("correction_claim" if correction else "dispatch_claim")
                or attempt["phase"] != state["current_state"] or state["status"] != "running"
                or attempt["role"] != state["active_agent"] or attempt["approval_ref"] != intent["approval_ref"]
                or (correction and (boundary["parent_boundary"] != parent_ref or boundary["parent_claim"] != k.get("dispatch_claim")))
                or k.get("partial_recovery")):
            break
        core._live_authority(root, state, intent, boundary=parent, refusal="Recheck the original attempt approval")
        from knowledge_indexed_hold import load_hold
        from knowledge_finalization import require_unprepared
        require_unprepared(root, state, "interrupted" if interrupt else "reconcile-snapshot")
        if load_hold(root, workflow, parent_ref):
            raise CheckError(code, "Resolve the indexed hold before settling the attempt")
        return k, attempt, boundary, chain
    raise CheckError(code, "Inspect the exact open attempt and its approval")


def _decision(attempt, matches):
    return {"workflow_id": attempt["workflow_id"], "attempt_id": attempt["attempt_id"],
            "decision": "proceed", "matches": matches}


def verify_interruption(root, workflow, k, boundary, entry, *, historical):
    proof = core.pointer(root, workflow, entry["interruption"], historical=historical)
    attempt = core.pointer(root, workflow, k["attempts"][boundary["attempt_id"]], historical=historical)
    chain = inspect_lifecycle(root, workflow, entry["boundary"], boundary, entry["claim"], historical=historical)
    probe = proof["probe"]
    expected = "correction_failed" if boundary.get("parent_boundary") else "interrupted"
    if (entry["outcome"] != expected or chain["status"] not in ("unknown", "admitted", "started")
            or chain != entry["native_lifecycle"] or attempt["status"] != "interrupted"
            or any(proof[key] != attempt[key] for key in ("workflow_id", "attempt_id", "boundary", "claim", "host", "probe", "retired_markers"))
            or proof["boundary"] != entry["boundary"] or proof["claim"] != entry["claim"]
            or probe["liveness"]["status"] != "exited" or probe["scan"]["status"] not in ("matched", "not_detected")):
        raise CheckError("invalid_attempt", "Interrupted claim, lifecycle or host evidence differs")
    scan = probe["scan"]
    if bool(scan["matches"]) != (scan["status"] == "matched") or bool(scan["matches"]) != bool(proof["consent"]):
        raise CheckError("invalid_attempt", "Interrupted scan disposition differs")
    if proof["consent"] and core.pointer(root, workflow, proof["consent"], historical=historical) != _decision(attempt, scan["matches"]):
        raise CheckError("invalid_attempt", "Interrupted decision differs from observed processes")


def _close_without_delivery(root, state, attempt, boundary, chain, *, interruption=None, sealed=None):
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    fields = {"workflow_id": workflow, "boundary": attempt["boundary"], "dispatch_id": attempt["dispatch_id"],
              "outcome": "interrupted", "native_lifecycle": chain}
    if interruption:
        fields["interruption"] = interruption
    elif attempt.get("infrastructure_evidence"):
        fields["infrastructure_evidence"] = attempt["infrastructure_evidence"]
    diagnostic = store(root, workflow, "non-delivery", sealed or {"contract": "knowledge-core-interrupted/v1", **fields})
    resolution = {"contract": core.RESOLUTION, **fields, "claim": attempt["claim"], "diagnostic": diagnostic,
                  "receipt": None, "return": None, "acceptance": None}
    if s_profile(k):
        from knowledge_return_rejection import RESOLUTION_V2
        resolution.update(contract=RESOLUTION_V2, return_disposition="not_delivered")
        if sealed:
            resolution["delivery_revision"] = sealed["delivery_revision"]
    if fields.get("infrastructure_evidence"):
        from knowledge_infrastructure_evidence import verify
        verify(root, workflow, k, boundary, resolution, live=True, controls=core.controls_for_state(root, state))
    k.setdefault("boundary_history", []).append(store(root, workflow, "resolution", resolution))
    k["outstanding_boundary"] = k["expected_review"] = k["review"] = k["completion"] = None
    k.pop("dispatch_claim")
    records = core.closed(root, workflow, k)
    if s_profile(k):
        from knowledge_retry_policy import s_slot_capacity, verified_state_view, pinned_policy
        projection = verified_state_view(root, state, records=records)["correction"]
        return not s_slot_capacity(pinned_policy(root, k, workflow), {**boundary, "category": "task_retry"}, projection)["stops"]
    return boundary["attempt"] < 2


def _markers(root, state, attempt, boundary, chain):
    """Never retire a replacement or unrelated parent/delegated reservation."""
    workflow = state["workflow_id"]
    prefix = core.PREFIX + workflow + "-evidence/"
    markers = []
    for name in ("core-delegated-writer-live.json", "core-parent-live.json"):
        ref = prefix + name
        if optional_regular_path(root, ref) is None:
            continue
        ignored_runtime_ref(root, workflow, ref)
        if not chain.get("started"):
            raise CheckError("invalid_attempt", "Unattributable live marker; reconcile before retirement")
        raw = evidence_bytes(root, ref)
        marker = strict_json(raw, ref, "invalid_attempt")
        started = core.pointer(root, workflow, chain["started"])
        if name == "core-parent-live.json":
            admission = core.pointer(root, workflow, chain["admission"])
            expected = core.worktree._parent_record(state, attempt["attempt_id"], attempt["boundary"],
                                                     attempt["claim"], started, admission["tool_call_id"])
            if marker != expected:
                raise CheckError("invalid_attempt", "Retained parent differs from this invocation")
        elif (marker.get("contract") != "knowledge-core-delegated-writer/v1" or marker.get("workflow_id") != workflow
              or marker.get("claim") != attempt["claim"] or marker.get("parent_id") != started["child_id"]
              or boundary["role"] != "implementer" or not isinstance(marker.get("child_id"), str)
              or not marker["child_id"].startswith(started["child_id"] + ".")
              or not marker.get("parent_tool_call_id") or not isinstance(marker.get("allowed_paths"), list)
              or not set(marker["allowed_paths"]) <= set(boundary["allowed_paths"])):
            raise CheckError("invalid_attempt", "Retained delegate differs from this invocation")
        markers.append({"ref": ref, "sha256": digest_bytes(raw), "value": marker})
    return markers


def _release_markers(root, markers):
    """Under publication exclusion, remove only the bytes observed at retirement."""
    for marker in markers:
        ref = marker["ref"]
        path = optional_regular_path(root, ref)
        if path is None:
            continue
        raw = evidence_bytes(root, ref)
        if digest_bytes(raw) != marker["sha256"]:
            continue  # The reusable marker slot now belongs to another invocation.
        if strict_json(raw, ref, "invalid_attempt") != marker["value"]:
            raise CheckError("invalid_attempt", "Retirement marker content differs from its recorded digest")
        path.unlink()
        _sync_dir(path.parent)


def _finish_interruption(root, workflow, attempt, pin):
    require_dispatch(root, "submit")
    aid = attempt["attempt_id"]
    prefix = core.PREFIX + workflow + "-evidence/"
    slots = {prefix + name for name in ("core-delegated-writer-live.json", "core-parent-live.json")}
    markers = attempt["retired_markers"]
    if (attempt["status"] != "interrupted" or attempt["workflow_id"] != workflow
            or aid != core.attempt_identity(workflow, attempt["dispatch_id"])
            or any(m["ref"] not in slots or m["value"].get("claim") != attempt["claim"] for m in markers)):
        raise CheckError("invalid_attempt", "Cleanup must name the exact interrupted invocation")
    for marker in markers:
        writer = marker["value"]
        if writer.get("workspace_record"):
            snapshot.interrupt_worker(root, writer["workspace_record"])
    _release_markers(root, markers)
    if attempt["workspace_record"]:
        snapshot.retire(root, attempt["workspace_record"], "interrupted")
    # A late callback may repin the live attempt. Key completion to the
    # immutable interruption postimage, never to that mutable projection.
    store(root, workflow, "interruption-cleanup", {"attempt": pin}, identity=aid)


def _pending_interruptions(root, state, operation_id=None, *, historical=False):
    """Report missing cleanup receipts without touching markers or workspaces."""
    workflow = state["workflow_id"]
    for _, record in _records(root, state, historical=historical):
        request = record["request"]
        if (record["status"] != "committed" or request["action"] != "interrupted"
                or (operation_id is not None and request["operation_id"] != operation_id)):
            continue
        aid = record["result"]["attempt_id"]
        if not SHA.fullmatch(aid) or aid != request["payload"]["attempt_id"]:
            raise CheckError("invalid_attempt", "Interrupted operation differs from its original attempt")
        saved = core.pointer(root, workflow, record["postimage"], historical=historical)
        pin = saved["execution"]["project_knowledge"]["attempts"][aid]
        receipt = core.PREFIX + workflow + "-evidence/core-interruption-cleanup-" + aid + ".json"
        if optional_regular_path(root, receipt) is not None:
            if not historical:
                ignored_runtime_ref(root, workflow, receipt)
            evidence_bytes(root, receipt, digest_bytes(canonical_bytes({"attempt": pin})))
            continue
        yield aid, pin


def _resume_interruptions(root, ref, state, revision, *, operation_id=None):
    """Resume cleanup without another state CAS, charge, or fabricated terminal."""
    require_dispatch(root, "submit")
    workflow = state["workflow_id"]
    pending = list(_pending_interruptions(root, state, operation_id))
    if not pending:
        return []
    blockers = []
    try:
        with publication_guard(root / ref):
            if digest_bytes(evidence_bytes(root, ref)) != revision:
                raise StateConflictError("State changed before interruption cleanup")
            for aid, pin in pending:
                attempt = core.pointer(root, workflow, pin)
                if attempt["attempt_id"] != aid:
                    raise CheckError("invalid_attempt", "Interruption postimage belongs to another attempt")
                try:
                    _finish_interruption(root, workflow, attempt, pin)
                except OSError:
                    blockers.append("interruption_cleanup_pending:" + aid)
    except OSError:
        return ["interruption_cleanup_pending:" + aid for aid, _ in pending]
    return blockers


def _interrupt(root, state, payload, host):
    require_dispatch(root, "submit", host)
    k, attempt, boundary, chain = _active(root, state, payload["attempt_id"], interrupt=True)
    workflow = state["workflow_id"]
    from knowledge_result_lineage import matches
    from knowledge_delivery_revision import current_revision
    if (chain["status"] not in ("unknown", "admitted", "started") or matches(state, boundary["dispatch_id"])
            or (not boundary.get("parent_boundary") and current_revision(root, state, attempt["boundary"], boundary))):
        raise CheckError("attempt_not_interruptible", "Reconcile the observed terminal, veto or retained delivery")
    probe = _probe(host, attempt["host"])
    if probe["liveness"]["status"] == "alive":
        raise CheckError("host_alive", "The exact host is live; wait for its terminal or stop it explicitly")
    if probe["liveness"]["status"] != "exited" or probe["scan"]["status"] == "unknown":
        provider = attempt["host"]["domain"]["provider"]
        remedy = {
            "windows": "Restore Windows CIM process observation in the original domain",
            "linux": "Restore Linux /proc observation in the original boot and PID namespace",
            "darwin": "macOS cannot scan descendants; interruption remains blocked even after host exit",
        }
        raise CheckError("process_unknown", remedy[provider])
    consent = None
    if probe["scan"]["status"] == "matched":
        observed = probe["scan"]["matches"]
        consent = payload.get("consent")
        expected = _decision(attempt, observed)
        try:
            approved = consent and core.pointer(root, workflow, consent) == expected and host.decision(consent) == expected
        except (CheckError, OSError):
            approved = False
        if not approved:
            raise OperationError("descendants_detected", "Stop the listed processes or obtain explicit consent for this list",
                                 details={"matches": observed})
    markers = _markers(root, state, attempt, boundary, chain)
    attempt.update(status="interrupted", probe=probe, retired_markers=markers)
    _save_attempt(root, k, attempt)
    proof = {key: attempt[key] for key in ("workflow_id", "attempt_id", "boundary", "claim", "host", "probe")}
    proof.update(consent=consent, authorization=authorization(root, workflow, "interrupted"), retired_markers=markers)
    pin = store(root, workflow, "interruption", proof)
    if boundary.get("parent_boundary"):
        from knowledge_return_correction import interrupt_correction
        allowed = interrupt_correction(root, k, boundary, attempt, chain, pin)
    else:
        allowed = _close_without_delivery(root, state, attempt, boundary, chain, interruption=pin)
    from knowledge_recovery import stop_fence_status
    allowed = allowed and stop_fence_status(root, workflow) is None
    return {"outcome": "interrupted", "attempt_id": attempt["attempt_id"], "outstanding": False,
            "delivered": False, "workspace": attempt["workspace"], "probe": probe,
            "consent": consent, "replacement_allowed": allowed}


def _writer_scope(state, boundary):
    """Use current approved categories; an overlap cannot select its own writer."""
    role, paths = boundary["role"], boundary["allowed_paths"]
    approval = state["approval"]
    core._require_role_scope(approval, role, paths)
    kinds = {}
    for kind, keys in (("production", ("approved_scope", "approved_remediation_scope")),
                       ("test", ("approved_verification_scope", "approved_remediation_verification_scope"))):
        for key in keys:
            for path in approval.get(key, []):
                if path in kinds and kinds[path] != kind and path in paths:
                    raise CheckError("scope_exceeds_approval", "Resolve overlapping production and test approvals")
                kinds[path] = kind
    return {"role": role, "allowed_paths": paths, "path_kinds": {path: kinds[path] for path in paths}}


def _terminal_recovery(attempt, chain):
    # No Git OID exists. Bind explicit non-delivery to the retained terminal,
    # never to the current writer tree or a fabricated empty commit.
    workspace = attempt["workspace_record"]
    token = "terminal:" + chain["terminal"]["sha256"]
    return {"attempt_id": attempt["attempt_id"], "oid": token,
            "expected_old_oid": workspace["base_oid"] if workspace else token,
            "decision": "reject" if workspace else "integrate"}


def _reconcile(root, state, payload, reserve):
    require_dispatch(root, "submit")
    validate_request("reconcile-snapshot", payload)
    k, attempt, boundary, chain = _active(root, state, payload["attempt_id"])
    workspace = attempt["workspace_record"]
    if not chain.get("terminal"):
        raise CheckError("invalid_attempt", "Require an exact retained terminal")
    from knowledge_delivery_revision import current_revision
    sealed_revision = (not boundary.get("parent_boundary")
                       and current_revision(root, state, attempt["boundary"], boundary))
    if sealed_revision and payload["decision"] != "reject":
        raise OperationError("sealed_delivery_requires_rejection",
                             "Reject the sealed tester attempt with return_unavailable_reason")
    markers = []
    if not attempt.get("native_lifecycle"):
        markers = _markers(root, state, attempt, boundary, chain)
        if any(item["ref"].endswith("core-delegated-writer-live.json") for item in markers):
            raise CheckError("slot_busy", "Reconcile the retained delegated writer first")
    if not markers:
        core.worktree.require_parent_idle(root, state["workflow_id"])
    if not workspace:
        if payload != _terminal_recovery(attempt, chain):
            raise CheckError("invalid_request", "Select the exact retained no-delta terminal")
        result = {"disposition": "no_delta", "attempt_id": attempt["attempt_id"]}
        attempt.update(status="integrated", disposition=result, native_lifecycle=chain)
        _save_attempt(root, k, attempt)
        _release_markers(root, markers)
        return result
    scope = _writer_scope(state, boundary)
    role = scope["role"]
    frozen, infrastructure = snapshot.terminal_snapshot(root, workspace, chain["terminal"])
    if payload["expected_old_oid"] != workspace["base_oid"]:
        raise CheckError("invalid_request", "Select the exact claimed baseline")
    if attempt.get("snapshot") and attempt["snapshot"] != frozen:
        raise CheckError("invalid_attempt", "Recorded terminal snapshot differs from the attempt")
    if frozen:
        if frozen["oid"] != payload["oid"]:
            raise CheckError("invalid_request", "Select the retained terminal snapshot")
        if infrastructure:
            attempt["infrastructure_evidence"] = infrastructure
    elif {key: value for key, value in payload.items() if key != "return_unavailable_reason"} != _terminal_recovery(attempt, chain):
        raise CheckError("invalid_request", "No terminal snapshot survived; explicitly reject the retained terminal")
    if payload["decision"] == "reject":
        result = {"disposition": "rejected", "attempt_id": attempt["attempt_id"],
                  "oid": frozen["oid"] if frozen else None}
        if not frozen:
            result.update(reason="snapshot_unavailable", terminal=chain["terminal"], delivered=False)
        sealed = None
        if sealed_revision:
            # This is a terminal rejection, not a host-exit interruption. Reuse
            # the sealed-delivery checks for restoration, claim and report identity.
            from knowledge_recovery import interrupted
            if attempt.get("infrastructure_evidence"):
                raise CheckError("invalid_attempt", "A retained delivery cannot claim infrastructure absence")
            sealed = interrupted(root, state, {"return_unavailable_reason": payload.get("return_unavailable_reason")})["diagnostic"]
        elif "return_unavailable_reason" in payload:
            raise CheckError("invalid_request", "Return unavailability requires a retained delivery")
        if attempt.get("infrastructure_evidence") and git(
                root, "diff-tree", "--no-commit-id", "--name-only", "-r", frozen["base_oid"], frozen["oid"]).stdout:
            raise CheckError("invalid_attempt", "Changed writer bytes cannot prove infrastructure absence")
        attempt["status"] = "rejected"
    else:
        # Do not even restore a missing pin until the request selects the
        # original terminal, baseline and an admissible immutable delta.
        validation = snapshot.validate_scope(root, frozen, scope, role)
        if not validation["reasons"] and not attempt.get("native_lifecycle"):
            snapshot.terminal_snapshot(root, workspace, chain["terminal"], recover=True)
        result = snapshot.integrate(root, frozen, scope, role, payload["expected_old_oid"], on_event=reserve)
        if result["disposition"] not in ("integrated", "already_integrated"):
            return result
        attempt["status"] = "integrated"
    attempt.update(snapshot=frozen, disposition=result, native_lifecycle=chain)
    _save_attempt(root, k, attempt)
    if attempt["status"] == "rejected":
        _close_without_delivery(root, state, attempt, boundary, chain, sealed=sealed)
        if sealed:
            result.update(resolution=k["boundary_history"][-1], return_disposition="not_delivered",
                          delivery_revision=sealed["delivery_revision"])
    # Still under the publication lock. No refusal or drift path retires a marker.
    _release_markers(root, markers)
    return result


def audit_attempts(root, state, records, *, completion=False):
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    if completion or state["current_state"] == "COMPLETED":
        phases = [b.get("state") for b, e in records if e["outcome"] == "accepted" or
                  (s_profile(k) and core.s_deferred_gate(root, state, b, e, historical=not completion))]
        if ("PRE_IMPLEMENT_TESTING" not in phases or "TESTING" not in phases
                or phases.index("PRE_IMPLEMENT_TESTING") >= len(phases) - 1 - phases[::-1].index("TESTING")
                or phases[-1] != "CODE_REVIEW"):
            raise CheckError("core_boundary_invalid", "Completion requires PRE, final TESTING and review in order")
        from knowledge_recovery import require_unfenced
        require_unfenced(root, workflow)
        core.worktree.require_parent_idle(root, workflow)
        if (any(k.get(key) for key in ("correction_boundary", "correction_claim", "partial_recovery", "plan_control_window"))
                or optional_regular_path(root, core.PREFIX + workflow + "-bootstrap.lock") is not None):
            raise CheckError("core_boundary_invalid", "Reconcile outstanding publication controls")
    if _pending_integration(root, state, historical=not completion):
        raise CheckError("integration_pending", "Reconcile the exact pending snapshot before completion")
    operations = {record["request"]["operation_id"]: record
                  for _, record in _records(root, state, historical=not completion)}
    claimed = {record["result"]["attempt_id"] for record in operations.values()
               if record["request"]["action"] in ("claim", "correction-claim") and record["status"] == "committed"}
    if claimed != set(k.get("attempts", {})):
        raise CheckError("invalid_attempt", "Attempt inventory differs from committed claims")
    for attempt, boundary, chain in _attempts(root, workflow, k, historical=not completion):
        record = operations.get(attempt["operation_id"])
        if (not record or record["status"] != "committed" or record["result"].get("attempt_id") != attempt["attempt_id"]
                or attempt["status"] == "open" or (attempt["status"] != "interrupted" and not chain.get("terminal")
                                                   and not (chain.get("veto") and attempt["status"] == "rejected"))):
            raise CheckError("invalid_attempt", "Reconcile outstanding or unverified dispatch attempts")


@contextmanager
def _exclusive(target):
    # Wait only for the short OS guard, never steal a retained state lock.
    deadline = time.monotonic() + 60
    with ExitStack() as stack:
        while True:
            try:
                stack.enter_context(publication_guard(target))
                break
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise OperationError("slot_busy", "Publication is busy; inspect before retrying")
                time.sleep(0.02)
        yield


def _commit(root, target, state, expected, result, **fields):
    # A native callback updates its claimed attempt, not a submit receipt.
    if _REQUEST.get() is None:
        require_dispatch(root, "native-event")
    else:
        link_result(root, state, result, **fields)
    staged = _temporary(target.parent, canonical_bytes(state))
    try:
        replace_locked(staged, target, expected)
        _sync_dir(target.parent)
    finally:
        staged.unlink(missing_ok=True)


def _publish(root, ref, state, request, host):
    require_dispatch(root, "submit", host)
    action, payload, revision = request["action"], request["payload"], request["expected_revision"]
    require_publication(root, ref, revision, action, payload)
    workflow = state["workflow_id"]
    phase = action if action.endswith("-publish") else "core-recover-lock" if action == "recover-lock" else "activation-publish"
    phase_kind(state, phase, root=root)
    from knowledge_native import journal
    journal(root, state)
    if state["current_state"] in TERMINAL and action != "recover-lock":
        raise CheckError("not_authorized", "Terminal workflows allow only exact lock recovery")
    from knowledge_recovery import require_unfenced
    if action not in ("recover-lock", "request-stop", "recover-parent", "recover-writer", "no-start",
                      "interrupted", "record-indexed-hold", "record-finalization-hold") and not (
            action == "reconcile-snapshot" and payload["decision"] == "reject") and not (
            action == "transition-publish" and payload["target"] in ("CANCELLED", "BLOCKED")):
        require_unfenced(root, workflow)
    if action in ("claim", "correction-claim"):
        from knowledge_finalization import require_unprepared
        from knowledge_indexed_hold import load_hold
        require_unprepared(root, state, action)
        if load_hold(root, workflow, payload["boundary"]):
            raise CheckError("slot_busy", "Reconcile the original indexed return before dispatch")
    if action == "bootstrap-publish":
        from knowledge_bootstrap import publish_checked
        return publish_checked(root, ref, revision)
    if action in ("claim", "correction-claim", "interrupted", "reconcile-snapshot"):
        target = root / ref
        with state_lock(target, revision, operation=action, boundary=payload.get("boundary")):
            if action in ("claim", "correction-claim"):
                with _exclusive(target.parent / ".workflow-resources"):
                    result = _claim(root, state, request, host)
                    _commit(root, target, state, revision, result)
            else:
                def reserve(name, aid):
                    nonlocal revision
                    if name == "before_ref_cas":
                        # Link the recovery handle before Git can advance its ref.
                        _commit(root, target, state, revision, {"attempt_id": aid, "effect": action}, status="pending")
                        revision = digest_bytes(canonical_bytes(state))
                result = _interrupt(root, state, payload, host) if action == "interrupted" else _reconcile(root, state, payload, reserve)
                _commit(root, target, state, revision, result)
                k = state["execution"]["project_knowledge"]
                attempt = core.pointer(root, workflow, k["attempts"][payload["attempt_id"]])
                if attempt["status"] == "interrupted":
                    _finish_interruption(root, workflow, attempt, k["attempts"][attempt["attempt_id"]])
                elif attempt["status"] != "open" and attempt["workspace_record"]:
                    snapshot.retire(root, attempt["workspace_record"], attempt["status"])
        return result
    k = state["execution"].get("project_knowledge") or {}
    for attempt, _, chain in _attempts(root, workflow, k):
        if attempt["status"] != "open":
            continue
        if action in ("recover-lock", "request-stop", "recover-parent", "recover-writer", "record-indexed-hold", "record-finalization-hold"):
            continue
        if action in ("no-start", "correction-commit") and chain.get("veto"):
            continue
        if attempt["workspace"] or not chain.get("terminal"):
            raise CheckError("slot_busy", "Reconcile the existing attempt before another mutation")
    if action in ("ordinary-publish", "transition-publish"):
        from knowledge_transition import publish as transition
        return transition(root, ref, revision, payload, update=action == "ordinary-publish")
    from knowledge_activation import publish_update
    return publish_update(root, ref, revision, action, payload)


def submit(root, workflow_id, expected_revision, operation_id, action, payload, *, host, on_event=None):
    require_dispatch(root, "submit", host)
    _main(root, host, operation_id)
    if _workflow(operation_id) != workflow_id:
        raise OperationError("operation_conflict", "Operation belongs to another workflow", operation_id)
    request = {"workflow_id": workflow_id, "expected_revision": expected_revision, "operation_id": operation_id,
               "action": action, "payload": payload}
    if on_event:
        on_event("before_guard", operation_id)
    # Serialize replay and admission, leaving state_lock to each existing publisher.
    with _exclusive(root / core.PREFIX / (".operations-" + workflow_id + ".json")), evidence_membership_pass():
        ref, state, actual = _load(root, workflow_id)
        prior = _lookup(root, state, operation_id, request)
        if prior:
            if prior["action"] == "interrupted" and prior["status"] == "committed":
                _resume_interruptions(root, ref, state, actual, operation_id=operation_id)
            return prior
        if not isinstance(action, str) or action not in ACTIONS or not isinstance(expected_revision, str) or not SHA.fullmatch(expected_revision):
            raise OperationError("invalid_request", "Select a supported action and revision", operation_id)
        if expected_revision != actual:
            raise OperationError("stale_revision", "Reload workflow before submitting", operation_id, expected_revision, actual)
        try:
            validate_request(action, payload)
        except CheckError as exc:
            raise OperationError("invalid_request", str(exc), operation_id, expected_revision, actual) from exc
        pending = _pending_integration(root, state)
        plan_recovery = pending and pending["result"].get("effect") == "plan-publication" and action != "recover-lock"
        if pending and action != "recover-lock" and (
                action != pending["request"]["action"] or payload != pending["request"]["payload"]):
            raise OperationError("plan_publication_pending" if plan_recovery else "integration_pending",
                                 "Reconcile the exact pending Git publication first", operation_id,
                                 expected_revision, actual)
        if action in ("arm", "review-arm", "claim", "correction-arm", "correction-claim"):
            blockers = _resume_interruptions(root, ref, state, actual)
            if blockers:
                raise OperationError("slot_busy", "Inspect and finish the interrupted workspace retirement",
                                     operation_id, expected_revision, actual, {"blockers": blockers})
        token = _REQUEST.set(request)
        try:
            try:
                if plan_recovery:
                    from knowledge_recovery import require_unfenced
                    require_unfenced(root, workflow_id)
                    result = _recover_plan(root, ref, state, actual, pending)
                else:
                    result = _publish(root, ref, state, request, host)
            except StateConflictError as exc:
                _, current, _ = _load(root, workflow_id)
                recorded = _lookup(root, current, operation_id, request)
                if recorded:
                    return recorded
                raise OperationError("stale_revision", "Reload workflow before submitting", operation_id,
                                     expected_revision, exc.observed_state_sha256) from exc
            except (CheckError, ValueError, OSError) as exc:
                _, current, observed = _load(root, workflow_id)
                committed = _lookup(root, current, operation_id, request)
                if committed:
                    return committed
                code = getattr(exc, "code", "invalid_request")
                if code in ("slot_attempts_exhausted", "core_retry_budget_exhausted"):
                    code = "retry_exhausted"
                error = OperationError(code, str(exc), operation_id, expected_revision, observed, getattr(exc, "details", None))
                if plan_recovery:
                    raise OperationError("plan_publication_pending", str(exc), operation_id, expected_revision, observed) from exc
                if code == "sealed_delivery_requires_rejection":
                    # This route is inadmissible, not a publication attempt.
                    # Preserve the sealed revision for the exact rejection.
                    raise error from exc
                if observed == actual and not lock_path(root / ref).exists() and (current["execution"].get("project_knowledge") or {}).get("policy"):
                    with state_lock(root / ref, actual, operation=action):
                        if code == "integration_pending":
                            _commit(root, root / ref, current, actual, {"attempt_id": payload.get("attempt_id"), "effect": action}, status="pending")
                            return _lookup(root, current, operation_id)
                        _commit(root, root / ref, current, actual, {}, status="refused", error=error.record())
                raise error from exc
            _, current, observed = _load(root, workflow_id)
            response = _lookup(root, current, operation_id)
            if response is None:
                # Evidence-only operations retain their own exact diagnostic. Pin it
                # before acknowledging, without repeating their side effect.
                with state_lock(root / ref, observed, operation=action):
                    _commit(root, root / ref, current, observed, result)
                response = _lookup(root, current, operation_id)
        finally:
            _REQUEST.reset(token)
    if on_event:
        on_event("after_commit", operation_id)
    return response


def _delegated_writer(root, params, *, host):
    """Private host callback, never a model-callable dispatch operation."""
    require_dispatch(root, "delegated-writer", host)
    _main(root, host)
    keys = {"workflow_id", "attempt_id", "parent_id", "child_id", "parent_tool_call_id", "allowed_paths", "status"}
    if (set(params) != keys or any(not isinstance(params[k], str) or not params[k].strip()
                                   for k in keys - {"allowed_paths"})
            or not ID.fullmatch(params["workflow_id"]) or not SHA.fullmatch(params["attempt_id"])
            or not params["child_id"].startswith(params["parent_id"] + ".")
            or params["status"] not in ("reserve", "completed", "aborted", "failed")):
        raise OperationError("invalid_request", "Require an exact nested worker callback")
    workflow = params["workflow_id"]
    with _exclusive(root / core.PREFIX / (".operations-" + workflow + ".json")), evidence_membership_pass():
        ref, state, revision = _load(root, workflow)
        with state_lock(root / ref, revision, operation="delegated-writer"):
            return _writer_event(root, state, params, host)


def _writer_event(root, state, params, host):
    require_dispatch(root, "delegated-writer", host)
    workflow, aid, status = params["workflow_id"], params["attempt_id"], params["status"]
    prefix = core.PREFIX + workflow + "-evidence/"
    live = prefix + "core-delegated-writer-live.json"
    identity = canonical_digest({"attempt_id": aid, "child_id": params["child_id"]})
    saved = prefix + "core-writer-" + identity + ".json"
    ignored_runtime_ref(root, workflow, live)
    reservation = None
    if optional_regular_path(root, saved) is not None:
        raw = evidence_bytes(root, saved)
        reservation = strict_json(raw, saved, "invalid_attempt")
        if any(reservation.get(key) != value for key, value in params.items() if key != "status"):
            raise OperationError("operation_conflict", "Worker callback differs from the original reservation")
        marker = {"ref": saved, "sha256": digest_bytes(raw)}
        terminal = prefix + "core-writer-terminal-" + marker["sha256"] + ".json"
        if optional_regular_path(root, terminal) is not None:
            record = strict_json(evidence_bytes(root, terminal), terminal, "invalid_attempt")
            if (record["marker"] != marker or record["reservation"] != reservation
                    or record["status"] != status):
                raise OperationError("operation_conflict", "Worker reservation has already closed")
            _release_markers(root, [{"ref": live, "sha256": marker["sha256"], "value": reservation}])
            return record["handback"]
    knowledge, attempt, boundary, chain = _active(root, state, aid)
    if (attempt["role"] != "implementer" or not attempt["workspace_record"]
            or process.host_identity(host.host_pid(), rows=host.rows) != attempt["host"]
            or chain["status"] != "started"
            or core.pointer(root, workflow, chain["started"])["child_id"] != params["parent_id"]):
        raise OperationError("not_authorized", "Only the original live implementer can delegate a writer")
    paths = params["allowed_paths"]
    if (not isinstance(paths, list) or not paths or not all(isinstance(p, str) for p in paths)
            or len(set(paths)) != len(paths) or not set(paths) <= set(attempt["allowed_paths"])):
        raise OperationError("outside_scope", "Reserve a subset of the parent production scope")
    scope = {**_writer_scope(state, boundary), "role": "worker", "allowed_paths": paths}
    markers = _markers(root, state, attempt, boundary, chain)
    if not any(m["ref"].endswith("core-parent-live.json") for m in markers):
        raise OperationError("invalid_attempt", "Missing retained implementer")
    writer = next((m for m in markers if m["ref"] == live), None)
    if writer and not reservation and status == "reserve":
        # A crash after the live fence but before the immutable copy must
        # leave the parent blocked and permit only the identical reservation.
        if all(writer["value"].get(key) == value for key, value in params.items() if key != "status"):
            reservation = writer["value"]
    if writer and writer["value"] != reservation:
        raise OperationError("slot_busy", "Another delegated writer has not returned")
    if status == "reserve":
        from knowledge_recovery import require_unfenced
        require_unfenced(root, workflow)
        try:
            plan = core.pointer(root, workflow, knowledge["plan_check"])
            workspace = snapshot.provision_worker(root, attempt["workspace_record"], identity, paths,
                                                  approved_plan_artifacts=approved_artifacts(state, plan))
        except snapshot.DirtyParentPaths as exc:
            raise OperationError(exc.code, str(exc), details={"paths": exc.paths}) from exc
        value = {k: v for k, v in params.items() if k != "status"}
        value.update(contract="knowledge-core-delegated-writer/v1", claim=attempt["claim"],
                     role="worker", workspace_record=workspace, workspace=workspace["path"])
        core.worktree.retain_exact(root, live, canonical_bytes(value))
        store(root, workflow, "writer", value, identity=identity)
        return {"workspace": workspace["path"]}
    if not reservation or not writer or writer["sha256"] != marker["sha256"]:
        raise OperationError("invalid_attempt", "Worker terminal lacks an exact live reservation")
    handback = snapshot.handback_worker(root, reservation["workspace_record"], scope, status)
    store(root, workflow, "writer-terminal", {"contract": "knowledge-core-writer-terminal/v1",
          "workflow_id": workflow, "marker": marker, "reservation": reservation, "status": status,
          "handback": handback}, identity=marker["sha256"])
    _release_markers(root, [writer])
    return handback


def _callback(root, workflow, attempt_id, event, *, host, reservation=None):
    """Serialize the actual host callback against interruption, never against a successor."""
    require_dispatch(root, "native-event", host)
    ref, _, revision = _load(root, workflow)
    target = root / ref
    with state_lock(target, revision, operation="native-event"):
        _, state, _ = _load(root, workflow)
        k = state["execution"]["project_knowledge"]
        selected = next((row for row in _attempts(root, workflow, k) if row[0]["attempt_id"] == attempt_id), None)
        if selected is None:
            raise CheckError("invalid_attempt", "No matching native reservation")
        attempt, boundary, chain = selected
        call = event.get("tool_call_id")
        status = event.get("status")
        if (not isinstance(call, str) or not call.strip() or event.get("role") != attempt["role"]
                or type(event.get("index")) is not int or event["index"] != 0):
            raise CheckError("invalid_attempt", "Native call, role or dispatch index differs")
        if status in ("admitted", "vetoed"):
            if (attempt["status"] != "open" or chain["status"] != "unknown"
                    or not isinstance(reservation, str)
                    or digest_bytes(reservation.encode()) != attempt.get("reservation_sha256")
                    or process.host_identity(host.host_pid(), rows=host.rows) != attempt["host"]):
                raise CheckError("not_authorized", "Only the original fresh reservation may launch once")
            # Re-derive the current claim and completed parent lifecycle under
            # the publication lock; a reservation alone cannot authorize drift.
            pending = core.worktree._pending_correction(workflow, k)
            active, _, claim, _ = core.worktree._native_claim(root, workflow, state, k, attempt_id, pending)
            if (attempt["claim"] != claim or attempt["boundary"] != active
                    or state["current_state"] != attempt["phase"] or state["active_agent"] != attempt["role"]
                    or state["status"] != "running"):
                raise CheckError("not_authorized", "Recheck the current approved claim before spawn")
            parent = core.pointer(root, workflow, boundary["parent_boundary"]) if pending else boundary
            _, intent, _ = core.context(root, state)
            core._live_authority(root, state, intent, boundary=parent, refusal="Attempt approval changed")
            if status == "admitted":
                from knowledge_recovery import require_unfenced
                require_unfenced(root, workflow)
            phase = status
            value = {"contract": "knowledge-core-native-" + ("admission" if status == "admitted" else "veto") + "/v1",
                     "workflow_id": workflow, "attempt_id": attempt_id, "boundary": attempt["boundary"],
                     "claim": attempt["claim"], "dispatch_id": attempt["dispatch_id"], "role": attempt["role"],
                     "state": attempt["phase"], "tool_call_id": call, "index": 0}
            if status == "vetoed":
                if not isinstance(event.get("reason"), str) or not event["reason"].strip():
                    raise CheckError("invalid_request", "Provide the observed pre-spawn veto reason")
                value["reason"] = event["reason"]
        else:
            if status not in ("started", "completed", "aborted", "failed") or not chain.get("admission"):
                raise CheckError("invalid_attempt", "Uncorrelated callback; inspect the original admission")
            admission = core.pointer(root, workflow, chain["admission"])
            if (admission["tool_call_id"] != call or not isinstance(event.get("child_id"), str)
                    or not event["child_id"].strip() or not isinstance(event.get("session_file"), str)):
                raise CheckError("invalid_attempt", "Callback differs from the original tool invocation")
            session = Path(event["session_file"]).resolve(strict=True)
            if not session.is_file():
                raise CheckError("invalid_attempt", "Child session must be an observed file")
            child = {"child_id": event["child_id"], "session_sha256": digest_bytes(str(session).encode())}
            phase = "started" if status == "started" else "terminal"
            value = {"contract": "knowledge-core-native-start/v1", "admission": chain["admission"], **child}
            if chain.get("started") and core.pointer(root, workflow, chain["started"]) != value:
                raise CheckError("invalid_attempt", "Callback differs from original child/session")
            start = chain.get("started")
            if attempt["status"] == "interrupted" and not start:
                # A late start may correlate a subsequent late terminal; neither
                # one is part of the authoritative lifecycle of a closed attempt.
                for ptr in attempt["late_events"]:
                    prior = core.pointer(root, workflow, ptr)["event"]
                    if prior["contract"] == "knowledge-core-native-start/v1":
                        if prior != value:
                            raise CheckError("invalid_attempt", "Late callback differs from quarantined child")
                        start = ptr
                        break
            if phase == "terminal":
                if not start:
                    raise CheckError("invalid_attempt", "A terminal cannot invent the missing child start")
                value.update(contract="knowledge-core-native-terminal/v1", started=start, status=status)
            if attempt["status"] == "interrupted":
                pin = store(root, workflow, "late-event", {"attempt_id": attempt_id, "claim": attempt["claim"], "event": value})
                if pin not in attempt["late_events"]:
                    attempt["late_events"].append(pin)
                    _save_attempt(root, k, attempt)
                    _commit(root, target, state, revision, {})
                return {"late": True, "pointer": pin}
        name = lifecycle_ref(workflow, attempt["boundary"], phase)
        ignored_runtime_ref(root, workflow, name)
        raw = canonical_bytes(value)
        if phase == "started" and chain.get("terminal"):
            raise CheckError("invalid_attempt", "Start cannot follow a native terminal")
        if phase == "terminal" and attempt["status"] == "open" and not attempt.get("native_lifecycle"):
            markers = _markers(root, state, attempt, boundary, chain)
            if any(item["ref"].endswith("core-delegated-writer-live.json") for item in markers):
                raise CheckError("slot_busy", "Reconcile the retained delegated writer before terminal publication")
        pin = {"ref": name, "sha256": digest_bytes(raw)}
        workspace = attempt["workspace_record"]
        infrastructure = event.get("infrastructure_evidence") if status in ("failed", "aborted") else None
        if phase == "terminal" and workspace and not chain.get("terminal"):
            snapshot.begin_terminal(root, workspace, pin, infrastructure)
        core.worktree.retain_exact(root, name, raw)
        if phase == "started" and attempt["role"] in ("implementer", "code_reviewer"):
            marker = core.worktree._parent_record(state, attempt_id, attempt["boundary"], attempt["claim"], child, call)
            parent_ref = core.PREFIX + workflow + "-evidence/core-parent-live.json"
            ignored_runtime_ref(root, workflow, parent_ref)
            core.worktree.retain_exact(root, parent_ref, canonical_bytes(marker))
        if phase == "vetoed":
            attempt.update(status="rejected", disposition={"disposition": "not_started"})
            _save_attempt(root, k, attempt)
            _commit(root, target, state, revision, {})
            if attempt["workspace_record"]:
                snapshot.retire(root, attempt["workspace_record"], "rejected")
        if phase == "terminal" and attempt["status"] == "open" and not attempt.get("native_lifecycle"):
            attempt["native_lifecycle"] = inspect_lifecycle(root, workflow, attempt["boundary"], boundary, attempt["claim"])
            if workspace:
                if chain.get("terminal"):
                    frozen, infrastructure = snapshot.terminal_snapshot(root, workspace, pin, recover=True)
                    if not frozen:
                        raise CheckError("invalid_attempt", "Inspect and reject the terminal without a snapshot")
                else:
                    frozen = snapshot.freeze(root, workspace, terminal=pin)["snapshot"]
                attempt["snapshot"] = frozen
                if infrastructure:
                    attempt["infrastructure_evidence"] = infrastructure
            else:
                # A terminal read-only invocation has no Git delta to integrate.
                attempt.update(status="integrated", disposition={"disposition": "no_delta"})
            _save_attempt(root, k, attempt)
            _commit(root, target, state, revision, {})
            _release_markers(root, markers)
        return {"pointer": pin, "snapshot": attempt.get("snapshot")}


class _BridgeHost:
    """Private extension adapter. No model-supplied PID, process rows or decision flags."""
    rows = staticmethod(process.process_rows)
    reservation = None

    def __init__(self, identity, actor, root):
        self.identity = identity
        self._actor = actor
        self.root = root

    def host_pid(self):
        return self.identity["pid"]

    def actor(self):
        return self._actor

    def decision(self, ptr):
        raw = evidence_bytes(self.root, ptr["ref"], ptr["sha256"])
        value = strict_json(raw, ptr["ref"], "invalid_request")
        if isinstance(value, dict) and ptr["ref"] == (
                core.PREFIX + value.get("workflow_id", "") + "-evidence/core-host-decision-" + digest_bytes(raw) + ".json"):
            return value
        return None


def _create_workflow(root, params):
    """Materialize a pristine delivery template, never a caller-supplied state."""
    require_dispatch(root, "create-workflow")
    from workflow_definition import DELIVERY, state_model_template_text
    from knowledge_bootstrap import verify_initial
    name = params.get("workflow_name")
    if (not isinstance(name, str) or name not in DELIVERY or set(params) - {"workflow_name", "advisor_mode"}
            or ("advisor_mode" in params and params["advisor_mode"] != "checkpoint")):
        raise OperationError("invalid_request", "Choose a delivery workflow and optional checkpoint enrollment")
    model = f".agents/orchestration/{name}/state-model.md"
    template = state_model_template_text(evidence_bytes(root, model).decode("utf-8-sig").replace("\r\n", "\n"))
    if not template:
        raise OperationError("invalid_request", "Missing authoritative workflow template")
    state = strict_json(template.encode(), model, "invalid_request")
    if state.get("workflow_name") != name or state.get("workflow_definition_version") != 6:
        raise OperationError("invalid_request", "Expected the selected definition-six workflow")
    workflow = name + "-" + secrets.token_hex(16)
    state["workflow_id"] = workflow
    state["metadata"]["updated_at"] = datetime.now(timezone.utc).isoformat()
    if params.get("advisor_mode"):
        from advisor_reconciliation_runtime import PROFILE
        state["execution"]["advisor_reconciliation"] = {
            "mode": "checkpoint", "ledger_ref": core.PREFIX + workflow + "-evidence/advisor-concerns.json",
            "completion_profile": PROFILE}
    ref = core.PREFIX + workflow + ".json"
    ignored_runtime_ref(root, workflow, ref)
    verify_initial(root, ref, state)
    target = root / ref
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_bytes(state)
    with publication_guard(target):
        if target.exists() or (target.parent / (workflow + "-evidence")).exists():
            raise OperationError("operation_conflict", "Workflow identity already exists")
        staged = _temporary(target.parent, raw)
        try:
            os.link(staged, target)
            _sync_dir(target.parent)
        finally:
            staged.unlink(missing_ok=True)
    return {"workflow_id": workflow, "revision": digest_bytes(raw)}


def _host_evidence(root, params, host, *, decision):
    require_dispatch(root, "record-decision" if decision else "put-evidence", host)
    workflow = params.get("workflow_id")
    ref, _, _ = _load(root, workflow)
    with publication_guard(root / ref) as guard:
        _, state, _ = _load(root, workflow)
        if state["current_state"] in TERMINAL:
            # A terminal CAS can succeed before its lock is removed. Only the
            # server's current observation may be retained, never caller bytes.
            if (decision or set(params) != {"workflow_id", "name_hint", "content"}
                    or not isinstance(params["content"], dict)
                    or params["content"].get("contract") != "knowledge-core-lock-recovery/v1"):
                raise OperationError("not_authorized", "Terminal workflow evidence is closed")
            from knowledge_recovery_control import lock_observation
            diagnostic = lock_observation(root, state, guard)
            if canonical_bytes(params["content"]) != canonical_bytes(diagnostic):
                raise OperationError("not_authorized", "Supply the exact current publication lock diagnostic")
            return store(root, workflow, "lock-recovery", diagnostic)
        if decision:
            subject, value = params.get("subject"), params.get("value")
            if (set(params) != {"workflow_id", "kind", "subject", "value"} or params["kind"] != "interrupted"
                    or not isinstance(subject, dict) or set(subject) != {"attempt_id"}
                    or not isinstance(value, dict) or set(value) != {"decision", "matches"}
                    or value["decision"] != "proceed" or not isinstance(value["matches"], list) or not value["matches"]):
                raise OperationError("invalid_request", "Record an explicit proceed decision for an observed process list")
            _, attempt, _, chain = _active(root, state, subject["attempt_id"], interrupt=True)
            probe = _probe(host, attempt["host"])
            if (chain.get("terminal") or chain.get("veto") or not probe["scan"]
                    or probe["scan"]["status"] != "matched" or probe["scan"]["matches"] != value["matches"]):
                raise OperationError("descendants_detected", "Inspect and confirm the exact current descendant list")
            content = _decision(attempt, value["matches"])
            kind = "host-decision"
        else:
            hint = params.get("name_hint")
            text = "content_text" in params
            key = "content_text" if text else "content"
            if (set(params) != {"workflow_id", "name_hint", key} or not isinstance(hint, str)
                    or len(hint) > 64 or not ID.fullmatch(hint)
                    or (text and (not hint.endswith((".md", ".txt")) or not isinstance(params[key], str)))):
                raise OperationError("invalid_request", "Supply JSON content or UTF-8 text with a .md or .txt hint")
            content = params[key]
            if text:
                raw = content.encode("utf-8")
                try:
                    content = json.loads(raw)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    content = None
            if isinstance(content, dict):
                contract = str(content.get("contract", "")).casefold()
                if ({"decision", "matches"} <= content.keys()
                        or contract.startswith(("knowledge-operation/", "knowledge-host-", "knowledge-core-host-"))
                        or ("decision" in contract and any(label in contract for label in
                            ("host", "operator", "interrupt", "descendant", "operation")))):
                    raise OperationError("not_authorized", "Operator decisions require the adapter decision channel")
            kind = "input-" + hint
        if not decision and text:
            digest = digest_bytes(raw)
            stem, suffix = kind.rsplit(".", 1)
            filename = f"core-{stem}-{digest}.{suffix}"
        else:
            raw = canonical_bytes(content)
            digest = digest_bytes(raw)
            filename = f"core-{kind}-{digest}.json"
        ref = core.PREFIX + workflow + "-evidence/" + filename
        ignored_runtime_ref(root, workflow, ref)
        (root / ref).parent.mkdir(exist_ok=True)
        core.worktree.retain_exact(root, ref, raw)
        return {"ref": ref, "sha256": digest}


@contextmanager
def _host_parent():
    """Pin the actual hosting process instance; no executable name denotes authority."""
    if os.name != "nt":
        import stat
        mode = os.fstat(sys.stdin.fileno()).st_mode
        # A subprocess pipe may be backed by an AF_UNIX socketpair.
        if not (stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)):
            raise OperationError("not_authorized", "Require the private extension stdin pipe")
        identity = process.host_identity(os.getppid())

        def require_parent():
            if os.getppid() != identity["pid"]:
                raise OperationError("not_authorized", "Original host parent changed")
            status = process.liveness(identity)["status"]
            if status == "unknown":
                raise OperationError("process_unknown", "Cannot verify the original host process")
            if status != "alive" or os.getppid() != identity["pid"]:
                raise OperationError("not_authorized", "Original host parent exited or changed")

        require_parent()
        yield identity, require_parent
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.GetFileType.argtypes = (wintypes.HANDLE,)
    import msvcrt
    if kernel.GetFileType(msvcrt.get_osfhandle(sys.stdin.fileno())) != 3:  # FILE_TYPE_PIPE
        raise OperationError("not_authorized", "Require the private extension stdin pipe")
    pid = os.getppid()
    handle = kernel.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
    if not handle:
        raise OperationError("not_authorized", "Cannot identify the host process")
    try:
        identity = process.host_identity(pid)
        def require_parent():
            process.require_domain(identity)
            if os.getppid() != identity["pid"] or kernel.WaitForSingleObject(handle, 0) != 258:  # WAIT_TIMEOUT
                raise OperationError("not_authorized", "Original host parent has exited")
        require_parent()
        yield identity, require_parent
    finally:
        kernel.CloseHandle(handle)


def _can_seal_terminal(root, state, attempt, boundary, chain):
    """A lost ordinary S return needs its seal before the still-open attempt can be rejected."""
    execution = state["execution"]
    k = execution["project_knowledge"]
    token = (execution.get("dispatch_return") or {}).get("cycle_token")
    if (not s_profile(k) or not chain.get("terminal") or state["status"] != "running"
            or attempt["role"] != "tester" or state["active_agent"] != "tester"
            or k.get("correction_boundary") or k.get("correction_claim") or boundary.get("parent_boundary")
            or attempt["boundary"] != k.get("outstanding_boundary") or attempt["claim"] != k.get("dispatch_claim")
            or attempt["phase"] != state["current_state"]
            or (execution.get("stage_clock") or {}).get("state") != attempt["phase"]
            or not isinstance(token, str) or not token.strip() or boundary.get("tester_cycle_token") != token
            or not attempt["workspace_record"] or attempt.get("infrastructure_evidence") is not None):
        return False
    # _attempts already checked workflow, dispatch, claim and lifecycle identity.
    # Verify the exact durable frontier without freezing, pinning or integrating.
    try:
        frozen, infrastructure = snapshot.terminal_snapshot(root, attempt["workspace_record"], chain["terminal"])
    except CheckError:
        return False
    # A signed infrastructure failure must remain unsealed for its retry route.
    return infrastructure is None and (not attempt.get("native_lifecycle")
                                       or (frozen is not None and attempt.get("snapshot") == frozen))


def _tester_stage(root, params, *, host):
    """Reuse the stage parser, pinning the checkout and keeping stdout framed."""
    require_dispatch(root, "tester-stage", host)
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO
    import tester_stage
    argv = params.get("argv") if isinstance(params, dict) else None
    if (not isinstance(argv, list) or set(params) != {"argv"} or not argv
            or argv[0] not in ("open", "close", "abandon")
            or not all(isinstance(arg, str) and not arg.startswith("--root") for arg in argv)):
        raise OperationError("invalid_request", "Supply tester-stage argv without --root")
    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        try:
            args = tester_stage.build_parser().parse_args(argv)
        except SystemExit as exc:
            raise OperationError("invalid_request", stderr.getvalue() or "Invalid tester stage arguments") from exc
        if args.root != ".":
            raise OperationError("invalid_request", "The server fixes the tester stage root")
        args.root = str(root)
        _, state, revision = _load(root, args.workflow_id)
        phase_kind(state, "activation-publish", root=root)
        from knowledge_recovery import require_unfenced
        if _pending_integration(root, state):
            raise OperationError("integration_pending", "Reconcile the exact pending snapshot before tester stage")
        require_unfenced(root, args.workflow_id)
        sealing = False
        for attempt, boundary, chain in _attempts(root, args.workflow_id, state["execution"]["project_knowledge"]):
            if attempt["status"] != "open":
                continue
            if sealing or argv[0] != "close" or not _can_seal_terminal(root, state, attempt, boundary, chain):
                raise OperationError("slot_busy", "Reconcile the current invocation before updating tester stage")
            sealing = True
        code = tester_stage.run_host_stage(args, host, revision)
    return {"exit_code": code, "output": json.loads(stdout.getvalue())}


def _serve_request(root, identity, capability, raw):
    if _DISPATCH.get() is not None:
        raise OperationError("not_authorized", "Cannot nest host dispatch")
    envelope = strict_json(raw, "host operation", "invalid_request")
    supplied = envelope.get("capability") if isinstance(envelope, dict) else None
    if (not isinstance(supplied, str) or not re.fullmatch(rb"[0-9a-f]{64}", capability)
            or not secrets.compare_digest(capability, supplied.encode())):
        raise OperationError("not_authorized", "Invalid host channel capability")
    if Path(envelope["root"]) != root:
        raise OperationError("not_authorized", "Use the checkout that started this host")
    if identity != process.host_identity(os.getppid()) or identity["pid"] != os.getppid():
        raise OperationError("not_authorized", "Require the original live host parent")
    host = _BridgeHost(identity, envelope["actor"], root)
    token = _DISPATCH.set((envelope["method"], host))
    try:
        return _dispatch(root, envelope, host)
    finally:
        _DISPATCH.reset(token)


def _dispatch(root, envelope, host):
    method, params = envelope["method"], envelope["params"]
    if not isinstance(params, dict) or "decision" in envelope:
        raise OperationError("invalid_request", "Supply structured host parameters; use record-decision for consent")
    if method == "create-workflow":
        _main(root, host)
        result = _create_workflow(root, params)
    elif method in ("put-evidence", "record-decision"):
        _main(root, host)
        result = _host_evidence(root, params, host, decision=method == "record-decision")
    elif method == "tester-stage":
        _main(root, host)
        result = _tester_stage(root, params, host=host)
    elif method == "delegated-writer":
        result = _delegated_writer(root, params, host=host)
    elif method == "native-event":
        _main(root, host)
        workflow = params["workflow_id"]
        if not isinstance(workflow, str) or not ID.fullmatch(workflow) or not isinstance(params["event"], dict):
            raise OperationError("invalid_request", "Require an exact workflow and native event")
        with _exclusive(root / core.PREFIX / (".operations-" + workflow + ".json")):
            result = _callback(root, workflow, params["attempt_id"], params["event"],
                               host=host, reservation=envelope.get("reservation"))
    else:
        function = {"inspect": inspect, "submit": submit, "operation": operation}[method]
        if not isinstance(params, dict) or set(params) & {"host", "on_event", "root"}:
            raise OperationError("invalid_request", "Use only public operation parameters")
        result = function(root, host=host, **params)
    return {"result": result, "reservation": host.reservation}


def _failure(error):
    if not isinstance(error, OperationError):
        error = OperationError(getattr(error, "code", "invalid_request"), str(error))
    return {"error": error.record()}


def host_server():
    """One private pipe per host PID/start pair: channel integrity, not launcher authentication."""
    try:
        root = Path.cwd().resolve(strict=True)
        with _host_parent() as (identity, require_parent), ExitStack() as stack:
            guard = Path(tempfile.gettempdir()) / f"knowledge-host-{identity['pid']}-{identity['start_utc_ticks']}.json"
            try:
                stack.enter_context(publication_guard(guard))
            except FileExistsError as exc:
                raise OperationError("host_busy", "This host process already has a server") from exc
            capability = sys.stdin.buffer.readline(67).rstrip(b"\r\n")
            if not re.fullmatch(b"[0-9a-f]{64}", capability):
                raise OperationError("not_authorized", "Missing random host channel capability")
            print(json.dumps({"ready": True, "host": identity}), flush=True)
            for raw in sys.stdin.buffer:
                require_parent()
                try:
                    response = _serve_request(root, identity, capability, raw)
                except (CheckError, OSError, ValueError, KeyError, TypeError) as exc:
                    response = _failure(exc)
                print(json.dumps(response), flush=True)
        return 0
    except (CheckError, OSError, ValueError) as exc:
        print(json.dumps(_failure(exc)), flush=True)
        return 2
