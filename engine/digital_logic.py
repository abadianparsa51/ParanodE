"""Validated, bit-vector digital designs shared by evaluation and HDL lowering."""

from dataclasses import dataclass
from itertools import product
import re

PRIMITIVES = {
    "constant": 0,
    "not": 1,
    "and": 2,
    "or": 2,
    "xor": 2,
    "nand": 2,
    "nor": 2,
    "xnor": 2,
    "add": 2,
    "equal": 2,
    "mux": 3,
    "register": 1,
}
MAX_EVENTS = 256
MAX_NS = 1_000_000


def fields(item, names, context):
    if not isinstance(item, dict) or set(item) != set(names.split()):
        raise ValueError(f"Invalid {context} fields. Expected: {names}.")


def identity(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z][A-Za-z0-9_-]{0,31}", value
    ):
        raise ValueError(
            "Digital identities must be 1 to 32 ASCII letters, digits, underscores or hyphens."
        )
    return value


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer in {low} to {high}.")
    return value


def collection(value, low, high, label):
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise ValueError(f"{label} must contain {low} to {high} entries.")
    return value


@dataclass
class Design:
    inputs: dict
    nodes: dict
    outputs: dict
    widths: dict
    order: list

    @property
    def registers(self):
        return {
            key: node for key, node in self.nodes.items() if node["op"] == "register"
        }


def validate(model):
    fields(model, "version inputs nodes outputs", "digital design")
    integer(model["version"], 1, 1, "Digital schema version")
    inputs, nodes, outputs, widths = {}, {}, {}, {}
    for kind, entries, low, limit in (
        ("input", model["inputs"], 0, 24),
        ("node", model["nodes"], 0, 96),
        ("output", model["outputs"], 1, 24),
    ):
        for entry in collection(entries, low, limit, f"Digital {kind}s"):
            if kind == "node":
                op = entry.get("op") if isinstance(entry, dict) else None
                if not isinstance(op, str) or op not in PRIMITIVES:
                    raise ValueError("Unsupported digital primitive.")
                extra = {"constant": " value", "register": " clock initial"}.get(op, "")
                fields(entry, "id width op args" + extra, "digital node")
            else:
                fields(
                    entry,
                    "id width" + (" source" if kind == "output" else ""),
                    f"digital {kind}",
                )
            key = identity(entry["id"])
            if key.lower() in {existing.lower() for existing in widths}:
                raise ValueError(f"Duplicate digital identity {key}.")
            widths[key] = integer(entry["width"], 1, 32, "Digital signal width")
            {"input": inputs, "node": nodes, "output": outputs}[kind][key] = entry

    def signal_width(key):
        if identity(key) not in inputs and key not in nodes:
            raise ValueError(f"Unknown digital signal {key}.")
        return widths[key]

    clocks = {
        identity(node["clock"]) for node in nodes.values() if node["op"] == "register"
    }
    for key, node in nodes.items():
        op, width = node["op"], widths[key]
        argc = PRIMITIVES[op]
        args = [
            signal_width(arg)
            for arg in collection(node["args"], argc, argc, f"{op} operands")
        ]
        if clocks.intersection(node["args"]):
            raise ValueError("Primary clocks cannot also drive digital data operands.")
        if op == "constant":
            integer(node["value"], 0, (1 << width) - 1, "Constant value")
        elif op == "register":
            integer(node["initial"], 0, (1 << width) - 1, "Initial register value")
            if identity(node["clock"]) not in inputs or widths[node["clock"]] != 1:
                raise ValueError("A register clock must be a one-bit primary input.")
        if op == "equal":
            valid = width == 1 and args[0] == args[1]
        elif op == "mux":
            valid = args == [1, width, width]
        else:
            valid = all(arg == width for arg in args)
        if not valid:
            raise ValueError(f"Operand width mismatch for {key}.")
    for key, output in outputs.items():
        if signal_width(output["source"]) != widths[key]:
            raise ValueError(f"Output width mismatch for {key}.")

    order, active, done = [], set(), set()

    def visit(key):
        if key in active:
            raise ValueError(f"Combinational cycle through {key}.")
        if key not in nodes or key in done or nodes[key]["op"] == "register":
            return
        active.add(key)
        for arg in nodes[key]["args"]:
            visit(arg)
        active.remove(key)
        done.add(key)
        order.append(key)

    for key in nodes:
        visit(key)
    return Design(inputs, nodes, outputs, widths, order)


def primitive(op, args, mask, node):
    if op == "constant":
        return node["value"]
    a = args[0]
    if op == "not":
        return mask ^ a
    b = args[1]
    if op == "mux":
        return b if a else args[2]
    if op == "equal":
        return int(a == b)
    if op == "add":
        return (a + b) & mask
    if op in ("and", "nand"):
        value = a & b
    elif op in ("or", "nor"):
        value = a | b
    else:
        value = a ^ b
    return mask ^ value if op in ("nand", "nor", "xnor") else value


def settle(design, inputs, state):
    values = {**inputs, **state}
    for key in design.order:
        node = design.nodes[key]
        values[key] = primitive(
            node["op"],
            [values[arg] for arg in node["args"]],
            (1 << node["width"]) - 1,
            node,
        )
    return {
        **values,
        **{key: values[out["source"]] for key, out in design.outputs.items()},
    }


def truth_table(design):
    if design.registers:
        raise ValueError("Sequential designs require a clocked simulation.")
    bits = sum(design.widths[key] for key in design.inputs)
    if bits > 10:
        raise ValueError("Truth tables support at most 10 input bits.")
    rows = []
    for vector in product(*(range(1 << design.widths[key]) for key in design.inputs)):
        inputs = dict(zip(design.inputs, vector))
        values = settle(design, inputs, {})
        rows.append(
            {"inputs": inputs, "outputs": {key: values[key] for key in design.outputs}}
        )
    return {
        "inputs": list(design.inputs),
        "outputs": list(design.outputs),
        "rows": rows,
    }


def stimulus(design, events, duration_ns):
    integer(duration_ns, 1, MAX_NS, "Simulation duration in ns")
    clocks = {node["clock"] for node in design.registers.values()}
    previous, time = {}, -1
    frames = []
    for event in collection(events, 1, MAX_EVENTS, "Stimulus events"):
        fields(event, "at_ns values", "stimulus event")
        at = integer(event["at_ns"], time + 1, duration_ns - 1, "Stimulus time in ns")
        values = event["values"]
        if not isinstance(values, dict) or set(values) - design.inputs.keys():
            raise ValueError("Stimulus may only drive primary inputs.")
        for key, value in values.items():
            integer(value, 0, (1 << design.widths[key]) - 1, f"Stimulus for {key}")
        if not frames and (
            at != 0
            or set(values) != design.inputs.keys()
            or any(values[k] for k in clocks)
        ):
            raise ValueError("Initialize every input at time zero with clocks low.")
        current = {**previous, **values}
        rising = {key for key in clocks if previous.get(key) == 0 and current[key] == 1}
        if rising and any(
            previous[key] != current[key] for key in current.keys() - clocks
        ):
            raise ValueError("Set data inputs before a rising clock edge.")
        frames.append((at, current, rising))
        time, previous = at, current
    return frames


def simulate(design, frames):
    registers = design.registers
    state = {key: node["initial"] for key, node in registers.items()}
    samples = []
    for time, inputs, rising in frames:
        before = settle(design, inputs, state)
        state.update(
            {
                key: before[node["args"][0]]
                for key, node in registers.items()
                if node["clock"] in rising
            }
        )
        samples.append({"at_ns": time, "values": settle(design, inputs, state)})
    return samples
