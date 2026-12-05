"""Offline Ed25519-signed scenario packages with explicit local key enrollment."""

import argparse
import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .project import validate

KEY_PREFIX = bytes.fromhex("302a300506032b6570032100")
FIELDS = {
    "schema",
    "name",
    "board",
    "modules",
    "wiring",
    "rules",
    "interval",
    "powerLimits",
    "packageLock",
    "calibration",
    "hardwareSettings",
    "displayDesigns",
    "gpsConfiguration",
}


def openssl(*args):
    binary = shutil.which("openssl")
    if not binary and os.name == "nt":
        git = shutil.which("git")
        if git:
            candidate = Path(git).resolve().parent.parent / "usr/bin/openssl.exe"
            if candidate.is_file():
                binary = candidate
    if not binary:
        raise RuntimeError(
            "OpenSSL with Ed25519 support is required for signed packages."
        )
    try:
        result = subprocess.run(
            [str(binary), *map(str, args)], capture_output=True, timeout=10, check=False
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            "OpenSSL did not complete the package operation in time."
        ) from error
    if result.returncode:
        raise ValueError("OpenSSL could not complete the package signature operation.")
    return result.stdout


def canonical(document):
    return json.dumps(
        document, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


def fingerprint(key):
    if len(key) != len(KEY_PREFIX) + 32 or not key.startswith(KEY_PREFIX):
        raise ValueError("Only Ed25519 public keys are supported.")
    return hashlib.sha256(key).hexdigest()


def trust(public, directory):
    der = openssl("pkey", "-pubin", "-in", public, "-outform", "DER")
    signer = fingerprint(der)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{signer}.der").write_bytes(der)
    return signer


def sign(document, private):
    der = openssl("pkey", "-in", private, "-pubout", "-outform", "DER")
    signer = fingerprint(der)
    with tempfile.TemporaryDirectory(prefix="paos-sign-") as directory:
        payload = Path(directory) / "document"
        payload.write_bytes(canonical(document))
        signature = openssl(
            "pkeyutl", "-sign", "-inkey", private, "-rawin", "-in", payload
        )
    return {
        "document": document,
        "signer": signer,
        "signature": base64.b64encode(signature).decode(),
    }


def verify(package, directory, label="scenario"):
    signer = package.get("signer")
    document = package.get("document")
    if (
        not isinstance(document, dict)
        or not isinstance(signer, str)
        or not re.fullmatch(r"[0-9a-f]{64}", signer)
    ):
        raise ValueError(f"Expected a signed {label} package.")
    trusted = directory / f"{signer}.der"
    if not trusted.is_file():
        raise ValueError(
            f"{label[0].upper() + label[1:]} signer is not trusted on this installation ({signer})."
        )
    if fingerprint(trusted.read_bytes()) != signer:
        raise ValueError("The trusted signing key failed its fingerprint check.")
    try:
        signature = base64.b64decode(package.get("signature", ""), validate=True)
    except (binascii.Error, ValueError, TypeError) as error:
        raise ValueError(f"Invalid {label} signature encoding.") from error
    if len(signature) != 64:
        raise ValueError("Invalid Ed25519 signature length.")
    with tempfile.TemporaryDirectory(prefix="paos-verify-") as directory:
        payload = Path(directory) / "document"
        signed = Path(directory) / "signature"
        payload.write_bytes(canonical(document))
        signed.write_bytes(signature)
        openssl(
            "pkeyutl",
            "-verify",
            "-pubin",
            "-keyform",
            "DER",
            "-inkey",
            trusted,
            "-rawin",
            "-in",
            payload,
            "-sigfile",
            signed,
        )
    return document


def check(document):
    identifier, version, project = (
        document.get(field) for field in ("id", "version", "project")
    )
    if (
        document.get("schema") != 1
        or not isinstance(identifier, str)
        or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", identifier)
    ):
        raise ValueError(
            "Expected a scenario package schema of 1 and a valid identifier."
        )
    if (
        not isinstance(version, str)
        or not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version)
        or len(version) > 24
    ):
        raise ValueError("Expected a MAJOR.MINOR.PATCH scenario package version.")
    if (
        not isinstance(project, dict)
        or not project.get("packageLock")
        or project.keys() - FIELDS
    ):
        raise ValueError(
            "The package must contain a project lock and only portable scenario fields."
        )
    problems = validate(project)["errors"]
    if problems:
        raise ValueError(" ".join(problems))
    return f"signed:{identifier}@{version}", project


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS scenario_packages (
        id TEXT PRIMARY KEY, document TEXT NOT NULL, signer TEXT NOT NULL
    )""")


def install(db, package, keys):
    document = verify(package, keys)
    identifier, _ = check(document)
    encoded = canonical(document).decode()
    db.execute(
        "INSERT OR IGNORE INTO scenario_packages VALUES (?, ?, ?)",
        (identifier, encoded, package["signer"]),
    )
    row = db.execute(
        "SELECT document, signer FROM scenario_packages WHERE id = ?", (identifier,)
    ).fetchone()
    if (row["document"], row["signer"]) != (encoded, package["signer"]):
        raise ValueError(
            "This scenario package version already exists with different content or signer."
        )
    return identifier


def catalog(db):
    for row in db.execute("SELECT id, document FROM scenario_packages ORDER BY id"):
        document = json.loads(row["document"])
        project = document["project"]
        yield {
            "id": row["id"],
            "name": f"{project['name']} v{document['version']}",
            "description": "Installed signed scenario",
            "icon": "shield",
            "projectName": project["name"],
            "board": project["board"],
            "modules": project["modules"],
            "rules": project["rules"],
        }


def instantiate(db, identifier):
    row = db.execute(
        "SELECT document FROM scenario_packages WHERE id = ?", (identifier,)
    ).fetchone()
    if not row:
        raise ValueError("The selected signed scenario package is not installed.")
    _, project = check(json.loads(row["document"]))
    return {**project, "confirmations": []}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    trust_cmd = commands.add_parser("trust-key")
    trust_cmd.add_argument("key", type=Path)
    trust_cmd.add_argument(
        "--data", type=Path, default=Path(os.environ.get("PAOS_DATA", ".work"))
    )
    sign_cmd = commands.add_parser("sign")
    sign_cmd.add_argument("document", type=Path)
    sign_cmd.add_argument("key", type=Path)
    sign_cmd.add_argument("output", type=Path)
    sign_cmd.add_argument("--id", required=True)
    sign_cmd.add_argument("--version", required=True)
    args = cli.parse_args()
    if args.command == "trust-key":
        print(trust(args.key, args.data / "scenario-keys"))
    else:
        project = json.loads(args.document.read_text(encoding="utf-8-sig"))
        portable = {key: value for key, value in project.items() if key in FIELDS}
        if not portable.get("packageLock"):
            portable["packageLock"] = validate(portable)["packageLock"]
        document = {
            "schema": 1,
            "id": args.id,
            "version": args.version,
            "project": portable,
        }
        check(document)
        args.output.write_text(
            json.dumps(sign(document, args.key), indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
