#!/usr/bin/env python3
"""Deterministic, environment-independent reuse cache for static checks.

Wraps one allowlisted stdlib-only repository validator: on a cache miss it runs
the command fresh, writes its log, and records the result; on a hit (same
workflow, same command, same workspace content fingerprint, prior pass) it
returns a ``reused`` verdict with the origin log. The verdict is the reuse
decision — callers consume it instead of re-deriving reuse.

The fingerprint hashes workspace content only (no Python/dependency/env
identity). Allowlist membership therefore requires the validator to stay
stdlib-only; a validator that gains external dependencies must leave the
allowlist. Cache scope is one workflow instance (``<workflow_id>-evidence``);
only passed (exit 0) results are ever reused.

Exit codes: the wrapped command's exit code after a fresh run, 0 on a reuse
hit, 2 safety refusal (unsafe workflow id, non-allowlisted command, unreadable
cache).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RUNTIME_REL = Path(".agents") / "orchestration" / "runtime"
FINGERPRINT_ROOTS = (
    ".agents/agent_instructions",
    ".agents/orchestration",
    ".agents/scripts",
    ".claude",
    ".codex",
    ".omp",
)
EXCLUDED_PARTS = {"__pycache__", "runtime", ".venv", "node_modules"}
EXCLUDED_SUFFIXES = {".pyc"}

# command string -> (script path relative to root, log slug); stdlib-only validators.
ALLOWLIST: dict[str, tuple[str, str]] = {
    "python .agents/scripts/validate_workflow_contracts.py": (
        ".agents/scripts/validate_workflow_contracts.py",
        "validate-workflow-contracts",
    ),
    "python .agents/scripts/validate_runtime_state.py": (
        ".agents/scripts/validate_runtime_state.py",
        "validate-runtime-state",
    ),
    "python .agents/scripts/validate_agent_contracts.py": (
        ".agents/scripts/validate_agent_contracts.py",
        "validate-agent-contracts",
    ),
    "python .agents/scripts/validate_test_scope_selector.py": (
        ".agents/scripts/validate_test_scope_selector.py",
        "validate-test-scope-selector",
    ),
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def iter_fingerprint_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for relative in FINGERPRINT_ROOTS:
        base = root / relative
        # The orchestration runtime dir is evidence state, not validator input.
        parts_filter = EXCLUDED_PARTS if relative == ".agents/orchestration" else EXCLUDED_PARTS - {"runtime"}
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            rel_parts = path.relative_to(root).parts
            if any(part in parts_filter for part in rel_parts[:-1]):
                continue
            if path.suffix.lower() in EXCLUDED_SUFFIXES:
                continue
            files.append(path)
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def workspace_fingerprint(root: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    count = 0
    for path in iter_fingerprint_files(root):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\n")
        try:
            digest.update(sha256_bytes(path.read_bytes()).encode("ascii"))
        except OSError:
            digest.update(b"unreadable\n")
        digest.update(b"\n")
        count += 1
    return digest.hexdigest(), count


def cache_key(command: str, root: Path, fingerprint: str) -> str:
    return sha256_bytes(
        f"{command}\n{root.resolve().as_posix()}\n{fingerprint}".encode("utf-8")
    )


def load_cache(evidence_dir: Path, warnings: list[str]) -> dict[str, Any]:
    cache_path = evidence_dir / "check-cache.json"
    if not cache_path.is_file():
        return {"entries": {}}
    try:
        value = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        warnings.append(f"unreadable cache ignored: {exc}")
        return {"entries": {}}
    if not isinstance(value, dict) or not isinstance(value.get("entries"), dict):
        warnings.append("malformed cache ignored; starting fresh")
        return {"entries": {}}
    return value


def save_cache(evidence_dir: Path, cache: dict[str, Any]) -> Path:
    cache_path = evidence_dir / "check-cache.json"
    cache_path.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")
    return cache_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".", help="Workspace root (default: current directory)")
    parser.add_argument("--workflow-id", required=True, help="Workflow id owning the cache")
    parser.add_argument("--command", required=True, help="Exact allowlisted command string")
    parser.add_argument("--json", action="store_true", help="Print the verdict as JSON")
    parser.add_argument("--evidence-case-id", help="Force fresh execution and record a cycle-bound static witness")
    parser.add_argument("--cycle-token", help="Exact tester cycle token for a fresh witness")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    warnings: list[str] = []
    root = Path(args.root).resolve()
    workflow_id = args.workflow_id
    if not workflow_id or "/" in workflow_id or "\\" in workflow_id or ".." in workflow_id:
        print("refused: --workflow-id must be a single safe path segment", file=sys.stderr)
        return 2
    if args.command not in ALLOWLIST:
        print(
            "refused: command is not in the static-check allowlist "
            "(stdlib-only repository validators)",
            file=sys.stderr,
        )
        return 2

    witness=args.evidence_case_id is not None or args.cycle_token is not None
    before=None
    controls=None
    frontier=None
    if witness:
        if not all(isinstance(v,str) and v.strip() and v==v.strip() for v in (args.evidence_case_id,args.cycle_token)):
            print("refused: evidence case and cycle token must be provided together",file=sys.stderr)
            return 2
        from knowledge_reuse_freshness import static_snapshot
        from check_knowledge_targets import CheckError,valid_workflow_id
        try:
            valid_workflow_id(workflow_id)
            from check_knowledge_targets import optional_regular_path,evidence_bytes,strict_json
            state_ref=f".agents/orchestration/runtime/{workflow_id}.json"
            if optional_regular_path(root,state_ref) is not None:
                state=strict_json(evidence_bytes(root,state_ref),state_ref,"static_witness_invalid")
                if state.get("workflow_id")!=workflow_id:
                    raise CheckError("static_witness_invalid","Execution witness workflow differs from canonical runtime")
                from knowledge_core import context,trusted_controls,pointer
                k,intent,_=context(root,state)
                if state["execution"].get("dispatch_return",{}).get("cycle_token")!=args.cycle_token:
                    raise CheckError("static_witness_invalid","Execution witness cycle differs from verified workflow")
                controls=trusted_controls(root,intent)
                if k.get("outstanding_boundary"):
                    frontier=pointer(root,workflow_id,k["outstanding_boundary"]).get("baseline")
            before=static_snapshot(root,controls,frontier=frontier)
        except (CheckError,OSError,ValueError) as exc:
            print(f"refused: {exc}",file=sys.stderr)
            return 2
    script_rel, slug = ALLOWLIST[args.command]
    fingerprint, file_count = workspace_fingerprint(root)
    key = cache_key(args.command, root, fingerprint)

    if witness:
        # Preflight outputs before executing or mutating the legacy cache/log.
        from knowledge_reuse_freshness import witness_ref
        from check_knowledge_targets import CheckError,ignored_runtime_ref,optional_regular_path
        ref=witness_ref(workflow_id,args.cycle_token,args.evidence_case_id,args.command)
        prefix=(RUNTIME_REL/f"{workflow_id}-evidence").as_posix()
        try:
            for target in (ref,prefix+"/check-cache.json",prefix+f"/cached-checks/{slug}-{key[:12]}.log"):
                ignored_runtime_ref(root,workflow_id,target)
            if optional_regular_path(root,ref) is not None:
                raise CheckError("static_witness_invalid","Original execution witness already exists")
        except (CheckError,OSError,ValueError) as exc:
            print(f"refused: {exc}",file=sys.stderr)
            return 2

    evidence_dir = (root / RUNTIME_REL / f"{workflow_id}-evidence").resolve()
    evidence_dir.mkdir(parents=True, exist_ok=True)
    cache = load_cache(evidence_dir, warnings)
    entry = cache["entries"].get(key)
    if not witness and isinstance(entry, dict) and entry.get("status") == "passed":
        verdict = {
            "workflow_id": workflow_id,
            "command": args.command,
            "status": "reused",
            "origin_log": entry.get("log_path"),
            "origin_ran_at": entry.get("ran_at"),
            "fingerprint": fingerprint,
            "key": key,
        }
        if args.json:
            print(json.dumps(verdict, indent=2))
        else:
            print(f"reused: {args.command} (origin log {verdict['origin_log']})")
        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)
        return 0

    logs_dir = evidence_dir / "cached-checks"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / f"{slug}-{key[:12]}.log"
    ran_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    process = subprocess.run(
        [sys.executable, str(root / script_rel)],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    log_path.write_text(
        f"# command: {args.command}\n# ran_at: {ran_at}\n"
        f"# exit_code: {process.returncode}\n\n"
        f"--- stdout ---\n{process.stdout}\n--- stderr ---\n{process.stderr}\n",
        encoding="utf-8",
    )
    status = "passed" if process.returncode == 0 else "failed"
    cache["entries"][key] = {
        "command": args.command,
        "fingerprint": fingerprint,
        "exit_code": process.returncode,
        "status": status,
        "log_path": log_path.relative_to(root).as_posix(),
        "ran_at": ran_at,
    }
    cache["workflow_id"] = workflow_id
    save_cache(evidence_dir, cache)
    verdict = {
        "workflow_id": workflow_id,
        "command": args.command,
        "status": "executed",
        "exit_code": process.returncode,
        "log_path": log_path.relative_to(root).as_posix(),
        "fingerprint": fingerprint,
        "fingerprint_files": file_count,
        "key": key,
        "ran_at": ran_at,
    }
    if witness:
        from knowledge_reuse_freshness import static_snapshot,witness_ref
        from check_knowledge_targets import CheckError,ignored_runtime_ref,digest_bytes
        try:
            after=static_snapshot(root,controls,frontier=frontier)
            if before!=after or fingerprint!=before["fingerprint"]:
                raise CheckError("static_witness_invalid","Static execution inputs changed")
            if process.returncode==0:
                ref=witness_ref(workflow_id,args.cycle_token,args.evidence_case_id,args.command)
                ignored_runtime_ref(root,workflow_id,ref)
                value={"contract":"static-execution-witness/v1","workflow_id":workflow_id,
                       "cycle_token":args.cycle_token,"case_id":args.evidence_case_id,
                       "command":args.command,"status":"executed","exit_code":0,
                       "snapshot":before,"log":{"ref":verdict["log_path"],"sha256":digest_bytes(log_path.read_bytes())},
                       "key":key,"ran_at":ran_at}
                with (root/ref).open("xb") as handle:
                    handle.write((json.dumps(value,sort_keys=True)+"\n").encode("utf-8"))
                verdict["execution_witness_ref"]=ref
        except (CheckError,OSError,ValueError) as exc:
            print(f"refused: {exc}",file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(verdict, indent=2))
    else:
        print(f"executed: {args.command} (exit {process.returncode}, log {verdict['log_path']})")
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    return process.returncode


if __name__ == "__main__":
    sys.exit(main())
