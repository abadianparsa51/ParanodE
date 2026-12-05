"""Native firmware compilation and diagnostics from the existing PEE projection."""

import json
import os
import stat
from pathlib import Path
import re
import shutil
import tempfile

from . import ide, ide_build, ide_dependencies, storage, tool_process
from .project import content_digest, firmware


def freeze(engine, snapshot, operation, args):
    if set(args) - {"mode", "source_revision", "path"}:
        raise ValueError("Unexpected firmware job argument.")
    mode = args.get("mode", "no-code")
    if mode not in ide_build.MODES:
        raise ValueError("Choose No-Code, Hybrid or Expert source mode.")
    project = {**engine.projection(snapshot), "id": snapshot.id}
    checks = engine.validator(project)
    if checks["errors"]:
        raise ValueError(" ".join(checks["errors"]))
    draft = None
    if mode != "no-code":
        draft = ide.snapshot(engine.db, snapshot.id)
        if (
            type(args.get("source_revision")) is not int
            or draft["revision"] != args["source_revision"]
        ):
            raise ValueError(
                "The saved source revision changed. Select its current revision."
            )
        ide_build.checked_snapshot(project, mode, draft)
    elif "source_revision" in args:
        raise ValueError("Generated source does not have a user draft revision.")
    if operation == "arduino-build" and (
        project["board"] != "esp32-devkit" or mode != "no-code"
    ):
        raise ValueError(
            "The Arduino CLI adapter supports the generated ESP32 DevKit profile."
        )
    path = args.get("path", "src/main.cpp")
    if operation in ("clangd", "cppcheck", "clang-format"):
        if not isinstance(path, str) or Path(path).suffix not in (".c", ".cc", ".cpp"):
            raise ValueError("Choose a composed C/C++ translation unit.")
    elif "path" in args:
        raise ValueError("Compilation uses all composed source files.")
    return project, mode, draft, path


def build_cache(key):
    temp = Path(tempfile.gettempdir()).resolve()
    root = temp / ("pab" if os.name == "nt" else f"pab-{os.getuid()}")
    root.mkdir(mode=0o700, exist_ok=True)
    metadata = root.lstat()
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or root.resolve() != root
        or (
            os.name != "nt"
            and (metadata.st_uid != os.getuid() or metadata.st_mode & 0o077)
        )
    ):
        raise RuntimeError("The firmware cache must be a private local directory.")
    folder = root / key
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.resolve() != folder:
        raise RuntimeError(
            "The firmware cache location cannot redirect outside its workspace."
        )
    return folder


def execute(data, job, inputs, log, cancel):
    operation = job["operation"]
    project, mode, draft, path = inputs
    generated = firmware(project)
    library_folder = library_lock = None
    if draft is not None:
        _, requested = ide_build.checked_snapshot(project, mode, draft)
        library_folder, library_lock = ide_dependencies.resolve(
            data, requested, log, existing_only=operation != "build", cancel=cancel
        )
        generated = ide_build.prepare(project, mode, draft, library_lock)
    else:
        generated["build_files"] = [
            {"path": "src/main.cpp", "content": generated["source"]},
            {"path": "platformio.ini", "content": generated["ini"]},
        ]
        generated["composition_sha256"] = content_digest(generated["build_files"])
    origin = {key: job[key] for key in ("project_id", "revision", "semantic_hash")}
    source = {
        "source_mode": mode,
        "source_revision": generated.get("source_revision"),
        "source_identity": generated["source_identity"],
        "composition_sha256": generated["composition_sha256"],
    }
    if operation == "arduino-build":
        return arduino_build(data, project, generated, origin, source, log, cancel)
    # A recovered process gets a new cache namespace. An orphan cannot write into its successor's tree.
    key = content_digest(
        [
            str(data),
            job["cache_epoch"],
            project["board"],
            generated["topology"],
            generated["source_identity"] if draft is not None else mode,
        ]
    )
    folder = build_cache(key)
    if shutil.disk_usage(folder).free < 128 * 1024**2:
        raise RuntimeError(
            "The firmware workspace requires at least 128 MiB of free space."
        )
    with storage.file_lock(folder / ".build.lock", "The firmware workspace is busy."):
        ide_build.write_build(generated, folder)
        ide_dependencies.stage(library_folder, folder / "lib", library_lock)
        tool_process.check_cancel(cancel)
        if operation == "build":
            run_info = {}
            packages = ide_build.run_platformio(
                folder, log=log, cancel=cancel, run_info=run_info
            )
            return (
                "build",
                {**source, **run_info},
                (project, generated, folder / ".pio/build/paos", packages, origin),
            )
        if operation == "clean":
            ide_build.run_platformio(
                folder, "--target", "clean", log=log, cancel=cancel
            )
            return "build", {**source, "cleaned": True}, None
        match = next(
            (item for item in generated["build_files"] if item["path"] == path), None
        )
        if match is None:
            raise ValueError(
                "The requested translation unit is absent from the composed source."
            )
        return (
            "diagnostics",
            {**source, **analyze(operation, folder, path, log, cancel)},
            None,
        )


def arduino_build(data, project, generated, origin, source, log, cancel):
    binary = shutil.which("arduino-cli")
    if not binary:
        raise RuntimeError("Arduino CLI is unavailable on this host.")
    target, core_version = "esp32:esp32:esp32", "2.0.17"
    workspace = data / "arduino-build"
    workspace.mkdir(exist_ok=True)
    # This profile stays pinned to ESP32 Arduino 2.x and never installs a core.
    installed = []
    with tempfile.TemporaryDirectory(prefix="paos-arduino-") as directory:
        root = Path(directory)
        status = tool_process.run(
            [binary, "core", "list"],
            installed.append,
            cwd=root,
            cancel=cancel,
            timeout=30,
        )
        if status or not any(
            re.match(r"^esp32:esp32\s+" + re.escape(core_version) + r"\s", row)
            for row in installed
        ):
            raise RuntimeError(
                f"Prepare the installed esp32:esp32 core {core_version} for Arduino CLI."
            )
        sketch = root / "firmware"
        sketch.mkdir()
        (sketch / "firmware.ino").write_text("", encoding="utf-8")
        (sketch / "main.cpp").write_text(generated["source"], encoding="utf-8")
        output = root / "output"
        command = [
            binary,
            "compile",
            "--fqbn",
            target,
            "--jobs",
            "1",
            "--output-dir",
            str(output),
            str(sketch),
        ]
        if tool_process.run(command, log, cwd=root, cancel=cancel, timeout=600):
            raise RuntimeError("Arduino CLI compilation failed. See the job log.")
        tool_process.check_cancel(cancel)
        files = {
            ".bin": "firmware.bin",
            ".bootloader.bin": "bootloader.bin",
            ".partitions.bin": "partitions.bin",
            ".elf": "firmware.elf",
        }
        for suffix, name in files.items():
            storage.atomic_write(
                workspace / name, (output / ("firmware.ino" + suffix)).read_bytes()
            )
    composition = content_digest(
        [generated["source"], {"fqbn": target, "core": core_version}]
    )
    generated.update(
        platform=f"esp32:esp32@{core_version}", composition_sha256=composition
    )
    packages = {"esp32:esp32": core_version}
    return (
        "build",
        {
            **source,
            "tool": "arduino-cli",
            "board_target": target,
            "composition_sha256": composition,
        },
        (project, generated, workspace, packages, origin),
    )


def analyze(tool, folder, path, log, cancel):
    binary = shutil.which(tool)
    if not binary:
        raise RuntimeError(f"{tool} is unavailable on this host.")
    if tool == "clang-format":
        # Explicit preview only. Versioned draft edits still go through their normal save path.
        command = [binary, "--style=LLVM", path]
    else:
        (folder / "compile_commands.json").unlink(missing_ok=True)
        ide_build.run_platformio(
            folder, "--target", "compiledb", log=log, cancel=cancel
        )
        commands = json.loads(
            (folder / "compile_commands.json").read_text(encoding="utf-8")
        )
        target = (folder / path).resolve()
        matching = [
            entry
            for entry in commands
            if (Path(entry["directory"]) / entry["file"]).resolve() == target
        ]
        if not matching:
            raise RuntimeError(
                "PlatformIO emitted no compilation command for this file."
            )
        command = [
            binary,
            "--enable-config=0",
            f"--compile-commands-dir={folder}",
            f"--check={target}",
        ]
        if tool == "cppcheck":
            command = [
                binary,
                "--project=compile_commands.json",
                f"--file-filter={target.as_posix()}",
                "--enable=warning,style,performance,portability",
                "--template={file}:{line}:{column}: {severity}: {message}",
                "--error-exitcode=2",
            ]
    output = []
    output_chars = 0

    def capture(line):
        nonlocal output_chars
        output_chars += len(line) + 1
        if output_chars > 65_536:
            raise RuntimeError("The diagnostics output exceeds the preview limit.")
        output.append(line)
        if tool != "clang-format":
            log(line)

    status = tool_process.run(command, capture, cwd=folder, cancel=cancel)
    if tool == "clang-format" and status:
        raise RuntimeError(f"clang-format exited with status {status}.")
    if tool == "clangd" and not any(
        "Compile command from CDB is:" in line for line in output
    ):
        raise RuntimeError("clangd did not use the generated compilation database.")
    if tool == "cppcheck" and status not in (0, 2):
        raise RuntimeError(f"cppcheck exited with status {status}.")
    parsed = ide_build.diagnostics(output)
    if tool == "clangd":
        for line in output:
            match = re.search(r"\bLine (\d+):\s*(.*)", line)
            if match:
                parsed.append(
                    {
                        "path": path,
                        "line": int(match[1]),
                        "column": None,
                        "severity": "error",
                        "message": match[2],
                    }
                )
    return {
        "tool": tool,
        "path": path,
        "exit_code": status,
        "diagnostics": parsed[-100:],
        **({"preview": "\n".join(output) + "\n"} if tool == "clang-format" else {}),
    }
