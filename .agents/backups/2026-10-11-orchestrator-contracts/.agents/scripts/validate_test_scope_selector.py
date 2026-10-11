#!/usr/bin/env python3
"""Validate the impact-aware test-scope selector contract across orchestration surfaces."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
ROOT = DEFAULT_ROOT
errors: list[str] = []

SELECTOR_PATH = Path(".agents/orchestration/TEST_SCOPE_SELECTOR.md")
ORCHESTRATOR_PATH = Path(".agents/orchestration/ORCHESTRATOR.md")
PLANNER_PATH = Path(".agents/agent_instructions/planner.md")
IMPLEMENTER_PATH = Path(".agents/agent_instructions/implementer.md")
TESTER_PATH = Path(".agents/agent_instructions/tester.md")
JEV_INDEX_PATH = Path(".omp/extensions/jev/index.ts")
JEV_README_PATH = Path(".omp/extensions/jev/README.md")

WORKFLOW_PATHS = (
    Path(".agents/orchestration/wf_feature_development/WORKFLOW.md"),
    Path(".agents/orchestration/wf_bug_resolving/WORKFLOW.md"),
    Path(".agents/orchestration/wf_quick_update/WORKFLOW.md"),
    Path(".agents/orchestration/wf_code_review/WORKFLOW.md"),
)


def show(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def fail(path: Path, message: str) -> None:
    errors.append(f"{show(path)}: {message}")


def read_text(relative: Path) -> str:
    path = ROOT / relative
    if not path.is_file():
        fail(path, "missing required file")
        return ""
    return path.read_text(encoding="utf-8")


def require(relative: Path, content: str, marker: str, message: str) -> None:
    if marker not in content:
        fail(ROOT / relative, message)


def validate_selector_spec() -> None:
    content = read_text(SELECTOR_PATH)
    if not content:
        return

    markers = {
        "Impact discovery establishes what is structurally related":
            "missing impact-discovery / semantic-resolution ownership boundary",
        "A case without a verified structural relation must not enter the semantic candidate frontier":
            "missing verified-relation frontier invariant",
        "Medium/low structural confidence must not be narrowed by a semantic resolver":
            "missing structural-confidence narrowing guard",
        "unexpectedly_broad":
            "missing oversized-frontier guard",
        "strong_impact":
            "missing normalized semantic outcomes",
        "narrowing_eligible":
            "missing policy-outcome trace",
        "assessment_ref":
            "missing semantic-to-final decision linkage",
        "Shadow Calibration Telemetry":
            "missing shadow calibration telemetry contract",
        "source_change_ref":
            "missing telemetry cycle correlation key",
        "classification: production_code":
            "missing production-failure calibration signal classification",
        "one global narrowing threshold":
            "missing no-global-threshold calibration invariant",
        "Pre-implementation phase is outside this selector":
            "missing pre-phase selector exclusion",
        "Jev is not invoked in `PRE_IMPLEMENT_TESTING`":
            "missing no-Jev-in-PRE declaration",
        "the first post-implementation cycle fresh-runs every direct base obligation":
            "missing initial post-cycle fresh-run rule for direct base obligations",
        "pre-implementation evidence is not reusable by `TESTING`":
            "missing pre-evidence non-reuse rule",
        "`implementation_feedback` is not reusable":
            "missing implementation_feedback non-reuse rule",
        "rerun the check that exposed the repaired defect":
            "missing detecting-check rerun rule",
        "Always rebuild impact assessment from the **current remediation delta**":
            "missing remediation-delta selection rule",
    }
    for marker, message in markers.items():
        require(SELECTOR_PATH, content, marker, message)


def validate_orchestrator() -> None:
    content = read_text(ORCHESTRATOR_PATH)
    if not content:
        return

    markers = {
        "The initial operational mode is `shadow`":
            "orchestrator must declare shadow as the initial semantic-selector mode",
        "`jev_judge_batch`":
            "orchestrator must wire the Jev batch resolver",
        "Build one shared state":
            "orchestrator must use one shared state for batch assessment",
        "`semantic_selector.fallback_reason`":
            "orchestrator must record resolver fallback reason",
        "Resolver failure alone must not block `TESTING`":
            "resolver failure must fail open to conservative testing",
        "complete current `test_execution_plan`":
            "TESTING dispatch must carry the complete current test execution plan",
        "selection_source:":
            "test execution decisions must expose selection provenance",
        "assessment_ref:":
            "test execution decisions must link semantic assessment provenance",
    }
    for marker, message in markers.items():
        require(ORCHESTRATOR_PATH, content, marker, message)

    normalized = " ".join(content.split())
    if "must explicitly forbid inference of undocumented dependencies" not in normalized:
        fail(
            ROOT / ORCHESTRATOR_PATH,
            "orchestrator must constrain resolver dependency inference",
        )


def validate_workflow_references() -> None:
    for relative in WORKFLOW_PATHS:
        content = read_text(relative)
        if not content:
            continue
        require(
            relative,
            content,
            "[`TEST_SCOPE_SELECTOR.md`](../TEST_SCOPE_SELECTOR.md)",
            "workflow must reference the shared test-scope selector contract",
        )
        require(
            relative,
            content,
            "initial semantic-resolver mode is `shadow`",
            "workflow must preserve shadow-first rollout",
        )
        require(
            relative,
            content,
            "conservative fallback",
            "workflow must preserve conservative resolver fallback",
        )


def validate_agent_handoffs() -> None:
    planner = read_text(PLANNER_PATH)
    implementer = read_text(IMPLEMENTER_PATH)
    tester = read_text(TESTER_PATH)

    if planner:
        for marker, message in {
            "`impact_targets` should identify the behavior, contract, consumer, dependency surface, or state transition":
                "planner must define semantic impact-target quality",
            "must not predict the final per-cycle test scope":
                "planner must not own runtime selector decisions",
        }.items():
            require(PLANNER_PATH, planner, marker, message)

    if implementer:
        for marker in (
            "impact_handoff:",
            "changed_files:",
            "changed_symbols:",
            "verified_consumers:",
            "verified_dependencies:",
            "behavior_refs:",
            "risk_signals:",
            "verification_relevant_gaps:",
        ):
            require(
                IMPLEMENTER_PATH,
                implementer,
                marker,
                f"implementer impact_handoff missing {marker.rstrip(':')}",
            )
        require(
            IMPLEMENTER_PATH,
            implementer,
            "Do not select regression cases",
            "implementer must not own regression-case selection",
        )

    if tester:
        require(
            TESTER_PATH,
            tester,
            "informational selector trace only",
            "tester must treat semantic-selector provenance as informational",
        )
        require(
            TESTER_PATH,
            tester,
            "Do not call Jev or another semantic resolver, reinterpret its probability/outcome",
            "tester must not invoke semantic resolver independently",
        )


def validate_jev_extension() -> None:
    index = read_text(JEV_INDEX_PATH)
    readme = read_text(JEV_README_PATH)

    if index:
        require(JEV_INDEX_PATH, index, 'name: "jev_judge"', "legacy jev_judge tool must remain registered")
        require(JEV_INDEX_PATH, index, 'name: "jev_judge_batch"', "jev_judge_batch tool must be registered")
        require(JEV_INDEX_PATH, index, "const questions = buildQuestionMap(input.questions);", "batch tool must validate/build named question maps")

        batch_pos = index.find('name: "jev_judge_batch"')
        parse_pos = index.find("batchParameterSchema.parse(params)", batch_pos)
        build_pos = index.find("buildQuestionMap(input.questions)", batch_pos)
        client_pos = index.find("getClient().systemOne", batch_pos)
        request_pos = index.find("questions,", client_pos)

        if batch_pos >= 0 and (
            parse_pos < 0
            or build_pos < 0
            or client_pos < 0
            or not (batch_pos < parse_pos < build_pos < client_pos)
        ):
            fail(
                ROOT / JEV_INDEX_PATH,
                "batch validation/build must precede TypeSafe client/network invocation",
            )
        if client_pos >= 0 and request_pos < 0:
            fail(
                ROOT / JEV_INDEX_PATH,
                "batch SDK request must send the validated question map",
            )

    if readme:
        require(JEV_README_PATH, readme, "jev_judge_batch", "Jev README must document batch judgments")
        require(
            JEV_README_PATH,
            readme,
            "one shared state",
            "Jev README must document shared-state batch semantics",
        )


def configure_root(root: Path) -> None:
    global ROOT
    ROOT = root.resolve()
    errors.clear()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="Repository root to validate. Defaults to the validator's repository.",
    )
    return parser.parse_args()


def main(root: Path = DEFAULT_ROOT) -> int:
    configure_root(root)
    validate_selector_spec()
    validate_orchestrator()
    validate_workflow_references()
    validate_agent_handoffs()
    validate_jev_extension()

    if errors:
        print("Test-scope selector contract validation FAILED:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(
        "Test-scope selector contract validation passed: selector policy, agent handoffs, "
        "workflow references, shadow rollout, and Jev batch wiring are consistent."
    )
    return 0


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(main(args.root))
