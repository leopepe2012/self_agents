"""Sessionless Windows host observation and interruption diagnostics."""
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

    def host_identity(self):
        from test_runtime_state_publication import host_request
        import knowledge_process as process
        import os
        return process.host_identity(os.getppid())

    def live_host(self, root):
        from test_runtime_state_publication import OperationsHost
        identity = self.host_identity()
        return OperationsHost(root, host_pid=identity["pid"], rows=[{
            "ProcessId": identity["pid"], "ParentProcessId": 1,
            "CreationDate": identity["start_utc_ticks"]}])

    def submit(self, root, workflow, revision, operation_id, action, payload):
        from test_runtime_state_publication import submit_request
        return submit_request(root, workflow, revision, operation_id, action, payload)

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

    def test_p1_v006_windows_descendant_scan_orders_matches_and_uses_one_snapshot(self):
        process = self.require_process_module()
        identity = {"pid": 100, "start_utc_ticks": "1000",
                    "domain": process.observation_domain()}
        unrelated = self.row(999, 888, 1700)
        child_late = self.row(201, 100, 1500)
        child_early = self.row(202, 100, 1100)
        grandchild = self.row(301, 201, 1600)
        rows = [self.row(100, 1, 1000), child_late, child_early, grandchild, unrelated, self.row(9, 1, 500)]
        scan = process.scan_descendants(identity, rows=lambda: list(rows))
        self.assertEqual(scan, {"status": "matched", "matches": [child_early, child_late, grandchild]})

        vanished = [self.row(100, 1, 1000), self.row(201, 100, 1500),
                    self.row(301, 999, 1600)]
        scan = process.scan_descendants(identity, rows=lambda: list(vanished))
        self.assertEqual(scan, {"status": "matched", "matches": [self.row(201, 100, 1500)]})

        empty = [self.row(100, 1, 1000), unrelated]
        self.assertEqual(process.scan_descendants(identity, rows=lambda: list(empty)),
                         {"status": "not_detected", "matches": []})

        reuse_rows = [self.row(100, 1, 5000), self.row(200, 100, 2000),
                      self.row(201, 100, 6000), self.row(300, 200, 2200)]
        scan = process.scan_descendants(identity, rows=lambda: list(reuse_rows))
        self.assertEqual(scan, {"status": "matched",
                                "matches": [self.row(200, 100, 2000), self.row(300, 200, 2200)]})

        def unavailable():
            raise OSError("CIM query failed")

        self.assertEqual(process.scan_descendants(identity, rows=unavailable),
                         {"status": "unknown", "matches": []})

    def test_linux_proc_provider_identity_liveness_and_scan(self):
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
            write(201, 100, 1150)
            write(300, 200, 1200)
            write(301, 999, 1300)
            write(400, 100, 900)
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
            scan = module.scan_descendants(identity, rows=rows, domain=domain)
            self.assertEqual(scan["status"], "matched")
            self.assertEqual([(row["ProcessId"], row["ParentProcessId"]) for row in scan["matches"]],
                             [(200, 100), (201, 100), (300, 200)])
            # Missing intermediate: the child of the vanished process is not linked.
            import shutil
            shutil.rmtree(proc / "200")
            scan = module.scan_descendants(identity, rows=rows, domain=domain)
            self.assertEqual([(row["ProcessId"], row["ParentProcessId"]) for row in scan["matches"]],
                             [(201, 100)])
            # A later start at the same PID is reuse, never the original host.
            write(100, 1, 5000)
            write(202, 100, 5500)
            self.assertEqual(module.liveness(identity, rows=rows, domain=domain),
                             {"status": "exited", "pid_reused": True})
            # Conservative lineage: children born before the observed later PID
            # instance stay visible; a child born after it is excluded.
            self.assertEqual([(row["ProcessId"], row["ParentProcessId"])
                              for row in module.scan_descendants(identity, rows=rows, domain=domain)["matches"]],
                             [(201, 100)])
            # Unreadable/malformed proc entry fails closed.
            (proc / "100" / "stat").write_text("not a stat line\n", encoding="utf-8")
            with self.assertRaises(CheckError) as missing:
                module.host_identity(100, rows=rows, domain=domain)
            self.assertEqual(missing.exception.code, "process_unknown")
            self.assertEqual(module.liveness(identity, rows=rows, domain=domain),
                             {"status": "unknown", "pid_reused": False})
            self.assertEqual(module.scan_descendants(identity, rows=rows, domain=domain),
                             {"status": "unknown", "matches": []})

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
                    scan = module.scan_descendants(identity, rows=rows, domain=lambda: domain)
                    self.assertEqual(scan["status"], "matched")
                    self.assertEqual([(row["ProcessId"], row["ParentProcessId"]) for row in scan["matches"]],
                                     [(200, 100)])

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
                    self.assertEqual(module.scan_descendants(identity, rows=rows, domain=lambda: domain),
                                     {"status": "unknown", "matches": []})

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
                self.assertEqual(module.scan_descendants(identity, rows=rows, domain=lambda: domain),
                                 {"status": "unknown", "matches": []})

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
                    self.assertEqual(module.scan_descendants(identity, rows=rows, domain=lambda: domain),
                                     {"status": "unknown", "matches": []})
            (entry / "stat").write_bytes(stat_row(field_after_start=True, newline=True))
            rows = lambda: module._linux_rows(proc)
            self.assertEqual(module.host_identity(100, rows=rows, domain=lambda: domain), identity)
            self.assertEqual(module.liveness(identity, rows=rows, domain=lambda: domain),
                             {"status": "alive", "pid_reused": False})
            self.assertEqual(module.scan_descendants(identity, rows=rows, domain=lambda: domain),
                             {"status": "not_detected", "matches": []})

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

    def test_macos_ps_provider_identity_liveness_and_unknown_scan(self):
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
            self.assertEqual(module.scan_descendants(identity, domain=domain),
                             {"status": "unknown", "matches": []})
            injected = [{"ProcessId": 200, "ParentProcessId": 123, "CreationDate": str(ticks + 1)}]
            self.assertEqual(module.scan_descendants(identity, rows=lambda: injected, domain=domain),
                             {"status": "unknown", "matches": []})
        with patch.object(module.sys, "platform", "darwin"), ps(f" 123 1 Mon Dec 14 18:23:50 2026\n".encode()):
            self.assertEqual(module.liveness(identity, domain=domain),
                             {"status": "exited", "pid_reused": True})
        with patch.object(module.sys, "platform", "darwin"), ps(b""):
            with self.assertRaises(CheckError) as missing:
                module.host_identity(123, domain=domain)
            self.assertEqual(missing.exception.code, "process_unknown")
            self.assertEqual(module.liveness(identity, domain=domain),
                             {"status": "unknown", "pid_reused": False})
            self.assertEqual(module.scan_descendants(identity, domain=domain),
                             {"status": "unknown", "matches": []})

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

    def test_cross_observation_domain_attempt_is_unknown_and_refuses_interruption(self):
        from unittest.mock import patch
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, business_state_fingerprint,
            claim_payload_for_state, require_operations_module)
        process = self.require_process_module()
        windows = {"provider": "windows", "boot_id": "win-boot", "pid_namespace": "win-ns"}
        linux_a = {"provider": "linux", "boot_id": "boot-a", "pid_namespace": "41"}
        linux_b = {"provider": "linux", "boot_id": "boot-b", "pid_namespace": "41"}
        namespace_b = {"provider": "linux", "boot_id": "boot-a", "pid_namespace": "42"}
        rows = lambda: [self.row(4242, 1, 1000)]
        for recorded, observed in ((windows, linux_a), (linux_a, linux_b), (linux_a, namespace_b)):
            identity = {"pid": 4242, "start_utc_ticks": "1000", "domain": recorded}
            with self.subTest(recorded=recorded, observed=observed):
                self.assertEqual(process.liveness(identity, rows=lambda: [], domain=lambda: observed),
                                 {"status": "unknown", "pid_reused": False})
                self.assertEqual(process.scan_descendants(identity, rows=rows, domain=lambda: observed),
                                 {"status": "unknown", "matches": []})
        # Same-domain control: absence is exited, never unknown.
        same = {"pid": 4242, "start_utc_ticks": "1000", "domain": linux_a}
        self.assertEqual(process.liveness(same, rows=lambda: [], domain=lambda: linux_a),
                         {"status": "exited", "pid_reused": False})
        self.assertEqual(process.scan_descendants(same, rows=rows, domain=lambda: linux_a),
                         {"status": "not_detected", "matches": []})

        operations = require_operations_module(self)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        payload, _ = claim_payload_for_state(root, workflow, state_ref)
        with patch.object(process, "observation_domain", return_value=windows):
            view = operations.inspect(root, workflow, host=host)
            claimed = self.submit(root, workflow, view["revision"],
                                  f"{workflow}:cross-domain-claim", "claim", payload)
            attempt_id = claimed["result"]["attempt_id"]
            recorded = next(item for item in operations.inspect(root, workflow, host=host)["attempts"]
                            if item["attempt_id"] == attempt_id)
            self.assertEqual(recorded["host"]["domain"], windows)
            self.assertEqual(recorded["status"], "open")
        before = business_state_fingerprint(root, state_ref)
        with patch.object(process, "observation_domain", return_value=linux_a):
            view = operations.inspect(root, workflow, host=host)
            with self.assertRaises(operations.OperationError) as refused:
                self.submit(root, workflow, view["revision"],
                            f"{workflow}:cross-domain-interrupted", "interrupted",
                            {"attempt_id": attempt_id, "consent": None})
            self.assertEqual(refused.exception.code, "process_unknown")
            self.assertEqual(business_state_fingerprint(root, state_ref), before)
            still = next(item for item in operations.inspect(root, workflow, host=host)["attempts"]
                         if item["attempt_id"] == attempt_id)
            self.assertEqual(still["status"], "open")
    def test_p1_v005_live_or_unknown_host_blocks_competing_interruption_not_inspection(self):
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, business_state_fingerprint,
            claim_open_attempt, require_operations_module)
        from unittest.mock import patch
        operations = require_operations_module(self)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = self.live_host(root)
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        attempt_id = opened["attempt_id"]
        view = operations.inspect(root, workflow, host=host)
        attempt = next(item for item in view["attempts"] if item["attempt_id"] == attempt_id)
        self.assertEqual(attempt["status"], "open")
        self.assertTrue(attempt["outstanding"])
        self.assertIsInstance(attempt["probe"], dict)
        self.assertEqual(attempt["probe"]["scan"], None)
        self.assertEqual(attempt["probe"]["liveness"]["status"], "alive")
        self.assertIsInstance(attempt["probe"]["observed_at"], str)
        business_before = business_state_fingerprint(root, state_ref)

        with self.assertRaises(operations.OperationError) as live:
            self.submit(root, workflow, view["revision"], f"{workflow}:int-live",
                        "interrupted", {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(live.exception.code, "host_alive")
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        still_open = operations.inspect(root, workflow, host=self.live_host(root))
        self.assertEqual(still_open["outstanding_attempt_ids"], [attempt_id])
        self.assertEqual(still_open["phase"], view["phase"])
        self.assertEqual(next(item for item in still_open["attempts"]
                              if item["attempt_id"] == attempt_id)["status"], "open")

        def unavailable():
            raise OSError("CIM unavailable")

        unknown = OperationsHost(root, rows_error=OSError("CIM unavailable"))
        view_unknown = operations.inspect(root, workflow, host=unknown)
        self.assertEqual(view_unknown["revision"], still_open["revision"])
        with patch.object(operations._BridgeHost, "rows", staticmethod(unavailable)):
            with self.assertRaises(operations.OperationError) as denied:
                self.submit(root, workflow, view_unknown["revision"], f"{workflow}:int-unknown",
                            "interrupted", {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(denied.exception.code, "process_unknown")
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        after_unknown = operations.inspect(root, workflow, host=self.live_host(root))
        self.assertEqual(after_unknown["outstanding_attempt_ids"], [attempt_id])
        self.assertEqual(after_unknown["phase"], view["phase"])
        self.assertEqual(next(item for item in after_unknown["attempts"]
                              if item["attempt_id"] == attempt_id)["status"], "open")

    def test_p1_v006_descendants_need_exact_current_consent_and_empty_scan_is_not_detected(self):
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, business_state_fingerprint,
            claim_open_attempt, decision_file, require_operations_module)
        from unittest.mock import patch
        operations = require_operations_module(self)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = self.live_host(root)
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        attempt_id = opened["attempt_id"]
        identity = self.host_identity()
        start = int(identity["start_utc_ticks"])
        match_a = self.row(500, identity["pid"], start + 10)
        match_b = self.row(600, 500, start + 20)
        host.set_rows([match_b, match_a])
        current = operations.inspect(root, workflow, host=host)
        attempt = next(item for item in current["attempts"] if item["attempt_id"] == attempt_id)
        self.assertEqual(attempt["probe"]["liveness"]["status"], "exited")
        self.assertEqual(attempt["probe"]["scan"],
                         {"status": "matched", "matches": [match_a, match_b]})
        phase_before = current["phase"]
        business_before = business_state_fingerprint(root, state_ref)
        scan_rows = staticmethod(lambda: [match_b, match_a])
        with patch.object(operations._BridgeHost, "rows", scan_rows):
            with self.assertRaises(operations.OperationError) as detected:
                self.submit(root, workflow, current["revision"], f"{workflow}:int-detected",
                            "interrupted", {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(detected.exception.code, "descendants_detected")
        self.assertEqual(detected.exception.details["matches"], [match_a, match_b])
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        current = operations.inspect(root, workflow, host=host)
        self.assertEqual(current["outstanding_attempt_ids"], [attempt_id])
        self.assertEqual(current["phase"], phase_before)

        stale = decision_file(root, workflow, attempt_id, [match_a])
        with patch.object(operations._BridgeHost, "rows", scan_rows):
            with self.assertRaises(operations.OperationError) as changed:
                self.submit(root, workflow, current["revision"], f"{workflow}:int-stale-consent",
                            "interrupted", {"attempt_id": attempt_id, "consent": stale})
        self.assertEqual(changed.exception.code, "descendants_detected")
        self.assertEqual(changed.exception.details["matches"], [match_a, match_b])
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        current = operations.inspect(root, workflow, host=host)
        self.assertEqual(current["outstanding_attempt_ids"], [attempt_id])
        self.assertEqual(current["phase"], phase_before)

        consent = decision_file(root, workflow, attempt_id, [match_a, match_b])
        with patch.object(operations._BridgeHost, "rows", scan_rows):
            committed = self.submit(root, workflow, current["revision"],
                                    f"{workflow}:int-consent", "interrupted",
                                    {"attempt_id": attempt_id, "consent": consent})
        self.assertEqual(committed["status"], "committed")
        self.assertEqual(committed["action"], "interrupted")
        result = committed["result"]
        self.assertEqual(result["outcome"], "interrupted")
        self.assertEqual(result["attempt_id"], attempt_id)
        self.assertFalse(result["outstanding"])
        self.assertFalse(result["delivered"])
        self.assertEqual(result["consent"], consent)
        self.assertTrue(result["replacement_allowed"])
        self.assertEqual(result["probe"]["liveness"]["status"], "exited")
        self.assertEqual(result["probe"]["scan"],
                         {"status": "matched", "matches": [match_a, match_b]})
        after = operations.inspect(root, workflow, host=host)
        interrupted = next(item for item in after["attempts"] if item["attempt_id"] == attempt_id)
        self.assertEqual(interrupted["status"], "interrupted")
        self.assertFalse(interrupted["outstanding"])
        self.assertIsNone(interrupted["terminal"])
        self.assertEqual(interrupted["late_events"], [])
        self.assertEqual(interrupted["probe"], result["probe"])
        self.assertNotIn(attempt_id, after["outstanding_attempt_ids"])

        # A fresh host adapter without the prior decision replays the same public request
        # from the recorded operation outcome; no second decision or cleanup is required.
        replay_host = self.live_host(root)
        replayed = self.submit(
            root, workflow, current["revision"], f"{workflow}:int-consent", "interrupted",
            {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(replayed["status"], "committed")
        self.assertEqual(replayed["result"]["outcome"], "interrupted")
        self.assertEqual(replayed["result"]["attempt_id"], attempt_id)
        self.assertFalse(replayed["result"]["outstanding"])
        self.assertFalse(replayed["result"]["delivered"])
        self.assertEqual(replayed["result"]["probe"], result["probe"])
        after_replay = operations.inspect(root, workflow, host=replay_host)
        self.assertNotIn(attempt_id, after_replay["outstanding_attempt_ids"])
        with self.assertRaises(operations.OperationError) as conflict:
            self.submit(
                root, workflow, "b" * 64, f"{workflow}:int-consent", "interrupted",
                {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(conflict.exception.code, "operation_conflict")

        empty_root, empty_workflow, empty_ref = armed_operations_fixture(self)
        empty_host = self.live_host(empty_root)
        empty_open = claim_open_attempt(self, operations, empty_root, empty_workflow,
                                        empty_ref, host=empty_host)
        empty_view = operations.inspect(empty_root, empty_workflow, host=empty_host)
        no_children = staticmethod(lambda: [self.row(77, 1, 9000)])
        with patch.object(operations._BridgeHost, "rows", no_children):
            empty_result = self.submit(
                empty_root, empty_workflow, empty_view["revision"],
                f"{empty_workflow}:int-empty", "interrupted",
                {"attempt_id": empty_open["attempt_id"], "consent": None})
        self.assertEqual(empty_result["status"], "committed")
        self.assertIsNone(empty_result["result"]["consent"])
        self.assertEqual(empty_result["result"]["probe"]["scan"],
                         {"status": "not_detected", "matches": []})
        self.assertTrue(empty_result["result"]["replacement_allowed"])


if __name__ == "__main__":
    unittest.main()
