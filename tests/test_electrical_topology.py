"""Test circuit-only component usage validation."""

import unittest

from engine.electrical_constraints import ConstraintResult
from engine.electrical_topology import validate_component_usage


class ElectricalTopologyTests(unittest.TestCase):

    def component(self, identity):

        return {
            "id": identity,
            "profile": "ideal-resistor",
        }

    def result(self, identity, resistor_id):

        return ConstraintResult(
            component_id=identity,
            constraint_type="series-resistor",
            terminal="SIGNAL",
            gpio=2,
            resistor_id=resistor_id,
        )

    def test_valid_component_usage(self):

        components = [
            self.component("r1"),
            self.component("r2"),
        ]

        results = (
            self.result("device1", "r1"),
            self.result("device2", "r2"),
        )

        validate_component_usage(
            components,
            results,
        )

    def test_unused_component_rejected(self):

        components = [
            self.component("r1"),
            self.component("r2"),
        ]

        results = (self.result("device1", "r1"),)

        with self.assertRaisesRegex(
            ValueError,
            "Unsupported or unused circuit components",
        ):
            validate_component_usage(
                components,
                results,
            )

    def test_shared_component_rejected(self):

        components = [
            self.component("r1"),
        ]

        results = (
            self.result("device1", "r1"),
            self.result("device2", "r1"),
        )

        with self.assertRaisesRegex(
            ValueError,
            "Shared circuit components",
        ):
            validate_component_usage(
                components,
                results,
            )

    def test_unknown_component_rejected(self):

        components = [
            self.component("r1"),
        ]

        results = (self.result("device1", "r99"),)

        with self.assertRaisesRegex(
            ValueError,
            "Unknown circuit components",
        ):
            validate_component_usage(
                components,
                results,
            )

    def test_empty_collection(self):

        validate_component_usage([], ())

    def test_non_resistor_result_ignored(self):

        result = ConstraintResult(
            component_id="device1",
            constraint_type="gpio-connection",
            terminal="SIGNAL",
            gpio=2,
        )

        validate_component_usage(
            [],
            (result,),
        )


if __name__ == "__main__":
    unittest.main()
