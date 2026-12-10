"""Prepare pinned PlatformIO vendor archives for the ARM64 offline publisher."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile

from . import debian_profiles, engineering_packages as packages, offline, storage
from .security_inventory import get_json
from .toolchains import (
    LEGACY_PLATFORM,
    TOOLCHAIN_PROFILES,
    get_toolchain,
    get_package_pins,
)

XTENSA = "8.4.0+2021r2-patch5"
PINS = {
    "framework-arduinoespressif32": ("platformio", "3.20017.241212+sha.dcc1105b"),
    "tool-esptoolpy": ("platformio", "1.40501.0"),
    "tool-scons": ("platformio", "4.40801.0"),
    "toolchain-xtensa-esp32": ("espressif", XTENSA),
    "toolchain-xtensa-esp32s3": ("espressif", XTENSA),
    "toolchain-riscv32-esp": ("espressif", XTENSA),
}


def prepare(
    cache,
    download_cache=None,
    platform_id=LEGACY_PLATFORM,
):
    toolchain = get_toolchain(platform_id)

    platform = toolchain["platform"]
    version = toolchain["version"]
    pins = get_package_pins(platform_id)

    if platform_id == LEGACY_PLATFORM:
        if set(pins) != set(offline.PACKAGE_FILES):
            raise ValueError(
                "Update the ARM64 archive pins " "for the current offline board set."
            )

    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)

    manifest_name = (
        "platformio-arm64.json"
        if platform_id == LEGACY_PLATFORM
        else f"platformio-arm64-{platform}-{version}.json"
    )

    manifest_name = (
        "platformio-arm64.json"
        if platform_id == LEGACY_PLATFORM
        else f"platformio-arm64-{platform}-{version}.json"
    )

    def retrieve(item):
        name, (owner, pin) = item
        kind = "platform" if name == platform else "tool"
        origin = (
            f"https://api.registry.platformio.org/v3/packages/{owner}/{kind}/{name}"
        )
        record, response_hash = get_json(origin)
        if (record["name"], record["owner"]["username"]) != (name, owner):
            raise ValueError(
                "Registry identity differs from requested PlatformIO coordinates."
            )
        (release,) = [v for v in record["versions"] if v["name"] == pin]
        (archive,) = [
            f
            for f in release["files"]
            if f["system"] == "*"
            or isinstance(f["system"], list)
            and "linux_aarch64" in f["system"]
        ]
        spec = {"sha256": archive["checksum"]["sha256"], "bytes": archive["size"]}
        url = archive["download_url"]
        if (
            not packages.matches(spec["sha256"], packages.DIGEST, 64)
            or not 0 < spec["bytes"] <= packages.MAX_BUNDLE
            or not url.startswith(
                f"https://dl.registry.platformio.org/download/{owner}/{kind}/{name}/{pin}/"
            )
        ):
            raise ValueError("Invalid PlatformIO archive source or integrity metadata.")
        dest = cache / (spec["sha256"] + ".tar.gz")
        if download_cache and not dest.exists():
            for candidate in download_cache.iterdir():
                if (
                    candidate.is_symlink()
                    or not candidate.is_file()
                    or candidate.stat().st_size != spec["bytes"]
                ):
                    continue
                with tempfile.NamedTemporaryFile(dir=cache, delete=False) as out:
                    tmp = Path(out.name)
                try:
                    with candidate.open("rb") as stream, tmp.open("wb") as out:
                        matched = (
                            packages.transfer(stream, out.write, spec["bytes"]) == spec
                        )
                    if matched:
                        os.replace(tmp, dest)
                        break
                finally:
                    tmp.unlink(missing_ok=True)
        try:
            debian_profiles.verified_payload(dest, spec, url, True)
            observation = {"status": "verified"}
        except (RuntimeError, ValueError, OSError) as exc:
            observation = {"status": "missing or invalid", "error": str(exc)}
        return name, {
            **observation,
            "name": name,
            "owner": owner,
            "version": pin,
            "kind": kind,
            "systems": archive["system"],
            "license": record["license"],
            "repository": record["repository_url"],
            "url": url,
            "registry": origin,
            "registry_response_sha256": response_hash,
            **spec,
        }

    coordinates = {
        platform: (toolchain["owner"], version),
        **pins,
    }

    coordinates = {
        platform: (toolchain["owner"], version),
        **pins,
    }

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = dict(pool.map(retrieve, coordinates.items()))

    storage.atomic_write(
        cache / manifest_name,
        json.dumps(
            rows,
            indent=2,
            sort_keys=True,
        ).encode(),
    )

    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)

    cli.add_argument(
        "--cache",
        required=True,
        type=Path,
    )

    cli.add_argument(
        "--download-cache",
        type=Path,
        help="Reuse exact archives in a local PlatformIO download cache.",
    )

    cli.add_argument(
        "--platform",
        choices=sorted(TOOLCHAIN_PROFILES),
        default=LEGACY_PLATFORM,
        help="Select the firmware toolchain platform.",
    )

    args = cli.parse_args()

    rows = prepare(
        args.cache,
        args.download_cache,
        platform_id=args.platform,
    )

    missing = [name for name, row in rows.items() if row["status"] != "verified"]

    print(f"Platform: {args.platform}")

    print(
        f"Verified {len(rows) - len(missing)} "
        f"of {len(rows)} ARM64-compatible PlatformIO archives."
    )

    if missing:
        cli.exit(
            1,
            "Missing or invalid: " + ", ".join(sorted(missing)) + "\n",
        )
