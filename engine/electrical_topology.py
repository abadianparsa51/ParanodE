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
