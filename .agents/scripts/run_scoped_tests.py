#!/usr/bin/env python3
"""Run an explicit unittest method group and emit identity-checked evidence."""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import io
import json
import os
import sys
import time
import unittest
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]


class ScopedInputError(ValueError):
    """Raised when a plan cannot be proven safe to execute."""


def workspace_path(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ScopedInputError(f"{label} must be a non-empty workspace-relative path")
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ScopedInputError(f"{label} must stay inside the workspace")
    resolved = (ROOT / candidate).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ScopedInputError(f"{label} must stay inside the workspace") from exc
    return resolved


def safe_snapshot(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not isinstance(value.get("ref"), str) or not value["ref"]:
        raise ScopedInputError(f"{label}.ref must be a non-empty string")
    files = value.get("files")
    if not isinstance(files, list) or not files:
        raise ScopedInputError(f"{label}.files must be a non-empty list")
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise ScopedInputError(f"{label}.files entries must be objects")
        relative = workspace_path(entry.get("path"), f"{label}.files.path")
        relative_name = relative.relative_to(ROOT).as_posix()
        digest = entry.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ScopedInputError(f"{label}.files.sha256 must be a lowercase SHA-256 digest")
        if relative_name in seen:
            raise ScopedInputError(f"{label}.files paths must be unique")
        seen.add(relative_name)
        if not relative.is_file():
            raise ScopedInputError(f"{label}.files path does not exist: {relative_name}")
        actual = hashlib.sha256(relative.read_bytes()).hexdigest()
        if actual != digest:
            raise ScopedInputError(f"{label}.files snapshot does not match current input: {relative_name}")
        normalized.append({"path": relative_name, "sha256": digest})
    return {"ref": value["ref"], "files": normalized}


def current_snapshot(value: Any, label: str) -> dict[str, Any]:
    """Return the current fingerprints for the already validated snapshot paths."""
    if not isinstance(value, dict) or not isinstance(value.get("ref"), str) or not value["ref"]:
        raise ScopedInputError(f"{label}.ref must be a non-empty string")
    files = value.get("files")
    if not isinstance(files, list) or not files:
        raise ScopedInputError(f"{label}.files must be a non-empty list")
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise ScopedInputError(f"{label}.files entries must be objects")
        relative = workspace_path(entry.get("path"), f"{label}.files.path")
        relative_name = relative.relative_to(ROOT).as_posix()
        if relative_name in seen:
            raise ScopedInputError(f"{label}.files paths must be unique")
        seen.add(relative_name)
        if not relative.is_file():
            raise ScopedInputError(f"{label}.files path does not exist: {relative_name}")
        normalized.append(
            {"path": relative_name, "sha256": hashlib.sha256(relative.read_bytes()).hexdigest()}
        )
    return {"ref": value["ref"], "files": normalized}


def explicit_ids(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or not value or any(not isinstance(item, str) or not item for item in value):
        raise ScopedInputError(f"{label} must be an explicit non-empty list of test IDs")
    if len(value) != len(set(value)):
        raise ScopedInputError(f"{label} must not contain duplicate test IDs")
    return value


def load_plan(plan_path: Path, group_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ScopedInputError(f"could not read execution plan: {exc}") from exc
    if not isinstance(plan, dict):
        raise ScopedInputError("execution plan must be a JSON object")
    required = (
        "interface_version",
        "workflow_id",
        "workflow_name",
        "phase",
        "workspace_root",
        "source_snapshot_ref",
        "groups",
    )
    missing = [key for key in required if key not in plan]
    if missing:
        raise ScopedInputError(f"execution plan missing required keys: {', '.join(missing)}")
    if plan["interface_version"] != 1:
        raise ScopedInputError("interface_version must be 1")
    if plan["phase"] not in {"PRE_IMPLEMENT_TESTING", "TESTING"}:
        raise ScopedInputError("phase must be PRE_IMPLEMENT_TESTING or TESTING")
    if not all(isinstance(plan.get(key), str) and plan[key] for key in ("workflow_id", "workflow_name", "source_snapshot_ref")):
        raise ScopedInputError("workflow identity and source_snapshot_ref must be non-empty strings")
    if not isinstance(plan.get("workspace_root"), str) or Path(plan["workspace_root"]).resolve() != ROOT.resolve():
        raise ScopedInputError("workspace_root must identify the validation workspace")
    groups = plan["groups"]
    if not isinstance(groups, list) or not groups:
        raise ScopedInputError("groups must be a non-empty list")
    selected = [group for group in groups if isinstance(group, dict) and group.get("id") == group_id]
    if len(selected) != 1:
        raise ScopedInputError(f"group {group_id!r} must identify exactly one execution group")
    group = selected[0]
    cases = explicit_ids(group.get("case_ids"), f"group {group_id}.case_ids")
    expected = explicit_ids(group.get("expected_test_ids"), f"group {group_id}.expected_test_ids")
    if group.get("granularity") != "method":
        raise ScopedInputError(f"group {group_id}.granularity must be method")
    cwd = workspace_path(group.get("cwd"), f"group {group_id}.cwd")
    if not cwd.is_dir():
        raise ScopedInputError(f"group {group_id}.cwd does not exist")
    source_data = group.get("test_source")
    if not isinstance(source_data, dict):
        raise ScopedInputError(f"group {group_id}.test_source must be an object")
    module_name = source_data.get("module")
    source_file = workspace_path(source_data.get("file"), f"group {group_id}.test_source.file")
    if not isinstance(module_name, str) or not module_name or any(not part.isidentifier() for part in module_name.split(".")):
        raise ScopedInputError(f"group {group_id}.test_source.module must be a dotted Python module name")
    if source_file.suffix != ".py" or source_file.stem != module_name.rsplit(".", 1)[-1]:
        raise ScopedInputError(f"group {group_id}.test_source module/file identity does not match")
    if not source_file.is_file():
        raise ScopedInputError(f"group {group_id}.test_source file does not exist")
    prefix = f"{module_name}."
    if any(not test_id.startswith(prefix) or len(test_id.split(".")) < 3 for test_id in expected):
        raise ScopedInputError(f"group {group_id}.expected_test_ids must be explicit method IDs from test_source.module")
    input_snapshot = safe_snapshot(group.get("input_snapshot"), f"group {group_id}.input_snapshot")
    source_name = source_file.relative_to(ROOT).as_posix()
    if source_name not in {entry["path"] for entry in input_snapshot["files"]}:
        raise ScopedInputError(f"group {group_id}.input_snapshot must include test_source.file")
    group_copy = copy.deepcopy(group)
    group_copy["case_ids"] = cases
    group_copy["expected_test_ids"] = expected
    group_copy["cwd"] = cwd.relative_to(ROOT).as_posix()
    group_copy["test_source"] = {"module": module_name, "file": source_file.relative_to(ROOT).as_posix()}
    group_copy["input_snapshot"] = input_snapshot
    return plan, group_copy


def flatten(suite: unittest.TestSuite) -> Iterable[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


class RecordingResult(unittest.TextTestResult):
    """Collect one stable outcome for each explicitly started test."""

    def __init__(self, stream: io.TextIOBase, descriptions: bool, verbosity: int) -> None:
        super().__init__(stream, descriptions, verbosity)
        self.outcomes: dict[str, str] = {}
        self.started: list[str] = []

    def startTest(self, test: unittest.TestCase) -> None:
        test_id = test.id()
        self.started.append(test_id)
        super().startTest(test)

    def addSuccess(self, test: unittest.TestCase) -> None:
        self.outcomes[test.id()] = "passed"
        super().addSuccess(test)

    def addFailure(self, test: unittest.TestCase, err: Any) -> None:
        if self.outcomes.get(test.id()) != "error":
            self.outcomes[test.id()] = "failed"
        super().addFailure(test, err)

    def addError(self, test: unittest.TestCase, err: Any) -> None:
        self.outcomes[test.id()] = "error"
        super().addError(test, err)

    def addSubTest(self, test: unittest.TestCase, subtest: unittest.TestCase, err: Any) -> None:
        if err is not None:
            try:
                is_assertion_failure = issubclass(err[0], test.failureException)
            except (AttributeError, TypeError):
                is_assertion_failure = False
            outcome = "failed" if is_assertion_failure else "error"
            previous = self.outcomes.get(test.id())
            if previous != "error" or outcome == "error":
                self.outcomes[test.id()] = outcome
        super().addSubTest(test, subtest, err)

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:
        self.outcomes[test.id()] = "skipped"
        super().addSkip(test, reason)

    def addExpectedFailure(self, test: unittest.TestCase, err: Any) -> None:
        self.outcomes[test.id()] = "expected_failure"
        super().addExpectedFailure(test, err)

    def addUnexpectedSuccess(self, test: unittest.TestCase) -> None:
        self.outcomes[test.id()] = "unexpected_success"
        super().addUnexpectedSuccess(test)


def resolve_tests(group: dict[str, Any]) -> list[unittest.TestCase]:
    cwd = ROOT / group["cwd"]
    sys.path.insert(0, str(cwd))
    module_name = group["test_source"]["module"]
    source_file = ROOT / group["test_source"]["file"]
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        raise ScopedInputError(f"could not import test source {module_name}: {exc}") from exc
    module_file = getattr(module, "__file__", None)
    if not module_file or Path(module_file).resolve() != source_file.resolve():
        raise ScopedInputError(f"test source import identity does not match {group['test_source']['file']}")
    resolved: list[unittest.TestCase] = []
    loader = unittest.defaultTestLoader
    for test_id in group["expected_test_ids"]:
        try:
            relative_id = test_id[len(module_name) + 1 :]
            loaded_suite = loader.loadTestsFromName(relative_id, module)
            loaded = list(flatten(loaded_suite)) if isinstance(loaded_suite, unittest.TestSuite) else [loaded_suite]
        except Exception as exc:
            raise ScopedInputError(f"test ID {test_id!r} could not be resolved: {exc}") from exc
        if len(loaded) != 1 or loaded[0].id() != test_id:
            raise ScopedInputError(f"test ID {test_id!r} could not be resolved")
        resolved.append(loaded[0])
    return resolved


def execute(plan: dict[str, Any], group: dict[str, Any], output_path: Path) -> dict[str, Any]:
    tests = resolve_tests(group)
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0, resultclass=RecordingResult)
    started_at = time.monotonic()
    previous_cwd = Path.cwd()
    try:
        os.chdir(ROOT / group["cwd"])
        result = runner.run(unittest.TestSuite(tests))
    finally:
        os.chdir(previous_cwd)
    duration = time.monotonic() - started_at
    executed_ids = list(result.started)
    expected_ids = list(group["expected_test_ids"])
    if executed_ids != expected_ids:
        raise ScopedInputError("runner executed test IDs do not match expected_test_ids")
    try:
        post_snapshot = current_snapshot(group["input_snapshot"], f"group {group['id']}.post_input_snapshot")
        snapshot_match = post_snapshot == group["input_snapshot"]
        snapshot_error = None
    except ScopedInputError as exc:
        post_snapshot = None
        snapshot_match = False
        snapshot_error = str(exc)
    outcomes = {test_id: result.outcomes.get(test_id, "error") for test_id in executed_ids}
    exit_code = 0 if result.wasSuccessful() and set(outcomes.values()) == {"passed"} else 1
    if not snapshot_match:
        exit_code = 2
    evidence = {
        "interface_version": 1,
        "workflow_id": plan["workflow_id"],
        "workflow_name": plan["workflow_name"],
        "phase": plan["phase"],
        "group_id": group["id"],
        "case_ids": list(group["case_ids"]),
        "workspace_root": plan["workspace_root"],
        "test_source": copy.deepcopy(group["test_source"]),
        "expected_test_ids": expected_ids,
        "resolved_test_ids": expected_ids,
        "executed_test_ids": executed_ids,
        "outcomes": outcomes,
        "input_snapshot": copy.deepcopy(group["input_snapshot"]),
        "post_input_snapshot": post_snapshot,
        "snapshot_match": snapshot_match,
        "exit_code": exit_code,
        "duration_seconds": round(duration, 6),
        "output": stream.getvalue(),
    }
    if snapshot_error is not None:
        evidence["snapshot_error"] = snapshot_error
    if plan["phase"] == "PRE_IMPLEMENT_TESTING":
        outcome_values = set(outcomes.values())
        if exit_code == 0 and outcome_values == {"passed"}:
            evidence["pre_classification"] = "passed"
        elif (
            exit_code == 1
            and "failed" in outcome_values
            and outcome_values <= {"passed", "failed"}
            and not result.errors
        ):
            evidence["pre_classification"] = "expected_red"
            evidence["expected_red_reason"] = "behavioral_mismatch"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    return evidence


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True, help="Scoped execution plan JSON.")
    parser.add_argument("--group", required=True, help="Exact execution group ID.")
    parser.add_argument("--output", type=Path, required=True, help="Evidence JSON output path.")
    return parser.parse_args()


def main(plan_path: Path, group_id: str, output_path: Path) -> int:
    try:
        plan_path = plan_path.resolve()
        output_path = output_path.resolve()
        plan_path.relative_to(ROOT.resolve())
        output_path.relative_to(ROOT.resolve())
        plan, group = load_plan(plan_path, group_id)
        if output_path == plan_path:
            raise ScopedInputError("output must not overwrite the execution plan")
        protected_paths = {plan_path, ROOT / group["test_source"]["file"]}
        protected_paths.update(ROOT / entry["path"] for entry in group["input_snapshot"]["files"])
        if output_path in {path.resolve() for path in protected_paths}:
            raise ScopedInputError("output must not overwrite the test source or snapshotted inputs")
        evidence = execute(plan, group, output_path)
    except (ScopedInputError, OSError, ValueError) as exc:
        print(f"scoped runner error: {exc}", file=sys.stderr)
        return 2
    print(
        f"scoped runner executed {len(evidence['executed_test_ids'])} method(s) "
        f"for group {evidence['group_id']} with exit_code={evidence['exit_code']}"
    )
    return evidence["exit_code"]


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(main(args.plan, args.group, args.output))
