"""Compose versioned user sources with the protected hardware/runtime contract."""

import json
import re
import shutil
import sys
import time
from hashlib import sha256
from pathlib import Path

from . import ide, storage, tool_process
from .offline import build_environment, preflight
from .project import content_digest, firmware

MODES = ("no-code", "hybrid", "expert")
LIBRARY = re.compile(r"[A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_. -]{0,79}")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?")
HEADER = """#pragma once
// The runtime owns board initialization, serial verification and bounded module I/O.
void paosBegin();
void paosPoll();
float paosValue(const char *module);
bool paosSet(const char *module, float value);
bool paosRelease(const char *module);
void paosUserSetup();
void paosUserLoop();
"""
API = (Path(__file__).resolve().parent / "user-runtime.inc").read_text(encoding="utf-8")
SCAFFOLDS = {
    "hybrid": {
        "path": "user/hooks.cpp",
        "content": "#include <paos-runtime.h>\n\nvoid paosUserSetup() {}\nvoid paosUserLoop() {}\n",
    },
    "expert": {
        "path": "user/main.cpp",
        "content": "#include <Arduino.h>\n#include <paos-runtime.h>\n\nvoid setup() { paosBegin(); }\nvoid loop() { paosPoll(); }\n",
    },
}


def dependencies(files):
    raw = next(
        (f["content"] for f in files if f["path"] == "user/dependencies.json"), None
    )
    if raw is None:
        return []
    try:
        document = json.loads(raw)
    except (ValueError, TypeError) as error:
        raise ValueError("Dependencies must contain valid JSON.") from error
    if (
        not isinstance(document, dict)
        or set(document) != {"libraries"}
        or not isinstance(document["libraries"], list)
        or len(document["libraries"]) > 12
    ):
        raise ValueError(
            "Dependencies require a libraries array with at most 12 pinned registry packages."
        )
    result, names = [], set()
    for item in document["libraries"]:
        if (
            not isinstance(item, dict)
            or set(item) != {"name", "version"}
            or not isinstance(item["name"], str)
            or not LIBRARY.fullmatch(item["name"])
            or not isinstance(item["version"], str)
            or not VERSION.fullmatch(item["version"])
        ):
            raise ValueError(
                "Each dependency needs owner/name and an exact semantic version; URLs, scripts and version ranges are unsupported."
            )
        key = item["name"].casefold()
        if key in names:
            raise ValueError("Duplicate library dependency.")
        names.add(key)
        result.append(dict(item))
    return sorted(result, key=lambda item: item["name"].casefold())


def checked_snapshot(project, mode, snapshot):
    if mode not in ("hybrid", "expert"):
        raise ValueError("Choose Hybrid or Expert for user source builds.")
    if (
        not project.get("id")
        or not isinstance(snapshot, dict)
        or type(snapshot.get("revision")) is not int
        or snapshot["revision"] < 1
    ):
        raise ValueError(
            "Save the project and a source revision before building user firmware."
        )
    files = ide.checked_files(snapshot.get("files"))
    compiled = [f for f in files if Path(f["path"]).suffix in (".c", ".cc", ".cpp")]
    if not compiled:
        raise ValueError("The selected source revision has no C/C++ translation units.")
    if mode == "expert" and not any(f["path"] == "user/main.cpp" for f in files):
        raise ValueError(
            "Expert mode requires user/main.cpp with setup() and loop(); use the protected paosBegin()/paosPoll() contract for verified serial operation."
        )
    if mode == "hybrid" and any(f["path"] == "user/main.cpp" for f in files):
        raise ValueError(
            "Hybrid retains generated setup()/loop(); use user/hooks.cpp or choose Expert mode."
        )
    return files, dependencies(files)


def prepare(project, mode, snapshot, dependency_lock=None):
    files, requested = checked_snapshot(project, mode, snapshot)
    options = {
        "mode": mode,
        "api": API,
        "setup": "paosUserSetup();",
        "loop": "paosUserLoop();",
        "outputs": (
            "for(size_t i=0;i<driverCount;++i){enabled[i]=userEnabled[i];values[i]=userValues[i];}"
            if mode == "expert"
            else "for(size_t i=0;i<driverCount;++i)if(userEnabled[i]){enabled[i]=true;values[i]=userValues[i];}"
        ),
        "identity": {
            "contract": 1,
            "files": files,
            "dependencies": dependency_lock or [],
            "requested": requested,
        },
    }
    effective = {**project, "rules": []} if mode == "expert" else project
    generated = firmware(effective, options)
    source = generated["source"]
    if mode == "expert":
        source = source.replace("void setup() {", "void paosBegin() {").replace(
            "void loop() {", "void paosPoll() {"
        )
    runtime_path = "src/paos-runtime.cpp" if mode == "expert" else "src/main.cpp"
    build_files = [
        {"path": runtime_path, "content": source},
        {"path": "include/paos-runtime.h", "content": HEADER},
        {"path": "platformio.ini", "content": generated["ini"]},
    ]
    ignored = []
    for file in files:
        if Path(file["path"]).suffix not in (".c", ".cc", ".cpp", ".h", ".hpp"):
            if file["path"] != "user/dependencies.json":
                ignored.append(file["path"])
            continue
        target = (
            "src/main.cpp"
            if mode == "expert" and file["path"] == "user/main.cpp"
            else "src/" + file["path"]
        )
        build_files.append({"path": target, "content": file["content"]})
    generated.update(
        source=source,
        build_files=build_files,
        source_revision=snapshot["revision"],
        requested_libraries=requested,
        dependency_lock=dependency_lock or [],
        ignored_files=ignored,
    )
    generated["composition_sha256"] = content_digest(build_files)
    return generated


def write_build(generated, folder):
    folder = Path(folder).resolve()
    expected = {file["path"] for file in generated["build_files"]}
    for root in ("src", "include"):
        for existing in (folder / root).rglob("*"):
            if existing.is_symlink() or not existing.resolve().is_relative_to(folder):
                raise ValueError(
                    "Build source paths cannot escape the isolated build workspace."
                )
            if (
                existing.is_file()
                and existing.relative_to(folder).as_posix() not in expected
            ):
                raise ValueError(
                    "Unexpected source files in the isolated build cache; restore the generated workspace before building."
                )
    for file in generated["build_files"]:
        target = folder / file["path"]
        if target.is_symlink() or not target.resolve().is_relative_to(folder):
            raise ValueError(
                "Build source paths cannot escape the isolated build workspace."
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        content = file["content"].encode("utf-8")
        if not target.is_file() or target.read_bytes() != content:
            storage.atomic_write(target, content)


def diagnostics(lines):
    """Extract real GCC diagnostics without synthesizing successful compiler results."""
    result = []
    pattern = re.compile(
        r"^(.*?):(\d+)(?::(\d+))?:\s*(fatal error|error|warning|note|style|performance|portability|information):\s*(.*)$"
    )
    for line in lines:
        match = pattern.match(line.strip())
        if match:
            result.append(
                {
                    "path": match[1].replace("\\", "/"),
                    "line": int(match[2]),
                    "column": int(match[3]) if match[3] else None,
                    "severity": match[4],
                    "message": match[5],
                }
            )
    return result[-100:]


def run_platformio(folder, *args, log, cancel=None, run_info=None):
    env = build_environment()
    if env.get("PAOS_HOST_PROFILE") == "rpi3bplus":
        from .host_platform import inspect

        minimum_free = int(env.get("PAOS_MIN_FREE_BYTES", "536870912"))
        if shutil.disk_usage(folder).free < minimum_free:
            raise RuntimeError(
                "Insufficient free workspace storage for an appliance build."
            )
        mode = Path("/etc/pa-os/session-mode")
        desktop = mode.is_file() and mode.read_text().strip() == "desktop"
        available = inspect(data=Path(folder)).get("available_memory_bytes")
        if available is not None and available < (512 if desktop else 256) * 1024**2:
            raise RuntimeError(
                "Insufficient available RAM for a firmware build. Switch to headless mode and retry."
            )
    preflight(folder, env)
    packages = {}
    memory = {}
    reading_packages = False
    command = [sys.executable, "-m", "platformio", "run", "--jobs", "1", *args]
    timeout = 600
    if (
        env.get("PAOS_HOST_PROFILE") == "rpi3bplus"
        or env.get("PAOS_TEST_BUILD_SANDBOX") == "1"
    ):
        from .build_sandbox import command as sandbox_command

        command = sandbox_command(command, folder, env)
        setting = "PAOS_UPLOAD_TIMEOUT" if "upload" in args else "PAOS_BUILD_TIMEOUT"
        timeout = int(env.get(setting, "180" if "upload" in args else "1800"))

    def output(line):
        nonlocal reading_packages
        if not line.strip():
            return
        log(line)
        if line.strip() == "PACKAGES:":
            reading_packages = True
        elif reading_packages:
            match = re.fullmatch(r"\s*- ([\w.-]+) @ (.+)", line)
            if match:
                packages[match[1]] = match[2]
            else:
                reading_packages = False
        match = re.search(r"(RAM|Flash):.*used (\d+) bytes from (\d+) bytes", line)
        if match:
            memory[match[1].lower()] = {
                "used_bytes": int(match[2]),
                "capacity_bytes": int(match[3]),
            }

    if tool_process.run(
        command, output, cwd=folder, env=env, cancel=cancel, timeout=timeout
    ):
        raise RuntimeError("PlatformIO failed. See the build or upload log.")
    if run_info is not None:
        from importlib.metadata import version

        run_info.update(tool="platformio", version=version("platformio"), memory=memory)
    return packages


def store_build(
    data, identifier, project, generated, directory, packages=None, origin=None
):
    artifacts = data / "artifacts"
    artifacts.mkdir(exist_ok=True)
    images = {}
    for name in ("firmware.bin", "bootloader.bin", "partitions.bin"):
        payload = (directory / name).read_bytes()
        checksum = sha256(payload).hexdigest()
        destination = artifacts / f"{checksum}.bin"
        if (
            not destination.is_file()
            or sha256(destination.read_bytes()).hexdigest() != checksum
        ):
            storage.atomic_write(destination, payload)
        images[name] = {"sha256": checksum, "bytes": len(payload)}
    manifest = {
        "schema": 1,
        "id": identifier,
        "board": project["board"],
        "project_id": project.get("id"),
        "created_ms": time.time_ns() // 1_000_000,
        "topology": generated["topology"],
        "revision": generated["revision"],
        "composition_sha256": generated.get(
            "composition_sha256",
            content_digest([generated["ini"], generated["source"]]),
        ),
        "source_mode": generated.get("source_mode", "no-code"),
        "source_identity": generated.get("source_identity"),
        "source_revision": generated.get("source_revision"),
        "libraries": generated.get("dependency_lock"),
        "platform": generated["platform"],
        "packages": generated["packages"],
        "images": images,
        "toolPackages": packages or {},
    }
    if origin is not None:
        payload = (directory / "firmware.elf").read_bytes()
        if not payload.startswith(b"\x7fELF"):
            raise ValueError("PlatformIO did not emit an ELF artifact.")
        checksum = sha256(payload).hexdigest()
        destination = artifacts / f"{checksum}.elf"
        if (
            not destination.is_file()
            or sha256(destination.read_bytes()).hexdigest() != checksum
        ):
            storage.atomic_write(destination, payload)
        manifest.update(
            origin=origin, symbols={"sha256": checksum, "bytes": len(payload)}
        )
    storage.atomic_write(
        artifacts / f"{identifier}.json", json.dumps(manifest, indent=2).encode()
    )
    return manifest
