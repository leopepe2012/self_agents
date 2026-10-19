#!/usr/bin/env python3
"""Read-only PRE partition policy reducer. Candidate output NEVER authorizes dispatch."""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from validate_pre_partition_proposal import validate as validate_proposal

MAX_REVISIONS = 2
OUTCOMES = {"no_concern", "potential_dependency", "requires_isolation", "insufficient_context"}
REPAIRABLE = ("split across partitions", "mutable existing_check")

def _fallback(reason: str, *, revision: int = 0, trace: list | None = None) -> dict:
    return {
        "status": "sequential_fallback", "decision_reasons": [reason],
        "partition_revision": revision, "effective_partitions": [],
        "judge_trace": trace or [], "dispatch_authorized": False,
        "requires_runtime_isolation": True, "scope_modified": False,
    }

def expected_question_ids(mapping: list[dict], owners: dict[str, str], revision: int) -> list[str]:
    keys: set[str] = set()
    for item in mapping:
        owner = owners[item["obligation_id"]]
        vp = [x for x in item["requirement_or_case_ids"] if x.startswith("VP-")]
        for identity in (vp or [item["obligation_id"]]):
            keys.add(f"{identity}@{owner}@r{revision}")
    return sorted(keys)

def reduce_policy(plan: dict[str, Any], evaluation: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a frozen normalized plan against independently supplied structural evidence.

    `evaluation` is prepared by the orchestrator. This function does not inspect a repo,
    validate isolation, call Jev, change test sources or change approved verification intent.
    """
    if not isinstance(plan, dict) or not isinstance(evaluation, dict):
        return _fallback("invalid_input")
    normalized, problems = validate_proposal(plan)
    mapping = normalized.get("obligations", [])
    fingerprint = normalized.get("mapping_fingerprint")
    revision = evaluation.get("partition_revision", 0)
    if not isinstance(revision, int) or isinstance(revision, bool) or not 0 <= revision <= MAX_REVISIONS:
        return _fallback("invalid_revision")
    actual_plan = plan.get("verification_plan", plan)
    proposal = actual_plan.get("pre_test_partition_proposal")
    if proposal is None:
        return _fallback("no_planner_proposal", revision=revision)
    if not isinstance(proposal, dict):
        return _fallback("invalid_planner_proposal", revision=revision)
    if any(not any(known in problem for known in REPAIRABLE) for problem in problems):
        return _fallback("invalid_planner_proposal: " + "; ".join(problems), revision=revision)
    parts = proposal.get("partitions")
    if not isinstance(parts, list) or len(parts) != 2:
        return _fallback("two_partitions_required", revision=revision)
    if not isinstance(fingerprint, str) or evaluation.get("plan_fingerprint") != fingerprint:
        return _fallback("stale_or_missing_plan_fingerprint", revision=revision)
    snapshot = evaluation.get("source_snapshot_fingerprint")
    if not isinstance(snapshot, str) or not snapshot:
        return _fallback("missing_source_snapshot_identity", revision=revision)
    owners: dict[str, str] = {}
    for part in parts:
        for oid in part["obligation_ids"]:
            owners[oid] = part["id"]
    if len(owners) != len(mapping):
        return _fallback("incomplete_assignment", revision=revision)

    structural = evaluation.get("structural", {})
    if not isinstance(structural, dict) or structural.get("completeness") != "complete":
        return _fallback("incomplete_structural_evidence", revision=revision)
    if structural.get("unknowns", []) != []:
        return _fallback("unresolved_structural_unknowns", revision=revision)
    if not isinstance(structural.get("evidence_refs"), list) or not structural["evidence_refs"]:
        return _fallback("missing_verified_structural_evidence", revision=revision)

    # Atomic grouping from approved mapping facts and verified repository links.
    parent = {oid: oid for oid in owners}
    def root(oid: str) -> str:
        while parent[oid] != oid:
            oid = parent[oid]
        return oid
    def union(a: str, b: str) -> None:
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    vp_to_obligations: dict[str, list[str]] = defaultdict(list)
    check_to_obligations: dict[str, list[dict]] = defaultdict(list)
    for item in mapping:
        oid = item["obligation_id"]
        for ref in item["requirement_or_case_ids"]:
            if ref.startswith("VP-"):
                vp_to_obligations[ref].append(oid)
        check = item.get("existing_check")
        if isinstance(check, str) and check:
            check_to_obligations[check].append(item)
    for values in vp_to_obligations.values():
        for oid in values[1:]:
            union(values[0], oid)
    for items in check_to_obligations.values():
        if any(item.get("artifact_action") in {"extend", "create"} for item in items):
            for item in items[1:]:
                union(items[0]["obligation_id"], item["obligation_id"])

    relations = structural.get("verified_relations", [])
    if not isinstance(relations, list):
        return _fallback("invalid_verified_relations", revision=revision)
    for relation in relations:
        if not isinstance(relation, dict):
            return _fallback("invalid_verified_relation", revision=revision)
        ids, evidence = relation.get("obligation_ids"), relation.get("evidence_refs")
        if (not isinstance(ids, list) or len(ids) != 2 or
            any(not isinstance(x, str) or x not in owners for x in ids) or
            not isinstance(evidence, list) or not evidence):
            return _fallback("unverified_or_unknown_dependency_edge", revision=revision)
        union(ids[0], ids[1])

    groups: dict[str, list[str]] = defaultdict(list)
    for oid in sorted(owners):
        groups[root(oid)].append(oid)
    mixed = [ids for ids in groups.values() if len({owners[oid] for oid in ids}) > 1]
    if mixed:
        if revision >= MAX_REVISIONS:
            return _fallback("bounded_adjustment_limit_reached", revision=revision)
        revised = {oid: owners[oid] for oid in owners}
        for component in mixed:
            target = min(owners[oid] for oid in component)
            for oid in component:
                revised[oid] = target
        rebuilt = [{"id": part["id"],
                    "obligation_ids": sorted(oid for oid, owner in revised.items() if owner == part["id"])}
                   for part in parts]
        if any(not x["obligation_ids"] for x in rebuilt):
            return _fallback("dependency_groups_not_parallelizable", revision=revision)
        return {
            "status": "reassessment_required",
            "decision_reasons": ["verified_cross_partition_dependency"],
            "partition_revision": revision + 1,
            "effective_partitions": rebuilt,
            "judge_trace": [], "prior_judge_invalidated": True,
            "dispatch_authorized": False, "requires_runtime_isolation": True,
            "scope_modified": False,
        }

    # Optional model advice is evaluated *only after* deterministic constraints.
    questions = expected_question_ids(mapping, owners, revision)
    judge = evaluation.get("judge")
    trace: list[dict[str, Any]] = []
    reasons: list[str] = []
    if isinstance(judge, dict) and judge.get("mode") == "advisory" and judge.get("status") == "ok":
        response = judge.get("response")
        judgments = response.get("judgments") if isinstance(response, dict) and response.get("ok") is True else None
        assessments = judge.get("assessments")
        stale = (judge.get("partition_revision") != revision or
                 judge.get("plan_fingerprint") != fingerprint or
                 judge.get("source_snapshot_fingerprint") != snapshot)
        if stale:
            reasons.append("judge_assessment_stale_ignored")
        elif (not isinstance(judgments, dict) or set(judgments) != set(questions)
              or any(not isinstance(v, dict) or not v for v in judgments.values())
              or not isinstance(assessments, list)
              or {x.get("question_id") for x in assessments if isinstance(x, dict)} != set(questions)
              or len(assessments) != len(questions)
              or any(not isinstance(x, dict) or x.get("outcome") not in OUTCOMES for x in assessments)):
            reasons.append("judge_response_malformed_ignored")
        else:
            for item in assessments:
                trace.append({"question_id": item["question_id"], "outcome": item["outcome"],
                              "assessment_ref": item.get("assessment_ref"),
                              "raw_response_present": item["question_id"] in judgments})
            unresolved = [x for x in assessments if x["outcome"] in
                          {"potential_dependency", "insufficient_context"}]
            closed = evaluation.get("resolved_judge_concerns", [])
            closed_map = {x.get("question_id"): x for x in closed if isinstance(x, dict)} if isinstance(closed, list) else {}
            for item in unresolved:
                refutation = closed_map.get(item["question_id"], {})
                if (item["outcome"] == "insufficient_context" or
                    refutation.get("resolution") != "refuted_by_verified_evidence" or
                    not isinstance(refutation.get("evidence_refs"), list) or
                    not refutation["evidence_refs"]):
                    return _fallback("unresolved_judge_concern", revision=revision, trace=trace)
            if unresolved:
                reasons.append("judge_disagreement_refuted_by_verified_evidence")
            if any(x["outcome"] == "requires_isolation" for x in assessments):
                reasons.append("judge_identified_isolation_requirement")
    else:
        reasons.append("judge_unavailable_or_disabled_deterministic_only")

    return {
        "status": "two_partition_candidate",
        "decision_reasons": reasons or ["verified_candidate_no_semantic_concerns"],
        "partition_revision": revision,
        "effective_partitions": [{"id": p["id"], "obligation_ids": list(p["obligation_ids"])} for p in parts],
        "judge_trace": trace, "expected_judge_question_ids": questions,
        "dispatch_authorized": False, "requires_runtime_isolation": True,
        "scope_modified": False, "plan_fingerprint": fingerprint,
        "source_snapshot_fingerprint": snapshot,
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--assessment", required=True, type=Path)
    args = parser.parse_args()
    result = reduce_policy(json.loads(args.plan.read_text(encoding="utf-8")),
                           json.loads(args.assessment.read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0  # Sequential fallback is a safe policy outcome, not a CLI failure.

if __name__ == "__main__":
    raise SystemExit(main())
