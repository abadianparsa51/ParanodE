"""Versioned electrical contracts adapted from the existing bundled registry.

Unspecified limits remain unknown. Bundled profile declarations are not physical
measurement or independently verified datasheet evidence.
"""

from copy import deepcopy


def contracts(boards, modules):
    result = {}
    for key, module in modules.items():
        pins = {}
        for signal in module["signals"]:
            mode = signal["mode"]
            role = {
                "in": "output",
                "adc": "output",
                "out": "input",
                "pwm": "input",
                "i2c": "open-drain",
            }.get(mode, "unknown")
            if mode == "uart" and signal["name"] == "TX":
                role = "output"
            if mode == "spi" and signal["name"] in ("CLK", "MOSI", "CS", "DC", "RST"):
                role = "input"
            contract = {
                "role": role,
                "signal_mode": mode,
                "nominal_voltage": signal.get("voltage"),
                "specification_status": "bundled-declaration",
                "limits_complete": False,
            }
            if role == "output":
                contract["drive_voltage"] = signal["voltage"]
            if role == "input":
                contract["maximum_voltage"] = signal["voltage"]
            if signal.get("mitigation"):
                contract["required_guard"] = signal.get(
                    "confirmationKey", key + "." + signal["name"]
                )
            pins[signal["name"]] = contract
        rails = module.get("rails")
        if rails is None and not module.get("board"):
            rails = [
                {"name": "VCC", "mode": "power", "rail": str(module["voltage"]) + "V"},
                {"name": "GND", "mode": "ground", "rail": "GND"},
            ]
        for rail in rails or []:
            pins[rail["name"]] = {
                "role": "ground" if rail["mode"] == "ground" else "power-input",
                "specification_status": "bundled-declaration",
                "limits_complete": False,
                "rail": rail["rail"],
                **({"requires_reference": True} if rail["mode"] == "ground" else {}),
            }
        result[key] = {
            "id": key,
            "version": module["version"],
            "name": module["name"],
            "pins": pins,
            "firmware_supported": True,
            "electrical_model": "declared-connectivity-only",
            "current_estimate_ma": module.get("current"),
            "datasheets": deepcopy(module.get("datasheets", [])),
        }
    for key, board in boards.items():
        pins = {
            str(pin): {
                "role": "unknown",
                "maximum_voltage": 3.3,
                "modes": deepcopy(modes) if isinstance(modes, list) else [],
                "restriction": modes if isinstance(modes, str) else None,
                "limits_complete": False,
            }
            for pin, modes in board["pins"].items()
        }
        pins.update(
            {
                "3V3": {
                    "role": "power-output",
                    "drive_voltage": 3.3,
                    "limits_complete": False,
                },
                "GND": {
                    "role": "ground",
                    "ground_reference": True,
                    "limits_complete": False,
                },
            }
        )
        result[key] = {
            "id": key,
            "version": "bundled",
            "name": board["name"],
            "pins": pins,
            "firmware_supported": True,
            "current_estimate_ma": board.get("budget"),
            "specification_status": "bundled-declaration",
            "electrical_model": "declared-connectivity-only",
        }
    for identity, name, parameter, unit, minimum, maximum, primitive in (
        ("ideal-resistor", "Ideal resistor", "resistance", "ohm", 1e-9, 1e12, "R"),
        ("ideal-capacitor", "Ideal capacitor", "capacitance", "F", 1e-15, 1e6, "C"),
        ("ideal-inductor", "Ideal inductor", "inductance", "H", 1e-15, 1e9, "L"),
        (
            "ideal-dc-source",
            "Ideal DC voltage source",
            "voltage",
            "V",
            -1000,
            1000,
            "V",
        ),
    ):
        result[identity] = {
            "id": identity,
            "version": "1.0.0",
            "name": name,
            "firmware_supported": False,
            "electrical_model": "ideal-primitive",
            "specification_status": "declared-ideal-model",
            "physical_part": False,
            "spice_primitive": primitive,
            "parameters": {
                parameter: {
                    "unit": unit,
                    "minimum": minimum,
                    "maximum": maximum,
                    "required": True,
                }
            },
            "pins": (
                {
                    "positive": {
                        "role": "power-output",
                        "drive_parameter": parameter,
                        "limits_complete": True,
                    },
                    "negative": {
                        "role": "ground",
                        "ground_reference": True,
                        "limits_complete": True,
                    },
                }
                if primitive == "V"
                else {
                    "1": {"role": "passive", "limits_complete": True},
                    "2": {"role": "passive", "limits_complete": True},
                }
            ),
        }
    result["ideal-dc-source"]["parameters"]["ac_voltage"] = {
        "unit": "V",
        "minimum": 0,
        "maximum": 1000,
        "required": False,
    }
    return result


def with_board(model):
    result = deepcopy(model)
    if any(c["id"] == "$board" for c in result["hardware"].get("components", [])):
        raise ValueError(
            "The $board component identity is reserved for the selected board."
        )
    result["hardware"].setdefault("components", []).append(
        {"id": "$board", "profile": result["hardware"]["board"]}
    )
    return result
