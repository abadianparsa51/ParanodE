"""Strict shared-model to SPICE conversion; unsupported parts fail explicitly."""

import math
import hashlib
from . import circuit


def number(value):
    circuit.require(circuit.finite(value), "SPICE values must be finite numbers.")
    return format(value, ".15g")


def generate(model, registry, configuration):
    circuit.require(
        isinstance(configuration, dict)
        and configuration.get("type") in ("op", "dc", "ac", "tran"),
        "Choose operating point, DC sweep, AC or transient analysis.",
    )
    kind = configuration["type"]
    required = {"type", "reference"}
    fields = {
        "op": set(),
        "dc": {"source", "start", "stop", "step"},
        "ac": {"start", "stop", "points", "spacing"},
        "tran": {"step", "stop", "initial_conditions"},
    }[kind]
    circuit.require(
        set(configuration) == required | fields,
        "Unexpected or missing electrical analysis arguments.",
    )
    graph = circuit.analyze(model, registry)
    circuit.require(
        not graph["errors"], "Resolve declared circuit errors before SPICE conversion."
    )
    parts = model["hardware"].get("components", [])
    circuit.require(
        1 <= len(parts) <= 128, "SPICE supports 1–128 explicitly modelled components."
    )
    for component in parts:
        profile = registry[component["profile"]]
        circuit.require(
            profile.get("electrical_model") == "ideal-primitive"
            and profile.get("spice_primitive") in ("R", "C", "L", "V"),
            "Unsupported circuit conversion: "
            + component["profile"]
            + " has no verified SPICE model adapter.",
        )
    reference = circuit.reference(configuration["reference"])
    groups = {
        tuple((end["component"], end["pin"]) for end in net["terminals"]): net
        for net in graph["nets"]
    }
    reference_group = next((group for group in groups if reference in group), None)
    circuit.require(
        reference_group is not None,
        "The SPICE reference must identify a real circuit terminal.",
    )
    assigned = {}
    node_mapping = {}
    counter = 0
    for group in groups:
        if group == reference_group:
            node = "0"
        else:
            counter += 1
            node = str(counter)
        node_mapping[node] = [{"component": a, "pin": b} for a, b in group]
        for terminal in group:
            assigned[terminal] = node
    names = {}
    lines = ["ParanodE generated electrical model", ".options filetype=ascii numdgt=15"]
    ac_excitation = False
    for index, component in enumerate(parts, 1):
        profile = registry[component["profile"]]
        primitive = profile["spice_primitive"]
        parameters = component["parameters"]
        name = primitive + str(index)
        names[component["id"]] = name
        pins = ("positive", "negative") if primitive == "V" else ("1", "2")
        nodes = [assigned[(component["id"], pin)] for pin in pins]
        circuit.require(
            nodes[0] != nodes[1],
            "A model component has both terminals shorted; repair its connectivity.",
        )
        field = {
            "R": "resistance",
            "C": "capacitance",
            "L": "inductance",
            "V": "voltage",
        }[primitive]
        value = number(parameters[field])
        if primitive == "V":
            value = "DC " + value
            if parameters.get("ac_voltage", 0):
                ac_excitation = True
                value += " AC " + number(parameters["ac_voltage"])
        lines.append(" ".join([name, *nodes, value]))
    if kind == "op":
        lines.append(".op")
    elif kind == "dc":
        source = configuration["source"]
        part = next(
            (
                p
                for p in parts
                if p["id"] == source
                and registry[p["profile"]]["spice_primitive"] == "V"
            ),
            None,
        )
        circuit.require(
            part is not None,
            "DC sweep requires an installed independent voltage source.",
        )
        start, stop, step = (configuration[key] for key in ("start", "stop", "step"))
        circuit.require(
            all(circuit.finite(v) for v in (start, stop, step))
            and step != 0
            and (stop - start) / step >= 0
            and (stop - start) / step <= 9999
            and abs(start) <= 1000
            and abs(stop) <= 1000,
            "DC sweep exceeds supported numerical/point bounds.",
        )
        lines.append(
            ".dc "
            + names[source]
            + " "
            + " ".join(number(v) for v in (start, stop, step))
        )
    elif kind == "ac":
        start, stop, points = (
            configuration[key] for key in ("start", "stop", "points")
        )
        spacing = configuration["spacing"]
        circuit.require(
            ac_excitation,
            "AC analysis requires an explicitly declared nonzero AC source amplitude.",
        )
        circuit.require(
            circuit.finite(start)
            and circuit.finite(stop)
            and 0 < start < stop <= 1e12
            and type(points) is int
            and 1 <= points <= 10000
            and spacing in ("lin", "dec", "oct"),
            "Invalid AC sweep bounds.",
        )
        total = (
            points
            if spacing == "lin"
            else points * math.log(stop / start, 10 if spacing == "dec" else 2) + 1
        )
        circuit.require(total <= 10000, "AC sweep exceeds the 10,000-point limit.")
        lines.append(
            ".ac "
            + spacing
            + " "
            + str(points)
            + " "
            + number(start)
            + " "
            + number(stop)
        )
    else:
        step, stop = configuration["step"], configuration["stop"]
        initial = configuration["initial_conditions"]
        circuit.require(
            circuit.finite(step)
            and circuit.finite(stop)
            and 0 < step <= stop <= 1e6
            and stop / step <= 10000,
            "Transient analysis exceeds supported time/point bounds.",
        )
        circuit.require(
            isinstance(initial, list) and len(initial) <= 128,
            "Initial conditions must be a bounded list of terminal/voltage pairs.",
        )
        nodes_seen = set()
        for item in initial:
            circuit.require(
                isinstance(item, dict) and set(item) == {"terminal", "voltage"},
                "Invalid initial voltage declaration.",
            )
            terminal = circuit.reference(item["terminal"])
            node = assigned.get(terminal)
            circuit.require(
                node is not None
                and node != "0"
                and node not in nodes_seen
                and circuit.finite(item["voltage"])
                and abs(item["voltage"]) <= 1000,
                "Initial voltage requires a unique non-reference node and finite bounded voltage.",
            )
            nodes_seen.add(node)
            lines.append(".ic v(" + node + ")=" + number(item["voltage"]))
        lines.append(
            ".tran " + number(step) + " " + number(stop) + (" uic" if initial else "")
        )
    lines.extend([".end", ""])
    return {
        "netlist": "\n".join(lines),
        "netlist_sha256": hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest(),
        "nodes": node_mapping,
        "components": names,
        "analysis": configuration,
        "coverage": "ideal-RCL-independent-voltage-sources",
        "physical_verified": False,
    }


def parse_ascii(raw):
    circuit.require(
        isinstance(raw, str) and len(raw) <= 32 * 1024 * 1024,
        "SPICE raw results exceed the accepted bound.",
    )
    header, separator, values = raw.partition("Values:\n")
    circuit.require(
        separator and "Binary:" not in header, "ngspice must return ASCII raw values."
    )
    metadata = {}
    for line in header.splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            key, value = line.split(":", 1)
            metadata[key] = value.strip()
    try:
        count = int(metadata["No. Variables"])
        points = int(metadata["No. Points"])
    except (ValueError, KeyError) as error:
        raise ValueError("Incomplete ngspice result metadata.") from error
    circuit.require(
        1 <= count <= 512 and 1 <= points <= 100000 and count * points <= 250000,
        "ngspice results exceed vector/point bounds.",
    )
    definitions = header.split("Variables:\n", 1)
    circuit.require(len(definitions) == 2, "Missing ngspice vector definitions.")
    vectors = []
    for line in definitions[1].splitlines():
        fields = line.split()
        if not fields:
            continue
        circuit.require(
            len(fields) >= 3 and fields[0] == str(len(vectors)),
            "Invalid ngspice vector definition.",
        )
        vectors.append({"name": fields[1], "unit": fields[2], "values": []})
    circuit.require(len(vectors) == count, "ngspice vector counts disagree.")
    tokens = values.split()
    cursor = 0
    complex_values = "complex" in metadata.get("Flags", "").split()
    for point in range(points):
        circuit.require(
            cursor < len(tokens) and tokens[cursor] == str(point),
            "ngspice point indices disagree.",
        )
        cursor += 1
        for vector in vectors:
            circuit.require(cursor < len(tokens), "Truncated ngspice point values.")
            text = tokens[cursor]
            cursor += 1
            try:
                if complex_values:
                    real, imag = (float(value) for value in text.split(","))
                    value = {"real": real, "imaginary": imag}
                    circuit.require(
                        math.isfinite(real) and math.isfinite(imag),
                        "Nonfinite ngspice complex result.",
                    )
                else:
                    value = float(text)
                    circuit.require(math.isfinite(value), "Nonfinite ngspice result.")
            except (TypeError, ValueError) as error:
                raise ValueError("Invalid ngspice numeric result.") from error
            vector["values"].append(value)
    circuit.require(
        cursor == len(tokens),
        "Unexpected extra ngspice plots/data; refuse ambiguous results.",
    )
    return {
        "plot": metadata.get("Plotname"),
        "complex": complex_values,
        "point_count": points,
        "vectors": vectors,
    }
