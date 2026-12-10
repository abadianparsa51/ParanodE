"""Validate declarative electrical component contracts."""

import math

CONSTRAINT_FIELDS = {
    "gpio-connection": {
        "terminal",
        "mode",
    },
    "power-rail": {
        "terminal",
        "rail",
    },
    "ground-reference": {
        "terminal",
    },
    "bias-resistor": {
        "terminal",
        "resistance",
        "railSelector",
        "confirmationKey",
    },
    "series-resistor": {
        "terminal",
        "target",
        "mode",
        "resistance",
        "confirmationKey",
    },
}

SUPPORTED_RAILS = {"3V3", "GND"}

SUPPORTED_MODES = {
    "in",
    "out",
    "adc",
    "pwm",
    "i2c",
    "spi",
    "uart",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def positive_number(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def validate_resistance(resistance):

    require(
        isinstance(resistance, dict),
        "Resistance must be an object.",
    )

    require(
        set(resistance) == {"minimum", "maximum"},
        "Invalid resistance fields.",
    )

    minimum = resistance["minimum"]
    maximum = resistance["maximum"]

    require(
        positive_number(minimum) and positive_number(maximum) and minimum <= maximum,
        "Invalid resistance range.",
    )


def validate_rail_selector(selector, settings):

    require(
        isinstance(selector, dict) and set(selector) == {"setting", "values"},
        "Invalid rail selector.",
    )

    setting = selector["setting"]
    values = selector["values"]

    require(
        isinstance(setting, str) and setting in settings,
        "Unknown rail selector setting.",
    )

    descriptor = settings[setting]
    choices = descriptor.get("choices")

    require(
        isinstance(choices, list) and bool(choices),
        "Rail selector requires explicit choices.",
    )

    require(
        isinstance(values, dict) and set(values) == {str(choice) for choice in choices},
        "Rail selector must cover every setting choice.",
    )

    require(
        all(
            isinstance(rail, str) and rail in SUPPORTED_RAILS
            for rail in values.values()
        ),
        "Unsupported bias rail.",
    )


def validate_contracts(module):

    constraints = module.get("electricalConstraints", [])

    require(
        isinstance(constraints, list),
        "Electrical constraints must be a list.",
    )

    signals = {signal["name"]: signal for signal in module["signals"]}

    rails = {rail["name"]: rail for rail in module.get("rails", [])}

    settings = module.get("settings", {})

    confirmation_keys = {
        signal.get(
            "confirmationKey",
            f"{module['id']}.{signal['name']}",
        )
        for signal in signals.values()
        if signal.get("mitigation")
    }

    seen = set()

    for constraint in constraints:

        require(
            isinstance(constraint, dict),
            "Constraint must be an object.",
        )

        kind = constraint.get("type")

        require(
            isinstance(kind, str) and kind in CONSTRAINT_FIELDS,
            f"Unsupported constraint type: {kind}",
        )

        expected_fields = CONSTRAINT_FIELDS[kind] | {"type"}

        require(
            set(constraint) == expected_fields,
            f"Invalid fields for constraint: {kind}",
        )

        terminal = constraint["terminal"]

        require(
            isinstance(terminal, str) and (terminal in signals or terminal in rails),
            f"Unknown terminal: {terminal}",
        )

        identity = (kind, terminal)

        require(
            identity not in seen,
            f"Duplicate constraint: {identity}",
        )

        seen.add(identity)

        if "mode" in constraint:

            mode = constraint["mode"]

            require(
                isinstance(mode, str)
                and mode in SUPPORTED_MODES
                and terminal in signals
                and signals[terminal]["mode"] == mode,
                f"Invalid signal mode: {terminal}",
            )

        if kind == "power-rail":

            require(
                terminal in rails
                and rails[terminal]["mode"] == "power"
                and constraint["rail"] == "3V3"
                and rails[terminal]["rail"] == "3V3",
                f"Invalid power rail: {terminal}",
            )

        elif kind == "ground-reference":

            require(
                terminal in rails
                and rails[terminal]["mode"] == "ground"
                and rails[terminal]["rail"] == "GND",
                f"Invalid ground reference: {terminal}",
            )

        elif kind == "series-resistor":

            require(
                constraint["target"] == "gpio",
                "Unsupported series resistor target.",
            )

        elif kind == "bias-resistor":

            require(
                terminal in signals and signals[terminal]["mode"] == "in",
                "Bias resistor requires an input signal.",
            )

            validate_rail_selector(
                constraint["railSelector"],
                settings,
            )

        if "resistance" in constraint:

            validate_resistance(constraint["resistance"])

        if "confirmationKey" in constraint:

            key = constraint["confirmationKey"]

            require(
                isinstance(key, str) and key in confirmation_keys,
                f"Unknown confirmation key: {key}",
            )
