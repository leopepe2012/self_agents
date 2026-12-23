"""Read-only host observations. A scan is never clearance to interrupt a live host.

The wire field start_utc_ticks is a process-instance token: Linux uses kernel
start ticks within the current boot; Windows and macOS use UTC creation time.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from check_knowledge_targets import CheckError


def _nt_query():
    import ctypes

    query = ctypes.WinDLL("ntdll").NtQuerySystemInformation
    query.argtypes = (ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32))
    query.restype = ctypes.c_int32
    return query


def _windows_rows() -> list[dict]:
    """One native snapshot, including processes this user cannot open."""
    import ctypes

    class Process(ctypes.Structure):  # Leading fields of SYSTEM_PROCESS_INFORMATION (phnt ntexapi.h)
        _fields_ = [("NextEntryOffset", ctypes.c_uint32), ("NumberOfThreads", ctypes.c_uint32),
                    ("WorkingSetPrivateSize", ctypes.c_int64), ("HardFaultCount", ctypes.c_uint32),
                    ("NumberOfThreadsHighWatermark", ctypes.c_uint32), ("CycleTime", ctypes.c_uint64),
                    ("CreateTime", ctypes.c_int64), ("UserTime", ctypes.c_int64), ("KernelTime", ctypes.c_int64),
                    ("ImageNameLength", ctypes.c_uint16), ("ImageNameMaximumLength", ctypes.c_uint16),
                    ("ImageNameBuffer", ctypes.c_void_p), ("BasePriority", ctypes.c_int32),
                    ("UniqueProcessId", ctypes.c_size_t), ("InheritedFromUniqueProcessId", ctypes.c_size_t)]

    query, length, size = _nt_query(), ctypes.c_uint32(), 1 << 20
    for _ in range(8):
        buffer = ctypes.create_string_buffer(size)
        status = query(5, buffer, size, ctypes.byref(length))  # SystemProcessInformation
        if status != -0x3FFFFFFC:  # STATUS_INFO_LENGTH_MISMATCH (0xC0000004)
            break
        # Leave room for processes started before the next attempt.
        size = max(size, length.value) + (1 << 18)
    if status != 0:
        raise OSError(f"Windows process list unavailable: 0x{status & 0xFFFFFFFF:08X}")

    rows, offset = [], 0
    while True:
        if offset + ctypes.sizeof(Process) > min(length.value, size):
            raise ValueError("Truncated Windows process list")
        entry = Process.from_buffer(buffer, offset)
        # Whole microseconds, as CIM reported them: retained host identities must still match.
        # The constant is 1601-01-01 (the FILETIME epoch) in .NET ticks.
        created = str(entry.CreateTime // 10 * 10 + 504911232000000000) if entry.CreateTime else None
        rows.append({"ProcessId": entry.UniqueProcessId,
                     "ParentProcessId": entry.InheritedFromUniqueProcessId, "CreationDate": created})
        if not entry.NextEntryOffset:
            return rows
        offset += entry.NextEntryOffset


def _linux_rows(proc_root=Path("/proc")) -> list[dict]:
    """Skip PIDs that exit mid-enumeration, not unreadable or malformed live rows."""
    rows = []
    for entry in Path(proc_root).iterdir():
        if not entry.name.isascii() or not entry.name.isdecimal():
            continue
        try:
            raw = (entry / "stat").read_bytes()
        except (FileNotFoundError, ProcessLookupError):
            # Only ENOENT/ESRCH is evidence of disappearance. A short read
            # must not turn an unreadable live host into an apparent exit.
            continue
        # comm can contain spaces, newlines and ')' characters. Fields after
        # its last closing parenthesis begin at field 3 (state).
        prefix, separator, suffix = raw.rpartition(b") ")
        pid, opening, _ = prefix.partition(b" (")
        fields = suffix.split()
        # Require a complete line and a field after starttime: a numeric
        # prefix of field 22 would otherwise look like an earlier instance.
        if (not raw.endswith(b"\n") or not opening or not separator
                or pid != entry.name.encode("ascii") or len(fields) < 21
                or not fields[1].isdigit() or not fields[19].isdigit()):
            raise ValueError("Invalid proc stat row")
        start = fields[19].decode("ascii")
        _ticks(start)
        rows.append({"ProcessId": int(pid), "ParentProcessId": int(fields[1]), "CreationDate": start})
    if not rows:
        raise ValueError("No visible proc entries")
    return rows


def _macos_rows() -> list[dict]:
    """BSD ps exposes whole-second start times, not reliable descendant attribution."""
    output = subprocess.run(["/bin/ps", "-axo", "pid=,ppid=,lstart="],
                            env={**os.environ, "LC_ALL": "C", "TZ": "UTC"},
                            check=True, capture_output=True, timeout=15).stdout
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    rows = []
    for line in output.decode("ascii").splitlines():
        pid, parent, _, month, day, clock, year = line.split()
        hour, minute, second = map(int, clock.split(":"))
        born = datetime(int(year), months.index(month) + 1, int(day), hour, minute, second)
        seconds = (born.toordinal() - 1) * 86400 + hour * 3600 + minute * 60 + second
        rows.append({"ProcessId": int(pid), "ParentProcessId": int(parent),
                     "CreationDate": str(seconds * 10_000_000)})
    if not rows:
        raise ValueError("No visible ps entries")
    return rows


def process_rows() -> list[dict]:
    if sys.platform == "win32":
        return _windows_rows()
    if sys.platform.startswith("linux"):
        return _linux_rows()
    if sys.platform == "darwin":
        return _macos_rows()
    raise ValueError("Unsupported process observer")


def _windows_domain():
    """The boot GUID is stable across wall-clock adjustments and visible without elevation."""
    import ctypes
    import winreg

    class BootEnvironment(ctypes.Structure):
        _fields_ = [("identifier", ctypes.c_ubyte * 16), ("firmware_type", ctypes.c_uint32),
                    ("flags", ctypes.c_uint64)]

    boot, length = BootEnvironment(), ctypes.c_uint32()
    status = _nt_query()(90, ctypes.byref(boot), ctypes.sizeof(boot), ctypes.byref(length))  # SystemBootEnvironmentInformation
    if status != 0 or length.value < 16:
        raise OSError("Windows boot identifier unavailable")
    boot_id = uuid.UUID(bytes_le=bytes(boot.identifier))
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                        access=winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
        machine = uuid.UUID(winreg.QueryValueEx(key, "MachineGuid")[0])
    if not boot_id.int or not machine.int:
        raise ValueError("Missing Windows boot or machine identity")
    return {"provider": "windows", "boot_id": str(boot_id),
            "pid_namespace": hashlib.sha256(str(machine).encode("ascii")).hexdigest()}


def observation_domain(proc_root=Path("/proc")):
    """Identify the process table, not the checkout shared by multiple observers."""
    if sys.platform == "win32":
        return _windows_domain()
    if sys.platform.startswith("linux"):
        proc_root = Path(proc_root)
        boot = (proc_root / "sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        namespace = (proc_root / "self/ns/pid").stat().st_ino
        if not boot or not namespace:
            raise ValueError("Missing Linux boot or PID namespace identity")
        return {"provider": "linux", "boot_id": boot, "pid_namespace": str(namespace)}
    if sys.platform == "darwin":
        raw = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.boottime"],
                             capture_output=True, check=True, timeout=15).stdout
        match = re.search(rb"sec\s*=\s*(\d+),\s*usec\s*=\s*(\d+)", raw)
        if not match:
            raise ValueError("Missing macOS boot time")
        return {"provider": "darwin", "boot_id": b".".join(match.groups()).decode("ascii"),
                "pid_namespace": socket.gethostname()}
    raise ValueError("Unsupported observation domain")


def _domain(provider):
    try:
        value = (observation_domain if provider is None else provider)()
    except Exception as exc:
        raise CheckError("process_unknown", "Cannot establish the process observation domain") from exc
    if (not isinstance(value, dict) or set(value) != {"provider", "boot_id", "pid_namespace"}
            or value["provider"] not in ("windows", "linux", "darwin")
            or not all(isinstance(field, str) and field.strip() for field in value.values())):
        raise CheckError("process_unknown", "Incomplete process observation domain")
    return dict(value)


def require_domain(identity, *, domain=None):
    if not isinstance(identity, dict) or identity.get("domain") != _domain(domain):
        raise CheckError("process_unknown", "The host belongs to another or unknown process table")


def _snapshot(rows) -> dict[int, dict]:
    try:
        observed = (process_rows if rows is None else rows)()
    except Exception as exc:
        # The injected host provider can report failure using its own exception type.
        raise CheckError('process_unknown', 'Could not enumerate host processes') from exc
    if not isinstance(observed, list):
        raise CheckError('process_unknown', 'Incomplete process snapshot')
    by_pid = {}
    for row in observed:
        if not isinstance(row, dict):
            raise CheckError('process_unknown', 'Invalid process row')
        pid, parent = row.get('ProcessId'), row.get('ParentProcessId')
        if type(pid) is not int or pid < 0 or pid in by_pid or type(parent) is not int or parent < 0:
            raise CheckError('process_unknown', 'Ambiguous process snapshot')
        by_pid[pid] = row
    return by_pid


def _ticks(value) -> int:
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise CheckError('process_unknown', 'Missing or invalid UTC creation ticks')
    ticks = int(value)
    if ticks > 3155378975999999999:  # DateTime.MaxValue.Ticks
        raise CheckError('process_unknown', 'Creation time outside the .NET DateTime range')
    return ticks


def _host_pid(pid) -> int:
    if type(pid) is not int or pid <= 0:
        raise CheckError('process_unknown', 'Invalid host PID')
    return pid


def validate_identity(identity):
    """Check a retained host instance without requiring the original observation domain to be live."""
    if not isinstance(identity, dict) or set(identity) != {"pid", "start_utc_ticks", "domain"}:
        raise CheckError("process_unknown", "Invalid retained host identity")
    _host_pid(identity["pid"])
    _ticks(identity["start_utc_ticks"])
    _domain(lambda: identity["domain"])


def host_identity(pid, *, rows=None, domain=None) -> dict:
    """Capture the host process, or raise process_unknown rather than guess."""
    pid = _host_pid(pid)
    observed_domain = _domain(domain)
    row = _snapshot(rows).get(pid)
    if row is None:
        raise CheckError('process_unknown', 'Host PID missing from snapshot')
    return {'pid': pid, 'start_utc_ticks': str(_ticks(row.get('CreationDate'))), 'domain': observed_domain}


def _observe(identity, rows, domain):
    # Absence is evidence of exit only inside the original process table.
    require_domain(identity, domain=domain)
    pid = _host_pid(identity.get('pid'))
    start = _ticks(identity.get('start_utc_ticks'))
    snapshot = _snapshot(rows)
    current = _ticks(snapshot[pid].get('CreationDate')) if pid in snapshot else None
    if current is not None and current < start:
        raise CheckError('process_unknown', 'Observed host PID predates the recorded instance')
    return snapshot, pid, start, current


def liveness(identity, *, rows=None, domain=None) -> dict:
    """Only an exact PID and start time identify the original running host."""
    try:
        _, _, start, current = _observe(identity, rows, domain)
    except CheckError:
        return {'status': 'unknown', 'pid_reused': False}
    if current == start:
        return {'status': 'alive', 'pid_reused': False}
    return {'status': 'exited', 'pid_reused': current is not None}


def scan_descendants(identity, *, rows=None, domain=None) -> dict:
    """Report visible ancestry only. Callers must separately require exited liveness."""
    if sys.platform == "darwin":
        return {'status': 'unknown', 'matches': []}
    try:
        snapshot, pid, start, current = _observe(identity, rows, domain)
        if identity["domain"]["provider"] == "darwin":
            return {'status': 'unknown', 'matches': []}
        children = defaultdict(list)
        for row in snapshot.values():
            children[row['ParentProcessId']].append(row)

        pending = [(pid, start)]
        matches = []
        while pending:
            parent, born = pending.pop()
            for row in children.get(parent, ()):
                child = row['ProcessId']
                if child == pid:
                    raise CheckError('process_unknown', 'Cyclic host ancestry')
                created = _ticks(row.get('CreationDate'))
                if created < born:
                    continue
                # Reuse bounds direct children only: an older child can keep spawning.
                if parent == pid and current is not None and current > start and created >= current:
                    continue
                matches.append(row)
                pending.append((child, created))
    except CheckError:
        return {'status': 'unknown', 'matches': []}
    matches.sort(key=lambda row: (int(row['CreationDate']), row['ProcessId']))
    return {'status': 'matched' if matches else 'not_detected', 'matches': matches}


if __name__ == "__main__":
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--host-identity", type=int, required=True)
    try:
        print(json.dumps(host_identity(parser.parse_args().host_identity)))
    except CheckError as exc:
        parser.error(str(exc))
