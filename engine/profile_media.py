"""Publish verified Debian archives as signed volumes for the native package catalog."""

import argparse
from collections import defaultdict
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile

from . import (
    debian_profiles,
    engineering_packages as packages,
    package_profiles,
    storage,
)
from . import platformio_archives


@contextmanager
def new_directory(output):
    if output.exists():
        raise ValueError(f"Choose a new output directory: {output}")
    work = Path(tempfile.mkdtemp(dir=output.parent))
    try:
        yield work
        work.rename(output)
    finally:
        if work.exists():
            shutil.rmtree(work)


def partitions(closures, records):
    memberships = defaultdict(list)
    for tool, names in sorted(closures.items()):
        for name in names:
            memberships[name].append(tool)
    groups = defaultdict(list)
    for name in sorted(memberships):
        groups[tuple(memberships[name])].append(name)
    for members, names in groups.items():
        part, size = [], 0
        for name in names:
            n = int(records[name]["Size"])
            if part and (len(part) >= 450 or size + n > 128 * 1024**2):
                yield members, part
                part, size = [], 0
            part.append(name)
            size += n
        yield members, part


def descriptor(path, name, version, target, source, files, deps, capabilities, license):
    doc = {
        "format": "paranode.package/1",
        "id": name,
        "version": version,
        "kind": "engine",
        "targets": [target],
        "source": source,
        "license": license,
        "memory_mib": 0,
        "permissions": [],
        "capabilities": capabilities,
        "dependencies": dict.fromkeys(deps, version),
        "files": files,
    }
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def platformio_volumes(cache, media, work, key, version, target, tool_docs):
    if target != "linux-arm64":
        raise ValueError("This PlatformIO archive lock requires Linux ARM64.")
    rows = json.loads((cache / "platformio-arm64.json").read_bytes())
    platform, platform_version = platformio_archives.offline.PLATFORM.split("@", 1)
    pins = {platform: ("platformio", platform_version), **platformio_archives.PINS}
    if set(rows) != set(pins):
        raise ValueError("Incomplete PlatformIO coordinates.")
    deps, missing = [], []
    for name, (owner, pin) in pins.items():
        row = rows[name]
        if (row["name"], row["owner"], row["version"]) != (name, owner, pin) or (
            row["systems"] != "*" and "linux_aarch64" not in row["systems"]
        ):
            raise ValueError(f"Unexpected PlatformIO target or identity: {name}")
        if row["status"] != "verified":
            missing.append(name)
            continue
        if not packages.matches(row["sha256"], packages.DIGEST, 64):
            raise ValueError("Invalid PlatformIO archive digest.")
        lock = work / (name + "-vendor.json")
        lock.write_bytes(packages.signatures.canonical(row))
        identifier = "pio-" + name
        payload = cache / (row["sha256"] + ".tar.gz")
        doc = descriptor(
            work / (identifier + ".json"),
            identifier,
            version,
            target,
            row["url"],
            {"vendor.tar.gz": str(payload.resolve()), "vendor.json": str(lock)},
            [],
            ["platformio.archive"],
            row["license"],
        )
        expected = {
            (identifier, "vendor.tar.gz"): {k: row[k] for k in ("sha256", "bytes")}
        }
        packages.pack(media / (identifier + ".paopkg"), [doc], key, expected)
        deps.append(identifier)
    if not missing:
        lock = work / "esp32-toolchain-lock.json"
        lock.write_bytes(packages.signatures.canonical(rows))
        tool_docs.append(
            descriptor(
                work / "esp32-toolchain.json",
                "esp32-toolchain",
                version,
                target,
                "PlatformIO Registry",
                {"vendor-lock.json": str(lock)},
                deps,
                ["platformio.toolchain"],
                "See per-package vendor license declarations",
            )
        )
    return missing


def publish(
    output,
    key,
    version,
    cache,
    provenance,
    records,
    closures,
    recipes,
    descriptors=(),
    available_only=False,
    platformio_cache=None,
):
    target = "linux-" + provenance["architecture"]
    source = provenance["source"] + "#sha256=" + provenance["index_sha256"]
    license = "Debian package-specific terms in /usr/share/doc/<binary-package>/copyright inside the signed payloads"
    deps = defaultdict(list)
    held, incomplete, packed = {}, set(), set()
    with new_directory(output) as media, tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        for members, names in partitions(closures, records):
            entries = [records[n] for n in names]
            identity = sha256(
                packages.signatures.canonical([r["SHA256"] for r in entries])
            ).hexdigest()
            name = "deb-" + provenance["architecture"] + "-" + identity[:24]
            if available_only:
                missing = [
                    n
                    for n in names
                    if not (cache / (records[n]["SHA256"] + ".deb")).is_file()
                ]
                if missing:
                    held[name] = missing
                    incomplete.update(members)
                    continue
            lock = work / (name + "-lock.json")
            lock.write_bytes(
                packages.signatures.canonical({**provenance, "packages": entries})
            )
            files, expected = {"debian-lock.json": str(lock)}, {}
            for entry in entries:
                digest = entry["SHA256"]
                logical = f"archives/{digest}.deb"
                files[logical] = str((cache / (digest + ".deb")).resolve())
                expected[name, logical] = {
                    "sha256": digest,
                    "bytes": int(entry["Size"]),
                }
            doc = descriptor(
                work / (name + ".json"),
                name,
                version,
                target,
                source,
                files,
                [],
                ["debian.archives"],
                license,
            )
            packages.pack(media / (name + ".paopkg"), [doc], key, expected)
            packed.update(names)
            for tool in members:
                deps[tool].append(name)
        tools = {}
        tool_docs = list(descriptors)
        missing_pio = (
            platformio_volumes(
                platformio_cache, media, work, key, version, target, tool_docs
            )
            if platformio_cache
            else None
        )
        for tool, names in sorted(closures.items()):
            identifier = tool.replace(".", "-")
            tools[tool] = identifier
            if tool in incomplete:
                continue
            spec = work / (identifier + "-closure.json")
            spec.write_bytes(
                packages.signatures.canonical(
                    {
                        "binary": tool,
                        "version": records[tool]["Version"],
                        "packages": names,
                        **provenance,
                    }
                )
            )
            tool_docs.append(
                descriptor(
                    work / (identifier + ".json"),
                    identifier,
                    version,
                    target,
                    source,
                    {"closure.json": str(spec)},
                    deps[tool],
                    ["debian.tool"],
                    license,
                )
            )
        profile_tools = {p: [tools[t] for t in recipe] for p, recipe in recipes.items()}
        result = package_profiles.publish(
            media / "profiles.paopkg", key, version, tool_docs, target, profile_tools
        )
        result.update(**provenance)
        result.update(
            target=target,
            archive_count=len(packed),
            held_volumes=held,
            missing_platformio_archives=missing_pio,
            archive_bytes=sum(int(records[n]["Size"]) for n in packed),
            volumes=sorted(path.name for path in media.glob("*.paopkg")),
        )
        storage.atomic_write(
            media / "publication.json", json.dumps(result, indent=2).encode()
        )
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("inrelease", "index", "keyring", "cache", "output", "key"):
        cli.add_argument("--" + arg, required=True, type=Path)
    cli.add_argument("--version", required=True)
    cli.add_argument("--arch", choices=("arm64", "amd64"), required=True)
    cli.add_argument("--gpgv", default="gpgv")
    cli.add_argument(
        "--profile", choices=sorted(package_profiles.DEBIAN_TOOLS), action="append"
    )
    cli.add_argument(
        "--available-only",
        action="store_true",
        help="Sign complete volumes and withhold tools with missing dependencies.",
    )
    cli.add_argument("--platformio-cache", type=Path)
    cli.add_argument("descriptor", type=Path, nargs="*")
    args = cli.parse_args()
    lock = debian_profiles.plan(
        args.inrelease, args.index, args.keyring, args.arch, args.gpgv, args.profile
    )
    records, closures, recipes = (
        lock.pop(k) for k in ("packages", "tool_closures", "profiles")
    )
    result = publish(
        args.output,
        args.key,
        args.version,
        args.cache,
        lock,
        records,
        closures,
        recipes,
        args.descriptor,
        args.available_only,
        args.platformio_cache,
    )
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "target",
                    "archive_count",
                    "archive_bytes",
                    "missing_profile_dependencies",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
