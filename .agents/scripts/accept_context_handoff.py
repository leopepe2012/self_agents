#!/usr/bin/env python3
"""Check optional root-explorer intake; emit a candidate and original bytes, never persist them.

Exit 0 verifies metadata, tuple, files and anchors only. Receipt and actual
root-call provenance remain orchestrator judgments (RUNTIME_CONTRACT.md).
Exit 1 is optional intake failure; exit 2 is malformed CLI/trusted tuple input.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

# Intake is read-only, including when importing the shared shape checks.
sys.dont_write_bytecode = True
from validate_runtime_state import (
    CONTEXT_HUB_ID,
    context_hub_dispatch_errors,
    context_hub_path_is_safe,
    context_hub_record_errors,
)

BEGIN = "CONTEXT_HUB_METADATA_BEGIN"
END = "CONTEXT_HUB_METADATA_END"


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_object(text: str) -> dict[str, Any]:
    value = json.loads(text, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise ValueError("JSON must be an object")
    return value


def safe_target(root: Path, relative: str, *, exists: bool = True) -> Path:
    if not context_hub_path_is_safe(relative):
        raise ValueError(f"unsafe workspace-relative POSIX path: {relative!r}")
    candidate = root / relative
    current = root
    # Inspect ancestors before resolving: an in-root symlink is unsafe too.
    for part in relative.split("/"):
        current /= part
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError(f"symlink/reparse path is unsafe: {relative}")
    if not candidate.resolve().is_relative_to(root):
        raise ValueError(f"path outside workspace: {relative}")
    if exists and not stat.S_ISREG(candidate.stat().st_mode):
        raise ValueError(f"readable regular file required: {relative}")
    return candidate


def extract_metadata(text: str) -> dict[str, Any]:
    body: list[str] = []
    opened = False
    closed = False
    # Do not split on Unicode line separators embedded in literal JSON strings.
    for line in text.split("\n"):
        marker = line.removesuffix("\r")
        if marker == BEGIN:
            if opened or closed:
                raise ValueError("exactly one metadata marker pair required")
            opened = True
        elif marker == END:
            if not opened or closed:
                raise ValueError("unbalanced metadata markers")
            opened = False
            closed = True
        elif opened:
            body.append(line)
    if opened or not closed:
        raise ValueError("missing complete metadata marker block")
    return parse_object("\n".join(body))


def accept(root: Path, handoff: str, trusted: dict[str, Any]) -> dict[str, Any]:
    original = safe_target(root, handoff).read_bytes()
    metadata = extract_metadata(original.decode("utf-8"))
    if metadata.get("context_hub") != CONTEXT_HUB_ID:
        raise ValueError("unsupported context_hub metadata marker")
    actual = {key: metadata.get(key) for key in ("workflow_id", "producer_role", "dispatch")}
    if actual != trusted:
        raise ValueError("metadata does not match the trusted dispatch tuple")
    paths = metadata.get("cited_paths")
    if not isinstance(paths, list):
        raise ValueError("cited_paths must be an array")
    sources = []
    seen: set[str] = set()
    for path in paths:
        target = safe_target(root, path)
        if path in seen:
            raise ValueError("duplicate cited path")
        seen.add(path)
        sources.append({"path": path, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()})
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                          capture_output=True, check=True, text=True, encoding="utf-8").stdout.strip()
    token = trusted["dispatch"]["token"]
    workflow = trusted["workflow_id"]
    record = {
        "context_hub": CONTEXT_HUB_ID,
        "record_id": token,
        **trusted,
        "handoff_ref": f".agents/orchestration/runtime/{workflow}-evidence/handoffs/{token}.md",
        "handoff_sha256": hashlib.sha256(original).hexdigest(),
        "head_commit": head,
        "cited_sources": sources,
        "accepted_by": "orchestrator",
        "supersedes": [],
        "producer_gaps": metadata.get("producer_gaps", []),
    }
    issues = context_hub_record_errors(record, workflow)
    if issues:
        raise ValueError("; ".join(issues))
    # Destination safety is checked now and must be rechecked by the storage owner.
    safe_target(root, record["handoff_ref"], exists=False)
    return {"record": record, "handoff_base64": base64.b64encode(original).decode("ascii")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--handoff", required=True)
    parser.add_argument("--dispatch-json", required=True)
    args = parser.parse_args()
    try:
        trusted = parse_object(args.dispatch_json)
        issues = context_hub_dispatch_errors(trusted)
        if set(trusted) != {"workflow_id", "producer_role", "dispatch"}:
            issues.append("trusted tuple requires exactly workflow_id, producer_role, dispatch")
        dispatch = trusted.get("dispatch")
        if isinstance(dispatch, dict) and set(dispatch) != {"token", "question_id", "origin", "state"}:
            issues.append("trusted dispatch requires exactly token, question_id, origin, state")
        if issues:
            raise ValueError("; ".join(issues))
    except (ValueError, RecursionError) as exc:
        print(f"invalid trusted tuple: {exc}", file=sys.stderr)
        return 2
    try:
        output = accept(args.root.resolve(strict=True), args.handoff, trusted)
    except (OSError, ValueError, RuntimeError, RecursionError, subprocess.SubprocessError) as exc:
        print(f"optional context intake failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(output, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
