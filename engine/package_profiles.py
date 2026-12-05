"""Publish the bundled UPM registry and pinned installation profiles from prepared packages."""

import json
from pathlib import Path
import tempfile

from . import engineering_packages as packages, package_sdk, project

REQUIREMENTS = {
    "core-engineering": ("hardware-registry",),
    "embedded-development": ("core-engineering", "platformio", "esp32-toolchain"),
    "pcb-engineering": ("core-engineering", "kicad"),
    "digital-logic": ("core-engineering", "iverilog", "ghdl", "yosys"),
    "iot-engineering": ("core-engineering", "mosquitto", "gpsd"),
    "mechanical-engineering": ("core-engineering", "freecad"),
    "advanced-simulation": ("core-engineering", "ngspice", "verilator"),
    "full-workstation": tuple(
        p
        for p in packages.PROFILES
        if p not in {"core-engineering", "full-workstation"}
    ),
}
DEBIAN_TOOLS = {
    "core-engineering": ("python3", "python3-pyside6.qtquick", "openssl"),
    "embedded-development": ("gcc-avr", "avrdude", "gcc-arm-none-eabi"),
    "pcb-engineering": ("kicad",),
    "digital-logic": ("iverilog", "ghdl", "yosys"),
    "iot-engineering": ("mosquitto", "gpsd"),
    "mechanical-engineering": ("freecad",),
    "advanced-simulation": ("ngspice", "verilator"),
}


def publish(
    output,
    key,
    version,
    descriptors=(),
    target=None,
    profile_tools=None,
    expected_files=None,
):
    """Include supplied vendor payloads. Missing requirements stay visible and produce no installable profile."""
    boards, modules = package_sdk.load_profiles()
    root = package_sdk.ROOT
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        base = {
            "format": "paranode.package/1",
            "version": version,
            "targets": ["portable"],
            "source": "ParanodE OS bundled engineering registry",
            "license": "MIT",
            "memory_mib": 0,
            "permissions": [],
            "dependencies": {},
        }
        pins, inputs = {}, []

        def add(doc):
            name = doc["id"]
            if name in pins:
                raise ValueError(f"Duplicate package in publication: {name}.")
            pins[name] = doc["version"]
            path = work / (name + ".json")
            path.write_text(json.dumps(doc), encoding="utf-8")
            inputs.append(path)

        for descriptor in descriptors:
            doc = json.loads(descriptor.read_bytes())
            if not packages.matches(doc.get("id"), packages.ID, 64):
                raise ValueError("Invalid publisher package identity.")
            if (
                doc["targets"] != ["portable"]
                and (target or packages.host_target()) not in doc["targets"]
            ):
                raise ValueError(
                    "Supplied package is incompatible with the publishing target."
                )
            doc["files"] = {
                name: str((descriptor.parent / local).resolve())
                for name, local in doc["files"].items()
            }
            add(doc)
        files = {
            "boards.json": str(root / "boards.json"),
            "LICENSE": str(root.parent / "LICENSE"),
        }
        for identity in modules:
            driver = work / (identity + ".inc")
            driver.write_bytes(project.driver_source(identity).encode())
            files[f"modules/{identity}/driver.inc"] = str(driver)
            files[f"modules/{identity}/manifest.json"] = str(
                root / "modules" / identity / "manifest.json"
            )
        # package_lock and the firmware compiler use the same expanded driver and versioned manifests.
        index = work / "locks.json"
        index.write_text(
            json.dumps(
                {board: project.package_lock(board, modules) for board in boards}
            )
        )
        files["locks.json"] = str(index)
        add(
            {
                **base,
                "id": "hardware-registry",
                "kind": "component",
                "capabilities": ["hardware.catalog"],
                "files": files,
            }
        )
        query = work / "queries.json"
        query.write_text('["hardware.summary"]')
        add(
            {
                **base,
                "id": "hardware-inspector",
                "kind": "extension",
                "capabilities": ["hardware.inspect"],
                "permissions": ["hardware.summary"],
                "files": {"queries.json": str(query)},
                "dependencies": {"hardware-registry": version},
            }
        )
        missing = {}
        for name, required in REQUIREMENTS.items():
            additional = (profile_tools or {}).get(name, ())
            required = (*required, *additional)
            unavailable = sorted(set(required) - pins.keys())
            if unavailable:
                missing[name] = unavailable
                continue
            add(
                {
                    **base,
                    "id": name,
                    "kind": "profile",
                    "capabilities": [name],
                    "targets": (
                        ["portable"]
                        if name == "core-engineering" and not additional
                        else [target or packages.host_target()]
                    ),
                    "files": {},
                    "dependencies": {dep: pins[dep] for dep in required},
                }
            )
        packages.pack(output, inputs, key, expected_files=expected_files)
        return {"published": pins, "missing_profile_dependencies": missing}
