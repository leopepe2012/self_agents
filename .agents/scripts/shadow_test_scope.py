#!/usr/bin/env python3
"""Replay delivered TESTING cycles and show which reruns narrower rules would have reused.

Read-only and advisory: prints one JSON object and is never called by a workflow.
Rules and limits: .agents/domain/harness/test-scope-shadow.md
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json
import posixpath
import re
import shlex
import statistics
from collections import Counter
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path

from check_knowledge_targets import (BASELINE_V2, CheckError, digest_bytes, evidence_bytes, git, relative_posix,
                                     strict_json)
from knowledge_core import MUTATION, PREFIX, RESOLUTION, REVIEW, ROLES, pointer
from knowledge_plan_trace import declaration
from tester_stage import Refusal, require_safe_id

RULE_VERSION = 2
EVIDENCE_ERRORS = (CheckError, OSError, ValueError, LookupError, TypeError, AttributeError, ArithmeticError, RecursionError)
SCOPED_RUNNER = ".agents/scripts/run_scoped_tests.py"
RUNNER_NAME = re.compile(r"(?:(?<![\w.-])|-m)run_scoped_tests(?:\.py)?(?![\w.-])")
ABSOLUTE = re.compile(r"([A-Za-z]:)?/")
# Options after which Python still runs the program that follows; not -h, -V, or anything attached or unknown.
PYTHON_FLAGS = re.compile(r"-[bBdEIOPqRsSuv]+")
LAUNCHER_FLAGS = re.compile(PYTHON_FLAGS.pattern + r"|-[23](\.\d+)?")
UNITTEST_FLAGS = {"-v", "--verbose", "-q", "--quiet", "-f", "--failfast", "-c", "--catch", "-b", "--buffer", "--locals"}
LITERAL_TEST_FILE = re.compile(r"[\w.][\w./\\ -]*\.py")  # nothing a shell would expand
LITERAL_PATH = re.compile(LITERAL_TEST_FILE.pattern + r"|[\w.][\w.\\ -]*[/\\][\w./\\ -]*")
SHA256 = re.compile(r"[0-9a-f]{64}")
# Git mode and recorded file mode that mean the same file; Windows records 0666 for an ordinary file.
SAME_MODES = {("100644", 0o644), ("100644", 0o666), ("100755", 0o755)}


def expect(condition: bool, code: str) -> None:
    if not condition:
        raise CheckError(code, code)


def unique_index(rows: list, key: str) -> dict:
    index = {row[key]: row for row in rows}
    expect(len(index) == len(rows) and all(isinstance(name, str) for name in index), "ambiguous_case_ids")
    return index


def nonblank(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def explicit_ids(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(map(nonblank, value)) and len(set(value)) == len(value)


def same_ids(left: object, right: object) -> bool:
    return explicit_ids(left) and explicit_ids(right) and set(left) == set(right)


def workspace_relative(value: object) -> str | None:
    """Normalized path, or None unless it lexically stays in the workspace; the file system is never consulted."""
    if not nonblank(value):
        return None
    path = value.replace("\\", "/")
    normal = posixpath.normpath(path)
    # Normalizing would hide a parent segment, so look for it first.
    return normal if ".." not in path.split("/") and (normal == "." or relative_posix(normal)) else None


# --- Retained evidence ---------------------------------------------------------------------------------------


def pinned_refs(value: object) -> dict:
    """ref -> exact pointer for every pointer in a receipt field; one ref at two digests is ambiguous."""
    found, pending = {}, [value]
    while pending:
        item = pending.pop()
        if isinstance(item, list):
            pending += item
        elif isinstance(item, dict) and set(item) == {"ref", "sha256"}:
            # No digest, no pin: evidence_bytes would accept whatever bytes sit there now.
            if isinstance(item["sha256"], str):
                expect(found.setdefault(item["ref"], item) == item, "receipt_mismatch")
        elif isinstance(item, dict):
            pending += item.values()
    return found


def read_cycle(root: Path, workflow_id: str, ref: dict) -> dict:
    """Facts of one history entry. Without a phase the entry may hide a delivery."""
    cycle = {"workflow_id": workflow_id, "dispatch_id": None, "phase": None, "receipt": None, "status": "not_evaluable",
             "reason": None}
    try:
        read_verified(root, workflow_id, ref, cycle)
    except EVIDENCE_ERRORS as exc:
        cycle["reason"] = getattr(exc, "code", "evidence_invalid")
    return cycle


def read_verified(root: Path, workflow_id: str, ref: dict, cycle: dict) -> None:
    def load(value: dict, *, as_json: bool = True):
        return pointer(root, workflow_id, value, json=as_json, historical=True)

    resolution = load(ref)
    boundary = load(resolution["boundary"])
    dispatch_id = resolution["dispatch_id"]
    expect(resolution["contract"] == RESOLUTION and boundary["contract"] in (MUTATION, REVIEW)
           and resolution["workflow_id"] == boundary["workflow_id"] == workflow_id
           and isinstance(dispatch_id, str) and boundary["dispatch_id"] == dispatch_id, "boundary_mismatch")
    mutation = boundary["contract"] == MUTATION
    expect(not mutation or boundary["role"] == ROLES.get(boundary["state"]), "boundary_mismatch")
    # Only mutations have an entry in the result history.
    cycle.update(dispatch_id=dispatch_id, phase=boundary["state"], receipt=resolution.get("receipt") if mutation else None)
    if boundary["state"] != "TESTING":
        return
    expect(mutation, "boundary_mismatch")
    expect(resolution["receipt"] is not None or resolution["outcome"] == "accepted", "undelivered")
    receipt = load(resolution["receipt"])
    expect(receipt["dispatch_id"] == dispatch_id and receipt["boundary"] == resolution["boundary"]
           and receipt["intent_digest"] == boundary["intent_digest"]
           and receipt["ordinary_return"] == resolution["return"]
           and receipt["ordinary_evidence"] == resolution["diagnostic"]
           and receipt["ordinary_acceptance"] == resolution["acceptance"]
           and receipt["dispatch_claim"] == resolution["claim"], "receipt_mismatch")
    success = receipt["ordinary_success"]
    expect(isinstance(success, bool) and resolution["outcome"] == ("accepted" if success else "failed"),
           "receipt_mismatch")
    expect("tester_delivery" in receipt, "undelivered")
    expect(receipt["tester_plan"] == boundary["tester_plan"], "receipt_mismatch")
    acceptance = load(resolution["acceptance"])
    expect(acceptance["dispatch_id"] == dispatch_id and acceptance["schema"]["outcome"] == "valid"
           and acceptance["dispatch_boundary"]["outcome"] == "verified"
           and acceptance["transition"]["in_allowed_events"] is True
           and (acceptance["transition"]["proposed_event"] == "tests_passed") == success, "acceptance_unverified")

    # Later cycles reuse slots, so only the digest this receipt pinned counts: a missing or overwritten source
    # makes the cycle not evaluable instead of being judged from a later cycle's bytes.
    pinned = pinned_refs([receipt["tester_plan"], receipt["tester_delivery"], receipt["stage_dependencies"]])

    def retained(name: str, *, as_json: bool = True):
        # Receipts also pin workspace files, such as the verification plan, which `pointer` refuses.
        raw = evidence_bytes(root, name, pinned[name]["sha256"])
        return strict_json(raw, name, "evidence_unusable") if as_json else raw

    report = retained(receipt["tester_delivery"]["ref"])
    plan = retained(boundary["tester_plan"]["ref"])
    dependencies = receipt["stage_dependencies"]
    verification_ref = dependencies["verification_plan"]["ref"]
    expect((report["status"] == "passed") == success and report["status"] in ("passed", "failed", "blocked")
           and bool(report["cycle_token"]) and report["cycle_token"] == boundary["tester_cycle_token"]
           and report["test_execution_plan_ref"] == boundary["tester_plan"]["ref"]
           and report["verification_plan_ref"] == plan["verification_plan_ref"] == verification_ref
           and report["source_change_ref"] == plan["source_change_ref"] == dependencies["source_change_ref"]["ref"]
           and plan.get("workflow_id", workflow_id) == workflow_id, "report_mismatch")
    declared = declaration(retained(verification_ref, as_json=False), "verification_plan")
    expect(declared is not None, "unversioned_verification_plan")

    baseline = load(boundary["baseline"])
    # Same shape as changed_paths_v2, which cannot be called because it also reads live files.
    expect(set(baseline) == {"contract", "head", "entries"} and baseline["contract"] == BASELINE_V2
           and isinstance(baseline["head"], str)
           and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", baseline["head"]) is not None
           and isinstance(baseline["entries"], dict)
           and all(relative_posix(path) and (entry is None or (
                       isinstance(entry, dict) and set(entry) == {"sha256", "mode"}
                       and isinstance(entry["sha256"], str) and SHA256.fullmatch(entry["sha256"]) is not None
                       and type(entry["mode"]) is int and 0 <= entry["mode"] <= 0o7777))
                   for path, entry in baseline["entries"].items()), "baseline_invalid")
    selected = [case_id for group in plan["selected_cases"].values() for case_id in group]
    results = unique_index(report["case_results"], "case_id")
    expect(explicit_ids(selected) and set(results) <= set(selected), "ambiguous_case_ids")
    failures: dict = {}
    for row in report.get("failures", []):
        failures.setdefault(row.get("case_id"), set()).add(row.get("classification"))
    commands = (report.get("execution") or {}).get("commands") or []
    # The receipt's own delta also catches a test edit the report forgot to list.
    changes = [item["path"] for item in report.get("artifact_changes") or [] if item.get("action") != "kept"]
    changes += receipt.get("changed_paths") or []
    cycle.update(
        root=root, retained=pinned, read=retained, baseline=baseline, selected=selected, results=results,
        failures=failures, commands=[command_facts(item, selected) for item in commands],
        cases=unique_index(declared["verification_plan"]["cases"], "id"),
        changes={posixpath.normpath(path.replace("\\", "/")) for path in changes}, status="evaluated")


def command_facts(entry: dict | str, selected: list[str]) -> dict:
    """Optional report fields are unvalidated: anything unusable becomes None, never a guess."""
    entry = entry if isinstance(entry, dict) else {"command": entry}
    text, cwd, ids, seconds = (entry.get(key) for key in ("command", "cwd", "case_ids", "runner_seconds"))
    mapped = explicit_ids(ids) and set(ids) <= set(selected)
    # A JSON integer can exceed every float, and then it cannot be added to one.
    timed = (isinstance(seconds, (int, float)) and not isinstance(seconds, bool)
             and 0 <= seconds <= sys.float_info.max)
    return {"command": text if nonblank(text) else None, "cwd": cwd if isinstance(cwd, str) else None,
            "case_ids": ids if mapped else None, "runner_seconds": seconds if timed else None,
            "expansion_reason": entry.get("expansion_reason")}


# --- S1: whole-file runs -------------------------------------------------------------------------------------


def tokens(text: str) -> list[str]:
    """Shell words with operators split off; backslashes stay literal because reports carry Windows paths."""
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split, lexer.escape, lexer.commenters = True, "", ""
    return list(lexer)


def segments(words: list[str]) -> list[list[str]]:
    """Simple commands of one command line, without redirections."""
    found, redirected = [[]], False
    for word in words:
        if set(word) <= set("();<>|&") and word:
            redirected = "<" in word or ">" in word
            if not redirected:
                found.append([])
            elif found[-1] and found[-1][-1].isdigit():
                found[-1].pop()  # file descriptor, as in 2>&1
        elif redirected:
            redirected = False  # a redirection takes only its target
        else:
            found[-1].append(word)
    return found


def file_name(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def without_assignments(words: list[str]) -> list[str]:
    while words and re.match(r"[A-Za-z_]\w*=", words[0]):
        words = words[1:]
    return words


def python_arguments(words: list[str]) -> list[str]:
    """What a Python command runs, from its script, -m, -c or - onwards; empty when that is not certain."""
    program = re.fullmatch(r"(python|py)[\d.]*w?(\.exe)?", file_name(words[0]).lower())
    if program is None:
        return []
    flags = PYTHON_FLAGS if program[1] == "python" else LAUNCHER_FLAGS
    index = 1
    while index < len(words) and words[index].startswith("-") and words[index] not in ("-m", "-c", "-"):
        if words[index] in ("-X", "-W"):
            index += 1  # its value
        elif not flags.fullmatch(words[index]):
            return []
        index += 1
    return words[index:]


def unittest_kind(words: list[str]) -> str:
    if "unittest" not in words:
        return "not_evaluated"
    words = python_arguments(without_assignments(words))
    if words[:2] != ["-m", "unittest"]:
        return "unknown"
    arguments = iter(words[2:])
    kinds = set()
    for word in arguments:
        if word == "discover" and not kinds:
            return "whole_file"
        if word in ("-k", "--durations"):
            next(arguments, None)
        elif word.startswith("-"):
            if word not in UNITTEST_FLAGS:
                return "unknown"
        else:
            kinds.add(target_kind(word))
    if not kinds or "whole_file" in kinds:
        return "whole_file"  # without a target unittest falls back to discovery
    return "unknown" if "unknown" in kinds else "exact"


def target_kind(target: str) -> str:
    if target.endswith(".py") or "/" in target or "\\" in target:
        return "whole_file"
    parts = target.split(".")
    if not all(part.isidentifier() for part in parts):
        return "unknown"
    if len(parts) < 3 or parts[-1][0].isupper():
        return "whole_file"
    # Only the class-name convention separates package.module.Class from module.Class.test_method.
    return "exact" if parts[-2].lstrip("_")[:1].isupper() else "unknown"


def classify(command: dict | str) -> str:
    """whole_file, expanded (whole file with a recorded reason), exact, not_evaluated or unknown."""
    entry = command_facts(command, [])
    if entry["command"] is None:  # shlex would read stdin instead
        return "unknown"
    try:
        kinds = {unittest_kind(words) for words in segments(tokens(entry["command"]))}
    except ValueError:  # unbalanced quotes
        return "unknown"
    if "whole_file" in kinds:
        reason = entry["expansion_reason"]
        return "expanded" if nonblank(reason) else "whole_file"
    return next((kind for kind in ("unknown", "exact") if kind in kinds), "not_evaluated")


# --- S2: check identity and inputs ---------------------------------------------------------------------------


def simple_command(text: str | None) -> list[str]:
    """Words of a command line that runs exactly one program, else an empty list."""
    if text is None or "\n" in text or "\r" in text:
        return []
    try:
        found = segments(tokens(text))
    except ValueError:  # unbalanced quotes
        return []
    return found[0] if len(found) == 1 else []


def names_runner(entry: dict) -> bool:
    """Whether the command may call the scoped runner, and so needs scoped_run to prove what it ran."""
    return (entry["command"] is not None and RUNNER_NAME.search(entry["command"]) is not None
            and not explicit_files(entry))


def located(root: object, cwd: object, path: str) -> str | None:
    """Absolute form of a path used in cwd, which may be relative to root; None when the text cannot prove it."""
    if not nonblank(root) or not nonblank(cwd):
        return None
    parts = [part.replace("\\", "/") for part in (root, cwd, path)]
    if not ABSOLUTE.match(parts[0]) or any(
            ".." in part.split("/") or (":" in part and not ABSOLUTE.match(part)) for part in parts):  # D:x is not below root
        return None
    place = ""
    for part in parts:
        place = part if ABSOLUTE.match(part) else posixpath.join(place, part)
    return posixpath.normpath(place)


def scoped_run(cycle: dict, entry: dict) -> tuple[dict, dict] | None:
    """The plan group and runner evidence a scoped command names, both at the digests the receipt pinned."""
    words = simple_command(entry["command"])
    runner, *arguments = (words and python_arguments(words)) or [""]
    options = dict(zip(arguments[::2], arguments[1::2]))
    if (len(arguments) != 6 or options.keys() != {"--plan", "--group", "--output"}
            # Plain words, each quoted as a whole or not at all: every shell passes exactly the words read here.
            or not re.fullmatch(r'(?:(?:"[\w./:= -]+"|[\w./:=-]+)(?: +|$))+', entry["command"])):
        return None
    documents, places = [], [(runner, SCOPED_RUNNER)]
    for name in ("--plan", "--output"):
        # The suffix only finds the document that records the root; the comparison below proves the path.
        path = located("/", entry["cwd"], options[name]) or ""
        refs = [ref for ref in cycle["retained"] if path.endswith("/" + ref)]
        if len(refs) != 1:
            return None
        places.append((options[name], refs[0]))
        try:
            documents.append(cycle["read"](refs[0]))
        except (CheckError, OSError):
            return None
    plan, evidence = documents
    root = plan.get("workspace_root")
    base, caller = located(root, ".", "."), located(root, entry["cwd"], ".")
    if base is None or caller is None or evidence.get("workspace_root") != root:
        return None
    if (caller != base and not caller.startswith(base + "/")) or any(
            located(root, entry["cwd"], path) != located(root, ".", ref) for path, ref in places):
        return None
    groups = plan.get("groups")
    groups = [group for group in groups if isinstance(group, dict) and group.get("id") == options["--group"]] \
        if isinstance(groups, list) else []
    if (len(groups) != 1 or evidence.get("group_id") != options["--group"]
            or any(type(item.get("interface_version")) is not int or item["interface_version"] != 1
                   or item.get("workflow_id") != cycle["workflow_id"] or item.get("phase") != "TESTING"
                   for item in documents)):
        return None
    return groups[0], evidence


def scoped_identity(cycle: dict, entry: dict) -> tuple | None:
    """What a scoped run tested and how, or None when run_scoped_tests.py would not accept or produce the documents."""
    run = scoped_run(cycle, entry)
    if run is None or not isinstance(run[0].get("test_source"), dict):
        return None
    group, evidence = run
    module, methods = group["test_source"].get("module"), group.get("expected_test_ids")
    file, cwd = workspace_relative(group["test_source"].get("file")), workspace_relative(group.get("cwd"))
    inputs = input_snapshot(group.get("input_snapshot"))  # from the plan, so not a result
    if (file is None or cwd is None or inputs is None or group.get("granularity") != "method"
            or evidence.get("test_source") != group["test_source"]
            or not isinstance(module, str) or not all(part.isidentifier() for part in module.split("."))
            or file_name(file) != module.rsplit(".", 1)[-1] + ".py"
            or not all(same_ids(value, group.get("case_ids")) for value in (entry["case_ids"], evidence.get("case_ids")))
            or not all(same_ids(evidence.get(key), methods)
                       for key in ("expected_test_ids", "resolved_test_ids", "executed_test_ids"))):
        return None
    for method in methods:
        parts = method.removeprefix(module + ".").split(".")
        if not method.startswith(module + ".") or len(parts) < 2 or not all(part.strip() for part in parts):
            return None
    interpreter = tuple(simple_command(entry["command"])[:-7])  # before the runner and its six arguments
    # The runner imports the test module in the caller's directory; compare that relative to the workspace.
    root = evidence["workspace_root"]
    caller = located(root, entry["cwd"], ".").removeprefix(located(root, ".", "."))
    return "unittest", module, file, tuple(sorted(methods)), cwd, interpreter, caller, tuple(sorted(inputs[1].items()))


def input_snapshot(value: object) -> tuple[str, dict] | None:
    """Comparable form of a runner input snapshot, None when malformed."""
    if not isinstance(value, dict) or not nonblank(value.get("ref")) or not isinstance(value.get("files"), list):
        return None
    files = {}
    for item in value["files"]:
        path = workspace_relative(item.get("path")) if isinstance(item, dict) else None
        if (path is None or path in files or not isinstance(item.get("sha256"), str)
                or not SHA256.fullmatch(item["sha256"])):
            return None
        files[path] = item["sha256"]
    return value["ref"], files


def scoped_passed(cycle: dict, entry: dict) -> bool:
    """Whether the runner itself recorded a clean pass. Only for the previous cycle: these are results."""
    scoped = scoped_identity(cycle, entry)
    if scoped is None:
        return False
    group, evidence = scoped_run(cycle, entry)
    before = input_snapshot(group.get("input_snapshot"))
    return (type(evidence.get("exit_code")) is int and evidence["exit_code"] == 0
            and evidence.get("snapshot_match") is True
            and evidence.get("outcomes") == dict.fromkeys(group["expected_test_ids"], "passed")
            and before is not None and scoped[2] in before[1]
            and all(input_snapshot(evidence.get(key)) == before for key in ("input_snapshot", "post_input_snapshot")))


def case_commands(cycle: dict, case_id: str) -> list[dict]:
    return [entry for entry in cycle["commands"] if entry["case_ids"] and case_id in entry["case_ids"]]


def identities(cycle: dict, case_id: str) -> list[tuple | None]:
    """One identity per command that checked the case, None for each that is unverified or may have checked it."""
    found = []
    for entry in cycle["commands"]:
        if entry["case_ids"] is None:
            found.append(None)
        elif case_id in entry["case_ids"]:
            if names_runner(entry):
                found.append(scoped_identity(cycle, entry))
            else:
                known = entry["command"] is not None and entry["cwd"] is not None
                found.append(("command", entry["command"], entry["cwd"]) if known else None)
    return found


def check_changed(before: list[tuple | None], after: list[tuple | None]) -> bool:
    """True when the verified commands differ by more than the unverified ones could explain."""
    if not before or not after:  # no recorded command proves nothing
        return False
    old, new = (Counter(item for item in side if item is not None) for side in (before, after))
    return (old - new).total() > after.count(None) or (new - old).total() > before.count(None)


def explicit_files(entry: dict) -> set[str]:
    """Test files a plain pytest or unittest command names; empty when anything else could choose the tests."""
    words, cwd = simple_command(entry["command"]), workspace_relative(entry["cwd"])
    if words[:3] in (["python", "-m", "pytest"], ["python", "-m", "unittest"]):
        words = words[2:]
    elif words[:1] != ["pytest"]:
        return set()
    runner, *operands = words
    if cwd is None or re.search("[<>]", entry["command"]):
        return set()
    if runner == "pytest" and len(operands) > 2 and operands[-2] == "-k" and operands[-1].isidentifier():
        operands = operands[:-2]
    files = set()
    for operand in operands:
        name, *selectors = operand.split("::")
        path = workspace_relative(name)
        if (path is None or not LITERAL_TEST_FILE.fullmatch(name)
                or (selectors and (runner != "pytest" or not all(part.isidentifier() for part in selectors)))):
            return set()
        files.add(posixpath.normpath(posixpath.join(cwd, path)))
    return files


def path_operands(text: str) -> set[str]:
    """Relative paths an opaque command names as operands; a word that may be anything else is left out."""
    found = set()
    if "\n" in text or "\r" in text:
        return found
    for words in segments(tokens(text)):
        words = without_assignments(words)
        if not words:
            continue
        if {"cd", "chdir", "pushd", "popd", "Set-Location"} & set(words):
            break  # later paths are relative to another directory
        called = python_arguments(words)
        operand = True
        for word in called[2:] if called[:1] == ["-m"] else called or words[1:]:
            if word.startswith("-"):
                # Any word after an option may be one of its values, unless the option carries its own.
                operand = word == "--" or operand and word.startswith("--") and "=" in word
            elif operand and LITERAL_PATH.fullmatch(name := word.split("::")[0]):
                found.add(workspace_relative(name))
    return found - {None}


def command_paths(cycle: dict, entry: dict) -> tuple[set[str], set[str]]:
    """Paths whose change proves a changed input, and the proven test files (empty when a test could be hidden)."""
    if names_runner(entry):
        scoped = scoped_identity(cycle, entry)
        files = {scoped[2]} if scoped else set()
        return files, files
    files, cwd = explicit_files(entry), workspace_relative(entry["cwd"])
    if files or entry["command"] is None or cwd is None:
        return files, files
    try:
        return {posixpath.normpath(posixpath.join(cwd, path)) for path in path_operands(entry["command"])}, files
    except ValueError:  # unbalanced quotes
        return files, files


@lru_cache(maxsize=None)
def commit_files(root: Path, head: str) -> dict:
    files = {}
    for row in git(root, "ls-tree", "-rz", "--full-tree", head).stdout.split(b"\0"):
        if row:
            facts, path = row.split(b"\t", 1)
            mode, _, oid = facts.decode("ascii").split()
            files[path.decode("utf-8", "surrogateescape")] = ("git", mode, oid)
    return files


@lru_cache(maxsize=None)
def blob_digest(root: Path, oid: str) -> str:
    return digest_bytes(git(root, "cat-file", "blob", oid).stdout)


def baseline_files(root: Path, baseline: dict) -> tuple[dict, bool]:
    """Recorded files, None for a deleted one, and whether the commit that holds all others could be read."""
    try:
        files, complete = dict(commit_files(root, baseline["head"])), True
    except CheckError:
        files, complete = {}, False
    for path, entry in baseline["entries"].items():
        files[path] = entry and ("file", entry["mode"], entry["sha256"])
    return files, complete


def file_changed(root: Path, before: tuple | None, after: tuple | None) -> bool | None:
    if before is None or after is None:
        return True
    if before[0] == after[0] and before != after:
        return True
    if before[0] == after[0] == "file":
        return False
    committed, recorded = (before, after) if before[0] == "git" else (after, before)
    if committed[1] not in ("100644", "100755"):
        return None
    try:
        # Read the blob even for equal object IDs: a partial clone lists objects it does not hold.
        digest = blob_digest(root, committed[2])
    except CheckError:
        return None
    if recorded[0] == "git":
        return False
    # Raw bytes on purpose: a CRLF checkout of an LF blob counts as changed, which errs toward running.
    if digest != recorded[2]:
        return True
    return False if (committed[1], recorded[1]) in SAME_MODES else None


def inputs_changed(root: Path, previous: dict, current: dict, case_id: str) -> bool | None:
    """True for a proven change of the declared case or its files, False for proven equality, else None."""
    old, new = (cycle["cases"].get(case_id, {}) for cycle in (previous, current))
    expected = [case["expected_result"] for case in (old, new) if nonblank(case.get("expected_result"))]
    declared = [case["impact_paths"] for case in (old, new) if isinstance(case.get("impact_paths"), list)]
    scopes = [frozenset(value) for value in declared if value and all(map(nonblank, value))]
    if len(set(expected)) > 1 or len(set(scopes)) > 1:
        return True
    doubt = len(expected) < 2 or len(scopes) < 2
    # "[" is literal in a declared path (route folders such as [id]), as in the test-execution-plan builder.
    globs = {glob.replace("[", "[[]") for value in declared for glob in value if nonblank(glob)}
    named, tests = set(), set()
    for cycle in (previous, current):
        for entry in case_commands(cycle, case_id):
            paths, files = command_paths(cycle, entry)
            named |= paths
            tests |= files
            doubt |= not files
    # The baseline precedes the tester's own edits, so reported edits count as changes themselves.
    for path in previous["changes"] | current["changes"]:
        if (path in named or any(path.startswith(name + "/") for name in named)
                or any(fnmatchcase(path, glob) for glob in globs)):
            return True
    (before, all_before), (after, all_after) = (baseline_files(root, cycle["baseline"]) for cycle in (previous, current))
    known = {path for files in (before, after) for path, facts in files.items() if facts is not None}
    relevant = named & known
    doubt |= not all_before or not all_after or not tests <= known
    for glob in globs:
        matches = {path for path in known if fnmatchcase(path, glob)}
        doubt |= not matches
        relevant |= matches
    for path in relevant:
        if not (all_before or path in before) or not (all_after or path in after):
            continue  # absent from an unreadable commit is not absent
        changed = file_changed(root, before.get(path), after.get(path))
        if changed:
            return True
        doubt |= changed is None
    return None if doubt else False


def decide(previous: dict, current: dict, case_id: str) -> tuple[str, str]:
    """Outcome and reason. Never look at the current cycle's results here: that would leak the answer."""
    prior = previous["results"].get(case_id, {})
    result = prior.get("result")
    if nonblank(result) and result != "passed":
        return "would_run", "previous_not_passed"
    before, after = identities(previous, case_id), identities(current, case_id)
    if check_changed(before, after):
        return "would_run", "check_changed"
    changed = inputs_changed(current["root"], previous, current, case_id)
    if changed:
        return "would_run", "inputs_changed"
    if result != "passed":
        return "unknown", "no_previous_result"
    if prior.get("evidence_mode") != "executed":
        return "unknown", "previous_not_executed"
    if not before or not after or None in before or None in after:
        return "unknown", "check_unverified"
    if not all(scoped_passed(previous, entry) for entry in case_commands(previous, case_id)
               if names_runner(entry)):
        return "unknown", "previous_contradicted"
    if changed is None:
        return "unknown", "inputs_unverified"
    return "would_reuse", "unchanged_pass"


# --- Results -------------------------------------------------------------------------------------------------


def freshness(cycle: dict, case_id: str) -> str:
    policy = cycle["cases"].get(case_id, {}).get("freshness_policy")
    return policy if nonblank(policy) else "fresh_required"  # contract default


def mandatory(cycle: dict, case_id: str) -> bool | None:
    value = cycle["cases"].get(case_id, {}).get("mandatory")
    return value if isinstance(value, bool) else None


def measure(cycle: dict) -> dict:
    row = {"dispatch_id": cycle["dispatch_id"], "status": cycle["status"], "reason": cycle["reason"], "commands": [],
           "cases": [], "misses": None, "environment_or_tooling": None, "confirmed": None, "qualifies": False,
           "runner_seconds": None, "potential_seconds": None, "blocked_seconds": None, "saving_fraction": None}
    if cycle["status"] != "evaluated":
        return row
    commands, decisions = cycle["commands"], cycle["decisions"]
    for index, entry in enumerate(commands):
        ids = entry["case_ids"]
        row["commands"].append({
            "index": index, "classification": classify(entry), "case_ids": ids,
            "mandatory": ids and {item: mandatory(cycle, item) for item in ids},
            "runner_seconds": entry["runner_seconds"]})
    timed = bool(commands) and all(entry["runner_seconds"] is not None for entry in commands)
    if timed:
        total = sum(float(entry["runner_seconds"]) for entry in commands)
        timed = total <= sys.float_info.max  # valid timings can still add up to infinity
        row["runner_seconds"] = total if timed else None
    row["cases"] = [{"case_id": item, "outcome": outcome, "reason": reason, "freshness_policy": freshness(cycle, item)}
                    for item, (outcome, reason) in decisions.items()]
    if cycle["reason"] is not None:  # nothing to compare with
        return row

    reusable = [item for item, (outcome, _) in decisions.items() if outcome == "would_reuse"]
    fresh = {item: result["result"] for item, result in cycle["results"].items()
             if result.get("evidence_mode") == "executed" and result.get("result") in ("passed", "failed")}
    # An executed row without a result makes the whole rerun unreliable, whatever was predicted for its case.
    complete = all(nonblank(result.get("result")) for result in cycle["results"].values()
                   if result.get("evidence_mode") == "executed")
    row["confirmed"] = [item for item in reusable if fresh.get(item) == "passed"]
    row["misses"] = [item for item in reusable if fresh.get(item) == "failed"]
    row["environment_or_tooling"] = [item for item in row["misses"]
                                     if cycle["failures"].get(item) == {"environment_or_tooling"}]
    mapped = all(entry["case_ids"] for entry in commands)
    if timed and mapped and fresh.keys() <= {item for entry in commands for item in entry["case_ids"]}:
        potential = blocked = 0
        for entry in commands:
            if set(entry["case_ids"]) <= set(reusable):
                if any(freshness(cycle, item) == "fresh_required" for item in entry["case_ids"]):
                    blocked += entry["runner_seconds"]
                else:
                    potential += entry["runner_seconds"]
        row.update(potential_seconds=potential, blocked_seconds=blocked,
                   saving_fraction=potential / row["runner_seconds"] if row["runner_seconds"] else None,
                   qualifies=complete and bool(reusable) and set(reusable) <= fresh.keys())
    return row


def score(cycles: list[dict]) -> dict:
    """One output row per cycle, in order, plus the totals over them."""
    rows = [measure(cycle) for cycle in cycles]
    outcomes = [case["outcome"] for row in rows for case in row["cases"]]
    savings = [row["saving_fraction"] for row in rows if row["qualifies"] and row["saving_fraction"] is not None]
    return {"rows": rows, "totals": {
        "qualifying_reruns": sum(row["qualifies"] for row in rows),
        "qualifying_workflows": len({cycle["workflow_id"] for cycle, row in zip(cycles, rows) if row["qualifies"]}),
        "misses": sum(len(row["misses"] or []) for row in rows),
        "whole_file_runs": sum(item["classification"] == "whole_file" for row in rows for item in row["commands"]),
        "unknown_share": outcomes.count("unknown") / len(outcomes) if outcomes else None,
        "median_saving_fraction": statistics.median(savings) if savings else None}}


def read_workflow(root: Path, workflow_id: str) -> list[dict]:
    """TESTING cycles in history order, each evaluated one with its decisions."""
    ref = f"{PREFIX}{workflow_id}.json"
    state = strict_json(evidence_bytes(root, ref), ref, "evidence_unusable")
    expect(state["workflow_id"] == workflow_id, "workflow_mismatch")
    knowledge = state["execution"]["project_knowledge"]
    # A malformed link stays in place: it matches no delivery and so counts as an unexplained one.
    links = [(row.get("dispatch_id"), row.get("evidence")) if isinstance(row, dict) else (None, None)
             for row in knowledge.get("results", [])]
    entries = [read_cycle(root, workflow_id, item) for item in knowledge.get("boundary_history", [])]
    seen = Counter(entry["dispatch_id"] for entry in entries)
    cycles, previous, hidden, expected = [], None, False, 0
    for cycle in entries:
        # Every phase with a receipt owns one link, in order; a skipped link may be a missing delivery.
        if cycle["receipt"] is not None:
            places = [index for index, link in enumerate(links) if link[0] == cycle["dispatch_id"]]
            linked = len(places) == 1 and places[0] >= expected and links[places[0]][1] == cycle["receipt"]
            if not linked or places[0] > expected:
                previous, hidden = None, True
            if linked:
                expected = places[0] + 1
            elif cycle["status"] == "evaluated":
                cycle.update(status="not_evaluable", reason="result_link_mismatch")
        if cycle["phase"] not in (None, "TESTING"):
            continue
        cycles.append(cycle)
        if cycle["dispatch_id"] is not None and seen[cycle["dispatch_id"]] > 1:
            cycle.update(status="not_evaluable", reason="duplicate_dispatch")
        if cycle["status"] != "evaluated":
            if cycle["reason"] != "undelivered":  # may hide a delivery: never compare across it
                previous, hidden = None, True
            continue
        if previous is not None:
            cycle["decisions"] = {item: decide(previous, cycle, item) for item in cycle["selected"]}
        elif hidden:
            cycle["reason"] = "previous_unreadable"
            cycle["decisions"] = {item: ("unknown", "previous_unreadable") for item in cycle["selected"]}
        else:
            cycle.update(reason="first_delivery", decisions={})
        previous, hidden = cycle, False
    return cycles


def analyze(root: Path, workflow_ids: list[str]) -> dict:
    root = Path(root).resolve()
    for workflow_id in workflow_ids:
        require_safe_id(workflow_id)
    names = set(workflow_ids) or {path.stem for path in (root / PREFIX).glob("*.json") if not path.name.startswith(".")}
    workflows, cycles = [], []
    for workflow_id in sorted(names):
        row = {"workflow_id": workflow_id, "status": "evaluated", "reason": None, "cycles": []}
        try:
            row["cycles"] = read_workflow(root, workflow_id)
        except EVIDENCE_ERRORS as exc:
            row.update(status="not_evaluable", reason=getattr(exc, "code", "evidence_invalid"))
        workflows.append(row)
        cycles += row["cycles"]
    scored = score(cycles)
    rows = iter(scored["rows"])
    for row in workflows:
        row["cycles"] = [next(rows) for _ in row["cycles"]]
    return {"rule_version": RULE_VERSION, "workflows": workflows, "totals": scored["totals"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("workflow_ids", nargs="*", metavar="WORKFLOW_ID", help="default: every retained workflow")
    options = parser.parse_args(argv)
    try:
        result = analyze(Path(__file__).resolve().parents[2], options.workflow_ids)
    except Refusal:
        parser.error("WORKFLOW_ID must be a single safe path segment")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
