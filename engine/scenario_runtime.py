"""Bounded V3 extensions to the existing compound-rule IR.

Functions are typed and inlined at compilation, never evaluated as host code.
All mutable registers are rule-local; sampling uses a read-before-write snapshot.
"""

from dataclasses import dataclass
from math import isfinite, fmod
import re

from .scenario_composer import Token, f32, milliseconds

OPS = {
    "literal": 5,
    "signal": 6,
    "register": 7,
    "event": 8,
    "add": 9,
    "sub": 10,
    "mul": 11,
    "div": 12,
    "mod": 13,
    "min": 14,
    "max": 15,
    "neg": 16,
    "abs": 17,
    "less": 18,
    "le": 19,
    "eq": 20,
    "ne": 21,
    "gt": 22,
    "ge": 23,
    "and": 24,
    "or": 25,
    "not": 26,
    "xor": 27,
}
POLICIES = {"priority": 0, "exclusive": 1, "min": 2, "max": 3, "sum": 4}
EDGES = {"level": 0, "rising": 1, "falling": 2, "change": 3}
LIMIT = 1_000_000


def number(value):
    if type(value) not in (int, float) or not isfinite(value) or abs(value) > LIMIT:
        raise ValueError("Scenario numbers must be finite and within ±1000000.")
    return f32(value)


def identity(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z][A-Za-z0-9_-]{0,39}", value
    ):
        raise ValueError(
            "Runtime identities must contain 1–40 letters, digits, underscores or hyphens."
        )
    return value


def records(value, limit):
    if (
        not isinstance(value, list)
        or len(value) > limit
        or any(not isinstance(x, dict) for x in value)
    ):
        raise ValueError(f"Expected at most {limit} typed runtime records.")
    return value


def fields(value, allowed):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ValueError("Unsupported runtime fields or operation.")


@dataclass(frozen=True)
class ValueToken:
    op: str
    source: int = 0
    value: float = 0


@dataclass(frozen=True)
class Register:
    id: str
    type: str
    initial: float
    low: float
    high: float
    readonly: bool = False
    states: tuple[str, ...] = ()


@dataclass(frozen=True)
class Event:
    id: str
    expression: tuple[ValueToken, ...]
    edge: str
    debounce_ms: int
    low: float
    high: float
    external: bool = False


@dataclass(frozen=True)
class Effect:
    target: int
    delay_ms: int
    expression: tuple[ValueToken, ...]


@dataclass(frozen=True)
class Transition:
    target: int
    source_state: int
    next_state: int
    guard: tuple[ValueToken, ...]


@dataclass(frozen=True)
class Runtime:
    registers: tuple[Register, ...] = ()
    events: tuple[Event, ...] = ()
    when: tuple[ValueToken, ...] = ()
    effects: tuple[Effect, ...] = ()
    values: tuple[tuple[ValueToken, ...], ...] = ()
    priority: int = 0
    policy: str = "priority"
    timeout_ms: int = 0
    start_ms: int = 0
    end_ms: int = 0
    every_ms: int = 0
    trigger: int = -1
    transitions: tuple[Transition, ...] = ()

    @property
    def pulse_triggered(self):
        if self.every_ms:
            return True
        if self.trigger < 0:
            return False
        event = self.events[self.trigger]
        return event.external or event.edge != "level"

    def wire(self, visual_index):
        out = [
            visual_index,
            self.priority,
            POLICIES[self.policy],
            self.timeout_ms,
            self.start_ms,
            self.end_ms,
            self.every_ms,
            self.trigger,
            len(self.registers),
        ]
        for r in self.registers:
            out.extend(
                [
                    0 if r.type == "number" else 1 if r.type == "boolean" else 2,
                    r.initial,
                    r.low,
                    r.high,
                    int(r.readonly),
                ]
            )
        out.append(len(self.events))
        for event in self.events:
            out.extend(
                [
                    EDGES[event.edge],
                    event.debounce_ms,
                    event.low,
                    event.high,
                    int(event.external),
                ]
            )
            out.extend(value_wire(event.expression))
        out.extend(value_wire(self.when))
        out.append(len(self.effects))
        for effect in self.effects:
            out.extend([effect.target, effect.delay_ms, *value_wire(effect.expression)])
        for value in self.values:
            out.extend(value_wire(value))
        return [format(x, ".9g") if isinstance(x, float) else str(x) for x in out]


def value_wire(tokens):
    return [
        len(tokens),
        *(item for t in tokens for item in (OPS[t.op], t.source, t.value)),
    ]


class Compiler:
    def __init__(self, draft, modules, profiles):
        fields(
            draft,
            (
                "variables",
                "parameters",
                "functions",
                "events",
                "when",
                "effects",
                "priority",
                "arbitration",
                "timeoutMs",
                "schedule",
                "trigger",
                "transitions",
            ),
        )
        self.modules, self.profiles = modules, profiles
        self.registers = []
        self.names = {}
        for group, readonly in (("variables", False), ("parameters", True)):
            for item in records(draft.get(group, []), 8):
                fields(item, ("id", "type", "initial", "min", "max", "states"))
                name = identity(item.get("id"))
                if name in self.names or len(self.registers) >= 16:
                    raise ValueError(
                        "Register identities must be unique; at most 16 registers."
                    )
                kind = item.get("type")
                states = ()
                if kind == "boolean":
                    if type(item.get("initial")) is not bool:
                        raise ValueError(
                            "Boolean registers require a Boolean initial value."
                        )
                    initial, low, high = float(item["initial"]), 0.0, 1.0
                elif kind == "state":
                    states = item.get("states")
                    if not isinstance(states, list) or not 1 <= len(states) <= 16:
                        raise ValueError(
                            "State machines require 1–16 distinct named states."
                        )
                    states = tuple(identity(x) for x in states)
                    if (
                        len(set(states)) != len(states)
                        or item.get("initial") not in states
                    ):
                        raise ValueError(
                            "Invalid state machine initial state or duplicate states."
                        )
                    initial, low, high = (
                        float(states.index(item["initial"])),
                        0.0,
                        float(len(states) - 1),
                    )
                elif kind == "number":
                    initial, low, high = (
                        number(item.get(k)) for k in ("initial", "min", "max")
                    )
                    if not low <= initial <= high:
                        raise ValueError(
                            "Register initial value is outside its bounds."
                        )
                else:
                    raise ValueError("Unsupported register type.")
                self.names[name] = len(self.registers)
                self.registers.append(
                    Register(name, kind, initial, low, high, readonly, states)
                )
        functions = records(draft.get("functions", []), 8)
        self.functions = {}
        for fn in functions:
            fields(fn, ("id", "params", "returns", "body"))
            name = identity(fn.get("id"))
            if name in self.functions or fn.get("returns") not in ("number", "boolean"):
                raise ValueError("Invalid or duplicate typed function.")
            params = records(fn.get("params", []), 4)
            for param in params:
                fields(param, ("id", "type"))
            if len({identity(p.get("id")) for p in params}) != len(params) or any(
                p.get("type") not in ("number", "boolean") for p in params
            ):
                raise ValueError("Invalid typed function parameters.")
            self.functions[name] = {**fn, "params": params}
        event_drafts = records(draft.get("events", []), 8)
        self.event_names = {}
        for item in event_drafts:
            name = identity(item.get("id"))
            if name in self.event_names:
                raise ValueError("Event identities must be unique.")
            self.event_names[name] = len(self.event_names)
        self.events = []
        for item in event_drafts:
            fields(
                item, ("id", "source", "edge", "debounceMs", "low", "high", "external")
            )
            external = item.get("external", False)
            if type(external) is not bool or item.get("edge", "rising") not in EDGES:
                raise ValueError("Invalid event edge or external flag.")
            if external and (
                "source" in item
                or item.get("debounceMs", 0)
                or "low" in item
                or "high" in item
            ):
                raise ValueError(
                    "External events are sampled pulses; filtering requires a signal event."
                )
            value = (
                () if external else self.expr(item.get("source"), allow_events=False)[0]
            )
            low, high = number(item.get("low", 0.5)), number(item.get("high", 0.5))
            if low > high:
                raise ValueError("Hysteresis low must not exceed high.")
            self.events.append(
                Event(
                    item["id"],
                    value,
                    item.get("edge", "rising"),
                    milliseconds(item.get("debounceMs", 0)),
                    low,
                    high,
                    external,
                )
            )
        # Validate even unused functions; reject cycles and unknown references.
        for fn in self.functions.values():
            args = {
                p["id"]: ((ValueToken("literal"),), p["type"]) for p in fn["params"]
            }
            _, result = self.expr(fn.get("body"), args, (fn["id"],))
            if result != fn["returns"]:
                raise ValueError("Function return type mismatch.")

    def expr(self, node, args=None, calls=(), depth=0, allow_events=True):
        if not isinstance(node, dict) or depth > 12:
            raise ValueError("Invalid or excessively nested typed expression.")
        kind = node.get("kind")
        if kind == "literal":
            fields(node, ("kind", "value"))
            v = node.get("value")
            result = (
                (
                    ValueToken(
                        "literal",
                        1 if type(v) is bool else 0,
                        float(v) if type(v) is bool else number(v),
                    ),
                ),
                "boolean" if type(v) is bool else "number",
            )
        elif kind == "signal":
            fields(node, ("kind", "source"))
            source = node.get("source")
            if source not in self.modules or not self.profiles[source]["metric"]:
                raise ValueError("Expression needs an installed signal.")
            result = ((ValueToken("signal", self.modules.index(source)),), "number")
        elif kind in ("variable", "parameter"):
            fields(node, ("kind", "id"))
            if node.get("id") not in self.names:
                raise ValueError("Unknown register reference.")
            index = self.names[node["id"]]
            reg = self.registers[index]
            if (kind == "parameter") != reg.readonly:
                raise ValueError("Variable/parameter reference type mismatch.")
            result = (
                (ValueToken("register", index),),
                "state:" + reg.id if reg.type == "state" else reg.type,
            )
        elif kind == "state":
            fields(node, ("kind", "id", "value"))
            if node.get("id") not in self.names:
                raise ValueError("Unknown state machine.")
            reg = self.registers[self.names[node["id"]]]
            if reg.type != "state" or node.get("value") not in reg.states:
                raise ValueError("Unknown state.")
            result = (
                (
                    ValueToken(
                        "literal",
                        2 + self.names[node["id"]],
                        float(reg.states.index(node["value"])),
                    ),
                ),
                "state:" + reg.id,
            )
        elif kind == "event":
            fields(node, ("kind", "id"))
            if not allow_events or node.get("id") not in self.event_names:
                raise ValueError("Unknown event or event dependency cycle.")
            result = ((ValueToken("event", self.event_names[node["id"]]),), "boolean")
        elif kind == "argument":
            fields(node, ("kind", "id"))
            if not args or node.get("id") not in args:
                raise ValueError("Unknown function argument.")
            result = args[node["id"]]
        elif kind == "call":
            fields(node, ("kind", "id", "args"))
            name = node.get("id")
            if name not in self.functions or name in calls or len(calls) >= 8:
                raise ValueError("Unknown or recursive function call.")
            fn = self.functions[name]
            values = node.get("args")
            if not isinstance(values, list) or len(values) != len(fn["params"]):
                raise ValueError("Function argument count mismatch.")
            bound = {}
            for p, v in zip(fn["params"], values):
                value = self.expr(v, args, calls, depth + 1, allow_events)
                if value[1] != p["type"]:
                    raise ValueError("Function argument type mismatch.")
                bound[p["id"]] = value
            result = self.expr(
                fn["body"], bound, (*calls, name), depth + 1, allow_events
            )
            if result[1] != fn["returns"]:
                raise ValueError("Function return type mismatch.")
        elif kind == "operator":
            fields(node, ("kind", "op", "args"))
            op = node.get("op")
            values = node.get("args")
            unary = op in ("neg", "abs", "not")
            if (
                op not in OPS
                or op in ("literal", "signal", "register", "event")
                or not isinstance(values, list)
                or len(values) != (1 if unary else 2)
            ):
                raise ValueError("Unsupported arithmetic or Boolean operation/arity.")
            compiled = [
                self.expr(v, args, calls, depth + 1, allow_events) for v in values
            ]
            types = [v[1] for v in compiled]
            expected = "boolean" if op in ("and", "or", "not", "xor") else "number"
            if op in ("eq", "ne"):
                if types[0] != types[1]:
                    raise ValueError("Comparison types must match.")
            elif any(t != expected for t in types):
                raise ValueError("Expression operand type mismatch.")
            output = (
                "boolean"
                if op
                in ("less", "le", "eq", "ne", "gt", "ge", "and", "or", "not", "xor")
                else "number"
            )
            result = (
                tuple(t for value, _ in compiled for t in value) + (ValueToken(op),),
                output,
            )
        else:
            raise ValueError("Unsupported typed expression.")
        if len(result[0]) > 15:
            raise ValueError("Typed expressions support at most 15 inlined operations.")
        return result

    def compile(self, draft, actions):
        when = self.expr(draft["when"]) if "when" in draft else ((), "boolean")
        if when[1] != "boolean":
            raise ValueError("Runtime WHERE must be Boolean.")
        effects = []
        for item in records(draft.get("effects", []), 8):
            fields(item, ("target", "value", "delayMs"))
            if item.get("target") not in self.names:
                raise ValueError("Unknown effect target.")
            index = self.names[item["target"]]
            reg = self.registers[index]
            value, kind = self.expr(item.get("value"))
            if reg.readonly or kind != (
                "state:" + reg.id if reg.type == "state" else reg.type
            ):
                raise ValueError(
                    "Effect target is readonly or has an incompatible type."
                )
            effects.append(Effect(index, milliseconds(item.get("delayMs", 0)), value))
        values = []
        for action in actions:
            value, kind = (
                self.expr(action["expression"])
                if "expression" in action
                else ((), "number")
            )
            if kind != "number":
                raise ValueError("Actuator expression must be numeric.")
            values.append(value)
        priority = draft.get("priority", 0)
        policy = draft.get("arbitration", "priority")
        if (
            type(priority) is not int
            or not -128 <= priority <= 127
            or policy not in POLICIES
        ):
            raise ValueError("Invalid runtime priority or arbitration policy.")
        schedule = draft.get("schedule", {})
        fields(schedule, ("startMs", "endMs", "everyMs"))
        start, end, every = (
            milliseconds(schedule.get(k, default))
            for k, default in (("startMs", 0), ("endMs", 0), ("everyMs", 0))
        )
        if end and end < start:
            raise ValueError("Schedule end precedes start.")
        trigger = draft.get("trigger")
        if trigger is not None and trigger not in self.event_names:
            raise ValueError("Unknown event subscription.")
        transitions = []
        effect_targets = {effect.target for effect in effects}
        for item in records(draft.get("transitions", []), 16):
            fields(item, ("variable", "from", "to", "when"))
            index = self.names.get(item.get("variable"))
            if (
                index is None
                or self.registers[index].readonly
                or self.registers[index].type != "state"
            ):
                raise ValueError("Transitions require a mutable named-state variable.")
            if index in effect_targets:
                raise ValueError(
                    "A state machine with transitions cannot also receive assignments."
                )
            states = self.registers[index].states
            if item.get("from") not in states or item.get("to") not in states:
                raise ValueError(
                    "Transition endpoints must belong to the selected state machine."
                )
            guard, kind = self.expr(item["when"]) if "when" in item else ((), "boolean")
            if kind != "boolean":
                raise ValueError("Transition guards must be Boolean.")
            transitions.append(
                Transition(
                    index, states.index(item["from"]), states.index(item["to"]), guard
                )
            )
        return Runtime(
            tuple(self.registers),
            tuple(self.events),
            when[0],
            tuple(effects),
            tuple(values),
            priority,
            policy,
            milliseconds(draft.get("timeoutMs", 0)),
            start,
            end,
            every,
            self.event_names[trigger] if trigger is not None else -1,
            tuple(transitions),
        )


def evaluate(tokens, readings, registers, events):
    stack = []
    for token in tokens:
        op = token.op
        if op == "literal":
            stack.append(token.value)
        elif op == "signal":
            stack.append(readings[token.source])
        elif op == "register":
            stack.append(registers[token.source])
        elif op == "event":
            stack.append(float(events[token.source]))
        elif op in ("neg", "abs", "not"):
            a = stack.pop()
            stack.append(
                None
                if a is None
                else -a if op == "neg" else abs(a) if op == "abs" else float(not a)
            )
        else:
            b, a = stack.pop(), stack.pop()
            if op in ("and", "or"):
                decisive = 0.0 if op == "and" else 1.0
                value = (
                    decisive
                    if a == decisive or b == decisive
                    else None if a is None or b is None else 1.0 - decisive
                )
            elif a is None or b is None:
                value = None
            elif op in ("div", "mod") and b == 0:
                value = None
            else:
                value = {
                    "add": lambda: a + b,
                    "sub": lambda: a - b,
                    "mul": lambda: a * b,
                    "div": lambda: a / b,
                    "mod": lambda: fmod(a, b),
                    "min": lambda: min(a, b),
                    "max": lambda: max(a, b),
                    "less": lambda: a < b,
                    "le": lambda: a <= b,
                    "eq": lambda: a == b,
                    "ne": lambda: a != b,
                    "gt": lambda: a > b,
                    "ge": lambda: a >= b,
                    "xor": lambda: bool(a) != bool(b),
                }[op]()
            stack.append(value)
        if stack[-1] is not None:
            # The generated evaluator rounds each operation to float before checking its limit.
            try:
                rounded = f32(stack[-1])
            except OverflowError:
                rounded = None
            stack[-1] = (
                rounded if rounded is not None and abs(rounded) <= LIMIT else None
            )
    return stack[-1] if stack else 1.0


class RuntimeState:
    def __init__(self, runtime):
        self.registers = [r.initial for r in runtime.registers]
        self.events = [
            dict(raw=False, stable=False, candidate=False, since=0)
            for _ in runtime.events
        ]
        self.fired = set()
        self.last_slot = -1

    def sample(self, runtime, readings, now, injected):
        pulses = []
        for i, (event, state) in enumerate(zip(runtime.events, self.events)):
            if event.external:
                pulses.append(i in injected)
                continue
            value = evaluate(event.expression, readings, self.registers, [])
            if value is None:
                # Missing data cannot manufacture a falling edge or complete a debounce.
                state["since"] = now
                pulses.append(False)
                continue
            raw = (
                value > event.low
                if state["raw"] and event.low < event.high
                else value >= event.high
            )
            state["raw"] = raw
            if raw != state["candidate"]:
                state["candidate"], state["since"] = raw, now
            old = state["stable"]
            if now - state["since"] >= event.debounce_ms:
                state["stable"] = raw
            new = state["stable"]
            pulses.append(
                new
                if event.edge == "level"
                else (
                    new and not old
                    if event.edge == "rising"
                    else old and not new if event.edge == "falling" else old != new
                )
            )
        slot = (
            (now - runtime.start_ms) // runtime.every_ms
            if runtime.every_ms and now >= runtime.start_ms
            else -1
        )
        tick = not runtime.every_ms or slot >= 0 and slot != self.last_slot
        self.last_slot = slot
        return pulses, tick and (runtime.trigger < 0 or pulses[runtime.trigger])
