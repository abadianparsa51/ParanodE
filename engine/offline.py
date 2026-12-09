"""Prepare and verify the PlatformIO cache shipped in PA OS."""

import argparse
import configparser
import hashlib
import importlib.metadata
import json
import os
import platform
import socket
import subprocess
import sys
import tempfile
from time import perf_counter
from pathlib import Path

from .project import BOARDS, PLATFORM, new_project, write_firmware

MANIFEST = "paos-offline-lock.json"
COMMON = ("framework-arduinoespressif32", "tool-esptoolpy", "tool-scons")
TOOLCHAINS = {
    "esp32-devkit": ("toolchain-xtensa-esp32",),
    "esp32-cam": ("toolchain-xtensa-esp32",),
    "esp32-s3-mini": (
        "toolchain-xtensa-esp32s3",
        "toolchain-riscv32-esp",
    ),
    "esp32-c6-devkitc-1": (
        "toolchain-riscv32-esp",
        "framework-arduinoespressif32-esp32c6-libs",
    ),
}
BOARD_PLATFORMS = {board_id: board["platform"] for board_id, board in BOARDS.items()}

SUPPORTED_PLATFORMS = frozenset(BOARD_PLATFORMS.values())
PACKAGE_FILES = {
    "framework-arduinoespressif32": "cores/esp32/Arduino.h",
    "tool-esptoolpy": "esptool.py",
    "tool-scons": "scons.py",
    "toolchain-xtensa-esp32": "bin/xtensa-esp32-elf-g++",
    "toolchain-xtensa-esp32s3": "bin/xtensa-esp32s3-elf-g++",
    "toolchain-riscv32-esp": "bin/riscv32-esp-elf-g++",
}


def platform_for_board(board_id):
    if board_id not in BOARD_PLATFORMS:
        raise ValueError(f"Unsupported board profile: {board_id}")

    return BOARD_PLATFORMS[board_id]


def build_environment(source=None):
    env = dict(os.environ if source is None else source)
    env.update(PLATFORMIO_SETTING_ENABLE_TELEMETRY="no", PLATFORMIO_NO_ANSI="1")
    if env.get("PAOS_OFFLINE") == "1":
        root = cache_root(env)
        # PlatformIO 6.1 checks every run at zero. Keep the offline cache beyond its check window.
        env.update(
            PLATFORMIO_SETTING_CHECK_PLATFORMIO_INTERVAL="365000",
            PLATFORMIO_SETTING_CHECK_PRUNE_SYSTEM_THRESHOLD="0",
            PLATFORMIO_CORE_DIR=str(root),
            PLATFORMIO_PLATFORMS_DIR=str(root / "platforms"),
            PLATFORMIO_PACKAGES_DIR=str(root / "packages"),
        )
    return env


def cache_root(env):
    path = env.get("PLATFORMIO_CORE_DIR")
    if not path:
        raise RuntimeError(
            "PA OS offline builds require PLATFORMIO_CORE_DIR to point to a seeded cache."
        )
    return Path(path).resolve()


def metadata_version(directory, name, required_file):
    try:
        metadata = json.loads((directory / ".piopm").read_text(encoding="utf-8"))
        if (
            metadata["name"] == name
            and isinstance(metadata["version"], str)
            and (directory / required_file).is_file()
        ):
            return metadata["version"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise RuntimeError(
        f"Offline toolchain is missing or incomplete: {name} ({directory})."
    )


def package_version(root, name):
    marker = PACKAGE_FILES[name]
    if os.name == "nt" and marker.startswith("bin/"):
        marker += ".exe"
    return metadata_version(root / "packages" / name, name, marker)


def platform_version(root):
    name, expected = PLATFORM.split("@", 1)
    found = metadata_version(root / "platforms" / name, name, "platform.py")
    if found != expected:
        raise RuntimeError(
            f"Offline platform {name} requires {expected}; cache contains {found}."
        )
    return found


def create_manifest(root):
    if set(BOARDS) != set(TOOLCHAINS):
        raise RuntimeError(
            "Add offline toolchain requirements for every bundled board profile."
        )
    platform_version(root)
    return {
        "schema": 1,
        "platform": PLATFORM,
        "platformio": importlib.metadata.version("platformio"),
        "host": {"os": platform.system(), "machine": platform.machine()},
        "boards": {
            key: board["pio"]
            for key, board in BOARDS.items()
            if platform_for_board(key) == PLATFORM
        },
        "packages": {name: package_version(root, name) for name in PACKAGE_FILES},
    }


def preflight(folder, env):
    if env.get("PAOS_OFFLINE") != "1":
        return
    root = cache_root(env)
    try:
        manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or manifest["schema"] != 1:
            raise ValueError("unsupported manifest")
        if manifest["host"] != {"os": platform.system(), "machine": platform.machine()}:
            raise RuntimeError(
                "The offline toolchain was prepared for a different host platform."
            )
        if (
            manifest["platformio"] != importlib.metadata.version("platformio")
            or manifest["platform"] != PLATFORM
        ):
            raise RuntimeError(
                "The offline toolchain was prepared for a different PlatformIO release."
            )
        config = configparser.ConfigParser(interpolation=None)
        config.read(Path(folder) / "platformio.ini", encoding="utf-8")
        target = config["env:paos"]["board"]
        board_id = next(
            (key for key, board in BOARDS.items() if board["pio"] == target), None
        )
        if board_id is None or manifest["boards"].get(board_id) != target:
            raise RuntimeError(
                f"Offline firmware build has no bundled board definition for {target}."
            )

        required_platform = platform_for_board(board_id)

        configured_platform = config["env:paos"]["platform"]

        if configured_platform != required_platform:
            raise RuntimeError(
                f"Board {board_id} requires "
                f"{required_platform}, "
                f"but the project uses {configured_platform}."
            )

        if manifest["platform"] != required_platform:
            raise RuntimeError(
                f"The offline cache does not support "
                f"{required_platform} for {board_id}."
            )

        platform_version(root)
        platform_name = PLATFORM.split("@", 1)[0]
        if not (
            root / "platforms" / platform_name / "boards" / f"{target}.json"
        ).is_file():
            raise RuntimeError(
                f"Offline toolchain is missing PlatformIO board definition {target}."
            )
        for name in (*COMMON, *TOOLCHAINS[board_id]):
            if package_version(root, name) != manifest["packages"].get(name):
                raise RuntimeError(
                    f"Offline toolchain version mismatch for {name}. Restore the PA OS toolchain seed."
                )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        configparser.Error,
    ) as error:
        raise RuntimeError(
            f"Offline toolchain metadata or project configuration is unavailable: {error}."
        ) from error


def check_network_isolated():
    if platform.system() != "Linux":
        raise RuntimeError("Network-isolated offline verification requires Linux.")
    external = [name for _, name in socket.if_nameindex() if name != "lo"]
    if external:
        raise RuntimeError(
            f"Offline verification requires a network namespace with only loopback. Found: {', '.join(external)}."
        )


def compile_targets(env):
    results = {}
    targets = {}
    for board_id in BOARDS:
        if platform_for_board(board_id) != PLATFORM:
            continue
        project = new_project("radar" if board_id == "esp32-cam" else "proximity-led")
        project["board"] = board_id
        targets[board_id] = project
    expansion = new_project("button-knob-led")
    expansion["modules"].extend(("neo-6m", "st7735r-adafruit-358"))
    targets["esp32-devkit-expansion"] = expansion
    targets["smart-gps-display"] = new_project("smart-gps-display")
    with tempfile.TemporaryDirectory(prefix="paos-offline-") as directory:
        for fixture, project in targets.items():
            target = Path(directory) / fixture
            write_firmware(project, target)
            preflight(target, env)
            print(f"PA OS firmware target: {fixture}", flush=True)
            start = perf_counter()
            subprocess.run(
                [sys.executable, "-m", "platformio", "run"],
                cwd=target,
                env=env,
                check=True,
            )
            seconds = perf_counter() - start
            image = (target / ".pio" / "build" / "paos" / "firmware.bin").read_bytes()
            results[fixture] = {
                "bytes": len(image),
                "sha256": hashlib.sha256(image).hexdigest(),
                "seconds": round(seconds, 3),
            }
    return results


def write_json(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(contents, stream, indent=2, sort_keys=True)
            stream.write("\n")
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seed", "lock", "verify"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        source = {**os.environ, "PAOS_OFFLINE": "1" if args.action == "verify" else "0"}
        root = cache_root(source)
        env = build_environment(source)
        if args.action == "verify":
            check_network_isolated()
            document = {
                "network": "Linux namespace with loopback only",
                "firmware": compile_targets(env),
            }
        else:
            if args.action == "seed":
                compile_targets(env)
            document = create_manifest(root)
            write_json(root / MANIFEST, document)
        if args.output:
            write_json(args.output, document)
        print(json.dumps(document, sort_keys=True))
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
