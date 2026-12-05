from pathlib import Path

"""V3 contracts from the interrupted implementation; no physical acceptance."""
from copy import deepcopy
import unittest
from engine.scenario import compile_plan, simulate
from engine.scenario_runtime import Compiler, evaluate, RuntimeState

PROFILES = {
    "a": {"metric": {"range": [0, 10], "unit": ""}, "action": None},
    "out": {"metric": None, "action": {"range": [0, 10]}},
}
IDS = list(PROFILES)


def literal(value):
    return {"kind": "literal", "value": value}


def op(name, *args):
    return {"kind": "operator", "op": name, "args": list(args)}


def draft(runtime, expression=None):
    return {
        "interval": 100,
        "rules": [
            {
                "composer": {
                    "where": {
                        "kind": "comparison",
                        "source": "a",
                        "op": "gte",
                        "threshold": 0,
                    },
                    "actions": [
                        {
                            "target": "out",
                            "value": 1,
                            "delayMs": 0,
                            **({"expression": expression} if expression else {}),
                        }
                    ],
                    "release": {"mode": "immediate"},
                    "runtime": runtime,
                }
            }
        ],
    }


class ScenarioRuntimeV3Tests(unittest.TestCase):
    def plan(self, project):
        plan, errors = compile_plan(project, IDS, PROFILES)
        self.assertEqual(errors, [])
        self.assertEqual(plan.document()["schema"], 3)
        self.assertEqual(plan.arguments(IDS)[0], "V3")
        return plan

    def test_register_read_before_write_and_bounds(self):
        register = {"kind": "variable", "id": "count"}
        project = draft(
            {
                "variables": [
                    {"id": "count", "type": "number", "initial": 0, "min": 0, "max": 2}
                ],
                "effects": [
                    {"target": "count", "value": op("add", register, literal(1))}
                ],
            },
            register,
        )
        result = simulate(
            self.plan(project),
            PROFILES,
            IDS,
            300,
            [{"at": 0, "sensor": "a", "value": 1}],
        )
        self.assertEqual(result["trace"][1]["outputs"]["out"], 0)
        self.assertEqual(result["trace"][1]["registers"]["1"]["count"], 1)
        self.assertEqual(result["trace"][-1]["outputs"]["out"], 1)

    def test_function_inlining_and_type_rejection(self):
        fn = {
            "id": "double",
            "params": [{"id": "x", "type": "number"}],
            "returns": "number",
            "body": op("mul", {"kind": "argument", "id": "x"}, literal(2)),
        }
        compiler = Compiler({"functions": [fn]}, IDS, PROFILES)
        tokens, kind = compiler.expr(
            {"kind": "call", "id": "double", "args": [literal(3)]}
        )
        self.assertEqual(evaluate(tokens, [], [], []), 6)
        self.assertEqual(kind, "number")
        with self.assertRaises(ValueError):
            compiler.expr({"kind": "call", "id": "double", "args": [literal(True)]})
        fn["body"] = {"kind": "call", "id": "double", "args": [literal(1)]}
        with self.assertRaises(ValueError):
            Compiler({"functions": [fn]}, IDS, PROFILES)

    def test_invalid_dynamic_output_is_inactive(self):
        project = draft({}, op("div", literal(1), literal(0)))
        result = simulate(
            self.plan(project),
            PROFILES,
            IDS,
            100,
            [{"at": 0, "sensor": "a", "value": 1}],
        )
        self.assertIsNone(result["trace"][-1]["outputs"]["out"])
        self.assertIn("1:invalid-output:out", result["trace"][-1]["faults"])

    def test_event_debounce_hysteresis_and_missing_data(self):
        runtime_draft = {
            "events": [
                {
                    "id": "rise",
                    "source": {"kind": "signal", "source": "a"},
                    "edge": "rising",
                    "debounceMs": 100,
                    "low": 3,
                    "high": 7,
                }
            ]
        }
        runtime = Compiler(runtime_draft, IDS, PROFILES).compile(runtime_draft, [])
        state = RuntimeState(runtime)
        self.assertEqual(state.sample(runtime, [8, None], 100, set())[0], [False])
        self.assertEqual(state.sample(runtime, [None, None], 200, set())[0], [False])
        self.assertEqual(state.sample(runtime, [8, None], 300, set())[0], [True])
        self.assertEqual(state.sample(runtime, [5, None], 400, set())[0], [False])

    def test_production_cpp_value_evaluator(self):
        import os, subprocess, tempfile, shutil
        from engine.scenario_runtime import ValueToken, OPS

        root = Path(__file__).resolve().parents[1]
        native = (root / "engine/runtime-scenario.inc").read_text()
        declarations = native[
            native.index("struct ValueToken") : native.index(
                "std::unique_ptr<ScenarioRuntime[]>"
            )
        ]
        evaluator = native[
            native.index("float scenarioValue(") : native.index("// Samples all rules")
        ]
        cases = []
        for operation in [
            "add",
            "sub",
            "mul",
            "div",
            "mod",
            "min",
            "max",
            "less",
            "le",
            "eq",
            "ne",
            "gt",
            "ge",
            "and",
            "or",
            "xor",
        ]:
            for a, b in [(2, 3), (0, 0), (-2, 3), (1, None)]:
                tokens = (
                    ValueToken("signal", 0),
                    ValueToken("signal", 1),
                    ValueToken(operation),
                )
                expected = evaluate(tokens, [a, b], [], [])
                code = (
                    "expr={{{6,0,0},{6,1,0},{%d,0,0}},3};readings[0]=%s;readings[1]=%s;float value=scenarioValue(expr,rt,events);"
                    % (OPS[operation], a, "NAN" if b is None else b)
                )
                code += (
                    "assert(!isfinite(value));"
                    if expected is None
                    else "assert(fabsf(value-(%r))<1e-5);" % expected
                )
                cases.append("{" + code + "}")
        source = (
            "#include <cmath>\n#include <cstdint>\n#include <cassert>\nusing std::isfinite;constexpr unsigned maxActions=6;float readings[2];\n"
            + declarations
            + evaluator
            + "int main(){ScenarioRuntime rt={};bool events[8]={};ValueExpression expr={};"
            + "".join(cases)
            + "}"
        )
        self.native(source)

    def native(self, source):
        import os, subprocess, tempfile, shutil

        with tempfile.TemporaryDirectory(prefix="paranode-native-v3-") as folder:
            path = Path(folder)
            (path / "test.cpp").write_text(source)
            if os.name == "nt":
                vswhere = (
                    Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
                    / "Microsoft Visual Studio/Installer/vswhere.exe"
                )
                install = subprocess.check_output(
                    [
                        str(vswhere),
                        "-latest",
                        "-products",
                        "*",
                        "-requires",
                        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                        "-property",
                        "installationPath",
                    ],
                    text=True,
                ).strip()
                setup = Path(install) / "VC/Auxiliary/Build/vcvars64.bat"
                (path / "build.cmd").write_text(
                    '@echo off\ncall "'
                    + str(setup)
                    + '" >nul\ncl /nologo /EHsc test.cpp /Fe:test.exe\n'
                )
                command = ["cmd", "/c", str(path / "build.cmd")]
            else:
                command = [
                    shutil.which("c++"),
                    "-std=c++11",
                    "test.cpp",
                    "-o",
                    "test.exe",
                ]
            build = subprocess.run(
                command, cwd=path, capture_output=True, text=True, timeout=60
            )
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = subprocess.run(
                [str(path / "test.exe")], capture_output=True, text=True, timeout=10
            )
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_full_native_timeline_equivalence(self):
        import json

        timelines = []
        timelines.append(
            (
                draft(
                    {
                        "schedule": {"startMs": 200, "endMs": 800, "everyMs": 300},
                        "timeoutMs": 100,
                    }
                ),
                900,
                [{"at": 0, "sensor": "a", "value": 1}],
            )
        )
        timelines.append(
            (
                draft(
                    {
                        "events": [
                            {
                                "id": "rise",
                                "source": {"kind": "signal", "source": "a"},
                                "edge": "rising",
                                "debounceMs": 100,
                                "low": 3,
                                "high": 7,
                            }
                        ],
                        "trigger": "rise",
                        "timeoutMs": 100,
                    }
                ),
                700,
                [
                    {"at": 0, "sensor": "a", "value": 8},
                    {"at": 300, "sensor": "a", "value": 2},
                    {"at": 500, "sensor": "a", "value": 8},
                ],
            )
        )
        timelines.append(
            (
                draft(
                    {
                        "variables": [
                            {
                                "id": "mode",
                                "type": "state",
                                "initial": "idle",
                                "states": ["idle", "active"],
                            }
                        ],
                        "when": op(
                            "eq",
                            {"kind": "variable", "id": "mode"},
                            {"kind": "state", "id": "mode", "value": "idle"},
                        ),
                        "effects": [
                            {
                                "target": "mode",
                                "value": {
                                    "kind": "state",
                                    "id": "mode",
                                    "value": "active",
                                },
                            }
                        ],
                    }
                ),
                400,
                [{"at": 0, "sensor": "a", "value": 1}],
            )
        )
        for policy in ["priority", "exclusive", "min", "max", "sum"]:
            project = draft({"arbitration": policy, "priority": 0}, literal(1))
            second = deepcopy(project["rules"][0])
            second["composer"]["runtime"]["priority"] = 1
            second["composer"]["actions"][0]["expression"] = literal(2)
            project["rules"].append(second)
            timelines.append((project, 300, [{"at": 0, "sensor": "a", "value": 1}]))
        root = Path(__file__).resolve().parents[1]
        runtime = (root / "engine/runtime.cpp").read_text()
        body = runtime[runtime.index("struct Driver {") : runtime.index("void ready()")]
        replacements = {
            "DRIVER_TABLE": '{"a",nullptr,readSensor,nullptr,nullptr,0,10,0,0,false}, {"out",nullptr,nullptr,driveOutput,nullptr,0,0,0,10,false},',
            "TOPOLOGY": "top",
            "SOURCE_MODE": "no-code",
            "SOURCE_ID": "id",
            "CONFIG": "",
            "BENCH_LED": "-1",
            "DISPLAY_FUNCTIONS": "",
            "SCENARIO_RUNTIME": (root / "engine/runtime-scenario.inc").read_text(),
        }
        for key, value in replacements.items():
            body = body.replace("@" + key + "@", value)
        preamble = "#include <cmath>\n#include <cstdint>\n#include <cassert>\n#include <cstring>\n#include <cstdlib>\n#include <memory>\n#include <new>\n#include <string>\nusing std::isfinite;using String=std::string;unsigned long millis(){return 0;}float readSensor(){return 1;}void driveOutput(bool,float){}struct Preferences{size_t putString(const char*,const char*v){return strlen(v);}};struct SerialStub{void println(const char*){}}Serial;\n"
        if __import__("os").name == "nt":
            preamble += "#define strtok_r strtok_s\n"
        statements = []
        for project, duration, inputs in timelines:
            plan = self.plan(project)
            trace = simulate(plan, PROFILES, IDS, duration, inputs)["trace"]
            config = "CONFIG top 0123456789abcdef " + " ".join(plan.arguments(IDS))
            statements.append(
                "assert(loadConfig(" + json.dumps(config) + ",false));readings[0]=NAN;"
            )
            for row in trace[1:]:
                value = row["inputs"].get("a", "unchanged")
                if value != "unchanged":
                    statements.append(
                        "readings[0]=%s;" % ("NAN" if value is None else value)
                    )
                statements.append("sampleScenario(%d);" % row["at"])
                expected = row["outputs"]["out"]
                statements.append(
                    "assert(!scenarioEnabled[1]);"
                    if expected is None
                    else "assert(scenarioEnabled[1] && fabsf(scenarioValues[1]-(%r))<1e-5);"
                    % expected
                )
            statements.append(
                "assert(!loadConfig(" + json.dumps(config + " EXTRA") + ",false));"
            )
        self.native(preamble + body + "int main(){" + "".join(statements) + "}")

    def test_production_transactional_parser_and_state_execution(self):
        import json

        register = {"kind": "variable", "id": "count"}
        project = draft(
            {
                "variables": [
                    {"id": "count", "type": "number", "initial": 0, "min": 0, "max": 2}
                ],
                "effects": [
                    {"target": "count", "value": op("add", register, literal(1))}
                ],
            },
            register,
        )
        plan = self.plan(project)
        config = "CONFIG top 0123456789abcdef " + " ".join(plan.arguments(IDS))
        root = Path(__file__).resolve().parents[1]
        runtime = (root / "engine/runtime.cpp").read_text()
        body = runtime[runtime.index("struct Driver {") : runtime.index("void ready()")]
        replacements = {
            "DRIVER_TABLE": '{"a",nullptr,readSensor,nullptr,nullptr,0,10,0,0,false}, {"out",nullptr,nullptr,driveOutput,nullptr,0,0,0,10,false},',
            "TOPOLOGY": "top",
            "SOURCE_MODE": "no-code",
            "SOURCE_ID": "id",
            "CONFIG": "",
            "BENCH_LED": "-1",
            "DISPLAY_FUNCTIONS": "",
            "SCENARIO_RUNTIME": (root / "engine/runtime-scenario.inc").read_text(),
        }
        for key, value in replacements.items():
            body = body.replace("@" + key + "@", value)
        preamble = "#include <cmath>\n#include <cstdint>\n#include <cassert>\n#include <cstring>\n#include <cstdlib>\n#include <memory>\n#include <new>\n#include <string>\nusing std::isfinite;using String=std::string;unsigned long millis(){return 0;}float readSensor(){return 1;}void driveOutput(bool,float){}struct Preferences{size_t putString(const char*,const char*v){return strlen(v);}};struct SerialStub{void println(const char*){}}Serial;\n"
        if __import__("os").name == "nt":
            preamble += "#define strtok_r strtok_s\n"
        main = (
            "int main(){assert(loadConfig("
            + json.dumps(config)
            + ",false));assert(scenarioV3);readings[0]=1;sampleScenario(100);assert(scenarioEnabled[1]);assert(scenarioValues[1]==0);assert(scenarioRuntime[0].registers[0].value==1);sampleScenario(200);assert(scenarioValues[1]==1);assert(!loadConfig("
            + json.dumps(config + " EXTRA")
            + ',false));assert(scenarioRuntime[0].registers[0].value==1);assert(!strcmp(revision,"0123456789abcdef"));}'
        )
        self.native(preamble + body + main)

    def test_readonly_parameter_and_state_types(self):
        config = {
            "parameters": [
                {"id": "limit", "type": "number", "initial": 1, "min": 0, "max": 2}
            ],
            "effects": [{"target": "limit", "value": literal(2)}],
        }
        with self.assertRaises(ValueError):
            Compiler(config, IDS, PROFILES).compile(config, [])
        config = {
            "variables": [
                {
                    "id": "mode",
                    "type": "state",
                    "states": ["idle", "active"],
                    "initial": "idle",
                }
            ],
            "effects": [
                {
                    "target": "mode",
                    "value": {"kind": "state", "id": "mode", "value": "active"},
                }
            ],
        }
        self.plan(draft(config))


if __name__ == "__main__":
    unittest.main()
