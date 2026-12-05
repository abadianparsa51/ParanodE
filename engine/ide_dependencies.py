"""Resolve exact requested libraries once and preserve their complete content lock."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess  # Shared with tool_process; retained for existing package-process instrumentation.
import sys

from . import storage, tool_process
from .offline import build_environment
from .project import content_digest

MAX_FILES = 15000
MAX_BYTES = 128 * 1024 * 1024


def inventory(folder):
    folder = Path(folder).resolve()
    files, total, packages = [], 0, []
    for package in sorted(folder.iterdir()):
        if not package.is_dir() or package.name.startswith("."):
            continue
        if package.is_symlink() or not package.resolve().is_relative_to(folder):
            raise ValueError(
                "Library package paths cannot escape the dependency store."
            )
        manifest = package / "library.json"
        if not manifest.is_file():
            raise ValueError(
                "A resolved library has no inspectable library.json manifest."
            )
        document = json.loads(manifest.read_text(encoding="utf-8"))
        if (
            not isinstance(document, dict)
            or not isinstance(document.get("name"), str)
            or not document.get("version")
        ):
            raise ValueError("A resolved library has incomplete identity metadata.")
        metadata_file = package / ".piopm"
        metadata = (
            json.loads(metadata_file.read_text(encoding="utf-8"))
            if metadata_file.is_file()
            else {}
        )
        if not isinstance(metadata, dict) or not isinstance(
            metadata.get("spec", {}), dict
        ):
            raise ValueError("Library registry metadata is invalid.")
        spec = metadata.get("spec", {})
        packages.append(
            {
                "name": document["name"],
                "version": str(document["version"]),
                "owner": spec.get("owner"),
                "registry_name": spec.get("name"),
            }
        )
    names = [item["name"].casefold() for item in packages]
    if len(names) != len(set(names)):
        raise ValueError(
            "Resolved library names conflict; select compatible dependency versions."
        )
    for file in sorted(folder.rglob("*")):
        if file.is_symlink() or not file.resolve().is_relative_to(folder):
            raise ValueError(
                "Library packages cannot contain links outside the dependency store."
            )
        if not file.is_file():
            continue
        if file.name == "library.json":
            document = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                raise ValueError("Library manifests must contain JSON objects.")
            build = document.get("build", {})
            if not isinstance(build, dict) or any(
                key.casefold() in ("extrascript", "extra_scripts") for key in build
            ):
                raise ValueError(
                    "Host build scripts are unsupported in IDE library packages."
                )
        size = file.stat().st_size
        total += size
        if len(files) >= MAX_FILES or total > MAX_BYTES:
            raise ValueError("Library content exceeds the bounded dependency store.")
        digest = hashlib.sha256()
        with file.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        files.append(
            {
                "path": file.relative_to(folder).as_posix(),
                "bytes": size,
                "sha256": digest.hexdigest(),
            }
        )
    return {"packages": packages, "files": files, "sha256": content_digest(files)}


def verify_requested(requested, current):
    for item in requested:
        owner, name = item["name"].split("/", 1)
        if not any(
            str(p["owner"]).casefold() == owner.casefold()
            and str(p["registry_name"]).casefold() == name.casefold()
            and p["version"] == item["version"]
            for p in current["packages"]
        ):
            raise ValueError(
                "Resolved library identity/version differs from the requested pinned registry package."
            )


def resolve(data, requested, log, existing_only=False, cancel=None):
    tool_process.check_cancel(cancel)
    if not requested:
        return None, {"packages": [], "files": [], "sha256": content_digest([])}
    cache = Path(data) / "ide-libraries" / content_digest(requested)
    cache.mkdir(parents=True, exist_ok=True)
    package_folder = cache / "packages"
    package_folder.mkdir(exist_ok=True)
    lock_file = cache / "locked.json"

    def locked():
        recorded = json.loads(lock_file.read_text(encoding="utf-8"))
        current = inventory(package_folder)
        if (
            recorded.get("requested") != requested
            or recorded.get("inventory") != current
        ):
            raise ValueError(
                "The saved library content lock changed. Restore the dependency cache before building."
            )
        verify_requested(requested, current)
        log("Verified the existing library content lock.")
        return package_folder, current

    # Once published, a content-locked tree is immutable; concurrent inspectors need no writer lock.
    if lock_file.is_file():
        return locked()
    if build_environment().get("PAOS_OFFLINE") == "1":
        raise ValueError(
            "Restore or prepare the pinned library content lock before offline builds."
        )
    if existing_only:
        raise ValueError(
            "Compile this source revision to resolve and lock its libraries before clean or reset."
        )
    with storage.file_lock(
        cache / ".resolve.lock",
        "The requested IDE libraries are being resolved by another build.",
    ):
        if lock_file.is_file():
            return locked()
        arguments = [
            sys.executable,
            "-m",
            "platformio",
            "pkg",
            "install",
            "--global",
            "--storage-dir",
            str(package_folder),
        ]
        for item in requested:
            arguments.extend(("--library", item["name"] + "@" + item["version"]))
        log("Resolving pinned registry libraries and their transitive dependencies.")
        if tool_process.run(
            arguments, log, env=build_environment(), cancel=cancel, timeout=300
        ):
            raise RuntimeError(
                "Library resolution failed. No user firmware was built or deployed."
            )
        tool_process.check_cancel(cancel)
        current = inventory(package_folder)
        verify_requested(requested, current)
        if not current["packages"]:
            raise RuntimeError("Library resolution returned no inspectable packages.")
        storage.atomic_write(
            lock_file,
            json.dumps(
                {"requested": requested, "inventory": current}, indent=2
            ).encode(),
        )
        return package_folder, current


def stage(source, destination, expected):
    """Only stage a verified library tree into the build's lib directory."""
    if source is None:
        return
    if inventory(source) != expected:
        raise ValueError("Library files changed after resolution.")
    destination = Path(destination)
    if (
        destination.is_symlink()
        or destination.resolve() != destination.parent.resolve() / destination.name
    ):
        raise ValueError(
            "The isolated library directory cannot redirect outside its build workspace."
        )
    destination.mkdir(parents=True, exist_ok=True)
    for file in expected["files"]:
        incoming = Path(source) / file["path"]
        target = destination / file["path"]
        if target.is_symlink() or not target.resolve().is_relative_to(
            destination.resolve()
        ):
            raise ValueError(
                "A staged library file cannot escape its isolated build directory."
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        if (
            not target.is_file()
            or hashlib.sha256(target.read_bytes()).hexdigest() != file["sha256"]
        ):
            shutil.copy2(incoming, target)

    if inventory(destination) != expected:
        raise ValueError(
            "The isolated build library tree differs from its resolved content lock."
        )
