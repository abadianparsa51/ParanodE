"""Capability-limited extensions for native PEE. Grants bind one project and one signed envelope."""

import io
import json
import importlib.metadata
from pathlib import Path
import sys
import tempfile

from . import tool_process
from .engineering_packages import ID, DIGEST, matches, signatures


def current(catalog, name, digest):
    if not matches(name, ID, 64) or not matches(digest, DIGEST, 64):
        raise ValueError("Select an installed extension by identity and signed digest.")
    catalog._begin()
    active = catalog._state()[3]
    if name not in active:
        raise ValueError("The extension is inactive.")
    signed = catalog._signed(name, active[name])
    doc = catalog._verify(signed)
    if (
        doc["kind"] != "extension"
        or doc["id"] != name
        or catalog.identity(signed) != digest
    ):
        raise ValueError(
            "Extension identity changed. Review the current signed version."
        )
    # Revoking a dependency publisher must also disable its dependent extension.
    catalog.resolve({name: doc["version"]})
    return signed


def permission(catalog, project, name, digest, permissions, allow):
    signed = current(catalog, name, digest)
    if permissions != signed["document"]["permissions"] or type(allow) is not bool:
        raise ValueError("Review and confirm the exact requested permissions.")
    if allow:
        catalog.db.execute(
            "INSERT OR IGNORE INTO grants VALUES(?,?)", (project, digest)
        )
    else:
        catalog.db.execute(
            "DELETE FROM grants WHERE project=? AND digest=?", (project, digest)
        )
    catalog.audit("grant" if allow else "revoke", project, digest)
    return {"project_id": project, "digest": digest, "granted": allow}


def projection(snapshot, capabilities):
    model = snapshot.model
    data = {}
    if "project.identity" in capabilities:
        data["project.identity"] = {
            "id": snapshot.id,
            "revision": snapshot.revision,
            "name": model["metadata"]["name"],
        }
    if "hardware.summary" in capabilities:
        data["hardware.summary"] = {
            "board": model["hardware"]["board"],
            "components": [part["profile"] for part in model["hardware"]["components"]],
        }
    if "scenario.summary" in capabilities:
        data["scenario.summary"] = {"rules": len(model["behavior"].get("rules", []))}
    return data


def isolated_wasm(catalog, doc, inputs):
    try:
        runtime = importlib.metadata.distribution("wasmtime")
    except importlib.metadata.PackageNotFoundError as error:
        raise RuntimeError(
            "The optional Wasmtime extension runtime is unavailable."
        ) from error
    if runtime.version != "51.0.0":
        raise RuntimeError(
            "The installed Wasmtime version differs from the supported runtime."
        )
    spec = doc["files"]["extension.wasm"]
    memory = doc["memory_mib"]
    if spec["bytes"] > 256 * 1024 or not 1 <= memory <= 32:
        raise ValueError(
            "WebAssembly extensions require at most 256 KiB of code and 1?32 MiB of linear memory."
        )
    with tempfile.TemporaryDirectory(prefix="paos-wasm-") as work:
        with (Path(work) / "extension.wasm").open("wb") as stream:
            catalog.contents(spec, stream.write)
        (Path(work) / "input.json").write_bytes(signatures.canonical(inputs))
        output = []

        def capture(line):
            if len(output) >= 1 or len(line) > 4000:
                raise ValueError("Extension worker output exceeded its status limit.")
            output.append(line)

        argv = [
            sys.executable,
            "-I",
            str(Path(__file__).with_name("wasm_worker.py").resolve()),
            str(runtime.locate_file("").resolve()),
            str(memory),
        ]
        rc = tool_process.run(argv, capture, cwd=work, timeout=8)
        if rc:
            raise RuntimeError(
                "WebAssembly extension failed: "
                + (output[0][:300] if output else str(rc))
            )
        return json.loads((Path(work) / "result.json").read_bytes())


def execute(catalog, snapshot, name, digest):
    signed = current(catalog, name, digest)
    doc = signed["document"]
    if not catalog.db.execute(
        "SELECT 1 FROM grants WHERE project=? AND digest=?", (snapshot.id, digest)
    ).fetchone():
        raise ValueError(
            "Explicit permission for this project and signed version is required."
        )
    inputs = projection(snapshot, doc["permissions"])
    if "queries.json" in doc["files"]:
        spec = doc["files"]["queries.json"]
        if spec["bytes"] > 8192:
            raise ValueError("Extension query exceeds 8 KiB.")
        stream = io.BytesIO()
        catalog.contents(spec, stream.write)
        fields = json.loads(stream.getvalue())
        if (
            not isinstance(fields, list)
            or not 1 <= len(fields) <= len(inputs)
            or not all(isinstance(k, str) and k in inputs for k in fields)
            or len(set(fields)) != len(fields)
        ):
            raise ValueError("The query must select only granted project fields.")
        result = {k: inputs[k] for k in fields}
        backend = "project-query/1"
    else:
        result = isolated_wasm(catalog, doc, inputs)
        backend = "wasmtime/51.0.0"
    catalog.audit("execute", snapshot.id, digest)
    return {
        "package": name,
        "version": doc["version"],
        "signer": signed["signer"],
        "digest": digest,
        "permissions": doc["permissions"],
        "backend": backend,
        "output": result,
    }
