#!/usr/bin/env python3
"""Terminal-only runtime artifact pruning; dry-run by default.

Lists, and with ``--apply`` deletes, prune-eligible files that belong to one
workflow whose persisted runtime state is terminal. Fail-closed: a missing
state file, an unparseable state, an unsafe workflow id, or a nonterminal
workflow exits with code 2 and deletes nothing.

Candidates are limited to the workflow evidence directory
(``<workflow_id>-evidence/``) and legacy flat files matching
``<workflow_id>-*`` directly under the runtime directory. The runtime-state
JSON itself, every runtime artifact reachable from it, and everything
outside ``.agents/orchestration/runtime/`` are never deleted. References
that point outside the runtime directory but inside the workspace (for
example a final report under ``.agents/plans/``) are opened read-only so the
runtime evidence they mention stays in the keep set; those files themselves
are never kept or deleted. ``<workflow_id>-evidence/dispatch-metrics.jsonl``
and ``<workflow_id>-evidence/context-gaps.jsonl`` are always kept: no runtime
state references these measurement logs, and they are read after the workflow
ends. The summary is printed, never persisted as a new runtime file.

Exit codes: 0 success (dry-run listing or completed apply), 1 real errors
during the run (per-file failures), 2 safety refusal before any deletion.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterator

# Disable bytecode before importing any harness-local module. A module's own
# dont_write_bytecode assignment runs too late to prevent caching that module.
sys.dont_write_bytecode = True
from workflow_definition import requires_default

TERMINAL_STATES = {"COMPLETED", "DEFERRED", "CANCELLED"}
RESIDUE_DIR_NAMES = {".venv", "__pycache__", "node_modules"}
RUNTIME_REL = Path(".agents") / "orchestration" / "runtime"
TEXT_SUFFIXES = {".json", ".md", ".txt", ".log"}
RUNTIME_PATH_RE = re.compile(r"[\w./\\-]*orchestration[/\\]runtime[/\\][\w./\\-]+")
METRICS_NAME = "dispatch-metrics.jsonl"
CONTEXT_GAPS_NAME = "context-gaps.jsonl"
ADVISOR_HTML_NAME = "advisor-reconciliation-report.html"


class PruneRefusal(RuntimeError):
    """Raised when pruning must be refused before touching the workspace."""


def iter_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from iter_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from iter_strings(item)


def resolve_reference(root: Path, runtime_dir: Path, value: str) -> Path | None:
    """Resolve one referenced string to an existing file inside the workspace.

    Absolute references are understood only when they resolve inside the
    workspace. Runtime references are normalized onto the runtime directory
    regardless of the prefix they carry.
    """
    text = value.strip().replace("\\", "/")
    if not text or "://" in text:
        return None
    marker = "orchestration/runtime/"
    if marker in text:
        candidate = runtime_dir / text.split(marker, 1)[1]
    else:
        candidate = Path(text)
        if not candidate.is_absolute():
            candidate = root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return None
    return resolved if resolved.is_file() else None


def collect_keep_set(
    root: Path, runtime_dir: Path, state_path: Path, warnings: list[str], errors: list[str]
) -> tuple[set[Path], int]:
    """Runtime files reachable from the state, plus refs harvested workspace-wide.

    References resolving outside the runtime directory but inside the
    workspace (final reports, planning documents) are opened read-only so the
    runtime evidence they mention is kept; those files themselves are never
    kept or deleted. Returns the keep set and the count of ignored
    outside-runtime references.
    """
    keep: set[Path] = {state_path.resolve()}
    pending: list[Path] = [state_path.resolve()]
    scanned: set[Path] = set()
    ignored_outside: set[Path] = set()
    while pending:
        current = pending.pop()
        if current in scanned or current.suffix.lower() not in TEXT_SUFFIXES:
            continue
        scanned.add(current)
        try:
            raw = current.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            errors.append(f"unreadable referenced artifact {current.name}: {exc}")
            continue
        references: list[str] = list(RUNTIME_PATH_RE.findall(raw))
        if current.suffix.lower() == ".json":
            try:
                references.extend(iter_strings(json.loads(raw)))
            except json.JSONDecodeError:
                warnings.append(f"unparseable referenced JSON {current.name}; text scan only")
        for reference in references:
            resolved = resolve_reference(root, runtime_dir, reference)
            if resolved is None:
                continue
            try:
                resolved.relative_to(runtime_dir)
            except ValueError:
                ignored_outside.add(resolved)
                pending.append(resolved)
                continue
            if resolved not in keep:
                keep.add(resolved)
            pending.append(resolved)
    return keep, len(ignored_outside)


def collect_scope(runtime_dir: Path, workflow_id: str) -> tuple[list[Path], Path | None]:
    """Workflow-owned files: the evidence directory plus legacy flat files."""
    evidence_dir = runtime_dir / f"{workflow_id}-evidence"
    scope: list[Path] = []
    if evidence_dir.is_dir():
        scope.extend(path for path in evidence_dir.rglob("*") if path.is_file())
    if runtime_dir.is_dir():
        prefix = f"{workflow_id}-"
        scope.extend(
            path for path in runtime_dir.iterdir() if path.is_file() and path.name.startswith(prefix)
        )
    return scope, evidence_dir if evidence_dir.is_dir() else None


def collect_residue(scope: list[Path], evidence_dir: Path | None) -> set[Path]:
    """Files under residue-named directories inside the evidence directory."""
    if evidence_dir is None:
        return set()
    residue: set[Path] = set()
    for path in scope:
        try:
            relative = path.relative_to(evidence_dir)
        except ValueError:
            continue
        if any(part in RESIDUE_DIR_NAMES for part in relative.parts):
            residue.add(path)
    return residue


def remove_empty_dirs(evidence_dir: Path) -> None:
    """Drop directories that became empty after deletion, bottom-up."""
    directories = sorted(
        (path for path in evidence_dir.rglob("*") if path.is_dir()),
        key=lambda path: len(path.parts),
        reverse=True,
    )
    for directory in directories:
        try:
            directory.rmdir()
        except OSError:
            pass


def format_bytes(count: int) -> str:
    return f"{count / 1024.0:.1f} KB" if count >= 1024 else f"{count} B"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    parser.add_argument("--workflow-id", required=True, help="Workflow id whose artifacts may be pruned")
    parser.add_argument("--apply", action="store_true", help="Delete the listed candidates (default: dry-run)")
    parser.add_argument("--json", action="store_true", help="Print the summary as JSON")
    return parser


def verify_candidate_retention(root: Path, state_path: Path, state: dict, workflow_id: str) -> None:
    """Conservative v6 retention until historical semantics are certified.

    Do not destroy diagnostics merely because the structural graph has no edge
    to them. Refuse a held lease or publication lock (including incomplete ones).
    Historical validation deliberately does not replay Git or the current registry.
    """
    from check_knowledge_targets import optional_regular_path, valid_workflow_id
    from knowledge_recovery import historical
    from knowledge_worktree import REF as LEASE_REF

    valid_workflow_id(workflow_id)
    ref = (RUNTIME_REL / f"{workflow_id}.json").as_posix()
    if optional_regular_path(root, ref) != state_path or state.get("workflow_id") != workflow_id:
        raise PruneRefusal("Candidate state identity or path differs")
    status = {"COMPLETED": "completed", "DEFERRED": "deferred", "CANCELLED": "cancelled"}
    if state.get("status") != status.get(state.get("current_state")):
        raise PruneRefusal("Candidate terminal status differs from state")
    for protected in (LEASE_REF, (RUNTIME_REL / f"{workflow_id}-bootstrap.lock").as_posix(),
                      (RUNTIME_REL / f"{workflow_id}-core-update.lock").as_posix(),
                      (RUNTIME_REL / f"{workflow_id}-evidence/core-parent-live.json").as_posix(),
                      (RUNTIME_REL / f"{workflow_id}-evidence/core-delegated-writer-live.json").as_posix()):
        if optional_regular_path(root, protected) is not None:
            raise PruneRefusal("Candidate retention blocked by unresolved lease/publication lock")
    historical(root, state)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    errors: list[str] = []
    warnings: list[str] = []
    root = Path(args.root).resolve()
    workflow_id = args.workflow_id
    if not workflow_id or "/" in workflow_id or "\\" in workflow_id or ".." in workflow_id:
        print("refused: --workflow-id must be a single safe path segment", file=sys.stderr)
        return 2

    runtime_dir = (root / RUNTIME_REL).resolve()
    state_path = runtime_dir / f"{workflow_id}.json"
    if not state_path.is_file():
        print(f"refused: runtime state not found: {state_path}", file=sys.stderr)
        return 2
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"refused: cannot parse runtime state: {exc}", file=sys.stderr)
        return 2
    current_state = str(state.get("current_state", "")).upper()
    if current_state not in TERMINAL_STATES:
        print(f"refused: workflow is not terminal (current_state: {current_state or 'unknown'})", file=sys.stderr)
        return 2

    candidate_retention = requires_default(state)
    if candidate_retention and args.apply:
        from runtime_state_publication import publication_guard, check_expected, digest
        try:
            expected=digest(state_path.read_bytes())
            # Acquire the same stable guard as staged publishers, then reload and
            # hold it across the entire validation/collection/deletion operation.
            with publication_guard(state_path):
                check_expected(state_path,expected)
                fresh=json.loads(state_path.read_text(encoding="utf-8"))
                if fresh!=state:
                    raise PruneRefusal("Candidate state changed before pruning")
                return _prune(args,root,runtime_dir,state_path,state,workflow_id,warnings,errors)
        except (PruneRefusal,OSError,ValueError) as exc:
            print(f"refused: v6 candidate retention: {exc}",file=sys.stderr)
            return 2
    return _prune(args,root,runtime_dir,state_path,state,workflow_id,warnings,errors)


def _prune(args,root,runtime_dir,state_path,state,workflow_id,warnings,errors):
    current_state = str(state.get("current_state", "")).upper()
    candidate_retention = requires_default(state)
    if candidate_retention:
        from check_knowledge_targets import CheckError, optional_regular_path
        try:
            verify_candidate_retention(root, state_path, state, workflow_id)
        except (PruneRefusal, CheckError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"refused: v6 candidate retention: {exc}", file=sys.stderr)
            return 2

    keep, ignored_outside = collect_keep_set(root, runtime_dir, state_path, warnings, errors)
    scope, evidence_dir = collect_scope(runtime_dir, workflow_id)
    if candidate_retention:
        try:
            for item in scope:
                # Reject aliases/reparse points before forming deletion candidates.
                if optional_regular_path(root, item.relative_to(root).as_posix()) != item:
                    raise PruneRefusal("Candidate evidence path is unsafe or missing")
            if errors:
                raise PruneRefusal("Referenced evidence could not be read")
        except (PruneRefusal, CheckError, OSError, ValueError) as exc:
            print(f"refused: v6 candidate retention: {exc}", file=sys.stderr)
            return 2
    if evidence_dir is not None:
        # Unreferenced by design, so the reference walk above cannot find them.
        for name in (METRICS_NAME, CONTEXT_GAPS_NAME, ADVISOR_HTML_NAME):
            if (evidence_dir / name).is_file():
                keep.add((evidence_dir / name).resolve())
    residue = collect_residue(scope, evidence_dir)
    candidates: list[tuple[Path, bool, int]] = []
    seen: set[Path] = set()
    for path in scope:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        try:
            size = resolved.stat().st_size
        except OSError:
            size = 0
        # Reachability always wins over a residue directory classification.
        if resolved in keep:
            continue
        if candidate_retention and path not in residue:
            # Unlinked diagnostics and candidate evidence are not yet certified
            # pruneable. Keep them until a reviewed retention policy is active.
            keep.add(resolved)
            continue
        candidates.append((resolved, path in residue, size))

    deleted: list[str] = []
    bytes_freed = 0
    if args.apply:
        for resolved, _is_residue, size in candidates:
            try:
                resolved.relative_to(runtime_dir)
            except ValueError:
                errors.append(f"skipped candidate outside runtime: {resolved}")
                continue
            try:
                resolved.unlink()
                bytes_freed += size
                deleted.append(resolved.relative_to(root).as_posix())
            except OSError as exc:
                errors.append(f"failed to delete {resolved.name}: {exc}")
        if evidence_dir is not None and evidence_dir.is_dir():
            remove_empty_dirs(evidence_dir)

    summary = {
        "workflow_id": workflow_id,
        "terminal_state": current_state,
        "applied": args.apply,
        **({"retention_mode": "v6_candidate_conservative"} if candidate_retention else {}),
        "kept": sorted(path.relative_to(root).as_posix() for path in keep),
        "prune_candidates": [
            {
                "path": resolved.relative_to(root).as_posix(),
                "bytes": size,
                "residue": is_residue,
            }
            for resolved, is_residue, size in candidates
        ],
        "deleted": deleted,
        "bytes_freed": bytes_freed,
        "ignored_outside_references": ignored_outside,
        "errors": errors,
    }
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"workflow: {workflow_id} (terminal state {current_state}, applied={args.apply})")
        print(f"keep set: {len(keep)} file(s)")
        print(f"prune candidates: {len(candidates)} file(s)")
        for resolved, is_residue, _size in candidates:
            label = "residue " if is_residue else ""
            print(f"  [{label}prune] {resolved.relative_to(root).as_posix()}")
        if args.apply:
            print(f"deleted {len(deleted)} file(s), freed {format_bytes(bytes_freed)}")
    if ignored_outside:
        print(
            f"note: {ignored_outside} reference(s) outside runtime scanned read-only and ignored",
            file=sys.stderr,
        )
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
