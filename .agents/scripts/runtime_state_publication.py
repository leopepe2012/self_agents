"""Shared cooperating runtime-state CAS lock and replacement.

No transition authority; callers validate the proposal before commit. A retained
lock after crash is a blocker, never stolen automatically.
"""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def check_expected(target: Path, expected: str):
    if target.is_symlink() or digest(target.read_bytes()) != expected:
        raise OSError("Stale or unsafe runtime state; reload before publication")


@contextmanager
def state_lock(target: Path, expected: str):
    lock = target.with_name(target.stem + "-core-update.lock")
    with lock.open("xb"):
        pass
    try:
        check_expected(target, expected)
        yield
    finally:
        lock.unlink()


def replace_locked(staged: Path, target: Path, expected: str):
    check_expected(target, expected)
    os.replace(staged, target)
