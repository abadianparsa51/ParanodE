"""Conservative native-net lowering into the existing checked firmware backend.

Only directly wired bundled modules with legacy-compatible identities are lowered.
Passives, level shifters and multiple profile instances require further backends.
"""

from copy import deepcopy
from . import circuit, component_registry, project_core
from .electrical_guards import ElectricalGuards
from .hardware_config import resolve_settings

from .electrical_constraints import (
    ElectricalConstraintEngine,
)

from .electrical_topology import (
    validate_component_usage,
    validate_series_topology,
    validate_bias_topology,
)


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


def resolve_component_settings(
    project,
    firmware_components,
    modules,
):
    """Resolve validated settings including defaults."""

    profiles = [component["profile"] for component in firmware_components]

    overrides, errors = resolve_settings(
        project,
        profiles,
        modules,
    )

    if errors:
        raise ValueError(" ".join(errors))

    resolved = {}

    for component in firmware_components:

        identity = component["id"]
        profile = component["profile"]

        descriptors = modules[profile].get(
            "settings",
            {},
        )

        settings = {
            key: descriptor["default"] for key, descriptor in descriptors.items()
        }

        settings.update(overrides.get(profile, {}))

        resolved[identity] = settings

    return resolved


def evaluate_electrical_constraints(
    firmware_components,
    circuit_components,
    modules,
    board,
    guards,
    settings,
    breadboards=(),
):
    """Evaluate declared contracts and resistor topology."""

    engine = ElectricalConstraintEngine(
        guards,
        board,
    )

    all_results = []

    for component in firmware_components:

        identity = component["id"]
        profile = component["profile"]

        module = modules[profile]

        component_settings = settings[identity]

        results = engine.execute(
            identity,
            module,
            component_settings,
        )

        gpio_mapping = {}

        for result in results:

            if result.gpio is None:
                continue

            previous = gpio_mapping.get(result.terminal)

            if previous is not None and previous != result.gpio:
                raise ValueError(
                    f"Conflicting GPIO mapping: " f"{identity}.{result.terminal}."
                )

            gpio_mapping[result.terminal] = result.gpio

        contracts = {
            (
                constraint["type"],
                constraint["terminal"],
            ): constraint
            for constraint in module.get(
                "electricalConstraints",
                [],
            )
        }

        for result in results:

            kind = result.constraint_type

            if kind == "series-resistor":

                validate_series_topology(
                    guards,
                    result,
                    breadboards,
                )

            elif kind == "bias-resistor":

                gpio = gpio_mapping.get(result.terminal)

                if gpio is None:
                    raise ValueError(
                        f"Missing GPIO mapping: " f"{identity}.{result.terminal}."
                    )

                constraint = contracts[(kind, result.terminal)]

                selector = constraint["railSelector"]

                setting_value = component_settings[selector["setting"]]

                rail = selector["values"][str(setting_value)]

                validate_bias_topology(
                    guards,
                    result,
                    gpio,
                    rail,
                    breadboards,
                )

        all_results.extend(results)

    results = tuple(all_results)

    validate_component_usage(
        circuit_components,
        results,
    )

    return results


def lower(project, boards, modules):

    model = project_core.from_legacy(project)
    board = model["hardware"]["board"]

    if board not in boards:
        raise ValueError("Select a supported firmware board.")

    selected = model["hardware"]["components"]
    registry = component_registry.contracts(boards, modules)

    firmware_components, circuit_components = partition_components(
        selected,
        registry,
    )

    # Validate selected module profiles.
    for component in firmware_components:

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
    breadboards = {item["id"] for item in model["circuit"].get("breadboards", [])}

    settings = resolve_component_settings(
        project,
        firmware_components,
        modules,
    )

    constraint_results = evaluate_electrical_constraints(
        firmware_components=firmware_components,
        circuit_components=circuit_components,
        modules=modules,
        board=boards[board],
        guards=guards,
        settings=settings,
        breadboards=breadboards,
    )
    constraint_gpio_mapping = {
        (result.component_id, result.terminal): result.gpio
        for result in constraint_results
        if result.gpio is not None
    }

    series_connections = {
        (result.component_id, result.terminal): result
        for result in constraint_results
        if result.constraint_type == "series-resistor"
    }

    bias_connections = {
        (result.component_id, result.terminal): result
        for result in constraint_results
        if result.constraint_type == "bias-resistor"
    }
    memberships = {
        (end["component"], end["pin"]): net["terminals"]
        for net in graph["nets"]
        for end in net["terminals"]
    }

    wiring = {}
    resolved = deepcopy(registry)
    directions = {}

    for component in firmware_components:

        identity = component["id"]
        module = modules[component["profile"]]

        if module.get("board"):
            raise ValueError(
                "Onboard module native-net lowering " "is not yet supported."
            )

        # Resolve module signals.
        for signal in module["signals"]:
            signal_name = signal["name"]

            signal_key = (
                identity,
                signal_name,
            )

            ends = memberships.get(
                signal_key,
                [],
            )

            contract_gpio = constraint_gpio_mapping.get(signal_key)

            direct_pins = [end["pin"] for end in ends if end["component"] == "$board"]

            if signal_key in series_connections:

                if contract_gpio is None:
                    raise ValueError(
                        f"Missing validated series GPIO: " f"{identity}.{signal_name}."
                    )

                if direct_pins:
                    raise ValueError(
                        f"Series resistor must not be bypassed: "
                        f"{identity}.{signal_name}."
                    )

                pins = [str(contract_gpio)]

            else:

                pins = direct_pins

                if contract_gpio is not None and pins != [str(contract_gpio)]:
                    raise ValueError(
                        f"GPIO contract mismatch: " f"{identity}.{signal_name}."
                    )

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
            supported_modes = boards[board]["pins"].get(pin)

            if not isinstance(supported_modes, list) or mode not in supported_modes:
                raise ValueError(
                    f"GPIO {pin} does not support " f"{mode} on board {board}."
                )

                # Resolve validated passive components.
            validated_passives = {
                result.resistor_id
                for result in constraint_results
                if (
                    result.component_id == identity
                    and result.terminal == signal_name
                    and result.resistor_id is not None
                )
            }

            # Prevent signals from sharing power or ground rails.
            for end in ends:

                endpoint = end["component"]

                if endpoint == "$board":
                    continue

                if endpoint in breadboards:
                    continue

                if endpoint in validated_passives:
                    continue

                endpoint_module = modules.get(endpoint)

                if endpoint_module is None:
                    raise ValueError(f"Unsupported circuit component: {endpoint}")

                endpoint_signals = {item["name"] for item in endpoint_module["signals"]}

                if end["pin"] not in endpoint_signals:
                    raise ValueError(
                        "A firmware signal cannot share " "a power or ground rail."
                    )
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

    lowered["modules"] = [component["profile"] for component in firmware_components]

    lowered["engineeringComponents"] = deepcopy(firmware_components)

    lowered["wiring"] = wiring

    lowered["disconnected"] = []

    lowered.pop("engineeringCircuit", None)

    return lowered, checked
