#!/usr/bin/env python3
"""Deterministic PRE partition aggregation barrier (normalized JSON, read-only).

Prepare validates frozen Stage-3 pre/postflight and partial tester-owned records.
Finalize validates tester-integrated canonical records and actual source changes.
Neither phase emits an event, mutates tests, validates arbitrary Markdown, or
authenticates a provider/agent runtime. The orchestrator owns those boundaries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from validate_pre_partition_proposal import validate as normalize
from validate_pre_partition_dispatch import _inventory, _relative, validate_post

READY = {"expected_red", "passed", "not_executed"}
FAIL_CLASSES = {"test_artifact", "verification_plan_gap", "environment_or_tooling", "unknown"}
REASON_RED = {"behavioral_mismatch", "planned_missing_contract"}


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _paths_within(path: str, allow: list[str]) -> bool:
    return _relative(path) and any(
        path == prefix or path.startswith(prefix.rstrip("/") + "/")
        for prefix in allow if _relative(prefix)
    )


def _fail(errors: list[str], *, recovery: str = "sequential_pre",
          retry_worker_id: str | None = None) -> dict[str, Any]:
    return {
        "status": "not_ready", "errors": errors, "recovery": recovery,
        "retry_worker_id": retry_worker_id, "transition_candidate": None,
        "baseline_ready": False, "transition_authorized": False,
    }


def _validate_observation(item: Any, artifact_id: str, errors: list[str]) -> None:
    if not isinstance(item, dict) or item.get("artifact_id") != artifact_id:
        errors.append(f"invalid observation correlation: {artifact_id}")
        return
    value = item.get("observation")
    if value not in READY:
        errors.append(f"invalid PRE readiness observation: {artifact_id}")
        return
    if value == "expected_red":
        if item.get("reason") not in REASON_RED or not _nonempty(item.get("diagnostic")):
            errors.append(f"invalid expected_red rationale: {artifact_id}")
        if item.get("reason") == "behavioral_mismatch" and (
            type(item.get("exit_code")) is not int
            or item["exit_code"] == 0
            or not item.get("evidence_refs")
        ):
            errors.append(f"behavioral_mismatch missing failing execution evidence: {artifact_id}")
    elif value == "passed":
        if type(item.get("exit_code")) is not int or item.get("exit_code") != 0 or not item.get("evidence_refs"):
            errors.append(f"passed PRE observation missing execution evidence: {artifact_id}")
    elif not _nonempty(item.get("diagnostic")):
        errors.append(f"not_executed requires an explicit readiness exception: {artifact_id}")


def _identity(plan: dict, policy: dict, dispatch: dict, preflight: dict,
              postflight: dict, partials: dict, errors: list[str]):
    normalized, plan_errors = normalize(plan)
    if plan_errors:
        errors.append("invalid approved verification mapping: " + "; ".join(plan_errors))
    fp = normalized.get("mapping_fingerprint")
    snapshot = dispatch.get("source_snapshot_fingerprint")
    revision = dispatch.get("partition_revision")
    if (policy.get("status") != "two_partition_candidate"
        or policy.get("plan_fingerprint") != fp
        or dispatch.get("plan_fingerprint") != fp
        or policy.get("source_snapshot_fingerprint") != snapshot
        or policy.get("partition_revision") != revision):
        errors.append("stale/invalid partition policy identity")
    frozen = preflight.get("baseline")
    if (preflight.get("preflight_passed") is not True
        or not isinstance(frozen, dict)
        or frozen.get("plan_fingerprint") != fp
        or frozen.get("source_snapshot_fingerprint") != snapshot
        or frozen.get("partition_revision") != revision):
        errors.append("preflight identity invalid or stale")
    if (postflight.get("postflight_passed") is not True
        or postflight.get("status") != "partial_worker_deltas_validated"):
        errors.append("missing verified Stage-3 post-worker delta audit")
    if (partials.get("workflow_id") != dispatch.get("workflow_id")
        or not _nonempty(dispatch.get("source_snapshot_ref"))
        or partials.get("plan_fingerprint") != fp
        or partials.get("source_snapshot_fingerprint") != snapshot
        or partials.get("partition_revision") != revision
        or partials.get("pre_test_execution_plan_ref") != dispatch.get("pre_test_execution_plan_ref")):
        errors.append("partial bundle identity mismatch")
    return normalized


def prepare(plan: Any, policy: Any, dispatch: Any, preflight: Any,
            postflight: Any, partials: Any, *, verify_live: bool = True) -> dict[str, Any]:
    """Check all partial tester results. Stage-3 postflight is recomputed when live."""
    if not all(isinstance(x, dict) for x in (plan, policy, dispatch, preflight, postflight, partials)):
        return _fail(["prepare inputs must be objects"])
    errors: list[str] = []
    norm = _identity(plan, policy, dispatch, preflight, postflight, partials, errors)
    if verify_live:
        checked = validate_post(plan, policy, dispatch, preflight)
        if not checked["postflight_passed"]:
            errors.extend(["live postflight failed"] + checked.get("errors", []))
        elif (checked.get("worker_deltas") != postflight.get("worker_deltas")):
            errors.append("recorded postflight differs from actual worker deltas")
    plan_doc = plan.get("verification_plan", plan)
    required = {x["obligation_id"]: x for x in norm.get("obligations", [])}
    assignments = {p["id"]: set(p["obligation_ids"])
                   for p in policy.get("effective_partitions", [])
                   if isinstance(p, dict) and isinstance(p.get("obligation_ids"), list)}
    dispatched = {w.get("worker_id"): w for w in dispatch.get("workers", [])
                  if isinstance(w, dict)}
    observed_deltas = {w.get("worker_id"): set(w.get("changed_paths", []))
                       for w in postflight.get("worker_deltas", [])
                       if isinstance(w, dict)}
    records = partials.get("workers")
    if not isinstance(records, list) or len(records) != 2:
        errors.append("exactly two complete partial worker reports required")
        return _fail(errors)
    seen_workers: set[str] = set()
    covered: set[str] = set()
    artifacts: set[str] = set()
    pending_failures: list[tuple[str, str]] = []
    for record in records:
        if not isinstance(record, dict):
            errors.append("malformed partial worker record")
            continue
        wid, pid = record.get("worker_id"), record.get("partition_id")
        if not _nonempty(wid) or wid in seen_workers or wid not in dispatched:
            errors.append(f"unknown or duplicate worker partial: {wid}")
            continue
        seen_workers.add(wid)
        worker = dispatched[wid]
        if pid != worker.get("partition_id"):
            errors.append(f"partition mismatch for worker {wid}")
        ids = record.get("obligation_ids")
        if (not isinstance(ids, list) or any(not _nonempty(x) for x in ids)
            or len(ids) != len(set(ids)) or set(ids) != assignments.get(pid, set())):
            errors.append(f"assigned obligations mismatch for worker {wid}")
            continue
        if (record.get("source_snapshot_fingerprint") != dispatch.get("source_snapshot_fingerprint")
            or record.get("plan_fingerprint") != norm.get("mapping_fingerprint")
            or record.get("partition_revision") != dispatch.get("partition_revision")
            or record.get("pre_test_execution_plan_ref") != dispatch.get("pre_test_execution_plan_ref")):
            errors.append(f"stale partial worker evidence: {wid}")
        receipt = record.get("context_preflight", {})
        if not (isinstance(receipt, dict) and receipt.get("verified") is True
                and _nonempty(receipt.get("evidence_ref"))):
            errors.append(f"missing verified context-preflight receipt: {wid}")
        refs = record.get("partial_outputs", {})
        if not isinstance(refs, dict) or refs != worker.get("partial_outputs"):
            errors.append(f"partial artifact reference mismatch: {wid}")
        status = record.get("status")
        blockers = record.get("blockers", [])
        if not isinstance(blockers, list):
            errors.append(f"invalid blocker list: {wid}")
            blockers = []
        if status != "ready" or blockers:
            classes = [b.get("classification") for b in blockers if isinstance(b, dict)]
            if not classes or any(c not in FAIL_CLASSES for c in classes):
                errors.append(f"unclassified worker failure: {wid}")
            else:
                pending_failures.append((wid, classes[0]))
            continue
        entries = record.get("manifest_entries")
        observations = record.get("observations")
        changes = record.get("artifact_changes")
        if not isinstance(entries, list) or not isinstance(observations, list) or not isinstance(changes, list):
            errors.append(f"missing partial manifest/observations/changes: {wid}")
            continue
        by_artifact = {}
        for observation in observations:
            if not isinstance(observation, dict) or not _nonempty(observation.get("artifact_id")):
                errors.append(f"malformed worker observation: {wid}")
                continue
            aid = observation["artifact_id"]
            if aid in by_artifact:
                errors.append(f"duplicate observation for artifact {aid}")
            by_artifact[aid] = observation
        scoped = set(ids)
        local_coverage: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                errors.append(f"malformed manifest entry: {wid}")
                continue
            aid, oids = entry.get("artifact_id"), entry.get("obligation_ids")
            if not _nonempty(aid) or aid in artifacts:
                errors.append(f"duplicate/invalid artifact_id: {aid}")
                continue
            artifacts.add(aid)
            if (not isinstance(oids, list) or not oids
                or any(not _nonempty(x) for x in oids)
                or len(oids) != len(set(oids)) or not set(oids) <= scoped):
                errors.append(f"manifest artifact has invalid obligation ownership: {aid}")
                continue
            for oid in oids:
                m = required.get(oid)
                if m is None:
                    errors.append(f"unapproved PRE obligation: {oid}")
                    continue
                mapping = next((it for it in plan_doc.get("verification_mapping", [])
                                if it.get("pre_obligation_id") == oid), None)
                if mapping is None:
                    # Legacy plans are still valid, with ordinal projection pinned by fp.
                    position = norm["obligations"].index(m)
                    mapping = plan_doc["verification_mapping"][position]
                if (entry.get("expected_result") != mapping.get("expected_result")
                    or set(entry.get("requirement_or_case_ids", []))
                    != set(m["requirement_or_case_ids"])):
                    errors.append(f"approved expected result/trace altered: {aid}/{oid}")
            for field in ("path", "command", "cwd", "surface", "spec_ref"):
                if not _nonempty(entry.get(field)):
                    errors.append(f"manifest {aid} missing {field}")
            if not _relative(entry.get("path")):
                errors.append(f"unsafe test path: {aid}")
            if not isinstance(entry.get("assertion_refs"), list) or not entry["assertion_refs"]:
                errors.append(f"manifest {aid} missing assertion references")
            observation = by_artifact.get(aid)
            _validate_observation(observation, aid, errors)
            if isinstance(observation, dict) and (
                observation.get("requirement_or_case_ids") != entry.get("requirement_or_case_ids")
                or observation.get("command") != entry.get("command")
            ):
                errors.append(f"observation trace/command mismatch: {aid}")
            local_coverage.update(oids)
        if set(by_artifact) != {e.get("artifact_id") for e in entries if isinstance(e, dict)}:
            errors.append(f"manifest and observations do not match: {wid}")
        if local_coverage != scoped:
            errors.append(f"missing per-obligation coverage for {wid}")
        if covered & local_coverage:
            errors.append(f"cross-worker duplicate PRE coverage: {wid}")
        covered.update(local_coverage)
        claimed_changes: set[str] = set()
        for change in changes:
            if not isinstance(change, dict):
                errors.append(f"invalid artifact change: {wid}")
                continue
            path = change.get("path")
            if not _nonempty(path) or not _relative(path):
                errors.append(f"unsafe artifact change path: {wid}")
                continue
            if change.get("action") not in {"reuse", "extend", "create"}:
                errors.append(f"invalid artifact action: {wid}")
            if change.get("action") != "reuse":
                claimed_changes.add(path)
            allowed = worker.get("mutation_boundary", {}).get("allowed_test_paths", [])
            if not _paths_within(path, allowed):
                errors.append(f"out-of-scope partial artifact change: {wid}/{path}")
        if claimed_changes != observed_deltas.get(wid, set()):
            errors.append(f"unattributed worker filesystem delta: {wid}")
    if seen_workers != set(dispatched):
        errors.append("incomplete dispatched worker coverage")
    if not pending_failures and covered != set(required):
        errors.append("partial reports omit required PRE obligations")
    if errors:
        return _fail(errors)
    if pending_failures:
        # Preserve unaffected sibling only if Stage-3 source/snapshot and
        # postflight are still verified. No retry actually dispatched here.
        wid, cls = pending_failures[0]
        action = ("spec_revision" if cls == "verification_plan_gap" else
                  "pre_testing_blocked" if cls in {"environment_or_tooling", "unknown"} else
                  "targeted_worker_retry")
        return _fail([f"worker {wid} blocked: {cls}"], recovery=action,
                     retry_worker_id=wid if action == "targeted_worker_retry" else None)
    # Pin post-worker test artifact bytes at prepare, to invalidate changes
    # made in worker workspaces after their evidence was accepted.
    worker_output_hashes: dict[str, dict[str, str]] = {}
    for worker in dispatch["workers"]:
        try:
            inventory = _inventory(Path(worker["workspace_root"]))
            worker_output_hashes[worker["worker_id"]] = {
                item["path"]: inventory[item["path"]][0]
                for record in postflight["worker_deltas"]
                if record["worker_id"] == worker["worker_id"]
                for item in [{"path": changed} for changed in record["changed_paths"]]
                if item["path"] in inventory
            }
        except (ValueError, OSError) as exc:
            return _fail([f"worker output fingerprint unavailable: {exc}"])
    return {
        "status": "ready_for_tester_integration", "errors": [],
        "recovery": None, "transition_candidate": None,
        "baseline_ready": False, "transition_authorized": False,
        "plan_fingerprint": norm["mapping_fingerprint"],
        "source_snapshot_fingerprint": dispatch["source_snapshot_fingerprint"],
        "partition_revision": dispatch["partition_revision"],
        "postflight_digest": digest(postflight),
        "partials_digest": digest(partials),
        "policy_digest": digest(policy),
        "dispatch_digest": digest(dispatch),
        "preflight_digest": digest(preflight),
        "worker_output_hashes": worker_output_hashes,
        "approved_obligation_ids": sorted(required),
        "artifact_ids": sorted(artifacts),
    }


def finalize(plan: Any, policy: Any, dispatch: Any, preflight: Any,
             postflight: Any, partials: Any, prepared: Any,
             canonical: Any) -> dict[str, Any]:
    """Validate tester canonical result and actual integration workspace.

    This phase must run *after* tester integration; it cannot re-run postflight
    because the original source test-only workspace may now be modified.
    """
    if not all(isinstance(x, dict) for x in (plan, policy, dispatch, preflight,
                                            postflight, partials, prepared, canonical)):
        return _fail(["finalize inputs must be objects"])
    errors: list[str] = []
    norm = _identity(plan, policy, dispatch, preflight, postflight, partials, errors)
    if (prepared.get("status") != "ready_for_tester_integration"
        or prepared.get("plan_fingerprint") != norm.get("mapping_fingerprint")
        or prepared.get("source_snapshot_fingerprint") != dispatch.get("source_snapshot_fingerprint")
        or prepared.get("partition_revision") != dispatch.get("partition_revision")
        or prepared.get("postflight_digest") != digest(postflight)
        or prepared.get("partials_digest") != digest(partials)
        or prepared.get("policy_digest") != digest(policy)
        or prepared.get("dispatch_digest") != digest(dispatch)
        or prepared.get("preflight_digest") != digest(preflight)):
        errors.append("stale/missing verified prepare barrier")
    if (canonical.get("workflow_id") != dispatch.get("workflow_id")
        or canonical.get("partition_revision") != dispatch.get("partition_revision")
        or canonical.get("plan_fingerprint") != norm.get("mapping_fingerprint")
        or canonical.get("source_snapshot_fingerprint") != dispatch.get("source_snapshot_fingerprint")):
        errors.append("canonical identity mismatch")
    owner = canonical.get("integration", {})
    if not isinstance(owner, dict) or owner.get("performed_by") != "tester":
        errors.append("canonical integration must be tester-owned")
        owner = {}
    receipt = owner.get("context_preflight", {})
    if not isinstance(receipt, dict) or receipt.get("verified") is not True or not _nonempty(receipt.get("evidence_ref")):
        errors.append("missing tester integration context preflight")
    if not _nonempty(owner.get("integration_evidence_ref")):
        errors.append("missing tester integration evidence reference")
    manifest = canonical.get("manifest", {})
    report = canonical.get("pre_test_report", {})
    if not isinstance(manifest, dict) or not isinstance(report, dict):
        return _fail(errors + ["canonical manifest/report must be objects"])
    if (not _nonempty(dispatch.get("source_snapshot_ref"))
        or manifest.get("workflow_id") != dispatch.get("workflow_id")
        or manifest.get("verification_plan_ref") != dispatch.get("verification_plan_ref")
        or manifest.get("source_snapshot_ref") != dispatch.get("source_snapshot_ref")
        or report.get("status") != "ready"
        or report.get("pre_test_execution_plan_ref") != dispatch.get("pre_test_execution_plan_ref")
        or report.get("source_snapshot_ref") != dispatch.get("source_snapshot_ref")
        or report.get("manifest_ref") != canonical.get("manifest_ref")
        or not _nonempty(canonical.get("manifest_ref"))
        or not _nonempty(canonical.get("report_ref"))
        or report.get("blockers") != []):
        errors.append("canonical PRE identity/status/blockers invalid")
    if manifest.get("zero_obligation_rationale") is not None:
        errors.append("partitioned PRE cannot claim zero-obligation rationale")
    expected_entries: dict[str, dict] = {}
    expected_observations: dict[str, dict] = {}
    worker_records = partials.get("workers", [])
    if not isinstance(worker_records, list) or len(worker_records) != 2 or any(not isinstance(r, dict) for r in worker_records):
        return _fail(errors + ["invalid canonical worker input"])
    for record in worker_records:
        for e in record.get("manifest_entries", []):
            expected_entries[e["artifact_id"]] = e
        for obs in record.get("observations", []):
            expected_observations[obs["artifact_id"]] = obs
    entries = manifest.get("entries")
    observations = report.get("observations")
    if not isinstance(entries, list) or not isinstance(observations, list):
        return _fail(errors + ["canonical entries/observations must be arrays"])
    if len(entries) != len(expected_entries) or any(
        not isinstance(e, dict) or e.get("artifact_id") not in expected_entries
        or e != expected_entries[e["artifact_id"]] for e in entries
    ):
        errors.append("canonical manifest differs from approved partial entries")
    artifact_ids = [e.get("artifact_id") for e in entries if isinstance(e, dict)]
    if len(artifact_ids) != len(set(artifact_ids)):
        errors.append("canonical manifest has duplicate artifacts")
    if len(observations) != len(expected_observations) or len({
        o.get("artifact_id") for o in observations if isinstance(o, dict)
    }) != len(observations):
        errors.append("canonical observations not one-to-one")
    obs_map = {o["artifact_id"]: o for o in observations
               if isinstance(o, dict) and _nonempty(o.get("artifact_id"))}
    reruns = owner.get("reruns", [])
    if not isinstance(reruns, list):
        errors.append("integration reruns must be an array")
        reruns = []
    rerun_map = {r.get("artifact_id"): r for r in reruns if isinstance(r, dict)}
    if len(rerun_map) != len(reruns) or set(rerun_map) - set(expected_entries):
        errors.append("duplicate or unknown integration rerun")
    for aid, original in expected_observations.items():
        actual = obs_map.get(aid)
        if actual != original:
            rerun = rerun_map.get(aid)
            if not isinstance(rerun, dict) or rerun.get("observation") != actual or not rerun.get("evidence_refs"):
                errors.append(f"changed observation missing integration rerun: {aid}")
        _validate_observation(actual, aid, errors)
    frozen_baseline = preflight.get("baseline")
    original_files = frozen_baseline.get("source_files", {}) if isinstance(frozen_baseline, dict) else {}
    source_root = dispatch.get("source_root")
    if not isinstance(original_files, dict) or not _nonempty(source_root):
        return _fail(errors + ["missing original source baseline"])
    try:
        current = {path: e[0] for path, e in _inventory(Path(source_root)).items()}
    except (ValueError, OSError) as exc:
        return _fail(errors + [f"integrated source invalid: {exc}"])
    delta = sorted({path for path in set(current) | set(original_files)
                    if original_files.get(path) != current.get(path)})
    allowed = dispatch.get("approved_test_paths", [])
    for path in delta:
        if not isinstance(allowed, list) or not _paths_within(path, allowed):
            errors.append(f"integrated source changed outside approved tests: {path}")
    worker_files: dict[str, str] = {}
    frozen_output_hashes = prepared.get("worker_output_hashes", {})
    if not isinstance(frozen_output_hashes, dict):
        errors.append("missing frozen worker output hashes")
        frozen_output_hashes = {}
    for record in partials.get("workers", []):
        w = next((item for item in dispatch["workers"] if
                  item.get("worker_id") == record["worker_id"]), None)
        if w is None:
            continue
        try:
            contents = {path: entry[0] for path, entry in _inventory(Path(w["workspace_root"])).items()}
        except (ValueError, OSError) as exc:
            errors.append(f"stale worker files during integration: {exc}")
            continue
        changed = {d for item in postflight.get("worker_deltas", [])
                   if item.get("worker_id") == record["worker_id"]
                   for d in item.get("changed_paths", [])}
        pinned = frozen_output_hashes.get(record["worker_id"])
        if not isinstance(pinned, dict) or set(pinned) != changed:
            errors.append(f"frozen worker output set mismatch: {record['worker_id']}")
            pinned = {}
        for path in changed:
            if path not in contents:
                errors.append(f"worker artifact deleted before integration: {path}")
                continue
            if pinned.get(path) != contents[path]:
                errors.append(f"worker output changed after prepare: {record['worker_id']}/{path}")
            if path in worker_files:
                errors.append(f"two workers changed same test artifact: {path}")
            worker_files[path] = contents[path]
    if set(worker_files) - set(delta):
        errors.append("worker artifact omitted from canonical integration")
    integration_changes = owner.get("artifact_changes", [])
    if not isinstance(integration_changes, list):
        errors.append("integration artifact_changes must be array")
        integration_changes = []
    declared = {x.get("path") for x in integration_changes if isinstance(x, dict)
                and _nonempty(x.get("path"))}
    if len(declared) != len(integration_changes):
        errors.append("duplicate/invalid integration change declarations")
    if set(delta) != declared:
        errors.append("actual integrated source delta differs from tester integration report")
    reconciled = [path for path in delta if worker_files.get(path) != current.get(path)]
    if reconciled:
        if set(rerun_map) != set(expected_entries):
            errors.append("reconciled test artifacts require rerun of all PRE checks")
        for aid, rerun in rerun_map.items():
            if not rerun.get("evidence_refs") or rerun.get("observation") != obs_map.get(aid):
                errors.append(f"invalid reconciliation rerun evidence: {aid}")
    if errors:
        return _fail(errors)
    history = canonical.get("transition_guard", {})
    if (not isinstance(history, dict) or history.get("current_state") != "PRE_IMPLEMENT_TESTING"
        or history.get("baseline_ready_events_for_cycle") != 0
        or history.get("source_state") != dispatch.get("source_state")):
        return _fail(["invalid PRE transition guard or duplicate baseline event"])
    return {
        "status": "canonical_ready_for_orchestrator_gate",
        "errors": [], "recovery": None, "baseline_ready": False,
        "transition_authorized": False, "transition_candidate": "baseline_ready",
        "canonical_manifest_ref": canonical["manifest_ref"],
        "canonical_report_ref": canonical["report_ref"],
        "source_snapshot_fingerprint": dispatch["source_snapshot_fingerprint"],
        "integration_output_fingerprint": digest(current),
        "canonical_digest": digest(canonical),
        "note": "orchestrator must verify serialized artifacts and atomically emit at most one event",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=["prepare", "finalize"])
    for key in ("plan", "policy", "dispatch", "preflight", "postflight", "partials"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--canonical", type=Path)
    args = parser.parse_args()
    data = {key: json.loads(getattr(args, key).read_text(encoding="utf-8"))
            for key in ("plan", "policy", "dispatch", "preflight", "postflight", "partials")}
    if args.mode == "prepare":
        result = prepare(**data)
        good = result["status"] == "ready_for_tester_integration"
    else:
        if args.prepared is None or args.canonical is None:
            parser.error("--prepared and --canonical required for finalize")
        result = finalize(**data, prepared=json.loads(args.prepared.read_text(encoding="utf-8")),
                          canonical=json.loads(args.canonical.read_text(encoding="utf-8")))
        good = result["status"] == "canonical_ready_for_orchestrator_gate"
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
