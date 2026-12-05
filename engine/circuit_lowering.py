"""Conservative native-net lowering into the existing checked firmware backend.

Only directly wired bundled modules with legacy-compatible identities are lowered.
Passives, level shifters and multiple profile instances require further backends.
"""

from copy import deepcopy
from . import circuit, component_registry, project_core


def lower(project, boards, modules):
    model = project_core.from_legacy(project)
    board = model["hardware"]["board"]
    if board not in boards:
        raise ValueError("Select a supported firmware board.")
    selected = model["hardware"]["components"]
    registry = component_registry.contracts(boards, modules)
    for component in selected:
        profile = component["profile"]
        identity = component["id"]
        if identity != profile or profile not in modules:
            raise ValueError(
                "Firmware lowering currently requires one bundled module per profile with its stable legacy identity."
            )
        if any(signal.get("mitigation") for signal in modules[profile]["signals"]):
            raise ValueError(
                "Firmware lowering cannot certify a required resistor/driver/level-shifter network."
            )
    graph_model = component_registry.with_board(model)
    # First resolve connectivity without inventing direction for configurable GPIOs.
    graph = circuit.analyze(graph_model, registry)
    memberships = {
        (end["component"], end["pin"]): net["terminals"]
        for net in graph["nets"]
        for end in net["terminals"]
    }
    wiring = {}
    resolved = deepcopy(registry)
    directions = {}
    breadboards = {item["id"] for item in model["circuit"].get("breadboards", [])}
    for component in selected:
        identity = component["id"]
        module = modules[component["profile"]]
        if module.get("board"):
            raise ValueError("Onboard module native-net lowering is not yet supported.")
        for signal in module["signals"]:
            ends = memberships[(identity, signal["name"])]
            pins = [end["pin"] for end in ends if end["component"] == "$board"]
            if len(pins) != 1 or not pins[0].isdigit():
                raise ValueError(
                    "Every module signal must resolve to exactly one board GPIO."
                )
            pin = pins[0]
            mode = signal["mode"]
            if mode not in ("in", "out", "adc", "pwm", "i2c"):
                raise ValueError(
                    "This signal protocol does not yet have a native firmware lowering contract."
                )
            if any(
                end["component"] != "$board"
                and end["component"] not in breadboards
                and end["pin"]
                not in {s["name"] for s in modules[end["component"]]["signals"]}
                for end in ends
            ):
                raise ValueError(
                    "A firmware signal cannot share a power or ground rail."
                )
            role = (
                "open-drain"
                if mode == "i2c"
                else (
                    "input"
                    if mode in ("in", "adc")
                    or (mode == "uart" and signal["name"] == "TX")
                    else "output"
                )
            )
            if pin in directions and (
                role != "open-drain" or directions[pin] != "open-drain"
            ):
                raise ValueError("Multiple firmware signals share a non-bus GPIO.")
            directions[pin] = role
            contract = resolved[board]["pins"][pin]
            contract["role"] = role
            if role == "output":
                contract["drive_voltage"] = 3.3
            wiring[identity + "." + signal["name"]] = int(pin)
        rails = module.get("rails") or [
            {
                "name": "VCC",
                "mode": "power",
                "rail": "3V3" if module["voltage"] == 3.3 else "5V",
            },
            {"name": "GND", "mode": "ground", "rail": "GND"},
        ]
        for rail in rails:
            expected = "GND" if rail["mode"] == "ground" else rail["rail"]
            if expected not in ("GND", "3V3"):
                raise ValueError(
                    "Native firmware supply requires an explicitly supported board rail."
                )
            ends = memberships[(identity, rail["name"])]
            if not any(end == {"component": "$board", "pin": expected} for end in ends):
                raise ValueError(
                    "Native module supply/ground must connect to the declared board rail."
                )
    for net in graph["nets"]:
        gpio = [
            end["pin"]
            for end in net["terminals"]
            if end["component"] == "$board" and end["pin"].isdigit()
        ]
        if len(gpio) > 1 or any(
            pin not in directions for pin in gpio if len(net["terminals"]) > 1
        ):
            raise ValueError(
                "Native GPIO nets require an unambiguous supported signal connection."
            )
    checked = circuit.analyze(graph_model, resolved)
    if checked["errors"]:
        raise ValueError(" ".join(error["message"] for error in checked["errors"]))
    lowered = deepcopy(project)
    lowered["wiring"] = wiring
    lowered["disconnected"] = []
    lowered.pop("engineeringCircuit", None)
    return lowered, checked
