#!/usr/bin/env python3
"""Validate two sibling PRE tester dispatch envelopes against actual workspace files.

This is a read-only preflight. It cannot attest that a provider actually spawned
concurrent testers, that an evidence reference is authentic, or that Stage 4
integration succeeded; orchestrator must verify those separately.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
from typing import Any

from validate_pre_partition_proposal import validate as validate_plan


def _relative(value: Any) -> bool:
    if not isinstance(value, str) or not value or "\\" in value:
        return False
    part = PurePosixPath(value)
    return (not part.is_absolute() and
            all(p not in {"", ".", ".."} for p in value.split("/")) and
            value == part.as_posix())


def _inventory(root: Path) -> dict[str, tuple[str, tuple[int, int]]]:
    """Hash all non-Git regular files. Fail closed on links/special files."""
    found: dict[str, tuple[str, tuple[int, int]]] = {}
    if not root.is_dir() or root.is_symlink():
        raise ValueError("workspace missing or is a symlink")
    for directory, subdirs, files in os.walk(root, followlinks=False):
        d = Path(directory)
        subdirs[:] = [name for name in subdirs if name != ".git"]
        for name in subdirs:
            target = d / name
            if target.is_symlink():
                raise ValueError(f"symlinked directory: {target}")
        for name in files:
            if name == ".git":
                continue
            target = d / name
            if target.is_symlink() or not target.is_file():
                raise ValueError(f"symlink or special source file: {target}")
            key = target.relative_to(root).as_posix()
            stat = target.stat()
            found[key] = (hashlib.sha256(target.read_bytes()).hexdigest(),
                          (stat.st_dev, stat.st_ino))
    return found


def _prefix_overlap(a: str, b: str) -> bool:
    left, right = a.rstrip("/"), b.rstrip("/")
    return left == right or left.startswith(right + "/") or right.startswith(left + "/")


def validate(plan: Any, policy: Any, dispatch: Any) -> dict[str, Any]:
    errors: list[str] = []
    response = {"status": "sequential_fallback", "preflight_passed": False,
                "dispatch_authorized": False, "errors": errors}
    if not all(isinstance(x, dict) for x in (plan, policy, dispatch)):
        errors.append("plan, policy and dispatch must be JSON objects")
        return response
    normalized, plan_errors = validate_plan(plan)
    # Proposal errors are not a runtime grant. An adjusted partition is accepted
    # only when its effective assignments are frozen in the Stage 2 candidate.
    if any("invalid pre_obligation_id" in x or "duplicate obligation ID" in x
           or "requires nonempty requirement_or_case_ids" in x
           for x in plan_errors):
        errors.append("invalid normalized obligations")
    if policy.get("status") != "two_partition_candidate":
        errors.append("Stage 2 policy is not a two_partition_candidate")
    if policy.get("dispatch_authorized") is not False or policy.get("scope_modified") is not False:
        errors.append("Stage 2 policy must be non-authorizing and scope-preserving")
    expected_ids = {item["obligation_id"] for item in normalized.get("obligations", [])}
    partitions = policy.get("effective_partitions")
    if not isinstance(partitions, list) or len(partitions) != 2:
        errors.append("policy requires exactly two effective partitions")
        partitions = []
    partition_owner: dict[str, str] = {}
    for part in partitions:
        if not isinstance(part, dict) or not isinstance(part.get("id"), str):
            errors.append("invalid effective partition")
            continue
        ids = part.get("obligation_ids")
        if not isinstance(ids, list) or not ids:
            errors.append("empty effective partition")
            continue
        for oid in ids:
            if oid in partition_owner:
                errors.append(f"duplicate obligation ownership: {oid}")
            if oid not in expected_ids:
                errors.append(f"unapproved obligation: {oid}")
            partition_owner[oid] = part["id"]
    if set(partition_owner) != expected_ids:
        errors.append("effective partition coverage mismatch")

    snapshot = dispatch.get("source_snapshot")
    if not isinstance(snapshot, dict) or snapshot.get("complete") is not True:
        errors.append("complete source/test inventory required")
        snapshot = {}
    fingerprint = normalized.get("mapping_fingerprint")
    if policy.get("plan_fingerprint") != fingerprint or dispatch.get("plan_fingerprint") != fingerprint:
        errors.append("stale or mismatched approved mapping fingerprint")
    snapshot_id = snapshot.get("fingerprint")
    if not isinstance(snapshot_id, str) or not snapshot_id or (
        policy.get("source_snapshot_fingerprint") != snapshot_id
        or dispatch.get("source_snapshot_fingerprint") != snapshot_id
    ):
        errors.append("source/test snapshot fingerprint mismatch")
    if (dispatch.get("phase") != "PRE_IMPLEMENT_TESTING" or
        dispatch.get("source_state") not in ("implementation", "remediation")):
        errors.append("invalid PRE phase/source_state")
    for field in ("workflow_id", "approved_scope_ref", "verification_plan_ref",
                  "pre_test_execution_plan_ref"):
        if not isinstance(dispatch.get(field), str) or not dispatch[field]:
            errors.append(f"missing {field}")
    if dispatch.get("partition_revision") != policy.get("partition_revision"):
        errors.append("stale partition revision")

    files = snapshot.get("files")
    expected: dict[str, str] = {}
    if not isinstance(files, list) or not files:
        errors.append("nonempty complete file inventory required")
        files = []
    for item in files:
        if not isinstance(item, dict):
            errors.append("invalid inventory entry")
            continue
        path, sha, origin = item.get("path"), item.get("sha256"), item.get("origin")
        if not _relative(path) or path == ".git" or path.startswith(".git/"):
            errors.append(f"unsafe inventory path: {path}")
            continue
        if path in expected:
            errors.append(f"duplicate inventory path: {path}")
        if not isinstance(sha, str) or len(sha) != 64 or any(x not in "0123456789abcdef" for x in sha):
            errors.append(f"invalid inventory sha256: {path}")
            continue
        if origin not in {"tracked", "modified", "untracked"}:
            errors.append(f"missing tracked/modified/untracked origin: {path}")
        expected[path] = sha
    if snapshot.get("includes_preexisting_changes") is not True or snapshot.get("untracked_inventory_complete") is not True:
        errors.append("pre-existing modified/untracked state not proved complete")
    if files:
        canonical = json.dumps(sorted(
            [{"path": it["path"], "sha256": it["sha256"], "origin": it["origin"]}
             for it in files if isinstance(it, dict) and
             isinstance(it.get("path"), str) and
             isinstance(it.get("sha256"), str) and
             isinstance(it.get("origin"), str)], key=lambda it: it["path"]),
            sort_keys=True, separators=(",", ":"))
        if snapshot_id != hashlib.sha256(canonical.encode()).hexdigest():
            errors.append("source/test snapshot fingerprint does not match manifest content")
    approved_paths = dispatch.get("approved_test_paths")
    if not isinstance(approved_paths, list) or not approved_paths or any(not _relative(p) for p in approved_paths):
        errors.append("explicit approved_test_paths required")
        approved_paths = []

    workers = dispatch.get("workers")
    if not isinstance(workers, list) or len(workers) != 2:
        errors.append("exactly two sibling tester workers required")
        workers = []
    roots: list[Path] = []
    worker_ids: set[str] = set()
    partition_ids: set[str] = set()
    partial_paths: set[str] = set()
    claims: dict[str, list[tuple[str, str, str | None]]] = {}
    declared_writes: list[tuple[str, str]] = []
    inventories: list[dict[str, tuple[str, tuple[int, int]]]] = []
    for worker in workers:
        if not isinstance(worker, dict):
            errors.append("malformed worker entry")
            continue
        wid, pid = worker.get("worker_id"), worker.get("partition_id")
        if not isinstance(wid, str) or not wid or wid in worker_ids:
            errors.append("worker IDs must be nonempty and unique")
        if not isinstance(pid, str) or not pid or pid in partition_ids:
            errors.append("partition IDs must be distinct")
        if isinstance(wid, str):
            worker_ids.add(wid)
        if isinstance(pid, str):
            partition_ids.add(pid)
        if worker.get("agent_type") != "tester" or worker.get("profile") != "pre_partition_worker":
            errors.append("only sibling canonical tester / pre_partition_worker allowed")
        if worker.get("parent_state") != "PRE_IMPLEMENT_TESTING":
            errors.append("worker must be direct PRE child of orchestrator")
        if worker.get("source_state") != dispatch.get("source_state"):
            errors.append("PRE source mismatch")
        if worker.get("pre_test_execution_plan_ref") != dispatch.get("pre_test_execution_plan_ref"):
            errors.append("worker PRE plan reference mismatch")
        ids = worker.get("obligation_ids")
        assigned = [x for x in partitions if isinstance(x, dict) and x.get("id") == pid]
        if len(assigned) != 1 or not isinstance(ids, list) or sorted(ids) != sorted(assigned[0].get("obligation_ids", [])):
            errors.append(f"worker {wid} obligation ownership mismatch")
        boundary = worker.get("mutation_boundary", {})
        if (not isinstance(boundary, dict) or boundary.get("ownership") != "test_only"
            or boundary.get("write_intent") != "test_artifacts"
            or boundary.get("baseline_required") is not True
            or boundary.get("approved_scope_ref") != dispatch.get("approved_scope_ref")
            or not isinstance(boundary.get("workspace_baseline_ref"), str)
            or not boundary.get("workspace_baseline_ref")):
            errors.append(f"worker {wid} missing test_only baseline/approval")
            boundary = {}
        allowed = boundary.get("allowed_test_paths")
        if not isinstance(allowed, list) or not allowed:
            errors.append(f"worker {wid} requires explicit test artifact paths")
            allowed = []
        for path in allowed:
            if not _relative(path):
                errors.append(f"unsafe allowed test path: {path}")
            elif not any(path == approved or path.startswith(approved.rstrip("/") + "/") for approved in approved_paths):
                errors.append(f"out-of-scope allowed test path: {path}")
            else:
                declared_writes.append((str(wid), path))
        outputs = worker.get("partial_outputs", {})
        if not isinstance(outputs, dict):
            outputs = {}
        for field in ("manifest_ref", "report_ref"):
            value = outputs.get(field)
            if not isinstance(value, str) or not value or value in partial_paths:
                errors.append(f"non-unique/missing partial output: {wid}/{field}")
            else:
                partial_paths.add(value)
        gate = worker.get("context_gate", {})
        if (not isinstance(gate, dict) or gate.get("required") is not True
            or gate.get("inherit_parent_gate") is not False
            or gate.get("receipt_required") is not True):
            errors.append(f"worker {wid} missing independent context gate")
        if worker.get("source_snapshot_fingerprint") != snapshot_id:
            errors.append(f"worker {wid} snapshot identity mismatch")
        root_text = worker.get("workspace_root")
        if not isinstance(root_text, str) or not Path(root_text).is_absolute():
            errors.append(f"worker {wid} requires absolute workspace_root")
            continue
        if Path(root_text).is_symlink():
            errors.append(f"worker {wid} root cannot be a symlink")
        root = Path(root_text).resolve()
        roots.append(root)
        if gate.get("repository_root") != str(root):
            errors.append(f"worker {wid} context gate repository_root mismatch")
        try:
            inventory = _inventory(root)
            inventories.append(inventory)
            if {k: v[0] for k, v in inventory.items()} != expected:
                errors.append(f"worker {wid} actual workspace snapshot diverges from declared inventory")
        except (ValueError, OSError) as e:
            errors.append(f"worker {wid} workspace invalid: {e}")
        resources = worker.get("resources")
        if not isinstance(resources, list):
            errors.append(f"worker {wid} requires resource inventory")
            resources = []
        for item in resources:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item.get("id"):
                errors.append(f"worker {wid} invalid resource claim")
                continue
            if item.get("access") not in {"read_only", "mutable"}:
                errors.append(f"worker {wid} invalid resource access")
            claims.setdefault(item["id"], []).append((str(wid), item.get("access"), item.get("isolation_ref")))
        if worker.get("resource_inventory_complete") is not True:
            errors.append(f"worker {wid} resource inventory incomplete")

    if len(roots) == 2 and (roots[0] == roots[1] or roots[0] in roots[1].parents or roots[1] in roots[0].parents):
        errors.append("worker workspace roots overlap")
    if len(inventories) == 2:
        first_inodes = {entry[1] for entry in inventories[0].values()}
        for path, entry in inventories[1].items():
            if entry[1] in first_inodes:
                errors.append(f"workspaces share hardlinked file inode: {path}")
    for i, (w1, p1) in enumerate(declared_writes):
        for w2, p2 in declared_writes[i+1:]:
            if w1 != w2 and _prefix_overlap(p1, p2):
                errors.append(f"cross-partition test write path overlap: {p1} vs {p2}")
    for resource, items in claims.items():
        if len(items) > 1 and any(access != "read_only" for _, access, _ in items):
            refs = [namespace for _, _, namespace in items]
            if any(not isinstance(ns, str) or not ns for ns in refs) or len(set(refs)) != len(refs):
                errors.append(f"shared mutable resource without independent namespaces: {resource}")

    source_text = dispatch.get("source_root")
    if not isinstance(source_text, str) or not Path(source_text).is_absolute():
        errors.append("absolute original source_root required")
    else:
        if Path(source_text).is_symlink():
            errors.append("original source root cannot be a symlink")
        source = Path(source_text).resolve()
        if source in roots or any(source in root.parents or root in source.parents for root in roots):
            errors.append("source and worker roots must be disjoint")
        try:
            source_files = _inventory(source)
            if {k: v[0] for k, v in source_files.items()} != expected:
                errors.append("original effective source snapshot diverges from declared inventory")
            source_inodes = {entry[1] for entry in source_files.values()}
            for index, worker_inventory in enumerate(inventories):
                for path, copy in worker_inventory.items():
                    if copy[1] in source_inodes:
                        errors.append(f"worker {index + 1} file shares source hardlinked inode: {path}")
        except (ValueError, OSError) as e:
            errors.append(f"original source invalid: {e}")

    capability = dispatch.get("runtime_capability", {})
    if (not isinstance(capability, dict)
        or capability.get("same_role_concurrency") != "verified"
        or capability.get("workspace_isolation") != "verified"
        or not isinstance(capability.get("provider"), str) or not capability.get("provider")
        or not isinstance(capability.get("runtime_version"), str) or not capability.get("runtime_version")
        or not isinstance(capability.get("probe_evidence_ref"), str) or not capability.get("probe_evidence_ref")
        or capability.get("checked_snapshot_fingerprint") != snapshot_id):
        errors.append("provider same-role concurrency and workspace isolation not evidenced")
    if errors:
        return response
    response["preflight_passed"] = True
    response["status"] = "dispatch_preflight_passed"
    # Even a passing read-only validator cannot authenticate attestation refs
    # or guarantee the actual runtime enforces the child worktree boundary.
    response["reason"] = "orchestrator_must_verify_live_provider_probe_and_mutation_isolation"
    # Frozen, hash-only baseline for a *separate* post-worker delta audit.
    # This receipt is not a runtime signature or authorization.
    response["baseline"] = {
        "plan_fingerprint": fingerprint,
        "source_snapshot_fingerprint": snapshot_id,
        "partition_revision": policy["partition_revision"],
        "source_root": str(source),
        "source_files": {path: entry[0] for path, entry in source_files.items()},
        "workers": [
            {
                "worker_id": worker["worker_id"],
                "partition_id": worker["partition_id"],
                "workspace_root": str(roots[index]),
                "files": {path: entry[0] for path, entry in inventories[index].items()},
                "allowed_test_paths": list(worker["mutation_boundary"]["allowed_test_paths"]),
            }
            for index, worker in enumerate(workers)
        ],
    }
    return response


def validate_post(
    plan: Any, policy: Any, dispatch: Any, preflight: Any
) -> dict[str, Any]:
    """Compare each worker against the frozen preflight (no source edits permitted).

    This file audit is not a runtime hook: the orchestrator must invoke it after
    the worker sessions and independently authenticate the preflight receipt.
    """
    errors: list[str] = []
    result: dict[str, Any] = {
        "status": "sequential_fallback",
        "postflight_passed": False,
        "dispatch_authorized": False,
        "baseline_ready": False,
        "errors": errors,
        "worker_deltas": [],
    }
    if not all(isinstance(x, dict) for x in (plan, policy, dispatch, preflight)):
        errors.append("postflight requires plan, policy, dispatch and preflight objects")
        return result
    baseline = preflight.get("baseline")
    if preflight.get("preflight_passed") is not True or not isinstance(baseline, dict):
        errors.append("missing successful frozen preflight baseline")
        return result
    normalized, mapping_errors = validate_plan(plan)
    if mapping_errors:
        errors.append("approved mapping invalid or changed")
    for field in ("plan_fingerprint", "source_snapshot_fingerprint", "partition_revision"):
        actual = normalized.get("mapping_fingerprint") if field == "plan_fingerprint" else (
            dispatch.get(field)
        )
        if baseline.get(field) != actual or policy.get(field) != baseline.get(field):
            errors.append(f"stale postflight identity: {field}")
    if policy.get("status") != "two_partition_candidate":
        errors.append("postflight requires frozen Stage 2 candidate")
    if policy.get("dispatch_authorized") is not False:
        errors.append("postflight must not follow an authorizing Stage 2 policy")
    original_root = dispatch.get("source_root")
    if baseline.get("source_root") != original_root:
        errors.append("original source root differs from frozen preflight")
    initial_source = baseline.get("source_files")
    if not isinstance(initial_source, dict):
        errors.append("missing source baseline hashes")
        return result
    current: dict[str, dict[str, tuple[str, tuple[int, int]]]] = {}
    try:
        if not isinstance(original_root, str):
            raise ValueError("invalid source root")
        actual_source = _inventory(Path(original_root))
        current["source"] = actual_source
        if {name: data[0] for name, data in actual_source.items()} != initial_source:
            errors.append("original effective source modified after worker dispatch")
    except (ValueError, OSError) as exc:
        errors.append(f"original source postflight invalid: {exc}")

    workers = dispatch.get("workers")
    frozen = baseline.get("workers")
    if not isinstance(workers, list) or not isinstance(frozen, list) or len(workers) != 2 or len(frozen) != 2:
        errors.append("postflight expects two frozen sibling workers")
        return result
    frozen_by_id = {x.get("worker_id"): x for x in frozen if isinstance(x, dict)}
    if len(frozen_by_id) != 2:
        errors.append("frozen worker identities missing or duplicate")
        return result
    work_inventories: list[dict[str, tuple[str, tuple[int, int]]]] = []
    for worker in workers:
        if not isinstance(worker, dict):
            errors.append("invalid worker record")
            continue
        wid = worker.get("worker_id")
        snap = frozen_by_id.get(wid)
        if not isinstance(snap, dict):
            errors.append(f"worker not present in frozen baseline: {wid}")
            continue
        scope = worker.get("mutation_boundary")
        allowed = scope.get("allowed_test_paths") if isinstance(scope, dict) else None
        if (snap.get("workspace_root") != worker.get("workspace_root")
            or snap.get("partition_id") != worker.get("partition_id")
            or snap.get("allowed_test_paths") != allowed):
            errors.append(f"worker identity/write scope changed after preflight: {wid}")
            continue
        if not isinstance(snap.get("files"), dict) or not isinstance(allowed, list):
            errors.append(f"worker missing frozen files/scope: {wid}")
            continue
        try:
            inventory = _inventory(Path(worker["workspace_root"]))
            work_inventories.append(inventory)
            old = snap["files"]
            touched = sorted({
                name for name in set(old) | set(inventory)
                if old.get(name) != (inventory[name][0] if name in inventory else None)
            })
            for name in touched:
                if not any(
                    name == path or name.startswith(path.rstrip("/") + "/")
                    for path in allowed if _relative(path)
                ):
                    errors.append(f"worker {wid} out-of-scope delta: {name}")
            result["worker_deltas"].append({
                "worker_id": wid, "partition_id": worker.get("partition_id"),
                "changed_paths": touched,
            })
        except (OSError, ValueError, TypeError) as exc:
            errors.append(f"worker {wid} postflight workspace invalid: {exc}")
    if len(work_inventories) == 2:
        first_inodes = {entry[1] for entry in work_inventories[0].values()}
        for name, entry in work_inventories[1].items():
            if entry[1] in first_inodes:
                errors.append(f"postflight sibling hardlink collision: {name}")
        source_inodes = {entry[1] for entry in current.get("source", {}).values()}
        for index, inventory in enumerate(work_inventories):
            for name, entry in inventory.items():
                if entry[1] in source_inodes:
                    errors.append(f"postflight original/worker hardlink collision: worker {index + 1}, {name}")
    if errors:
        return result
    result["status"] = "partial_worker_deltas_validated"
    result["postflight_passed"] = True
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--dispatch", required=True, type=Path)
    parser.add_argument("--post-preflight", type=Path,
                        help="Audit worker deltas against a saved successful preflight JSON")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    dispatch = json.loads(args.dispatch.read_text(encoding="utf-8"))
    if args.post_preflight is not None:
        result = validate_post(
            plan, policy, dispatch,
            json.loads(args.post_preflight.read_text(encoding="utf-8")),
        )
        passed = result["postflight_passed"]
    else:
        result = validate(plan, policy, dispatch)
        passed = result["preflight_passed"]
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
