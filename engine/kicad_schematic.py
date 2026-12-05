"""Emit the supported ideal primitives as a native, self-contained KiCad schematic."""

import json
import re
import uuid
from xml.etree import ElementTree

SYMBOLS = {
    "ideal-resistor": ("R", "resistance"),
    "ideal-capacitor": ("C", "capacitance"),
    "ideal-inductor": ("L", "inductance"),
    "ideal-dc-source": ("V", "voltage"),
}
EFFECTS = "(effects (font (size 1.27 1.27)))"


def uid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "https://paranode.local/kicad/" + key))


def quote(value):
    return json.dumps(str(value), ensure_ascii=False)


def property_field(key, value, x, y, hidden=False):
    effects = "(effects (font (size 1.27 1.27)) (hide yes))" if hidden else EFFECTS
    return f"(property {quote(key)} {quote(value)} (at {x} {y} 0) {effects})"


def symbol(name, short_name, reference, pins):
    directions = ((-5.08, 0), (5.08, 180))
    terminals = " ".join(
        f"(pin passive line (at {x} 0 {angle}) (length 2.54)"
        f" (name {quote(name)} {EFFECTS}) (number {quote(number)} {EFFECTS}))"
        for (x, angle), (name, number) in zip(directions, pins)
    )
    return f"""(symbol "{name}" (pin_names (offset 0) (hide yes))
        (in_bom yes) (on_board yes)
        {property_field('Reference', reference, 0, 3.81)}
        {property_field('Value', short_name, 0, -3.81)}
        (symbol "{short_name}_0_1" (rectangle (start -2.54 1.27) (end 2.54 -1.27)
            (stroke (width 0.254) (type default)) (fill (type none))))
        (symbol "{short_name}_1_1" {terminals}))"""


def write(folder, model, prepared):
    parts = {part["id"]: part for part in model["hardware"]["components"]}
    if len(parts) > 48:
        raise ValueError(
            "The single-sheet KiCad schematic supports at most 48 components."
        )
    names = {
        (end["component"], end["pin"]): (f"N{index}", len(net["terminals"]))
        for index, net in enumerate(prepared["nets"], 1)
        for end in net["terminals"]
    }
    sheet_id = uid("sheet")
    expected, symbols, instances, attachments = {}, [], [], []
    for index, placement in enumerate(prepared["layout"]["placements"]):
        reference = placement["component"]
        part = parts[reference]
        if part["profile"] not in SYMBOLS:
            raise ValueError(
                "Unsupported KiCad schematic symbol for " + part["profile"]
            )
        if not re.fullmatch(r"[A-Za-z]+[0-9]+", reference):
            raise ValueError(
                "KiCad schematic requires an annotated component reference such as R1."
            )
        prefix, field = SYMBOLS[part["profile"]]
        short = f"{prefix}{index + 1}"
        lib_id = "ParanodE:" + short
        x, y = round(25.4 + (index % 6) * 40.64, 2), round(
            25.4 + (index // 6) * 20.32, 2
        )
        terminals = ("positive", "negative") if prefix == "V" else ("1", "2")
        pins = [(pin, placement["pads"][pin]) for pin in terminals]
        symbols.append((lib_id, short, prefix, pins))
        value = format(part["parameters"][field], ".15g")
        fields = " ".join(
            (
                property_field("Reference", reference, x, y - 3.81),
                property_field("Value", value, x, y + 3.81),
                property_field("Footprint", placement["footprint"], x, y, True),
            )
        )
        pin_ids = " ".join(
            f'(pin {quote(number)} (uuid "{uid(reference + "/" + number)}"))'
            for _, number in pins
        )
        instances.append(
            f"""(symbol (lib_id "{lib_id}") (at {x} {y} 0) (unit 1)
            (in_bom yes) (on_board yes) (dnp no) (uuid "{uid(reference)}")
            {fields} {pin_ids}
            (instances (project "project" (path "/{sheet_id}" (reference {quote(reference)}) (unit 1)))))"""
        )
        for side, (pin, number) in zip((-1, 1), pins):
            name, size = names[reference, pin]
            start = round(x + side * 5.08, 2)
            key = reference + "/" + pin
            expected[reference, number] = (name, size)
            if size == 1:
                attachments.append(
                    f'(no_connect (at {start} {y}) (uuid "{uid(key + "/nc")}"))'
                )
                continue
            end = round(start + side * 2.54, 2)
            attachments.extend(
                (
                    f"(wire (pts (xy {start} {y}) (xy {end} {y}))"
                    f' (stroke (width 0) (type default)) (uuid "{uid(key + "/wire")}"))',
                    f'(label "{name}" (at {end} {y} {0 if side < 0 else 180})'
                    f' (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{uid(key + "/label")}"))',
                )
            )
    library = "\n".join(
        symbol(short, short, ref, pins) for _, short, ref, pins in symbols
    )
    (folder / "primitives.kicad_sym").write_text(
        f'(kicad_symbol_lib (version 20231120) (generator "ParanodE")\n{library}\n)',
        encoding="utf-8",
    )
    (folder / "sym-lib-table").write_text(
        '(sym_lib_table (version 7) (lib (name "ParanodE")(type "KiCad")'
        '(uri "${KIPRJMOD}/primitives.kicad_sym")(options "")(descr "")))',
        encoding="utf-8",
    )
    embedded = "\n".join(symbol(*item) for item in symbols)
    schematic = folder / "project.kicad_sch"
    schematic.write_text(
        f'(kicad_sch (version 20250114) (generator "ParanodE") (uuid "{sheet_id}")'
        f' (paper "A4") (lib_symbols {embedded})\n'
        + "\n".join(instances + attachments)
        + '\n(sheet_instances (path "/" (page "1"))))',
        encoding="utf-8",
    )
    return schematic, expected


def verify(netlist, expected):
    root = ElementTree.parse(netlist).getroot()
    observed = {}
    for net in root.findall("./nets/net"):
        nodes = net.findall("node")
        name = net.attrib["name"].removeprefix("/")
        for node in nodes:
            terminal = (node.attrib["ref"], node.attrib["pin"])
            if terminal in observed:
                raise RuntimeError("KiCad schematic contains a duplicated pin mapping.")
            observed[terminal] = (name, len(nodes))
    if observed.keys() != expected.keys():
        raise RuntimeError(
            "KiCad schematic netlist differs from the canonical circuit."
        )
    for terminal, (name, size) in expected.items():
        actual = observed[terminal]
        if actual[1] != size or (size > 1 and actual[0] != name):
            raise RuntimeError(
                "KiCad schematic netlist differs from the canonical circuit."
            )
