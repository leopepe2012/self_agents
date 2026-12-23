"""Shared cooperating runtime-state CAS lock and replacement.

Staged v6 publishers also hold a persistent OS advisory guard. A crash releases
the OS lock, but retains the exclusive publication record. Only explicit recovery
holding the same guard may clear that record; no timeout/PID-based stealing.
Legacy callers retain the original exclusive-file protocol.
"""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from functools import wraps
import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from check_knowledge_targets import CheckError, evidence_membership_pass

LOCK_CONTRACT="knowledge-core-publication-lock/v1"
MAX_PUBLICATION_RETRIES=2


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class StateConflictError(OSError):
    """Verified state CAS conflict, not an immutable evidence failure."""
    def __init__(self, message, *, expected=None, observed=None, path=None):
        super().__init__(message)
        self.expected_state_sha256=expected
        self.observed_state_sha256=observed
        self.path=path


class StateReadConflictError(StateConflictError, CheckError):
    """Read-side CAS refusal remains compatible with legacy CheckError callers."""
    def __init__(self, message, *, expected, observed, path):
        StateConflictError.__init__(self,message,expected=expected,observed=observed,path=path)
        self.code="state_precondition_mismatch"
        self.exit_code=2


# Process-local observation only. A lost process cannot supply this proof;
# durable state and the original operation evidence remain authoritative.
_commit_attempt=ContextVar("runtime_commit_attempt",default=None)


def observe_state_commit(fn):
    """Attach exact confirmed replacement to a later failure, never replay."""
    @wraps(fn)
    def observed(root, *args, **kwargs):
        # Preserve both ref= and state_ref= keyword entrypoints.
        ref=args[0] if args else kwargs.get("ref",kwargs.get("state_ref"))
        target=root/ref
        parent=_commit_attempt.get()
        if parent is not None and parent["target"]==target:
            return fn(root,*args,**kwargs)
        attempt={"target":target,"sha256":None}
        token=_commit_attempt.set(attempt)
        try:
            # One publisher run observes Git membership once; nested publishers
            # reuse the same pass, and the next run queries again.
            with evidence_membership_pass():
                return fn(root,*args,**kwargs)
        except (CheckError,OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
            if attempt["sha256"] is not None:
                exc.committed_state_sha256=attempt["sha256"]
                exc.publication_precommit=False
            raise
        finally:
            _commit_attempt.reset(token)
    return observed


def read_expected_state(root, ref, expected):
    """Read state CAS bytes using the existing safe workspace file reader.

    Only a canonical, identifiable runtime state can produce a CAS conflict.
    Missing, unsafe or malformed evidence keeps its fail-closed refusal.
    Do not use this reader for immutable pointers.
    """
    from check_knowledge_targets import evidence_bytes, strict_json, CheckError, valid_workflow_id
    raw=evidence_bytes(root,ref)
    observed=digest(raw)
    if observed!=expected:
        state=strict_json(raw,ref,"evidence_unusable")
        workflow=state.get("workflow_id") if isinstance(state,dict) else None
        if not isinstance(workflow,str):
            raise CheckError("evidence_unusable","Expected identifiable runtime state",ref)
        valid_workflow_id(workflow)
        if ref!=f".agents/orchestration/runtime/{workflow}.json":
            raise CheckError("evidence_unusable","Expected canonical runtime state",ref)
        raise StateReadConflictError("Stale runtime state; reload before publication",
                                     expected=expected,observed=observed,path=ref)
    return raw


def failure_operation_outcome(code, *, publication_requested=False,
                              publication_attempted=False, stale_precheck=False,
                              request_action=None, audit_ref=None,
                              read_only_validation=False, committed_sha=None,
                              cleanup_failed=False, retry_stop=None):
    """Conservative CLI failure metadata, not recovery or dispatch authority.

    Facts describe this invocation only. A pre-publication refusal does not
    establish that an earlier invocation never committed or executed.
    """
    result = {
        "code": code,
        "consequence": "required",
        "recovery_disposition": "manual_resolution",
        "failure_boundary": "operation",
        "action": "inspect_operation_evidence",
        "execution_outcome": "unknown",
        "publication_outcome": "unknown",
        "cleanup_outcome": "unknown",
        "retry_safe": False,
        "workflow_restart_required": None,
    }
    if committed_sha is not None:
        result.update(failure_boundary="post_commit",
                      action="reconcile_committed_publication",
                      publication_outcome="committed",
                      cleanup_outcome="failed" if cleanup_failed else "unknown",
                      committed_state_sha256=committed_sha)
    elif publication_attempted:
        # Digest observation alone cannot attribute a write or distinguish
        # refusal, a committed mutation, and post-CAS cleanup failure.
        result.update(failure_boundary="publication_or_cleanup",
                      action="reconcile_publication")
    elif stale_precheck or request_action:
        result.update(publication_outcome=("not_committed" if publication_requested
                                           else "not_required"),
                      cleanup_outcome="not_required")
        if stale_precheck:
            result.update(failure_boundary="precondition", action="reload_and_reconcile")
        else:
            result.update(failure_boundary="request_validation",
                          recovery_disposition="targeted_correction",
                          action=request_action)
    elif read_only_validation and not publication_requested:
        result.update(failure_boundary="validation", publication_outcome="not_required",
                      cleanup_outcome="not_required")
        from knowledge_diagnostics import plan_correction_action
        action = plan_correction_action(code)
        if action:
            result.update(action=action,recovery_disposition="targeted_correction")
    if code=="state_precondition_mismatch":
        result["conflict_kind"]="state_cas"
    elif code=="evidence_unusable":
        result["conflict_kind"]="evidence_unusable"
        if not publication_attempted:
            result["action"]="inspect_immutable_evidence"
    if retry_stop is not None and committed_sha is None:
        # The limit is a ceiling, not a grant of fresh retry credit.
        result.update(action="hold_and_reconcile",publication_retry_stop=retry_stop,
                      retry_budget_verified=False,automatic_retry_limit=MAX_PUBLICATION_RETRIES)
    if audit_ref is not None:
        result["audit_ref"] = audit_ref
    return result


def check_expected(target: Path, expected: str):
    if target.is_symlink():
        raise OSError("Stale or unsafe runtime state; reload before publication")
    observed=digest(target.read_bytes())
    if observed != expected:
        raise StateConflictError("Stale runtime state; reload before publication",
                                 expected=expected,observed=observed)


def lock_path(target):
    return target.with_name(target.stem+"-core-update.lock")


def guard_path(target):
    return target.with_name(target.stem+"-core-update.guard")


def sync_dir(path):
    if os.name!="nt":
        fd=os.open(path,os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextmanager
def publication_guard(target,*,create=True):
    """The stable guard file is never removed by publishers or recovery."""
    guard=guard_path(target)
    if guard.is_symlink():
        raise OSError("Unsafe publication guard")
    # exists() first: a peer may create the guard between the two checks.
    if (guard.exists() or not create) and not guard.is_file():
        raise OSError("Publication guard is missing or unsafe")
    extra=(os.O_CREAT if create else 0)|getattr(os,"O_NOFOLLOW",0)
    with open(guard,"r+b",opener=lambda path,flags:os.open(path,flags|extra,0o666)) as handle:
        try:
            if os.name=="nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise FileExistsError("Cooperating publication guard is held") from exc
        try:
            if guard.is_symlink() or os.fstat(handle.fileno()).st_ino!=guard.stat().st_ino:
                raise OSError("Publication guard identity changed")
            handle.seek(0)
            raw=handle.read()
            if create and not raw:
                # Only the lock holder completes a new or crash-emptied guard.
                raw=uuid.uuid4().hex.encode("ascii")
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
                sync_dir(guard.parent)
            token=raw.decode("ascii")
            if not re.fullmatch(r"[0-9a-f]{32}",token):
                raise OSError("Publication guard identity is malformed")
            yield token
        finally:
            if os.name=="nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:
                fcntl.flock(handle.fileno(),fcntl.LOCK_UN)


@contextmanager
def state_lock(target: Path, expected: str, *, operation=None, boundary=None):
    lock=lock_path(target)
    with (publication_guard(target) if operation else nullcontext(None)) as guard:
        raw=(json.dumps({"contract":LOCK_CONTRACT,"state_name":target.name,
                        "expected_state_sha256":expected,"operation":operation,
                        "boundary":boundary,"guard_token":guard,"token":uuid.uuid4().hex},
                        sort_keys=True,separators=(",",":"))+"\n").encode("utf-8") if operation else b""
        with lock.open("xb") as handle:
            if raw:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
        if raw:
            sync_dir(lock.parent)
        try:
            check_expected(target,expected)
            yield guard
        finally:
            try:
                if lock.is_symlink() or lock.read_bytes()!=raw:
                    raise OSError("Publication lock identity changed; retained for recovery")
                lock.unlink()
                if raw:
                    sync_dir(lock.parent)
            except OSError as exc:
                exc.publication_cleanup_failed=True
                raise


def replace_locked(staged: Path, target: Path, expected: str):
    """Authoritative state commit boundary for cooperating publishers.

    A successful replacement commits state bytes, not external execution,
    evidence storage, subsequent directory sync, or lock/lease cleanup.
    An exception after this boundary must be reconciled before replay.
    """
    check_expected(target,expected)
    attempt=_commit_attempt.get()
    tracked=attempt is not None and attempt["target"]==target
    candidate_sha=digest(staged.read_bytes()) if tracked else None
    os.replace(staged,target)
    if tracked:
        attempt["sha256"]=candidate_sha
