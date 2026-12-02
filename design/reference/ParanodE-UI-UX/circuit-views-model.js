(function (root) {
  const H =
    typeof require === "function"
      ? require("./hardware-model.js")
      : root.ParanodeHardware;
  function endpoints(p) {
    return [
      ...H.boards[p.board].pins.map((n) => "board:" + n),
      ...["3V3", "5V", "GND"].map((n) => "board:" + n),
      ...p.parts.flatMap((x) =>
        Object.keys(H.terminals[x.type]).map((t) => x.id + ":" + t)
      ),
    ];
  }
  function partition(p) {
    const n = H.createNet(p),
      groups = [];
    for (const a of endpoints(p)) {
      const g = groups.find((g) => n.same(g[0], a));
      if (g) g.push(a);
      else groups.push([a]);
    }
    return groups.map((g) => g.sort()).sort((a, b) => a[0].localeCompare(b[0]));
  }
  function signature(p) {
    return {
      board: p.board,
      parts: p.parts
        .map(
          ({
            id,
            type,
            ohms,
            voltage,
            address,
            levelShift,
            eValue,
            wave,
            frequency,
            maxPower,
          }) => ({
            id,
            type,
            ohms: ohms ?? (type === "Resistor" ? 220 : null),
            voltage: voltage ?? (type === "Battery" ? 5 : null),
            address: address ?? null,
            levelShift: !!levelShift,
            eValue: eValue ?? null,
            wave: wave ?? null,
            frequency: frequency ?? null,
            maxPower: maxPower ?? null,
          })
        )
        .sort((a, b) => a.id.localeCompare(b.id)),
      nets: partition(p),
    };
  }
  function equivalent(a, b) {
    return JSON.stringify(signature(a)) === JSON.stringify(signature(b));
  }
  function generate(project, rows = 30, maxBoards = 8) {
    const p = JSON.parse(JSON.stringify(project));
    const errors = H.createNet(p).errors;
    if (
      errors.some((e) => /missing|invalid hole|Short circuit/.test(e.message))
    )
      return {
        ok: false,
        errors: errors.map((e) => e.message),
        correction:
          "Resolve missing anchors and shorts before generating a physical layout.",
      };
    const groups = partition(p);
    const needed = groups.reduce((n, g) => n + Math.ceil(g.length / 5), 0);
    if (needed > rows * 2 * maxBoards)
      return {
        ok: false,
        errors: ["Not enough isolated terminal groups"],
        correction: `Use at least ${Math.ceil(
          needed / (rows * 2)
        )} breadboards or a larger board.`,
      };
    const result = {
      ...p,
      breadboards: [],
      wires: [],
      parts: p.parts.map((x) => ({ ...x, holes: {} })),
    };
    let slot = 0,
      wire = 0;
    const hole = (s, c) => {
      const bi = Math.floor(s / (rows * 2)),
        local = s % (rows * 2),
        side = local < rows ? "a" : "b",
        row = (local % rows) + 1;
      if (!result.breadboards[bi])
        result.breadboards[bi] = {
          id: "layoutbb" + bi,
          rows,
          splitRails: true,
          x: 30 + (bi % 2) * (rows * 15 + 130),
          y: 450 + Math.floor(bi / 2) * 330,
        };
      return `layoutbb${bi}:${side}${row}:${c}`;
    };
    for (const group of groups) {
      let previous = null;
      for (let i = 0; i < group.length; i += 5) {
        const chunk = group.slice(i, i + 5),
          s = slot++;
        chunk.forEach((endpoint, col) => {
          const h = hole(s, col);
          result.wires.push({
            id: "layoutwire" + wire++,
            a: endpoint,
            b: h,
            color: endpoint.includes("GND")
              ? "#aaaaaa"
              : endpoint.includes("5V")
              ? "#ffb454"
              : "#b5ff00",
            route: "orthogonal",
          });
        });
        const first = hole(s, 0);
        if (previous)
          result.wires.push({
            id: "layoutwire" + wire++,
            a: previous,
            b: first,
            color: "#55c9ff",
            route: "orthogonal",
          });
        previous = first;
      }
    }
    const ok = equivalent(p, result);
    return {
      ok,
      project: result,
      errors: ok ? [] : ["Generated topology does not match source"],
      correction: ok
        ? ""
        : "Keep source circuit; inspect endpoint partition mismatch.",
    };
  }
  const api = { partition, signature, equivalent, generate };
  if (typeof module !== "undefined") module.exports = api;
  root.ParanodeCircuitViews = api;
})(typeof window === "undefined" ? globalThis : window);
