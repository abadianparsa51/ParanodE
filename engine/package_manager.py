"""Manage signed offline bundles from the native desktop or a local operator terminal."""

import argparse
import json
from pathlib import Path
import sqlite3
import tempfile

from . import engineering_packages as packages, package_extensions, package_profiles
from . import project_core
from .profile_media import new_directory


def import_media(catalog, directory):
    volumes = sorted(directory.glob("*.paopkg"))
    if not directory.is_dir() or not 1 <= len(volumes) <= 512:
        raise ValueError(
            "Choose offline media containing between one and 512 signed volumes."
        )
    imported = []
    for path in volumes:
        if (
            path.is_symlink()
            or not path.is_file()
            or path.resolve().parent != directory.resolve()
        ):
            raise ValueError(
                "Each offline volume must be a regular file in the selected directory."
            )
        imported.extend(catalog.import_bundle(path))
    return imported


def export_media(catalog, output, roots):
    catalog._begin()
    selection = catalog.resolve(roots)
    with new_directory(output) as directory:
        for name, version in sorted(selection.items()):
            catalog._write_selection(
                directory / (name + ".paopkg"), [catalog._signed(name, version)]
            )
    return {"directory": str(output), "volumes": len(selection)}


def stage(catalog, output, name, version):
    catalog._begin()
    if catalog._state()[3].get(name) != version:
        raise ValueError("Select an active package version before staging its files.")
    selection = catalog.resolve({name: version})
    with new_directory(output) as directory:
        for dep, pin in sorted(selection.items()):
            doc = catalog._signed(dep, pin)["document"]
            for logical, spec in doc["files"].items():
                path = directory / dep / logical
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    catalog.contents(spec, stream.write)
    return {
        "directory": str(output),
        "packages": selection,
        "generation": catalog._state()[0],
    }


def inbox(root):
    path = root / "inbox"
    if path.resolve() != root.resolve() / "inbox":
        raise ValueError("The offline bundle inbox must be a local directory.")
    path.mkdir(exist_ok=True)
    return path


def view(catalog):
    folder = inbox(catalog.root)
    names = [
        p.name
        for p in folder.glob("*.paopkg")
        if packages.safe_name(p.name)
        and p.is_file()
        and p.resolve().parent == folder.resolve()
        and not p.is_symlink()
    ]
    return {**catalog.status(), "bundles": sorted(names)}


def native(data, engine, method, args):
    with packages.registry(data) as catalog:
        if method == "packageCatalog" and not args:
            return view(catalog)
        if method == "packageImport" and set(args) == {"bundle"}:
            name = args["bundle"]
            if (
                not packages.safe_name(name)
                or "/" in name
                or not name.endswith(".paopkg")
            ):
                raise ValueError("Choose a local inbox bundle.")
            folder = inbox(catalog.root)
            path = folder / name
            if (
                not path.is_file()
                or path.is_symlink()
                or path.resolve().parent != folder.resolve()
            ):
                raise ValueError("Choose a regular file in the bundle inbox.")
            catalog.import_bundle(path)
            return view(catalog)
        if method == "packageChange" and set(args) == {
            "action",
            "generation",
            "name",
            "version",
        }:
            catalog.change(**args)
            return view(catalog)
        fields = {"project_id", "expected_revision", "name", "digest"}
        if (
            method == "packagePermission"
            and set(args) == fields | {"permissions", "allow"}
        ) or (method == "packageExecute" and set(args) == fields):
            engine.db.execute("BEGIN IMMEDIATE")
            snap = engine.projects.get(args["project_id"])
            if (
                type(args["expected_revision"]) is not int
                or snap.revision != args["expected_revision"]
            ):
                raise project_core.Conflict(
                    "Reload the project before using the extension."
                )
            if method == "packagePermission":
                return package_extensions.permission(
                    catalog,
                    snap.id,
                    args["name"],
                    args["digest"],
                    args["permissions"],
                    args["allow"],
                )
            evidence = package_extensions.execute(
                catalog, snap, args["name"], args["digest"]
            )
            return engine.record_result(
                snap.id, snap.revision, snap.semantic_hash, "extension", evidence
            )
        raise ValueError("Unsupported package operation or parameters.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path(".work"))
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("trust-key").add_argument("public_key", type=Path)
    for action in ("pack", "publish-profiles"):
        cmd = commands.add_parser(action)
        cmd.add_argument("--output", required=True, type=Path)
        cmd.add_argument("--key", required=True, type=Path)
        if action == "publish-profiles":
            cmd.add_argument("--version", required=True)
            cmd.add_argument("--target", choices=sorted(packages.TARGETS))
        cmd.add_argument(
            "descriptor", type=Path, nargs="*" if action == "publish-profiles" else "+"
        )
    commands.add_parser("import").add_argument("bundle", type=Path)
    commands.add_parser("import-media").add_argument("directory", type=Path)
    inspect = commands.add_parser("inspect-media")
    inspect.add_argument("directory", type=Path)
    inspect.add_argument("--public-key", type=Path, required=True)
    inspect.add_argument("--target", choices=sorted(packages.TARGETS), required=True)
    commands.add_parser("list")
    commands.add_parser("audit")
    for action in ("install", "remove", "export", "export-media", "stage"):
        cmd = commands.add_parser(action)
        cmd.add_argument("name")
        if action != "remove":
            cmd.add_argument("version")
        if action in ("export", "export-media", "stage"):
            cmd.add_argument("--output", required=True, type=Path)
    commands.add_parser("rollback")
    args = cli.parse_args()
    try:
        if args.action == "publish-profiles":
            result = package_profiles.publish(
                args.output, args.key, args.version, args.descriptor, args.target
            )
        elif args.action == "pack":
            packages.pack(args.output, args.descriptor, args.key)
            result = {"bundle": str(args.output)}
        elif args.action == "inspect-media":
            # Cross-target release inspection never opens an installed catalog or executes a payload.
            with tempfile.TemporaryDirectory() as work, packages.registry(
                work
            ) as scratch:
                scratch.target = args.target
                signer = packages.signatures.trust(args.public_key, scratch.keys)
                import_media(scratch, args.directory)
                profiles = {
                    row["id"]: row["version"]
                    for row in scratch.status()["packages"]
                    if row["kind"] == "profile"
                }
                result = {
                    "target": args.target,
                    "signer": signer,
                    "profiles": profiles,
                    "closure": scratch.resolve(profiles),
                }
        else:
            with packages.registry(args.data) as catalog:
                if args.action == "trust-key":
                    result = packages.signatures.trust(args.public_key, catalog.keys)
                    catalog.audit("trust", "local operator", result)
                elif args.action == "import":
                    result = catalog.import_bundle(args.bundle)
                elif args.action == "import-media":
                    result = import_media(catalog, args.directory)
                elif args.action == "export-media":
                    result = export_media(
                        catalog, args.output, {args.name: args.version}
                    )
                elif args.action == "stage":
                    result = stage(catalog, args.output, args.name, args.version)
                elif args.action == "export":
                    catalog.export(args.output, {args.name: args.version})
                    result = {"bundle": str(args.output)}
                elif args.action == "list":
                    result = view(catalog)
                elif args.action == "audit":
                    result = {
                        "packages": list(
                            catalog.db.execute("SELECT * FROM audit ORDER BY rowid")
                        ),
                        "installations": list(
                            catalog.db.execute("SELECT * FROM generations ORDER BY n")
                        ),
                    }
                else:
                    result = catalog.change(
                        args.action,
                        catalog._state()[0],
                        getattr(args, "name", None),
                        getattr(args, "version", None),
                    )
        print(json.dumps(result, indent=2))
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        RuntimeError,
        sqlite3.Error,
    ) as error:
        cli.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
