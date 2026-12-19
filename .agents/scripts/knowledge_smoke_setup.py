#!/usr/bin/env python3
"""Local F05 setup and hash-only evidence inventory. Never executes an agent."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

PINS = {
    "v5": ("91c3c81815ee62389ee1b880f8f729561f6a7232", "270d783b7393a7b5418f66b24d3e07ec319fa8ac"),
    "v6": ("801524ce96a6de586a74642ae7e29baea8a3b53d", "4d264695f658142cea798028c87d2365b109a9b9"),
}
RUNTIME = Path(".agents/orchestration/runtime")
SEED = {
    "smoke_app/__init__.py": "",
    "smoke_app/legacy.py": '"""Unrelated legacy utility."""\n\n\ndef label(value: str) -> str:\n    return value.strip()\n',
    "smoke_tests/test_legacy.py": 'import unittest\n\nfrom smoke_app.legacy import label\n\n\nclass LegacyTests(unittest.TestCase):\n    def test_label(self):\n        self.assertEqual(label("  example  "), "example")\n',
}


def git(root, *args):
    # A caller's alternate index/worktree/config must not redirect setup.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "-C", str(root), *args], env=env,
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if result.returncode:
        raise ValueError("Git command failed: " + args[0] + ": " + result.stderr.strip())
    return result.stdout.strip()


def prepare(source, destination, revision, expected_tree):
    source = source.resolve(strict=True)
    if Path(git(source, "rev-parse", "--show-toplevel")).resolve() != source:
        raise ValueError("Source must be the harness Git root")
    if os.path.lexists(destination):
        raise ValueError("Destination already exists; never reuse or overwrite a workspace")
    destination = destination.resolve()
    if destination == source or source in destination.parents:
        raise ValueError("Destination must be outside the harness checkout")
    if not destination.parent.is_dir():
        raise ValueError("Destination parent must already exist")
    if git(source, "rev-parse", "--verify", revision + "^{commit}") != revision:
        raise ValueError("Pinned harness commit unavailable")
    if git(source, "rev-parse", revision + "^{tree}") != expected_tree:
        raise ValueError("Pinned harness tree mismatch")
    destination.mkdir()
    # Only this newly created repository is writable. Fetch exactly the pinned
    # local commit, not the caller's dirty tree, secrets, remotes or sessions.
    git(destination, "init", "--template=", "--initial-branch=f05-smoke")
    git(destination, "config", "core.autocrlf", "false")
    git(destination, "fetch", "--depth=1", "--no-tags", "--no-recurse-submodules",
        str(source), revision)
    git(destination, "checkout", "--detach", revision)
    if git(destination, "rev-parse", "HEAD^{tree}") != expected_tree:
        raise ValueError("Materialized harness tree mismatch")
    if git(destination, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Materialized harness is not clean")
    for ref in (RUNTIME, Path(".agents/domain"), Path(".agents/project-knowledge.json"),
                Path("smoke_app"), Path("smoke_tests")):
        if os.path.lexists(destination / ref):
            raise ValueError("Expected absent greenfield path: " + ref.as_posix())
    git(destination, "check-ignore", "--quiet", (RUNTIME / "probe.json").as_posix())
    for ref, value in SEED.items():
        target = destination / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(value.encode("utf-8"))
    git(destination, "add", "--", "smoke_app", "smoke_tests")
    git(destination, "-c", "user.name=F05 Fixture", "-c", "user.email=f05-fixture@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-m", "Seed disposable F05 Python project")
    seed_commit = git(destination, "rev-parse", "HEAD")
    if (set(git(destination, "diff", "--name-only", revision, seed_commit).splitlines()) != set(SEED)
            or git(destination, "status", "--porcelain", "--untracked-files=all")
            or git(destination, "remote")):
        raise ValueError("Unexpected fixture delta, dirty checkout or configured remote")
    omp = shutil.which("omp")
    return {"kind": "f05-setup/v1", "status": "prepared" if omp else "blocked_missing_omp",
            "workspace": str(destination), "harness_commit": revision, "harness_tree": expected_tree,
            "seed_commit": seed_commit, "os": platform.platform(), "python": platform.python_version(),
            "git": git(destination, "--version"), "omp_path": omp,
            "certification": "NOT RUN", "manual_runtime_preflight_required": True}


def safe_type(path, expected):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise ValueError("Unsafe link/reparse point: " + str(path))
    if not expected(info.st_mode):
        raise ValueError("Unexpected file type: " + str(path))
    return info


def inventory(root, workflow):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", workflow):
        raise ValueError("Invalid canonical workflow identity")
    root = root.resolve(strict=True)
    runtime = root
    for part in RUNTIME.parts:
        runtime /= part
        safe_type(runtime, stat.S_ISDIR)
    state = runtime / (workflow + ".json")
    evidence = runtime / (workflow + "-evidence")
    files = [state]
    safe_type(state, stat.S_ISREG)
    safe_type(evidence, stat.S_ISDIR)

    def visit(directory):
        for child in sorted(directory.iterdir()):
            info = child.lstat()
            if stat.S_ISDIR(info.st_mode):
                safe_type(child, stat.S_ISDIR)
                visit(child)
            else:
                safe_type(child, stat.S_ISREG)
                files.append(child)

    visit(evidence)
    rows = []
    for path in files:
        before = safe_type(path, stat.S_ISREG)
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(65536), b""):
                digest.update(block)
        after = safe_type(path, stat.S_ISREG)
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            raise ValueError("Evidence changed during inventory: " + str(path))
        rows.append({"ref": path.relative_to(root).as_posix(), "size": after.st_size, "sha256": digest.hexdigest()})
    # Hashes are an inventory, not proof of a valid or actually executed workflow.
    return {"kind": "f05-evidence-inventory/v1", "workflow_id": workflow,
            "files": rows, "certification": "NOT ASSESSED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    setup = sub.add_parser("prepare")
    setup.add_argument("--harness-root", type=Path, required=True)
    setup.add_argument("--destination", type=Path, required=True)
    setup.add_argument("--lane", choices=PINS, default="v6")
    snapshot = sub.add_parser("inventory")
    snapshot.add_argument("--root", type=Path, required=True)
    snapshot.add_argument("--workflow-id", required=True)
    args = parser.parse_args()
    try:
        result = (prepare(args.harness_root, args.destination, *PINS[args.lane])
                  if args.command == "prepare" else inventory(args.root, args.workflow_id))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "error", "detail": str(exc)}, ensure_ascii=True))
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
