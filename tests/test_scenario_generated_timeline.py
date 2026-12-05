"""Use the actual generated CONFIG, driver table, parser and sampler on the host."""

import json
import os
import unittest

from engine.project import firmware, simulate_project, validate
import scenario_timeline_fixture as fixture
import test_scenario_runtime_v3 as native_contracts


class GeneratedTimelineTests(unittest.TestCase):
    def test_external_events_state_only_rules_and_scheduled_functions(self):
        project = fixture.project()
        generated = firmware(project)
        inputs = [
            {"at": at, "event": event}
            for at, event in [
                (150, "2/advance"),
                (190, "4/kick"),
                (450, "2/advance"),
                (490, "4/kick"),
            ]
        ]
        rows = simulate_project(project, 900, inputs)["trace"][1:]
        self.assertEqual(
            [row["outputs"]["sg90"] for row in rows],
            [None, 75, None, None, 75, None, None, 60, None],
        )
        self.assertEqual(
            [row["registers"]["2"]["phase"] for row in rows],
            [
                "idle",
                "armed",
                "running",
                "running",
                "idle",
                "idle",
                "idle",
                "idle",
                "idle",
            ],
        )
        self.assertEqual(
            [row["registers"]["2"]["ready"] for row in rows], [False] + [True] * 8
        )

        # The clock, serial sink, storage and actuator callbacks are host boundaries.
        # Keep the generated driver indices and all execution code, including defaultConfig.
        source = generated["source"]
        body = source[source.index("struct Driver {") : source.index("void ready()")]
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
struct Preferences { size_t putString(const char *, const char *v) { return strlen(v); } };
struct SerialSink { void println(const char *) {} } Serial;
"""
        if os.name == "nt":
            preamble += "#define strtok_r strtok_s\n"
        checks = ["assert(loadConfig(defaultConfig, false));"]
        prefix = f"EVENT {generated['topology']} {generated['revision']}"
        for invalid in ("EVENT stale config 2 0", prefix + " 1 0", prefix + " 2 1"):
            checks.append(f"assert(!scenarioEventCommand({json.dumps(invalid)}));")

        for row in rows:
            now = row["at"]
            for change in inputs:
                if now - 100 < change["at"] <= now:
                    visual, _ = change["event"].split("/")
                    checks.append(
                        f"assert(scenarioEventCommand({json.dumps(prefix + ' ' + visual + ' 0')}));"
                    )
            checks.append(f"sampleScenario({now});")
            value = row["outputs"]["sg90"]
            checks.append(
                "assert(!scenarioEnabled[0]);"
                if value is None
                else f"assert(scenarioEnabled[0] && scenarioValues[0] == {value});"
            )
            self.assertEqual(row["faults"], [])
            checks.append("assert(scenarioFaults == 0);")
            phase = row["registers"]["2"]["phase"]
            phase_index = ["idle", "armed", "running"].index(phase)
            checks.append(
                f"assert(scenarioRuntime[0].registers[0].value == {phase_index});"
            )
            checks.append(
                f"assert(scenarioRuntime[0].registers[1].value == {int(row['registers']['2']['ready'])});"
            )
            for i, visual in enumerate([2, 3, 4]):
                checks.append(
                    f"assert(rules[{i}].active == {int(visual in row['active_rules'])});"
                )

        # The finite scheduling window must remain closed across a complete millis() wrap.
        checks += [
            "sampleScenario(0x7ffffff0u);",
            "sampleScenario(0xfffffff0u);",
            "sampleScenario(100);",
            "assert(!rules[1].active && !scenarioEnabled[0]);",
        ]
        state = project["rules"][1]["composer"]["runtime"]
        del state["effects"]
        transition_only = firmware(project)["command"]
        checks.append(f"assert(loadConfig({json.dumps(transition_only)}, false));")
        # Truncation leaves a rule with no action, assignment or FSM. Keep the installed configuration.
        without_fsm = transition_only.split(" FSM ")[0]
        checks.append(f"assert(!loadConfig({json.dumps(without_fsm)}, false));")
        checks.append("assert(scenarioRuntime[0].transitionCount == 4);")
        native_contracts.ScenarioRuntimeV3Tests.native(
            self, preamble + body + "int main() {\n" + "\n".join(checks) + "\n}"
        )

        del state["transitions"]
        self.assertTrue(
            any("state transition" in error for error in validate(project)["errors"])
        )
        with self.assertRaises(ValueError):
            simulate_project(fixture.project(), 200, [{"at": 0, "event": "1/advance"}])
