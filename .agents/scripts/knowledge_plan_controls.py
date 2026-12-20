"""Canonical planning paths and content/mode pins for ordinary scope checks."""
import re
from check_knowledge_targets import (
    CheckError, DOMAIN, POLICY_PATH, RUNTIME_PREFIX, baseline_entry, git,
    git_paths, optional_regular_path, relative_posix,
)

PROTECTED_ROOTS = frozenset((".git",".github",".omp",".claude",".codex"))
PLAN_SLOTS = {
    "implementation_plan": {"implementation-plan.md", "implementation_plan.md", "implementation.md", "plan.md"},
    "spec": {"spec.md"},
    "tasks": {"tasks.md"},
    "verification_plan": {"verification-plan.md", "verification_plan.md", "verification.md"},
}


def publication_slot(path):
    """A plan control may be broader than an automatically published planning artifact."""
    validate_path_name(path)
    parts = path.split("/")
    if len(parts) == 4 and parts[:2] == [".agents", "plans"]:
        for slot, names in PLAN_SLOTS.items():
            if parts[-1] in names:
                return slot
    reject("Expected a planning artifact within one .agents/plans package", path)


def reject(message, path=None):
    raise CheckError("plan_controls_invalid",message,path)


def validate_path_name(path):
    """Check persisted path eligibility without consulting today's Git tree."""
    if (not isinstance(path,str) or not relative_posix(path)
            or not path.endswith(".md") or re.search(r"[?*\[\]]",path)):
        reject("Expected exact canonical planning Markdown path",path)
    key=path.casefold()
    if (key.split("/")[0] in PROTECTED_ROOTS or key.startswith(DOMAIN.casefold())
            or key.rsplit("/",1)[-1] in ("agents.md","claude.md","gemini.md","watchdog.md")
            or key==POLICY_PATH.casefold() or key.startswith(RUNTIME_PREFIX)
            or (key.startswith(".agents/") and not key.startswith(".agents/plans/"))):
        reject("Protected harness or policy path cannot be a plan control",path)
    return path


def path_identity(root,path):
    validate_path_name(path)
    key=path.casefold()
    # Git exact spelling and on-disk spelling are independent checks. Refuse
    # case aliases on Windows too, including an alias of a deleted tracked path.
    current=root
    for part in path.split("/"):
        if current.is_dir():
            aliases=[entry.name for entry in current.iterdir() if entry.name.casefold()==part.casefold()]
            if aliases and aliases!=[part]:
                reject("Case-alias planning path",path)
        current=current/part
    for entry in git_paths(git(root,"ls-files","-z").stdout):
        if entry.casefold()==key and entry!=path:
            reject("Case-alias tracked planning path",path)
    optional_regular_path(root,path)
    return path


def validate_control(control):
    if not isinstance(control,dict) or set(control)!={"kind","entry","index_entry"}:
        reject("Invalid planning control shape")
    entry=control["entry"]
    index=control["index_entry"]
    if (not isinstance(entry,dict)
            or set(entry)!={"sha256","mode"} or not isinstance(entry["sha256"],str)
            or not re.fullmatch(r"[0-9a-f]{64}",entry["sha256"])
            or type(entry["mode"]) is not int or not 0<=entry["mode"]<=0o7777
            or control["kind"] not in ("tracked_plan","worktree_plan")
            or (control["kind"]=="worktree_plan" and index is not None)
            or (control["kind"]=="tracked_plan" and (not isinstance(index,str)
                or not re.fullmatch(r"100(?:644|755) (?:[0-9a-f]{40}|[0-9a-f]{64}) 0",index)))):
        reject("Invalid tracked control evidence")


def verify_control(root,path,control):
    validate_control(control)
    path_identity(root,path)
    if (baseline_entry(root,path)!=control["entry"]
            or git(root,"check-ignore","-q","--",path,allowed=(0,1)).returncode==0):
        reject("Approved control content or mode changed",path)


def content_only(before,after):
    """Mechanical part of S03, never a semantic/approval decision."""
    validate_control(before)
    validate_control(after)
    return before["entry"]["mode"]==after["entry"]["mode"]
