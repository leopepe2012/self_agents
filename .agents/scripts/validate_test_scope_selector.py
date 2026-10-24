#!/usr/bin/env python3
"""Validate the impact-aware test-scope selector contract across orchestration surfaces."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
ROOT = DEFAULT_ROOT
errors: list[str] = []

SELECTOR_PATH = Path(".agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md")
ARCHIVED_SELECTOR_PATH = Path(
    ".agents/orchestration/contracts/archived/SEMANTIC_SELECTOR_RESOLVER.md"
)
TESTING_CONTRACT_PATH = Path(".agents/orchestration/contracts/TESTING_CONTRACT.md")
DISPATCH_CONTRACT_PATH = Path(".agents/orchestration/contracts/DISPATCH_CONTRACT.md")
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


def load_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        fail(path, f"cannot read JSON artifact: {exc}")
        return None
    except json.JSONDecodeError as exc:
        fail(path, f"invalid JSON artifact: {exc.msg}")
        return None
    if not isinstance(value, dict):
        fail(path, "JSON artifact must be an object")
        return None
    return value


def strings(value: Any, label: str, path: Path) -> list[str] | None:
    if not isinstance(value, list) or not value or any(not isinstance(item, str) or not item for item in value):
        fail(path, f"{label} must be a non-empty list of strings")
        return None
    if len(value) != len(set(value)):
        fail(path, f"{label} must not contain duplicates")
    return value


def workspace_path(value: Any, label: str, path: Path) -> Path | None:
    if not isinstance(value, str) or not value:
        fail(path, f"{label} must be a non-empty workspace-relative path")
        return None
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        fail(path, f"{label} must stay inside the workspace")
        return None
    return candidate


def resolved_workspace_path(relative: Path, label: str, path: Path) -> Path | None:
    candidate = (ROOT / relative).resolve()
    try:
        candidate.relative_to(ROOT)
    except ValueError:
        fail(path, f"{label} resolves outside the workspace")
        return None
    return candidate


def snapshot(value: Any, label: str, path: Path) -> tuple[str, tuple[tuple[str, str], ...]] | None:
    if not isinstance(value, dict) or not isinstance(value.get("ref"), str) or not value["ref"]:
        fail(path, f"{label}.ref must be a non-empty string")
        return None
    files = value.get("files")
    if not isinstance(files, list) or not files:
        fail(path, f"{label}.files must be a non-empty list")
        return None
    pairs: list[tuple[str, str]] = []
    for entry in files:
        if not isinstance(entry, dict):
            fail(path, f"{label}.files entries must be objects")
            continue
        relative = workspace_path(entry.get("path"), f"{label}.files.path", path)
        digest = entry.get("sha256")
        if relative is None:
            continue
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            fail(path, f"{label}.files.sha256 must be a lowercase SHA-256 digest")
            continue
        source = resolved_workspace_path(relative, label, path)
        if source is None:
            continue
        if not source.is_file():
            fail(path, f"{label}.files path does not exist: {relative.as_posix()}")
        elif hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            fail(path, f"{label}.files snapshot does not match current input: {relative.as_posix()}")
        pairs.append((relative.as_posix(), digest))
    if len(pairs) != len(set(pairs)) or len({name for name, _ in pairs}) != len(pairs):
        fail(path, f"{label}.files paths must be unique")
    return value["ref"], tuple(sorted(pairs))


def source(value: Any, test_ids: list[str] | None, path: Path) -> tuple[str, str] | None:
    if not isinstance(value, dict):
        fail(path, "test_source must be an object")
        return None
    module = value.get("module")
    file_path = workspace_path(value.get("file"), "test_source.file", path)
    if not isinstance(module, str) or not module or any(not part.isidentifier() for part in module.split(".")):
        fail(path, "test_source.module must be a dotted Python module name")
        return None
    if file_path is None:
        return None
    if file_path.suffix != ".py" or file_path.stem != module.rsplit(".", 1)[-1]:
        fail(path, "test_source module/file identity does not match")
    resolved_file = resolved_workspace_path(file_path, "test_source.file", path)
    if resolved_file is not None and not resolved_file.is_file():
        fail(path, f"test_source file does not exist: {file_path.as_posix()}")
    if test_ids:
        for test_id in test_ids:
            parts = test_id.split(".")
            if len(parts) < 3 or any(not part.isidentifier() for part in parts) or not test_id.startswith(f"{module}."):
                fail(path, "expected_test_ids must be explicit method IDs from test_source.module")
                break
    return module, file_path.as_posix()


def validate_execution_artifacts(plan_path: Path, evidence_path: Path) -> None:
    plan, evidence = load_json(plan_path), load_json(evidence_path)
    if plan is None or evidence is None:
        return
    for key in ("interface_version", "workflow_id", "workflow_name", "phase", "workspace_root", "source_snapshot_ref", "groups"):
        if key not in plan:
            fail(plan_path, f"missing required plan key: {key}")
    if plan.get("interface_version") != 1:
        fail(plan_path, "interface_version must be 1")
    if plan.get("phase") not in {"PRE_IMPLEMENT_TESTING", "TESTING"}:
        fail(plan_path, "phase must be PRE_IMPLEMENT_TESTING or TESTING")
    if not all(isinstance(plan.get(key), str) and plan[key] for key in ("workflow_id", "workflow_name", "source_snapshot_ref")):
        fail(plan_path, "workflow identity and source_snapshot_ref must be non-empty strings")
    if Path(str(plan.get("workspace_root", ""))).resolve() != ROOT:
        fail(plan_path, "workspace_root must identify the validation workspace")
    groups = plan.get("groups")
    if not isinstance(groups, list) or not groups:
        fail(plan_path, "groups must be a non-empty list")
        return
    raw_ids = [group.get("id") for group in groups if isinstance(group, dict) and isinstance(group.get("id"), str) and group["id"]]
    if len(raw_ids) != len(set(raw_ids)):
        fail(plan_path, "group ids must be unique")
    valid_groups: list[dict[str, Any]] = []
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("id"), str) or not group["id"]:
            fail(plan_path, "group id must be a non-empty string")
            continue
        group_id = group["id"]
        cases = strings(group.get("case_ids"), f"group {group_id}.case_ids", plan_path)
        expected = strings(group.get("expected_test_ids"), f"group {group_id}.expected_test_ids", plan_path)
        if group.get("granularity") != "method":
            fail(plan_path, f"group {group_id}.granularity must be method for scoped unittest")
        cwd = workspace_path(group.get("cwd"), f"group {group_id}.cwd", plan_path)
        if cwd is not None:
            resolved_cwd = resolved_workspace_path(cwd, f"group {group_id}.cwd", plan_path)
            if resolved_cwd is not None and not resolved_cwd.is_dir():
                fail(plan_path, f"group {group_id}.cwd does not exist")
        group_source = source(group.get("test_source"), expected, plan_path)
        group_snapshot = snapshot(group.get("input_snapshot"), f"group {group_id}.input_snapshot", plan_path)
        if group_source is not None and group_snapshot is not None and group_source[1] not in {name for name, _ in group_snapshot[1]}:
            fail(plan_path, f"group {group_id}.input_snapshot must include test_source.file")
        if cases is not None and expected is not None and group_source is not None and group_snapshot is not None:
            valid_groups.append({"id": group_id, "cases": cases, "expected": expected, "source": group_source, "snapshot": group_snapshot})
    selected = [group for group in valid_groups if group["id"] == evidence.get("group_id")]
    if len(selected) != 1:
        fail(evidence_path, "evidence.group_id must identify exactly one plan group")
        return
    group = selected[0]
    for key in ("interface_version", "workflow_id", "workflow_name", "phase", "group_id", "case_ids", "workspace_root", "test_source", "expected_test_ids", "resolved_test_ids", "executed_test_ids", "outcomes", "input_snapshot", "post_input_snapshot", "snapshot_match", "exit_code", "duration_seconds"):
        if key not in evidence:
            fail(evidence_path, f"missing required evidence key: {key}")
    for key in ("interface_version", "workflow_id", "workflow_name", "phase", "workspace_root"):
        if evidence.get(key) != plan.get(key):
            fail(evidence_path, f"evidence {key} does not match execution plan")
    evidence_cases = strings(evidence.get("case_ids"), "evidence.case_ids", evidence_path)
    evidence_expected = strings(evidence.get("expected_test_ids"), "evidence.expected_test_ids", evidence_path)
    resolved = strings(evidence.get("resolved_test_ids"), "evidence.resolved_test_ids", evidence_path)
    executed = strings(evidence.get("executed_test_ids"), "evidence.executed_test_ids", evidence_path)
    evidence_source = source(evidence.get("test_source"), evidence_expected, evidence_path)
    evidence_snapshot = snapshot(evidence.get("input_snapshot"), "evidence.input_snapshot", evidence_path)
    post_snapshot = snapshot(evidence.get("post_input_snapshot"), "evidence.post_input_snapshot", evidence_path)
    if evidence.get("snapshot_match") is not True:
        fail(evidence_path, "snapshot_match must be true for adopted scoped evidence")
    if evidence.get("snapshot_error") is not None:
        fail(evidence_path, "snapshot_error rejects adopted scoped evidence")
    if not isinstance(evidence.get("exit_code"), int) or isinstance(evidence.get("exit_code"), bool):
        fail(evidence_path, "exit_code must be an integer")
    if not isinstance(evidence.get("duration_seconds"), (int, float)) or isinstance(evidence.get("duration_seconds"), bool) or not math.isfinite(evidence["duration_seconds"]) or evidence["duration_seconds"] < 0:
        fail(evidence_path, "duration_seconds must be a non-negative number")
    outcomes = evidence.get("outcomes")
    if not isinstance(outcomes, dict):
        fail(evidence_path, "outcomes must be an object keyed by executed test ID")
        return
    if None in (evidence_cases, evidence_expected, resolved, executed, evidence_source, evidence_snapshot, post_snapshot):
        return
    if evidence_cases != group["cases"] or evidence_expected != group["expected"]:
        fail(evidence_path, "evidence case_ids or expected_test_ids do not match the selected plan group")
    if evidence_source != group["source"]:
        fail(evidence_path, "evidence test_source does not match the selected plan group")
    if evidence_snapshot != group["snapshot"]:
        fail(evidence_path, "evidence input_snapshot does not match the selected plan group")
    elif evidence_source[1] not in {name for name, _ in evidence_snapshot[1]}:
        fail(evidence_path, "evidence input_snapshot must include test_source.file")
    if post_snapshot != group["snapshot"]:
        fail(evidence_path, "post_input_snapshot does not match the selected plan group")
    if post_snapshot != evidence_snapshot:
        fail(evidence_path, "post_input_snapshot does not match evidence input_snapshot")
    if set(resolved) != set(group["expected"]) or set(executed) != set(group["expected"]):
        fail(evidence_path, "expected, resolved, and executed test IDs must match exactly")
    if set(outcomes) != set(executed):
        fail(evidence_path, "outcomes must cover each executed test ID exactly")
    allowed = {"passed", "failed", "skipped", "expected_failure", "unexpected_success", "error"}
    if any(not isinstance(value, str) or value not in allowed for value in outcomes.values()):
        fail(evidence_path, "outcomes contain an unsupported result")
    if plan["phase"] == "TESTING" and (evidence.get("exit_code") != 0 or any(value != "passed" for value in outcomes.values())):
        fail(evidence_path, "TESTING scoped evidence requires passed outcomes and exit_code 0")
    if plan["phase"] == "PRE_IMPLEMENT_TESTING":
        outcome_values = set(outcomes.values())
        passed = evidence.get("exit_code") == 0 and outcome_values == {"passed"}
        if passed:
            if evidence.get("pre_classification") != "passed":
                fail(evidence_path, "fully passing PRE evidence requires pre_classification 'passed'")
        else:
            if "error" in outcome_values:
                fail(evidence_path, "PRE error outcomes cannot satisfy readiness or expected_red")
            if evidence.get("pre_classification") != "expected_red":
                fail(evidence_path, "non-passing PRE evidence requires pre_classification 'expected_red'")
            if evidence.get("expected_red_reason") != "behavioral_mismatch":
                fail(evidence_path, "PRE expected_red evidence requires expected_red_reason 'behavioral_mismatch'")
            if not outcome_values <= {"passed", "failed"} or "failed" not in outcome_values or evidence.get("exit_code") == 0:
                fail(evidence_path, "PRE expected_red evidence requires passed/failed outcomes, a failure, and nonzero exit_code")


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
        "assessment_ref":
            "missing semantic-to-final decision linkage",
        "source_change_ref":
            "missing telemetry cycle correlation key",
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


def validate_archived_resolver() -> None:
    content = read_text(ARCHIVED_SELECTOR_PATH)
    if not content:
        return

    markers = {
        "unexpectedly_broad":
            "missing oversized-frontier guard",
        "strong_impact":
            "missing normalized semantic outcomes",
        "narrowing_eligible":
            "missing policy-outcome trace",
        "Shadow Calibration Telemetry":
            "missing shadow calibration telemetry contract",
        "classification: production_code":
            "missing production-failure calibration signal classification",
        "one global narrowing threshold":
            "missing no-global-threshold calibration invariant",
        "The initial operational mode is `disabled`.":
            "archived resolver must keep disabled as the initial semantic-selector mode",
        "`jev_judge_batch`":
            "archived resolver must wire the Jev batch resolver",
        "Build one shared state":
            "archived resolver must use one shared state for batch assessment",
        "`semantic_selector.fallback_reason`":
            "archived resolver must record resolver fallback reason",
        "Resolver failure alone must not block `TESTING`":
            "archived resolver failure must fail open to conservative testing",
    }
    for marker, message in markers.items():
        require(ARCHIVED_SELECTOR_PATH, content, marker, message)

    normalized = " ".join(content.split())
    if "must explicitly forbid inference of undocumented dependencies" not in normalized:
        fail(
            ROOT / ARCHIVED_SELECTOR_PATH,
            "archived resolver must constrain resolver dependency inference",
        )


def validate_testing_contract() -> None:
    content = read_text(TESTING_CONTRACT_PATH)
    if not content:
        return

    markers = {
        "selection_source:":
            "test execution decisions must expose selection provenance",
        "assessment_ref:":
            "test execution decisions must link semantic assessment provenance",
    }
    for marker, message in markers.items():
        require(TESTING_CONTRACT_PATH, content, marker, message)

    dispatch = read_text(DISPATCH_CONTRACT_PATH)
    require(
        DISPATCH_CONTRACT_PATH,
        dispatch,
        "complete current `test_execution_plan`",
        "dispatch contract must carry the complete current test execution plan",
    )


def validate_workflow_references() -> None:
    for relative in WORKFLOW_PATHS:
        content = read_text(relative)
        if not content:
            continue
        require(
            relative,
            content,
            "[`TEST_SCOPE_SELECTOR.md`](../contracts/TEST_SCOPE_SELECTOR.md)",
            "workflow must reference the shared test-scope selector contract",
        )
        require(
            relative,
            content,
            "initial semantic-resolver mode is `disabled`",
            "workflow must preserve deterministic disabled rollout",
        )
        require(
            relative,
            content,
            "shadow only for a recorded calibration objective",
            "workflow must limit shadow to recorded calibration",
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
    parser.add_argument("--execution-plan", type=Path, help="Scoped execution plan JSON.")
    parser.add_argument("--evidence", type=Path, help="Scoped runner evidence JSON.")
    return parser.parse_args()


def main(
    root: Path = DEFAULT_ROOT,
    execution_plan: Path | None = None,
    evidence: Path | None = None,
) -> int:
    configure_root(root)
    validate_selector_spec()
    validate_archived_resolver()
    validate_testing_contract()
    validate_workflow_references()
    validate_agent_handoffs()
    validate_jev_extension()

    if (execution_plan is None) != (evidence is None):
        fail(ROOT, "--execution-plan and --evidence must be provided together")
    elif execution_plan is not None and evidence is not None:
        validate_execution_artifacts(execution_plan.resolve(), evidence.resolve())

    if errors:
        print("Test-scope selector contract validation FAILED:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(
        "Test-scope selector contract validation passed: selector policy, agent handoffs, "
        "workflow references, rollout policy, Jev batch wiring, and scoped execution evidence are consistent."
    )
    return 0


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(main(args.root, args.execution_plan, args.evidence))
