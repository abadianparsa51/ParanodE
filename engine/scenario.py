"""Typed scenario IR shared by firmware composition and logical simulation."""

from dataclasses import asdict, dataclass
from enum import Enum
from struct import pack, unpack
from .scenario_composer import CompoundRule, RuleState, ScheduledAction, Token, compile_composer
from .metrics import resources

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

    def document(self):
        rules = [as_compound(rule) for rule in self.rules] if self.compound else self.rules
        result = {"schema": 2 if self.compound else IR_VERSION, "sample_ms": self.sample_ms,
                  "rules": [asdict(rule) for rule in rules]}
        if self.offsets:
            result["offsets"] = dict(self.offsets)
        return result

    def arguments(self, driver_ids):
        arguments = [str(self.sample_ms), str(len(self.rules))]
        if self.compound:
            arguments.insert(0, "V2")
        for rule in self.rules:
            if self.compound:
                arguments.extend(as_compound(rule).wire(driver_ids))
            else:
                arguments.extend([
                str(driver_ids.index(rule.condition.sensor)),
                str(int(rule.condition.operator == Comparison.AT_LEAST)),
                format(rule.condition.threshold, ".9g"),
                str(driver_ids.index(rule.action.actuator)),
                format(rule.action.value, ".9g"),
                str(rule.release_ms),
            ])
        if self.offsets:
            arguments.extend(["CAL", str(len(self.offsets))])
            for sensor, offset in self.offsets:
                arguments.extend([str(driver_ids.index(sensor)), format(offset, ".9g")])
        return arguments


def as_compound(rule):
    if isinstance(rule, CompoundRule):
        return rule
    return CompoundRule(rule.visual_index, (Token(rule.condition.operator, rule.condition.sensor, rule.condition.threshold),),
                        (ScheduledAction(rule.action.actuator, rule.action.value),), "inactivity", rule.release_ms)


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
                rules.append(compile_composer(index, rule["composer"], modules, profiles))
            except ValueError as error:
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
            rules.append(Rule(index, Condition(source, Comparison(operator), float32(threshold)),
                              Action(target, float32(value)), release))
    calibration = project.get("calibration", {})
    if not isinstance(calibration, dict):
        errors.append("Calibration must contain sensor offsets.")
    else:
        for sensor, offset in sorted(calibration.items()):
            capability = profiles[sensor]["metric"] if sensor in physical_modules else None
            limit = min(100, (capability["range"][1] - capability["range"][0]) / 4) if capability and capability["unit"] else 0
            if not limit or not in_range(offset, [-limit, limit]):
                errors.append(f"Invalid calibration offset for {sensor}.")
            elif offset:
                offsets.append((sensor, float32(offset)))
    if errors:
        return None, errors
    plan = Plan(interval, tuple(rules), tuple(offsets))
    if len(" ".join(plan.arguments(modules))) > 3400:
        return None, ["The encoded scenario exceeds the firmware configuration capacity."]
    return plan, []


def simulate(plan, profiles, installed, duration, inputs, designs=None):
    installed, profiles = resources(installed, profiles, designs)
    if type(duration) is not int or not 1 <= duration <= MAX_HORIZON_MS:
        raise ValueError("Simulation duration must be between 1 and 600000 ms.")
    if not isinstance(inputs, list) or len(inputs) > 128:
        raise ValueError("Simulation supports up to 128 input changes.")
    timeline = []
    offsets = dict(plan.offsets)
    for item in inputs:
        if not isinstance(item, dict):
            raise ValueError("Each simulation input must be an object.")
        at, sensor, value = item.get("at"), item.get("sensor"), item.get("value")
        metric = profiles[sensor]["metric"] if sensor in installed else None
        if type(at) is not int or not 0 <= at <= duration or not metric:
            raise ValueError("Each input needs a time within the run and an installed sensor.")
        if value is not None and not in_range(value, metric["range"]):
            raise ValueError(f"Input for {sensor} is outside the sensor range.")
        if value is not None:
            value = float32(value)
            if sensor in offsets:
                low, high = metric["range"]
                value = max(float32(low), min(float32(high), float32(value + offsets[sensor])))
        timeline.append((at, sensor, value))
    timeline.sort(key=lambda row: row[0])

    readings = {}
    actuators = {name: None for name in installed if profiles[name]["action"]}
    rules = [(as_compound(rule), RuleState()) for rule in plan.rules]
    cursor = 0
    trace = [{"at": 0, "inputs": {}, "outputs": actuators.copy(), "active_rules": []}]
    previous = (actuators, [])
    for at in range(plan.sample_ms, duration + 1, plan.sample_ms):
        changes = {}
        while cursor < len(timeline) and timeline[cursor][0] <= at:
            _, sensor, value = timeline[cursor]
            readings[sensor] = changes[sensor] = value
            cursor += 1
        outputs = dict.fromkeys(actuators)
        active = []
        for rule, state in rules:
            commands = state.step(rule, readings, at)
            if commands is None:
                continue
            active.append(rule.visual_index)
            for actuator, value in commands.items():
                if outputs[actuator] is None:
                    outputs[actuator] = value
        if changes or (outputs, active) != previous:
            trace.append({"at": at, "inputs": changes, "outputs": outputs, "active_rules": active})
        previous = (outputs, active)
    return {"mode": "logical-simulation", "ir": plan.document(), "duration_ms": duration,
            "trace": trace, "unsampled_inputs": len(timeline) - cursor}
