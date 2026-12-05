import copy
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from engine import hdl, hdl_adapters, project_core, storage
from engine.native_ipc import NativeSession
from engine.project import new_project
from test_digital_logic import COUNTER, COUNTER_EVENTS, XOR


class HDLAdapterTests(unittest.TestCase):
    def setUp(self):
        self.model = {"digital": COUNTER}

    def simulation(self, backend, language):
        return {
            "backend": backend,
            "language": language,
            "duration_ns": 30,
            "events": COUNTER_EVENTS,
        }

    def run_backend(self, backend, language):
        args = self.simulation(backend, language)
        prepared = hdl_adapters.prepare(self.model, "digital-simulate", args)
        result = hdl_adapters.execute("digital-simulate", args, prepared)
        self.assertEqual(result["vcd_sha256"], hdl.checksum(result["vcd"]))
        self.assertEqual(result["source_sha256"], hdl.checksum(result["source"]))
        self.assertEqual(result["testbench_sha256"], hdl.checksum(result["testbench"]))
        self.assertEqual(result["signal_origin"], "simulated")
        self.assertEqual(result["arguments"], args)
        self.assertEqual(
            result["waveform"]["signals"]["count"]["changes"],
            [[0, "11"], [5_000_000, "00"], [15_000_000, "01"], [25_000_000, "00"]],
        )
        for tool in hdl_adapters.BACKENDS[backend]:
            self.assertTrue(result["tools"][tool]["version"])
            self.assertRegex(result["tools"][tool]["sha256"], r"^[0-9a-f]{64}$")
        return result

    def test_invalid_language_and_missing_tool_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "unsupported by this backend"):
            hdl_adapters.prepare(
                self.model, "digital-simulate", self.simulation("ghdl", "verilog")
            )
        args = self.simulation("icarus", "verilog")
        prepared = hdl_adapters.prepare(self.model, "digital-simulate", args)
        with patch.object(hdl_adapters.shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "Missing HDL tool: iverilog"):
                hdl_adapters.execute("digital-simulate", args, prepared)

    def test_fpga_pin_and_timing_validation(self):
        args = {
            "target": hdl_adapters.TARGET,
            "pins": {"clk": 35, "reset": 10, "count[0]": 11, "count[1]": 37},
            "clock_mhz": {"clk": 12},
        }
        _, _, pcf = hdl_adapters.prepare(self.model, "fpga-build", args)
        self.assertIn(f'set_frequency {hdl.symbol("clk")} 12\n', pcf)
        self.assertIn(f'set_io {hdl.symbol("count")}[1] 37\n', pcf)
        for violation in (
            {"target": "unknown"},
            {"clock_mhz": {}},
            {"pins": {**args["pins"], "clk": 11}},
            {"pins": {"unexpected": 35}},
        ):
            with self.subTest(violation=violation), self.assertRaises(ValueError):
                hdl_adapters.prepare(self.model, "fpga-build", {**args, **violation})

    def test_fpga_deployment_guard_rejects_stale_unconfirmed_and_unverified(self):
        artifact = b"unit-test artifact, not hardware evidence"
        checksum = sha256(artifact).hexdigest()
        import base64

        snapshot = project_core.Snapshot("project", 4, "semantic-hash", {}, {})
        args = {
            "result_id": "result",
            "target": hdl_adapters.TARGET,
            "bitstream_sha256": checksum,
            "confirmed": True,
        }
        result = {
            "kind": "digital",
            "stale": False,
            "revision": 4,
            "evidence": {
                "scope": "fpga-build",
                "target": hdl_adapters.TARGET,
                "bitstream_sha256": checksum,
                "bitstream": base64.b64encode(artifact).decode("ascii"),
            },
        }
        with self.assertRaisesRegex(ValueError, "explicit"):
            hdl_adapters.deployment_gate(result, {**args, "confirmed": False}, snapshot)
        with self.assertRaisesRegex(ValueError, "exact current revision"):
            hdl_adapters.deployment_gate({**result, "revision": 3}, args, snapshot)
        with self.assertRaisesRegex(ValueError, "incompatible"):
            hdl_adapters.deployment_gate(result, {**args, "target": "other"}, snapshot)
        with self.assertRaisesRegex(ValueError, "integrity"):
            hdl_adapters.deployment_gate(
                result, {**args, "bitstream_sha256": "wrong"}, snapshot
            )
        with self.assertRaisesRegex(RuntimeError, "no verified board identity"):
            hdl_adapters.deployment_gate(result, args, snapshot)

    def test_vcd_scope_aliases_and_time_units(self):
        design, _, _ = hdl_adapters.prepare({"digital": XOR}, "digital-synthesize", {})
        a, b, gate, out = [hdl.symbol(key) for key in ("a", "b", "gate", "out")]
        content = f"""$timescale 10 ps $end
$scope module pa_tb $end
$scope module dut $end
$var wire 1 ! {a} $end
$var wire 1 " {b} $end
$var wire 1 % {gate} $end
$var wire 1 % {out} $end
$upscope $end
$upscope $end
$enddefinitions $end
$comment Show the parameter values. $end
#0
$dumpvars
0!
0"
0%
$end
#50
1!
1%
"""
        waveform = hdl_adapters.parse_vcd(content, design, 2)
        self.assertEqual(waveform["tick_fs"], 10_000)
        self.assertEqual(
            waveform["signals"]["out"]["changes"], [[0, "0"], [500_000, "1"]]
        )
        self.assertEqual(waveform["signals"]["out"], waveform["signals"]["gate"])
        with self.assertRaisesRegex(ValueError, "requested simulation range"):
            hdl_adapters.parse_vcd(content + "#1000\n", design, 2)

    @unittest.skipUnless(
        all(shutil.which(name) for name in ("iverilog", "vvp")),
        "Icarus and vvp unavailable",
    )
    def test_real_icarus_verilog_and_systemverilog(self):
        for language in ("verilog", "systemverilog"):
            with self.subTest(language=language):
                self.run_backend("icarus", language)

    @unittest.skipUnless(shutil.which("ghdl"), "GHDL unavailable")
    def test_real_ghdl_vhdl_and_native_job_result(self):
        self.run_backend("ghdl", "vhdl")
        with tempfile.TemporaryDirectory() as folder:
            with storage.database(Path(folder)) as db:
                model = {
                    **project_core.from_legacy(new_project("proximity-led")),
                    "digital": copy.deepcopy(COUNTER),
                }
                origin = project_core.ProjectRepository(db).commit(
                    "hdl", 0, model, {}, "ImportLegacy"
                )
            session = NativeSession(folder)
            self.addCleanup(session.jobs.shutdown)

            def call(method, **params):
                return session.dispatch(
                    {
                        "id": 1,
                        "method": method,
                        "params": {"project_id": "hdl", **params},
                    }
                )

            job = call(
                "jobStart",
                expected_revision=1,
                operation="digital-simulate",
                arguments=self.simulation("ghdl", "vhdl"),
            )
            deadline = time.monotonic() + 30
            while job["state"] == "running" and time.monotonic() < deadline:
                time.sleep(0.025)
                job = call("jobStatus")
            self.assertEqual(job["state"], "complete", job)
            result = call("jobResult", id=job["result_id"])
            self.assertEqual(
                (result["revision"], result["semantic_hash"]),
                (origin.revision, origin.semantic_hash),
            )

    @unittest.skipUnless(shutil.which("verilator"), "Verilator unavailable")
    def test_real_verilator(self):
        self.run_backend("verilator", "systemverilog")

    @unittest.skipUnless(shutil.which("yosys"), "Yosys unavailable")
    def test_real_yosys(self):
        prepared = hdl_adapters.prepare({"digital": XOR}, "digital-synthesize", {})
        result = hdl_adapters.execute("digital-synthesize", {}, prepared)
        self.assertGreater(result["cell_count"], 0)
        self.assertEqual(result["netlist_sha256"], hdl.checksum(result["netlist"]))

    @unittest.skipUnless(
        all(shutil.which(name) for name in ("yosys", "nextpnr-ice40", "icepack")),
        "FPGA offline toolchain unavailable",
    )
    def test_real_fpga_offline_bitstream(self):
        args = {
            "target": hdl_adapters.TARGET,
            "pins": {"clk": 35, "reset": 10, "count[0]": 11, "count[1]": 37},
            "clock_mhz": {"clk": 12},
        }
        prepared = hdl_adapters.prepare(self.model, "fpga-build", args)
        result = hdl_adapters.execute("fpga-build", args, prepared)
        self.assertTrue(result["bitstream"])
        self.assertEqual(result["target"], hdl_adapters.TARGET)
        self.assertEqual(result["physical_acceptance"], "NOT_VERIFIED")


if __name__ == "__main__":
    unittest.main()
