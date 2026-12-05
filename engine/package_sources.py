"""Verify offline Debian Trixie profile candidate metadata against the signed distribution index."""

import argparse
from email.parser import Parser
from hashlib import sha256
import io
import json
import lzma
from pathlib import Path
import subprocess

from . import package_profiles, storage

TRIXIE = "41587F7DB8C774BCCF131416762F67A0B2C39DE4"


def verified_index(inrelease, index, keyring, arch, verifier):
    if arch not in {"arm64", "amd64"}:
        raise ValueError("Unsupported Debian profile architecture.")
    run = subprocess.run(
        [
            str(verifier),
            "--keyring",
            keyring.resolve().as_posix(),
            "--status-fd",
            "2",
            "--output",
            "-",
            inrelease.resolve().as_posix(),
        ],
        capture_output=True,
        timeout=30,
        check=True,
    )
    signatures = [
        line.split()[-1]
        for line in run.stderr.decode(errors="replace").splitlines()
        if line.startswith("[GNUPG:] VALIDSIG ")
    ]
    if TRIXIE not in signatures:
        raise ValueError("The Debian 13 stable release signature is required.")
    release = Parser().parsestr(run.stdout.decode())
    if release["Codename"] != "trixie" or arch not in release["Architectures"].split():
        raise ValueError(
            "Signed release differs from the requested distribution or architecture."
        )
    relative = f"main/binary-{arch}/Packages.xz"
    records = [line.split() for line in release["SHA256"].splitlines() if line.strip()]
    (match,) = [
        (digest, int(size)) for digest, size, path in records if path == relative
    ]
    with index.open("rb") as stream:
        compressed = stream.read(32 * 1024**2 + 1)
    checksum = sha256(compressed).hexdigest()
    if match != (checksum, len(compressed)) or len(compressed) > 32 * 1024**2:
        raise ValueError("Debian package index integrity check failed.")
    return compressed, {
        "architecture": arch,
        "release": release["Version"],
        "release_date": release["Date"],
        "source": "https://deb.debian.org/debian/dists/trixie/" + relative,
        "verified_primary_keys": signatures,
        "index_sha256": checksum,
    }


def survey(inrelease, index, keyring, arch, verifier):
    compressed, provenance = verified_index(inrelease, index, keyring, arch, verifier)
    recipes = dict(package_profiles.DEBIAN_TOOLS)
    recipes["full-workstation"] = tuple(sorted(set().union(*recipes.values())))
    wanted = set(recipes["full-workstation"])
    result = {}
    with lzma.open(io.BytesIO(compressed), "rt", encoding="utf-8") as stream:
        for line in stream:
            if line.startswith("Package: ") and line[9:].strip() in wanted:
                body = [line]
                for field in stream:
                    if not field.strip():
                        break
                    body.append(field)
                item = Parser().parsestr("".join(body))
                if item["Architecture"] in (arch, "all"):
                    result[item["Package"]] = {
                        k: item[k]
                        for k in (
                            "Version",
                            "Architecture",
                            "Filename",
                            "SHA256",
                            "Size",
                            "Installed-Size",
                            "Source",
                            "Depends",
                        )
                    }
    return {
        "scope": "Debian main repository binary candidates",
        **provenance,
        "packages": result,
        "profiles": {
            p: {
                "candidates": sorted(set(names) & result.keys()),
                "missing": sorted(set(names) - result.keys()),
            }
            for p, names in recipes.items()
        },
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("inrelease", "index", "keyring", "output"):
        cli.add_argument("--" + arg, required=True, type=Path)
    cli.add_argument("--arch", required=True, choices=["amd64", "arm64"])
    cli.add_argument("--gpgv", default="gpgv")
    args = cli.parse_args()
    report = survey(args.inrelease, args.index, args.keyring, args.arch, args.gpgv)
    storage.atomic_write(args.output, json.dumps(report, indent=2).encode())
    print(
        f"Verified Debian {report['release']} {args.arch}: {len(report['packages'])} profile candidates."
    )
