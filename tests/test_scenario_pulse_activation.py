"""Verify sampled pulses, held levels and timeouts in the simulator and generated C++."""

import json
import os
import unittest

from engine.project import firmware, new_project, simulate_project
from scenario_timeline_fixture import rule
import test_scenario_runtime_v3 as native_contracts


def counter(uid, timing, release=None):
    increment = {
        "kind": "operator",
        "op": "add",
        "args": [{"kind": "variable", "id": "count"}, {"kind": "literal", "value": 1}],
    }
    runtime = {
        **timing,
        "variables": [
            {"id": "count", "type": "number", "initial": 0, "min": 0, "max": 10}
        ],
        "effects": [{"target": "count", "value": increment}],
    }
    return rule(uid, runtime, [], release)


class PulseActivationTests(unittest.TestCase):
    def test_adjacent_samples_and_expiry_boundary(self):
        project = new_project()
        schedule = {"schedule": {"startMs": 100, "everyMs": 100, "endMs": 500}}
        level = {
            "events": [
                {
                    "id": "held",
                    "edge": "level",
                    "source": {"kind": "literal", "value": True},
                }
            ],
            "trigger": "held",
            "timeoutMs": 200,
        }
        project.update(
            modules=["sg90"],
            interval=100,
            rules=[
                counter(
                    "external",
                    {"events": [{"id": "step", "external": True}], "trigger": "step"},
                ),
                counter("periodic", schedule),
                counter("fixed", schedule, {"mode": "duration", "ms": 200}),
                counter("level", level),
            ],
        )
        injections = [{"at": at, "event": "1/step"} for at in (50, 90, 180, 250, 350)]
        rows = simulate_project(project, 600, injections)["trace"][1:]
        # Two injections within one sample coalesce. A pulse in the next sample is independent.
        counts = [
            [1, 1, 1, 1],
            [2, 2, 1, 1],
            [3, 3, 2, 1],
            [4, 4, 2, 1],
            [4, 4, 2, 1],
            [4, 4, 2, 1],
        ]
        active = [[1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3], [1, 2, 3], [], []]
        self.assertEqual(len(rows), len(counts))
        generated = firmware(project)
        source = generated["source"]
        body = source[source.index("struct Driver {") : source.index("void ready()")]
        # Only the ESP32 platform and driver I/O are replaced for host execution.
        preamble = """
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <new>
#include <string>
using std::isfinite;
using String = std::string;
unsigned long millis() { return 0; }
namespace sg90 { void init() {} void drive(bool, float) {} float status() { return 0; } }
struct Preferences { size_t putString(const char *, const char *s) { return strlen(s); } };
struct SerialSink { void println(const char *) {} } Serial;
"""
        if os.name == "nt":
            preamble += "#define strtok_r strtok_s\n"
        checks = ["assert(loadConfig(defaultConfig, false));"]
        event = json.dumps(f"EVENT {generated['topology']} {generated['revision']} 1 0")
        for row, expected, enabled in zip(rows, counts, active):
            now = row["at"]
            self.assertEqual(row["active_rules"], enabled)
            self.assertEqual(row["faults"], [])
            checks.extend(
                f"assert(scenarioEventCommand({event}));"
                for change in injections
                if now - 100 < change["at"] <= now
            )
            checks.extend([f"sampleScenario({now});", "assert(!scenarioFaults);"])
            for index, value in enumerate(expected):
                self.assertEqual(row["registers"][str(index + 1)]["count"], value)
                checks.append(
                    f"assert(scenarioRuntime[{index}].registers[0].value == {value});"
                )
                checks.append(
                    f"assert(rules[{index}].active == {int(index + 1 in enabled)});"
                )
        native_contracts.ScenarioRuntimeV3Tests.native(
            self, preamble + body + "int main() {\n" + "\n".join(checks) + "\n}"
        )
