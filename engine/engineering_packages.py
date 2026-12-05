"""Local, signed engineering package catalog. Package data never enters the host search path."""

from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import platform
import re
import shutil
import sqlite3
import struct
import tempfile
import time
from zipfile import BadZipFile, ZIP_STORED, ZipFile

from . import scenario_packages as signatures

PROFILES = (
    "core-engineering",
    "embedded-development",
    "pcb-engineering",
    "digital-logic",
    "iot-engineering",
    "mechanical-engineering",
    "advanced-simulation",
    "full-workstation",
)
KINDS = {
    "board",
    "component",
    "driver",
    "toolchain",
    "engine",
    "scenario",
    "simulation-model",
    "project-template",
    "display-template",
    "extension",
    "profile",
}
ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
DIGEST = re.compile(r"[a-f0-9]{64}")
TARGETS = {
    "linux-arm64",
    "linux-amd64",
    "windows-amd64",
    "darwin-arm64",
    "darwin-amd64",
}
READS = {"project.identity", "hardware.summary", "scenario.summary"}
CHUNK = 512 * 1024
MAX_BUNDLE = 512 * 1024 * 1024
MAX_INDEX = 1024 * 1024
MANIFEST = {
    "format",
    "id",
    "version",
    "kind",
    "targets",
    "dependencies",
    "license",
    "source",
    "capabilities",
    "memory_mib",
    "permissions",
    "files",
}


def host_target():
    machine = platform.machine().lower()
    arch = {
        "aarch64": "arm64",
        "arm64": "arm64",
        "amd64": "amd64",
        "x86_64": "amd64",
    }.get(machine, machine)
    if struct.calcsize("P") != 8:
        arch = "unsupported-32bit"
    return f"{platform.system().lower()}-{arch}"


def matches(value, pattern, limit):
    return (
        isinstance(value, str)
        and len(value) <= limit
        and bool(pattern.fullmatch(value))
    )


def strings(value, allowed=None):
    return (
        isinstance(value, list)
        and len(value) <= 64
        and all(isinstance(item, str) and 0 < len(item) <= 100 for item in value)
        and len(set(value)) == len(value)
        and (allowed is None or set(value) <= allowed)
    )


def safe_name(name):
    return (
        isinstance(name, str)
        and len(name) <= 240
        and all(
            re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,80}", part)
            and not part.endswith(".")
            and not PureWindowsPath(part).is_reserved()
            for part in name.split("/")
        )
    )


def validate(doc):
    if (
        not isinstance(doc, dict)
        or set(doc) != MANIFEST
        or doc["format"] != "paranode.package/1"
    ):
        raise ValueError("Unsupported engineering package manifest.")
    if not matches(doc["id"], ID, 64) or not matches(doc["version"], VERSION, 32):
        raise ValueError("Invalid package identity or version.")
    kind, deps, files = doc["kind"], doc["dependencies"], doc["files"]
    if not isinstance(kind, str) or kind not in KINDS:
        raise ValueError("Unsupported engineering package kind.")
    if not strings(doc["targets"], TARGETS | {"portable"}) or not doc["targets"]:
        raise ValueError("Declare the supported host targets.")
    if "portable" in doc["targets"] and (
        len(doc["targets"]) != 1 or kind in {"toolchain", "engine"}
    ):
        raise ValueError("Native tools require an explicit host target.")
    if (
        not isinstance(deps, dict)
        or len(deps) > 64
        or doc["id"] in deps
        or not all(
            matches(k, ID, 64) and matches(v, VERSION, 32) for k, v in deps.items()
        )
    ):
        raise ValueError("Dependencies require exact package identities and versions.")
    if (
        not strings(doc["permissions"], READS)
        or kind != "extension"
        and doc["permissions"]
        or not strings(doc["capabilities"])
        or not doc["capabilities"]
    ):
        raise ValueError("Invalid package permissions or capabilities.")
    if (
        type(doc["memory_mib"]) is not int
        or not 0 <= doc["memory_mib"] <= 1048576
        or not all(
            isinstance(doc[k], str) and 0 < len(doc[k].strip()) <= 500
            for k in ("source", "license")
        )
    ):
        raise ValueError("Declare package resource requirements, license and source.")
    if (
        not isinstance(files, dict)
        or len(files) > 512
        or len({k.casefold() for k in files}) != len(files)
    ):
        raise ValueError("Invalid package file inventory.")
    for path, spec in files.items():
        if (
            not safe_name(path)
            or not isinstance(spec, dict)
            or set(spec) != {"sha256", "bytes"}
            or not matches(spec["sha256"], DIGEST, 64)
            or type(spec["bytes"]) is not int
            or not 0 <= spec["bytes"] <= MAX_BUNDLE
        ):
            raise ValueError("Invalid package file path, digest or size.")
    if kind == "profile":
        if doc["id"] not in PROFILES or not deps or files:
            raise ValueError(
                "A named installation profile requires exact dependencies and no payload."
            )
    elif not files or doc["id"] in PROFILES:
        raise ValueError("A package requires payload files and a non-profile identity.")
    if kind == "extension":
        if (
            set(files) not in ({"queries.json"}, {"extension.wasm"})
            or not doc["permissions"]
        ):
            raise ValueError(
                "Choose one supported extension entry point and its permissions."
            )
        if "extension.wasm" in files and (
            files["extension.wasm"]["bytes"] > 256 * 1024
            or not 1 <= doc["memory_mib"] <= 32
        ):
            raise ValueError("Invalid WebAssembly size or memory budget.")
    return doc


def transfer(source, consume, limit):
    digest, size = sha256(), 0
    while True:
        part = source.read(min(CHUNK, limit - size + 1))
        if not part:
            return {"sha256": digest.hexdigest(), "bytes": size}
        size += len(part)
        if size > limit:
            raise ValueError(
                "Package payload exceeds its declared size or storage limit."
            )
        digest.update(part)
        consume(part)


@contextmanager
def bundle_writer(path):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with ZipFile(temporary, "w", ZIP_STORED) as archive:
            yield archive
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def pack(path, descriptors, private_key, expected_files=None):
    """Publisher entry point. Descriptors map logical file names to local source files."""
    entries, seen = [], set()
    if not 1 <= len(descriptors) <= 128:
        raise ValueError("Choose between one and 128 package descriptors.")
    with bundle_writer(path) as archive:
        total = 0
        for descriptor in descriptors:
            doc = json.loads(descriptor.read_bytes())
            files = {}
            for name, local in doc["files"].items():
                source = (descriptor.parent / local).resolve()
                if not safe_name(name) or not source.is_file():
                    raise ValueError("Choose a regular package input file.")
                with source.open("rb") as stream:
                    spec = transfer(stream, lambda _: None, MAX_BUNDLE)
                    expected = (expected_files or {}).get((doc["id"], name))
                    if expected is not None and spec != expected:
                        raise ValueError(
                            f"Vendor payload differs from its verified inventory: {name}"
                        )
                    digest = spec["sha256"]
                    if digest not in seen:
                        stream.seek(0)
                        with archive.open("objects/" + digest, "w") as out:
                            if transfer(stream, out.write, MAX_BUNDLE - total) != spec:
                                raise ValueError(
                                    "Package input changed during signing."
                                )
                        total += spec["bytes"]
                        seen.add(digest)
                files[name] = spec
            entries.append(
                signatures.sign(validate({**doc, "files": files}), private_key)
            )
        index = signatures.canonical(entries)
        if len(index) > MAX_INDEX:
            raise ValueError("Bundle index exceeds the metadata limit.")
        archive.writestr("index.json", index)


@contextmanager
def registry(data):
    root = Path(data) / "engineering-packages"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(root / "catalog.sqlite", timeout=10)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS packages(id TEXT, version TEXT, signed TEXT NOT NULL, PRIMARY KEY(id, version));
            CREATE TABLE IF NOT EXISTS chunks(hash TEXT, n INTEGER, content BLOB NOT NULL, PRIMARY KEY(hash,n));
            CREATE TABLE IF NOT EXISTS generations(n INTEGER PRIMARY KEY, parent INTEGER, roots TEXT, active TEXT, action TEXT, created_ns INTEGER);
            CREATE TABLE IF NOT EXISTS grants(project TEXT, digest TEXT, PRIMARY KEY(project,digest));
            CREATE TABLE IF NOT EXISTS audit(created_ns INTEGER, action TEXT, subject TEXT, digest TEXT);
            INSERT OR IGNORE INTO generations VALUES(0,NULL,'{}','{}','initial',0);
        """)
        with db:
            yield Catalog(root, db)


class Catalog:
    def __init__(self, root, db):
        self.root, self.db = root, db
        self.keys = root / "keys"
        self.target = host_target()

    def _begin(self):
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")

    def audit(self, action, subject, digest):
        self.db.execute(
            "INSERT INTO audit VALUES(?,?,?,?)",
            (time.time_ns(), action, subject, digest),
        )

    def _signed(self, name, version):
        row = self.db.execute(
            "SELECT signed FROM packages WHERE id=? AND version=?", (name, version)
        ).fetchone()
        if row is None:
            raise ValueError(
                f"Missing package {name}@{version} in the offline catalog."
            )
        return json.loads(row[0])

    def contents(self, spec, write):
        digest, size = sha256(), 0
        for (chunk,) in self.db.execute(
            "SELECT content FROM chunks WHERE hash=? ORDER BY n", (spec["sha256"],)
        ):
            size += len(chunk)
            if size > spec["bytes"]:
                raise ValueError("Cached package exceeds its signed size.")
            digest.update(chunk)
            write(chunk)
        if size != spec["bytes"] or digest.hexdigest() != spec["sha256"]:
            raise ValueError("Cached package integrity check failed.")

    def _verify(self, signed):
        if not isinstance(signed, dict) or set(signed) != {
            "document",
            "signer",
            "signature",
        }:
            raise ValueError("Expected a signed engineering package.")
        doc = validate(signatures.verify(signed, self.keys, label="engineering"))
        if self.target not in doc["targets"] and doc["targets"] != ["portable"]:
            raise ValueError(f"{doc['id']} is incompatible with {self.target}.")
        return doc

    def import_bundle(self, path):
        self._begin()
        try:
            if path.stat().st_size > MAX_BUNDLE + 2 * MAX_INDEX:
                raise ValueError("Offline bundle exceeds the archive size limit.")
            with ZipFile(path) as archive:
                names = archive.namelist()
                if (
                    len(names) > 4097
                    or len(names) != len(set(names))
                    or "index.json" not in names
                    or any(
                        i.compress_type != ZIP_STORED or i.flag_bits & 1
                        for i in archive.infolist()
                    )
                    or archive.getinfo("index.json").file_size > MAX_INDEX
                ):
                    raise ValueError("Unsupported offline bundle layout.")
                entries = json.loads(archive.read("index.json"))
                if not isinstance(entries, list) or not 1 <= len(entries) <= 128:
                    raise ValueError("Invalid offline bundle package count.")
                specs, packages = {}, {}
                for signed in entries:
                    doc = self._verify(signed)
                    key = (doc["id"], doc["version"])
                    if key in packages:
                        raise ValueError("Duplicate package version in bundle.")
                    packages[key] = signatures.canonical(signed).decode()
                    for spec in doc["files"].values():
                        if specs.setdefault(spec["sha256"], spec) != spec:
                            raise ValueError("Conflicting signed object sizes.")
                if set(names) != {
                    "index.json",
                    *("objects/" + digest for digest in specs),
                }:
                    raise ValueError(
                        "Bundle entries differ from the signed file inventory."
                    )
                total = sum(spec["bytes"] for spec in specs.values())
                if (
                    total > MAX_BUNDLE
                    or total * 2 + 4 * CHUNK > shutil.disk_usage(self.root).free
                ):
                    raise ValueError(
                        "Insufficient storage for transactional package import."
                    )
                for digest, spec in specs.items():
                    info = archive.getinfo("objects/" + digest)
                    if info.file_size != spec["bytes"]:
                        raise ValueError("Package payload size mismatch.")
                    self.db.execute("DELETE FROM chunks WHERE hash=?", (digest,))
                    index = 0

                    def store(chunk):
                        nonlocal index
                        self.db.execute(
                            "INSERT INTO chunks VALUES(?,?,?)", (digest, index, chunk)
                        )
                        index += 1

                    with archive.open(info) as source:
                        if transfer(source, store, spec["bytes"]) != spec:
                            raise ValueError("Package payload integrity check failed.")
                for (name, version), encoded in packages.items():
                    prior = self.db.execute(
                        "SELECT signed FROM packages WHERE id=? LIMIT 1", (name,)
                    ).fetchone()
                    if (
                        prior
                        and json.loads(prior[0])["signer"]
                        != json.loads(encoded)["signer"]
                    ):
                        raise ValueError(
                            "The package identifier belongs to another signer."
                        )
                    self.db.execute(
                        "INSERT OR IGNORE INTO packages VALUES(?,?,?)",
                        (name, version, encoded),
                    )
                    if self._signed(name, version) != json.loads(encoded):
                        raise ValueError(
                            "An immutable package version already has different content."
                        )
                    self.audit(
                        "import",
                        f"{name}@{version}",
                        self.identity(json.loads(encoded)),
                    )
                return [f"{k}@{v}" for k, v in packages]
        except BadZipFile as error:
            raise ValueError("Invalid offline package archive.") from error

    def _state(self):
        n, parent, roots, active = self.db.execute(
            "SELECT n,parent,roots,active FROM generations ORDER BY n DESC LIMIT 1"
        ).fetchone()
        return n, parent, json.loads(roots), json.loads(active)

    def resolve(self, roots):
        active, visiting = {}, set()

        def visit(name, version):
            if name in visiting or len(visiting) >= 64:
                raise ValueError("Dependency cycle or depth limit.")
            if name in active:
                if active[name] != version:
                    raise ValueError(f"Conflicting dependency versions for {name}.")
                return
            if len(active) >= 512:
                raise ValueError("Installation exceeds the package count limit.")
            signed = self._signed(name, version)
            doc = self._verify(signed)
            if (doc["id"], doc["version"]) != (name, version):
                raise ValueError("Cached package identity mismatch.")
            for spec in doc["files"].values():
                self.contents(spec, lambda _: None)
            visiting.add(name)
            active[name] = version
            for dep, pin in doc["dependencies"].items():
                visit(dep, pin)
            visiting.remove(name)

        for name, version in roots.items():
            visit(name, version)
        return active

    def change(self, action, generation, name=None, version=None):
        self._begin()
        n, parent, roots, before = self._state()
        if type(generation) is not int or generation != n:
            raise ValueError("Package selection changed. Refresh the catalog.")
        previous = n
        if action == "rollback" and name is None and version is None:
            if parent is None:
                raise ValueError("No previous installation to restore.")
            previous, encoded = self.db.execute(
                "SELECT parent,roots FROM generations WHERE n=?", (parent,)
            ).fetchone()
            roots = json.loads(encoded)
        elif (
            action == "install"
            and matches(name, ID, 64)
            and matches(version, VERSION, 32)
        ):
            roots[name] = version
        elif (
            action == "remove"
            and matches(name, ID, 64)
            and version is None
            and name in roots
        ):
            del roots[name]
        else:
            raise ValueError(
                "Choose an exact package or an explicitly installed root to remove."
            )
        active = self.resolve(roots)
        if action == "remove" and name in active:
            raise ValueError("The package is still required by another installation.")
        if (roots, active) != self._state()[2:]:
            self.db.execute(
                "INSERT INTO generations VALUES(?,?,?,?,?,?)",
                (
                    n + 1,
                    previous,
                    json.dumps(roots),
                    json.dumps(active),
                    action,
                    time.time_ns(),
                ),
            )
            # Old permissions never automatically return after a package change or rollback.
            for key, old in before.items():
                if active.get(key) != old:
                    self.db.execute(
                        "DELETE FROM grants WHERE digest=?",
                        (self.identity(self._signed(key, old)),),
                    )
        return self.status()

    @staticmethod
    def identity(signed):
        return sha256(signatures.canonical(signed)).hexdigest()

    def status(self):
        n, parent, roots, active = self._state()
        packages = []
        for (encoded,) in self.db.execute(
            "SELECT signed FROM packages ORDER BY id, version"
        ):
            signed = json.loads(encoded)
            doc = signed["document"]
            packages.append(
                {
                    **{k: v for k, v in doc.items() if k != "files"},
                    "digest": self.identity(signed),
                    "signer": signed["signer"],
                    "bytes": sum(s["bytes"] for s in doc["files"].values()),
                    "active": active.get(doc["id"]) == doc["version"],
                }
            )
        return {
            "generation": n,
            "canRollback": parent is not None,
            "roots": roots,
            "target": self.target,
            "packages": packages,
            "profiles": list(PROFILES),
        }

    def export(self, path, roots):
        self._begin()
        selection = self.resolve(roots)
        signed = [self._signed(k, v) for k, v in sorted(selection.items())]
        self._write_selection(path, signed)

    def _write_selection(self, path, signed):
        index = signatures.canonical(signed)
        objects = {
            spec["sha256"]: spec["bytes"]
            for entry in signed
            for spec in entry["document"]["files"].values()
        }
        if (
            len(signed) > 128
            or len(index) > MAX_INDEX
            or len(objects) > 4096
            or sum(objects.values()) > MAX_BUNDLE
        ):
            raise ValueError(
                "Selection exceeds single-bundle limits. Export it as offline media."
            )
        with bundle_writer(path) as archive:
            seen = set()
            for entry in signed:
                for spec in entry["document"]["files"].values():
                    digest = spec["sha256"]
                    if digest not in seen:
                        with archive.open("objects/" + digest, "w") as out:
                            self.contents(spec, out.write)
                        seen.add(digest)
            archive.writestr("index.json", index)
