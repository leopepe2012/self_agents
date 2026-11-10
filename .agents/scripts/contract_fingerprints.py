#!/usr/bin/env python3
"""Read-only content fingerprints for the orchestrator guide and its contracts.

Prints path, sha256, line count, and byte count for ``ORCHESTRATOR.md`` and
every ``contracts/*.md`` (not recursive), or for the ``--path`` arguments.
The orchestrator compares the sha256 with the value it saw right after a
full in-session read to decide whether a contract is unchanged (reload rule
in ``ORCHESTRATOR.md``). The script has no clock input and writes nothing.

``lines`` counts newline bytes, as ``wc -l`` does; ``bytes`` is the file size;
``sha256`` is over the raw bytes, so a line-ending change is a change.

Exit codes: 0 success; 2 refusal (a ``--path`` that is not a safe
workspace-relative POSIX path, a ``--path`` that does not name an existing
regular file inside the workspace, or an empty default set). With ``--json``
every run prints exactly one JSON object on stdout, including a refusal
(``{"files": null, "errors": [...]}``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path, PurePosixPath

ORCHESTRATION_REL = ".agents/orchestration"


def is_workspace_path(value: str) -> bool:
    """Workspace-relative POSIX path: no backslash, not absolute, no empty, ``.`` or ``..`` segment."""
    if not value or "\\" in value or PurePosixPath(value).is_absolute():
        return False
    return all(segment not in {"", ".", ".."} for segment in value.split("/"))


def default_paths(root: Path) -> list[str]:
    orchestration = root / ORCHESTRATION_REL
    paths = []
    if (orchestration / "ORCHESTRATOR.md").is_file():
        paths.append(f"{ORCHESTRATION_REL}/ORCHESTRATOR.md")
    contracts = orchestration / "contracts"
    if contracts.is_dir():
        paths.extend(
            f"{ORCHESTRATION_REL}/contracts/{entry.name}"
            for entry in contracts.iterdir()
            if entry.is_file() and entry.name.endswith(".md")
        )
    return paths


def fingerprint(root: Path, relative: str) -> dict[str, object]:
    data = (root / relative).read_bytes()
    return {
        "path": relative,
        "sha256": hashlib.sha256(data).hexdigest(),
        "lines": data.count(b"\n"),
        "bytes": len(data),
    }


def emit(payload: dict[str, object]) -> None:
    """Write UTF-8 bytes directly so the output is identical on every platform."""
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    parser.add_argument(
        "--path",
        action="append",
        default=[],
        help="Workspace-relative file to fingerprint instead of the default set. May be repeated.",
    )
    parser.add_argument("--json", action="store_true", help="Print one JSON object instead of plain lines")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.root).resolve()
    errors: list[str] = []

    if args.path:
        relatives = sorted(set(args.path))
        for relative in relatives:
            if not is_workspace_path(relative):
                errors.append(f"--path {relative!r}: safe workspace-relative POSIX path required")
                continue
            target = root / relative
            if not target.is_file() or not target.resolve().is_relative_to(root):
                errors.append(f"--path {relative!r}: not an existing regular file inside the workspace")
    else:
        relatives = sorted(default_paths(root))
        if not relatives:
            errors.append(f"no ORCHESTRATOR.md or contracts/*.md found under {ORCHESTRATION_REL}")

    files: list[dict[str, object]] = []
    if not errors:
        try:
            files = [fingerprint(root, relative) for relative in relatives]
        except OSError as exc:
            errors.append(f"cannot read contract file: {exc}")

    if errors:
        if args.json:
            emit({"files": None, "errors": errors})
        for error in errors:
            print(f"refused: {error}", file=sys.stderr)
        return 2

    if args.json:
        emit({"files": files})
    else:
        for item in files:
            print(f"{item['sha256']}  {item['lines']}  {item['bytes']}  {item['path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
