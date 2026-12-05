"""Build Proximity LED in two clean directories and compare ESP32 image hashes."""

import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

from engine.project import new_project, write_firmware


def build(path):
    write_firmware(new_project("proximity-led"), path)
    subprocess.run(
        [sys.executable, "-m", "platformio", "run", "-d", str(path)], check=True
    )
    return (path / ".pio/build/paos/firmware.bin").read_bytes()


def main():
    with tempfile.TemporaryDirectory(prefix="paos-repro-") as directory:
        directory = Path(directory)
        first = build(directory / "first")
        second = build(directory / "second")
    for name, payload in (("first", first), ("second", second)):
        print(
            f"{name}: {len(payload)} bytes SHA-256 {hashlib.sha256(payload).hexdigest()}"
        )
    if first != second:
        changed = [
            index
            for index, (left, right) in enumerate(zip(first, second))
            if left != right
        ]
        print(
            f"Different overlapping bytes: {len(changed)}. First differing offsets: {changed[:8]}"
        )
        print("Independent clean-build hashes differ.")
        return 1
    print("Independent clean builds match on this host.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
