"""Validate bundled board and driver profiles before loading them."""

import json
import re
from pathlib import Path

from .hardware_config import check_descriptors
from .toolchains import TOOLCHAIN_PROFILES
from .electrical_contracts import validate_contracts

ROOT = Path(__file__).resolve().parent
IDENTIFIER = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
SIGNAL = re.compile(r"[A-Z][A-Z0-9_]*")
MODES = {"in", "out", "pwm", "i2c", "spi", "uart", "adc"}


def require(condition, path, reason):
    if not condition:
        raise ValueError(f"{path.name}: {reason}")


def load_profiles(root=ROOT):
    boards_path = root / "boards.json"
    modules = {}
    boards = {}

    for board in json.loads(boards_path.read_text(encoding="utf-8")):
        key = board["id"]

        require(
            IDENTIFIER.fullmatch(key) and key not in boards,
            boards_path,
            "Invalid or duplicate board identifier.",
        )

        require(
            IDENTIFIER.fullmatch(board["pio"]),
            boards_path,
            f"Invalid PlatformIO target for {key}.",
        )

        require(
            isinstance(board.get("platform"), str)
            and board["platform"] in TOOLCHAIN_PROFILES,
            boards_path,
            f"Unsupported PlatformIO toolchain for {key}.",
        )

        order = board["order"]
        require(
            len(order) == len(set(order)),
            boards_path,
            f"Duplicate GPIO candidates on {key}.",
        )

        for pin in order:
            modes = board["pins"].get(str(pin))
            require(
                type(pin) is int
                and pin >= 0
                and isinstance(modes, list)
                and modes
                and set(modes) <= MODES,
                boards_path,
                f"Invalid GPIO {pin} profile on {key}.",
            )

        boards[key] = board

    for path in sorted((root / "modules").glob("*/manifest.json")):
        module = json.loads(path.read_text(encoding="utf-8"))
        key = module["id"]
        require(
            IDENTIFIER.fullmatch(key)
            and key == path.parent.name
            and key not in modules,
            path,
            "Invalid or duplicate module identifier.",
        )
        require(
            re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", module["version"]),
            path,
            "Expected a MAJOR.MINOR.PATCH version.",
        )
        require(
            module["board"] is None or module["board"] in boards,
            path,
            "Unknown required board.",
        )
        require(
            module["driver"] == "driver.inc" and (path.parent / "driver.inc").is_file(),
            path,
            "A bundled driver.inc is required.",
        )
        require(
            all(
                re.fullmatch(r"(?:[A-Za-z0-9_]+/)?[A-Za-z0-9_]+\.h", item)
                for item in module.get("headers", [])
            ),
            path,
            "Invalid firmware header.",
        )
        if "i2cAddress" in module:
            address = module["i2cAddress"]
            require(
                type(address) is int and 0x08 <= address <= 0x77,
                path,
                "Invalid 7-bit I²C address.",
            )
        names = set()
        for signal in module["signals"]:
            name = signal["name"]
            require(
                SIGNAL.fullmatch(name)
                and name not in names
                and signal["mode"] in MODES,
                path,
                "Invalid or duplicate signal.",
            )
            names.add(name)
        uart = module.get("reservedUart")
        if uart is not None or any(
            signal["mode"] == "uart" for signal in module["signals"]
        ):
            require(
                type(uart) is int and uart in (1, 2),
                path,
                "A UART driver must reserve UART1 or UART2.",
            )
        for key_name in ("metric", "action"):
            capability = module[key_name]
            if capability is not None:
                low, high = capability["range"]
                require(
                    -1000 <= low <= high <= 1000, path, f"Invalid {key_name} range."
                )
                if "initial" in capability:
                    require(
                        low <= capability["initial"] <= high,
                        path,
                        f"Invalid initial {key_name} value.",
                    )
        check_descriptors(module, require, path)
        try:
            validate_contracts(module)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc

        for channel, action in module.get("actions", {}).items():
            require(
                bool(re.fullmatch(r"[a-z][a-z0-9_]*", channel)),
                path,
                "Invalid action channel.",
            )
            low, high = action["range"]
            require(
                type(low) in (int, float)
                and type(high) in (int, float)
                and -1000 <= low <= high <= 1000,
                path,
                "Invalid action channel bounds.",
            )
            require(
                type(action.get("integer", False)) is bool
                and type(action.get("requiresDesign", False)) is bool,
                path,
                "Invalid action channel flags.",
            )
        for channel, metric in module.get("metrics", {}).items():
            require(
                bool(re.fullmatch(r"[a-z][a-z0-9_]*", channel)),
                path,
                "Invalid metric channel.",
            )
            low, high = metric["range"]
            require(
                type(low) in (int, float)
                and type(high) in (int, float)
                and -1000000 <= low <= high <= 1000000,
                path,
                "Invalid metric channel bounds.",
            )
        modules[key] = module
    return boards, modules


if __name__ == "__main__":
    board_profiles, module_profiles = load_profiles()
    print(
        f"Validated {len(board_profiles)} board and {len(module_profiles)} module profiles."
    )
