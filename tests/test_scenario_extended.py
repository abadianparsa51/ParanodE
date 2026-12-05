"""Focused incremental scenario contracts; not full batch acceptance."""

import itertools
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from engine.scenario import compile_plan, simulate
from engine.scenario_composer import expression, evaluate

PROFILES = {
    "a": {"metric": {"range": [0, 1], "unit": ""}, "action": None},
    "b": {"metric": {"range": [0, 1], "unit": ""}, "action": None},
    "out": {"metric": None, "action": {"range": [0, 1]}},
}
IDS = list(PROFILES)


def comparison(source):
    return {"kind": "comparison", "source": source, "op": "gte", "threshold": 1}


def composer(where, value=1, delay=0):
    return {
        "where": where,
        "actions": [{"target": "out", "value": value, "delayMs": delay}],
        "release": {"mode": "immediate"},
    }


class ExtendedScenarioTests(unittest.TestCase):
    def test_native_runtime_xor_equivalence(self):
        root = Path(__file__).resolve().parents[1]
        runtime = (root / "engine/runtime.cpp").read_text(encoding="utf-8")
        # Execute the production evaluator, rather than a second C++ model.
        declarations = runtime[
            runtime.index("struct Token {") : runtime.index("struct Action {")
        ]
        evaluator = runtime[
            runtime.index("bool matches(") : runtime.index("void advance(")
        ]
        tokens = expression(
            {"kind": "xor", "children": [comparison("a"), comparison("b")]},
            IDS,
            PROFILES,
        )
        codes = {"lt": 0, "gte": 1, "and": 2, "or": 3, "not": 4}
        initializers = ",".join(
            "{%d,%d,%s}"
            % (codes[t.op], IDS.index(t.sensor) if t.sensor else 0, t.threshold)
            for t in tokens
        )
        cases = []
        for a, b in itertools.product([0, 1, None], repeat=2):
            expected = int(evaluate(tokens, {"a": a, "b": b}))
            cases.append(
                "readings[0]=%s; readings[1]=%s; assert(matches(expr)==%d);"
                % ("NAN" if a is None else a, "NAN" if b is None else b, expected)
            )
        source = (
            "#include <cmath>\n#include <cstdint>\n#include <cassert>\n"
            "using std::isfinite; constexpr unsigned maxTokens=15; float readings[2];\n"
            + declarations
            + evaluator
            + "\nint main(){ Expression expr={{"
            + initializers
            + "},8};"
            + "".join(cases)
            + "}"
        )
        with tempfile.TemporaryDirectory(prefix="paranode-native-scenario-") as folder:
            path = Path(folder)
            (path / "test.cpp").write_text(source, encoding="utf-8")
            if os.name == "nt":
                vswhere = (
                    Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
                    / "Microsoft Visual Studio/Installer/vswhere.exe"
                )
                self.assertTrue(
                    vswhere.is_file(), "Native acceptance requires a C++ compiler"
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
                self.assertTrue(setup.is_file(), "MSVC C++ tools are required")
                (path / "build.cmd").write_text(
                    '@echo off\ncall "'
                    + str(setup)
                    + '" >nul\ncl /nologo /EHsc test.cpp /Fe:test.exe\n',
                    encoding="utf-8",
                )
                command = ["cmd", "/c", str(path / "build.cmd")]
            else:
                compiler = shutil.which("c++")
                self.assertIsNotNone(
                    compiler, "Native acceptance requires a C++ compiler"
                )
                command = [compiler, "-std=c++11", "test.cpp", "-o", "test.exe"]
            build = subprocess.run(
                command, cwd=path, capture_output=True, text=True, timeout=60
            )
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = subprocess.run(
                [str(path / "test.exe")], capture_output=True, text=True, timeout=10
            )
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            print(
                "Production C++ matches(): nine XOR/missing-input cases agree with Python"
            )

    def test_xor_truth_table_and_missing_inputs(self):
        tokens = expression(
            {"kind": "xor", "children": [comparison("a"), comparison("b")]},
            IDS,
            PROFILES,
        )
        for a, b in itertools.product([0, 1, None], repeat=2):
            with self.subTest(a=a, b=b):
                self.assertEqual(
                    evaluate(tokens, {"a": a, "b": b}),
                    a is not None and b is not None and a != b,
                )
        self.assertEqual(len(tokens), 8)
        self.assertTrue(
            all(token.op in ("lt", "gte", "and", "or", "not") for token in tokens)
        )

    def test_lowering_capacity_is_enforced(self):
        pair = {"kind": "xor", "children": [comparison("a"), comparison("b")]}
        with self.assertRaisesRegex(ValueError, "at most 15"):
            expression(
                {"kind": "xor", "children": [pair, comparison("a")]}, IDS, PROFILES
            )

    def test_xor_uses_existing_serial_contract_and_deterministic_arbitration(self):
        where = {"kind": "xor", "children": [comparison("a"), comparison("b")]}
        project = {
            "interval": 100,
            "rules": [
                {"composer": composer(where, delay=100)},
                {"composer": composer(comparison("a"), value=0)},
            ],
        }
        plan, errors = compile_plan(project, IDS, PROFILES)
        self.assertEqual(errors, [])
        self.assertEqual(plan.arguments(IDS)[0], "V2")
        self.assertEqual(plan.document()["schema"], 2)
        inputs = [
            {"at": 0, "sensor": "a", "value": 1},
            {"at": 0, "sensor": "b", "value": 0},
            {"at": 300, "sensor": "b", "value": 1},
        ]
        result = simulate(plan, PROFILES, IDS, 400, inputs)
        self.assertEqual(result, simulate(plan, PROFILES, IDS, 400, inputs))
        self.assertEqual(
            [(row["at"], row["outputs"]["out"]) for row in result["trace"]],
            [(0, None), (100, 0), (200, 1), (300, 0)],
        )


if __name__ == "__main__":
    unittest.main()
