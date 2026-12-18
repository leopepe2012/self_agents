#!/usr/bin/env python3
"""Explicit scoped knowledge audit and optional exact-path freshness diagnostics.

Read-only advisory evidence, never a delivery gate or repository inventory.
No model, source-content scan, or persistent cache.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
from check_knowledge_targets import (
    INDEX, CAPABILITY_ID, UNMAPPED, _GIT_REPOSITORY_ENV, ArgumentParser, CheckError, Row,
    digest_bytes, is_domain_doc, optional_regular_path, status_preview, workspace_path,
)

MAX_SCOPE_PATHS = 64
MAX_CAPABILITIES = 12
MAX_DOC_BYTES = 16 * 1024
FRESHNESS_PROTOCOL = "exact-scope/v1"
GIT_BUDGET_SECONDS = 10
GIT_COMMAND_SECONDS = 3


def read_doc(root: Path, path: str, limit: int) -> tuple[str | None, int, str | None]:
    """Bound document reads; no content in output."""
    try:
        target = optional_regular_path(root, path)
        if target is None:
            return None, 0, "doc_missing"
        if target.stat().st_size > limit:
            return None, 0, "budget_exceeded"
        with target.open("rb") as handle:
            data = handle.read(limit + 1)
        if len(data) > limit:
            return None, 0, "budget_exceeded"
        if not data.strip():
            return None, 0, "doc_empty"
        data.decode("utf-8-sig")
        return digest_bytes(data), len(data), None
    except (CheckError, OSError, UnicodeError):
        return None, 0, "doc_unusable"


def scope_matches(root: Path, rows: dict[str, Row], paths: list[str]) -> dict[str, set[str]]:
    """Same exact-path semantics for selection and audit; no glob expansion."""
    result = {}
    for path in paths:
        key = os.path.normcase(str(root / path)) if is_domain_doc(path) else None
        result[path] = {cap for cap, row in rows.items()
                        if (row.doc and os.path.normcase(str(root / row.doc)) == key
                            if key is not None else path != INDEX and row.matches(path))}
    return result


def git_query(root: Path, deadline: float, *args: str,
              allowed: tuple[int, ...] = (0,)) -> bytes:
    remaining = min(GIT_COMMAND_SECONDS, deadline - time.monotonic())
    if remaining <= 0:
        raise TimeoutError("Freshness budget exhausted")
    env = {k: v for k, v in os.environ.items() if k.upper() not in _GIT_REPOSITORY_ENV}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", GIT_LITERAL_PATHSPECS="0",
               GIT_GLOB_PATHSPECS="0", GIT_NOGLOB_PATHSPECS="0", GIT_ICASE_PATHSPECS="0")
    result = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", *args],
        cwd=root, capture_output=True, check=False, timeout=remaining,
        env=env,
    )
    if result.returncode not in allowed:
        raise ValueError(f"Git diagnostic unavailable ({args[0]}: {result.returncode})")
    return result.stdout


def freshness_item(status: str, paths: list[str], **extra) -> dict:
    return {"status": status, "protocol": FRESHNESS_PROTOCOL, "scope_paths": paths,
            "doc_commit": None, "source_commit": None, "dirty_paths": [],
            "ignored_paths": [], "missing_paths": [], "unverified_index_paths": [],
            "shallow_history": None, **extra}


def scoped_freshness(root: Path, rows: dict[str, Row], selected: dict[str, list[str]]) -> dict[str, dict]:
    """One bounded status query plus exact-path history queries for selected rows.

    No inference about unlisted source files. A clean result is only a limited
    Git observation, not a statement that documentation is correct.
    """
    scope = {cap: sorted({path for path in paths if not is_domain_doc(path)
                          and path != INDEX and rows[cap].matches(path)})
             for cap, paths in selected.items()}
    if not scope:
        return {}
    sources = {p for values in scope.values() for p in values}
    paths = sorted(sources | {rows[cap].doc for cap in scope})
    results = {cap: freshness_item("unavailable", values) for cap, values in scope.items()}
    if len(scope) > MAX_CAPABILITIES or len(sources) > MAX_SCOPE_PATHS:
        return {cap: freshness_item("unavailable", values, reason="scope_budget_exceeded")
                for cap, values in scope.items()}
    deadline = time.monotonic() + GIT_BUDGET_SECONDS
    try:
        if git_query(root, deadline, "rev-parse", "--show-prefix").strip():
            raise ValueError("Expected Git worktree root")
        head = git_query(root, deadline, "rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
        shallow = git_query(root, deadline, "rev-parse", "--is-shallow-repository").strip() == b"true"
        # Do not run configured clean/process filters during worktree inspection.
        keys = git_query(root, deadline, "config", "--null", "--name-only", "--get-regexp",
                         r"^filter\..*\.(clean|process)$", allowed=(0, 1))
        drivers = sorted({os.fsdecode(k).rsplit(".", 1)[0] for k in keys.split(b"\0") if k})
        options = [arg for driver in drivers for setting in ("clean=", "process=", "required=true")
                   for arg in ("-c", f"{driver}.{setting}")]
        for path in paths:
            optional_regular_path(root, path)
        raw = git_query(root, deadline, *options, "status", "--porcelain=v1", "-z",
                        "--no-renames", "--untracked-files=all", "--ignored=matching",
                        "--ignore-submodules=none", "--", *(":(literal)" + p for p in paths))
        statuses = {}
        for record in raw.split(b"\0"):
            if not record:
                continue
            if len(record) < 4 or record[2:3] != b" ":
                raise ValueError("Unexpected Git status format")
            path = os.fsdecode(record[3:])
            if path not in paths or path in statuses:
                raise ValueError("Git status outside exact scope")
            statuses[path] = record[:2].decode("ascii")
        # Skip-worktree/assume-unchanged paths can conceal edits from status.
        tracked = {}
        raw_index = git_query(root, deadline, "ls-files", "-v", "-z", "--",
                              *(":(literal)" + p for p in paths))
        for record in raw_index.split(b"\0"):
            if not record:
                continue
            if len(record) < 3 or record[1:2] != b" ":
                raise ValueError("Unexpected Git index format")
            name = os.fsdecode(record[2:])
            if name not in paths:
                raise ValueError("Git index outside exact scope")
            tracked.setdefault(name, []).append(record[:1])
        for cap, source_paths in scope.items():
            doc = rows[cap].doc
            relevant = [doc, *source_paths]
            dirty = sorted(path for path in relevant if path in statuses and statuses[path] != "!!")
            ignored = sorted(path for path in relevant if statuses.get(path) == "!!")
            missing = sorted(path for path in relevant if optional_regular_path(root, path) is None)
            unverified = sorted(path for path in relevant if tracked.get(path) != [b"H"]
                                and path not in dirty and path not in ignored and path not in missing)
            item = freshness_item("unavailable", source_paths, dirty_paths=dirty,
                                  ignored_paths=ignored, missing_paths=missing,
                                  unverified_index_paths=unverified, shallow_history=shallow)
            results[cap] = item
            # Query only the named document and the exact caller-supplied source files.
            doc_commit = git_query(root, deadline, "log", "-1", "--format=%H", head, "--",
                                   ":(literal)" + doc).decode("ascii").strip() or None
            item["doc_commit"] = doc_commit
            if doc_commit and source_paths:
                item["source_commit"] = git_query(
                    root, deadline, "log", "-1", "--format=%H", head, "^" + doc_commit, "--",
                    *(":(literal)" + p for p in source_paths)).decode("ascii").strip() or None
            if dirty:
                item["status"] = "working_tree_changed"
            elif ignored or missing or unverified:
                item["status"] = "scope_incomplete"
            elif not doc_commit:
                item["status"] = "history_incomplete" if shallow else "doc_not_committed"
            elif item["source_commit"]:
                item["status"] = "source_newer"
            elif shallow:
                item["status"] = "history_incomplete"
            elif not source_paths:
                item["status"] = "source_scope_missing"
            else:
                item["status"] = "no_scoped_change_detected"
        # Detect HEAD moving across the inspection; worktree is assumed stable.
        if git_query(root, deadline, "rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip() != head:
            raise ValueError("HEAD changed during inspection")
    except (CheckError, OSError, ValueError, UnicodeError, subprocess.TimeoutExpired) as exc:
        # No partially checked clean result is reusable.
        return {cap: freshness_item("unavailable", values, reason=type(exc).__name__)
                for cap, values in scope.items()}
    return results


def audit(root: Path, args: argparse.Namespace, output: dict) -> None:
    paths = sorted(set(args.source_path))
    explicit = set(args.capability)
    if not paths and not explicit:
        raise CheckError("input_unreadable", "Supply explicit source paths or capability IDs; full audit is unsupported")
    if len(paths) > MAX_SCOPE_PATHS or len(explicit) > MAX_CAPABILITIES:
        raise CheckError("input_unreadable", "Audit scope exceeds 64 paths or 12 capability IDs")
    if any(not CAPABILITY_ID.fullmatch(cap) or cap == UNMAPPED for cap in explicit):
        raise CheckError("input_unreadable", "Expected canonical capability IDs")
    for path in paths:
        optional_regular_path(root, path)
        workspace_path(root, path, "Audit path")
    status = {}
    rows = status_preview(root, argparse.Namespace(policy_snapshot=None), status)
    output.update(enabled=status["enabled"], policy_mode=status["policy_mode"],
                  registry_status=status["registry_status"], registry_digest=status["registry_digest"])
    if not status["enabled"]:
        output["outcome"] = "not_enabled"
        return
    matches = scope_matches(root, rows, paths)
    output["path_matches"] = {path: sorted(caps) for path, caps in matches.items()}
    for path, caps in matches.items():
        if not caps:
            output["findings"].append({"code": "doc_unregistered" if is_domain_doc(path) else "path_unmapped",
                                       "path": path, "capability": None})
        elif len(caps) > 1:
            output["findings"].append({"code": "mapping_overlap", "path": path, "capabilities": sorted(caps)})
    for cap in sorted(explicit - rows.keys()):
        output["findings"].append({"code": "capability_unknown", "capability": cap, "path": None})
    if status["registry_status"] == "missing":
        output["findings"].append({"code": "registry_missing", "path": INDEX, "capability": None})
    candidates = explicit.intersection(rows) | {cap for caps in matches.values() for cap in caps}
    by_cap = {cap: [path for path, caps in matches.items() if cap in caps] for cap in candidates}
    order = sorted(candidates, key=lambda cap: (cap not in explicit, -len(by_cap[cap]), cap))
    output["omitted_capabilities"] = order[MAX_CAPABILITIES:]
    inspected = {}
    for cap in order[:MAX_CAPABILITIES]:
        row = rows[cap]
        item = {"capability": cap, "doc": row.doc, "complete": row.complete,
                "matched_paths": by_cap[cap], "sha256": None, "bytes": 0,
                "freshness": freshness_item("not_assessed", [])}
        if not row.complete:
            problem = "row_incomplete"
        else:
            item["sha256"], item["bytes"], problem = read_doc(root, row.doc, MAX_DOC_BYTES)
        item["document_status"] = problem or "readable"
        if problem:
            output["findings"].append({"code": problem, "capability": cap, "path": row.doc or None})
        else:
            inspected[cap] = by_cap[cap]
        output["capabilities"].append(item)
    if args.check_stale:
        diagnostics = scoped_freshness(root, rows, inspected)
        for item in output["capabilities"]:
            if item["capability"] in diagnostics:
                item["freshness"] = diagnostics[item["capability"]]
    output["outcome"] = "partial" if output["omitted_capabilities"] else "inspected"


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--contract", choices=("v2",), required=True)
    parser.add_argument("--source-path", action="append", default=[])
    parser.add_argument("--capability", action="append", default=[])
    parser.add_argument("--check-stale", action="store_true")
    output = {"contract": "knowledge-audit/v1", "outcome": "unavailable",
              "advisory_only": True, "coverage_certified": False, "enabled": None,
              "path_matches": {}, "capabilities": [], "omitted_capabilities": [], "findings": []}
    try:
        args = parser.parse_args(argv)
        root = args.root.resolve(strict=True)
        if not root.is_dir():
            raise CheckError("input_unreadable", "Root must be a directory")
        audit(root, args, output)
        code = 0
    except (CheckError, OSError, ValueError, TypeError, RuntimeError) as exc:
        output.update(outcome="unavailable", path_matches={}, capabilities=[], omitted_capabilities=[])
        output["findings"].append({"code": exc.code if isinstance(exc, CheckError) else "input_unreadable",
                                   "detail": str(exc)})
        code = 2
    print(json.dumps(output, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
