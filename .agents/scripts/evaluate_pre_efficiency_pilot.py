#!/usr/bin/env python3
"""Read-only, evidence-aware sequential PRE before/after pilot comparator.

Requires operator-collected normalized JSON. Never runs OMP, authenticates trace
references, changes workflow state, or authorizes activation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

PROFILES = {"wf_quick_update", "wf_bug_resolving", "wf_feature_development"}
METRICS = ("input_tokens", "output_tokens", "wall_ms", "runner_ms")
CATEGORIES = {"primary_behavior", "direct_component", "supporting_dependency"}


def present(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonnegative(value: Any) -> bool:
    return type(value) in (int, float) and value >= 0 and value != float("inf") and value == value


def refs(value: Any) -> bool:
    return isinstance(value, list) and all(present(x) for x in value) and len(value) == len(set(value))


def evaluate(data: Any) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    comparisons: list[dict[str, Any]] = []
    out: dict[str, Any] = {
        "status": "invalid", "errors": errors, "warnings": warnings,
        "comparisons": comparisons, "activation_allowed": False,
        "live_runtime_certified": False, "savings_verified": False,
        "external_review_required": True,
    }
    if not isinstance(data, dict):
        errors.append("pilot: expected JSON object")
        return out
    if data.get("protocol_version") != 1 or not present(data.get("pilot_id")):
        errors.append("pilot: protocol_version 1 and pilot_id required")
    if data.get("origin") != "live_omp":
        errors.append("pilot: non-live evidence cannot establish real PRE efficiency")
    entries = data.get("cases")
    if not isinstance(entries, list):
        errors.append("pilot: cases must be a list")
        return out
    observed: set[str] = set()
    for case in entries:
        if not isinstance(case, dict):
            errors.append("case: expected object")
            continue
        profile = case.get("workflow")
        if profile not in PROFILES or profile in observed:
            errors.append(f"case: unexpected/duplicate workflow {profile!r}")
            continue
        observed.add(profile)
        pair = case.get("trials")
        if not isinstance(pair, dict) or set(pair) != {"baseline", "optimized"}:
            errors.append(f"{profile}: exactly baseline and optimized trials required")
            continue
        computed: dict[str, dict[str, Any]] = {}
        for label in ("baseline", "optimized"):
            run = pair[label]
            tag = f"{profile}/{label}"
            if not isinstance(run, dict):
                errors.append(f"{tag}: expected object")
                continue
            for field in ("run_id", "policy_ref", "approved_plan_fingerprint", "source_snapshot_fingerprint",
                          "provider", "model", "runtime_version", "approved_scope_ref", "trace_ref",
                          "pre_manifest_ref", "pre_report_ref", "usage_ref", "timing_ref", "artifact_evidence_ref"):
                if not present(run.get(field)):
                    errors.append(f"{tag}: missing {field}")
            core, accounted = run.get("approved_core_ids"), run.get("accounted_core_ids")
            if not refs(core) or not core:
                errors.append(f"{tag}: approved_core_ids must be nonempty unique list")
                core = []
            if not refs(accounted):
                errors.append(f"{tag}: accounted_core_ids must be unique list")
                accounted = []
            if set(core) != set(accounted):
                errors.append(f"{tag}: approved PRE obligations not exactly accounted for")
            if run.get("pre_status") not in {"baseline_ready", "blocked"}:
                errors.append(f"{tag}: invalid pre_status")
            if run.get("pre_status") != "baseline_ready":
                warnings.append(f"{tag}: PRE not ready, compare as outcome failure")
            measures = run.get("metrics")
            if not isinstance(measures, dict):
                errors.append(f"{tag}: metrics must be an object (null means unavailable)")
                measures = {}
            values: dict[str, int | float | None] = {}
            for key in METRICS:
                v = measures.get(key)
                if v is None:
                    warnings.append(f"{tag}: {key} unmeasured; never assume zero")
                    values[key] = None
                elif not nonnegative(v):
                    errors.append(f"{tag}: invalid {key}")
                    values[key] = None
                else:
                    values[key] = v
            reads, targets = run.get("read_paths"), run.get("initial_read_targets")
            if reads is None or targets is None:
                warnings.append(f"{tag}: read fanout unavailable")
                fanout = None
            elif not refs(reads) or not refs(targets):
                errors.append(f"{tag}: read_paths / initial_read_targets invalid")
                fanout = None
            else:
                fanout = len(set(reads) - set(targets))
            actions = run.get("test_artifact_actions")
            if not isinstance(actions, list):
                errors.append(f"{tag}: test_artifact_actions must be list")
                actions = []
            distinct: set[tuple[str, str]] = set()
            incidental = 0
            created_files = created_methods = 0
            created_total = 0
            for i, action in enumerate(actions, 1):
                subtag = f"{tag}/action[{i}]"
                if not isinstance(action, dict):
                    errors.append(f"{subtag}: expected object")
                    continue
                kind, role = action.get("kind"), action.get("role")
                if kind not in {"file", "method"} or role not in CATEGORIES:
                    errors.append(f"{subtag}: invalid kind/role")
                key = (str(kind), str(action.get("identity")))
                if not present(action.get("identity")) or key in distinct:
                    errors.append(f"{subtag}: missing/duplicate artifact identity")
                distinct.add(key)
                if action.get("action") != "create":
                    errors.append(f"{subtag}: only created artifacts belong in this list")
                if not refs(action.get("obligation_ids")) or not action["obligation_ids"]:
                    errors.append(f"{subtag}: missing approved obligation trace")
                elif not set(action["obligation_ids"]).issubset(set(core)):
                    errors.append(f"{subtag}: unapproved obligation trace")
                if label == "optimized" and (not present(action.get("coverage_gap")) or
                                              not present(action.get("why_not_reuse_or_extend"))):
                    errors.append(f"{subtag}: unjustified create (gap or reuse analysis missing)")
                if role == "supporting_dependency":
                    incidental += 1
                if role == "direct_component" and label == "optimized" and not present(action.get("approved_contract_ref")):
                    errors.append(f"{subtag}: independent approved contract/risk reference required")
                if kind == "file":
                    created_files += 1
                if kind == "method":
                    created_methods += 1
                created_total += 1
            if label == "optimized" and incidental:
                errors.append(f"{tag}: {incidental} incidental supporting-method tests created")
            review = run.get("post_review")
            if not isinstance(review, dict) or review.get("status") not in {"complete", "pending"}:
                errors.append(f"{tag}: post_review status complete|pending required")
                review = {}
            defects = review.get("defects_linked_to_pre_gap")
            if review.get("status") == "complete":
                if not present(review.get("review_ref")) or type(defects) is not int or defects < 0:
                    errors.append(f"{tag}: completed review requires evidence ref and defect count")
            else:
                warnings.append(f"{tag}: downstream review not complete; false-negative risk unresolved")
                defects = None
            computed[label] = {
                "run": run, "metrics": values, "read_fanout": fanout,
                "created_files": created_files, "created_methods": created_methods,
                "created_total": created_total, "incidental_tests": incidental,
                "post_review_gap_defects": defects,
            }
        if len(computed) != 2:
            continue
        b, o = computed["baseline"], computed["optimized"]
        controlled = (all(b["run"].get(k) == o["run"].get(k) for k in (
            "approved_plan_fingerprint", "source_snapshot_fingerprint", "provider", "model",
            "runtime_version", "approved_scope_ref")) and
            set(b["run"].get("approved_core_ids", [])) == set(o["run"].get("approved_core_ids", [])))
        if not controlled:
            errors.append(f"{profile}: baseline/optimized not controlled and comparable")
        if b["run"].get("policy_ref") == o["run"].get("policy_ref"):
            errors.append(f"{profile}: expected distinct pre/post optimization policy refs")
        if b["run"].get("run_id") == o["run"].get("run_id"):
            errors.append(f"{profile}: reused run_id")
        diffs: dict[str, int | float | None] = {}
        for field in METRICS:
            before, after = b["metrics"][field], o["metrics"][field]
            diffs[field] = after - before if before is not None and after is not None else None
        for field in ("read_fanout", "created_files", "created_methods", "created_total", "incidental_tests"):
            before, after = b[field], o[field]
            diffs[field] = after - before if before is not None and after is not None else None
        comparisons.append({
            "workflow": profile, "controlled": controlled,
            "baseline_run_id": b["run"].get("run_id"), "optimized_run_id": o["run"].get("run_id"),
            "baseline": {k: v for k, v in b.items() if k != "run"},
            "optimized": {k: v for k, v in o.items() if k != "run"},
            "delta_optimized_minus_baseline": diffs,
            "post_review_gap_defects_not_increased": (
                o["post_review_gap_defects"] <= b["post_review_gap_defects"]
                if o["post_review_gap_defects"] is not None and b["post_review_gap_defects"] is not None
                else None),
        })
    for missing in sorted(PROFILES - observed):
        errors.append(f"missing representative workflow: {missing}")
    out["status"] = "invalid" if errors else "structurally_complete_unverified"
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True, help="operator-curated live OMP pilot JSON")
    parser.add_argument("--strict", action="store_true", help="nonzero exit on structural invalidity; never enables workflow")
    args = parser.parse_args()
    try:
        evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError) as exc:
        parser.error(f"cannot load evidence JSON: {exc}")
    result = evaluate(evidence)
    print(json.dumps(result, indent=2))
    return int(bool(args.strict and result["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
