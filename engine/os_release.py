"""Sign and verify PA OS release manifests using separately enrolled keys."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

from . import scenario_packages
from .storage import atomic_write


def read_document(path):
    with path.open("rb") as stream:
        data = stream.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError("Release metadata exceeds the supported size.")
    document = json.loads(data)
    if not isinstance(document, dict):
        raise ValueError("Expected a JSON release document.")
    return document


def check_artifacts(document, directory):
    version = document.get("release")
    artifacts = document.get("artifacts")
    if (
        type(document.get("schema")) is not int
        or document["schema"] != 1
        or document.get("architecture") != "amd64"
        or not isinstance(version, str)
        or not re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", version)
        or not isinstance(artifacts, dict)
        or not artifacts
        or len(artifacts) > 1000
    ):
        raise ValueError(
            "Expected an amd64 PA OS release manifest with a semantic version and artifacts."
        )
    if sum(name.endswith(".iso") for name in artifacts) != 1:
        raise ValueError("A PA OS release must describe exactly one ISO.")
    directory = directory.resolve()
    for name, details in artifacts.items():
        parts = PurePosixPath(name)
        if (
            parts.is_absolute()
            or str(parts) != name
            or ".." in parts.parts
            or "\\" in name
            or PureWindowsPath(name).drive
        ):
            raise ValueError(f"Invalid release artifact path: {name}.")
        checksum = details.get("sha256") if isinstance(details, dict) else None
        if (
            not isinstance(checksum, str)
            or not re.fullmatch(r"[0-9a-f]{64}", checksum)
            or type(details.get("bytes")) is not int
            or details["bytes"] < int(name.endswith(".iso"))
        ):
            raise ValueError(f"Invalid size or checksum for release artifact {name}.")
        path = (directory / name).resolve()
        if not path.is_relative_to(directory) or not path.is_file():
            raise ValueError(
                f"Release artifact missing or outside the release directory: {name}."
            )
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                size += len(chunk)
                if size > details["bytes"]:
                    raise ValueError(f"Release artifact size mismatch: {name}.")
                digest.update(chunk)
        if size != details["bytes"] or digest.hexdigest() != checksum:
            raise ValueError(f"Release artifact integrity check failed: {name}.")


def sign_release(manifest, directory, private_key):
    check_artifacts(manifest, directory)
    return scenario_packages.sign(manifest, private_key)


def verify_release(signed, directory, keys):
    document = scenario_packages.verify(signed, keys, label="OS release")
    check_artifacts(document, directory)
    return document


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    trust = commands.add_parser("trust-key")
    trust.add_argument("public_key", type=Path)
    trust.add_argument("--keys", type=Path, required=True)
    sign = commands.add_parser("sign")
    sign.add_argument("manifest", type=Path)
    sign.add_argument("--key", type=Path, required=True)
    sign.add_argument("--output", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("signed_manifest", type=Path)
    verify.add_argument("--keys", type=Path, required=True)
    verify.add_argument("--directory", type=Path)
    args = cli.parse_args()
    try:
        if args.command == "trust-key":
            print(scenario_packages.trust(args.public_key, args.keys))
        elif args.command == "sign":
            signed = sign_release(
                read_document(args.manifest), args.manifest.parent, args.key
            )
            atomic_write(args.output, scenario_packages.canonical(signed) + b"\n")
        else:
            report = verify_release(
                read_document(args.signed_manifest),
                args.directory or args.signed_manifest.parent,
                args.keys,
            )
            print(
                f"Verified PA OS {report['release']} ({len(report['artifacts'])} artifacts)."
            )
    except (OSError, RuntimeError, ValueError) as error:
        cli.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
