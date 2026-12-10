"""Execute declarative electrical constraints."""

from dataclasses import dataclass

from .electrical_contracts import validate_contracts
from .electrical_guards import ElectricalGuards


@dataclass(frozen=True)
class ConstraintResult:

    component_id: str
    constraint_type: str
    terminal: str
    gpio: int | None = None
    resistor_id: str | None = None


class ElectricalConstraintEngine:

    def __init__(
        self,
        guards: ElectricalGuards,
        board: dict,
    ):

        self.guards = guards
        self.board = board

        self.validators = {
            "gpio-connection": self.validate_gpio,
            "power-rail": self.validate_power,
            "ground-reference": self.validate_ground,
            "bias-resistor": self.validate_bias,
            "series-resistor": self.validate_series,
        }

    def execute(
        self,
        component_id,
        module,
        settings,
    ):

        validate_contracts(module)

        results = []

        for constraint in module.get("electricalConstraints", []):

            kind = constraint["type"]

            validator = self.validators.get(kind)

            if validator is None:
                raise ValueError(f"Unsupported constraint: {kind}")

            try:
                result = validator(
                    component_id,
                    constraint,
                    settings,
                )

            except ValueError as exc:
                raise ValueError(f"{component_id}: " f"{kind}: {exc}") from exc

            results.append(result)

        return tuple(results)

    def require_gpio_mode(self, gpio, mode):

        modes = self.board["pins"].get(str(gpio))

        if not isinstance(modes, list) or mode not in modes:
            raise ValueError(f"GPIO {gpio} does not support {mode}.")

    def validate_gpio(
        self,
        component_id,
        constraint,
        settings,
    ):

        terminal = constraint["terminal"]

        pins = self.guards.board_gpio_pins(
            component_id,
            terminal,
        )

        if len(pins) != 1:
            raise ValueError("Expected exactly one GPIO connection.")

        gpio = int(pins[0])

        self.require_gpio_mode(
            gpio,
            constraint["mode"],
        )

        return ConstraintResult(
            component_id=component_id,
            constraint_type=constraint["type"],
            terminal=terminal,
            gpio=gpio,
        )

    def validate_power(
        self,
        component_id,
        constraint,
        settings,
    ):

        terminal = constraint["terminal"]
        rail = constraint["rail"]

        if not self.guards.same_net(
            (component_id, terminal),
            ("$board", rail),
        ):
            raise ValueError(f"{terminal} must connect to {rail}.")

        return ConstraintResult(
            component_id=component_id,
            constraint_type=constraint["type"],
            terminal=terminal,
        )

    def validate_ground(
        self,
        component_id,
        constraint,
        settings,
    ):

        terminal = constraint["terminal"]

        if not self.guards.same_net(
            (component_id, terminal),
            ("$board", "GND"),
        ):
            raise ValueError(f"{terminal} must connect to GND.")

        return ConstraintResult(
            component_id=component_id,
            constraint_type=constraint["type"],
            terminal=terminal,
        )

    def validate_bias(
        self,
        component_id,
        constraint,
        settings,
    ):

        terminal = constraint["terminal"]
        selector = constraint["railSelector"]

        setting = selector["setting"]

        if setting not in settings:
            raise ValueError(f"Missing resolved setting: {setting}")

        value = settings[setting]

        if type(value) is not int:
            raise ValueError(f"Invalid setting value: {setting}")

        rail = selector["values"].get(str(value))

        if rail is None:
            raise ValueError(f"Invalid rail selection: {value}")

        resistance = constraint["resistance"]

        path = self.guards.require_resistor(
            (component_id, terminal),
            ("$board", rail),
            resistance["minimum"],
            resistance["maximum"],
        )

        return ConstraintResult(
            component_id=component_id,
            constraint_type=constraint["type"],
            terminal=terminal,
            resistor_id=path.component_id,
        )

    def validate_series(
        self,
        component_id,
        constraint,
        settings,
    ):

        terminal = constraint["terminal"]
        resistance = constraint["resistance"]
        mode = constraint["mode"]

        direct_pins = self.guards.board_gpio_pins(
            component_id,
            terminal,
        )

        if direct_pins:
            raise ValueError("Series resistor must not be bypassed.")

        candidates = []

        for pin in self.board["pins"]:

            if not pin.isdigit():
                continue

            paths = self.guards.resistor_paths(
                ("$board", pin),
                (component_id, terminal),
            )

            for path in paths:
                candidates.append((int(pin), path))

        if len(candidates) != 1:
            raise ValueError("Expected exactly one GPIO " "series resistor path.")

        gpio, path = candidates[0]

        self.require_gpio_mode(gpio, mode)

        if not (resistance["minimum"] <= path.resistance <= resistance["maximum"]):
            raise ValueError(f"Invalid series resistance: " f"{path.resistance} ohm.")

        return ConstraintResult(
            component_id=component_id,
            constraint_type=constraint["type"],
            terminal=terminal,
            gpio=gpio,
            resistor_id=path.component_id,
        )
