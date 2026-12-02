"""Independent staged core lifecycle evidence and exact-boundary recovery checks.

These receipts are emitted by the cooperating OMP hook, not an OS-level
attestation. Missing start/terminal never proves a no-start. An unbound staged
fixture may exercise ordinary resolution without native execution; installed
bound workflows must provide the native chain.
"""
from __future__ import annotations

import re
from check_knowledge_targets import (CheckError, digest_bytes, evidence_bytes,
    ignored_runtime_ref, optional_regular_path, strict_json, tracked_exact, git, require_git_root)

PREFIX = ".agents/orchestration/runtime/"
BINDING = PREFIX + ".knowledge-core-session-binding.json"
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


def binding_ref(root, workflow):
    ref=f"{PREFIX}{workflow}-evidence/core-session-binding.json"
    return ref if optional_regular_path(root,ref) is not None else BINDING


def current_binding(root, workflow, *, raw=False):
    ref=binding_ref(root,workflow)
    target = optional_regular_path(root,ref)
    if target is None:
        return None
    require_git_root(root)
    if tracked_exact(root,ref) or git(root,"check-ignore","-q","--",ref,allowed=(0,1)).returncode:
        reject("Core binding must be ignored and untracked")
    record = strict_json(evidence_bytes(root,ref),ref,"core_lifecycle_invalid")
    if record.get("workflow_id") != workflow:
        return None
    from knowledge_worktree import same_directory
    if (record.get("contract") != "knowledge-core-session-binding/v1"
            or record.get("state_ref") != f"{PREFIX}{workflow}.json"
            or not same_directory(record.get("workspace"), str(root.resolve()))
            or not SHA.fullmatch(record.get("session_sha256",""))):
        reject("Foreign or invalid durable core session binding")
    if not raw:
        state=strict_json(evidence_bytes(root,record["state_ref"]),record["state_ref"],"core_lifecycle_invalid")
        k=state.get("execution",{}).get("project_knowledge",{})
        if k.get("recovery_authority") or k.get("owner_transfers"):
            from knowledge_owner_recovery import effective_owner
            record={**record,"session_sha256":effective_owner(root,workflow,k,record)}
    return record


def inspect_lifecycle(root, workflow, active, boundary, claim, *, historical=False, owner=None):
    admission, av = read_record(root,workflow,lifecycle_ref(workflow,active,"admitted"),historical=historical)
    start, sv = read_record(root,workflow,lifecycle_ref(workflow,active,"started"),historical=historical)
    terminal, tv = read_record(root,workflow,lifecycle_ref(workflow,active,"terminal"),historical=historical)
    veto, vv = read_record(root,workflow,lifecycle_ref(workflow,active,"vetoed"),historical=historical)
    if veto is not None:
        if admission or start or terminal or not claim or not isinstance(vv,dict):
            reject("Native veto contradicts actual admission/start/terminal")
        if (vv != {"contract":"knowledge-core-native-veto/v1","workflow_id":workflow,
                   "boundary":active,"claim":claim,"dispatch_id":boundary["dispatch_id"],
                   "role":boundary["role"],"state":boundary["state"],"owner":vv.get("owner"),
                   "tool_call_id":vv.get("tool_call_id"),"index":0,"reason":vv.get("reason")}
                or not SHA.fullmatch(vv.get("owner",""))
                or (owner is not None and vv["owner"] != owner)
                or not isinstance(vv.get("tool_call_id"),str) or not vv["tool_call_id"].strip()
                or not isinstance(vv.get("reason"),str) or not vv["reason"].strip()):
            reject("Native veto differs from exact claim or owner")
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
            "owner":av.get("owner"),"tool_call_id":av.get("tool_call_id"),"index":0}
            or not SHA.fullmatch(av.get("owner",""))
            or (owner is not None and av["owner"] != owner)
            or not isinstance(av.get("tool_call_id"),str) or not av["tool_call_id"].strip()):
        reject("Native admission differs from exact claim or owner")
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
    binding = current_binding(root, workflow)
    owner = boundary.get("native_owner") or (binding["session_sha256"] if binding else None)
    chain=inspect_lifecycle(root,workflow,active,boundary,claim,owner=owner)
    if not binding and owner is None and chain["status"]=="unknown":
        return None  # unbound staged fixtures are not installed certification
    if chain["status"] not in ("completed","failed","aborted"):
        reject("Actual native terminal lifecycle is not established; retain claim")
    return chain


def verify_retained(root, workflow, active, boundary, claim, expected, *, historical=False):
    if expected is None:
        return
    chain=inspect_lifecycle(root,workflow,active,boundary,claim,historical=historical)
    if expected!=chain or chain["status"] not in ("completed","failed","aborted","vetoed"):
        reject("Retained native lifecycle differs from committed resolution")
