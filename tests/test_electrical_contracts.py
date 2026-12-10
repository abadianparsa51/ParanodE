"""Tests for declarative electrical component contracts."""

import unittest
from copy import deepcopy

from engine.electrical_contracts import validate_contracts
from engine.package_sdk import load_profiles


class ElectricalContractTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        _, cls.modules = load_profiles()

    def module(self, identity):
        return deepcopy(self.modules[identity])

    def test_all_bundled_contracts_are_valid(self):

        for identity, module in self.modules.items():

            with self.subTest(module=identity):
                validate_contracts(module)

    def test_legacy_module_without_contracts(self):

        module = self.module("led")
        module.pop("electricalConstraints", None)

        validate_contracts(module)

    def test_valid_series_resistor(self):

        module = self.module("led")

        validate_contracts(module)

    def test_valid_bias_resistor(self):

        module = self.module("tactile-button")

        validate_contracts(module)

    def test_unknown_constraint_type_rejected(self):

        module = self.module("led")

        module["electricalConstraints"][0]["type"] = "unknown-constraint"

        with self.assertRaisesRegex(
            ValueError,
            "Unsupported constraint type",
        ):
            validate_contracts(module)

    def test_unknown_terminal_rejected(self):

        module = self.module("led")

        module["electricalConstraints"][0]["terminal"] = "INVALID_PIN"

        with self.assertRaisesRegex(
            ValueError,
            "Unknown terminal",
        ):
            validate_contracts(module)

    def test_invalid_signal_mode_rejected(self):

        module = self.module("led")

        module["electricalConstraints"][0]["mode"] = "in"

        with self.assertRaisesRegex(
            ValueError,
            "Invalid signal mode",
        ):
            validate_contracts(module)

    def test_invalid_resistance_rejected(self):

        invalid_ranges = [
            (-330, 330),
            (0, 330),
            (470, 330),
            (True, 330),
            ("330", 330),
            (float("nan"), 330),
            (330, float("inf")),
        ]

        for minimum, maximum in invalid_ranges:

            with self.subTest(
                minimum=minimum,
                maximum=maximum,
            ):

                module = self.module("led")

                module["electricalConstraints"][0]["resistance"] = {
                    "minimum": minimum,
                    "maximum": maximum,
                }

                with self.assertRaisesRegex(
                    ValueError,
                    "Invalid resistance range",
                ):
                    validate_contracts(module)

    def test_duplicate_constraint_rejected(self):

        module = self.module("led")

        constraints = module["electricalConstraints"]

        constraints.append(deepcopy(constraints[0]))

        with self.assertRaisesRegex(
            ValueError,
            "Duplicate constraint",
        ):
            validate_contracts(module)

    def test_unknown_confirmation_key_rejected(self):

        module = self.module("led")

        module["electricalConstraints"][0]["confirmationKey"] = "invalid.guard"

        with self.assertRaisesRegex(
            ValueError,
            "Unknown confirmation key",
        ):
            validate_contracts(module)

    def test_unknown_rail_selector_setting_rejected(self):

        module = self.module("tactile-button")

        constraint = next(
            item
            for item in module["electricalConstraints"]
            if item["type"] == "bias-resistor"
        )

        constraint["railSelector"]["setting"] = "unknownSetting"

        with self.assertRaisesRegex(
            ValueError,
            "Unknown rail selector setting",
        ):
            validate_contracts(module)

    def test_incomplete_rail_selector_rejected(self):

        module = self.module("tactile-button")

        constraint = next(
            item
            for item in module["electricalConstraints"]
            if item["type"] == "bias-resistor"
        )

        constraint["railSelector"]["values"] = {
            "0": "3V3",
        }

        with self.assertRaisesRegex(
            ValueError,
            "Rail selector must cover every setting choice",
        ):
            validate_contracts(module)

    def test_unsupported_rail_rejected(self):

        module = self.module("tactile-button")

        constraint = next(
            item
            for item in module["electricalConstraints"]
            if item["type"] == "bias-resistor"
        )

        constraint["railSelector"]["values"]["0"] = "5V"

        with self.assertRaisesRegex(
            ValueError,
            "Unsupported bias rail",
        ):
            validate_contracts(module)

    def test_unexpected_constraint_field_rejected(self):

        module = self.module("led")

        module["electricalConstraints"][0]["unknownField"] = True

        with self.assertRaisesRegex(
            ValueError,
            "Invalid fields for constraint",
        ):
            validate_contracts(module)


if __name__ == "__main__":
    unittest.main()
