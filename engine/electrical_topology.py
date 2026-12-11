"""Validate circuit-only component usage."""

from collections import Counter

from .electrical_constraints import ConstraintResult


def validate_component_usage(
    circuit_components: list[dict],
    results: tuple[ConstraintResult, ...],
) -> None:

    declared = {component["id"] for component in circuit_components}

    consumed = Counter(
        result.resistor_id for result in results if result.resistor_id is not None
    )

    unknown = set(consumed) - declared

    if unknown:
        raise ValueError("Unknown circuit components: " + ", ".join(sorted(unknown)))

    shared = {identity for identity, count in consumed.items() if count > 1}

    if shared:
        raise ValueError("Shared circuit components: " + ", ".join(sorted(shared)))

    unused = declared - set(consumed)

    if unused:
        raise ValueError(
            "Unsupported or unused circuit components: " + ", ".join(sorted(unused))
        )


def resolve_resistor_terminals(
    guards,
    resistor_id,
    first,
    second,
):

    if guards.same_net(first, second):
        raise ValueError(f"Resistor path is shorted: {resistor_id}.")

    pin_one = (resistor_id, "1")
    pin_two = (resistor_id, "2")

    if guards.same_net(first, pin_one) and guards.same_net(second, pin_two):
        return pin_one, pin_two

    if guards.same_net(first, pin_two) and guards.same_net(second, pin_one):
        return pin_two, pin_one

    raise ValueError(f"Invalid resistor topology: {resistor_id}.")


def validate_series_topology(
    guards,
    result,
    breadboards=(),
):

    if result.gpio is None or result.resistor_id is None:
        raise ValueError("Incomplete series resistor result.")

    signal = (
        result.component_id,
        result.terminal,
    )

    gpio = (
        "$board",
        str(result.gpio),
    )

    signal_pin, gpio_pin = resolve_resistor_terminals(
        guards,
        result.resistor_id,
        signal,
        gpio,
    )

    guards.require_exact_net(
        signal,
        {signal, signal_pin},
        breadboards,
    )

    guards.require_exact_net(
        gpio,
        {gpio, gpio_pin},
        breadboards,
    )


def validate_bias_topology(
    guards,
    result,
    gpio,
    rail,
    breadboards=(),
):

    if result.resistor_id is None:
        raise ValueError("Incomplete bias resistor result.")

    if rail not in ("3V3", "GND"):
        raise ValueError(f"Unsupported bias rail: {rail}.")

    signal = (
        result.component_id,
        result.terminal,
    )

    gpio_terminal = (
        "$board",
        str(gpio),
    )

    rail_terminal = (
        "$board",
        rail,
    )

    signal_pin, rail_pin = resolve_resistor_terminals(
        guards,
        result.resistor_id,
        signal,
        rail_terminal,
    )

    guards.require_exact_net(
        signal,
        {
            signal,
            gpio_terminal,
            signal_pin,
        },
        breadboards,
    )

    if not guards.same_net(
        rail_pin,
        rail_terminal,
    ):
        raise ValueError("Invalid resistor rail connection.")
