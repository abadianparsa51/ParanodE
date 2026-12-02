(function (root) {
  const H =
      typeof require === "function"
        ? require("./hardware-model")
        : root.ParanodeHardware,
    V =
      typeof require === "function"
        ? require("./circuit-views-model")
        : root.ParanodeCircuitViews;
  const pitch = 2.54;
  const library = {
    LED: {
      name: "5 mm radial LED · 2.54 mm leads",
      width: 5,
      height: 5,
      pins: { A: [0, 0], K: [2.54, 0] },
    },
    Resistor: {
      name: "Axial resistor · leads formed to 7.62 mm",
      width: 6.3,
      height: 2.5,
      pins: { A: [0, 0], B: [7.62, 0] },
    },
  };
  function intersects(a, b, gap = 0.5) {
    return (
      a.x - gap < b.x + b.width &&
      a.x + a.width + gap > b.x &&
      a.y - gap < b.y + b.height &&
      a.y + a.height + gap > b.y
    );
  }
  function validateGeometry(p) {
    const errors = [],
      placed = [];
    for (const part of p.parts) {
      if (!part.placement) continue;
      const fp = library[part.type],
        pl = part.placement;
      if (!fp) {
        errors.push(part.id + ": unknown footprint");
        continue;
      }
      const b = p.breadboards.find((b) => b.id === pl.board);
      if (!b) {
        errors.push(part.id + ": missing breadboard");
        continue;
      }
      const pts = Object.entries(fp.pins).map(([t, xy]) => {
        const id = part.holes?.[t],
          m = id?.match(/^([^:]+):([ab])(\d+):(\d)$/);
        if (!m || m[1] !== b.id || m[2] !== pl.bank) {
          errors.push(part.id + ": invalid terminal placement " + t);
          return null;
        }
        return {
          x: (Number(m[3]) - 1) * pitch,
          y: Number(m[4]) * pitch,
          expected: pl.rotation === 180 ? xy.map((v) => -v) : xy,
        };
      });
      if (pts.some((x) => !x)) continue;
      const base = pts[0];
      for (const pt of pts)
        if (
          Math.abs(pt.x - base.x - (pt.expected[0] - pts[0].expected[0])) >
            0.01 ||
          Math.abs(pt.y - base.y - (pt.expected[1] - pts[0].expected[1])) > 0.01
        )
          errors.push(part.id + ": lead pitch mismatch");
      const cx = (pts[0].x + pts[pts.length - 1].x) / 2,
        cy = base.y,
        body = {
          id: part.id,
          board: b.id,
          bank: pl.bank,
          x: cx - fp.width / 2,
          y: cy - fp.height / 2,
          width: fp.width,
          height: fp.height,
        };
      if (
        body.x < -0.5 ||
        body.x + body.width > (b.rows - 1) * pitch + 0.5 ||
        body.y < -0.5 ||
        body.y + body.height > 4 * pitch + 0.5
      )
        errors.push(part.id + ": body outside usable hole area");
      for (const other of placed)
        if (
          body.board === other.board &&
          body.bank === other.bank &&
          intersects(body, other)
        )
          errors.push(part.id + " collides with " + other.id);
      placed.push(body);
    }
    return { ok: !errors.length, errors, bodies: placed };
  }
  function generate(source, rows = 30, maxBoards = 8) {
    const p = JSON.parse(JSON.stringify(source)),
      unknown = p.parts.filter((x) => !library[x.type]);
    if (unknown.length)
      return {
        ok: false,
        errors: unknown.map(
          (x) => x.type + ": package dimensions / pin pitch not specified"
        ),
        correction:
          "Keep these modules external, or supply a verified package footprint. No layout was changed.",
      };
    if (
      H.createNet(p).errors.some((e) =>
        /Short circuit|missing|invalid hole/.test(e.message)
      )
    )
      return {
        ok: false,
        errors: ["Source has invalid topology or a short"],
        correction: "Correct source wiring first.",
      };
    const out = {
      ...p,
      parts: p.parts.map((x) => ({ ...x, holes: {}, placement: null })),
      breadboards: [],
      wires: [],
    };
    let cursor = 2,
      bi = 0,
      wi = 0;
    function board(index) {
      if (!out.breadboards[index])
        out.breadboards[index] = {
          id: "physicalbb" + index,
          rows,
          splitRails: true,
          x: (p.boardX || 20) + 300 + (index % 2) * (rows * 15 + 130),
          y: (p.boardY || 25) + Math.floor(index / 2) * 330,
        };
      return out.breadboards[index];
    }
    for (const part of out.parts) {
      const fp = library[part.type],
        span = Math.round(
          Math.max(...Object.values(fp.pins).map((p) => p[0])) / pitch
        );
      if (span + 5 > rows)
        return {
          ok: false,
          errors: [part.type + " cannot fit " + rows + " columns"],
          correction: "Use a larger breadboard.",
        };
      if (cursor + span + 2 > rows) {
        bi++;
        cursor = 2;
      }
      if (bi >= maxBoards)
        return {
          ok: false,
          errors: ["Insufficient collision-free board area"],
          correction: "Add more or larger breadboards.",
        };
      const b = board(bi);
      part.placement = {
        board: b.id,
        bank: "a",
        startRow: cursor,
        clearance: 0.5,
        footprint: fp.name,
      };
      for (const [t, xy] of Object.entries(fp.pins))
        part.holes[t] = `${b.id}:a${cursor + Math.round(xy[0] / pitch)}:${
          2 + Math.round(xy[1] / pitch)
        }`;
      cursor += span + 5;
    }
    const model = H.createNet(p),
      groups = V.partition(p);
    for (const group of groups) {
      const placed = group
        .map((id) => {
          const [pid, t] = id.split(":");
          return out.parts.find((x) => x.id === pid)?.holes[t];
        })
        .filter(Boolean);
      let base = placed[0] || group[0];
      for (const endpoint of group) {
        const [pid, t] = endpoint.split(":"),
          hole = out.parts.find((x) => x.id === pid)?.holes[t],
          target = hole || endpoint;
        if (target !== base)
          out.wires.push({
            id: "physicalwire" + wi++,
            a: base,
            b: target,
            color: group.some((x) => x.includes("GND")) ? "#aaa" : "#b5ff00",
            route: "orthogonal",
          });
      }
    }
    const geometry = validateGeometry(out),
      same = V.equivalent(p, out);
    return {
      ok: geometry.ok && same,
      project: out,
      errors: [
        ...geometry.errors,
        ...(!same ? ["Circuit equivalence failed"] : []),
      ],
      correction:
        "Increase board size or correct footprint dimensions; source remains unchanged.",
      geometry,
    };
  }
  const api = { pitch, library, intersects, validateGeometry, generate };
  if (typeof module !== "undefined") module.exports = api;
  root.ParanodeFootprints = api;
})(typeof window === "undefined" ? globalThis : window);
