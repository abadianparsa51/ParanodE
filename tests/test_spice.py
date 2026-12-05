import math
import os
import unittest
from copy import deepcopy
from engine import component_registry, ngspice_adapter, spice
from engine.project import BOARDS, MODULES


def divider():
    return {
        "hardware": {
            "board": "esp32-devkit",
            "components": [
                {
                    "id": "supply",
                    "profile": "ideal-dc-source",
                    "parameters": {"voltage": 5, "ac_voltage": 1},
                },
                {
                    "id": "r1",
                    "profile": "ideal-resistor",
                    "parameters": {"resistance": 1000},
                },
                {
                    "id": "r2",
                    "profile": "ideal-resistor",
                    "parameters": {"resistance": 1000},
                },
            ],
        },
        "circuit": {
            "breadboards": [],
            "nets": [
                {
                    "id": "vin",
                    "terminals": [
                        {"component": "supply", "pin": "positive"},
                        {"component": "r1", "pin": "1"},
                    ],
                },
                {
                    "id": "mid",
                    "terminals": [
                        {"component": "r1", "pin": "2"},
                        {"component": "r2", "pin": "1"},
                    ],
                },
                {
                    "id": "ground",
                    "terminals": [
                        {"component": "supply", "pin": "negative"},
                        {"component": "r2", "pin": "2"},
                    ],
                },
            ],
        },
    }


REFERENCE = {"component": "supply", "pin": "negative"}


class SpiceConversionTests(unittest.TestCase):
    def setUp(self):
        self.registry = component_registry.contracts(BOARDS, MODULES)

    def test_converter_keeps_exact_pins_parameters_and_reference(self):
        generated = spice.generate(
            divider(), self.registry, {"type": "op", "reference": REFERENCE}
        )
        self.assertIn("V1 ", generated["netlist"])
        self.assertIn("DC 5 AC 1", generated["netlist"])
        self.assertEqual(len(generated["nodes"]), 3)
        self.assertIn(REFERENCE, generated["nodes"]["0"])
        self.assertEqual(
            generated["components"], {"supply": "V1", "r1": "R2", "r2": "R3"}
        )

    def test_unsupported_parts_invalid_parameters_and_injection_are_rejected(self):
        model = divider()
        model["hardware"]["components"].append({"id": "sensor", "profile": "hc-sr04"})
        with self.assertRaises(ValueError):
            spice.generate(model, self.registry, {"type": "op", "reference": REFERENCE})
        for config in [
            {"type": "op", "reference": REFERENCE, "script": ".shell anything"},
            {
                "type": "dc",
                "reference": REFERENCE,
                "source": "supply",
                "start": 0,
                "stop": 5,
                "step": 0,
            },
            {
                "type": "ac",
                "reference": REFERENCE,
                "start": 0,
                "stop": 1000,
                "points": 10,
                "spacing": "dec",
            },
        ]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                spice.generate(divider(), self.registry, config)
        model = divider()
        model["hardware"]["components"][1]["parameters"]["resistance"] = float("nan")
        with self.assertRaises(ValueError):
            spice.generate(model, self.registry, {"type": "op", "reference": REFERENCE})

    def test_parser_rejects_truncation_nonfinite_and_extra_plots(self):
        prefix = "Plotname: Operating Point\nFlags: real\nNo. Variables: 1\nNo. Points: 1\nVariables:\n0 v(1) voltage\nValues:\n"
        self.assertEqual(
            spice.parse_ascii(prefix + "0 2.5")["vectors"][0]["values"], [2.5]
        )
        for tail in ["0", "0 nan", "1 2.5", "0 2.5 0 3"]:
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                spice.parse_ascii(prefix + tail)


@unittest.skipUnless(
    os.environ.get("PARANODE_NGSPICE"), "Real ngspice executable is not configured"
)
class RealSpiceTests(unittest.TestCase):
    def setUp(self):
        self.registry = component_registry.contracts(BOARDS, MODULES)

    def run_analysis(self, model, config):
        generated = spice.generate(
            model, self.registry, {"reference": REFERENCE, **config}
        )
        executed = ngspice_adapter.execute(generated["netlist"])
        return generated, spice.parse_ascii(executed["raw"]), executed

    def voltage(self, generated, result, terminal):
        node = next(
            node for node, ends in generated["nodes"].items() if terminal in ends
        )
        return next(
            v["values"] for v in result["vectors"] if v["name"] == "v(" + node + ")"
        )

    def test_real_operating_point_matches_analytical_divider(self):
        generated, result, executed = self.run_analysis(divider(), {"type": "op"})
        self.assertAlmostEqual(
            self.voltage(generated, result, {"component": "r1", "pin": "2"})[0],
            2.5,
            places=9,
        )
        self.assertEqual(executed["tool"]["name"], "ngspice")
        current = next(
            v["values"][0] for v in result["vectors"] if v["name"] == "i(v1)"
        )
        self.assertAlmostEqual(current, -0.0025, places=9)

    def test_real_dc_sweep_matches_divider_gain(self):
        generated, result, _ = self.run_analysis(
            divider(),
            {"type": "dc", "source": "supply", "start": 0, "stop": 5, "step": 1},
        )
        self.assertEqual(result["point_count"], 6)
        for actual, expected in zip(
            self.voltage(generated, result, {"component": "r1", "pin": "2"}),
            [0, 0.5, 1, 1.5, 2, 2.5],
        ):
            self.assertAlmostEqual(actual, expected, places=8)

    def test_real_ac_matches_resistive_transfer(self):
        generated, result, _ = self.run_analysis(
            divider(),
            {"type": "ac", "start": 10, "stop": 1000, "points": 3, "spacing": "lin"},
        )
        self.assertTrue(result["complex"])
        for value in self.voltage(generated, result, {"component": "r1", "pin": "2"}):
            self.assertAlmostEqual(value["real"], 0.5, places=8)
            self.assertAlmostEqual(value["imaginary"], 0, places=8)

    def test_real_rc_transient_matches_time_constant(self):
        model = divider()
        model["hardware"]["components"][2] = {
            "id": "r2",
            "profile": "ideal-capacitor",
            "parameters": {"capacitance": 1e-6},
        }
        generated, result, _ = self.run_analysis(
            model,
            {
                "type": "tran",
                "step": 1e-5,
                "stop": 0.005,
                "initial_conditions": [
                    {"terminal": {"component": "r1", "pin": "2"}, "voltage": 0}
                ],
            },
        )
        times = next(v["values"] for v in result["vectors"] if v["name"] == "time")
        voltages = self.voltage(generated, result, {"component": "r1", "pin": "2"})
        index = min(range(len(times)), key=lambda i: abs(times[i] - 0.001))
        self.assertAlmostEqual(
            voltages[index], 5 * (1 - math.exp(-times[index] / 0.001)), delta=0.02
        )

    def test_real_rc_ac_matches_complex_response(self):
        model = divider()
        model["hardware"]["components"][2] = {
            "id": "r2",
            "profile": "ideal-capacitor",
            "parameters": {"capacitance": 1e-6},
        }
        generated, result, _ = self.run_analysis(
            model,
            {"type": "ac", "start": 100, "stop": 1000, "points": 3, "spacing": "lin"},
        )
        frequencies = next(
            v["values"] for v in result["vectors"] if v["name"] == "frequency"
        )
        voltages = self.voltage(generated, result, {"component": "r1", "pin": "2"})
        for frequency, actual in zip(frequencies, voltages):
            expected = 1 / (1 + complex(0, 2 * math.pi * frequency["real"] * 0.001))
            self.assertAlmostEqual(actual["real"], expected.real, places=7)
            self.assertAlmostEqual(actual["imaginary"], expected.imag, places=7)

    def test_cancellation_releases_the_single_engine_slot(self):
        import threading

        generated = spice.generate(
            divider(), self.registry, {"type": "op", "reference": REFERENCE}
        )
        cancel = threading.Event()
        cancel.set()
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            ngspice_adapter.execute(generated["netlist"], cancel=cancel)
        observed = ngspice_adapter.execute(generated["netlist"])
        self.assertEqual(spice.parse_ascii(observed["raw"])["point_count"], 1)
