"""Inspect one recorded revision even when the recovery runtime cannot import.

Never dereference evidence or infer writer liveness or authority from the snapshot.
"""

import hashlib
import json
from pathlib import Path
import re
import stat
import sys


RUNTIME = ".agents/orchestration/runtime"
BOUNDARIES = ("outstanding_boundary", "expected_review")
SAFETY = {
    "writer_state": "not_assessed",
    "authority": "none",
    "transition_authorized": False,
    "guidance": (
        "Inspect and reconcile; try full core-recovery-status if available. "
        "Involve an operator to establish cessation or isolate. "
        "No dispatch, retry, release, transition or binding bypass."
    ),
}


def safe_component(name: str) -> bool:
    return (len(name) <= 250 and not name.endswith(".")
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) is not None
            and not re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", name.partition(".")[0].upper()))


def read_snapshot(workflow_id: str) -> bytes | None:
    # The checkout root is trusted. Check each descendant before descent; this
    # assumes cooperative publication, not hostile replacement during inspection.
    target = Path(RUNTIME) / f"{workflow_id}.json"
    path = Path()
    for part in target.parts:
        path /= part
        entry = path.lstat()
        expected_kind = stat.S_ISREG if path == target else stat.S_ISDIR
        if (not expected_kind(entry.st_mode)
                or getattr(entry, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)):
            return None
    return target.read_bytes()


def unique_object(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError("nonstandard constant")


def safe_pointer(value: object, prefix: str) -> dict | None:
    if not isinstance(value, dict) or value.keys() != {"ref", "sha256"}:
        return None
    ref, digest = value["ref"], value["sha256"]
    if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not isinstance(ref, str) or len(ref) > 1024
            or not ref.startswith(prefix) or not ref.endswith(".json")
            or not all(safe_component(part) for part in ref[len(prefix):].split("/"))):
        return None
    return value


def recorded_facts(state: dict) -> dict:
    workflow_id = state["workflow_id"]
    stage, status = state.get("current_state"), state.get("status")
    execution = state.get("execution")
    knowledge = execution.get("project_knowledge") if isinstance(execution, dict) else None
    if not isinstance(knowledge, dict):
        knowledge = {}

    prefix = f"{RUNTIME}/{workflow_id}-evidence/"
    pointers = {key: safe_pointer(knowledge.get(key), prefix) for key in (*BOUNDARIES, "dispatch_claim")}
    # Compare before discarding any slots: three observations may share one ref.
    digests = {}
    for pointer in pointers.values():
        if pointer:
            ref, digest = pointer["ref"], pointer["sha256"]
            if digests.setdefault(ref, digest) != digest:
                digests[ref] = None
    for key, pointer in pointers.items():
        if pointer and digests[pointer["ref"]] is None:
            pointers[key] = None

    # A malformed non-null sibling still prevents selecting a boundary.
    active = None
    for key, sibling in (BOUNDARIES, BOUNDARIES[::-1]):
        if pointers[key] and knowledge.get(sibling) is None:
            active = key
    return {
        "workflow_id": workflow_id,
        "current_state": stage if isinstance(stage, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,127}", stage) else None,
        "status": status if status in ("running", "blocked", "completed", "deferred", "cancelled") else None,
        **pointers,
        "active_boundary": active,
        "dispatch_id": None,
    }


def refuse(code: str) -> int:
    print(json.dumps({**SAFETY, "outcome": "refused", "code": code}))
    return 2


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] != "--workflow-id":
        return refuse("usage")
    workflow_id = sys.argv[2]
    if not safe_component(workflow_id):
        return refuse("unsafe_id")
    try:
        data = read_snapshot(workflow_id)
    except OSError:
        return refuse("state_unavailable")
    if data is None:
        return refuse("unsafe_path")
    try:
        state = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_object,
                           parse_constant=reject_constant)
    except (ValueError, RecursionError, OverflowError):
        return refuse("invalid_state")
    if not isinstance(state, dict):
        return refuse("invalid_state")
    if state.get("workflow_id") != workflow_id:
        return refuse("identity_mismatch")
    print(json.dumps({
        **SAFETY,
        "outcome": "recorded_snapshot",
        "state_sha256": hashlib.sha256(data).hexdigest(),
        "recorded": recorded_facts(state),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
