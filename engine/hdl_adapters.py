"""Run approved installed HDL tools on generated sources and retain their actual artifacts."""

import base64
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import tempfile

from . import digital_logic as logic, hdl, tool_process

OPERATIONS = frozenset({"digital-simulate", "digital-synthesize", "fpga-build"})
VERSIONS = {
    "iverilog": "-V",
    "vvp": "-V",
    "verilator": "--version",
    "ghdl": "--version",
    "yosys": "-V",
    "nextpnr-ice40": "--version",
    "icepack": None,
}
BACKENDS = {
    "icarus": ("iverilog", "vvp"),
    "verilator": ("verilator",),
    "ghdl": ("ghdl",),
}
VCD_LIMIT = 512 * 1024
NETLIST_LIMIT = 2 * 1024 * 1024
TARGET = "ice40-up5k-sg48"
PROGRAMMING_BLOCKER = (
    "FPGA programming is blocked: no verified board identity, electrical profile, "
    "and programmer readback contract for this target."
)


def capabilities():
    return {name: shutil.which(name) for name in (*VERSIONS, "gtkwave")}


def prepare(model, operation, arguments):
    if "digital" not in model:
        raise ValueError("Save a digital design before running this operation.")
    design = logic.validate(model["digital"])
    if operation == "digital-simulate":
        logic.fields(arguments, "backend language duration_ns events", "HDL simulation")
        backend, language = arguments["backend"], arguments["language"]
        if not isinstance(backend, str) or backend not in BACKENDS:
            raise ValueError("Choose Icarus, Verilator or GHDL.")
        supported = ("vhdl",) if backend == "ghdl" else ("verilog", "systemverilog")
        if language not in supported:
            raise ValueError(
                "The selected HDL language is unsupported by this backend."
            )
        frames = logic.stimulus(design, arguments["events"], arguments["duration_ns"])
        return design, hdl.generate(design, language), frames
    if operation == "digital-synthesize":
        logic.fields(arguments, "", "digital synthesis")
        return design, hdl.generate(design, "verilog"), None
    if operation == "fpga-build":
        return design, hdl.generate(design, "verilog"), constraints(design, arguments)
    raise ValueError("Unsupported HDL tool operation.")


def constraints(design, arguments):
    logic.fields(arguments, "target pins clock_mhz", "FPGA build")
    if arguments["target"] != TARGET:
        raise ValueError(f"The supported offline FPGA target is {TARGET}.")
    ports = {}
    for key in (*design.inputs, *design.outputs):
        width = design.widths[key]
        for bit in range(width):
            suffix = f"[{bit}]" if width > 1 else ""
            ports[key + suffix] = hdl.symbol(key) + suffix
    pins = arguments["pins"]
    if not isinstance(pins, dict) or set(pins) != set(ports):
        raise ValueError("Constrain every input and output bit exactly once.")
    for pin in pins.values():
        logic.integer(pin, 1, 48, "SG48 package pin")
    if len(set(pins.values())) != len(pins):
        raise ValueError("FPGA pin assignments must be unique.")
    clocks = {node["clock"] for node in design.registers.values()}
    frequency = arguments["clock_mhz"]
    if not isinstance(frequency, dict) or set(frequency) != clocks:
        raise ValueError("Specify timing for every register clock.")
    for mhz in frequency.values():
        logic.integer(mhz, 1, 133, "Clock frequency in MHz")
    return "".join(
        f"set_io {port} {pins[key]}\n" for key, port in ports.items()
    ) + "".join(
        f"set_frequency {ports[key]} {mhz}\n" for key, mhz in sorted(frequency.items())
    )


def parse_vcd(content, design, duration_ns):
    """Read the generated DUT scope. Preserve the final value at each timestamp."""
    header, separator, body = content.partition("$enddefinitions")
    if not separator:
        raise ValueError("The simulator produced no complete VCD header.")
    end, separator, body = body.partition("$end")
    if end.strip() or not separator:
        raise ValueError("Invalid VCD enddefinitions.")
    hierarchy, codes, signals = [], defaultdict(list), {}
    symbols = {hdl.symbol(key): key for key in design.widths}
    tick_fs = None
    scales = {"s": 10**15, "ms": 10**12, "us": 10**9, "ns": 10**6, "ps": 1000, "fs": 1}
    for declaration in re.finditer(r"\$(\w+)\s+(.*?)\$end(?=\s|$)", header, re.S):
        kind, payload = declaration.groups()
        data = payload.split()
        if kind == "timescale":
            match = re.fullmatch(r"(1|10|100)\s*(s|ms|us|ns|ps|fs)", payload.strip())
            if not match or tick_fs is not None:
                raise ValueError("Unsupported VCD timescale.")
            tick_fs = int(match[1]) * scales[match[2]]
        elif kind == "scope" and len(data) == 2:
            hierarchy.append(data[1])
        elif kind == "upscope" and hierarchy:
            hierarchy.pop()
        elif kind == "var" and len(data) >= 4 and hierarchy[-1:] == ["dut"]:
            symbol = data[3].split("[")[0]
            key = symbols.get(symbol)
            if key is not None:
                width = design.widths[key]
                if int(data[1]) != width or key in signals:
                    raise ValueError(
                        "VCD signal declaration does not match the HDL source mapping."
                    )
                signals[key] = {"width": width, "changes": []}
                codes[data[2]].append(key)
    if tick_fs is None or set(signals) != design.widths.keys():
        raise ValueError("VCD does not contain all generated DUT signals.")
    tokens = iter(body.split())
    time = 0
    for token in tokens:
        if token == "$comment":
            for word in tokens:
                if word == "$end":
                    break
            else:
                raise ValueError("Unterminated VCD comment.")
            continue
        if token.startswith("#"):
            timestamp = int(token[1:]) * tick_fs
            if not time <= timestamp <= duration_ns * 10**6:
                raise ValueError(
                    "VCD timestamp exceeds the requested simulation range."
                )
            time = timestamp
            continue
        if token in ("$dumpvars", "$dumpall", "$end"):
            continue
        prefix = token[0].lower()
        if prefix == "b":
            value, code = token[1:].lower(), next(tokens, "")
        elif prefix in "01xz":
            value, code = prefix, token[1:]
        else:
            raise ValueError("Unsupported VCD value change.")
        if not re.fullmatch(r"[01xz]+", value) or not code:
            raise ValueError("Invalid VCD value change.")
        for key in codes.get(code, ()):
            changes, width = signals[key]["changes"], signals[key]["width"]
            if len(value) > width:
                raise ValueError("VCD value is wider than its signal.")
            padded = value.rjust(width, value[0] if value[0] in "xz" else "0")
            if changes and changes[-1][0] == time:
                changes[-1][1] = padded
            elif not changes or changes[-1][1] != padded:
                changes.append([time, padded])
    if any(not signal["changes"] for signal in signals.values()):
        raise ValueError("VCD omitted a required signal value.")
    return {
        "time_unit": "fs",
        "tick_fs": tick_fs,
        "duration_ns": duration_ns,
        "signals": signals,
    }


def read_artifact(work, name, limit):
    path = work / name
    if not path.is_file() or path.is_symlink() or not 0 < path.stat().st_size <= limit:
        raise RuntimeError(f"The tool did not produce a bounded {name} artifact.")
    content = path.read_bytes()
    if not 0 < len(content) <= limit:
        raise RuntimeError(f"The {name} artifact exceeds its size limit.")
    return content


class Toolchain:
    def __init__(self, names, work, log, cancel):
        self.work, self.log, self.cancel = work, log, cancel
        self.tools, self.commands = {}, []
        for name in names:
            binary = shutil.which(name)
            if not binary:
                raise RuntimeError(
                    f"Missing HDL tool: {name}. Install it and restart ParanodE."
                )
            # Retain the discovered entry point: multi-call tools can dispatch by argv[0].
            executable = Path(binary).absolute()
            if executable.suffix.lower() in (".bat", ".cmd"):
                raise RuntimeError(
                    f"{name} requires a native executable, not a command script."
                )
            digest = sha256()
            with executable.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            self.tools[name] = {
                "path": str(executable),
                "sha256": digest.hexdigest(),
                "version": None,
            }
            if VERSIONS[name]:
                lines = self.run(name, VERSIONS[name], timeout=10)
                self.tools[name]["version"] = next(
                    (line for line in lines if line.strip()), None
                )

    def run(self, name, *arguments, timeout=30):
        argv = [self.tools[name]["path"], *arguments]
        self.commands.append([name, *arguments])
        lines = deque(maxlen=80)
        first = None

        def append(line):
            nonlocal first
            if first is None and line.strip():
                first = line[:800]
            lines.append(line[:800])
            self.log(line)

        status = tool_process.run(
            argv, append, cwd=self.work, cancel=self.cancel, timeout=timeout
        )
        if status != 0:
            raise RuntimeError(
                f"{name} exited with status {status}. "
                + " ".join(list(lines)[-4:])[:800]
            )
        return ([first] if first else []) + list(lines)


def verify_samples(design, frames, waveform):
    samples = logic.simulate(design, frames)
    for key, signal in waveform["signals"].items():
        changes = iter(signal["changes"])
        value, following = None, next(changes, None)
        for sample in samples:
            while following and following[0] <= sample["at_ns"] * 10**6:
                value = following[1]
                following = next(changes, None)
            expected = f"{sample['values'][key]:0{signal['width']}b}"
            if value != expected:
                raise RuntimeError(
                    f"HDL waveform disagrees with {key} at {sample['at_ns']} ns."
                )


def execute(operation, arguments, prepared, log=lambda _: None, cancel=None):
    if not isinstance(operation, str) or operation not in OPERATIONS:
        raise ValueError("Unsupported HDL tool operation.")
    design, generated, auxiliary = prepared
    with tempfile.TemporaryDirectory(prefix="paos-hdl-") as folder:
        work = Path(folder)
        language = generated["language"]
        suffix = {"verilog": "v", "systemverilog": "sv", "vhdl": "vhd"}[language]
        source_name, bench_name = f"design.{suffix}", f"tb.{suffix}"
        (work / source_name).write_bytes(generated["source"].encode("ascii"))
        evidence = {**generated, "scope": operation, "arguments": arguments}
        if operation == "digital-simulate":
            backend, duration = arguments["backend"], arguments["duration_ns"]
            tool = Toolchain(BACKENDS[backend], work, log, cancel)
            bench = hdl.testbench(design, auxiliary, duration, language)
            (work / bench_name).write_bytes(bench.encode("ascii"))
            if backend == "icarus":
                standard = "-g2012" if language == "systemverilog" else "-g2005"
                tool.run(
                    "iverilog",
                    standard,
                    "-s",
                    "pa_tb",
                    "-o",
                    "simulation.vvp",
                    source_name,
                    bench_name,
                )
                tool.run("vvp", "-N", "simulation.vvp")
            elif backend == "ghdl":
                tool.run("ghdl", "-a", "--std=08", source_name, bench_name)
                tool.run("ghdl", "-e", "--std=08", "pa_tb")
                tool.run("ghdl", "-r", "--std=08", "pa_tb", "--vcd=trace.vcd")
            else:
                standard = "1800-2012" if language == "systemverilog" else "1364-2005"
                tool.run(
                    "verilator",
                    "--binary",
                    "--timing",
                    "--trace",
                    "--top-module",
                    "pa_tb",
                    "--language",
                    standard,
                    "-j",
                    "1",
                    source_name,
                    bench_name,
                    timeout=120,
                )
                simulation = work / "obj_dir" / "Vpa_tb"
                if not simulation.is_file():
                    simulation = simulation.with_suffix(".exe")
                if not simulation.is_file() or simulation.is_symlink():
                    raise RuntimeError(
                        "Verilator did not produce a simulator executable."
                    )
                tool.tools["simulation"] = {
                    "path": str(simulation),
                    "sha256": sha256(simulation.read_bytes()).hexdigest(),
                }
                tool.run("simulation")
            trace = read_artifact(work, "trace.vcd", VCD_LIMIT)
            vcd = trace.decode("ascii")
            waveform = parse_vcd(vcd, design, duration)
            verify_samples(design, auxiliary, waveform)
            evidence.update(
                testbench=bench,
                testbench_sha256=hdl.checksum(bench),
                waveform=waveform,
                vcd=vcd,
                vcd_sha256=sha256(trace).hexdigest(),
                signal_origin="simulated",
            )
        else:
            fpga = operation == "fpga-build"
            tool = Toolchain(
                ("yosys", "nextpnr-ice40", "icepack") if fpga else ("yosys",),
                work,
                log,
                cancel,
            )
            script = (
                "synth_ice40 -top pa_design -json netlist.json"
                if fpga
                else "synth -top pa_design; check -assert; write_json netlist.json"
            )
            tool.run(
                "yosys",
                "-Q",
                "-p",
                f"read_verilog {source_name}; {script}",
                timeout=120,
            )
            netlist = read_artifact(work, "netlist.json", NETLIST_LIMIT)
            cells = json.loads(netlist)["modules"]["pa_design"]["cells"]
            evidence.update(
                cell_count=len(cells),
                netlist=netlist.decode("utf-8"),
                netlist_sha256=sha256(netlist).hexdigest(),
            )
            if fpga:
                (work / "pins.pcf").write_bytes(auxiliary.encode("ascii"))
                tool.run(
                    "nextpnr-ice40",
                    "--up5k",
                    "--package",
                    "sg48",
                    "--threads",
                    "1",
                    "--json",
                    "netlist.json",
                    "--pcf",
                    "pins.pcf",
                    "--asc",
                    "design.asc",
                    timeout=120,
                )
                routed = read_artifact(work, "design.asc", NETLIST_LIMIT)
                tool.run("icepack", "design.asc", "design.bin")
                bitstream = read_artifact(work, "design.bin", 256 * 1024)
                evidence.update(
                    target=TARGET,
                    constraints=auxiliary,
                    constraints_sha256=hdl.checksum(auxiliary),
                    routed_sha256=sha256(routed).hexdigest(),
                    bitstream=base64.b64encode(bitstream).decode("ascii"),
                    bitstream_sha256=sha256(bitstream).hexdigest(),
                    physical_acceptance="NOT_VERIFIED",
                )
        return {**evidence, "tools": tool.tools, "commands": tool.commands}


def deployment_preflight(result, arguments, snapshot):
    logic.fields(
        arguments, "result_id target bitstream_sha256", "FPGA deployment preflight"
    )
    if result["stale"] or result["revision"] != snapshot.revision:
        raise ValueError(
            "Build an FPGA bitstream from the exact current revision before deployment."
        )
    evidence = result["evidence"]
    if (
        result["kind"] != "digital"
        or evidence.get("scope") != "fpga-build"
        or arguments["target"] != TARGET
        or evidence.get("target") != TARGET
    ):
        raise ValueError("The FPGA artifact and selected target are incompatible.")
    checksum = evidence.get("bitstream_sha256")
    encoded = evidence.get("bitstream")
    if (
        not isinstance(encoded, str)
        or not encoded
        or arguments["bitstream_sha256"] != checksum
    ):
        raise ValueError("FPGA bitstream integrity check failed.")
    try:
        bitstream = base64.b64decode(encoded, validate=True)
    except ValueError as error:
        raise ValueError("FPGA bitstream integrity check failed.") from error
    if sha256(bitstream).hexdigest() != checksum:
        raise ValueError("FPGA bitstream integrity check failed.")
    return {
        "scope": "fpga-deployment-preflight",
        "build_result_id": arguments["result_id"],
        "target": TARGET,
        "bitstream_sha256": checksum,
        "status": "BLOCKED",
        "reason": PROGRAMMING_BLOCKER,
        "physical_acceptance": "NOT_VERIFIED",
    }


def deployment_gate(result, arguments, snapshot):
    logic.fields(
        arguments, "result_id target bitstream_sha256 confirmed", "FPGA deployment"
    )
    if arguments["confirmed"] is not True:
        raise ValueError("FPGA deployment requires explicit programming confirmation.")
    preflight = deployment_preflight(
        result,
        {key: value for key, value in arguments.items() if key != "confirmed"},
        snapshot,
    )
    raise RuntimeError(preflight["reason"])
