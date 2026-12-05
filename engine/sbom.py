"""Describe the components observed in a PA OS firmware build."""

from datetime import datetime, timezone
from uuid import UUID


def build_inventory(manifest):
    platform, platform_version = manifest["platform"].split("@", 1)
    toolchain = [
        {
            "type": "framework" if name.startswith("framework-") else "application",
            "name": name,
            "version": version,
        }
        for name, version in sorted(manifest.get("toolPackages", {}).items())
    ]
    modules = [
        {
            "type": "library",
            "name": name,
            "version": entry["version"],
            "hashes": [{"alg": "SHA-256", "content": entry["sha256"]}],
        }
        for name, entry in sorted(manifest["packages"]["modules"].items())
    ]
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "serialNumber": f"urn:uuid:{UUID(hex=manifest['id'])}",
        "metadata": {
            "timestamp": datetime.fromtimestamp(
                manifest["created_ms"] / 1000, timezone.utc
            ).isoformat(),
            "lifecycles": [{"phase": "build"}],
            "component": {
                "type": "firmware",
                "name": f"PA OS {manifest['board']} firmware",
                "version": manifest["revision"],
                "hashes": [
                    {
                        "alg": "SHA-256",
                        "content": manifest["images"]["firmware.bin"]["sha256"],
                    }
                ],
            },
            "tools": {
                "components": [
                    {
                        "type": "framework",
                        "name": platform,
                        "version": platform_version,
                    },
                    *toolchain,
                ]
            },
            "properties": [
                {
                    "name": "paos:inventory:scope",
                    "value": "Resolved PlatformIO tools and selected PA OS module sources",
                }
            ],
        },
        "components": modules,
        "compositions": [{"aggregate": "incomplete"}],
    }
