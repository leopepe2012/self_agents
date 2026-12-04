#!/usr/bin/env python3
"""Run one deterministic shard of a discovered test file."""

from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[2]
TESTS = REPO_ROOT / ".agents/tests"
PATTERN = "test_knowledge_default_activation.py"
DEFAULT_WEIGHT = 1

# Per-method seconds from CI run #96 on commit 0bceda5 (rounded).
WEIGHTS = {
    "test_b4_explicit_static_reuse_across_completed_instances": 105,
    "test_b4_authoritative_production_and_test_remediation_sources": 102,
    "test_b3_delivery_redelivery_and_review_lifecycle": 62,
    "test_b4_actual_bind_pre_revision_and_supplied_plan": 47,
    "test_active_direct_pre_revision": 11,
    "test_active_scope_expanding_remediation": 11,
    "test_b1_profile_preparation_lifecycle": 10,
    "test_b2_profile_protected_index_lifecycle": 10,
    "test_b2_profile_rejects_indexed_artifact_mismatch": 10,
    "test_active_feature_with_preparation": 10,
    "test_b2_profile_rejects_indexed_review_report_mismatch": 9,
    "test_active_quick": 6,
    "test_b2_profile_rejected_mutation_requires_reconciliation": 4,
    "test_legacy_active_blocked_terminal_readable_and_code_review_excluded": 1,
    "test_active_early_cancellation_has_real_transition_lineage": 1,
    "test_staged_release_boundary_and_profile_reader_compatibility": 0,
    "test_b2_profile_explicit_rejected_review": 9,
    "test_b3_signed_infrastructure_retry_extension_and_historical_replay": 9,
    "test_b2_profile_sealed_interruption_and_recovery": 9,
    "test_b2_profile_sealed_owner_retirement": 8,
    "test_b2_profile_rejects_indexed_dependency_mismatch": 8,
    "test_b1_profile_absent_lifecycle": 7,
    "test_active_greenfield_capture": 7,
    "test_active_bug": 6,
    "test_active_supplied_bug_plan": 6,
    "test_current_templates_and_default_bootstrap_all_delivery_routes": 6,
    "test_b2_profile_rejects_wrong_tester_projection": 6,
    "test_b2_profile_rejects_invalid_context_evidence": 4,
    "test_b2_profile_no_start_disposition": 4,
    "test_v5_pilot_and_native_terminal_shape_without_git": 1,
    "test_active_legacy_tester_refuses_before_writing_evidence": 0,
}

# shortcut: no Linux per-method timings for candidate integration yet; equal weights until the first PR run's
# "Slowest test durations" calibrate a table here.
WEIGHT_TABLES = {PATTERN: WEIGHTS, "test_knowledge_candidate_integration.py": {}}


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def discovered_cases(pattern: str = PATTERN) -> list[unittest.TestCase]:
    """Load the same test IDs `unittest discover` reports for this pattern."""
    suite = unittest.TestLoader().discover(str(TESTS), pattern=pattern, top_level_dir=str(TESTS))
    cases = list(flatten(suite))
    broken = [case for case in cases if isinstance(case, unittest.loader._FailedTest)]
    if broken:
        raise RuntimeError(f"discovery failed: {broken[0].id()}")
    return cases


def partition(test_ids, shard_count, weights=WEIGHTS):
    """Greedy longest-processing-time assignment; independent of input order.

    Known methods run heaviest first, ties by ID; unknown IDs follow sorted by
    ID with a default weight, so a new test is assigned and never skipped.
    """
    ids = list(test_ids)
    if shard_count < 1:
        raise ValueError("shard count must be at least 1")
    names = {test_id.rsplit(".", 1)[-1] for test_id in ids}
    stale = sorted(set(weights) - names)
    if stale:
        raise ValueError("weight table has no discovered method: " + ", ".join(stale))
    method = lambda test_id: test_id.rsplit(".", 1)[-1]
    known = sorted(((test_id, weights[method(test_id)]) for test_id in ids if method(test_id) in weights),
                   key=lambda item: (-item[1], item[0]))
    known_ids = {test_id for test_id, _ in known}
    unknown = sorted(test_id for test_id in ids if test_id not in known_ids)
    shards: list[list[str]] = [[] for _ in range(shard_count)]
    loads = [0] * shard_count
    for test_id, weight in known + [(test_id, DEFAULT_WEIGHT) for test_id in unknown]:
        index = min(range(shard_count), key=lambda number: (loads[number], number))
        shards[index].append(test_id)
        loads[index] += weight
    if any(not shard for shard in shards):
        raise ValueError("more shards than tests")
    return shards


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shard", type=int, required=True, help="1-based shard index")
    parser.add_argument("--of", type=int, required=True, help="total shard count")
    parser.add_argument("--pattern", default=PATTERN, help=f"test file pattern (default: {PATTERN})")
    parser.add_argument("--list", action="store_true", help="print the shard's test IDs without running")
    args = parser.parse_args(argv)
    try:
        cases = discovered_cases(args.pattern)
    except RuntimeError as exc:
        print(f"unittest_shard: {exc}", file=sys.stderr)
        return 2
    ids = [case.id() for case in cases]
    try:
        shards = partition(ids, args.of, WEIGHT_TABLES.get(args.pattern, {}))
    except ValueError as exc:
        print(f"unittest_shard: {exc}", file=sys.stderr)
        return 2
    flat = [test_id for shard in shards for test_id in shard]
    if len(flat) != len(set(flat)) or set(flat) != set(ids):
        print("unittest_shard: shards are not a disjoint cover of discovery", file=sys.stderr)
        return 2
    if not 1 <= args.shard <= args.of:
        print(f"unittest_shard: --shard must be between 1 and {args.of}", file=sys.stderr)
        return 2
    selected = shards[args.shard - 1]
    if args.list:
        print("\n".join(selected))
        return 0
    by_id = {case.id(): case for case in cases}
    result = unittest.TextTestRunner(verbosity=2, durations=0).run(
        unittest.TestSuite(by_id[test_id] for test_id in selected))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
