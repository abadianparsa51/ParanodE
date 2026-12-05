"""Typed scenario IR shared by firmware composition and logical simulation."""

from dataclasses import asdict, dataclass, replace
from enum import Enum
from struct import pack, unpack
from .scenario_composer import (
    CompoundRule,
    RuleState,
    ScheduledAction,
    Token,
    compile_composer,
)
from .metrics import resources
from .scenario_runtime import (
    Compiler,
    Runtime,
    RuntimeState,
    evaluate as value_evaluate,
    value_wire,
)
from .scenario_composer import evaluate as condition_evaluate

IR_VERSION = 1
MAX_RULES = 16
MAX_HORIZON_MS = 600_000


class Comparison(str, Enum):
    LESS_THAN = "lt"
    AT_LEAST = "gte"


@dataclass(frozen=True)
class Condition:
    sensor: str
    operator: Comparison
    threshold: float


@dataclass(frozen=True)
class Action:
    actuator: str
    value: float


@dataclass(frozen=True)
class Rule:
    visual_index: int
    condition: Condition
    action: Action
    release_ms: int


@dataclass(frozen=True)
class Plan:
    sample_ms: int
    rules: tuple[Rule | CompoundRule, ...]
    offsets: tuple[tuple[str, float], ...] = ()

    @property
    def compound(self):
        return any(isinstance(rule, CompoundRule) for rule in self.rules)

    @property
    def extended(self):
        return any(
            isinstance(rule, CompoundRule) and rule.runtime is not None
            for rule in self.rules
        )

    def document(self):
        rules = (
            [as_compound(rule) for rule in self.rules] if self.compound else self.rules
        )
        documents = [asdict(rule) for rule in rules]
        for document in documents:
            if document.get("runtime", False) is None:
                document.pop("runtime")
            elif document.get("runtime") and not document["runtime"]["transitions"]:
                del document["runtime"]["transitions"]
        result = {
            "schema": 3 if self.extended else 2 if self.compound else IR_VERSION,
            "sample_ms": self.sample_ms,
            "rules": documents,
        }
        if self.offsets:
            result["offsets"] = dict(self.offsets)
        return result

    def arguments(self, driver_ids):
        arguments = [str(self.sample_ms), str(len(self.rules))]
        if self.compound:
            arguments.insert(0, "V3" if self.extended else "V2")
        for rule in self.rules:
            if self.compound:
                arguments.extend(as_compound(rule).wire(driver_ids))
                if self.extended:
                    compound = as_compound(rule)
                    runtime = compound.runtime or Runtime(
                        values=tuple(() for _ in compound.actions)
                    )
                    arguments.extend(runtime.wire(compound.visual_index))
            else:
                arguments.extend(
                    [
                        str(driver_ids.index(rule.condition.sensor)),
                        str(int(rule.condition.operator == Comparison.AT_LEAST)),
                        format(rule.condition.threshold, ".9g"),
                        str(driver_ids.index(rule.action.actuator)),
                        format(rule.action.value, ".9g"),
                        str(rule.release_ms),
                    ]
                )
        if self.extended:
            groups = [
                (
                    rule.runtime.transitions
                    if isinstance(rule, CompoundRule) and rule.runtime
                    else ()
                )
                for rule in self.rules
            ]
            count = sum(map(len, groups))
            if count:
                arguments.extend(["FSM", str(count)])
                for transitions in groups:
                    arguments.append(str(len(transitions)))
                    for step in transitions:
                        arguments.extend(
                            map(str, (step.target, step.source_state, step.next_state))
                        )
                        arguments.extend(
                            format(x, ".9g") for x in value_wire(step.guard)
                        )
        if self.offsets:
            arguments.extend(["CAL", str(len(self.offsets))])
            for sensor, offset in self.offsets:
                arguments.extend([str(driver_ids.index(sensor)), format(offset, ".9g")])
        return arguments


def as_compound(rule):
    if isinstance(rule, CompoundRule):
        return rule
    return CompoundRule(
        rule.visual_index,
        (
            Token(
                rule.condition.operator, rule.condition.sensor, rule.condition.threshold
            ),
        ),
        (ScheduledAction(rule.action.actuator, rule.action.value),),
        "inactivity",
        rule.release_ms,
    )


def in_range(value, bounds):
    return type(value) in (int, float) and bounds[0] <= value <= bounds[1]


def float32(value):
    return unpack("<f", pack("<f", value))[0]


def compile_plan(project, modules, profiles):
    physical_modules = set(modules)
    modules, profiles = resources(modules, profiles, project.get("displayDesigns"))
    errors = []
    rules = []
    offsets = []
    interval = project.get("interval")
    if type(interval) is not int or not 80 <= interval <= 5000:
        errors.append("Sample interval must be between 80 and 5000 ms.")
    draft = project.get("rules")
    if not isinstance(draft, list) or len(draft) > MAX_RULES:
        return None, [*errors, f"A scenario can contain at most {MAX_RULES} rules."]
    for index, rule in enumerate(draft, 1):
        if not isinstance(rule, dict):
            errors.append(f"Rule {index} is invalid.")
            continue
        if type(rule.get("enabled", True)) is not bool:
            errors.append(f"Rule {index} has an invalid enabled state.")
            continue
        if not rule.get("enabled", True):
            continue
        if "composer" in rule:
            try:
                composer = rule["composer"]
                compiled = compile_composer(index, composer, modules, profiles)
                if (
                    not compiled.expression
                    or "runtime" in composer
                    or any("expression" in a for a in composer["actions"])
                ):
                    runtime = Compiler(
                        composer.get("runtime", {}), modules, profiles
                    ).compile(composer.get("runtime", {}), composer["actions"])
                    compiled = replace(compiled, runtime=runtime)
                rules.append(compiled)
            except (ValueError, TypeError, KeyError, OverflowError) as error:
                errors.append(f"Rule {index}: {error}")
            continue
        source, target = rule.get("source"), rule.get("target")
        metric = profiles[source]["metric"] if source in modules else None
        action = profiles[target]["action"] if target in modules else None
        if not metric or not action:
            errors.append(f"Rule {index} needs an installed sensor and actuator.")
            continue
        operator, threshold = rule.get("op"), rule.get("threshold")
        value, release = rule.get("value"), rule.get("holdMs")
        if operator not in ("lt", "gte") or not in_range(threshold, metric["range"]):
            errors.append(f"Rule {index} has an invalid threshold or comparison.")
        elif not in_range(value, action["range"]):
            errors.append(f"Rule {index} has an invalid action value.")
        elif action.get("integer") and value != int(value):
            errors.append(f"Rule {index} requires a whole-number action value.")
        elif type(release) is not int or not 0 <= release <= MAX_HORIZON_MS:
            errors.append(f"Rule {index} has an invalid release delay (0–600000 ms).")
        else:
            rules.append(
                Rule(
                    index,
                    Condition(source, Comparison(operator), float32(threshold)),
                    Action(target, float32(value)),
                    release,
                )
            )
    calibration = project.get("calibration", {})
    if not isinstance(calibration, dict):
        errors.append("Calibration must contain sensor offsets.")
    else:
        for sensor, offset in sorted(calibration.items()):
            capability = (
                profiles[sensor]["metric"] if sensor in physical_modules else None
            )
            limit = (
                min(100, (capability["range"][1] - capability["range"][0]) / 4)
                if capability and capability["unit"]
                else 0
            )
            if not limit or not in_range(offset, [-limit, limit]):
                errors.append(f"Invalid calibration offset for {sensor}.")
            elif offset:
                offsets.append((sensor, float32(offset)))
    if errors:
        return None, errors
    policies = {}
    for rule in rules:
        compound = as_compound(rule)
        policy = compound.runtime.policy if compound.runtime else "priority"
        for action in compound.actions:
            if action.actuator in policies and policies[action.actuator] != policy:
                return None, [
                    f"Conflicting arbitration policies for {action.actuator}."
                ]
            policies[action.actuator] = policy
    plan = Plan(interval, tuple(rules), tuple(offsets))
    if (
        sum(
            len(r.runtime.transitions)
            for r in rules
            if isinstance(r, CompoundRule) and r.runtime
        )
        > 64
    ):
        return None, ["A scenario supports at most 64 state transitions."]
    if len(" ".join(plan.arguments(modules))) > 3400:
        return None, [
            "The encoded scenario exceeds the firmware configuration capacity."
        ]
    return plan, []


def simulate(plan, profiles, installed, duration, inputs, designs=None):
    installed, profiles = resources(installed, profiles, designs)
    if type(duration) is not int or not 1 <= duration <= MAX_HORIZON_MS:
        raise ValueError("Simulation duration must be between 1 and 600000 ms.")
    if not isinstance(inputs, list) or len(inputs) > 128:
        raise ValueError("Simulation supports up to 128 input changes.")
    timeline = []
    offsets = dict(plan.offsets)
    external_events = {
        f"{rule.visual_index}/{event.id}"
        for rule in plan.rules
        if isinstance(rule, CompoundRule) and rule.runtime
        for event in rule.runtime.events
        if event.external
    }
    for item in inputs:
        if not isinstance(item, dict):
            raise ValueError("Each simulation input must be an object.")
        at, sensor, value = item.get("at"), item.get("sensor"), item.get("value")
        if "event" in item:
            event_id = item.get("event")
            if (
                type(at) is not int
                or not 0 <= at <= duration
                or not isinstance(event_id, str)
                or event_id not in external_events
                or set(item) != {"at", "event"}
            ):
                raise ValueError(
                    "Injected events require a known external rule/event and a valid time."
                )
            timeline.append((at, "@event", event_id))
            continue
        metric = profiles[sensor]["metric"] if sensor in installed else None
        if type(at) is not int or not 0 <= at <= duration or not metric:
            raise ValueError(
                "Each input needs a time within the run and an installed sensor."
            )
        if value is not None and not in_range(value, metric["range"]):
            raise ValueError(f"Input for {sensor} is outside the sensor range.")
        if value is not None:
            value = float32(value)
            if sensor in offsets:
                low, high = metric["range"]
                value = max(
                    float32(low), min(float32(high), float32(value + offsets[sensor]))
                )
        timeline.append((at, sensor, value))
    timeline.sort(key=lambda row: row[0])

    readings = {}
    actuators = {name: None for name in installed if profiles[name]["action"]}
    rules = [(as_compound(rule), RuleState()) for rule in plan.rules]
    rules.sort(
        key=lambda pair: (
            -(pair[0].runtime.priority if pair[0].runtime else 0),
            pair[0].visual_index,
        )
    )
    runtimes = {
        rule.visual_index: RuntimeState(rule.runtime)
        for rule, _ in rules
        if rule.runtime
    }
    cursor = 0
    trace = [{"at": 0, "inputs": {}, "outputs": actuators.copy(), "active_rules": []}]
    previous = (actuators, [])
    for at in range(plan.sample_ms, duration + 1, plan.sample_ms):
        changes = {}
        injected = set()
        while cursor < len(timeline) and timeline[cursor][0] <= at:
            _, sensor, value = timeline[cursor]
            if sensor == "@event":
                injected.add(value)
            else:
                readings[sensor] = changes[sensor] = value
            cursor += 1
        outputs = dict.fromkeys(actuators)
        active = []
        candidates = {}
        faults = []
        registers = {}
        event_trace = []
        raw_readings = (
            [readings.get(name) for name in installed] if plan.extended else []
        )
        for rule, state in rules:
            runtime = rule.runtime
            rs = runtimes.get(rule.visual_index)
            pulses = []
            was_started = state.started
            if runtime:
                pulses, gate = rs.sample(
                    runtime,
                    raw_readings,
                    at,
                    {
                        i
                        for i, e in enumerate(runtime.events)
                        if f"{rule.visual_index}/{e.id}" in injected
                    },
                )
                event_trace.extend(
                    f"{rule.visual_index}/{e.id}"
                    for e, pulse in zip(runtime.events, pulses)
                    if pulse
                )
                match = (
                    gate
                    and (
                        not rule.expression
                        or condition_evaluate(rule.expression, readings)
                    )
                    and value_evaluate(runtime.when, raw_readings, rs.registers, pulses)
                    == 1
                    and at >= runtime.start_ms
                    and (not runtime.end_ms or at < runtime.end_ms)
                )
                commands = state.step(
                    rule,
                    readings,
                    at,
                    match,
                    gate,
                    runtime.timeout_ms,
                    pulse_triggered=runtime.pulse_triggered,
                )
            else:
                commands = state.step(rule, readings, at)
            if runtime and state.started != was_started:
                rs.fired.clear()
            if commands is None:
                commands = {}
            else:
                active.append(rule.visual_index)
                if runtime:
                    commands = {}
                    for i, action in enumerate(rule.actions):
                        if at - state.started >= action.start_ms:
                            value = (
                                value_evaluate(
                                    runtime.values[i],
                                    raw_readings,
                                    rs.registers,
                                    pulses,
                                )
                                if runtime.values[i]
                                else action.value
                            )
                            commands[action.actuator] = value
            for actuator, value in commands.items():
                capability = profiles[actuator]["action"]
                if (
                    value is None
                    or not in_range(value, capability["range"])
                    or capability.get("integer")
                    and value != int(value)
                ):
                    faults.append(f"{rule.visual_index}:invalid-output:{actuator}")
                    continue
                candidates.setdefault(actuator, []).append(
                    (value, runtime.policy if runtime else "priority")
                )
            if runtime:
                pending = {}
                if state.started is not None:
                    for i, effect in enumerate(runtime.effects):
                        if i in rs.fired or at - state.started < effect.delay_ms:
                            continue
                        rs.fired.add(i)
                        value = value_evaluate(
                            effect.expression, raw_readings, rs.registers, pulses
                        )
                        reg = runtime.registers[effect.target]
                        if (
                            value is None
                            or not reg.low <= value <= reg.high
                            or reg.type != "number"
                            and value != int(value)
                        ):
                            faults.append(
                                f"{rule.visual_index}:invalid-register:{reg.id}"
                            )
                        else:
                            pending[effect.target] = value
                    for step in runtime.transitions:
                        if (
                            step.target in pending
                            or rs.registers[step.target] != step.source_state
                        ):
                            continue
                        if (
                            value_evaluate(
                                step.guard, raw_readings, rs.registers, pulses
                            )
                            == 1
                        ):
                            pending[step.target] = step.next_state
                for index, value in pending.items():
                    rs.registers[index] = value
                registers[str(rule.visual_index)] = {
                    reg.id: (
                        reg.states[int(value)]
                        if reg.type == "state"
                        else bool(value) if reg.type == "boolean" else value
                    )
                    for reg, value in zip(runtime.registers, rs.registers)
                }
        for actuator, values in candidates.items():
            policy = values[0][1]
            if policy == "exclusive" and len(values) > 1:
                faults.append(f"conflict:{actuator}")
                continue
            value = values[0][0]
            if policy == "min":
                value = min(v for v, _ in values)
            if policy == "max":
                value = max(v for v, _ in values)
            if policy == "sum":
                value = 0.0
                for v, _ in values:
                    value = float32(value + v)
            capability = profiles[actuator]["action"]
            if (
                not in_range(value, capability["range"])
                or capability.get("integer")
                and value != int(value)
            ):
                faults.append(f"invalid-arbitration:{actuator}")
            else:
                outputs[actuator] = value
        if plan.extended or changes or (outputs, active) != previous:
            row = {
                "at": at,
                "inputs": changes,
                "outputs": outputs,
                "active_rules": active,
            }
            if plan.extended:
                row.update(registers=registers, events=event_trace, faults=faults)
            trace.append(row)
        previous = (outputs, active)
    return {
        "mode": "logical-simulation",
        "ir": plan.document(),
        "duration_ms": duration,
        "trace": trace,
        "unsampled_inputs": len(timeline) - cursor,
    }
