"""Sessionless host identity and liveness observation."""
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_knowledge_targets import CheckError


@unittest.skipUnless(sys.platform == "win32", "native Windows process list")
class WindowsProcessRowsTests(unittest.TestCase):
    def test_rows_keep_the_cim_contract_for_the_current_process(self):
        import os
        import subprocess
        import knowledge_process as process

        rows = process._windows_rows()

        for row in rows:
            self.assertEqual(set(row), {"ProcessId", "ParentProcessId", "CreationDate"})
            self.assertIs(type(row["ProcessId"]), int)
            self.assertIs(type(row["ParentProcessId"]), int)
            self.assertTrue(row["CreationDate"] is None or
                            (type(row["CreationDate"]) is str and row["CreationDate"].isdecimal()), row)
        current = [row for row in rows if row["ProcessId"] == os.getpid()]
        self.assertEqual(len(current), 1)
        self.assertEqual(current[0]["ParentProcessId"], os.getppid())
        # Host identities retained from the earlier CIM observer must still match.
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        cim = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command",
             f"(Get-CimInstance Win32_Process -Filter 'ProcessId={os.getpid()}')"
             ".CreationDate.ToUniversalTime().Ticks.ToString([cultureinfo]::InvariantCulture)"],
            check=True, capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertEqual(current[0]["CreationDate"], cim)

    def test_failed_native_query_is_process_unknown_not_a_partial_list(self):
        import os
        from unittest.mock import patch
        import knowledge_process as process
        query = process._nt_query()

        def filled_then_denied(*args):
            query(*args)
            return -0x3FFFFFDE  # STATUS_ACCESS_DENIED with a buffer that already holds rows

        with patch.object(process, "_nt_query", return_value=filled_then_denied):
            with self.assertRaises(CheckError) as refused:
                process.host_identity(os.getpid())
        self.assertEqual(refused.exception.code, "process_unknown")

    def test_too_small_buffer_is_grown_and_queried_again(self):
        import os
        from unittest.mock import patch
        import knowledge_process as process
        query, sizes = process._nt_query(), []

        def too_small_once(information, buffer, size, length):
            sizes.append(size)
            if len(sizes) == 1:
                return -0x3FFFFFFC  # STATUS_INFO_LENGTH_MISMATCH
            return query(information, buffer, size, length)

        with patch.object(process, "_nt_query", return_value=too_small_once):
            rows = process._windows_rows()
        self.assertEqual(len(sizes), 2)
        self.assertGreater(sizes[1], sizes[0])
        self.assertIn(os.getpid(), {row["ProcessId"] for row in rows})


class SessionlessProcessObservationTests(unittest.TestCase):
    def require_process_module(self):
        import importlib
        import importlib.util
        spec = importlib.util.find_spec("knowledge_process")
        self.assertIsNotNone(
            spec,
            "planned_missing_contract: approved knowledge_process Windows OMP identity/descendant diagnostic module is missing",
        )
        module = importlib.import_module("knowledge_process")
        names = [name for name in dir(module) if not name.startswith("_")]
        self.assertFalse(any(any(word in name.lower() for word in
                                 ("kill", "terminate", "taskkill", "stop_process")) for name in names),
                         "process diagnostics must never control or kill processes")
        return module

    @staticmethod
    def row(pid, ppid, ticks):
        return {"ProcessId": int(pid), "ParentProcessId": int(ppid), "CreationDate": str(ticks)}

    def test_p1_v005_second_instance_host_identity_and_liveness_are_typed(self):
        process = self.require_process_module()
        alive_rows = [self.row(4242, 1, 1000)]
        identity = process.host_identity(4242, rows=lambda: alive_rows)
        self.assertEqual(identity, {"pid": 4242, "start_utc_ticks": "1000",
                                    "domain": process.observation_domain()})
        self.assertEqual(process.liveness(identity, rows=lambda: alive_rows),
                         {"status": "alive", "pid_reused": False})
        self.assertEqual(process.liveness(identity, rows=lambda: [self.row(9, 1, 500)]),
                         {"status": "exited", "pid_reused": False})
        self.assertEqual(process.liveness(identity, rows=lambda: [self.row(4242, 1, 5000)]),
                         {"status": "exited", "pid_reused": True})
        self.assertEqual(
            process.liveness(identity, rows=lambda: [self.row(4242, 1, 1000), self.row(4242, 7, 1000)]),
            {"status": "unknown", "pid_reused": False},
        )

        def unavailable():
            raise OSError("CIM unavailable")

        with self.assertRaises(CheckError) as missing:
            process.host_identity(4242, rows=lambda: [self.row(8, 1, 1)])
        self.assertEqual(missing.exception.code, "process_unknown")
        with self.assertRaises(CheckError) as failed:
            process.host_identity(4242, rows=unavailable)
        self.assertEqual(failed.exception.code, "process_unknown")
        self.assertEqual(process.liveness(identity, rows=unavailable),
                         {"status": "unknown", "pid_reused": False})

        # An identity recorded in another observation domain is never judged exited.
        windows = {"provider": "windows", "boot_id": "win-boot", "pid_namespace": "win-ns"}
        linux_a = {"provider": "linux", "boot_id": "boot-a", "pid_namespace": "41"}
        linux_b = {"provider": "linux", "boot_id": "boot-b", "pid_namespace": "41"}
        namespace_b = {"provider": "linux", "boot_id": "boot-a", "pid_namespace": "42"}
        for recorded, observed in ((windows, linux_a), (linux_a, linux_b), (linux_a, namespace_b)):
            with self.subTest(recorded=recorded, observed=observed):
                self.assertEqual(
                    process.liveness({**identity, "domain": recorded}, rows=lambda: [],
                                     domain=lambda: observed),
                    {"status": "unknown", "pid_reused": False})
        self.assertEqual(
            process.liveness({**identity, "domain": linux_a}, rows=lambda: [], domain=lambda: linux_a),
            {"status": "exited", "pid_reused": False})

    def test_linux_proc_provider_identity_and_liveness(self):
        import tempfile
        module = self.require_process_module()
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            def write(pid, ppid, start, comm="process"):
                entry = proc / str(pid)
                entry.mkdir(exist_ok=True)
                (entry / "stat").write_text(
                    f"{pid} ({comm}) S {ppid} " + "0 " * 17 + f"{start} 0 0\n",
                    encoding="utf-8")
            write(100, 1, 1000, "host (with parens)")
            write(200, 100, 1100)
            from unittest.mock import patch
            (proc / "sys/kernel/random").mkdir(parents=True)
            (proc / "sys/kernel/random/boot_id").write_text("linux-boot-a\n", encoding="ascii")
            (proc / "self/ns").mkdir(parents=True)
            (proc / "self/ns/pid").write_bytes(b"pidns")
            with patch.object(module.sys, "platform", "linux"):
                linux_domain = module.observation_domain(proc)
            self.assertEqual(linux_domain["provider"], "linux")
            domain = lambda: linux_domain
            rows = lambda: module._linux_rows(proc)
            identity = module.host_identity(100, rows=rows, domain=domain)
            self.assertEqual(identity, {"pid": 100, "start_utc_ticks": "1000", "domain": linux_domain})
            self.assertEqual(module.liveness(identity, rows=rows, domain=domain),
                             {"status": "alive", "pid_reused": False})
            self.assertEqual(module.liveness({"pid": 999, "start_utc_ticks": "1",
                                              "domain": linux_domain}, rows=rows, domain=domain),
                             {"status": "exited", "pid_reused": False})
            # A later start at the same PID is reuse, never the original host.
            write(100, 1, 5000)
            self.assertEqual(module.liveness(identity, rows=rows, domain=domain),
                             {"status": "exited", "pid_reused": True})
            # Unreadable/malformed proc entry fails closed.
            (proc / "100" / "stat").write_text("not a stat line\n", encoding="utf-8")
            with self.assertRaises(CheckError) as missing:
                module.host_identity(100, rows=rows, domain=domain)
            self.assertEqual(missing.exception.code, "process_unknown")
            self.assertEqual(module.liveness(identity, rows=rows, domain=domain),
                             {"status": "unknown", "pid_reused": False})

    def test_linux_rows_skips_vanished_unrelated_stat_enoent_and_esrch(self):
        import tempfile
        from unittest.mock import patch
        module = self.require_process_module()
        domain = {"provider": "linux", "boot_id": "race-boot", "pid_namespace": "7"}
        for error in (FileNotFoundError("pid vanished before stat read"),
                      ProcessLookupError("pid disappeared before stat read")):
            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as tmp:
                proc = Path(tmp)
                for pid, ppid, start, comm in ((100, 1, 1000, "host"), (200, 100, 1100, "child"),
                                               (999, 1, 1200, "vanished")):
                    entry = proc / str(pid)
                    entry.mkdir()
                    (entry / "stat").write_text(
                        f"{pid} ({comm}) S {ppid} " + "0 " * 17 + f"{start} 0 0\n", encoding="utf-8")
                target = proc / "999" / "stat"
                original = Path.read_bytes
                def read_bytes(path, *args, **kwargs):
                    if path == target:
                        raise error
                    return original(path, *args, **kwargs)
                rows = lambda: module._linux_rows(proc)
                with patch.object(Path, "read_bytes", read_bytes):
                    observed = rows()
                    self.assertEqual(sorted(row["ProcessId"] for row in observed), [100, 200])
                    identity = module.host_identity(100, rows=rows, domain=lambda: domain)
                    self.assertEqual(identity["pid"], 100)
                    self.assertEqual(module.liveness(identity, rows=rows, domain=lambda: domain),
                                     {"status": "alive", "pid_reused": False})

    def test_linux_rows_host_stat_empty_truncated_or_malformed_is_unknown(self):
        import tempfile
        from unittest.mock import patch
        module = self.require_process_module()
        domain = {"provider": "linux", "boot_id": "race-boot", "pid_namespace": "7"}
        identity = {"pid": 100, "start_utc_ticks": "1000", "domain": domain}
        for label, content in (("empty", b""),
                               ("truncated-comm", b"100 (host"),
                               ("truncated-fields", b"100 (host) S 1 0 0\n"),
                               ("malformed", b"not a proc stat row\n")):
            with self.subTest(content=label), tempfile.TemporaryDirectory() as tmp:
                proc = Path(tmp)
                entry = proc / "100"
                entry.mkdir()
                (entry / "stat").write_bytes(content)
                rows = lambda: module._linux_rows(proc)
                with patch.object(module.sys, "platform", "linux"):
                    with self.assertRaises(CheckError) as missing:
                        module.host_identity(100, rows=rows, domain=lambda: domain)
                    self.assertEqual(missing.exception.code, "process_unknown")
                    self.assertEqual(module.liveness(identity, rows=rows, domain=lambda: domain),
                                     {"status": "unknown", "pid_reused": False})

    def test_linux_rows_permission_error_is_unknown(self):
        import tempfile
        from unittest.mock import patch
        module = self.require_process_module()
        domain = {"provider": "linux", "boot_id": "race-boot", "pid_namespace": "7"}
        identity = {"pid": 100, "start_utc_ticks": "1000", "domain": domain}
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            entry = proc / "100"
            entry.mkdir()
            (entry / "stat").write_text("100 (host) S 1 " + "0 " * 17 + "1000 0 0\n", encoding="utf-8")
            target = entry / "stat"
            original = Path.read_bytes
            def read_bytes(path, *args, **kwargs):
                if path == target:
                    raise PermissionError("proc stat access denied")
                return original(path, *args, **kwargs)
            rows = lambda: module._linux_rows(proc)
            with patch.object(Path, "read_bytes", read_bytes):
                with self.assertRaises(CheckError) as missing:
                    module.host_identity(100, rows=rows, domain=lambda: domain)
                self.assertEqual(missing.exception.code, "process_unknown")
                self.assertEqual(module.liveness(identity, rows=rows, domain=lambda: domain),
                                 {"status": "unknown", "pid_reused": False})

    def test_linux_rows_requires_complete_line_and_field_after_starttime(self):
        import tempfile
        module = self.require_process_module()
        domain = {"provider": "linux", "boot_id": "complete-row-boot", "pid_namespace": "7"}
        identity = {"pid": 100, "start_utc_ticks": "1000", "domain": domain}
        def stat_row(*, field_after_start, newline):
            body = "100 (host) S 1 " + "0 " * 17 + "1000"
            if field_after_start:
                body += " 0"
            if newline:
                body += "\n"
            return body.encode("ascii")
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            entry = proc / "100"
            entry.mkdir()
            for label, row in (
                    ("starttime-only-newline", stat_row(field_after_start=False, newline=True)),
                    ("field23-without-newline", stat_row(field_after_start=True, newline=False))):
                with self.subTest(row=label):
                    (entry / "stat").write_bytes(row)
                    rows = lambda: module._linux_rows(proc)
                    with self.assertRaises(CheckError) as missing:
                        module.host_identity(100, rows=rows, domain=lambda: domain)
                    self.assertEqual(missing.exception.code, "process_unknown")
                    self.assertEqual(module.liveness(identity, rows=rows, domain=lambda: domain),
                                     {"status": "unknown", "pid_reused": False})
            (entry / "stat").write_bytes(stat_row(field_after_start=True, newline=True))
            rows = lambda: module._linux_rows(proc)
            self.assertEqual(module.host_identity(100, rows=rows, domain=lambda: domain), identity)
            self.assertEqual(module.liveness(identity, rows=rows, domain=lambda: domain),
                             {"status": "alive", "pid_reused": False})

    def test_linux_host_parent_distinguishes_unknown_exit_and_ppid_change(self):
        import importlib
        import stat
        from contextlib import ExitStack, contextmanager
        from types import SimpleNamespace
        from unittest.mock import patch
        module = importlib.import_module("knowledge_operations")
        identity = {"pid": 4242, "start_utc_ticks": "1000",
                    "domain": {"provider": "linux", "boot_id": "boot", "pid_namespace": "1"}}
        @contextmanager
        def run(ppid, liveness):
            with ExitStack() as stack:
                stack.enter_context(patch.object(module.os, "name", "posix"))
                stack.enter_context(patch.object(module.os, "fstat",
                                                 return_value=SimpleNamespace(st_mode=stat.S_IFIFO)))
                if isinstance(ppid, int):
                    getppid = stack.enter_context(patch.object(module.os, "getppid", return_value=ppid))
                else:
                    getppid = stack.enter_context(patch.object(module.os, "getppid", side_effect=ppid))
                host_identity = stack.enter_context(patch.object(module.process, "host_identity",
                                                                 return_value=identity))
                live = stack.enter_context(patch.object(module.process, "liveness",
                    return_value=liveness))
                with module._host_parent() as (observed, require_parent):
                    yield observed, require_parent, getppid, host_identity, live
        with self.subTest(case="unknown"):
            with self.assertRaises(module.OperationError) as refused:
                with run(4242, {"status": "unknown", "pid_reused": False}):
                    pass
            self.assertEqual(refused.exception.code, "process_unknown")
        with self.subTest(case="exited"):
            with self.assertRaises(module.OperationError) as refused:
                with run(4242, {"status": "exited", "pid_reused": False}):
                    pass
            self.assertEqual(refused.exception.code, "not_authorized")
        with self.subTest(case="ppid changed before liveness"):
            with self.assertRaises(module.OperationError) as refused:
                with run([4242, 4243], {"status": "alive", "pid_reused": False}) as state:
                    pass
            self.assertEqual(refused.exception.code, "not_authorized")
        with self.subTest(case="ppid changed during liveness"):
            with self.assertRaises(module.OperationError) as refused:
                with run([4242, 4242, 4243], {"status": "alive", "pid_reused": False}) as state:
                    pass
            self.assertEqual(refused.exception.code, "not_authorized")
        with self.subTest(case="alive"):
            with run(4242, {"status": "alive", "pid_reused": False}) as state:
                observed, require_parent, getppid, host_identity, live = state
                self.assertEqual(observed, identity)
                self.assertIsNone(require_parent())
                host_identity.assert_called_once_with(4242)
                self.assertGreaterEqual(live.call_count, 2)
                self.assertGreaterEqual(getppid.call_count, 4)

    def test_macos_ps_provider_identity_and_liveness(self):
        from datetime import datetime, timezone
        from types import SimpleNamespace
        from unittest.mock import patch
        module = self.require_process_module()
        stamp = "Mon Dec 14 18:23:49 2026"
        ticks = (int(datetime(2026, 12, 14, 18, 23, 49, tzinfo=timezone.utc).timestamp()) * 10_000_000
                 + 621355968000000000)
        domain_value = {"provider": "darwin", "boot_id": "mac-boot", "pid_namespace": "mac-host"}
        domain = lambda: domain_value
        def ps(stdout):
            return patch.object(module.subprocess, "run",
                                return_value=SimpleNamespace(stdout=stdout, returncode=0))
        with patch.object(module.sys, "platform", "darwin"), ps(f" 123 1 {stamp}\n".encode()):
            identity = module.host_identity(123, domain=domain)
            self.assertEqual(identity, {"pid": 123, "start_utc_ticks": str(ticks), "domain": domain_value})
            self.assertEqual(module.liveness(identity, domain=domain),
                             {"status": "alive", "pid_reused": False})
        with patch.object(module.sys, "platform", "darwin"), ps(f" 123 1 Mon Dec 14 18:23:50 2026\n".encode()):
            self.assertEqual(module.liveness(identity, domain=domain),
                             {"status": "exited", "pid_reused": True})
        with patch.object(module.sys, "platform", "darwin"), ps(b""):
            with self.assertRaises(CheckError) as missing:
                module.host_identity(123, domain=domain)
            self.assertEqual(missing.exception.code, "process_unknown")
            self.assertEqual(module.liveness(identity, domain=domain),
                             {"status": "unknown", "pid_reused": False})

    def test_process_rows_dispatches_linux_seam(self):
        from unittest.mock import patch
        module = self.require_process_module()
        rows = [self.row(100, 1, 1000)]
        domain_value = {"provider": "linux", "boot_id": "boot", "pid_namespace": "1"}
        with patch.object(module.sys, "platform", "linux"), \
                patch.object(module, "_linux_rows", return_value=rows) as provider:
            self.assertEqual(module.host_identity(100, domain=lambda: domain_value),
                             {"pid": 100, "start_utc_ticks": "1000", "domain": domain_value})
            provider.assert_called_once()


if __name__ == "__main__":
    unittest.main()
