"""Independent staged core lifecycle evidence and exact-boundary recovery checks.

These receipts are emitted by the cooperating host hook, not an OS-level
attestation. Missing start/terminal never proves a no-start or an actual return.
"""
from __future__ import annotations

import re
from check_knowledge_targets import (CheckError, digest_bytes, evidence_bytes,
    ignored_runtime_ref, optional_regular_path, strict_json)

PREFIX = ".agents/orchestration/runtime/"
SHA = re.compile(r"^[0-9a-f]{64}$")


def reject(message):
    raise CheckError("core_lifecycle_invalid", message)


def read_record(root, workflow, ref, *, historical=False):
    if not historical:
        ignored_runtime_ref(root, workflow, ref)
    if optional_regular_path(root, ref) is None:
        return None, None
    raw = evidence_bytes(root, ref)
    return {"ref": ref, "sha256": digest_bytes(raw)}, strict_json(raw, ref, "core_lifecycle_invalid")


def lifecycle_ref(workflow, boundary, phase):
    if not SHA.fullmatch(boundary.get("sha256", "")) or phase not in ("admitted","started","terminal","vetoed"):
        reject("Invalid lifecycle boundary identity")
    return f"{PREFIX}{workflow}-evidence/core-lifecycle-{boundary['sha256']}-{phase}.json"


def historical_owner(boundary, *, historical):
    """Only immutable pre-cutover records use the original owner digest, never live admission."""
    if historical and "attempt_id" not in boundary and "native_owner" in boundary:
        owner = boundary["native_owner"]
        if not isinstance(owner, str) or not SHA.fullmatch(owner):
            reject("Invalid historical native owner")
        return owner
    return None


def inspect_lifecycle(root, workflow, active, boundary, claim, *, historical=False):
    admission, av = read_record(root,workflow,lifecycle_ref(workflow,active,"admitted"),historical=historical)
    start, sv = read_record(root,workflow,lifecycle_ref(workflow,active,"started"),historical=historical)
    terminal, tv = read_record(root,workflow,lifecycle_ref(workflow,active,"terminal"),historical=historical)
    veto, vv = read_record(root,workflow,lifecycle_ref(workflow,active,"vetoed"),historical=historical)
    attempt = boundary.get("attempt_id")
    owner = historical_owner(boundary, historical=historical)
    if (admission or veto) and (boundary.get("workflow_id") != workflow or
                                (owner is None and (not isinstance(attempt, str) or not attempt.strip()))):
        reject("Native invocation requires the original workflow and attempt")
    identity = {"owner": owner} if owner else {"attempt_id": attempt}
    if veto is not None:
        if admission or start or terminal or not claim or not isinstance(vv,dict):
            reject("Native veto contradicts actual admission/start/terminal")
        if (vv != {"contract":"knowledge-core-native-veto/v1","workflow_id":workflow,
                   "boundary":active,"claim":claim,"dispatch_id":boundary["dispatch_id"],
                   "role":boundary["role"],"state":boundary["state"],**identity,
                   "tool_call_id":vv.get("tool_call_id"),"index":0,"reason":vv.get("reason")}
                or type(vv["index"]) is not int
                or not isinstance(vv.get("tool_call_id"),str) or not vv["tool_call_id"].strip()
                or not isinstance(vv.get("reason"),str) or not vv["reason"].strip()):
            reject("Native veto differs from exact claim or attempt")
        return {"status":"vetoed","veto":veto}
    if admission is None:
        if start or terminal:
            reject("Orphan native lifecycle evidence")
        return {"status":"unknown" if claim else "unclaimed"}
    if not isinstance(av,dict):
        reject("Invalid native admission record")
    if (not claim or av != {"contract":"knowledge-core-native-admission/v1",
            "workflow_id":workflow,"boundary":active,"claim":claim,
            "dispatch_id":boundary["dispatch_id"],"role":boundary["role"],"state":boundary["state"],
            **identity,"tool_call_id":av.get("tool_call_id"),"index":0}
            or type(av["index"]) is not int
            or not isinstance(av.get("tool_call_id"),str) or not av["tool_call_id"].strip()):
        reject("Native admission differs from exact claim or attempt")
    result={"status":"admitted","admission":admission}
    if start is None:
        if terminal:
            reject("Terminal evidence without actual start")
        return result
    if not isinstance(sv,dict):
        reject("Invalid native start record")
    if (sv != {"contract":"knowledge-core-native-start/v1","admission":admission,
               "child_id":sv.get("child_id"),"session_sha256":sv.get("session_sha256")}
            or not isinstance(sv.get("child_id"),str) or not sv["child_id"].strip()
            or not SHA.fullmatch(sv.get("session_sha256",""))):
        reject("Invalid native start identity")
    result.update(status="started",started=start)
    if terminal is None:
        return result
    if not isinstance(tv,dict):
        reject("Invalid native terminal record")
    if (tv != {"contract":"knowledge-core-native-terminal/v1","admission":admission,"started":start,
              "child_id":sv["child_id"],"session_sha256":sv["session_sha256"],"status":tv.get("status")}
            or tv["status"] not in ("completed","failed","aborted")):
        reject("Native terminal differs from started child")
    result.update(status=tv["status"],terminal=terminal)
    return result


def for_resolution(root, workflow, active, boundary, claim):
    chain=inspect_lifecycle(root,workflow,active,boundary,claim)
    if chain["status"] not in ("completed","failed","aborted"):
        reject("Actual native terminal lifecycle is not established; retain claim")
    return chain


def verify_retained(root, workflow, active, boundary, claim, expected, *, historical=False):
    chain=inspect_lifecycle(root,workflow,active,boundary,claim,historical=historical)
    if expected!=chain or chain["status"] not in ("completed","failed","aborted","vetoed"):
        reject("Retained native lifecycle differs from committed resolution")
