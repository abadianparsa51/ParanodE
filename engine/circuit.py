"""UI-independent net graph and declared electrical validation.

Only wires and declared breadboard conductors merge nodes. Passive parts never
short their terminals merely because their package spans two holes.
"""

from collections import defaultdict
import math
import re

ROLES = {
    "input",
    "output",
    "open-drain",
    "power-input",
    "power-output",
    "ground",
    "passive",
    "unknown",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reference(value):
    require(
        isinstance(value, dict)
        and set(value) == {"component", "pin"}
        and all(isinstance(value[k], str) and 1 <= len(value[k]) <= 128 for k in value),
        "Invalid terminal reference.",
    )
    return value["component"], value["pin"]


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class Nets:
    def __init__(self):
        self.parent = {}

    def find(self, key):
        self.parent.setdefault(key, key)
        origin = key
        while self.parent[key] != key:
            key = self.parent[key]
        while self.parent[origin] != origin:
            following = self.parent[origin]
            self.parent[origin] = key
            origin = following
        return key

    def join(self, first, second):
        a, b = self.find(first), self.find(second)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def breadboard_contract(board):
    require(
        isinstance(board, dict)
        and set(board) == {"id", "rows", "strips", "rails", "placements"},
        "Breadboard requires explicit conductor geometry and placements.",
    )
    identity = board["id"]
    require(
        isinstance(identity, str)
        and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", identity),
        "Invalid breadboard identity.",
    )
    rows, strips, rails, placements = (
        board[key] for key in ("rows", "strips", "rails", "placements")
    )
    require(
        type(rows) is int
        and 1 <= rows <= 100
        and isinstance(strips, list)
        and 1 <= len(strips) <= 8,
        "Breadboard rows/strips exceed supported bounds.",
    )
    columns = []
    for strip in strips:
        require(
            isinstance(strip, list)
            and 1 <= len(strip) <= 10
            and all(isinstance(c, str) and re.fullmatch(r"[a-z]", c) for c in strip),
            "Invalid terminal-strip columns.",
        )
        columns.extend(strip)
    require(
        len(columns) == len(set(columns)),
        "A breadboard column belongs to multiple strips.",
    )
    pins, conductors = {}, []
    for row in range(1, rows + 1):
        for strip in strips:
            group = [c + str(row) for c in strip]
            conductors.append(group)
            for hole in group:
                pins[hole] = {"role": "passive"}
    require(
        isinstance(rails, list) and len(rails) <= 16,
        "Invalid breadboard rail geometry.",
    )
    for rail in rails:
        require(
            isinstance(rail, dict)
            and set(rail) == {"id", "holes"}
            and isinstance(rail["id"], str)
            and isinstance(rail["holes"], list)
            and 1 <= len(rail["holes"]) <= 100,
            "Each rail segment must declare its holes.",
        )
        group = []
        for hole in rail["holes"]:
            require(
                isinstance(hole, str)
                and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}", hole)
                and hole not in pins,
                "Duplicate or invalid breadboard rail hole.",
            )
            pins[hole] = {"role": "passive"}
            group.append(hole)
        conductors.append(group)
    require(
        isinstance(placements, list) and len(placements) <= 256,
        "Too many breadboard placements.",
    )
    return identity, pins, conductors, placements


def analyze(model, registry):
    """Registry owns electrical contracts; project wires cannot override pin limits."""
    require(
        isinstance(model, dict)
        and isinstance(model.get("hardware"), dict)
        and isinstance(model.get("circuit"), dict),
        "Invalid circuit model.",
    )
    circuit = model["circuit"]
    components = model["hardware"].get("components", [])
    require(
        isinstance(components, list) and len(components) <= 256,
        "Circuit exceeds the component limit.",
    )
    terminals, specifications, errors, warnings = {}, {}, [], []
    identities = set()
    for component in components:
        require(
            isinstance(component, dict)
            and isinstance(component.get("id"), str)
            and component["id"] not in identities,
            "Component identities must be unique.",
        )
        identity = component["id"]
        identities.add(identity)
        profile = registry.get(component.get("profile"))
        require(
            isinstance(profile, dict) and isinstance(profile.get("pins"), dict),
            "Circuit component has no registered electrical contract.",
        )
        specifications[identity] = profile
        parameters = component.get("parameters", {})
        require(isinstance(parameters, dict), "Component parameters must be an object.")
        descriptors = profile.get("parameters", {})
        if descriptors:
            require(
                set(parameters) <= set(descriptors),
                "Unrecognized component model parameter.",
            )
        for name, descriptor in descriptors.items():
            require(
                name in parameters or not descriptor.get("required"),
                "A required component model parameter is missing.",
            )
            if name in parameters:
                require(
                    finite(parameters[name])
                    and descriptor["minimum"]
                    <= parameters[name]
                    <= descriptor["maximum"],
                    "Component model parameter exceeds supported numerical bounds.",
                )
        for pin, contract in profile["pins"].items():
            require(
                isinstance(pin, str)
                and isinstance(contract, dict)
                and contract.get("role") in ROLES,
                "Invalid registry pin contract.",
            )
            for bound in ("minimum_voltage", "maximum_voltage", "drive_voltage"):
                require(
                    bound not in contract or finite(contract[bound]),
                    "Electrical limits must be finite numbers.",
                )
            resolved = dict(contract)
            if "drive_parameter" in resolved:
                require(
                    resolved["drive_parameter"] in parameters,
                    "A source voltage parameter is missing.",
                )
                resolved["drive_voltage"] = parameters[resolved["drive_parameter"]]
            terminals[(identity, pin)] = resolved
    net = Nets()
    for terminal in terminals:
        net.find(terminal)
    breadboards = circuit.get("breadboards", [])
    require(
        isinstance(breadboards, list) and len(breadboards) <= 8, "Too many breadboards."
    )
    placements = []
    for board in breadboards:
        identity, pins, conductors, placed = breadboard_contract(board)
        require(
            identity not in identities, "Breadboard and component identities conflict."
        )
        identities.add(identity)
        for pin, contract in pins.items():
            terminals[(identity, pin)] = contract
            net.find((identity, pin))
        for conductor in conductors:
            for hole in conductor[1:]:
                net.join((identity, conductor[0]), (identity, hole))
        for placement in placed:
            require(
                isinstance(placement, dict) and set(placement) == {"terminal", "hole"},
                "Invalid breadboard pin placement.",
            )
            endpoint = reference(placement["terminal"])
            hole = (identity, placement["hole"])
            require(
                endpoint in terminals and hole in terminals and endpoint[0] != identity,
                "Placement references an unknown component pin or hole.",
            )
            placements.append((endpoint, hole))
    occupied = set()
    placed_pins = set()
    for endpoint, hole in placements:
        require(
            hole not in occupied and endpoint not in placed_pins,
            "A hole or component pin is occupied more than once.",
        )
        occupied.add(hole)
        placed_pins.add(endpoint)
        net.join(endpoint, hole)
    declared = circuit.get("nets", [])
    require(
        isinstance(declared, list) and len(declared) <= 2048,
        "Circuit exceeds the net limit.",
    )
    names = set()
    for wire in declared:
        require(
            isinstance(wire, dict)
            and set(wire) <= {"id", "name", "terminals"}
            and {"id", "terminals"} <= set(wire)
            and isinstance(wire["id"], str)
            and wire["id"]
            and wire["id"] not in names,
            "Nets need unique stable identities.",
        )
        names.add(wire["id"])
        ends = wire["terminals"]
        require(
            isinstance(ends, list) and 2 <= len(ends) <= 256,
            "Each net needs 2–256 terminals.",
        )
        keys = [reference(endpoint) for endpoint in ends]
        require(
            len(keys) == len(set(keys)) and all(key in terminals for key in keys),
            "Net references duplicate or unknown terminals.",
        )
        for key in keys[1:]:
            net.join(keys[0], key)
    groups = defaultdict(list)
    for endpoint in terminals:
        groups[net.find(endpoint)].append(endpoint)
    result = []
    for members in sorted(groups.values(), key=lambda members: sorted(members)):
        members = sorted(members)
        contracts = [terminals[key] for key in members]
        drivers = [
            (key, terminals[key])
            for key in members
            if terminals[key]["role"] in ("output", "power-output")
        ]
        grounds = [key for key in members if terminals[key]["role"] == "ground"]
        code = "|".join(component + ":" + pin for component, pin in members)
        if any(c.get("requires_reference") is True for c in contracts) and not any(
            c.get("ground_reference") is True for c in contracts
        ):
            errors.append(
                {
                    "code": "missing-ground",
                    "net": code,
                    "message": "Module ground is not connected to a registered ground reference.",
                }
            )
        if len(drivers) > 1:
            errors.append(
                {
                    "code": "output-contention",
                    "net": code,
                    "message": "Multiple active output drivers share a declared electrical net.",
                }
            )
        if grounds and any(
            abs(contract.get("drive_voltage", 0)) > 0 for _, contract in drivers
        ):
            errors.append(
                {
                    "code": "supply-short",
                    "net": code,
                    "message": "A positive driven supply/output is shorted to ground.",
                }
            )
        supplied = [
            contract["drive_voltage"]
            for _, contract in drivers
            if "drive_voltage" in contract
        ]
        if grounds:
            supplied.append(0)
        for key in members:
            contract = terminals[key]
            role = contract["role"]
            if role in ("input", "power-input"):
                if not drivers and not grounds:
                    errors.append(
                        {
                            "code": (
                                "missing-power"
                                if role == "power-input"
                                else "floating-input"
                            ),
                            "terminal": {"component": key[0], "pin": key[1]},
                            "message": "No declared source drives this terminal.",
                        }
                    )
                for voltage in supplied:
                    if (
                        "minimum_voltage" in contract
                        and voltage < contract["minimum_voltage"]
                        or "maximum_voltage" in contract
                        and voltage > contract["maximum_voltage"]
                    ):
                        errors.append(
                            {
                                "code": "voltage-incompatible",
                                "terminal": {"component": key[0], "pin": key[1]},
                                "message": "Declared source voltage is outside the registered input limits.",
                            }
                        )
            if role == "unknown":
                warnings.append(
                    {
                        "code": "unknown-pin-behavior",
                        "terminal": {"component": key[0], "pin": key[1]},
                        "message": "Electrical direction/limits are not verified for this pin.",
                    }
                )
        if any(c.get("limits_complete") is False for c in contracts):
            warnings.append(
                {
                    "code": "incomplete-electrical-limits",
                    "net": code,
                    "message": "Registered nominal values do not cover every absolute/timing/current limit.",
                }
            )
        if any(c["role"] == "open-drain" for c in contracts) and not any(
            c.get("pull_up") is True for c in contracts
        ):
            warnings.append(
                {
                    "code": "pull-up-unverified",
                    "net": code,
                    "message": "Open-drain net has no registered pull-up path; confirm its physical network.",
                }
            )
        result.append(
            {"id": code, "terminals": [{"component": a, "pin": b} for a, b in members]}
        )
    return {
        "scope": "declared-electrical-connectivity",
        "physical_verified": False,
        "nets": result,
        "errors": errors,
        "warnings": warnings,
        "coverage": {
            "terminal_count": len(terminals),
            "unknown_terminals": sum(
                c["role"] == "unknown" for c in terminals.values()
            ),
        },
    }
