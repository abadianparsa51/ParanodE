"""Versioned firmware toolchain definitions for ParanodE."""

LEGACY_PLATFORM = "espressif32@6.10.0"
C6_PLATFORM = "espressif32@8.0.0"

TOOLCHAIN_PROFILES = {
    LEGACY_PLATFORM: {
        "owner": "platformio",
        "platform": "espressif32",
        "version": "6.10.0",
        "framework": "arduino",
        "arduino_core": "2.0.17",
        "packages": {
            "framework-arduinoespressif32": (
                "platformio",
                "3.20017.241212+sha.dcc1105b",
            ),
            "tool-esptoolpy": (
                "platformio",
                "1.40501.0",
            ),
            "tool-scons": (
                "platformio",
                "4.40801.0",
            ),
            "toolchain-xtensa-esp32": (
                "espressif",
                "8.4.0+2021r2-patch5",
            ),
            "toolchain-xtensa-esp32s3": (
                "espressif",
                "8.4.0+2021r2-patch5",
            ),
            "toolchain-riscv32-esp": (
                "espressif",
                "8.4.0+2021r2-patch5",
            ),
        },
    },
    C6_PLATFORM: {
        "owner": "platformio",
        "platform": "espressif32",
        "version": "8.0.0",
        "framework": "arduino",
        "arduino_core": "3.3.12",
        "packages": {
            "framework-arduinoespressif32": (
                "platformio",
                "4.30312.261024",
            ),
            "framework-arduinoespressif32-esp32c6-libs": (
                "platformio",
                "3.3.12",
            ),
            "toolchain-riscv32-esp": (
                "platformio",
                "14.2.0+20260121",
            ),
            "tool-esptool": (
                "platformio",
                "2.50400.0",
            ),
            "tool-scons": (
                "platformio",
                "4.41101.0",
            ),
        },
    },
}


def get_toolchain(platform_id):
    if platform_id not in TOOLCHAIN_PROFILES:
        raise ValueError(f"Unsupported toolchain: {platform_id}")

    return TOOLCHAIN_PROFILES[platform_id]


def get_board_toolchain(board):
    return get_toolchain(board["platform"])


def get_package_pins(platform_id):
    return dict(get_toolchain(platform_id)["packages"])
