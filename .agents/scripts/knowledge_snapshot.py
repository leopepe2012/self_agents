"""Host-side Git handoff. The host supplies verified terminal, scope and retirement evidence."""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from check_knowledge_targets import CheckError
from knowledge_plan_controls import path_identity, publication_slot
from runtime_state_publication import publication_guard, sync_dir


_KINDS = {"implementer": "production", "worker": "production", "tester": "test",
          "planner": "plan", "explorer": "support", "req_analyzer": "support"}
_REGULAR = {b"000000", b"100644", b"100755"}


@contextmanager
def _raw_checkout(root, env, common):
    """Use the actual index and object store, but no local info/attributes.

    Git gives info/attributes precedence even over an explicit empty attribute
    tree. Isolate just the metadata lookup; never rename a user's attributes.
    """
    if not (common / "info" / "attributes").exists():
        yield
        return
    with tempfile.TemporaryDirectory() as temporary:
        metadata = Path(temporary)
        (metadata / "refs").mkdir()
        (metadata / "objects").mkdir()
        (metadata / "HEAD").write_text(_text(root, "rev-parse", "HEAD") + "\n", encoding="ascii")
        config = common / "config"
        if config.is_file():
            # Refer to repository configuration without copying credentials
            # or changing how its relative includes resolve.
            include = json.dumps(config.as_posix(), ensure_ascii=False)
            (metadata / "config").write_text("[include]\n\tpath = " + include + "\n", encoding="utf-8")
        exclude = common / "info" / "exclude"
        if exclude.is_file():
            (metadata / "info").mkdir()
            shutil.copyfile(exclude, metadata / "info" / "exclude")
        env["GIT_DIR"] = str(metadata)
        env["GIT_WORK_TREE"] = str(root)
        env["GIT_OBJECT_DIRECTORY"] = str(common / "objects")
        if "GIT_INDEX_FILE" not in env:
            env["GIT_INDEX_FILE"] = _text(root, "rev-parse", "--path-format=absolute", "--git-path", "index")
        yield


def _git(root, *args, index=None, data=None, check=True, target=False):
    # A host launched from a Git hook must not redirect the checkout, index or objects.
    config_env = {"GIT_CONFIG_SYSTEM", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_ATTR_NOSYSTEM"}
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("GIT_") or (target and k.upper() in config_env)}
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    options = ["--no-replace-objects"]
    if not target:
        options.extend(("-c", "core.autocrlf=false", "-c", "core.eol=lf",
                        "-c", "core.safecrlf=false", "-c", "core.attributesFile=" + os.devnull))
        env["GIT_ATTR_NOSYSTEM"] = "1"
    convert = not target and (args[0] in ("add", "checkout-index") or "restore" in args[:2])
    if convert:
        # Use an empty attributes tree for both checkout and staging. The
        # content must not depend on configured clean/smudge drivers.
        env["GIT_ATTR_SOURCE"] = _git(root, "hash-object", "-t", "tree", "--stdin", data=b"").stdout.decode().strip()
        drivers = _git(root, "config", "--null", "--name-only", "--get-regexp",
                       r"^filter\..*\.(clean|smudge|process|required)$", check=False)
        if drivers.returncode not in (0, 1):
            raise CheckError("snapshot_git_failed", "Cannot determine checkout filter configuration")
        for driver in sorted({os.fsdecode(key).rsplit(".", 1)[0] for key in drivers.stdout.split(b"\0") if key}):
            for setting in ("clean=", "smudge=", "process=", "required=false"):
                options.extend(("-c", driver + "." + setting))
    with ExitStack() as stack:
        if convert:
            common = Path(_text(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
            stack.enter_context(_raw_checkout(root, env, common))
        result = subprocess.run(["git", *options, *args], cwd=root,
                                input=data, capture_output=True, env=env)
    if check and result.returncode:
        raise CheckError("snapshot_git_failed", result.stderr.decode("utf-8", "replace").strip())
    return result


def _text(root, *args):
    return _git(root, *args).stdout.decode("utf-8").rstrip("\n")


def _ref(root, ref):
    result = _git(root, "rev-parse", "--verify", "--quiet", ref, check=False)
    return result.stdout.decode("ascii").strip() if result.returncode == 0 else None


def _checked_out(root, ref):
    return _git(root, "symbolic-ref", "-q", "HEAD", check=False).stdout.rstrip(b"\n") == ref.encode()


def _save(path, state):
    staged = path.with_suffix(".tmp")
    with staged.open("w", encoding="utf-8") as stream:
        json.dump(state, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(staged, path)
    sync_dir(path.parent)


@contextmanager
def _attempt(root, attempt_id, *, create=False, resume=False):
    if not isinstance(attempt_id, str) or not attempt_id:
        raise CheckError("invalid_attempt", "Supply a nonempty attempt ID")
    if Path(_text(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise CheckError("invalid_workspace", "Use the canonical target checkout")
    directory = Path(_text(root, "rev-parse", "--absolute-git-dir")) / "knowledge-snapshots"
    directory.mkdir(exist_ok=True)
    key = hashlib.sha256(attempt_id.encode()).hexdigest()
    path = directory / (key + ".json")
    # One checkout-wide guard covers freeze, retirement and the entire CAS/checkout gap.
    with publication_guard(directory / "integration"):
        if create and not (resume and path.exists()):
            if path.exists():
                raise CheckError("attempt_exists", "Use a fresh attempt ID")
            state = {}
        else:
            if not path.is_file():
                raise CheckError("invalid_attempt", "No recorded workspace for this attempt")
            state = json.loads(path.read_bytes())
        yield path, state


def _require_active(state, field, supplied):
    if state.get("retired"):
        raise CheckError("workspace_retired", "Use a new attempt; this workspace is retired")
    if state.get(field) != supplied:
        raise CheckError("invalid_workspace", "Use the exact recorded workspace or snapshot")


def _clean_paths(root, oid, expected):
    if not expected:
        return True
    if _git(root, "--literal-pathspecs", "diff", "--cached", "--quiet", "--no-renames", oid,
            "--", *expected, check=False).returncode:
        return False
    return all(_file_state(root, name) == value for name, value in expected.items())


def _target_clean(root, oid, names):
    """Use normal Git conversion rules, even when HEAD has advanced ahead of the index."""
    if not names:
        return True
    for options in (("--cached", oid), ()):
        diff = _git(root, "--literal-pathspecs", "diff", "--quiet", "--no-ext-diff", "--no-textconv",
                    "--no-renames", *options, "--", *names, check=False, target=True)
        if diff.returncode:
            return False
    return not _git(root, "--literal-pathspecs", "ls-files", "--others", "-z", "--", *names, target=True).stdout


def _expected_paths(root, directory, oid, names, *, target=False):
    if not names:
        return {}
    with tempfile.TemporaryDirectory(dir=directory) as scratch:
        checkout = _checkout_paths(root, scratch, oid, names, target=target)
        return {name: _file_state(checkout, name) for name in names}


def _ref_cas(root, target, new, old, marker):
    """Unified Git reservation step for plan publication, integration and revert (design §5.3).

    The target moves from the checked expected-old OID and the marker is created in one ref
    transaction, so a matching target alone never proves the effect and recovery reads the
    actual effect from the marker instead of running Git again.
    """
    commands = f"update {target} {new} {old}\ncreate {marker} {new}\n"
    return _git(root, "update-ref", "--no-deref", "--stdin", data=commands.encode(), check=False)


def _sync_paths(root, oid, names):
    """Bring only `names` in the index and checkout to `oid`; other local edits stay untouched."""
    return not names or not _git(root, "--literal-pathspecs", "restore", "--source=" + oid, "--staged",
                                 "--worktree", "--", *names, check=False, target=True).returncode


def _plan_manifest(artifacts):
    if not isinstance(artifacts, (list, tuple)) or not artifacts:
        raise CheckError("invalid_plan_artifacts", "Supply the approved planning paths and SHA-256 values")
    pins = {}
    slots = set()
    packages = set()
    for entry in artifacts:
        if (not isinstance(entry, dict) or set(entry) != {"path", "sha256"}
                or not isinstance(entry["path"], str) or _unsafe(entry["path"])
                or not isinstance(entry["sha256"], str) or not re.fullmatch("[a-f0-9]{64}", entry["sha256"])
                or entry["path"].casefold() in pins):
            raise CheckError("invalid_plan_artifacts", "Require unique safe approved paths and exact SHA-256 values")
        try:
            slot = publication_slot(entry["path"])
        except CheckError as exc:
            raise CheckError("invalid_plan_artifacts", str(exc)) from exc
        packages.add(entry["path"].rsplit("/", 1)[0])
        if slot in slots or len(packages) != 1:
            raise CheckError("invalid_plan_artifacts", "Approve distinct slots from one planning package")
        slots.add(slot)
        pins[entry["path"].casefold()] = entry
    return {item["path"]: item["sha256"] for item in sorted(pins.values(), key=lambda item: item["path"])}


def _plan_matches(root, pins):
    for name, digest in pins.items():
        observed = _file_state(root, name)
        if not observed or observed[1] != digest:
            return False
    return True


def _plan_index(root, pins):
    entries = _git(root, "--literal-pathspecs", "ls-files", "--stage", "-z", "--", *pins).stdout
    return hashlib.sha256(entries).hexdigest()


def _settle_plan(root, intent, pins):
    target, base, oid = intent["target_ref"], intent["base_oid"], intent["oid"]
    marker = intent["marker"]
    if (not _checked_out(root, target) or _ref(root, target) != oid or _ref(root, marker) != oid
            or not _plan_matches(root, pins)):
        raise CheckError("plan_publication_pending", "Check the plan marker, target and approved bytes")
    index_diff = ("--literal-pathspecs", "diff", "--cached", "--quiet", oid, "--", *pins)
    if _git(root, *index_diff, check=False).returncode:
        # An intervening staged edit is not a crash remnant. Never replace it.
        if _plan_index(root, pins) != intent["index_sha256"]:
            raise CheckError("plan_publication_pending", "Resolve intervening staged planning changes")
        _git(root, "--literal-pathspecs", "restore", "--source=" + oid, "--staged", "--", *pins, target=True)
    if (_git(root, *index_diff, check=False).returncode or not _checked_out(root, target)
            or _ref(root, target) != oid or _ref(root, marker) != oid or not _plan_matches(root, pins)):
        raise CheckError("plan_publication_pending", "Reconcile the exact plan publication before approval")
    return {**intent, "disposition": "published" if oid != base else "already_published"}


def _apply_plan(root, intent, pins):
    target, base, oid, marker = (intent[key] for key in ("target_ref", "base_oid", "oid", "marker"))
    if _ref(root, marker) is None:
        if (not _checked_out(root, target) or _ref(root, target) != base or not _plan_matches(root, pins)
                or _plan_index(root, pins) != intent["index_sha256"]):
            raise CheckError("plan_publication_pending", "Restore the exact pending plan baseline before publication")
        if _ref_cas(root, target, oid, base, marker).returncode:
            raise CheckError("plan_publication_pending", "Check the plan publication transaction before resuming")
    return _settle_plan(root, intent, pins)


def recover_plan(root, intent):
    """Only an explicit matching host request may finish this exact reserved transaction."""
    pins = _plan_manifest(intent["manifest"])
    for name in pins:
        path_identity(root, name)
    with _attempt(root, "plan:" + intent["marker"].rsplit("/", 1)[-1], create=True):
        return _apply_plan(root, intent, pins)


def publish_plan(root, target_ref, base_oid, approved_plan_artifacts, *, operation_id=None, reserve=None):
    """Publish only approved raw blobs. The private index never inherits user staging."""
    pins = _plan_manifest(approved_plan_artifacts)
    for name in pins:
        path_identity(root, name)
    if not any(publication_slot(name) == "implementation_plan" for name in pins):
        raise CheckError("invalid_plan_artifacts", "A publication requires the reviewed implementation plan")
    identity = hashlib.sha256(json.dumps([operation_id, target_ref, base_oid, pins], sort_keys=True).encode()).hexdigest()
    marker = "refs/knowledge-plans/" + identity
    with _attempt(root, "plan:" + identity, create=True) as (path, _):
        if not target_ref.startswith("refs/heads/") or not _checked_out(root, target_ref):
            raise CheckError("invalid_baseline", "Use the checked-out target branch")
        current = _ref(root, target_ref)
        previous = _ref(root, marker)
        if not current or current not in (base_oid, previous):
            raise CheckError("invalid_baseline", "Plan publication target moved")
        if not _plan_matches(root, pins):
            raise CheckError("plan_artifact_changed", "Planning bytes differ from the recorded approval")
        oid = current
        if previous is None:
            with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
                index = Path(scratch) / "index"
                _git(root, "read-tree", base_oid, index=index)
                entries = []
                for name, digest in pins.items():
                    raw = (root / name).read_bytes()
                    if hashlib.sha256(raw).hexdigest() != digest:
                        raise CheckError("plan_artifact_changed", "Approved bytes changed during publication")
                    blob = _git(root, "hash-object", "-w", "--stdin", data=raw).stdout.strip()
                    mode = b"100755" if (root / name).stat().st_mode & 0o111 else b"100644"
                    entries.append(mode + b" " + blob + b"\t" + name.encode() + b"\0")
                _git(root, "update-index", "-z", "--index-info", data=b"".join(entries), index=index)
                tree = _git(root, "write-tree", index=index).stdout.decode().strip()
            if tree != _text(root, "rev-parse", base_oid + "^{tree}"):
                changed = _git(root, "diff-tree", "--no-commit-id", "--name-only", "--no-renames",
                               "-r", "-z", base_oid, tree).stdout.decode().split("\0")[:-1]
                if not set(changed) <= pins.keys():
                    raise CheckError("invalid_plan_artifacts", "Plan publication would remove unrelated tracked paths")
                oid = _text(root, "commit-tree", tree, "-p", base_oid, "-m", "Publish approved planning artifacts")
                if not _plan_matches(root, pins) or not _checked_out(root, target_ref):
                    raise CheckError("plan_artifact_changed", "Approved planning inputs changed before publication")
        elif previous != current or operation_id is not None:
            raise CheckError("invalid_baseline", "Reconcile the original plan publication receipt")
        intent = {"operation_id": operation_id, "manifest": approved_plan_artifacts,
                  "oid": oid, "base_oid": base_oid, "target_ref": target_ref, "marker": marker,
                  "index_sha256": _plan_index(root, pins)}
        if reserve:
            reserve(intent)
        result = _apply_plan(root, intent, pins)
        if previous:
            result["disposition"] = "already_published"
        return result


def _checkout_writer(root, branch, writer, base):
    # Avoid worktree add's implicit checkout; it would consult the shared
    # info/attributes before the isolated checkout environment can be applied.
    _git(root, "worktree", "add", "-q", "--no-checkout", "-b", branch, str(writer), base)
    _git(writer, "read-tree", base)
    _git(writer, "checkout-index", "--all")


def provision(root, attempt_id, target_ref, base_oid, *, allowed_paths=None, approved_plan_artifacts=()):
    """Fork a checked-out target without inheriting unrelated local edits."""
    with _attempt(root, attempt_id, create=True) as (path, state):
        if (not target_ref.startswith("refs/heads/") or not _checked_out(root, target_ref)
                or not base_oid or _ref(root, target_ref) != base_oid):
            raise CheckError("invalid_baseline", "Select the current target branch and full commit OID")
        pins = _plan_manifest(approved_plan_artifacts) if approved_plan_artifacts else {}
        if not _plan_matches(root, pins):
            raise CheckError("plan_artifact_changed", "Approved planning bytes changed")
        names = sorted(set(allowed_paths or ()))
        if any(_unsafe(name) for name in names):
            raise CheckError("invalid_baseline", "Writer paths must be safe relative paths")
        baseline = _expected_paths(root, path.parent, base_oid, names)
        if not _target_clean(root, base_oid, names):
            raise CheckError("invalid_baseline", "Resolve edits on the reserved writer paths")
        branch = "knowledge-attempt/" + path.stem
        writer = path.parent / path.stem
        _checkout_writer(root, branch, writer, base_oid)
        if not _clean_paths(writer, base_oid, baseline) or not _plan_matches(writer, pins):
            raise CheckError("invalid_baseline", "Linked checkout does not reproduce the approved bytes")
        workspace = {"attempt_id": attempt_id, "path": str(writer), "branch_ref": "refs/heads/" + branch,
                     "target_ref": target_ref, "base_oid": base_oid}
        state.update(workspace=workspace, baseline=names, plan=pins)
        _save(path, state)
        return {"workspace": workspace}


def begin_terminal(root, workspace, terminal, infrastructure):
    """Record correlation before retaining the callback. This is not proof of a terminal."""
    with _attempt(root, workspace["attempt_id"]) as (path, state):
        _require_active(state, "workspace", workspace)
        frontier = {"terminal": terminal, "infrastructure": infrastructure}
        if "snapshot" in state or state.get("settlement", frontier) != frontier:
            raise CheckError("invalid_attempt", "Terminal reservation differs from the recorded workspace")
        state["settlement"] = frontier
        _save(path, state)


def terminal_snapshot(root, workspace, terminal, *, recover=False):
    """Never stage the writer again, even if the callback died before the first snapshot save."""
    with _attempt(root, workspace["attempt_id"]) as (path, state):
        _require_active(state, "workspace", workspace)
        frontier = state.get("settlement")
        if not frontier or frontier["terminal"] != terminal:
            raise CheckError("invalid_attempt", "Terminal differs from the recorded settlement")
        frozen = state.get("snapshot")
        if frozen:
            if frozen != {k: v for k, v in workspace.items() if k != "path"} | {"oid": frozen["oid"]}:
                raise CheckError("invalid_workspace", "Terminal snapshot differs from the original workspace")
            if recover and not state.get("pinned"):
                _pin_snapshot(root, path, state)
        return frozen, frontier["infrastructure"]


def _pin_snapshot(root, path, state):
    snapshot = state["snapshot"]
    branch = snapshot["branch_ref"]
    if _ref(root, branch) != snapshot["oid"]:
        _git(root, "update-ref", "--no-deref", branch, snapshot["oid"], snapshot["base_oid"])
    state["pinned"] = True
    _save(path, state)


def freeze(root, workspace, *, terminal=None):
    """Pin one terminal delta. Retrying freeze never admits later writer edits."""
    with _attempt(root, workspace["attempt_id"]) as (path, state):
        _require_active(state, "workspace", workspace)
        writer = Path(workspace["path"])
        base, branch = workspace["base_oid"], workspace["branch_ref"]
        if "snapshot" not in state:
            if state.get("settlement", {}).get("terminal") != terminal:
                raise CheckError("invalid_attempt", "Only the original callback may capture the terminal delta")
            if not _checked_out(writer, branch) or _ref(writer, branch) != base:
                raise CheckError("invalid_workspace", "Writer branch no longer matches its baseline")
            with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
                index = Path(scratch) / "index"
                _git(writer, "read-tree", base, index=index)
                # On core.filemode=false filesystems a staged chmod is the only record
                # of executable intent. Import entries, not skip-worktree/assume-valid flags.
                if _git(writer, "diff", "--cached", "--quiet", base, check=False).returncode:
                    entries = _git(writer, "ls-files", "--stage", "-z").stdout
                    _git(writer, "update-index", "-z", "--index-info", index=index, data=entries)
                _git(writer, "add", "-A", "--", ".", index=index)
                tree = _git(writer, "write-tree", index=index).stdout.decode().strip()
            oid = _text(root, "commit-tree", tree, "-p", base, "-m", "Freeze terminal writer snapshot")
            state["snapshot"] = {k: v for k, v in workspace.items() if k != "path"} | {"oid": oid}
            _save(path, state)
        snapshot = state["snapshot"]
        if not state.get("pinned"):
            _pin_snapshot(root, path, state)
        return {"snapshot": snapshot}


def _unsafe(name):
    parts = name.casefold().split("/")
    return (any(not part or part.endswith((".", " ")) or part == ".git" for part in parts)
            or re.search(r"[\x00-\x1f\x7f\udc80-\udcff\\:]", name)
            or parts[:3] == [".agents", "orchestration", "runtime"])


def _validate(root, snapshot, approved_scope, role):
    base, oid = snapshot["base_oid"], snapshot["oid"]
    if _text(root, "rev-list", "--parents", "-1", oid) != f"{oid} {base}":
        raise CheckError("invalid_snapshot", "Expected a single parent at the recorded baseline")
    # Disable similarity detection so every rename is authorized as deletion AND addition.
    raw = _git(root, "diff-tree", "--no-commit-id", "--raw", "--no-renames", "-r", "-z", base, oid).stdout
    records = iter(raw.split(b"\0")[:-1])
    allowed = set(approved_scope["allowed_paths"])
    reasons = []
    wrong_role = role not in _KINDS or approved_scope["role"] != role
    for header, encoded in zip(records, records, strict=True):
        old, new = header[1:].split()[:2]
        name = encoded.decode("utf-8", "surrogateescape")
        if _unsafe(name) or old not in _REGULAR or new not in _REGULAR:
            code = "unsafe_path"
        elif wrong_role:
            code = "role_mismatch"
        elif name not in allowed:
            code = "outside_scope"
        elif approved_scope["path_kinds"].get(name) != _KINDS[role]:
            code = "wrong_kind"
        else:
            continue
        reasons.append({"path": name, "code": code})
    if wrong_role and not reasons:
        reasons.append({"path": "", "code": "role_mismatch"})
    reasons.sort(key=lambda item: item["path"])
    return {"disposition": "rejected_out_of_scope" if reasons else "approved", "reasons": reasons}


def validate_scope(root, snapshot, approved_scope, role):
    """Validate the recorded commit, not the mutable writer branch or checkout."""
    with _attempt(root, snapshot["attempt_id"]) as (_, state):
        _require_active(state, "snapshot", snapshot)
        return _validate(root, snapshot, approved_scope, role)


def _file_state(root, name):
    """Observe actual bytes and mode, including missing paths, without following links."""
    file = root
    for part in name.split("/"):
        file /= part
        if file.is_symlink() or getattr(file, "is_junction", lambda: False)():
            raise CheckError("unsafe_path", "A delegated path cannot traverse a link")
    if not file.exists():
        return None
    if not file.is_file():
        raise CheckError("unsafe_path", "A delegated path must name a regular file")
    with file.open("rb") as stream:
        return [file.stat().st_mode, hashlib.file_digest(stream, "sha256").hexdigest()]


class DirtyParentPaths(CheckError):
    def __init__(self, paths):
        super().__init__("parent_path_dirty", "Reserved paths have parent edits: " + ", ".join(paths))
        self.paths = paths


def _checkout_paths(root, scratch, oid, names, *, target=False):
    """Materialize only the requested tracked files using an independent index."""
    stage = Path(scratch) / "out"
    stage.mkdir()
    index = Path(scratch) / "index"
    _git(root, "read-tree", oid, index=index)
    tracked = _git(root, "--literal-pathspecs", "ls-files", "-z", "--", *names, index=index).stdout
    if tracked:
        _git(root, "checkout-index", "--stdin", "-z", "--prefix=" + stage.as_posix() + "/",
                 index=index, data=tracked, target=target)
    return stage


def provision_worker(root, parent, identity, paths, *, approved_plan_artifacts=()):
    """Fork the claimed base only when reserved paths reproduce the live parent."""
    if any(_unsafe(name) for name in paths):
        raise CheckError("unsafe_path", "Use regular production paths only")
    candidate = Path(parent["path"])
    pins = _plan_manifest(approved_plan_artifacts) if approved_plan_artifacts else {}
    with _attempt(root, identity, create=True, resume=True) as (path, state):
        if not _plan_matches(root, pins) or not _plan_matches(candidate, pins):
            raise CheckError("plan_artifact_changed", "Approved planning bytes changed before delegation")
        if state:
            if state["parent"] != parent or sorted(state["before"]) != sorted(paths) or state["plan"] != pins:
                raise CheckError("invalid_workspace", "Delegated reservation differs from the original")
            return state["workspace"]
        if not _checked_out(candidate, parent["branch_ref"]) or _ref(candidate, "HEAD") != parent["base_oid"]:
            raise CheckError("invalid_workspace", "The parent candidate is no longer at its claimed base")
        base = parent["base_oid"]
        before = {name: _file_state(candidate, name) for name in paths}
        staged = _git(candidate, "--literal-pathspecs", "diff", "--cached", "--name-only",
                      "--no-renames", "-z", base, "--", *paths).stdout.decode().split("\0")[:-1]
        with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
            clean = _checkout_paths(candidate, scratch, base, paths)
            dirty = set(staged) | {name for name in paths if _file_state(clean, name) != before[name]}
            if dirty:
                raise DirtyParentPaths(sorted(dirty))
        writer = path.parent / path.stem
        branch = "knowledge-attempt/" + path.stem
        _checkout_writer(root, branch, writer, base)
        for name, original in before.items():
            if _file_state(candidate, name) != original or _file_state(writer, name) != original:
                raise CheckError("invalid_baseline", "Worker checkout differs from the reserved parent bytes or mode")
        workspace = {"attempt_id": identity, "path": str(writer), "branch_ref": "refs/heads/" + branch,
                     "target_ref": parent["branch_ref"], "base_oid": base}
        _save(path, {"workspace": workspace, "parent": parent, "before": before, "plan": pins})
        return workspace


def _parent_staged(candidate, state, name):
    """The index may carry executable intent that filesystem metadata cannot express."""
    return _git(candidate, "--literal-pathspecs", "diff", "--cached", "--quiet", "--no-renames",
                state["parent"]["base_oid"], "--", name, check=False).returncode != 0


def _install_delta(path, state, frozen, reasons):
    """Prepare every change before touching the candidate. Journal the exact postimage
    so replay after an interrupted installation never overwrites a newer parent edit.
    """
    candidate = Path(state["parent"]["path"])
    base, oid = frozen["base_oid"], frozen["oid"]
    records = _git(candidate, "diff-tree", "--no-commit-id", "--raw", "--no-renames",
                   "-r", "-z", base, oid).stdout.split(b"\0")[:-1]
    entries = iter(records)
    names = []
    # Parent freeze imports staged modes. A worktree-only handback cannot
    # convey chmod on a filesystem where Git ignores executable bits.
    filemode = _git(candidate, "config", "--bool", "core.filemode", check=False).stdout.strip() != b"false"
    for header, encoded in zip(entries, entries, strict=True):
        old, new = header[1:].split()[:2]
        name = encoded.decode()
        if not filemode and old != new and (new == b"100755" or (old == b"100755" and new == b"100644")):
            reasons.append({"path": name, "code": "unrepresentable_mode"})
        names.append(name)
    if not names or reasons:
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        stage = _checkout_paths(candidate, scratch, oid, names)
        after = {name: _file_state(stage, name) for name in names}
        if "installing" in state and state["installing"] != after:
            raise CheckError("invalid_baseline", "Checkout conversion changed during worker recovery")
        changes = []
        for name in names:
            try:
                current = _file_state(candidate, name)
            except CheckError as exc:
                if exc.code != "unsafe_path":
                    raise
                reasons.append({"path": name, "code": "parent_changed"})
                continue
            staged = _parent_staged(candidate, state, name)
            if not staged and "installing" in state and current == after[name]:
                continue
            if staged or current != state["before"][name]:
                reasons.append({"path": name, "code": "parent_changed"})
            else:
                changes.append(name)
        if reasons:
            if "installing" in state:
                raise CheckError("integration_pending", "Resolve conflicting parent edits during worker handback")
            return
        state["installing"] = after
        _save(path, state)
        restored = []
        try:
            for name in changes:
                target = candidate / name
                backup = Path(scratch) / "old" / name
                if state["before"][name] is not None:
                    if _file_state(candidate, name) != state["before"][name]:
                        raise DirtyParentPaths([name])
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, backup)
                if after[name] is not None:
                    target.parent.mkdir(parents=True, exist_ok=True)
                if _parent_staged(candidate, state, name) or _file_state(candidate, name) != state["before"][name]:
                    raise DirtyParentPaths([name])
                if after[name] is None:
                    target.unlink()
                else:
                    os.replace(stage / name, target)
                restored.append((name, backup))
        except (OSError, CheckError) as exc:
            for name, backup in reversed(restored):
                # A newer parent edit is not ours to undo.
                if _file_state(candidate, name) != after[name]:
                    continue
                if backup.exists():
                    os.replace(backup, candidate / name)
                else:
                    (candidate / name).unlink()
            if not isinstance(exc, DirtyParentPaths):
                raise
            reasons.extend({"path": name, "code": "parent_changed"} for name in exc.paths)


def handback_worker(root, workspace, scope, status):
    """A worker can update only its parent candidate, never the authoritative ref."""
    with _attempt(root, workspace["attempt_id"]) as (path, state):
        if state["workspace"] != workspace or state.get("terminal", status) != status:
            raise CheckError("invalid_workspace", "Worker terminal differs from the reservation")
        if "handback" in state:
            return state["handback"]
        if state.get("terminal") is None:
            state["terminal"] = status
            _save(path, state)
    frozen = freeze(root, workspace)["snapshot"]
    with _attempt(root, workspace["attempt_id"]) as (path, state):
        _require_active(state, "snapshot", frozen)
        reasons = _validate(root, frozen, scope, "worker")["reasons"]
        if status != "completed":
            reasons.append({"path": "", "code": status})
        parent = state["parent"]
        candidate = Path(parent["path"])
        if not _checked_out(candidate, parent["branch_ref"]) or _ref(candidate, "HEAD") != parent["base_oid"]:
            reasons.append({"path": "", "code": "parent_changed"})
        if not _plan_matches(root, state["plan"]) or not _plan_matches(candidate, state["plan"]):
            reasons.append({"path": "", "code": "plan_artifact_changed"})
        if not reasons:
            _install_delta(path, state, frozen, reasons)
        disposition = "rejected" if reasons else "integrated"
        result = {"workspace": workspace["path"], "disposition": disposition, "reasons": reasons}
        state.update(handback=result, retired=disposition, terminal=status)
        state.pop("installing", None)
        _save(path, state)
        return result


def interrupt_worker(root, workspace):
    with _attempt(root, workspace["attempt_id"]) as (path, state):
        if state["workspace"] != workspace or "parent" not in state:
            raise CheckError("invalid_workspace", "Not the interrupted nested workspace")
        if not state.get("retired"):
            state["retired"] = "interrupted"
            _save(path, state)


def _pending():
    raise CheckError("integration_pending", "Inspect target ref, index and files before reconciling")


def _settle(root, path, state):
    snapshot = state["snapshot"]
    target, base, oid = snapshot["target_ref"], snapshot["base_oid"], snapshot["oid"]
    if not _checked_out(root, target) or _ref(root, target) != oid:
        _pending()
    if not _plan_matches(root, state["plan"]):
        _pending()
    expected = state["expected_content"]
    if not _clean_paths(root, oid, expected):
        if "integrated" in state or not _target_clean(root, base, state["baseline"]):
            _pending()
        # Restrict index and checkout synchronization to the actual commit
        # delta. Other local edits (including staged files) remain untouched.
        if not _sync_paths(root, oid, state["delta"]):
            _pending()
    if (not _clean_paths(root, oid, expected) or not _plan_matches(root, state["plan"])
            or not _target_clean(root, oid, sorted(set(state["baseline"]) - expected.keys()))
            or not _checked_out(root, target) or _ref(root, target) != oid):
        _pending()
    if "integrated" not in state:
        state["integrated"] = oid
        _save(path, state)


def integrate(root, snapshot, approved_scope, role, expected_old_oid, *, on_event=None):
    """CAS only the checked OID. Recover a lost acknowledgement without repeating the effect."""
    attempt = snapshot["attempt_id"]
    with _attempt(root, attempt) as (path, state):
        _require_active(state, "snapshot", snapshot)
        snapshot = state["snapshot"]
        validation = _validate(root, snapshot, approved_scope, role)
        target, base, oid = snapshot["target_ref"], snapshot["base_oid"], snapshot["oid"]

        def result(disposition):
            return {"disposition": disposition, "oid": oid, "base_oid": base,
                    "target_oid": _ref(root, target), "reasons": validation["reasons"]}

        if validation["reasons"]:
            return result("rejected_out_of_scope")
        if expected_old_oid != base or not state.get("pinned"):
            return result("drift_requires_recheck")
        marker = "refs/knowledge-integrations/" + path.stem
        applied = _ref(root, marker)
        if applied is not None or "integrated" in state:
            if applied != oid or state.get("intent") != snapshot:
                _pending()
            if "integrated" in state and _ref(root, target) != oid:
                return result("drift_requires_recheck")
            _settle(root, path, state)
            return result("already_integrated")
        if _tree(root, oid) == _tree(root, base):
            # Equal trees (design §4.4): settle as an empty delta with no commit and no marker.
            # Re-deriving the equality from immutable objects is the replay verification.
            if "empty" not in state:
                if _ref(root, target) != base:
                    return result("drift_requires_recheck")
                state["empty"] = oid
                _save(path, state)
            return result("empty")
        delta = _git(root, "diff-tree", "--no-commit-id", "--name-only", "--no-renames",
                     "-r", "-z", base, oid).stdout.decode().split("\0")[:-1]
        paths = sorted(set(state["baseline"]) | set(approved_scope["allowed_paths"]) | set(delta))
        if any(_unsafe(name) for name in paths) or set(delta).intersection(state["plan"]):
            return result("drift_requires_recheck")
        state["baseline"] = paths
        state["expected_content"] = _expected_paths(root, path.parent, oid, delta, target=True)
        state["delta"] = delta
        if on_event:
            on_event("before_ref_cas", attempt)
        if (not _checked_out(root, target) or _ref(root, target) != base
                or not _plan_matches(root, state["plan"]) or not _target_clean(root, base, paths)):
            return result("drift_requires_recheck")
        state["intent"] = snapshot
        _save(path, state)
        # A matching target alone is not proof: create the receipt in the same ref transaction.
        cas = _ref_cas(root, target, oid, base, marker)
        if cas.returncode:
            if _ref(root, marker) is not None:
                _pending()
            if _ref(root, target) != base:
                return result("drift_requires_recheck")
            raise CheckError("snapshot_git_failed", cas.stderr.decode("utf-8", "replace"))
        if on_event:
            on_event("after_ref_cas", attempt)
        _settle(root, path, state)
        return result("integrated")


def _tree(root, oid):
    return _text(root, "rev-parse", "--verify", oid + "^{tree}")


def receipt_facts(root, snapshot):
    """Git identity of one integrated snapshot, derived only from immutable objects.

    `tree_after` is the snapshot tree: the target tree after a fast-forward integration and,
    for an empty delta, the unchanged target tree itself.
    """
    base, oid = snapshot["base_oid"], snapshot["oid"]
    paths = _git(root, "diff-tree", "--no-commit-id", "--name-only", "--no-renames",
                 "-r", "-z", base, oid).stdout.decode().split("\0")[:-1]
    return {"target_ref": snapshot["target_ref"], "baseline_oid": base, "snapshot_oid": oid,
            "tree_before": _tree(root, base), "tree_after": _tree(root, oid), "paths": sorted(paths)}


def _revert_tree(root, scratch, current, base, names):
    """`current` with exactly the receipt paths restored to the baseline, built in a private index."""
    index = Path(scratch) / "index"
    _git(root, "read-tree", current, index=index)
    listing = _git(root, "--literal-pathspecs", "ls-tree", "-r", "-z", base, "--", *names).stdout
    present = {}
    for entry in listing.split(b"\0")[:-1]:
        header, name = entry.split(b"\t", 1)
        mode, _, blob = header.split()
        present[name] = mode + b" " + blob
    absent = b"0 " + b"0" * len(current)
    entries = [present.get(name.encode(), absent) + b"\t" + name.encode() + b"\0" for name in names]
    _git(root, "update-index", "-z", "--index-info", data=b"".join(entries), index=index)
    return _git(root, "write-tree", index=index).stdout.decode().strip()


def _revert_git(intent):
    return {key: intent[key] for key in ("revert_oid", "target_ref", "expected_old")}


def _settle_revert(root, path, state):
    """Record the actual reverted effect once; checkout drift is reported, never overwritten."""
    intent = state["intent"]
    target, oid, names = intent["target_ref"], intent["revert_oid"], intent["paths"]
    if "reverted" not in state:
        if _ref(root, intent["marker"]) != oid:
            raise CheckError("revert_pending", "The revert marker does not prove the reserved effect")
        if not _checked_out(root, target) or _ref(root, target) != oid:
            raise CheckError("checkout_drift", "The reverted target moved or is no longer checked out")
        expected = state["expected_content"]
        if not _clean_paths(root, oid, expected):
            if not _target_clean(root, intent["expected_old"], names) or not _sync_paths(root, oid, names):
                raise CheckError("checkout_drift", "Receipt paths changed after the revert CAS: " + ", ".join(names))
        if not _clean_paths(root, oid, expected) or _ref(root, target) != oid:
            raise CheckError("checkout_drift", "Receipt paths differ from the revert postimage: " + ", ".join(names))
        state["reverted"] = oid
        _save(path, state)
    return {"disposition": "reverted", "git": _revert_git(intent)}


def revert(root, receipt, *, operation_id, reserve=None):
    """Revert exactly one integration receipt's delta onto its checked-out target (design §5.3).

    The same reservation as integration and plan publication: under the checkout-wide guard the
    revert commit is built in a private index; a conflict (a receipt path no longer holds the
    snapshot content) or drift refuses with no effect. `reserve(intent)` then links the recovery
    handle in workflow state before the marker plus expected-old CAS, and only the receipt
    paths of the checkout and index are synchronized. A recorded reservation is settled from
    its marker and never runs Git again.
    """
    target, base, oid = receipt["target_ref"], receipt["baseline_oid"], receipt["snapshot_oid"]
    names = receipt["paths"]
    identity = hashlib.sha256(json.dumps([operation_id, receipt["receipt_id"]]).encode()).hexdigest()
    marker = "refs/knowledge-reverts/" + identity
    with _attempt(root, "revert:" + identity, create=True, resume=True) as (path, state):
        if state:
            return _settle_revert(root, path, state)
        if not names or any(_unsafe(name) for name in names):
            raise CheckError("revert_refused", "Only a receipt with a regular Git delta can be reverted")
        if not target.startswith("refs/heads/") or not _checked_out(root, target):
            raise CheckError("revert_drift", "Check out the receipt's target branch before reverting")
        if _ref(root, marker) is not None:
            raise CheckError("revert_pending", "An unrecorded revert marker exists for this operation")
        current = _ref(root, target)
        if _git(root, "--literal-pathspecs", "diff-tree", "--quiet", "--no-renames", "-r",
                oid, current, "--", *names, check=False).returncode:
            raise CheckError("revert_conflict", "Receipt paths changed on the target after integration; "
                             "the revert would conflict, so nothing was changed")
        with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
            tree = _revert_tree(root, scratch, current, base, names)
        changed = _git(root, "diff-tree", "--no-commit-id", "--name-only", "--no-renames",
                       "-r", "-z", current, tree).stdout.decode().split("\0")[:-1]
        if not changed or not set(changed) <= set(names) or _git(
                root, "--literal-pathspecs", "diff-tree", "--quiet", "--no-renames", "-r",
                base, tree, "--", *names, check=False).returncode:
            raise CheckError("revert_refused", "The revert tree differs from the receipt's exact inverse delta")
        if not _target_clean(root, current, names):
            raise CheckError("revert_drift", "Receipt paths have local index or checkout edits")
        revert_oid = _text(root, "commit-tree", tree, "-p", current,
                           "-m", "Revert integration receipt " + receipt["receipt_id"])
        intent = {"operation_id": operation_id, "receipt_id": receipt["receipt_id"], "target_ref": target,
                  "expected_old": current, "revert_oid": revert_oid, "marker": marker, "paths": names}
        state.update(intent=intent,
                     expected_content=_expected_paths(root, path.parent, revert_oid, names, target=True))
        if not _checked_out(root, target) or _ref(root, target) != current or not _target_clean(root, current, names):
            raise CheckError("revert_drift", "The target changed while the revert was prepared")
        _save(path, state)
        if reserve:
            reserve(intent)
        cas = _ref_cas(root, target, revert_oid, current, marker)
        if cas.returncode:
            if _ref(root, marker) is not None:
                raise CheckError("revert_pending", "Inspect the revert marker before reconciling")
            raise CheckError("revert_drift", "The target moved before the revert CAS: "
                             + cas.stderr.decode("utf-8", "replace").strip())
        return _settle_revert(root, path, state)


def _drift(root, oid, expected):
    """Paths whose index entry or checkout bytes differ from the postimage `oid` (`expected` per path)."""
    drift = []
    for name in sorted(expected):
        observed = _file_state(root, name)
        staged = _git(root, "--literal-pathspecs", "diff", "--cached", "--quiet", "--no-renames", oid,
                      "--", name, check=False).returncode
        if staged or observed != expected[name]:
            drift.append({"path": name, "expected_hash": (expected[name] or [None, None])[1],
                          "observed_hash": (observed or [None, None])[1], "index_changed": bool(staged)})
    return drift


def classify_pending(root, effect, intent):
    """Classify one reserved Git effect for host cancel from marker and ref proof, never running Git effects.

    Under the checkout-wide guard: `absent` (no marker, target still at expected-old), `happened`
    (marker at the reserved OID; drifted index/checkout paths are reported, never overwritten),
    otherwise `uncertain` with every known path. `intent` is the plan publication intent, the
    revert intent, or `{"attempt_id"}` of an integration.
    """
    if effect == "plan-publication":
        pins = _plan_manifest(intent["manifest"])
        guard = "plan:" + intent["marker"].rsplit("/", 1)[-1]
        target, old, oid, marker = intent["target_ref"], intent["base_oid"], intent["oid"], intent["marker"]
        known = sorted(pins)
        expected = None
    elif effect == "revert":
        guard = "revert:" + intent["marker"].rsplit("/", 1)[-1]
        target, old, oid, marker = intent["target_ref"], intent["expected_old"], intent["revert_oid"], intent["marker"]
        known = sorted(intent["paths"])
        expected = None
    elif effect == "reconcile-snapshot":
        guard, target = intent["attempt_id"], None
    else:
        raise CheckError("unsupported_live_control", "Pending Git effect has no known target or paths")
    with _attempt(root, guard, create=effect != "reconcile-snapshot", resume=True) as (path, state):
        if effect == "plan-publication":
            expected = {name: [None, digest] for name, digest in pins.items()}
        elif effect == "revert":
            expected = state.get("expected_content")
        else:
            snap = state.get("snapshot") or {}
            target, old, oid = snap.get("target_ref"), snap.get("base_oid"), snap.get("oid")
            marker = "refs/knowledge-integrations/" + path.stem
            known = sorted(state.get("baseline") or ())
            expected = state.get("expected_content")
            if not target or not oid:
                raise CheckError("unsupported_live_control", "Pending integration has no recorded snapshot")
            if state.get("intent") is None and _ref(root, marker) is None:
                # The CAS intent is saved before the ref transaction; without it Git never ran.
                return {"outcome": "absent", "target_ref": target, "marker": marker, "oid": oid,
                        "observed_oid": _ref(root, target), "paths": known, "checkout_drift": []}
        observed, applied = _ref(root, target), _ref(root, marker)
        base = {"target_ref": target, "marker": marker, "oid": oid, "expected_old": old,
                "observed_oid": observed, "marker_oid": applied, "paths": known}
        if applied is None and observed == old:
            return {**base, "outcome": "absent", "checkout_drift": []}
        if applied == oid and expected is not None:
            if effect == "plan-publication":
                drift = [{"path": name, "expected_hash": digest,
                          "observed_hash": (_file_state(root, name) or [None, None])[1], "index_changed": False}
                         for name, digest in pins.items() if (_file_state(root, name) or [None, None])[1] != digest]
            else:
                drift = _drift(root, oid, expected)
            return {**base, "outcome": "happened", "checkout_drift": drift}
        return {**base, "outcome": "uncertain", "checkout_drift": []}


def observe_baseline(root, target_ref, names):
    """Current target OID and per-path checkout hashes; read-only, under the checkout-wide guard."""
    directory = Path(_text(root, "rev-parse", "--absolute-git-dir")) / "knowledge-snapshots"
    directory.mkdir(exist_ok=True)
    with publication_guard(directory / "integration"):
        return {"target_ref": target_ref, "target_oid": _ref(root, target_ref),
                "paths": {name: (_file_state(root, name) or [None, None])[1] for name in sorted(names)}}


def retire(root, workspace, disposition):
    """Close admission durably without deleting interrupted or late writer bytes."""
    with _attempt(root, workspace["attempt_id"]) as (path, state):
        if workspace != state["workspace"] or disposition not in {"integrated", "rejected", "interrupted"}:
            raise CheckError("invalid_retirement", "Supply the recorded workspace and verified disposition")
        if state.get("retired", disposition) != disposition:
            raise CheckError("workspace_retired", "Cannot change a retired workspace disposition")
        if "retired" not in state:
            if (disposition == "integrated") != ("integrated" in state or "empty" in state):
                raise CheckError("invalid_retirement", "Disposition must match the integration record")
            if "integrated" not in state and _ref(root, "refs/knowledge-integrations/" + path.stem):
                _pending()
            state["retired"] = disposition
            _save(path, state)
        return {"attempt_id": workspace["attempt_id"], "retired": True,
                "disposition": disposition, "path": workspace["path"]}
