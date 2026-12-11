"""Resolve declared resistor paths between electrical nets."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class ResistorPath:
    component_id: str
    resistance: float


class ElectricalGuards:

    def __init__(self, model, graph):

        self.components = {
            component["id"]: component for component in model["hardware"]["components"]
        }

        self.memberships = {}

        for net in graph["nets"]:

            for terminal in net["terminals"]:

                key = (
                    terminal["component"],
                    terminal["pin"],
                )

                self.memberships[key] = net["id"]

    def net_of(self, component_id, pin):

        return self.memberships.get((component_id, pin))

    def same_net(self, first, second):

        first_net = self.net_of(*first)
        second_net = self.net_of(*second)

        return (
            first_net is not None and second_net is not None and first_net == second_net
        )

    def resistor_paths(self, first, second):

        first_net = self.net_of(*first)
        second_net = self.net_of(*second)

        if first_net is None or second_net is None:
            return []

        if first_net == second_net:
            return []

        paths = []

        for identity, component in self.components.items():

            if component["profile"] != "ideal-resistor":
                continue

            resistance = component.get("parameters", {}).get("resistance")

            if (
                type(resistance) not in (int, float)
                or not math.isfinite(resistance)
                or resistance <= 0
            ):
                continue

            pin_one = self.net_of(identity, "1")
            pin_two = self.net_of(identity, "2")

            if (pin_one == first_net and pin_two == second_net) or (
                pin_two == first_net and pin_one == second_net
            ):

                paths.append(
                    ResistorPath(
                        component_id=identity,
                        resistance=resistance,
                    )
                )

        return paths

    def require_resistor(
        self,
        first,
        second,
        minimum,
        maximum,
    ):

        paths = self.resistor_paths(first, second)

        if len(paths) != 1:
            raise ValueError(
                "Expected exactly one declared resistor "
                f"between {first} and {second}."
            )

        path = paths[0]

        if not minimum <= path.resistance <= maximum:
            raise ValueError(
                f"Invalid resistance: {path.resistance} ohm. "
                f"Expected {minimum} to {maximum} ohm."
            )

        return path

    def require_pull_up(
        self,
        component_id,
        signal,
        minimum,
        maximum,
    ):

        return self.require_resistor(
            (component_id, signal),
            ("$board", "3V3"),
            minimum,
            maximum,
        )

    def require_pull_down(
        self,
        component_id,
        signal,
        minimum,
        maximum,
    ):

        return self.require_resistor(
            (component_id, signal),
            ("$board", "GND"),
            minimum,
            maximum,
        )

    def require_series_resistor(
        self,
        component_id,
        signal,
        gpio,
        minimum,
        maximum,
    ):

        return self.require_resistor(
            ("$board", str(gpio)),
            (component_id, signal),
            minimum,
            maximum,
        )

    def board_gpio_pins(self, component_id, signal):

        net = self.net_of(component_id, signal)

        if net is None:
            return []

        return sorted(
            {
                pin
                for (identity, pin), membership in self.memberships.items()
                if identity == "$board" and pin.isdigit() and membership == net
            },
            key=int,
        )

    def net_members(self, component_id, pin):

        net_id = self.net_of(component_id, pin)

        if net_id is None:
            raise ValueError(f"Missing electrical net: " f"{component_id}.{pin}")

        return {
            terminal
            for terminal, membership in self.memberships.items()
            if membership == net_id
        }

    def require_exact_net(
        self,
        anchor,
        expected,
        ignored_components=(),
    ):

        members = self.net_members(*anchor)

        ignored = set(ignored_components)

        actual = {terminal for terminal in members if terminal[0] not in ignored}

        expected = set(expected)

        missing = expected - actual
        unexpected = actual - expected

        if missing or unexpected:
            raise ValueError(
                f"Invalid electrical topology: {anchor}. "
                f"Missing={sorted(missing)}, "
                f"Unexpected={sorted(unexpected)}."
            )
