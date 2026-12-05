"""Typed compound rules and their bounded serial representation."""

from dataclasses import dataclass
from struct import pack, unpack

MAX_EXPRESSION = 15
MAX_ACTIONS = 6
MAX_MS = 600_000
OP_CODES = {"lt": 0, "gte": 1, "and": 2, "or": 3, "not": 4}
RELEASE_CODES = {"immediate": 0, "inactivity": 1, "duration": 2, "condition": 3}


def f32(value):
    return unpack("<f", pack("<f", value))[0]


def in_range(value, bounds):
    return type(value) in (int, float) and bounds[0] <= value <= bounds[1]


def milliseconds(value):
    if type(value) is not int or not 0 <= value <= MAX_MS:
        raise ValueError("Timing must be between 0 and 600000 ms.")
    return value


@dataclass(frozen=True)
class Token:
    op: str
    sensor: str | None = None
    threshold: float = 0

    def wire(self, ids):
        return (
            [str(OP_CODES[self.op])]
            if self.sensor is None
            else [
                str(OP_CODES[self.op]),
                str(ids.index(self.sensor)),
                format(self.threshold, ".9g"),
            ]
        )


@dataclass(frozen=True)
class ScheduledAction:
    actuator: str
    value: float
    start_ms: int = 0


@dataclass(frozen=True)
class CompoundRule:
    visual_index: int
    expression: tuple[Token, ...]
    actions: tuple[ScheduledAction, ...]
    release: str
    duration_ms: int
    stop_expression: tuple[Token, ...] = ()
    runtime: object = None

    def wire(self, ids):
        encoded = [str(len(self.expression))]
        for token in self.expression:
            encoded.extend(token.wire(ids))
        encoded.append(str(len(self.actions)))
        for action in self.actions:
            encoded.extend(
                [
                    str(ids.index(action.actuator)),
                    format(action.value, ".9g"),
                    str(action.start_ms),
                ]
            )
        encoded.extend(
            [
                str(RELEASE_CODES[self.release]),
                str(self.duration_ms),
                str(len(self.stop_expression)),
            ]
        )
        for token in self.stop_expression:
            encoded.extend(token.wire(ids))
        return encoded


def expression(node, modules, profiles, depth=0):
    if not isinstance(node, dict) or depth > 5:
        raise ValueError("The condition is invalid or nested too deeply.")
    kind = node.get("kind")
    if kind == "comparison":
        sensor, operator, value = (
            node.get(field) for field in ("source", "op", "threshold")
        )
        metric = (
            profiles[sensor]["metric"]
            if isinstance(sensor, str) and sensor in modules
            else None
        )
        if (
            not metric
            or operator not in ("lt", "gte")
            or not in_range(value, metric["range"])
        ):
            raise ValueError(
                "A condition needs an installed sensor and a threshold in its supported range."
            )
        return [Token(operator, sensor, f32(value))]
    children = node.get("children")
    if (
        kind not in ("and", "or", "not", "xor")
        or not isinstance(children, list)
        or not children
        or len(children) > 8
    ):
        raise ValueError("A Boolean group needs compatible conditions.")
    if kind == "not" and len(children) != 1:
        raise ValueError("NOT must contain exactly one condition.")
    tokens = []
    for index, child in enumerate(children):
        operand = expression(child, modules, profiles, depth + 1)
        if index and kind == "xor":
            # Lower parity to existing V2 operations. Unknown inputs remain
            # unknown, including through NOT, in both runtime implementations.
            left = tokens
            tokens = [
                *left,
                *operand,
                Token("or"),
                *left,
                *operand,
                Token("and"),
                Token("not"),
                Token("and"),
            ]
        else:
            tokens.extend(operand)
        if (index and kind != "xor") or kind == "not":
            tokens.append(Token(kind))
        if len(tokens) > MAX_EXPRESSION:
            raise ValueError(
                f"A condition supports at most {MAX_EXPRESSION} compiled operations."
            )
    return tokens


def compile_composer(index, draft, modules, profiles):
    if not isinstance(draft, dict):
        raise ValueError("Invalid rule composer.")
    where = draft.get("where")
    unconditional = (
        isinstance(where, dict)
        and where.get("kind") == "always"
        and set(where) <= {"kind", "id"}
    )
    conditions = [] if unconditional else expression(where, modules, profiles)
    actions = draft.get("actions")
    mode = draft.get("actionMode", "parallel")
    if (
        not isinstance(actions, list)
        or len(actions) > MAX_ACTIONS
        or mode not in ("parallel", "sequence")
    ):
        raise ValueError(
            f"Choose parallel or sequential execution and at most {MAX_ACTIONS} actions."
        )
    if not actions:
        runtime = draft.get("runtime")
        if not isinstance(runtime, dict) or not (
            runtime.get("effects") or runtime.get("transitions")
        ):
            raise ValueError(
                "A rule needs an actuator action, a register assignment or a state transition."
            )
    result = []
    elapsed = 0
    for action in actions:
        if not isinstance(action, dict):
            raise ValueError("Invalid action block.")
        actuator, value = action.get("target"), action.get("value")
        capability = (
            profiles[actuator]["action"]
            if isinstance(actuator, str) and actuator in modules
            else None
        )
        if not capability or not in_range(value, capability["range"]):
            raise ValueError(
                "An action needs an installed actuator and a supported value."
            )
        if capability.get("integer") and value != int(value):
            raise ValueError("This action requires a whole-number value.")
        delay = milliseconds(action.get("delayMs", 0))
        elapsed = milliseconds(elapsed + delay) if mode == "sequence" else delay
        result.append(ScheduledAction(actuator, f32(value), elapsed))
    release = draft.get("release")
    if not isinstance(release, dict) or release.get("mode") not in (
        "immediate",
        "inactivity",
        "duration",
        "condition",
    ):
        raise ValueError("Unsupported release behavior.")
    mode = release["mode"]
    duration = (
        milliseconds(release.get("ms")) if mode in ("inactivity", "duration") else 0
    )
    if mode == "duration" and not duration:
        raise ValueError("A fixed release duration must be greater than zero.")
    stop = (
        expression(release.get("when"), modules, profiles)
        if mode == "condition"
        else []
    )
    return CompoundRule(
        index, tuple(conditions), tuple(result), mode, duration, tuple(stop)
    )


def evaluate(tokens, readings):
    stack = []
    for token in tokens:
        if token.sensor is not None:
            value = readings.get(token.sensor)
            stack.append(
                None
                if value is None
                else (
                    value < token.threshold
                    if token.op == "lt"
                    else value >= token.threshold
                )
            )
        elif token.op == "not":
            if stack[-1] is not None:
                stack[-1] = not stack[-1]
        else:
            right, left = stack.pop(), stack.pop()
            decisive = token.op == "or"
            stack.append(
                decisive
                if left is decisive or right is decisive
                else None if left is None or right is None else not decisive
            )
    return stack[-1] is True


@dataclass
class RuleState:
    started: int | None = None
    last_match: int = 0
    wait_for_clear: bool = False

    def step(
        self,
        rule,
        readings,
        now,
        match=None,
        gate=True,
        timeout=0,
        *,
        pulse_triggered=False,
    ):
        match = evaluate(rule.expression, readings) if match is None else match
        if self.wait_for_clear and (not match or not gate):
            self.wait_for_clear = False
        blocked = rule.release == "condition" and evaluate(
            rule.stop_expression, readings
        )
        if self.started is not None:
            expired = (
                rule.release == "duration" and now - self.started >= rule.duration_ms
            ) or (timeout and now - self.started >= timeout)
            # Adjacent pulses are distinct activations for a rule with no hold time.
            following_pulse = (
                pulse_triggered
                and match
                and rule.release in ("immediate", "inactivity")
                and not rule.duration_ms
            )
            if (
                expired
                or blocked
                or following_pulse
                or (
                    not match
                    and rule.release in ("immediate", "inactivity")
                    and now - self.last_match >= rule.duration_ms
                )
            ):
                self.started = None
                self.wait_for_clear = expired and match and not pulse_triggered
        if (
            self.started is None
            and match
            and gate
            and not blocked
            and not self.wait_for_clear
        ):
            self.started = now
        if match:
            self.last_match = now
        if self.started is None:
            return None
        return {
            action.actuator: action.value
            for action in rule.actions
            if now - self.started >= action.start_ms
        }
