"""Conservative native-net lowering into the existing checked firmware backend.

Only directly wired bundled modules with legacy-compatible identities are lowered.
Passives, level shifters and multiple profile instances require further backends.
"""

from copy import deepcopy
from . import circuit, component_registry, project_core
from .electrical_guards import ElectricalGuards


def partition_components(components, registry):
    """Separate firmware components from circuit-only components."""

    firmware_components = []
    circuit_components = []

    for component in components:

        profile = component["profile"]
        identity = component["id"]

        contract = registry.get(profile)

        if contract is None:
            raise ValueError(f"Unknown component profile: " f"{identity} ({profile}).")

        supported = contract.get("firmware_supported")

        if supported is True:
            firmware_components.append(component)

        elif supported is False:
            circuit_components.append(component)

        else:
            raise ValueError(f"Missing firmware capability: {profile}.")

    return firmware_components, circuit_components


def lower(project, boards, modules):

    model = project_core.from_legacy(project)
    board = model["hardware"]["board"]

    if board not in boards:
        raise ValueError("Select a supported firmware board.")

    selected = model["hardware"]["components"]
    registry = component_registry.contracts(boards, modules)

    # Validate selected module profiles.
    for component in selected:

        profile = component["profile"]
        identity = component["id"]

        if identity != profile or profile not in modules:
            raise ValueError(
                "Firmware lowering currently requires "
                "one bundled module per profile "
                "with its stable legacy identity."
            )

        # Validate mitigation requirements for every component.
        for signal in modules[profile]["signals"]:

            if signal.get("mitigation"):
                raise ValueError(
                    f"Firmware lowering cannot certify network: "
                    f"board={board}, "
                    f"component={identity}, "
                    f"profile={profile}, "
                    f"signal={signal['name']}, "
                    f"mitigation={signal.get('mitigation')}"
                )

    graph_model = component_registry.with_board(model)

    # Resolve connectivity without inventing GPIO directions.
    graph = circuit.analyze(graph_model, registry)
    guards = ElectricalGuards(graph_model, graph)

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
            raise ValueError(
                "Onboard module native-net lowering " "is not yet supported."
            )

        # Resolve module signals.
        for signal in module["signals"]:

            signal_name = signal["name"]

            ends = memberships.get((identity, signal_name), [])

            pins = [end["pin"] for end in ends if end["component"] == "$board"]

            # Missing board connection.
            if not pins:
                raise ValueError(
                    f"Unconnected module signal: "
                    f"board={board}, "
                    f"component={identity}, "
                    f"signal={signal_name}. "
                    f"Connect this signal to a valid board GPIO."
                )

            # Invalid or ambiguous GPIO connection.
            if len(pins) != 1 or not pins[0].isdigit():
                raise ValueError(
                    f"Invalid GPIO mapping: "
                    f"board={board}, "
                    f"component={identity}, "
                    f"signal={signal_name}, "
                    f"pins={pins}, "
                    f"terminals={ends}"
                )

            pin = pins[0]

            if pin not in resolved[board]["pins"]:
                raise ValueError(f"GPIO {pin} is not available " f"on board {board}.")

            mode = signal["mode"]

            if mode not in ("in", "out", "adc", "pwm", "i2c"):
                raise ValueError(
                    f"Unsupported native firmware protocol: "
                    f"component={identity}, "
                    f"signal={signal_name}, "
                    f"mode={mode}"
                )

            # Prevent signals from sharing power or ground rails.
            for end in ends:

                endpoint = end["component"]

                if endpoint == "$board":
                    continue

                if endpoint in breadboards:
                    continue

                endpoint_module = modules.get(endpoint)

                if endpoint_module is None:
                    raise ValueError(f"Unsupported circuit component: " f"{endpoint}")

                endpoint_signals = {item["name"] for item in endpoint_module["signals"]}

                if end["pin"] not in endpoint_signals:
                    raise ValueError(
                        "A firmware signal cannot share " "a power or ground rail."
                    )

            # Determine GPIO electrical role.
            if mode == "i2c":
                role = "open-drain"

            elif mode in ("in", "adc"):
                role = "input"

            else:
                role = "output"

            # Only compatible open-drain signals may share GPIO.
            if pin in directions and (
                role != "open-drain" or directions[pin] != "open-drain"
            ):
                raise ValueError(
                    f"Multiple firmware signals share " f"a non-bus GPIO: GPIO {pin}"
                )

            directions[pin] = role

            contract = resolved[board]["pins"][pin]
            contract["role"] = role

            if role == "output":
                contract["drive_voltage"] = 3.3

            wiring[f"{identity}.{signal_name}"] = int(pin)

        # Resolve module power and ground rails.
        rails = module.get("rails") or [
            {
                "name": "VCC",
                "mode": "power",
                "rail": ("3V3" if module["voltage"] == 3.3 else "5V"),
            },
            {
                "name": "GND",
                "mode": "ground",
                "rail": "GND",
            },
        ]

        for rail in rails:

            expected = "GND" if rail["mode"] == "ground" else rail["rail"]

            if expected not in ("GND", "3V3"):
                raise ValueError(
                    f"Unsupported native firmware supply: "
                    f"component={identity}, "
                    f"rail={expected}"
                )

            ends = memberships.get((identity, rail["name"]), [])

            if not any(end == {"component": "$board", "pin": expected} for end in ends):
                raise ValueError(
                    f"Unconnected or invalid supply rail: "
                    f"component={identity}, "
                    f"terminal={rail['name']}, "
                    f"expected={expected}"
                )

    # Validate all GPIO nets.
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
                "Native GPIO nets require an "
                "unambiguous supported signal connection."
            )

    # Perform final electrical validation.
    checked = circuit.analyze(graph_model, resolved)

    if checked["errors"]:
        raise ValueError(" ".join(error["message"] for error in checked["errors"]))

    # Generate a firmware-compatible project projection.
    lowered = deepcopy(project)

    lowered["wiring"] = wiring
    lowered["disconnected"] = []

    lowered.pop("engineeringCircuit", None)

    return lowered, checked
