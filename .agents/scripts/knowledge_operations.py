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
import copy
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
import knowledge_inventory
from knowledge_lifecycle import inspect_lifecycle, lifecycle_ref
import knowledge_process as process
from knowledge_plan_controls import PLAN_SLOTS, publication_slot
import knowledge_projection as projection
from knowledge_provenance import store
from knowledge_request_validation import PUBLISH_OPERATIONS, successor_target, validate_request
import knowledge_snapshot as snapshot
from runtime_state_publication import (publication_guard, replace_locked, state_lock,
                                       StateConflictError)
from workflow_definition import DELIVERY, TERMINAL, lifecycle_kind, phase_kind

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
SHA = re.compile(r"[a-f0-9]{64}")
ACTIONS = frozenset(PUBLISH_OPERATIONS) | {"bootstrap-publish", "ordinary-publish", "transition-publish",
                                         "reconcile-snapshot", "cancel"}
_RECEIPT_ONLY = frozenset({"request-stop"})
_UNRECEIPTED_REFUSALS = frozenset({"grant-attempt", "non-delivery", "successor", "cancel"})
_UNRECEIPTED_CODES = frozenset({"slot_attempts_exhausted", "integrated_debt", "corrupt_control",
                                "successor_correction_invalid"})
_DEBT_BLOCKED = frozenset({"arm", "review-arm", "claim", "complete"})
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
        if action in ("claim", "interrupted"):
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
    if (not isinstance(state, dict) or state.get("workflow_id") != workflow
            or state.get("workflow_definition_version") != 6
            or state.get("workflow_name") not in (*DELIVERY, "wf_code_review")):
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


def advanced_manifest(manifest, plan):
    """The approved manifest with only the checked implementation plan digest replaced."""
    return [{**entry, "sha256": plan["plan_digest"]} if entry["path"] == plan["plan_ref"] else entry
            for entry in manifest]


def _advance_direct_plan(root, state, payload, plan):
    """Advance the one plan digest a verified direct revision bind authorizes (contract direct-plan-digest).

    `bind_checked` proved the decision and `bind_fragment` recorded it as `direct_revision`. The old
    manifest must still equal the previously checked package; `approved_artifacts` then holds every
    other slot to the new check. Runs on the proposed state, inside the caller's reservation and CAS.
    """
    workflow = state["workflow_id"]
    k, approval = state["execution"]["project_knowledge"], state["approval"]
    marker = {"decision": payload["revision_decision"], "intent": payload["intent"],
              "entry_sequence": len(state["history"])}
    if k.get("direct_revision") != marker or k["intent"] != payload["intent"] or len(k["intent_provenance"]) < 2:
        raise OperationError("not_authorized", "Digest substitution requires the exact verified direct revision")
    if "approved_plan_artifacts" not in approval:
        return
    previous = core.pointer(root, workflow, k["intent_provenance"][-2])
    prior = core.pointer(root, workflow, previous["plan_check"])
    approval["approved_plan_artifacts"] = advanced_manifest(approved_artifacts(state, prior), plan)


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
        # A successor rewind entry cites no reviewed plan; the checks below then fail closed.
        elif state["current_state"] == "PLAN_REVIEW" and state["history"] and state["history"][-1].get("ordinary_decision"):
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
    if request["action"] == "bind" and "revision_decision" in request["payload"]:
        _advance_direct_plan(root, state, request["payload"], plan)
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
    phase_kind(state, "ordinary-publish" if action == "ordinary-publish" else "activation-publish")
    with state_lock(root / ref, revision):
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


def link_result(root, state, result, *, status="committed", error=None, facts=None, links=()):
    """Called inside the publisher's existing lock immediately before serialization.

    Saving the postimage without its new head avoids a circular SHA. Reattaching
    that exact pointer reproduces the committed revision after later writes.
    A committed business operation appends its publication group before that
    postimage; `facts` defaults to the evidence pointers of the request payload,
    followed by `links` (records the operation created) in their publication order.
    Pending reservations and refusals publish nothing: the final commit does.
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
    cancelling = request["action"] == "cancel"
    pinned = False if cancelling else core.corrections_pinned(root, state)
    reservation = None
    if not cancelling and state.get("operation_head"):
        previous = core.pointer(root, workflow, state["operation_head"])
        if previous["status"] == "pending" and previous["request"] == request:
            reservation = state["operation_head"]
            if previous["previous"] is None:
                state.pop("operation_head")
            else:
                state["operation_head"] = previous["previous"]
    knowledge = None if cancelling else state["execution"].get("project_knowledge")
    if (not cancelling and status == "committed" and request["action"] not in _RECEIPT_ONLY
            and isinstance(knowledge, dict)):
        projection.append(root, knowledge, request["operation_id"],
                          _request_digest(request), state["current_state"],
                          (projection.request_facts(request["payload"]) if facts is None else facts) + list(links))
    postimage = store(root, workflow, "operation-state", state)
    record = {"contract": "knowledge-operation/v1", "request": request,
              "request_sha256": _request_digest(request), "postimage": postimage,
              "status": status, "result": result, "error": error,
              "previous": state.get("operation_head")}
    if reservation:
        record["reservation"] = reservation
    if not pinned:
        # Recovery and cancel must commit over a differing log, but never vouch for it.
        record["log_unpinned"] = True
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


def _settles_reservation(record):
    return (record["status"] == "committed"
            and (record["request"]["action"] != "reconcile-snapshot"
                 or record["result"].get("disposition") in ("integrated", "already_integrated")))


def _pending_integration(root, state, *, historical=False):
    """A lock receipt, refusal or drift report never settles an earlier Git effect."""
    for _, record in _records(root, state, historical=historical):
        if record["status"] == "pending":
            return record
        # No other business operation can commit across a pending integration.
        if _settles_reservation(record):
            break
    return None


def _lookup(root, state, oid, request=None):
    found = None
    for head, record in _records(root, state):
        if record["request"]["operation_id"] == oid:
            found = head, record
            break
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
    if original["action"] == "claim":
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
        workspace = attempt.get("workspace_record")
        if ((boundary["contract"] == core.MUTATION) != bool(workspace)
                or (workspace and (workspace["attempt_id"] != aid or workspace["path"] != attempt["workspace"]))
                or (attempt["status"] == "integrated" and workspace and (
                    attempt.get("snapshot", {}).get("attempt_id") != aid
                    or attempt["snapshot"]["oid"] != attempt["disposition"]["oid"]
                    or attempt["snapshot"]["base_oid"] != workspace["base_oid"]))):
            raise CheckError("invalid_attempt", "Workspace or integration differs from its claimed baseline")
        if (attempt["slot_id"] != boundary["slot_id"] or attempt["approval_ref"] != boundary["approval_snapshot"]["knowledge_approval_ref"]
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


def _work_id(workflow, attempt, boundary):
    # A boundary armed before work identity existed has no derivable work_id.
    work = core.boundary_work(workflow, boundary)
    return work if canonical_digest(work) == attempt["slot_id"] else None


def _view(root, workflow, attempt, boundary, chain, host, outcome=None):
    started = core.pointer(root, workflow, chain["started"]) if chain.get("started") else {}
    result = {**attempt, "child_id": started.get("child_id"), "terminal": chain.get("terminal"),
              "outstanding": attempt["status"] == "open", "work_id": _work_id(workflow, attempt, boundary),
              "git": projection.git_axis(attempt), "delivery": projection.delivery_axis(attempt, outcome)}
    for link in ("receipt", "settlement"):
        result[link] = core.pointer(root, workflow, attempt[link]) if attempt.get(link) else None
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


_LIVE_MARKERS = ("core-parent-live.json", "core-delegated-writer-live.json")
def _blocking(entry):
    return not entry.get("quarantined")


def _pointer_shape(value):
    return (isinstance(value, dict) and set(value) == {"ref", "sha256"} and isinstance(value["ref"], str)
            and isinstance(value["sha256"], str) and SHA.fullmatch(value["sha256"]) is not None)


def corrupt_refs(root, workflow, state, *, verified=None):
    """Every independently damaged evidence pointer of one workflow, by role (contract damaged-data).

    Controls (operation chain, attempts and their parent records, fences, effects, live markers) are
    walked first so a pointer reachable from a control keeps that role; every other workflow evidence
    pointer a publication fact carries as a business use is a business payload. Unlike `core.pointer`,
    a damaged ref is recorded and the walk continues, so one fault never hides another.
    """
    k = state["execution"].get("project_knowledge") or {}
    quarantined = {item["pointer"]["ref"] for item in k.get("quarantine") or ()}
    prefix = core.PREFIX + workflow + "-evidence/"
    found, cache = {}, {}

    def damaged(ref, role, recorded, observed, diagnostic):
        found[ref] = {"ref": ref, "role": role, "recorded_sha256": recorded, "observed_sha256": observed,
                      "diagnostic": diagnostic, **({"quarantined": True} if ref in quarantined else {})}

    def verify(value, role):
        """The parsed JSON of an intact pointer ({} when not JSON), else None."""
        if not _pointer_shape(value) or not value["ref"].startswith(prefix):
            return None
        ref = value["ref"]
        if ref in cache:
            return cache[ref]
        cache[ref] = None
        try:
            path = optional_regular_path(root, ref)
        except CheckError as exc:
            damaged(ref, role, value["sha256"], None, str(exc))
            return None
        raw = path.read_bytes() if path is not None else None
        if raw is None:
            damaged(ref, role, value["sha256"], None, "Recorded evidence file is missing")
            return None
        if digest_bytes(raw) != value["sha256"]:
            damaged(ref, role, value["sha256"], digest_bytes(raw), "Evidence bytes differ from the recorded SHA-256")
            return None
        try:
            cache[ref] = strict_json(raw, ref, "evidence_unusable")
        except CheckError:
            cache[ref] = {}
        if verified is not None and role == "control":
            verified.append({"ref": ref, "sha256": value["sha256"]})
        return cache[ref]

    head = state.get("operation_head")
    while _pointer_shape(head) and head["ref"] not in cache:
        record = verify(head, "control")
        if not isinstance(record, dict):
            break
        verify(record.get("reservation"), "control")
        verify(record.get("postimage"), "control")
        head = record.get("previous")
    for pin in (k.get("attempts") or {}).values():
        attempt = verify(pin, "control")
        if not isinstance(attempt, dict):
            continue
        for key in ("boundary", "claim", "receipt", "settlement"):
            verify(attempt.get(key), "control")
        for event in attempt.get("late_events") or ():
            verify(event, "control")
        for value in (attempt.get("native_lifecycle") or {}).values():
            verify(value, "control")
    for key in ("outstanding_boundary", "expected_review", "dispatch_claim"):
        verify(k.get(key), "control")
    for item in k.get("boundary_history") or ():
        verify(item, "control")
    for name in _LIVE_MARKERS:
        ref = prefix + name
        try:
            path = optional_regular_path(root, ref)
        except CheckError as exc:
            damaged(ref, "control", None, None, str(exc))
            continue
        if path is None:
            continue
        raw = path.read_bytes()
        try:
            strict_json(raw, ref, "evidence_unusable")
        except CheckError:
            # A live marker is mutable, so it has no pin: unparseable bytes are its damage.
            damaged(ref, "control", None, digest_bytes(raw), "Live marker is not valid JSON")
    for key in ("plan_check", "intent"):
        verify(k.get(key), "business")
    for group in k.get("publications") or ():
        for fact in group.get("facts") or ():
            if projection.business(fact.get("kind", "")):
                verify(fact.get("ref"), "business")
    return list(found.values())


def _corrupt_blockers(corrupt):
    return [f"corrupt_{entry['role']}:{entry['ref']}" for entry in corrupt if _blocking(entry)]


def _degraded_view(workflow_id, state, revision, corrupt):
    """Inspect over damaged evidence: report every fault; only cancel (and, for business-only damage,
    the quarantining `successor`) remains, and dependent operations fail closed in `submit`."""
    execution = state.get("execution")
    k = execution.get("project_knowledge") if isinstance(execution, dict) else None
    k = k if isinstance(k, dict) else {}
    actions = set()
    if state["current_state"] not in TERMINAL:
        actions.add("cancel")
        if state["workflow_name"] in DELIVERY and not any(entry["role"] == "control" and _blocking(entry) for entry in corrupt):
            actions.add("successor")
    return {"workflow_id": workflow_id, "revision": revision, "phase": state["current_state"],
            "publication_seq": k.get("publication_seq", 0), "degraded": True,
            "attempts": [], "outstanding_attempt_ids": [], "debt": [],
            "corrupt_refs": corrupt, "blockers": _corrupt_blockers(corrupt),
            "allowed_actions": sorted(actions)}


def _corrupt_control(root, state, operation_id, expected=None, actual=None):
    """`corrupt_control` refusal when an unquarantined control ref is damaged, else None."""
    corrupt = [entry for entry in corrupt_refs(root, state["workflow_id"], state)
               if entry["role"] == "control" and _blocking(entry)]
    if not corrupt:
        return None
    return OperationError("corrupt_control", "An operation depending on damaged control evidence is refused",
                          operation_id, expected, actual, {"corrupt_refs": corrupt})


def inspect(root, workflow_id, *, host):
    _main(root, host)
    with evidence_membership_pass():
        ref, state, revision = _load(root, workflow_id)
        if state["current_state"] in TERMINAL:
            result = {"workflow_id": workflow_id, "revision": revision, "phase": state["current_state"],
                      "allowed_actions": [], "blockers": []}
            try:
                result.update(_inspect_view(root, workflow_id, ref, state, revision, host))
            except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                result["blockers"].append(str(exc))
            result["allowed_actions"] = []
            if state["current_state"] == "CANCELLED":
                try:
                    from knowledge_transition_history import host_cancel_operation
                    cancel = core.pointer(root, workflow_id, state["history"][-1]["cancel"])
                    operation = host_cancel_operation(root, state, cancel, historical=False)
                    result["cancel"] = _lookup(root, state, operation["request"]["operation_id"])["result"]
                except (CheckError, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
                    result["blockers"].append(str(exc))
            return result
        try:
            if lifecycle_kind(state, bootstrap=True) == "excluded":
                return _degraded_view(workflow_id, state, revision, [])
            corrupt = corrupt_refs(root, workflow_id, state)
        except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            return _degraded_view(workflow_id, state, revision, [
                {"ref": "execution.project_knowledge", "role": "control", "diagnostic": str(exc)}])
        if any(entry["role"] == "control" and _blocking(entry) for entry in corrupt):
            return _degraded_view(workflow_id, state, revision, corrupt)
        try:
            view = _inspect_view(root, workflow_id, ref, state, revision, host)
        except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            return _degraded_view(workflow_id, state, revision, corrupt + [
                {"ref": "execution.project_knowledge", "role": "control", "diagnostic": str(exc)}])
        view["corrupt_refs"] = corrupt
        view["blockers"].extend(_corrupt_blockers(corrupt))
        return view


def _inspect_view(root, workflow_id, ref, state, revision, host):
    if True:
        k = state["execution"].get("project_knowledge") or {}
        outcomes = {}
        for item in k.get("boundary_history", []):
            entry = core.pointer(root, workflow_id, item)
            outcomes[entry["dispatch_id"]] = entry["outcome"]
        rows = list(_attempts(root, workflow_id, k))
        attempts = [_view(root, workflow_id, a, b, chain, host, outcomes.get(a["dispatch_id"])) for a, b, chain in rows]
        outstanding = [a["attempt_id"] for a in attempts if a["outstanding"]]
        parent = k.get("outstanding_boundary") or k.get("expected_review")
        # Design §4.1: an armed boundary not yet claimed is its attempt in lifecycle `unclaimed`;
        # it is outstanding, but only claimed attempts gate the attempt-level actions below.
        unclaimed = []
        if parent:
            armed = core.pointer(root, workflow_id, parent).get("attempt_id")
            if armed is not None and armed not in k.get("attempts", {}):
                unclaimed.append(armed)
        blockers = []
        if any(a["status"] == "interrupted" for a in attempts):
            blockers.extend("interruption_cleanup_pending:" + aid
                            for aid, _ in _pending_interruptions(root, state))
        # The same rule over the same records and the same fold as the publisher guard.
        debt = projection.open_debt((a for a, _, _ in rows), outcomes, _effective(root, workflow_id, k))
        blockers.extend("integrated_debt:" + item["attempt_id"] for item in debt)
        actions = set(ACTIONS)
        if state["current_state"] in TERMINAL:
            actions.clear()
        elif not k.get("policy"):
            actions = {"bootstrap-publish"}
        else:
            actions.discard("bootstrap-publish")
            if not (k.get("outstanding_boundary") or k.get("expected_review")):
                actions -= {"claim", "finalize-return", "no-start"}
            else:
                actions -= {"arm", "review-arm", "transition-publish", "complete", "bind"}
            if not outstanding:
                actions -= {"interrupted", "reconcile-snapshot"}
            # Non-delivery retires the parent's terminal attempt or its still pending integrated return.
            if not any(a["boundary"] == parent and ((a["outstanding"] and a["terminal"]) or a["status"] == "integrated")
                       for a in attempts):
                actions.discard("non-delivery")
            if state["current_state"] != "CODE_REVIEW" or not k.get("review"):
                actions.discard("complete")  # core.complete needs an accepted review in CODE_REVIEW
            bound = _bound_attempts(root, state, k["outstanding_boundary"]) if k.get("outstanding_boundary") else set()
            if any(item["attempt_id"] not in bound for item in debt):
                actions -= _DEBT_BLOCKED | {"transition-publish"}
            elif debt:
                # A remediation's own debt leaves only its claim open (design §4.4).
                actions -= (_DEBT_BLOCKED - {"claim"}) | {"transition-publish"}
            for item in attempts:
                if not item["outstanding"]:
                    continue
                blockers.append("outstanding_attempt:" + item["attempt_id"])
                actions &= {"claim", "request-stop", "no-start", "recover-parent", "recover-writer",
                            *(("reconcile-snapshot", "non-delivery") if item["terminal"] else ("interrupted",))}
        from knowledge_recovery import stop_fence_status
        if stop_fence_status(root, workflow_id):
            blockers.append("stop_fence")
            actions &= {"recover-parent", "recover-writer", "request-stop", "no-start", "interrupted", "non-delivery",
                        "reconcile-snapshot", "transition-publish"}
        if state["current_state"] not in TERMINAL:
            actions.add("cancel")
        for marker in ("core-parent-live.json", "core-delegated-writer-live.json"):
            marker_ref = core.PREFIX + workflow_id + "-evidence/" + marker
            observed = core.worktree.read_marker(root, marker_ref)
            if observed is not None and not core.worktree.stale_marker(root, state, observed[1]):
                blockers.append(marker)
        debt_view = []
        for item in debt:
            attempt = core.pointer(root, workflow_id, k["attempts"][item["attempt_id"]])
            receipt = core.pointer(root, workflow_id, attempt["receipt"]) if attempt.get("receipt") else {}
            debt_view.append({"attempt_id": item["attempt_id"], "receipt_ref": receipt.get("receipt_id"),
                              "snapshot_oid": receipt.get("snapshot_oid")})
        pending = _pending_integration(root, state)
        if pending:
            blockers.append("pending:" + pending["request"]["operation_id"])
            actions = {pending["request"]["action"], "cancel"} if state["current_state"] not in TERMINAL else set()
        return {"workflow_id": workflow_id, "revision": revision, "phase": state["current_state"],
                "publication_seq": k.get("publication_seq", 0),
                **({"pending_request": pending["request"]} if pending else {}),
                "attempts": attempts, "outstanding_attempt_ids": outstanding + unclaimed,
                "debt": debt_view,
                "blockers": blockers, "allowed_actions": sorted(actions)}


def _effective(root, workflow, k):
    """Effectively settled attempts for the read-only view (None without a log); publishers use `core.verified_view`."""
    return projection.settled_attempts(k, lambda pointer: core.pointer(root, workflow, pointer))


def remediation_receipts(root, state, boundary_ref, *, historical=False):
    """The original consented arm's debt binding survives same-work replacement claims."""
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    for _, record in _records(root, state, historical=historical):
        request = record["request"]
        if record["status"] != "committed" or request["payload"].get("boundary") != boundary_ref:
            continue
        if request["action"] == "arm":
            return list(request["payload"].get("debt_refs") or ())
        if request["action"] == "claim":
            for group in k.get("publications", []):
                if group["operation_id"] == request["operation_id"]:
                    for fact in group["facts"]:
                        if fact["kind"] == "resolution":
                            prior = core.pointer(root, workflow, fact["ref"], historical=historical)
                            return remediation_receipts(root, state, prior["boundary"], historical=historical)
    # During admission only the still-persisted preimage can supply an inherited binding.
    request = _REQUEST.get()
    if request and request["action"] == "claim" and request["payload"]["boundary"] == boundary_ref:
        _, before, revision = _load(root, workflow)
        held = before["execution"]["project_knowledge"]
        active = held.get("outstanding_boundary") or held.get("expected_review")
        if revision == request["expected_revision"] and held.get("dispatch_claim") and active != boundary_ref:
            return remediation_receipts(root, before, active, historical=historical)
    return []


def remediation_scope(root, state, boundary, *, historical=False):
    """The same exact receipt-path union for a consented arm and each of its replacements."""
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    pin = k.get("attempts", {}).get(boundary["attempt_id"])
    active = (core.pointer(root, workflow, pin, historical=historical)["boundary"] if pin else
              k.get("outstanding_boundary") or k.get("expected_review"))
    if active and core.pointer(root, workflow, active, historical=historical) == boundary:
        refs = remediation_receipts(root, state, active, historical=historical)
        if refs:
            return core.receipt_paths(root, workflow, k, refs, historical=historical)
    return None


def _bound_attempts(root, state, boundary_ref):
    refs = remediation_receipts(root, state, boundary_ref)
    if not refs:
        return set()
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    receipts = projection.fold(k, lambda pointer: core.pointer(root, workflow, pointer))["receipts"]
    return {receipts[rid]["attempt_id"] for rid in refs if rid in receipts}


def _remediation(root, state, payload):
    """Admit a remediation `arm` (design §4.4); returns the attempt IDs whose debt it binds.

    A fresh, unpublished user decision binds open debt receipts of this workflow. The
    boundary keeps their original role, phase and work, and its scope is exactly the union
    of their receipt paths. Only this validated binding relaxes the debt guard.
    """
    k, _, workflow = core.context(root, state)
    if not projection.has_envelope(k):
        raise CheckError("not_authorized", "Remediation needs the projection log of a Phase 2 workflow")
    decision = core.user_decision(root, workflow, payload["consent"])
    if any(fact["ref"] == decision for group in k["publications"] for fact in group["facts"]):
        raise CheckError("user_decision_used", "Each remediation needs its own user decision")
    if k.get("outstanding_boundary") or k.get("expected_review") or k.get("dispatch_claim"):
        raise CheckError("slot_busy", "At most one remediation of a debt is open at a time")
    view = core.verified_view(root, state)
    debt = {item["attempt_id"] for item in view["debt"]}
    receipts = [view["receipts"].get(rid) for rid in payload["debt_refs"]]
    if any(receipt is None or receipt["attempt_id"] not in debt for receipt in receipts):
        raise CheckError("remediation_debt_invalid", "Bind only open integration debt receipts of this workflow")
    origins = {attempt["attempt_id"]: boundary for attempt, boundary, _ in _attempts(root, workflow, k)}
    armed = core.pointer(root, workflow, payload["boundary"])
    work = ("role", "state", "slot_id")
    if any(tuple(origins[receipt["attempt_id"]][key] for key in work) != tuple(armed.get(key) for key in work)
           for receipt in receipts):
        raise CheckError("remediation_role_invalid", "Remediation keeps the debt's original role, phase and work")
    scope = sorted({path for receipt in receipts for path in receipt["paths"]})
    if sorted(payload["allowed_paths"]) != scope or armed.get("allowed_paths") != scope:
        raise CheckError("scope_exceeds_approval", "Remediation scope must equal the bound receipts' path union")
    return {receipt["attempt_id"] for receipt in receipts}


def _save_attempt(root, k, attempt):
    k.setdefault("attempts", {})[attempt["attempt_id"]] = store(root, attempt["workflow_id"], "attempt", attempt)


def _claim(root, state, request, host):
    require_dispatch(root, "submit", host)
    workflow = state["workflow_id"]
    payload = request["payload"]
    # Retire only in the candidate; release its markers only after the replacement CAS.
    candidate = copy.deepcopy(state)
    k = candidate["execution"]["project_knowledge"]
    boundary = core.pointer(root, workflow, payload["boundary"])
    aid = boundary["attempt_id"]
    if aid in k.get("attempts", {}):
        raise CheckError("slot_busy", "Use a fresh approved dispatch identity")
    markers, links = [], []
    replacement = bool(k.get("dispatch_claim"))
    if replacement:
        active = k.get("outstanding_boundary") or k.get("expected_review")
        old = core.pointer(root, workflow, active)
        _, attempt, old, chain = _active(root, candidate, old["attempt_id"], statuses=("open", "integrated"))
        if any(boundary.get(key) != old.get(key) for key in
               ("contract", "slot_id", "state", "role", "intent_digest", "execution_unit_id",
                "allowed_paths", "scope_digest", "tester_cycle_token", "cycle")):
            raise CheckError("slot_busy", "A replacement must keep the exact work, scope and tester cycle")
        unit, old_unit = boundary.get("pre_unit"), old.get("pre_unit")
        if (type(unit) is not type(old_unit) or (isinstance(unit, dict)
                and {key: value for key, value in unit.items() if key != "observations"}
                != {key: value for key, value in old_unit.items() if key != "observations"})):
            raise CheckError("slot_busy", "A replacement must keep the PRE unit declaration and identity")
        markers = _markers(root, candidate, attempt, old, chain)
        if old["role"] == "tester":
            from tester_stage import reopen_delivery
            reopen_delivery(candidate, old)
        debt_refs = remediation_receipts(root, candidate, active)
        _retire(root, candidate, attempt, old, chain)
        links = [{"kind": "attempt", "ref": k["attempts"][attempt["attempt_id"]]},
                 {"kind": "resolution", "ref": k["boundary_history"][-1]}]
        review = boundary["contract"] == core.REVIEW
        arm_request = {key: boundary[key] for key in
                       (("dispatch", "readiness") if review else ("dispatch", "allowed_paths", "baseline", "preflight"))}
        if debt_refs:
            arm_request["debt_refs"] = debt_refs
        arm_request["boundary"] = payload["boundary"]
        candidate["execution"]["project_knowledge"] = core.arm(
            root, candidate, arm_request, review=review, retiring=markers)["project_knowledge"]
        links += projection.request_facts({key: value for key, value in arm_request.items() if key != "boundary"})
    proposal = core.claim_dispatch(root, candidate, payload)
    # A prior retirement may have committed without releasing its observed markers.
    for name in ("core-parent-live.json", "core-delegated-writer-live.json"):
        ref = core.PREFIX + workflow + "-evidence/" + name
        observed = core.worktree.read_marker(root, ref)
        if observed is not None and core.worktree.stale_marker(root, state, observed[1]):
            markers.append({"ref": ref, "sha256": digest_bytes(observed[0]), "value": observed[1]})
    identity = process.host_identity(host.host_pid(), rows=host.rows)
    core.worktree.require_parent_idle(root, workflow, state=candidate, retiring=markers)
    if isinstance(host, _BridgeHost) and identity != host.identity:
        raise CheckError("process_unknown", "The original host instance changed before claim")
    workspace = None
    if boundary["contract"] == core.MUTATION:
        _writer_scope(state, boundary)
        target = git(root, "symbolic-ref", "-q", "HEAD").stdout.decode().strip()
        base = git(root, "rev-parse", "HEAD").stdout.decode().strip()
        plan = core.pointer(root, workflow, k["plan_check"])
        artifacts = approved_artifacts(state, plan)
        workspace = snapshot.provision(root, aid, target, base, allowed_paths=boundary["allowed_paths"],
                                       approved_plan_artifacts=artifacts)["workspace"]
    attempt = {"workflow_id": workflow, "attempt_id": aid, "dispatch_id": boundary["dispatch_id"],
               "slot_id": boundary["slot_id"], "operation_id": request["operation_id"], **payload,
               "role": boundary["role"], "phase": boundary["state"], "approval_ref": boundary.get("approval_ref") or
               state["approval"]["knowledge_approval_ref"], "host": identity, "workspace_record": workspace,
               "workspace": workspace["path"] if workspace else None, "baseline": boundary.get("baseline"),
               "status": "open", "late_events": [], "probe": None}
    attempt["allowed_paths"] = boundary.get("allowed_paths", [])
    if isinstance(host, _BridgeHost):
        # Only the first bridge invocation sees the one-use launch secret.
        # It is not part of the operation result or a user-facing tool argument.
        host.reservation = secrets.token_hex(32)
        attempt["reservation_sha256"] = digest_bytes(host.reservation.encode())
    _save_attempt(root, proposal["project_knowledge"], attempt)
    state["execution"]["project_knowledge"] = proposal["project_knowledge"]
    if replacement and boundary["role"] == "tester":
        for key in ("dispatch_return", "stage_clock"):
            state["execution"][key] = candidate["execution"][key]
    if boundary["role"] == "tester":
        state["execution"]["dispatch_return"]["attempt_id"] = aid
    return ({"outcome": "claimed", **{key: attempt[key] for key in ("dispatch_id", "slot_id", "attempt_id", "workspace")}},
            markers, links)


def _active(root, state, aid, *, interrupt=False, operation=None, statuses=("open",)):
    """The exact attempt of the armed parent boundary and its claim, under live approval."""
    k, intent, workflow = core.context(root, state)
    code = "attempt_not_interruptible" if interrupt else "invalid_attempt"
    for attempt, boundary, chain in _attempts(root, workflow, k):
        if attempt["attempt_id"] != aid:
            continue
        parent_ref = k.get("outstanding_boundary") or k.get("expected_review")
        if (attempt["status"] not in statuses or attempt["boundary"] != parent_ref
                or attempt["claim"] != k.get("dispatch_claim")
                or attempt["phase"] != state["current_state"] or state["status"] != "running"
                or attempt["role"] != state["active_agent"] or attempt["approval_ref"] != intent["approval_ref"]
                or k.get("partial_recovery")):
            break
        core._live_authority(root, state, intent, boundary=boundary, refusal="Recheck the original attempt approval")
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
    if (entry["outcome"] != "interrupted" or chain["status"] not in ("unknown", "admitted", "started")
            or chain != entry["native_lifecycle"] or attempt["status"] != "interrupted"
            or any(proof[key] != attempt[key] for key in ("workflow_id", "attempt_id", "boundary", "claim", "host", "probe", "retired_markers"))
            or proof["boundary"] != entry["boundary"] or proof["claim"] != entry["claim"]):
        raise CheckError("invalid_attempt", "Interrupted claim, lifecycle or host evidence differs")
    if probe["liveness"]["status"] != "exited" or probe["scan"]["status"] not in ("matched", "not_detected"):
        raise CheckError("invalid_attempt", "Interrupted claim, lifecycle or host evidence differs")
    scan = probe["scan"]
    if bool(scan["matches"]) != (scan["status"] == "matched") or bool(scan["matches"]) != bool(proof["consent"]):
        raise CheckError("invalid_attempt", "Interrupted scan disposition differs")
    if proof["consent"] and core.pointer(root, workflow, proof["consent"], historical=historical) != _decision(attempt, scan["matches"]):
        raise CheckError("invalid_attempt", "Interrupted decision differs from observed processes")


def _retire(root, state, attempt, boundary, chain, *, interruption=None, reason=None):
    """Close only delivery; preserve integrated Git bytes and charge the claimed attempt."""
    k = state["execution"]["project_knowledge"]
    workflow = state["workflow_id"]
    if boundary["role"] == "tester":
        from check_knowledge_targets import read_optional_bytes
        # Both replacement and normal re-arm must reject the retired attempt's report bytes.
        returned = state["execution"]["dispatch_return"]
        returned.pop("replacement_report_sha256", None)
        filename = "pre-test-report.md" if boundary["state"] == "PRE_IMPLEMENT_TESTING" else "test-report.json"
        raw = read_optional_bytes(root, core.PREFIX + workflow + "-evidence/" + filename)
        if raw is not None:
            returned["replacement_report_sha256"] = digest_bytes(raw)
    resolution = core.retirement(attempt, chain)
    if interruption:
        resolution.update(outcome="interrupted", interruption=interruption)
    elif attempt["status"] != "integrated":
        attempt.update(status="rejected", native_lifecycle=chain,
                       disposition={"disposition": "rejected", "attempt_id": attempt["attempt_id"],
                                    "oid": (attempt.get("snapshot") or {}).get("oid"), "delivered": False})
    diagnostic = {**resolution, "contract": ("knowledge-core-interrupted/v1" if interruption
                                           else "knowledge-core-non-delivery/v1")}
    if reason:
        diagnostic["reason_ref"] = reason
    resolution["diagnostic"] = store(root, workflow, "non-delivery", diagnostic)
    k.setdefault("boundary_history", []).append(store(root, workflow, "resolution", resolution))
    k["outstanding_boundary"] = k["expected_review"] = k["review"] = k["completion"] = None
    k.pop("dispatch_claim")
    attempt["delivery"] = "not_delivered"
    _save_attempt(root, k, attempt)
    core.closed(root, workflow, k)
    return boundary["attempt"] < projection.attempt_budget(
        k, boundary["slot_id"], read=lambda ref: core.pointer(root, workflow, ref))


def _non_deliver(root, state, payload):
    """Close a terminal attempt without delivery, debt, Git changes or an immediate rerun."""
    require_dispatch(root, "submit")
    workflow = state["workflow_id"]
    k, attempt, boundary, chain = _active(root, state, payload["attempt_id"], operation="non-delivery",
                                          statuses=("open", "integrated"))
    if not chain.get("terminal"):
        raise CheckError("attempt_not_terminal", "Retire a started attempt without a terminal as interrupted")
    core.pointer(root, workflow, payload["reason_ref"], json=False)
    markers = _markers(root, state, attempt, boundary, chain)
    core.worktree.require_parent_idle(root, workflow, retiring=markers)
    allowed = _retire(root, state, attempt, boundary, chain, reason=payload["reason_ref"])
    git_state = projection.git_axis(attempt)
    from knowledge_recovery import stop_fence_status
    return ({"outcome": "not_delivered", "attempt_id": attempt["attempt_id"], "outstanding": False,
             "delivered": False, "git": git_state, "delivery": attempt["delivery"],
             "replacement_allowed": allowed and stop_fence_status(root, workflow) is None}, markers)


def _markers(root, state, attempt, boundary, chain):
    """Never retire a replacement or unrelated parent/delegated reservation."""
    workflow = state["workflow_id"]
    prefix = core.PREFIX + workflow + "-evidence/"
    markers = []
    for name in ("core-delegated-writer-live.json", "core-parent-live.json"):
        ref = prefix + name
        observed = core.worktree.read_marker(root, ref)
        if observed is None:
            continue
        ignored_runtime_ref(root, workflow, ref)
        raw, marker = observed
        if core.worktree.stale_marker(root, state, marker):
            continue
        if marker is None or not chain.get("started"):
            raise CheckError("invalid_attempt", "Unattributable live marker; reconcile before retirement")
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
    """Report missing interruption cleanup receipts without touching markers or workspaces."""
    workflow = state["workflow_id"]
    for _, record in _records(root, state, historical=historical):
        request = record["request"]
        if (record["status"] != "committed" or request["action"] != "interrupted"
                or (operation_id is not None and request["operation_id"] != operation_id)):
            continue
        aids = [record["result"]["attempt_id"]]
        if not SHA.fullmatch(aids[0]) or aids[0] != request["payload"]["attempt_id"]:
            raise CheckError("invalid_attempt", "Interrupted operation differs from its original attempt")
        saved = core.pointer(root, workflow, record["postimage"], historical=historical)
        for aid in aids:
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
    if chain["status"] not in ("unknown", "admitted", "started") or matches(state, boundary["dispatch_id"]):
        raise CheckError("attempt_not_interruptible", "Reconcile the observed terminal, veto or retained delivery")
    probe = _probe(host, attempt["host"])
    if probe["liveness"]["status"] == "alive":
        raise CheckError("host_alive", "The exact host is live; wait for its terminal or stop it explicitly")
    if probe["liveness"]["status"] != "exited" or probe["scan"]["status"] == "unknown":
        provider = attempt["host"]["domain"]["provider"]
        remedy = {
            "windows": "Restore Windows native process observation in the original domain",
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
    allowed = _retire(root, state, attempt, boundary, chain, interruption=pin)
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


def _receipt(root, state, attempt, boundary, frozen, disposition):
    """Immutable integration receipt (design §4.4) and, for an equal-tree delta, its `empty` settlement.

    The attempt links receipt and settlement; the settlement names the receipt by `receipt_id`,
    never by a hash of a record that also hashes it. Returns the facts published in the final CAS.
    """
    workflow = state["workflow_id"]
    body = {"contract": projection.RECEIPT_CONTRACT, "work_id": _work_id(workflow, attempt, boundary),
            "attempt_id": attempt["attempt_id"], **snapshot.receipt_facts(root, frozen)}
    receipt = {"receipt_id": canonical_digest(body), **body}
    attempt["receipt"] = store(root, workflow, "integration-receipt", receipt)
    facts = [{"kind": "receipt", "ref": dict(attempt["receipt"])}]
    if disposition == "empty":
        if receipt["tree_before"] != receipt["tree_after"] or receipt["paths"]:
            raise CheckError("invalid_snapshot", "An empty settlement requires equal trees and no delta")
        proof = store(root, workflow, "empty-delta-proof", {
            "contract": projection.EMPTY_PROOF_CONTRACT, **{key: receipt[key] for key in (
                "target_ref", "baseline_oid", "snapshot_oid", "tree_before", "tree_after")}})
        attempt["settlement"] = store(root, workflow, "settlement", {
            "contract": projection.SETTLEMENT_CONTRACT, "receipt_ref": receipt["receipt_id"], "kind": "empty",
            "proof_ref": proof})
        facts += [{"kind": "proof", "ref": dict(proof)}, {"kind": "settlement", "ref": dict(attempt["settlement"])}]
    return facts


def _reconcile(root, state, payload, reserve):
    """Returns the result and the receipt facts this reconciliation publishes."""
    require_dispatch(root, "submit")
    validate_request("reconcile-snapshot", payload)
    k, attempt, boundary, chain = _active(root, state, payload["attempt_id"])
    workspace = attempt["workspace_record"]
    if not chain.get("terminal"):
        raise CheckError("invalid_attempt", "Require an exact retained terminal")
    if "return_unavailable_reason" in payload:
        raise CheckError("invalid_request", "Return unavailability requires a retained delivery")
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
        return result, []
    scope = _writer_scope(state, boundary)
    role = scope["role"]
    frozen, _ = snapshot.terminal_snapshot(root, workspace, chain["terminal"])
    if payload["expected_old_oid"] != workspace["base_oid"]:
        raise CheckError("invalid_request", "Select the exact claimed baseline")
    if attempt.get("snapshot") and attempt["snapshot"] != frozen:
        raise CheckError("invalid_attempt", "Recorded terminal snapshot differs from the attempt")
    if frozen:
        if frozen["oid"] != payload["oid"]:
            raise CheckError("invalid_request", "Select the retained terminal snapshot")
    elif payload != _terminal_recovery(attempt, chain):
        raise CheckError("invalid_request", "No terminal snapshot survived; explicitly reject the retained terminal")
    facts = []
    if payload["decision"] == "reject":
        result = {"disposition": "rejected", "attempt_id": attempt["attempt_id"],
                  "oid": frozen["oid"] if frozen else None}
        if not frozen:
            result.update(reason="snapshot_unavailable", terminal=chain["terminal"], delivered=False)
        attempt["status"] = "rejected"
    else:
        # Do not even restore a missing pin until the request selects the
        # original terminal, baseline and an admissible immutable delta.
        validation = snapshot.validate_scope(root, frozen, scope, role)
        if not validation["reasons"] and not attempt.get("native_lifecycle"):
            snapshot.terminal_snapshot(root, workspace, chain["terminal"], recover=True)
        result = snapshot.integrate(root, frozen, scope, role, payload["expected_old_oid"], on_event=reserve)
        if result["disposition"] not in ("integrated", "already_integrated", "empty"):
            return result, []
        attempt["status"] = "integrated"
        facts = _receipt(root, state, attempt, boundary, frozen, result["disposition"])
    attempt.update(snapshot=frozen, disposition=result, native_lifecycle=chain)
    _save_attempt(root, k, attempt)
    if attempt["status"] == "rejected":
        _retire(root, state, attempt, boundary, chain)
    # Still under the publication lock. No refusal or drift path retires a marker.
    _release_markers(root, markers)
    return result, facts


def audit_attempts(root, state, records, *, completion=False):
    workflow = state["workflow_id"]
    k = state["execution"]["project_knowledge"]
    core.verify_corrections(root, state)
    cancelled = state["current_state"] == "CANCELLED"
    if completion or state["current_state"] == "COMPLETED":
        # A delivery a successor withdrew stays physically accepted but no longer completes its phase.
        # `records` pairs one-to-one, in order, with `boundary_history` (`core.closed`).
        # Empty without a projection log, which carries no correction: every accepted record counts.
        withdrawn = projection.withdrawn_deliveries(
            k, lambda ref: core.pointer(root, workflow, ref, historical=not completion))
        history = k.get("boundary_history", [])
        phases = [b.get("state") for index, (b, e) in enumerate(records)
                  if e["outcome"] == "accepted"
                  and not (withdrawn and (history[index]["ref"], history[index]["sha256"]) in withdrawn)]
        if ("PRE_IMPLEMENT_TESTING" not in phases or "TESTING" not in phases
                or phases.index("PRE_IMPLEMENT_TESTING") >= len(phases) - 1 - phases[::-1].index("TESTING")
                or phases[-1] != "CODE_REVIEW"):
            raise CheckError("core_boundary_invalid", "Completion requires PRE, final TESTING and review in order")
        from knowledge_recovery import require_unfenced
        require_unfenced(root, workflow)
        core.worktree.require_parent_idle(root, workflow)
        if k.get("partial_recovery"):
            raise CheckError("core_boundary_invalid", "Reconcile outstanding publication controls")
    if not cancelled and _pending_integration(root, state, historical=not completion):
        raise CheckError("integration_pending", "Reconcile the exact pending snapshot before completion")
    operations = {record["request"]["operation_id"]: record
                  for _, record in _records(root, state, historical=not completion)}
    claimed = {record["result"]["attempt_id"] for record in operations.values()
               if record["request"]["action"] == "claim" and record["status"] == "committed"}
    if claimed != set(k.get("attempts", {})):
        raise CheckError("invalid_attempt", "Attempt inventory differs from committed claims")
    for attempt, boundary, chain in _attempts(root, workflow, k, historical=not completion):
        record = operations.get(attempt["operation_id"])
        if (not record or record["status"] != "committed" or record["result"].get("attempt_id") != attempt["attempt_id"]
                or (not cancelled and attempt["status"] == "open")
                or (not (cancelled and attempt["status"] == "open") and attempt["status"] != "interrupted"
                    and attempt.get("delivery") != "not_delivered"
                    and not chain.get("terminal") and not (chain.get("veto") and attempt["status"] == "rejected"))):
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


def _commit(root, target, state, expected, result, *, native=None, check=None, **fields):
    # A native callback updates its claimed attempt, not a submit receipt.
    if _REQUEST.get() is None:
        require_dispatch(root, "native-event")
        # No submit request exists: the exact evidence recorded is the operation identity.
        identity = canonical_digest({"workflow_id": state["workflow_id"], "facts": native})
        projection.append(root, state["execution"]["project_knowledge"], f"{state['workflow_id']}:native-{identity}",
                          identity, state["current_state"], native)
    else:
        link_result(root, state, result, **fields)
    if check:
        check()  # Validation that needs this publication group, still before the CAS.
    staged = _temporary(target.parent, canonical_bytes(state))
    try:
        replace_locked(staged, target, expected)
        _sync_dir(target.parent)
    finally:
        staged.unlink(missing_ok=True)


def _native_facts(kind, pin, k, attempt_id):
    return [{"kind": "native_" + kind, "ref": dict(pin)}, {"kind": "attempt", "ref": dict(k["attempts"][attempt_id])}]


def _attempt_facts(state, payload, attempt_id, links=()):
    """Request evidence, then records the operation created and the attempt record it leaves
    (linking them), so the fold sees every lifecycle change in one atomic group."""
    pin = state["execution"]["project_knowledge"]["attempts"][attempt_id]
    return projection.request_facts(payload) + list(links) + [{"kind": "attempt", "ref": dict(pin)}]


def _grant(root, ref, state, request):
    """Command (1), design §4.2: one more attempt for a work whose every attempt is retired.

    Bound to the work, the user's retained decision and this operation; a decision
    grants once, and the budget rises only from this publication on.
    """
    payload, revision = request["payload"], request["expected_revision"]
    target = root / ref
    with state_lock(target, revision):
        k, _, workflow = core.context(root, state)
        if not projection.has_envelope(k):
            raise CheckError("not_authorized", "Grants need the projection log of a Phase 2 workflow")
        work, decision = payload["work_id"], payload["user_decision_ref"]
        slot = canonical_digest(work)
        attempts = [a for a, _, _ in _attempts(root, workflow, k) if a["slot_id"] == slot]
        if work[0] != workflow or not attempts:
            raise CheckError("work_unknown", "Grant only the approval-issued work_id of an attempt of this workflow")
        cleanup = {aid for aid, _ in _pending_interruptions(root, state)}
        if any(a["status"] == "open" or a["attempt_id"] in cleanup for a in attempts):
            raise CheckError("attempt_not_retired", "Retire every attempt of the work before granting another")
        core.user_decision(root, workflow, decision)
        if any(fact["kind"] == "user_decision" and fact["ref"] == decision
               for group in k["publications"] for fact in group["facts"]):
            raise CheckError("user_decision_used", "A user decision grants at most one attempt")
        record = {"contract": "knowledge-attempt-grant/v1", "workflow_id": workflow, "work_id": work,
                  "slot_id": slot, "user_decision_ref": decision, "operation_id": request["operation_id"]}
        pin = store(root, workflow, projection.grant_store_kind(slot), record)
        result = {"outcome": "granted", "work_id": work, "grant": pin,
                  "attempt_budget": projection.attempt_budget(
                      k, slot, read=lambda ref: core.pointer(root, workflow, ref)) + 1}
        _commit(root, target, state, revision, result,
                facts=[{"kind": projection.GRANT_KIND, "ref": dict(pin)},
                       {"kind": "user_decision", "ref": dict(decision)}])
    return result


# Heads design §5.1 never lets a successor correct directly; a stale approval follows its basis (OC5).
_UNCORRECTABLE = frozenset({"approval", "control", "consent", "claim", "lifecycle", "operation", "provenance"})


def _successor(root, ref, state, request):
    """Command (3), design §5: one user-decided correction of an effective head.

    Every kind shares target, decision, frontier and head checks; each refusal leaves state,
    evidence and Git byte-identical. The target must be the current effective head of the fold
    (§5.1): an unknown, foreign or already withdrawn head is refused, so no fork, cycle or
    replace exists. `accept-as-is` settles an indebted integration receipt `kept_as_is`
    (§4.4, §5.2): no Git, delivery, stale use or rewind. `invalidate` withdraws the head in
    the fold, stales its later business uses and rewinds to the earliest affected phase
    (§5.4); it runs no Git. `revert` reverts an integration receipt's exact delta through the
    unified Git reservation (§5.3) and settles it `reverted` with the same cutoff and rewind.
    """
    payload, revision = request["payload"], request["expected_revision"]
    target, kind = successor_target(payload["target"]), payload["kind"]
    if target["kind"] in _UNCORRECTABLE:
        raise CheckError("successor_target_forbidden",
                         f"A {target['kind']} record is not a successor target; correct the head it rests on")
    if target["kind"] not in projection.HEAD_KINDS:
        raise CheckError("successor_target_forbidden", f"A {target['kind']} is not an effective head kind")
    # Receipts are addressed by ID; evidence and deliveries by their exact pointer.
    if isinstance(target["ref"], dict) == (target["kind"] == "receipt"):
        raise CheckError("successor_target_invalid",
                         "Name a receipt by its ID and an evidence or delivery head by its {ref, sha256} pointer")
    if kind in ("accept-as-is", "revert") and target["kind"] != "receipt":
        raise CheckError("successor_kind_invalid", f"{kind} applies to an integration receipt only")
    path = root / ref
    with state_lock(path, revision):
        quarantine = _quarantine(root, state, kind, target)
        if state["current_state"] in TERMINAL or quarantine:
            # Terminal maintenance (contract terminal-maintenance): `_publish` admits only a
            # receipt-specific accept-as-is here, which needs no live delivery candidate. A damaged
            # business payload being quarantined cannot pass the live context that reads it.
            k, workflow = state["execution"].get("project_knowledge") or {}, state["workflow_id"]
        else:
            k, _, workflow = core.context(root, state)
        if not projection.has_envelope(k):
            raise CheckError("not_authorized", "Successors need the projection log of a Phase 2 workflow")
        if state["current_state"] == "CANCELLED":
            from knowledge_transition_history import verify_host_cancel
            verify_host_cancel(root, state, historical=False)
        decision = core.user_decision(root, workflow, payload["user_decision_ref"])
        # A decision settles one correction: any earlier publication of it makes this a reuse.
        if (any(fact["ref"] == decision for group in k["publications"] for fact in group["facts"])
                or (state["current_state"] == "CANCELLED"
                    and state["history"][-1]["user_decision_ref"] == decision)):
            raise CheckError("user_decision_used", "Each successor needs its own user decision")

        def read(pointer):
            return core.pointer(root, workflow, pointer)

        view = core.verified_view(root, state)
        head = view["heads"].get(projection.head_key(target))
        if head is None:
            raise CheckError("successor_target_unknown",
                             f"{target['kind'].capitalize()} {_label(target)} is not a head of workflow {workflow}")
        rows = list(_attempts(root, workflow, k))
        outcomes, delivered = {}, False
        for item in k.get("boundary_history", []):
            entry = read(item)
            outcomes[entry["dispatch_id"]] = entry["outcome"]
            delivered = delivered or (
                entry.get("receipt_ref") == target["ref"] and entry["outcome"] == "accepted"
                and projection.head_key({"kind": "delivery", "ref": item}) not in view["invalidated"])
        # The frontier closes only with no open, unclaimed, cleanup-pending or pending-integration attempt.
        cleanup = {aid for aid, _ in _pending_interruptions(root, state)}
        pending = {item["attempt_id"] for item in projection.progress_blockers((a for a, _, _ in rows), outcomes,
                                                                               set(view["settled"]))
                   if item["code"] == "pending_integration"}
        frontier = [a["attempt_id"] for a, _, _ in rows
                    if a["status"] == "open" or a["attempt_id"] in cleanup or a["attempt_id"] in pending]
        armed = k.get("outstanding_boundary") or k.get("expected_review")
        if armed:
            unclaimed = read(armed).get("attempt_id")
            if unclaimed is not None and unclaimed not in k.get("attempts", {}):
                frontier.append(unclaimed)
        if frontier:
            error = CheckError("successor_frontier_open",
                               "Close attempt(s) " + ", ".join(frontier) + " before a successor")
            error.details = {"open_attempts": frontier}
            raise error
        if head["invalidated"] is not None:
            raise CheckError("successor_target_stale", f"{target['kind'].capitalize()} {_label(target)} was "
                             f"withdrawn at publication {head['invalidated']}; correct its current head")
        if kind == "revert":
            return _revert(root, path, state, request, view, head, decision)
        if kind == "invalidate":
            return _invalidate(root, path, state, request, view, head, decision, quarantine)
        if head["settlement"] is not None:
            raise CheckError("successor_target_stale",
                             f"Integration receipt {target['ref']} is already settled {head['settlement']}")
        receipt = view["receipts"][target["ref"]]
        # Accept-as-is settles debt only: a receipt with an accepted delivery is settled by that delivery.
        if delivered:
            raise CheckError("successor_delivery_linked",
                             f"Integration receipt {target['ref']} has an accepted delivery; invalidate that instead")
        aid = receipt["attempt_id"]
        if not any(item["attempt_id"] == aid for item in view["debt"]):
            raise CheckError("successor_target_not_indebted",
                             f"Integration receipt {target['ref']} of attempt {aid} carries no open debt")
        attempt = read(k["attempts"][aid])
        if read(attempt["receipt"])["receipt_id"] != target["ref"]:
            raise CheckError("successor_target_unknown", "Integration receipt differs from its attempt")
        seq = k["publication_seq"] + 1
        # Pins the receipt (and so its baseline) the user decided on, and this operation.
        record = store(root, workflow, "successor", {
            "contract": projection.SUCCESSOR_CONTRACT, "kind": payload["kind"], "target": target,
            "reason": payload["reason"], "user_decision_ref": decision, "operation_id": request["operation_id"],
            "baseline_oid": receipt["baseline_oid"], "publication_seq": seq, "stale": []})
        attempt["settlement"] = store(root, workflow, "settlement", {
            "contract": projection.SETTLEMENT_CONTRACT, "receipt_ref": target["ref"], "kind": "kept_as_is",
            "user_decision_ref": decision, "successor_ref": record})
        _save_attempt(root, k, attempt)
        result = {"outcome": "kept_as_is", "kind": payload["kind"], "target": target, "successor": record,
                  "settlement": attempt["settlement"], "publication_seq": seq, "stale": []}
        _commit(root, path, state, revision, result,
                facts=[{"kind": "successor", "ref": dict(record)},
                       {"kind": "settlement", "ref": dict(attempt["settlement"])},
                       {"kind": "attempt", "ref": dict(k["attempts"][aid])},
                       {"kind": "user_decision", "ref": dict(decision)}])
    return result


def _label(target):
    return target["ref"]["ref"] if isinstance(target["ref"], dict) else target["ref"]


def _quarantine(root, state, kind, target):
    """Quarantine record of an `invalidate` whose evidence target is a damaged or missing business
    payload (contract damaged-data-and-recovery-anchor), else None. The bytes are never repaired,
    rewritten or reused: the record pins what was recorded and what was observed."""
    if kind != "invalidate" or target["kind"] != "evidence" or not isinstance(target["ref"], dict):
        return None
    entry = next((item for item in corrupt_refs(root, state["workflow_id"], state)
                  if item["ref"] == target["ref"]["ref"] and item["role"] == "business" and _blocking(item)), None)
    if entry is None or entry["recorded_sha256"] != target["ref"]["sha256"]:
        return None
    return {"pointer": dict(target["ref"]), "recorded_sha256": entry["recorded_sha256"],
            "observed_sha256": entry["observed_sha256"], "diagnostic": entry["diagnostic"]}


def _invalidate(root, path, state, request, view, head, decision, quarantine=None):
    """`invalidate` of an effective head (design §5.1, §5.4), inside the caller's state lock.

    The head leaves the effective set in the fold; a receipt keeps its Git effect and loses its
    settlement, so its debt reopens, and a linked delivery goes with it (§5.2). Business uses
    strictly between the head's cutoff and this correction become stale; the workflow rewinds
    through host `successor-rewind` to the earliest affected phase, and nothing is redispatched.
    """
    from knowledge_transition import successor_rewind
    payload, revision, k = request["payload"], request["expected_revision"], state["execution"]["project_knowledge"]
    workflow, target = state["workflow_id"], successor_target(payload["target"])
    if target["kind"] == "receipt" and head["settlement"] is None:
        raise CheckError("successor_target_stale", f"Integration receipt {target['ref']} has no effective "
                         "settlement to withdraw; settle its debt instead")
    seq = k["publication_seq"] + 1
    stale, rewind_to = projection.cutoff(k, head["pointers"], head["seq"], seq)
    invalidated = [target] + [{"kind": "delivery", "ref": pointer} for pointer in head["pointers"][1:]]
    fields = {"contract": projection.SUCCESSOR_CONTRACT, "kind": "invalidate", "target": target,
              "reason": payload["reason"], "user_decision_ref": decision, "operation_id": request["operation_id"],
              "publication_seq": seq, "target_seq": head["seq"], "invalidated": invalidated, "stale": stale,
              "rewind_to": rewind_to}
    if target["kind"] == "receipt":
        fields["baseline_oid"] = view["receipts"][target["ref"]]["baseline_oid"]
    record = store(root, workflow, "successor", fields)
    if rewind_to is not None and rewind_to != state["current_state"]:
        # The quarantined payload is never read again; every other candidate check stays strict.
        successor_rewind(root, state, rewind_to, record,
                         quarantined=(quarantine["pointer"]["ref"],) if quarantine else ())
    if quarantine:
        state["execution"]["project_knowledge"].setdefault("quarantine", []).append(
            {**quarantine, "user_decision_ref": decision, "successor_ref": record})
    result = {"outcome": "invalidated", "kind": "invalidate", "target": target, "successor": record,
              "publication_seq": seq, "invalidated": invalidated, "stale": stale, "rewind_to": rewind_to}
    _commit(root, path, state, revision, result,
            facts=[{"kind": "successor", "ref": dict(record)}, {"kind": "user_decision", "ref": dict(decision)}])
    return result


def _revert(root, path, state, request, view, head, decision):
    """`revert` of an integration receipt (design §5.2, §5.3), inside the caller's state lock.

    The frontier and head checks already passed. The Git effect is reserved as a pending
    operation under this state lock. `snapshot.revert`
    owns the marker plus expected-old CAS, so a conflict or drift before it leaves state, ref and
    bytes unchanged. The final CAS publishes successor, `reverted` settlement, attempt and
    decision together; the fold then withdraws the receipt head and any linked delivery.
    """
    from knowledge_transition import successor_rewind
    payload, revision, k = request["payload"], request["expected_revision"], state["execution"]["project_knowledge"]
    workflow, target = state["workflow_id"], successor_target(payload["target"])
    receipt = view["receipts"][target["ref"]]
    if not receipt["paths"]:
        raise CheckError("successor_target_invalid", f"Integration receipt {target['ref']} has no Git delta to revert")
    aid = receipt["attempt_id"]
    attempt = core.pointer(root, workflow, k["attempts"][aid])
    if core.pointer(root, workflow, attempt["receipt"])["receipt_id"] != target["ref"]:
        raise CheckError("successor_target_unknown", "Integration receipt differs from its attempt")

    def reserve(intent):
        nonlocal revision
        # Link the recovery handle before Git can advance the target (pending publishes no facts).
        _commit(root, path, state, revision, {"attempt_id": aid, "effect": "revert", "revert": intent},
                status="pending")
        revision = digest_bytes(canonical_bytes(state))

    git_result = snapshot.revert(root, receipt, operation_id=request["operation_id"], reserve=reserve)["git"]
    seq = k["publication_seq"] + 1
    stale, rewind_to = projection.cutoff(k, head["pointers"], head["seq"], seq)
    invalidated = [target] + [{"kind": "delivery", "ref": pointer} for pointer in head["pointers"][1:]]
    record = store(root, workflow, "successor", {
        "contract": projection.SUCCESSOR_CONTRACT, "kind": "revert", "target": target,
        "reason": payload["reason"], "user_decision_ref": decision, "operation_id": request["operation_id"],
        "baseline_oid": receipt["baseline_oid"], "publication_seq": seq, "target_seq": head["seq"],
        "invalidated": invalidated, "stale": stale, "rewind_to": rewind_to, "git": git_result})
    attempt["settlement"] = store(root, workflow, "settlement", {
        "contract": projection.SETTLEMENT_CONTRACT, "receipt_ref": target["ref"], "kind": "reverted",
        "user_decision_ref": decision, "successor_ref": record, "git": git_result})
    _save_attempt(root, k, attempt)
    if rewind_to is not None and rewind_to != state["current_state"]:
        successor_rewind(root, state, rewind_to, record)
    result = {"outcome": "reverted", "kind": "revert", "target": target, "successor": record,
              "settlement": attempt["settlement"], "git": git_result, "publication_seq": seq,
              "invalidated": invalidated, "stale": stale, "rewind_to": rewind_to}
    _commit(root, path, state, revision, result,
            facts=[{"kind": "successor", "ref": dict(record)},
                   {"kind": "settlement", "ref": dict(attempt["settlement"])},
                   {"kind": "attempt", "ref": dict(k["attempts"][aid])},
                   {"kind": "user_decision", "ref": dict(decision)}])
    return result


def _cancel(root, ref, state, request, host):
    """Observe each source independently; cancellation neither stops writers nor settles Git."""
    from knowledge_transition import host_cancel
    workflow, revision = state["workflow_id"], request["expected_revision"]
    if state["current_state"] in TERMINAL:
        raise CheckError("not_authorized", "A terminal workflow cannot be cancelled")
    with state_lock(root / ref, revision):
        decision = core.user_decision(root, workflow, request["payload"]["user_decision_ref"])
        observations = {key: [] for key in
                        ("open_attempts", "unterminated_children", "pending_publications", "unreadable")}
        faults = observations["unreadable"]

        def unreadable(source, error):
            if not any(fault["ref"] == source for fault in faults):
                faults.append({"ref": source, "error": str(error)[:240]})

        def read(pin, source):
            try:
                value = core.pointer(root, workflow, pin)
                if not isinstance(value, dict):
                    raise ValueError("Expected an object")
                return value
            except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                unreadable(pin.get("ref", source) if isinstance(pin, dict) else source, exc)
                return {}

        execution = state.get("execution")
        if not isinstance(execution, dict):
            unreadable("execution", "Expected an object")
        k = execution.get("project_knowledge") if isinstance(execution, dict) else None
        k = {} if k is None else k
        if not isinstance(k, dict):
            unreadable("execution.project_knowledge", "Expected an object")
            k = {}
        attempts, boundaries, active_ids = {}, {}, set()
        inventory = k.get("attempts", {})
        if not isinstance(inventory, dict):
            unreadable("attempts", "Expected an object")
            inventory = {}
        for aid, pin in inventory.items():
            attempt = read(pin, "attempts." + str(aid))
            if attempt and attempt.get("attempt_id") != aid:
                unreadable(pin["ref"], "Attempt identity differs from inventory key")
                attempt = {}
            if not attempt:
                attempts[aid] = {"status": "open"}
                continue
            attempts[aid] = attempt
            active = attempt.get("boundary")
            boundary = read(active, "attempt.boundary")
            attempt.setdefault("allowed_paths", boundary.get("allowed_paths"))
            boundaries[canonical_digest(active)] = (
                active, boundary, attempt.get("claim"), attempt.get("native_lifecycle"))
            read(attempt.get("claim"), "attempt.claim")
        claim = read(k["dispatch_claim"], "dispatch_claim") if k.get("dispatch_claim") else {}
        for name in ("outstanding_boundary", "expected_review"):
            if k.get(name):
                boundary = read(k[name], name)
                aid = boundary.get("attempt_id")
                if aid is not None and not isinstance(aid, str):
                    unreadable(name + ".attempt_id", "Expected a string or null")
                    aid = None
                if boundary:
                    active_ids.add(aid)
                    boundaries.setdefault(canonical_digest(k[name]), (
                        k[name], boundary, k.get("dispatch_claim") if claim.get("boundary") == k[name] else None, None))
                    attempts.setdefault(aid, {"status": "open"}).setdefault("allowed_paths", boundary.get("allowed_paths"))
        if claim.get("boundary"):
            boundary = read(claim["boundary"], "dispatch_claim.boundary")
            aid = boundary.get("attempt_id")
            if aid is not None and not isinstance(aid, str):
                unreadable("dispatch_claim.boundary.attempt_id", "Expected a string or null")
                aid = None
            if boundary:
                active_ids.add(aid)
                boundaries.setdefault(canonical_digest(claim["boundary"]), (
                    claim["boundary"], boundary, k["dispatch_claim"], None))
                attempts.setdefault(aid, {"status": "open"}).setdefault("allowed_paths", boundary.get("allowed_paths"))
        for name in ("policy", "intent", "plan_check"):
            if k.get(name):
                read(k[name], name)
        history_refs = k.get("boundary_history", [])
        if isinstance(history_refs, list):
            for pin in history_refs:
                read(pin, "boundary_history")
        else:
            unreadable("boundary_history", "Expected an array")
        children = {}

        def text(value, source):
            if value is not None and not isinstance(value, str):
                unreadable(source, "Expected a string or null")
                return None
            return value

        def child(aid, value):
            key = (text(aid, "attempt_id"), text(value.get("child_id", value.get("id")), "child_id"),
                   text(value.get("tool_call_id", value.get("parent_tool_call_id", value.get("call_id"))), "tool_call_id"))
            # A later start identifies the child of a previously anonymous admission.
            if key[1] is not None:
                for previous in list(children):
                    if previous[0] == key[0] and previous[1] == key[1]:
                        if key[2] is None:
                            key = (key[0], key[1], previous[2])
                        children.pop(previous)
                children.pop((key[0], None, key[2]), None)
            children[key] = {"attempt_id": key[0], "child_id": key[1], "tool_call_id": key[2]}

        def native(active, boundary, claim, retained=None):
            lifecycle, pins = {}, {}
            for phase in ("admitted", "started", "terminal", "vetoed"):
                name = lifecycle_ref(workflow, active, phase)
                try:
                    pin = retained.get({"admitted": "admission", "vetoed": "veto"}.get(phase, phase)) if isinstance(retained, dict) else None
                    if not pin and optional_regular_path(root, name) is not None:
                        pin = {"ref": name, "sha256": digest_bytes(evidence_bytes(root, name))}
                    if pin:
                        pins[phase] = pin
                        lifecycle[phase] = read(pin, name)
                    value = lifecycle.get(phase)
                    contract = {"admitted": "admission", "started": "start", "terminal": "terminal", "vetoed": "veto"}[phase]
                    if value is not None and value.get("contract") != "knowledge-core-native-" + contract + "/v1":
                        unreadable(pin.get("ref", name), "Invalid native lifecycle record")
                        lifecycle[phase] = {}
                except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                    pins.setdefault(phase, {"ref": name})
                    unreadable(name, exc)
            admission, started = lifecycle.get("admitted"), lifecycle.get("started")
            terminal, veto = lifecycle.get("terminal"), lifecycle.get("vetoed")
            # Only an exact observed chain proves this child returned; broken evidence cannot hide it.
            if terminal and not (
                    admission and started
                    and admission.get("workflow_id") == workflow and admission.get("boundary") == active
                    and claim and admission.get("claim") == claim
                    and admission.get("attempt_id") == boundary.get("attempt_id")
                    and started == {"contract": "knowledge-core-native-start/v1", "admission": pins.get("admitted"),
                                    "child_id": started.get("child_id"), "session_sha256": started.get("session_sha256")}
                    and isinstance(started.get("child_id"), str) and started["child_id"].strip()
                    and isinstance(started.get("session_sha256"), str) and SHA.fullmatch(started["session_sha256"])
                    and terminal == {"contract": "knowledge-core-native-terminal/v1", "admission": pins.get("admitted"),
                                     "started": pins.get("started"), "child_id": started["child_id"],
                                     "session_sha256": started["session_sha256"], "status": terminal.get("status")}
                    and terminal.get("status") in ("completed", "failed", "aborted")):
                unreadable(pins["terminal"].get("ref"), "Native terminal differs from observed admission/start")
                lifecycle["terminal"] = {}
            if veto and not (
                    not any(phase in pins for phase in ("admitted", "started", "terminal"))
                    and claim and boundary.get("workflow_id") == workflow
                    and isinstance(boundary.get("attempt_id"), str) and boundary["attempt_id"].strip()
                    and veto == {"contract": "knowledge-core-native-veto/v1", "workflow_id": workflow,
                                 "boundary": active, "claim": claim, "dispatch_id": boundary.get("dispatch_id"),
                                 "role": boundary.get("role"), "state": boundary.get("state"),
                                 "attempt_id": boundary["attempt_id"], "tool_call_id": veto.get("tool_call_id"),
                                 "index": 0, "reason": veto.get("reason")}
                    and type(veto.get("index")) is int
                    and isinstance(veto.get("tool_call_id"), str) and veto["tool_call_id"].strip()
                    and isinstance(veto.get("reason"), str) and veto["reason"].strip()):
                unreadable(pins["vetoed"].get("ref"), "Native veto differs from exact claim or contradicts lifecycle")
                lifecycle["vetoed"] = {}
            return lifecycle

        prefix = core.PREFIX + workflow + "-evidence/"
        for aid, attempt in attempts.items():
            if attempt.get("status") == "open" or aid in active_ids:
                paths = attempt.get("allowed_paths")
                if paths is not None and (not isinstance(paths, list) or any(not isinstance(p, str) for p in paths)):
                    unreadable("attempts." + str(aid) + ".allowed_paths", "Expected paths or null")
                    paths = None
                observations["open_attempts"].append({
                    "attempt_id": text(aid, "attempt_id"), "workspace": text(attempt.get("workspace"), "workspace"),
                    "allowed_paths": paths})
        for active, boundary, claim_pin, retained in boundaries.values():
            if not _pointer_shape(active):
                continue
            lifecycle = native(active, boundary, claim_pin, retained)
            if not lifecycle.get("terminal") and not lifecycle.get("vetoed"):
                admission = lifecycle.get("admitted")
                started = lifecycle.get("started")
                if admission or started:
                    child(boundary.get("attempt_id"), {**(admission or {}), **(started or {})})
        # Markers and immutable delegated reservations may outlive their attempt.
        paths = [root / prefix / name for name in _LIVE_MARKERS]
        try:
            paths += list((root / prefix).glob("core-writer-*.json"))
        except OSError as exc:
            unreadable(prefix, exc)
        for path in paths:
            name = prefix + path.name
            try:
                if path.name.startswith("core-writer-terminal-") or optional_regular_path(root, name) is None:
                    continue
                raw = evidence_bytes(root, name)
                value = read({"ref": name, "sha256": digest_bytes(raw)}, name)
                if not value:
                    unreadable(name, "Invalid child marker record")
                    continue
                aid = value.get("attempt_id")
                if path.name == "core-parent-live.json":
                    active = value.get("boundary")
                    if _pointer_shape(active):
                        boundary = read(active, name + ".boundary")
                        lifecycle = native(active, boundary, value.get("claim"))
                        finished, started = lifecycle.get("terminal"), lifecycle.get("started")
                        if finished:
                            if (value.get("workflow_id") == workflow
                                    and value.get("attempt_id") == boundary.get("attempt_id")
                                    and value.get("id") == started["child_id"]
                                    and value.get("session_sha256") == started["session_sha256"]):
                                continue
                            unreadable(lifecycle_ref(workflow, active, "terminal"), "Native terminal differs from parent marker")
                else:
                    terminal = prefix + "core-writer-terminal-" + digest_bytes(raw) + ".json"
                    if optional_regular_path(root, terminal) is not None:
                        finished = read({"ref": terminal, "sha256": digest_bytes(evidence_bytes(root, terminal))}, terminal)
                        if (finished.get("contract") == "knowledge-core-writer-terminal/v1"
                                and finished.get("status") in ("completed", "aborted", "failed")
                                and finished.get("reservation") == value):
                            continue
                        unreadable(terminal, "Invalid child terminal record")
                child(aid, value)
            except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                unreadable(name, exc)
        observations["unterminated_children"] = list(children.values())
        seen, committed = set(), set()
        head = state.get("operation_head")
        while head is not None:
            if not _pointer_shape(head) or head["ref"] in seen:
                unreadable("operation_head", "Malformed or cyclic operation chain")
                break
            seen.add(head["ref"])
            record = read(head, "operation_head")
            if not record:
                break
            try:
                oid, status = record["request"]["operation_id"], record["status"]
                if (record.get("contract") != "knowledge-operation/v1"
                        or record.get("request_sha256") != _request_digest(record["request"])):
                    raise ValueError("Invalid operation record")
                identity = canonical_digest({key: record["request"][key] for key in ("action", "payload")})
                if _settles_reservation(record):
                    committed.add(identity)
                elif status == "pending" and identity not in committed:
                    result = record["result"]
                    effect = result.get("effect")
                    intent = result.get("plan_publication", result.get("revert", {}))
                    if effect == "reconcile-snapshot":
                        attempt = attempts.get(result.get("attempt_id"), {})
                        intent = {**(attempt.get("workspace_record") or {}), **(attempt.get("snapshot") or {})}
                        intent.setdefault("oid", record["request"].get("payload", {}).get("oid"))
                    if effect in ("plan-publication", "reconcile-snapshot", "revert"):
                        observations["pending_publications"].append({
                            "operation_id": oid, "effect": effect,
                            "target_ref": text(intent.get("target_ref"), "target_ref"),
                            "oid": text(intent.get("oid", intent.get("revert_oid")), "oid")})
            except (KeyError, TypeError, AttributeError, ValueError) as exc:
                unreadable(head["ref"], exc)
            if "previous" not in record:
                unreadable(head["ref"], "Missing previous operation pointer")
                break
            head = record["previous"]
        history = state.get("history")
        if (not isinstance(history, list) or any(not isinstance(h, dict) or h.get("sequence") != i + 1
                or (i and (not isinstance(history[i-1], dict) or history[i-1].get("to_state") != h.get("from_state")))
                for i, h in enumerate(history))):
            unreadable("history", "Invalid transition history")
        previous = {}
        for field in ("approval", "metadata"):
            if not isinstance(state.get(field), dict):
                unreadable(field, "Expected an object")
                if field in state:
                    previous["previous_" + field] = state[field]
        record = store(root, workflow, "cancel", {
            "contract": "knowledge-core-host-cancel/v1", "workflow_id": workflow,
            "from_state": state["current_state"], "history_digest": canonical_digest(history),
            "user_decision_ref": decision, "operation_id": request["operation_id"], **observations, **previous,
            **({"previous_history": history} if not isinstance(history, list) else {})})
        host_cancel(root, state, record)
        result = {"outcome": "cancelled", "delivered": False, "cancel": record, **observations}
        _commit(root, root / ref, state, revision, result)
    return result


def _publish(root, ref, state, request, host):
    require_dispatch(root, "submit", host)
    action, payload, revision = request["action"], request["payload"], request["expected_revision"]
    require_publication(root, ref, revision, action, payload)
    workflow = state["workflow_id"]
    phase = action if action.endswith("-publish") else "activation-publish"
    phase_kind(state, phase)
    from knowledge_native import journal
    journal(root, state)
    # Terminal maintenance (contract terminal-maintenance): receipt-specific accept-as-is only.
    if state["current_state"] in TERMINAL and not (
            action == "successor" and isinstance(payload, dict) and payload.get("kind") == "accept-as-is"):
        raise CheckError("not_authorized", "Terminal workflows allow only maintenance actions")
    from knowledge_recovery import require_unfenced
    if action not in ("request-stop", "recover-parent", "recover-writer", "no-start",
                      "interrupted", "non-delivery") and not (
            action == "reconcile-snapshot" and payload["decision"] == "reject") and not (
            action == "transition-publish" and payload["target"] in ("CANCELLED", "BLOCKED")):
        require_unfenced(root, workflow)
    if action == "bootstrap-publish":
        from knowledge_bootstrap import publish_checked
        return publish_checked(root, ref, revision)
    if action in _DEBT_BLOCKED or (action == "transition-publish" and payload["target"] not in ("CANCELLED", "BLOCKED")):
        k = state["execution"].get("project_knowledge") or {}
        view = core.verified_view(root, state)
        debt = projection.open_debt((a for a, _, _ in _attempts(root, workflow, k)),
                                    projection.resolution_outcomes(k, lambda ref: core.pointer(root, workflow, ref)),
                                    None if view is None else set(view["settled"]))
        # The debt a remediation binds never blocks its own arm or claim; any other debt still does.
        bound = (_remediation(root, state, payload) if action == "arm" and "debt_refs" in payload
                 else _bound_attempts(root, state,
                                     (k.get("outstanding_boundary") or k.get("expected_review"))
                                     if k.get("dispatch_claim") else payload["boundary"])
                 if action == "claim" else set())
        debt = [item for item in debt if item["attempt_id"] not in bound]
        if debt:
            raise CheckError("integrated_debt", "Settle the integration debt of attempt " + debt[0]["attempt_id"] + " first")
    if action == "grant-attempt":
        return _grant(root, ref, state, request)
    if action == "successor":
        return _successor(root, ref, state, request)
    if action in ("claim", "interrupted", "non-delivery", "reconcile-snapshot"):
        target = root / ref
        with state_lock(target, revision):
            if action == "claim":
                result, markers, links = _claim(root, state, request, host)
                _commit(root, target, state, revision, result,
                        facts=_attempt_facts(state, payload, result["attempt_id"], links))
                _release_markers(root, markers)
            else:
                def reserve(name, aid):
                    nonlocal revision
                    if name == "before_ref_cas":
                        # Link the recovery handle before Git can advance its ref.
                        _commit(root, target, state, revision, {"attempt_id": aid, "effect": action}, status="pending")
                        revision = digest_bytes(canonical_bytes(state))
                links, markers = [], []
                if action == "interrupted":
                    result = _interrupt(root, state, payload, host)
                elif action == "non-delivery":
                    result, markers = _non_deliver(root, state, payload)
                else:
                    result, links = _reconcile(root, state, payload, reserve)
                _commit(root, target, state, revision, result,
                        facts=_attempt_facts(state, payload, payload["attempt_id"], links))
                _release_markers(root, markers)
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
        if action in ("request-stop", "recover-parent", "recover-writer"):
            continue
        if action == "no-start" and chain.get("veto"):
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
        if action == "cancel":
            # A new cancel must not depend on the damaged prefix it is closing.
            prior = None
            try:
                for _, record in _records(root, state):
                    if record["request"]["operation_id"] == operation_id:
                        if _request_digest(request) != record["request_sha256"]:
                            raise OperationError("operation_conflict", "Use a new ID for changed content", operation_id)
                        prior = _lookup(root, state, operation_id, request)
                        break
            except OperationError as exc:
                if exc.code == "operation_conflict":
                    raise
            except (CheckError, OSError, ValueError, TypeError, KeyError, AttributeError):
                pass
            if prior:
                return prior
        else:
            if lifecycle_kind(state, bootstrap=True) != "core":
                raise OperationError("not_authorized", "Only delivery workflows can publish")
            try:
                prior = _lookup(root, state, operation_id, request)
            except CheckError as exc:
                raise _corrupt_control(root, state, operation_id, expected_revision, actual) or exc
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
        if action == "cancel":
            token = _REQUEST.set(request)
            try:
                try:
                    _cancel(root, ref, state, request, host)
                except (CheckError, OSError, ValueError) as exc:
                    _, current, observed = _load(root, workflow_id)
                    if observed != actual:
                        committed = _lookup(root, current, operation_id, request)
                        if committed:
                            return committed
                    code = "stale_revision" if isinstance(exc, StateConflictError) else getattr(exc, "code", "invalid_request")
                    raise OperationError(code, str(exc), operation_id, expected_revision, observed) from exc
                _, current, _ = _load(root, workflow_id)
                return _lookup(root, current, operation_id, request)
            finally:
                _REQUEST.reset(token)
        pending = _pending_integration(root, state)
        plan_recovery = pending and pending["result"].get("effect") == "plan-publication"
        if pending and (
                action != pending["request"]["action"] or payload != pending["request"]["payload"]):
            raise OperationError("plan_publication_pending" if plan_recovery else "integration_pending",
                                 "Reconcile the exact pending Git publication first", operation_id,
                                 expected_revision, actual)
        if action in ("arm", "review-arm", "claim"):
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
                error = OperationError(code, str(exc), operation_id, expected_revision, observed, getattr(exc, "details", None))
                if code == "evidence_unusable":
                    corrupt = _corrupt_control(root, current, operation_id, expected_revision, observed)
                    error = corrupt or error
                    code = error.code
                if plan_recovery:
                    raise OperationError("plan_publication_pending", str(exc), operation_id, expected_revision, observed) from exc
                # A remediation arm is a user-decision command too: its refusal stays receipt-free.
                # A terminal workflow admits only maintenance, so any refusal there leaves it byte-identical.
                if (action not in _UNRECEIPTED_REFUSALS and code not in _UNRECEIPTED_CODES
                        and not (action == "arm" and "debt_refs" in payload)
                        and current["current_state"] not in TERMINAL
                        and observed == actual
                        and (current["execution"].get("project_knowledge") or {}).get("policy")):
                    with state_lock(root / ref, actual):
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
                with state_lock(root / ref, observed):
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
        if lifecycle_kind(state, bootstrap=True) != "core":
            raise OperationError("not_authorized", "Only delivery workflows can delegate a writer")
        with state_lock(root / ref, revision):
            return _writer_event(root, state, params, host)


def _writer_event(root, state, params, host):
    require_dispatch(root, "delegated-writer", host)
    workflow, aid, status = params["workflow_id"], params["attempt_id"], params["status"]
    if state["current_state"] in TERMINAL:
        return {"late": True}
    k = state["execution"]["project_knowledge"]
    if aid in k.get("attempts", {}):
        original = core.pointer(root, workflow, k["attempts"][aid])
        if original.get("delivery") == "not_delivered" and original["status"] != "interrupted":
            return {"late": True}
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
        core.worktree.retain_exact(root, live, canonical_bytes(value), state=state)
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
    with state_lock(target, revision):
        _, state, _ = _load(root, workflow)
        if state["current_state"] in TERMINAL:
            if event.get("status") in ("admitted", "vetoed"):
                raise CheckError("not_authorized", "A terminal workflow cannot launch a child")
            return {"late": True}
        if lifecycle_kind(state, bootstrap=True) != "core":
            raise OperationError("not_authorized", "Only delivery workflows can admit a child")
        k = state["execution"]["project_knowledge"]
        selected = next((row for row in _attempts(root, workflow, k) if row[0]["attempt_id"] == attempt_id), None)
        if selected is None:
            raise CheckError("invalid_attempt", "No matching native reservation")
        attempt, boundary, chain = selected
        call = event.get("tool_call_id")
        status = event.get("status")
        if attempt.get("delivery") == "not_delivered" and attempt["status"] != "interrupted":
            if status in ("admitted", "vetoed"):
                raise CheckError("not_authorized", "A retired reservation cannot launch a child")
            return {"late": True}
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
            active, _, claim, _ = core.worktree._native_claim(root, workflow, state, k, attempt_id)
            if (attempt["claim"] != claim or attempt["boundary"] != active
                    or state["current_state"] != attempt["phase"] or state["active_agent"] != attempt["role"]
                    or state["status"] != "running"):
                raise CheckError("not_authorized", "Recheck the current approved claim before spawn")
            _, intent, _ = core.context(root, state)
            core._live_authority(root, state, intent, boundary=boundary, refusal="Attempt approval changed")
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
            # An interrupted attempt records callbacks as evidence only.
            retired = attempt["status"] == "interrupted"
            if retired and not start:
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
            if retired:
                pin = store(root, workflow, "late-event", {"attempt_id": attempt_id, "claim": attempt["claim"], "event": value})
                if pin not in attempt["late_events"]:
                    attempt["late_events"].append(pin)
                    _save_attempt(root, k, attempt)
                    _commit(root, target, state, revision, {}, native=_native_facts("late", pin, k, attempt_id))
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
        if phase == "terminal" and workspace and not chain.get("terminal"):
            # The infrastructure exemption is retired; a terminal never carries one.
            snapshot.begin_terminal(root, workspace, pin, None)
        core.worktree.retain_exact(root, name, raw)
        if phase == "started" and attempt["role"] in ("implementer", "code_reviewer"):
            marker = core.worktree._parent_record(state, attempt_id, attempt["boundary"], attempt["claim"], child, call)
            parent_ref = core.PREFIX + workflow + "-evidence/core-parent-live.json"
            ignored_runtime_ref(root, workflow, parent_ref)
            core.worktree.retain_exact(root, parent_ref, canonical_bytes(marker), state=state)
        if phase == "vetoed":
            attempt.update(status="rejected", disposition={"disposition": "not_started"})
            _save_attempt(root, k, attempt)
            _commit(root, target, state, revision, {}, native=_native_facts("vetoed", pin, k, attempt_id))
            if attempt["workspace_record"]:
                snapshot.retire(root, attempt["workspace_record"], "rejected")
        if phase == "terminal" and attempt["status"] == "open" and not attempt.get("native_lifecycle"):
            attempt["native_lifecycle"] = inspect_lifecycle(root, workflow, attempt["boundary"], boundary, attempt["claim"])
            if workspace:
                if chain.get("terminal"):
                    frozen, _ = snapshot.terminal_snapshot(root, workspace, pin, recover=True)
                    if not frozen:
                        raise CheckError("invalid_attempt", "Inspect and reject the terminal without a snapshot")
                else:
                    frozen = snapshot.freeze(root, workspace, terminal=pin)["snapshot"]
                attempt["snapshot"] = frozen
            else:
                # A terminal read-only invocation has no Git delta to integrate.
                attempt.update(status="integrated", disposition={"disposition": "no_delta"})
            _save_attempt(root, k, attempt)
            _commit(root, target, state, revision, {}, native=_native_facts("terminal", pin, k, attempt_id))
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
    knowledge = state["execution"].get("project_knowledge")
    if isinstance(knowledge, dict):
        # Pin the budget and start the publication log before any policy exists.
        knowledge.update(projection.envelope(projection.configured_slot_attempts(root)))
    ref = core.PREFIX + workflow + ".json"
    ignored_runtime_ref(root, workflow, ref)
    verify_initial(root, ref, state)
    target = root / ref
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = canonical_bytes(state)
    # Different workflow IDs must serialize the checkout scan and publication together.
    with _exclusive(target.parent / ".workflow-create"):
        inventory = knowledge_inventory.inventory(root)
        if inventory["warnings"]:
            raise OperationError("operation_conflict", " ".join(
                f"Move {name} out of .agents/orchestration/runtime/ before creating a workflow."
                for name in inventory["warnings"]))
        for row in inventory["workflows"]:
            if not row["settled"]:
                raise OperationError("operation_conflict", f"Workflow {row['file']} occupies this checkout")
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
    with publication_guard(root / ref):
        _, state, _ = _load(root, workflow)
        if state["current_state"] in TERMINAL and not (
                not decision and set(params) == {"workflow_id", "name_hint", "content_text"}):
            raise OperationError("not_authorized", "Terminal workflow evidence is closed")
        if decision:
            if lifecycle_kind(state, bootstrap=True) != "core":
                raise OperationError("not_authorized", "Operator recovery requires a delivery workflow")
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


def _tester_stage(root, params, *, host):
    """Reuse the stage parser, pinning the checkout and keeping stdout framed."""
    require_dispatch(root, "tester-stage", host)
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO
    import tester_stage
    argv = params.get("argv") if isinstance(params, dict) else None
    if (not isinstance(argv, list) or set(params) != {"argv"} or not argv
            or argv[0] not in ("open", "close", "skip-unit")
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
        phase_kind(state, "activation-publish")
        from knowledge_recovery import require_unfenced
        if _pending_integration(root, state):
            raise OperationError("integration_pending", "Reconcile the exact pending snapshot before tester stage")
        require_unfenced(root, args.workflow_id)
        if any(attempt["status"] == "open"
               for attempt, _, _ in _attempts(root, args.workflow_id, state["execution"]["project_knowledge"])):
            raise OperationError("slot_busy", "Reconcile the current invocation before updating tester stage")
        code = tester_stage.run_host_stage(args, host, revision, argv)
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
                except (CheckError, OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                    response = _failure(exc)
                print(json.dumps(response), flush=True)
        return 0
    except (CheckError, OSError, ValueError) as exc:
        print(json.dumps(_failure(exc)), flush=True)
        return 2
