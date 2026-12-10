"""Test execution of declarative electrical constraints."""

import unittest

from engine.electrical_constraints import (
    ElectricalConstraintEngine,
)
from engine.electrical_guards import ElectricalGuards
from engine.package_sdk import load_profiles


def terminal(component, pin):
    return {
        "component": component,
        "pin": pin,
    }


def net(identity, *terminals):
    return {
        "id": identity,
        "terminals": list(terminals),
    }


def resistor(identity, resistance):
    return {
        "id": identity,
        "profile": "ideal-resistor",
        "parameters": {
            "resistance": resistance,
        },
    }


class ElectricalConstraintTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.boards, cls.modules = load_profiles()
        cls.board = cls.boards["esp32-c6-devkitc-1"]

    def engine(self, components, nets):

        model = {
            "hardware": {
                "components": components,
            },
        }

        graph = {
            "nets": nets,
        }

        guards = ElectricalGuards(model, graph)

        return ElectricalConstraintEngine(
            guards,
            self.board,
        )

    def led_circuit(
        self,
        resistance=330,
        gpio="2",
        bypass=False,
        grounded=True,
    ):

        components = [
            {
                "id": "led",
                "profile": "led",
            },
            resistor("r1", resistance),
        ]

        gpio_terminals = [
            terminal("$board", gpio),
            terminal("r1", "1"),
        ]

        anode_terminals = [
            terminal("r1", "2"),
            terminal("led", "ANODE"),
        ]

        if bypass:
            gpio_terminals.extend(anode_terminals)

            nets = [
                net("gpio", *gpio_terminals),
            ]
        else:
            nets = [
                net("gpio", *gpio_terminals),
                net("anode", *anode_terminals),
            ]

        if grounded:
            nets.append(
                net(
                    "ground",
                    terminal("led", "Cathode"),
                    terminal("$board", "GND"),
                )
            )

        return self.engine(components, nets)

    def button_circuit(
        self,
        resistance=10000,
        bias_rail="3V3",
        gpio="3",
    ):

        components = [
            {
                "id": "button",
                "profile": "tactile-button",
            },
            resistor("r1", resistance),
        ]

        power = [
            terminal("$board", "3V3"),
            terminal("button", "3V3 reference"),
        ]

        ground = [
            terminal("$board", "GND"),
            terminal("button", "GND reference"),
        ]

        if bias_rail == "3V3":
            power.append(terminal("r1", "2"))

        elif bias_rail == "GND":
            ground.append(terminal("r1", "2"))

        else:
            raise ValueError("Invalid fixture rail.")

        nets = [
            net(
                "sense",
                terminal("$board", gpio),
                terminal("button", "SENSE"),
                terminal("r1", "1"),
            ),
            net("power", *power),
            net("ground", *ground),
        ]

        return self.engine(components, nets)

    def test_valid_led_series_resistor(self):

        engine = self.led_circuit()

        results = engine.execute(
            "led",
            self.modules["led"],
            {},
        )

        series = next(
            result for result in results if result.constraint_type == "series-resistor"
        )

        self.assertEqual(series.gpio, 2)
        self.assertEqual(series.resistor_id, "r1")
        self.assertEqual(series.terminal, "ANODE")

    def test_invalid_led_resistance(self):

        engine = self.led_circuit(resistance=100)

        with self.assertRaisesRegex(
            ValueError,
            "Invalid series resistance",
        ):
            engine.execute(
                "led",
                self.modules["led"],
                {},
            )

    def test_led_resistor_bypass_rejected(self):

        engine = self.led_circuit(bypass=True)

        with self.assertRaisesRegex(
            ValueError,
            "must not be bypassed",
        ):
            engine.execute(
                "led",
                self.modules["led"],
                {},
            )

    def test_led_missing_ground_rejected(self):

        engine = self.led_circuit(grounded=False)

        with self.assertRaisesRegex(
            ValueError,
            "must connect to GND",
        ):
            engine.execute(
                "led",
                self.modules["led"],
                {},
            )

    def test_restricted_gpio_rejected(self):

        engine = self.led_circuit(gpio="9")

        with self.assertRaisesRegex(
            ValueError,
            "does not support out",
        ):
            engine.execute(
                "led",
                self.modules["led"],
                {},
            )

    def test_button_active_low(self):

        engine = self.button_circuit(
            bias_rail="3V3",
        )

        results = engine.execute(
            "button",
            self.modules["tactile-button"],
            {"activeHigh": 0},
        )

        gpio = next(
            result for result in results if result.constraint_type == "gpio-connection"
        )

        bias = next(
            result for result in results if result.constraint_type == "bias-resistor"
        )

        self.assertEqual(gpio.gpio, 3)
        self.assertEqual(bias.resistor_id, "r1")

    def test_button_active_high(self):

        engine = self.button_circuit(
            bias_rail="GND",
        )

        results = engine.execute(
            "button",
            self.modules["tactile-button"],
            {"activeHigh": 1},
        )

        bias = next(
            result for result in results if result.constraint_type == "bias-resistor"
        )

        self.assertEqual(bias.resistor_id, "r1")

    def test_button_wrong_bias_rail_rejected(self):

        engine = self.button_circuit(
            bias_rail="GND",
        )

        with self.assertRaisesRegex(
            ValueError,
            "Expected exactly one declared resistor",
        ):
            engine.execute(
                "button",
                self.modules["tactile-button"],
                {"activeHigh": 0},
            )

    def test_button_wrong_resistance_rejected(self):

        engine = self.button_circuit(
            resistance=1000,
        )

        with self.assertRaisesRegex(
            ValueError,
            "Invalid resistance",
        ):
            engine.execute(
                "button",
                self.modules["tactile-button"],
                {"activeHigh": 0},
            )

    def test_missing_setting_rejected(self):

        engine = self.button_circuit()

        with self.assertRaisesRegex(
            ValueError,
            "Missing resolved setting",
        ):
            engine.execute(
                "button",
                self.modules["tactile-button"],
                {},
            )

    def test_invalid_setting_rejected(self):

        engine = self.button_circuit()

        for value in (2, -1, True, "0"):

            with self.subTest(value=value):

                with self.assertRaises(ValueError):

                    engine.execute(
                        "button",
                        self.modules["tactile-button"],
                        {"activeHigh": value},
                    )


if __name__ == "__main__":
    unittest.main()
