from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from engine import system_status


class SystemStatusTests(unittest.TestCase):
    def test_network_reports_link_and_active_default_routes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sys_net, proc_net = root / "sys", root / "proc"
            for name, state, carrier in [
                ("eth0", "up", "1"),
                ("lo", "unknown", "1"),
                ("wlan0", "down", "0"),
            ]:
                interface = sys_net / name
                interface.mkdir(parents=True)
                (interface / "operstate").write_text(state, encoding="utf-8")
                (interface / "carrier").write_text(carrier, encoding="utf-8")
            proc_net.mkdir()
            (proc_net / "route").write_text(
                "Iface Destination Gateway Flags RefCnt Use Metric Mask\n"
                "eth0 00000000 0100A8C0 0003 0 0 100 00000000\n"
                "wlan0 00000000 00000000 0000 0 0 200 00000000\n",
                encoding="utf-8",
            )
            zero = "0" * 32
            (proc_net / "ipv6_route").write_text(
                f"{zero} 00 {zero} 00 {zero} 0000 0000 0000 0001 eth0\n"
                f"{zero} 00 {zero} 00 {zero} 0000 0000 0000 0201 wlan0\n",
                encoding="utf-8",
            )
            report = system_status._network(sys_net, proc_net)
            self.assertEqual(
                report,
                [
                    {
                        "name": "eth0",
                        "state": "up",
                        "carrier": True,
                        "default_routes": ["IPv4", "IPv6"],
                    },
                    {
                        "name": "wlan0",
                        "state": "down",
                        "carrier": False,
                        "default_routes": [],
                    },
                ],
            )

    def test_host_mode_does_not_read_linux_status_on_windows(self):
        with (
            patch.dict("os.environ", {"PAOS_LIVE": "1"}),
            patch.object(system_status.platform, "system", return_value="Windows"),
            patch.object(
                system_status.platform, "release", return_value="Windows test"
            ),
            patch.object(system_status.platform, "machine", return_value="x64"),
            patch.object(system_status.subprocess, "run") as run,
            tempfile.TemporaryDirectory() as directory,
        ):
            report = system_status.status(directory)
        self.assertEqual(report["environment"], "host")
        self.assertEqual(report["distribution"], "Windows")
        self.assertIsNone(report["interfaces"])
        self.assertIsNone(report["memory"])
        self.assertEqual(report["core_log"], {"state": "unavailable", "lines": []})
        run.assert_not_called()

    def test_read_only_journal_has_fixed_scope_and_size_limit(self):
        result = subprocess.CompletedProcess(
            [], 0, stdout=("x" * 800 + "\n") * 60, stderr=""
        )
        with (
            patch.object(
                system_status.shutil, "which", return_value="/usr/bin/journalctl"
            ),
            patch.object(system_status.subprocess, "run", return_value=result) as run,
        ):
            report = system_status._core_logs(True)
            self.assertEqual(report["state"], "available")
            self.assertEqual(len(report["lines"]), 40)
            self.assertTrue(all(len(line) == 500 for line in report["lines"]))
            command = run.call_args.args[0]
            self.assertEqual(command[1:3], ["--unit", "pa-os-core.service"])
            self.assertIn("--boot", command)
            self.assertEqual(run.call_args.kwargs["timeout"], 3)
            result.stderr = "Permission denied"
            result.stdout = "-- No entries --\n"
            self.assertEqual(
                system_status._core_logs(True), {"state": "unavailable", "lines": []}
            )

    def test_workspace_log_records_service_start_and_errors_without_request_data(self):
        with tempfile.TemporaryDirectory() as directory:
            try:
                system_status.configure_logging(directory)
                system_status.record_request("POST", 409)
                system_status.record_request("untrusted request data", 400)
                system_status.record_request("GET", 200)
                lines = system_status._workspace_logs(directory)["lines"]
                self.assertEqual(len(lines), 3)
                self.assertIn("Core service started.", lines[0])
                self.assertIn("POST returned HTTP 409.", lines[1])
                self.assertIn("Unknown method returned HTTP 400.", lines[2])
            finally:
                for handler in system_status.CORE_LOG.handlers[:]:
                    system_status.CORE_LOG.removeHandler(handler)
                    handler.close()
