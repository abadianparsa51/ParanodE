"""Lower the validated digital graph into synthesizable HDL and generated testbenches."""

from hashlib import sha256

LANGUAGES = ("verilog", "systemverilog", "vhdl")


def symbol(identity):
    return "pa" + identity.encode("ascii").hex()


def checksum(content):
    return sha256(content.encode("utf-8")).hexdigest()


def literal(width, value, vhdl=False):
    if not vhdl:
        return f"{width}'h{value:x}"
    bits = f"{value:0{width}b}"
    return f"'{bits}'" if width == 1 else f'"{bits}"'


def declaration(width, vhdl):
    if vhdl:
        return "std_logic" if width == 1 else f"std_logic_vector({width - 1} downto 0)"
    return "" if width == 1 else f"[{width - 1}:0] "


def expression(node, vhdl):
    width, op = node["width"], node["op"]
    args = [symbol(arg) for arg in node["args"]]
    if op == "constant":
        return literal(width, node["value"], vhdl)
    a = args[0]
    if op == "not":
        return f"not {a}" if vhdl else f"~{a}"
    b = args[1]
    if op == "mux":
        return (
            f"{b} when {a} = '1' else {args[2]}" if vhdl else f"{a} ? {b} : {args[2]}"
        )
    if op == "equal":
        return f"'1' when {a} = {b} else '0'" if vhdl else f"{a} == {b}"
    if op == "add":
        if not vhdl:
            return f"{a} + {b}"
        return (
            f"{a} xor {b}"
            if width == 1
            else f"std_logic_vector(unsigned({a}) + unsigned({b}))"
        )
    if vhdl:
        return f"{a} {op} {b}"
    operator = {
        "and": "&",
        "or": "|",
        "xor": "^",
        "nand": "&",
        "nor": "|",
        "xnor": "^",
    }[op]
    expr = f"{a} {operator} {b}"
    return f"~({expr})" if op in ("nand", "nor", "xnor") else expr


def generate(design, language):
    if language not in LANGUAGES:
        raise ValueError("Choose Verilog, SystemVerilog or VHDL.")
    vhdl = language == "vhdl"
    ports = []
    for direction, group in (("input", design.inputs), ("output", design.outputs)):
        for key in group:
            shape = declaration(design.widths[key], vhdl)
            port = symbol(key)
            if vhdl:
                ports.append(
                    f"  {port}: { {'input': 'in', 'output': 'out'}[direction]} {shape}"
                )
            else:
                ports.append(f"  {direction} wire {shape}{port}")
    if vhdl:
        lines = [
            "library ieee;",
            "use ieee.std_logic_1164.all;",
            "use ieee.numeric_std.all;",
            "entity pa_design is port (",
            ";\n".join(ports),
            "); end entity;",
            "architecture rtl of pa_design is",
        ]
    else:
        lines = ["`timescale 1ns/1ps", "module pa_design (", ",\n".join(ports), ");"]
    for key, node in design.nodes.items():
        name = symbol(key)
        shape = declaration(node["width"], vhdl)
        register = node["op"] == "register"
        initial = literal(node["width"], node["initial"], vhdl) if register else None
        if vhdl:
            init = f" := {initial}" if register else ""
            lines.append(f"  signal {name}: {shape}{init};")
        else:
            lines.append(f"  {'reg' if register else 'wire'} {shape}{name};")
            if register:
                lines.append(f"  initial {name} = {initial};")
    if vhdl:
        lines.append("begin")
    for key, node in design.nodes.items():
        lhs = symbol(key)
        if node["op"] == "register":
            clock, rhs = symbol(node["clock"]), symbol(node["args"][0])
            if vhdl:
                lines += [
                    f"  process({clock}) begin",
                    f"    if rising_edge({clock}) then {lhs} <= {rhs}; end if;",
                    "  end process;",
                ]
            else:
                lines.append(f"  always @(posedge {clock}) {lhs} <= {rhs};")
        else:
            rhs = expression(node, vhdl)
            lines.append(f"  {lhs} <= {rhs};" if vhdl else f"  assign {lhs} = {rhs};")
    for key, out in design.outputs.items():
        lhs, rhs = symbol(key), symbol(out["source"])
        lines.append(f"  {lhs} <= {rhs};" if vhdl else f"  assign {lhs} = {rhs};")
    lines.append("end architecture;" if vhdl else "endmodule")
    source = "\n".join(lines) + "\n"
    return {
        "language": language,
        "source": source,
        "source_sha256": checksum(source),
        "signals": {
            key: {"symbol": symbol(key), "width": width}
            for key, width in design.widths.items()
        },
    }


def testbench(design, frames, duration_ns, language):
    vhdl = language == "vhdl"
    if vhdl:
        lines = [
            "library ieee;",
            "use ieee.std_logic_1164.all;",
            "entity pa_tb is end;",
            "architecture test of pa_tb is",
        ]
    else:
        lines = ["`timescale 1ns/1ps", "module pa_tb;"]
    ports = {**design.inputs, **design.outputs}
    for key in ports:
        shape = declaration(design.widths[key], vhdl)
        if vhdl:
            lines.append(f"  signal {symbol(key)}: {shape};")
        else:
            lines.append(
                f"  {'reg' if key in design.inputs else 'wire'} {shape}{symbol(key)};"
            )
    if vhdl:
        lines += [
            "begin",
            "  dut: entity work.pa_design port map (",
            ",\n".join(f"    {symbol(key)} => {symbol(key)}" for key in ports),
            "  );",
            "  process begin",
        ]
    else:
        lines += [
            "  pa_design dut (",
            ",\n".join(f"    .{symbol(key)}({symbol(key)})" for key in ports),
            "  );",
            "  initial begin",
            '    $dumpfile("trace.vcd");',
            "    $dumpvars(1, dut);",
        ]
    previous, time = {}, 0
    for at, current, _ in frames:
        if at > time:
            lines.append(
                f"    wait for {at - time} ns;" if vhdl else f"    #{at - time};"
            )
        for key, value in current.items():
            if previous.get(key) != value:
                assign = "<=" if vhdl else "="
                lines.append(
                    f"    {symbol(key)} {assign} {literal(design.widths[key], value, vhdl)};"
                )
        previous, time = current, at
    if vhdl:
        lines += [
            f"    wait for {duration_ns - time} ns;",
            "    std.env.stop;",
            "    wait;",
            "  end process;",
            "end architecture;",
        ]
    else:
        lines += [f"    #{duration_ns - time};", "    $finish;", "  end", "endmodule"]
    return "\n".join(lines) + "\n"
