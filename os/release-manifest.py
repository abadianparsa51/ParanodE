"""Write the integrity manifest for already produced PA OS distribution artifacts."""

import argparse
import hashlib
import json
from pathlib import Path


def artifact(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return {"bytes": path.stat().st_size, "sha256": digest.hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    package = json.loads((Path(__file__).resolve().parents[1] / "package.json").read_text(encoding="utf-8"))
    result = root / "verification" / "result.json"
    evidence = json.loads(result.read_text(encoding="utf-8")) if result.is_file() else {}
    destination = root / "release-manifest.json"
    files = {
        path.relative_to(root).as_posix(): artifact(path) for path in sorted(root.rglob("*"))
        if path.is_file() and path != destination and path.name != "release-manifest.sig"
    }
    if not any(name.endswith(".iso") for name in files):
        parser.error("The release directory does not contain an ISO.")
    document = {
        "schema": 1,
        "release": package["version"],
        "architecture": "amd64",
        "artifacts": files,
        "verification": {key: evidence.get(key) is True for key in ("bios", "uefi", "offline_compile", "persistence")},
    }
    destination.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
