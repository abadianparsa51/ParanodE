"""Bounded local debug and logic-analyzer adapters for native PEE jobs."""

from collections import deque
import configparser
from decimal import Decimal
from io import BytesIO
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from zipfile import ZipFile

from . import ide, storage, tool_process

TOOLS = {
    "clangd": "compilation-database-check",
    "cppcheck": "translation-unit-analysis",
    "clang-format": "format-preview",
    "arduino-cli": "generated-esp32-devkit-build",
    "idf.py": None,
    "cmake": None,
    "ninja": None,
    "make": None,
    "avr-gcc": None,
    "arm-none-eabi-gcc": None,
    "riscv32-esp-elf-gcc": None,
    "riscv64-unknown-elf-gcc": None,
    "esptool": None,
    "avrdude": None,
    "dfu-util": None,
    "gdb": "read-only-symbol-inspection",
    "openocd": None,
    "pyocd": None,
    "sigrok-cli": "fx2lafw-capture-and-decode",
    "pulseview": None,
}
XTENSA = {
    "esp32-devkit": "xtensa-esp32",
    "esp32-cam": "xtensa-esp32",
    "esp32-s3-mini": "xtensa-esp32s3",
}
DECODERS = {
    "uart": ("rx",),
    "i2c": ("scl", "sda"),
    "spi": ("clk", "mosi", "miso", "cs"),
}


def compiler_tool(board, suffix):
    architecture = XTENSA.get(board)
    if architecture is None:
        return None
    package = "toolchain-" + architecture
    executable = architecture + "-elf-" + suffix
    packages = os.environ.get("PLATFORMIO_PACKAGES_DIR")
    root = Path(os.environ.get("PLATFORMIO_CORE_DIR", Path.home() / ".platformio"))
    location = (Path(packages) if packages else root / "packages") / package / "bin"
    return shutil.which(executable, path=str(location)) or shutil.which(executable)


def capabilities(board):
    try:
        pio = version("platformio")
    except PackageNotFoundError:
        pio = None
    tools = {
        name: {"path": shutil.which(name), "adapter": adapter}
        for name, adapter in TOOLS.items()
    }
    tools["gcc-cross"] = {
        "path": compiler_tool(board, "gcc"),
        "adapter": "platformio-board-package",
    }
    tools["gdb"]["path"] = compiler_tool(board, "gdb") or tools["gdb"]["path"]
    tools["platformio"] = {"version": pio, "adapter": "firmware-build"}
    tools["esptool"]["adapter"] = "existing-platformio-deployment"
    return {
        "board": board,
        "tools": tools,
        "hardware": {
            "debug": {
                "transport": "JTAG" if board in XTENSA else None,
                "backend": "operator-managed GDB server",
                "state": "NOT_VERIFIED",
            },
            "acquisition": {
                "driver": "fx2lafw",
                "decoders": list(DECODERS),
                "state": "NOT_VERIFIED",
            },
        },
    }


def freeze(engine, snapshot, operation, args):
    origin = {
        "project_id": snapshot.id,
        "revision": snapshot.revision,
        "semantic_hash": snapshot.semantic_hash,
    }
    board = snapshot.model["hardware"]["board"]
    if operation in ("debug-symbol", "debug-inspect"):
        required = (
            {"artifact", "symbol"}
            if operation == "debug-symbol"
            else {"artifact", "confirmed", "port", "address", "bytes", "breakpoint"}
        )
        engine.fields(args, required)
        artifact = args["artifact"]
        if not isinstance(artifact, str) or not re.fullmatch(r"[a-f0-9]{32}", artifact):
            raise ValueError("Select a published native build artifact.")
        recorded = engine.db.execute(
            "SELECT evidence FROM engineering_results WHERE project_id=? AND revision=? AND kind='build' "
            "AND json_extract(evidence,'$.artifact')=?",
            (snapshot.id, snapshot.revision, artifact),
        ).fetchone()
        if not recorded:
            raise ValueError(
                "Select an accepted build artifact for this source revision."
            )
        draft_revision = json.loads(recorded[0]).get("source_revision")
        if (
            draft_revision is not None
            and ide.snapshot(engine.db, snapshot.id)["revision"] != draft_revision
        ):
            raise ValueError("The ELF belongs to an older saved user source revision.")
        symbol = args.get("symbol", args.get("breakpoint"))
        if symbol is not None and (
            not isinstance(symbol, str)
            or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,80}", symbol)
        ):
            raise ValueError("Choose an unqualified C/C++ symbol.")
        if operation == "debug-symbol" and symbol is None:
            raise ValueError("Choose a symbol to inspect.")
        if operation == "debug-inspect":
            checks = engine.validator(engine.projection(snapshot))
            if (
                args["confirmed"] is not True
                or not checks["deployable"]
                or checks["errors"]
            ):
                raise ValueError(
                    "Review wiring and explicitly confirm that the target may halt."
                )
            # The operator owns the connected probe and local server configuration.
            if (
                str(args["port"]) != os.environ.get("PAOS_DEBUG_PORT")
                or type(args["port"]) is not int
                or not 1024 <= args["port"] <= 65535
            ):
                raise ValueError(
                    "Choose the local GDB server port configured by the operator."
                )
            if (
                type(args["address"]) is not int
                or not 0 <= args["address"] <= 0xFFFFFFFF
            ):
                raise ValueError("Choose a readable 32-bit target address.")
            if (
                type(args["bytes"]) is not int
                or not 1 <= args["bytes"] <= 64
                or args["address"] + args["bytes"] > 2**32
            ):
                raise ValueError(
                    "Memory inspection supports 1 to 64 bytes within the address space."
                )
        return board, origin, dict(args)
    if operation == "tool-probe":
        engine.fields(args, {"tool"})
        if not isinstance(args["tool"], str) or args["tool"] not in TOOLS | {
            "platformio": None,
            "gcc-cross": None,
        }:
            raise ValueError("Choose a supported tool to probe.")
        return board, origin, dict(args)
    if operation == "instrument-scan":
        engine.fields(args, set())
        return board, origin, {}
    engine.fields(
        args,
        {"confirmed", "connection", "sample_rate", "samples", "decoder", "channels"},
    )
    checks = engine.validator(engine.projection(snapshot))
    if args["confirmed"] is not True or checks["errors"] or not checks["deployable"]:
        raise ValueError(
            "Verify analyzer voltage limits, common ground and circuit wiring before acquisition."
        )
    if not isinstance(args["connection"], str) or not re.fullmatch(
        r"[0-9]{1,3}\.[0-9]{1,3}", args["connection"]
    ):
        raise ValueError("Choose a USB bus.address from the analyzer scan.")
    if type(args["samples"]) is not int or not 1 <= args["samples"] <= 200_000:
        raise ValueError("Acquisition supports 1 to 200000 samples per capture.")
    if type(args["sample_rate"]) is not int or args["sample_rate"] not in (
        100_000,
        500_000,
        1_000_000,
        2_000_000,
        4_000_000,
        8_000_000,
        12_000_000,
        24_000_000,
    ):
        raise ValueError("Choose a supported FX2 sample rate.")
    decoder, channels = args["decoder"], args["channels"]
    if (
        (
            decoder is not None
            and (not isinstance(decoder, str) or decoder not in DECODERS)
        )
        or not isinstance(channels, dict)
        or set(channels) != set(DECODERS.get(decoder, ()))
        or any(
            type(value) is not int or not 0 <= value <= 7 for value in channels.values()
        )
        or len(set(channels.values())) != len(channels)
    ):
        raise ValueError(
            "Choose unique channels 0 through 7 for the selected protocol."
        )
    return board, origin, dict(args)


def run_command(command, log, cancel, timeout=30, cwd=None):
    records = deque(maxlen=80)

    def capture(line):
        records.append(line[:500])
        log(line)

    status = tool_process.run(command, capture, cancel=cancel, timeout=timeout, cwd=cwd)
    if status:
        raise RuntimeError(f"{Path(command[0]).name} exited with status {status}.")
    return list(records)


def probe(inputs, log, cancel):
    board, _, args = inputs
    tool = args["tool"]
    info = capabilities(board)["tools"][tool]
    if tool == "platformio":
        if not info["version"]:
            raise RuntimeError("PlatformIO Core is unavailable on this host.")
        import sys

        command = [sys.executable, "-m", "platformio", "--version"]
    else:
        if not info["path"]:
            raise RuntimeError(f"{tool} is unavailable on this host.")
        command = [
            info["path"],
            "version" if tool in ("arduino-cli", "esptool") else "--version",
        ]
    return {
        "tool": tool,
        "capability": info,
        "output": run_command(command, log, cancel, timeout=15),
    }


def logic_summary(payload, requested_limit):
    """Read the actual FX2 sample count and preview from a bounded SRZIP v2 stream."""
    with ZipFile(BytesIO(payload)) as archive:
        metadata = configparser.ConfigParser(interpolation=None)
        if (
            archive.getinfo("version").file_size > 16
            or archive.read("version").strip() != b"2"
        ):
            raise ValueError("Unsupported sigrok session version.")
        if archive.getinfo("metadata").file_size > 16_384:
            raise ValueError("The capture metadata exceeds the configured limit.")
        metadata.read_string(archive.read("metadata").decode("ascii"))
        device = metadata["device 1"]
        if (
            device["capturefile"] != "logic-1"
            or device.getint("unitsize") != 1
            or device.getint("total probes") != 8
        ):
            raise ValueError(
                "The capture does not contain one eight-channel FX2 logic stream."
            )
        rate = re.fullmatch(
            r"(\d+(?:\.\d+)?)\s*(Hz|kHz|MHz)", device["samplerate"], re.IGNORECASE
        )
        if not rate:
            raise ValueError("The capture does not specify a recognized sample rate.")
        hz = (
            Decimal(rate[1]) * {"hz": 1, "khz": 1000, "mhz": 1_000_000}[rate[2].lower()]
        )
        if hz != int(hz) or not 1 <= hz <= 24_000_000:
            raise ValueError("The recorded sample rate is out of range.")
        chunks = [
            item
            for item in archive.infolist()
            if re.fullmatch(r"logic-1(?:-\d+)?", item.filename)
        ]
        chunks.sort(
            key=lambda item: int(item.filename[8:]) if len(item.filename) > 7 else 0
        )
        expected = (
            ["logic-1"]
            if len(chunks) == 1 and chunks[0].filename == "logic-1"
            else [f"logic-1-{index}" for index in range(1, len(chunks) + 1)]
        )
        total = sum(item.file_size for item in chunks)
        if [
            item.filename for item in chunks
        ] != expected or not 0 < total <= requested_limit:
            raise ValueError(
                "The capture sample chunks are incomplete or exceed the requested limit."
            )
        samples = b"".join(archive.read(item) for item in chunks)
    transitions = [0] * 8
    for before, after in zip(samples, samples[1:]):
        changed = before ^ after
        for bit in range(8):
            transitions[bit] += (changed >> bit) & 1
    return {
        "samples": len(samples),
        "sample_rate_hz": int(hz),
        "preview": list(samples[:256]),
        "channels": [
            device.get(f"probe{index + 1}", f"D{index}") for index in range(8)
        ],
        "edges_per_channel": transitions,
    }


def debug(data, operation, inputs, log, cancel):
    board, origin, args = inputs
    folder = data / "artifacts"
    manifest = json.loads(
        (folder / (args["artifact"] + ".json")).read_text(encoding="utf-8")
    )
    if manifest.get("origin") != origin or manifest.get("board") != board:
        raise ValueError(
            "The symbols do not belong to this board and project source revision."
        )
    symbols = manifest.get("symbols", {})
    checksum = symbols.get("sha256", "")
    if not re.fullmatch(r"[a-f0-9]{64}", checksum):
        raise ValueError("The artifact has no valid ELF symbols.")
    payload = (folder / (checksum + ".elf")).read_bytes()
    if sha256(payload).hexdigest() != checksum or len(payload) != symbols.get("bytes"):
        raise ValueError("The stored ELF failed its integrity check.")
    cross_gdb = compiler_tool(board, "gdb")
    binary = cross_gdb or shutil.which("gdb")
    if not binary:
        raise RuntimeError("No compatible GDB executable was found.")
    with tempfile.TemporaryDirectory(prefix="paos-debug-") as directory:
        elf = Path(directory) / "firmware.elf"
        elf.write_bytes(payload)
        command = (
            [
                binary,
                "-nx",
                "-batch",
                "-iex",
                "set auto-load off",
                "-iex",
                "set debuginfod enabled off",
            ]
            if not cross_gdb
            else [binary, "-nx", "-batch", "-iex", "set auto-load off"]
        )
        command.extend(["-ex", "set confirm off", str(elf)])
        if operation == "debug-symbol":
            command.extend(["-ex", "info address " + args["symbol"]])
        else:
            actions = []
            if args["breakpoint"]:
                actions.extend(["hbreak " + args["breakpoint"], "continue"])
            actions.extend(
                ["info registers", f"x/{args['bytes']}bx 0x{args['address']:x}"]
            )
            # Put all target commands in one guarded block so a mismatch cannot fall
            # through to a later command even if GDB continues parsing CLI options.
            commands = [
                "import gdb",
                f"gdb.execute('target remote 127.0.0.1:{args['port']}')",
                "try:",
                "    result = gdb.execute('compare-sections .flash.text', to_string=True)",
                "    print(result)",
                "    if 'matched' not in result.lower() or 'mis-matched' in result.lower() or 'warning' in result.lower():",
                "        raise gdb.GdbError('Target flash does not match the verified build ELF')",
                f"    for command in {actions!r}:",
                "        gdb.execute(command)",
                "finally:",
                "    try:",
                "        gdb.execute('delete breakpoints')",
                "    finally:",
                "        gdb.execute('detach')",
            ]
            command.extend(["-ex", "python exec(" + repr("\n".join(commands)) + ")"])
        env_path = Path(directory)
        output = run_command(command, log, cancel, cwd=env_path)
    return {
        "tool": "gdb",
        "operation": operation,
        "elf_sha256": checksum,
        "output": output,
        "signal_origin": (
            "compiled-symbols" if operation == "debug-symbol" else "connected-target"
        ),
        "physical_acceptance": "NOT_VERIFIED",
    }


def instrument(data, job, inputs, log, cancel):
    _, _, args = inputs
    binary = shutil.which("sigrok-cli")
    if not binary:
        raise RuntimeError("sigrok-cli is unavailable on this host.")
    if job["operation"] == "instrument-scan":
        output = run_command([binary, "--driver", "fx2lafw", "--scan"], log, cancel)
        return {
            "tool": "sigrok-cli",
            "scan": output,
            "physical_acceptance": "NOT_VERIFIED",
        }
    with tempfile.TemporaryDirectory(prefix="paos-sigrok-") as directory:
        capture = Path(directory) / "capture.sr"
        run_command(
            [
                binary,
                "--driver",
                "fx2lafw:conn=" + args["connection"],
                "--config",
                "samplerate=" + str(args["sample_rate"]),
                "--samples",
                str(args["samples"]),
                "--output-format",
                "srzip",
                "--output-file",
                str(capture),
            ],
            log,
            cancel,
        )
        size = capture.stat().st_size
        if not 0 < size <= 4_000_000:
            raise RuntimeError(
                "The logic capture is missing or exceeded the allowed file size."
            )
        payload = capture.read_bytes()
        waveform = logic_summary(payload, args["samples"])
        if (
            waveform["samples"] != args["samples"]
            or waveform["sample_rate_hz"] != args["sample_rate"]
        ):
            raise RuntimeError(
                "Measured count or sample rate differs from the requested acquisition."
            )
        annotations = []
        if args["decoder"]:
            pins = {
                key: waveform["channels"][value]
                for key, value in args["channels"].items()
            }
            if any(
                not re.fullmatch(r"[A-Za-z0-9_+-]{1,16}", name)
                for name in pins.values()
            ):
                raise ValueError(
                    "The connected analyzer returned invalid decoder channel names."
                )
            bindings = "".join(f":{key}={value}" for key, value in pins.items())
            annotations = run_command(
                [
                    binary,
                    "--input-file",
                    str(capture),
                    "-P",
                    args["decoder"] + bindings,
                    "--protocol-decoder-samplenum",
                ],
                log,
                cancel,
            )
    tool_process.check_cancel(cancel)
    checksum = sha256(payload).hexdigest()
    artifact = data / "artifacts" / (checksum + ".sr")
    storage.atomic_write(artifact, payload)
    return {
        "tool": "sigrok-cli",
        "driver": "fx2lafw",
        "connection": args["connection"],
        "waveform": waveform,
        "signal_origin": "measured",
        "decoder": args["decoder"],
        "channels": args["channels"],
        "annotations_tail": annotations,
        "capture": {"file": artifact.name, "sha256": checksum, "bytes": size},
        "physical_acceptance": "NOT_VERIFIED",
    }
