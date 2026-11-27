"""Shared cooperating runtime-state CAS lock and replacement.

Staged v6 publishers also hold a persistent OS advisory guard. A crash releases
the OS lock, but retains the exclusive publication record. Only explicit recovery
holding the same guard may clear that record; no timeout/PID-based stealing.
Legacy callers retain the original exclusive-file protocol.
"""
from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
import re
import uuid
from pathlib import Path

LOCK_CONTRACT="knowledge-core-publication-lock/v1"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class StateConflictError(OSError):
    """Verified CAS digest conflict; existing OSError handlers remain compatible."""


def check_expected(target: Path, expected: str):
    if target.is_symlink():
        raise OSError("Stale or unsafe runtime state; reload before publication")
    if digest(target.read_bytes()) != expected:
        raise StateConflictError("Stale or unsafe runtime state; reload before publication")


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
    if create and not guard.exists():
        try:
            with guard.open("xb") as handle:
                handle.write(uuid.uuid4().hex.encode("ascii"))
                handle.flush()
                os.fsync(handle.fileno())
            sync_dir(guard.parent)
        except FileExistsError:
            pass
    if not guard.is_file() or guard.is_symlink():
        raise OSError("Publication guard is missing or unsafe")
    with guard.open("r+b") as handle:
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
            handle.seek(0)
            token=handle.read().decode("ascii")
            if not re.fullmatch(r"[0-9a-f]{32}",token):
                raise OSError("Publication guard identity is malformed")
            if guard.is_symlink() or os.fstat(handle.fileno()).st_ino!=guard.stat().st_ino:
                raise OSError("Publication guard identity changed")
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
            if lock.is_symlink() or lock.read_bytes()!=raw:
                raise OSError("Publication lock identity changed; retained for recovery")
            lock.unlink()
            if raw:
                sync_dir(lock.parent)


def replace_locked(staged: Path, target: Path, expected: str):
    check_expected(target,expected)
    os.replace(staged,target)
