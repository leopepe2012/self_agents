#!/usr/bin/env python3
"""Evaluate OMP PRE partition pilot traces; NEVER enable parallel execution.

A structurally valid JSON trace is NOT authenticated execution proof. Require
external inspection of raw OMP runtime/session logs and actual PRE artifacts.
Fixture/simulated evidence is useful only for CI contract tests.
"""
from __future__ import annotations

import argparse
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

WORKFLOWS = {
    "wf_feature_development": "implementation",
    "wf_bug_resolving": "implementation",
    "wf_quick_update": "implementation",
    "wf_code_review": "remediation",
}
FAILURE_PROBES = {
    "judge_unavailable",
    "workspace_isolation_missing",
    "provider_concurrency_missing",
}


def _str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _integer(value: Any) -> bool:
    return type(value) is int and value >= 0


def _amount(value: Any) -> Decimal | None:
    if not isinstance(value, str):
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None


def _error(errors: list[str], label: str, detail: str) -> None:
    errors.append(f"{label}: {detail}")


def _trial(trial: Any, mode: str, label: str, errors: list[str]) -> dict[str, Any] | None:
    if not isinstance(trial, dict):
        _error(errors, label, "trial must be object")
        return None
    if trial.get("mode") != mode:
        _error(errors, label, "unexpected execution mode")
    for field in ("run_id", "workflow_id", "snapshot_fingerprint", "plan_fingerprint",
                  "provider", "runtime_version", "timebase_id", "runtime_trace_ref",
                  "approved_plan_ref", "canonical_manifest_ref", "canonical_report_ref"):
        if not _str(trial.get(field)):
            _error(errors, label, f"missing {field}")
    start, end = trial.get("started_ns"), trial.get("ended_ns")
    if not (_integer(start) and _integer(end) and start < end):
        _error(errors, label, "invalid monotonic wall-clock interval")
        return None
    workers = trial.get("workers")
    expected_count = 1 if mode == "single" else 2
    if not isinstance(workers, list) or len(workers) != expected_count:
        _error(errors, label, f"expected {expected_count} canonical tester sessions")
        return None
    IDs: set[str] = set()
    roots: list[Path] = []
    intervals: list[tuple[int, int]] = []
    for n, worker in enumerate(workers):
        tag = f"{label}/worker-{n+1}"
        if not isinstance(worker, dict):
            _error(errors, tag, "worker record must be object")
            continue
        session = worker.get("session_id")
        if not _str(session) or session in IDs:
            _error(errors, tag, "missing/duplicate session ID")
        if _str(session):
            IDs.add(session)
        if (worker.get("role") != "tester" or
            worker.get("parent_session_id") != trial.get("workflow_id")):
            _error(errors, tag, "not a direct sibling canonical tester")
        if not _str(worker.get("context_preflight_ref")):
            _error(errors, tag, "missing child context gate evidence")
        if not _str(worker.get("provider_trace_ref")):
            _error(errors, tag, "missing raw child runtime trace")
        if worker.get("timebase_id") != trial.get("timebase_id"):
            _error(errors, tag, "worker monotonic clock domain differs")
        path = worker.get("workspace_root")
        if not _str(path) or not Path(path).is_absolute():
            _error(errors, tag, "worker workspace must be absolute")
        else:
            roots.append(Path(path))
        a, b = worker.get("started_ns"), worker.get("ended_ns")
        if not (_integer(a) and _integer(b) and start <= a < b <= end):
            _error(errors, tag, "worker interval outside trial")
        else:
            intervals.append((a, b))
    if mode == "parallel":
        if len(roots) == 2 and (
            roots[0] == roots[1] or roots[0] in roots[1].parents or roots[1] in roots[0].parents
        ):
            _error(errors, label, "parallel tester workspace collision")
        if len(intervals) == 2 and max(intervals[0][0], intervals[1][0]) >= min(
            intervals[0][1], intervals[1][1]
        ):
            _error(errors, label, "no observed overlap of two tester sessions")

    evidence = trial.get("evidence")
    if not isinstance(evidence, dict):
        _error(errors, label, "missing evidence object")
        evidence = {}
    for field in ("source_snapshot_ref", "approval_ref", "effective_scope_ref",
                  "context_gate_ref", "runtime_probe_ref"):
        if not _str(evidence.get(field)):
            _error(errors, label, f"missing {field} evidence")
    if (evidence.get("final_tests_passed_from_pre") is not False
        or evidence.get("post_selector_unchanged") is not True):
        _error(errors, label, "PRE/POST evidence boundary violated")
    if (evidence.get("canonical_artifacts_serialization_checked") is not True
        or evidence.get("baseline_ready_event_count") != 1
        or type(evidence.get("baseline_ready_event_count")) is not int):
        _error(errors, label, "canonical artifacts or exactly-once PRE event unverified")
    if mode == "parallel":
        if (evidence.get("preflight_status") != "dispatch_preflight_passed"
            or evidence.get("postflight_status") != "partial_worker_deltas_validated"
            or evidence.get("prepare_status") != "ready_for_tester_integration"
            or evidence.get("finalize_status") != "canonical_ready_for_orchestrator_gate"
            or evidence.get("stage3_dispatch_authorized") is not False
            or evidence.get("stage4_transition_authorized") is not False):
            _error(errors, label, "Stage 3/4 guarded artifact chain invalid")
        if not _str(evidence.get("verified_isolation_ref")):
            _error(errors, label, "no externally verified workspace isolation evidence")
    usage = trial.get("usage")
    if not isinstance(usage, dict):
        _error(errors, label, "missing usage metrics")
        usage = {}
    for key in ("input_tokens", "output_tokens", "api_calls"):
        if not _integer(usage.get(key)):
            _error(errors, label, f"invalid {key}")
    cost = _amount(usage.get("cost_usd"))
    if cost is None:
        _error(errors, label, "invalid/missing measured cost_usd")
    if not _str(usage.get("usage_evidence_ref")):
        _error(errors, label, "missing token/cost provenance")
    return {
        "wall_ms": round((end - start) / 1_000_000, 3),
        "cost_usd": cost,
        "run_id": trial.get("run_id"),
        "snapshot": trial.get("snapshot_fingerprint"),
        "plan": trial.get("plan_fingerprint"),
        "workflow_id": trial.get("workflow_id"),
        "provider": trial.get("provider"),
        "runtime_version": trial.get("runtime_version"),
        "approved_plan_ref": trial.get("approved_plan_ref"),
    }


def validate(report: Any) -> dict[str, Any]:
    """Return evidence review, never permission to run/mutate/transition."""
    errors: list[str] = []
    result = {
        "status": "not_ready", "activation_allowed": False,
        "runtime_certified": False, "dispatch_authorized": False,
        "baseline_ready": False, "requires_external_trace_review": True,
        "default_mode": "single_tester_pre", "errors": errors, "metrics": {},
    }
    if not isinstance(report, dict):
        errors.append("pilot must be a JSON object")
        return result
    if report.get("protocol_version") != 1 or type(report.get("protocol_version")) is not int:
        errors.append("unsupported pilot protocol_version")
    if report.get("origin") != "live_omp":
        errors.append("fixture or non-OMP evidence is not real runtime certification")
    if not _str(report.get("pilot_id")):
        errors.append("missing pilot_id")
    if not _str(report.get("source_revision")):
        errors.append("missing repository source_revision")
    audit = report.get("external_review")
    if (not isinstance(audit, dict) or audit.get("provider_trace_inspected") is not True
        or audit.get("canonical_artifacts_inspected") is not True
        or not _str(audit.get("operator")) or not _str(audit.get("review_ref"))):
        errors.append("missing accountable external raw-trace and canonical artifact review")

    cases = report.get("cases")
    if not isinstance(cases, list):
        errors.append("cases must be list")
        return result
    seen: set[str] = set()
    run_ids: set[str] = set()
    session_ids: set[str] = set()
    metrics: dict[str, dict[str, Any]] = {}
    for entry in cases:
        if not isinstance(entry, dict):
            errors.append("invalid workflow pilot case")
            continue
        wf = entry.get("workflow")
        if wf not in WORKFLOWS or wf in seen:
            errors.append(f"unsupported or duplicate workflow pilot: {wf}")
            continue
        seen.add(wf)
        if entry.get("pre_source_state") != WORKFLOWS[wf]:
            errors.append(f"{wf}: invalid PRE source state")
        trials = entry.get("trials", {})
        if not isinstance(trials, dict) or set(trials) != {"single", "parallel"}:
            errors.append(f"{wf}: exactly single and parallel trials required")
            continue
        one = _trial(trials["single"], "single", f"{wf}/single", errors)
        two = _trial(trials["parallel"], "parallel", f"{wf}/parallel", errors)
        if one is None or two is None:
            continue
        for metric in (one, two):
            rid = metric["run_id"]
            if rid in run_ids:
                errors.append(f"{wf}: run_id reused across pilot trials")
            run_ids.add(rid)
        for mode in ("single", "parallel"):
            for worker in trials[mode].get("workers", []):
                sid = worker.get("session_id") if isinstance(worker, dict) else None
                if _str(sid) and sid in session_ids:
                    errors.append(f"{wf}: tester session reused between pilot trials")
                if _str(sid):
                    session_ids.add(sid)
        single_evidence = trials["single"].get("evidence")
        parallel_evidence = trials["parallel"].get("evidence")
        same_evidence = (
            isinstance(single_evidence, dict) and isinstance(parallel_evidence, dict)
            and all(single_evidence.get(field) == parallel_evidence.get(field)
                    for field in ("source_snapshot_ref", "approval_ref", "effective_scope_ref"))
        )
        if (one["snapshot"] != two["snapshot"] or one["plan"] != two["plan"]
            or one["workflow_id"] != two["workflow_id"]
            or one["approved_plan_ref"] != two["approved_plan_ref"]
            or not same_evidence):
            errors.append(f"{wf}: single vs parallel not from identical approved input")
        if (one["provider"] != two["provider"]
            or one["runtime_version"] != two["runtime_version"]):
            errors.append(f"{wf}: provider/runtime changed between control and parallel")
        speedup = round(one["wall_ms"] / two["wall_ms"], 3) if two["wall_ms"] else 0
        cost_one, cost_two = one["cost_usd"], two["cost_usd"]
        metrics[wf] = {
            "single_wall_ms": one["wall_ms"],
            "parallel_wall_ms": two["wall_ms"],
            "speedup": speedup,
            "single_cost_usd": str(cost_one) if cost_one is not None else None,
            "parallel_cost_usd": str(cost_two) if cost_two is not None else None,
            "cost_delta_usd": str(cost_two - cost_one) if None not in (cost_one, cost_two) else None,
        }
    result["metrics"] = metrics
    if seen != set(WORKFLOWS):
        errors.append("four supported workflow PRE pilots required")
    probes = report.get("failure_probes")
    observed: set[str] = set()
    if not isinstance(probes, list):
        errors.append("missing fail-closed failure_probes list")
        probes = []
    for probe in probes:
        if not isinstance(probe, dict):
            errors.append("invalid failure probe")
            continue
        condition = probe.get("condition")
        if condition not in FAILURE_PROBES or condition in observed:
            errors.append(f"unsupported/duplicate failure probe {condition}")
            continue
        observed.add(condition)
        if (probe.get("fallback") not in {"single_tester_pre", "pre_testing_blocked"}
            or probe.get("parallel_workers_started") is not False
            or probe.get("partial_baseline_ready_emitted") is not False
            or not _str(probe.get("raw_trace_ref"))):
            errors.append(f"{condition}: unsafe or unaudited fallback")
    if observed != FAILURE_PROBES:
        errors.append("missing mandatory Jev/isolation/concurrency failure probes")
    if errors:
        return result
    result["status"] = "pilot_evidence_structurally_complete"
    result["note"] = ("JSON field consistency is not cryptographic attestation. "
                      "Manual raw provider/session trace inspection and explicit user "
                      "approval remain necessary. No automatic feature enablement.")
    return result


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--evidence", type=Path, required=True,
                     help="Operator-collected JSON with actual OMP runtime trace references")
    args = cli.parse_args()
    report = json.loads(args.evidence.read_text(encoding="utf-8"))
    outcome = validate(report)
    print(json.dumps(outcome, indent=2, sort_keys=True))
    return 0 if outcome["status"] == "pilot_evidence_structurally_complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
