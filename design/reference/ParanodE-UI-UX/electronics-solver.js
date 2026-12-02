(function (root) {
  function solve(A, b) {
    const n = b.length,
      a = A.map((r, i) => [...r, b[i]]);
    for (let k = 0; k < n; k++) {
      let p = k;
      for (let i = k + 1; i < n; i++)
        if (Math.abs(a[i][k]) > Math.abs(a[p][k])) p = i;
      if (Math.abs(a[p][k]) < 1e-14)
        throw Error(
          "Singular circuit: floating node, conflicting ideal sources or missing reference ground"
        );
      [a[k], a[p]] = [a[p], a[k]];
      for (let i = k + 1; i < n; i++) {
        const f = a[i][k] / a[k][k];
        for (let j = k; j <= n; j++) a[i][j] -= f * a[k][j];
      }
    }
    const x = Array(n).fill(0);
    for (let i = n - 1; i >= 0; i--) {
      let s = a[i][n];
      for (let j = i + 1; j < n; j++) s -= a[i][j] * x[j];
      x[i] = s / a[i][i];
    }
    return x;
  }
  function run(
    c,
    { mode = "dc", frequency = 1000, dt = 0.00001, duration = 0.01 } = {}
  ) {
    if (!["dc", "ac", "transient"].includes(mode))
      throw Error("Unsupported analysis");
    if (mode === "ac" && (!Number.isFinite(frequency) || frequency <= 0))
      throw Error("AC frequency must be positive");
    if (mode === "transient" && duration < dt)
      throw Error("Duration must include at least one timestep");
    if (c.parts.length > 120) throw Error("Prototype limit: 120 components");
    if (
      !Number.isFinite(dt) ||
      dt <= 0 ||
      !Number.isFinite(duration) ||
      duration <= 0 ||
      duration / dt > 10000
    )
      throw Error(
        "Choose positive timestep/duration and at most 10000 samples"
      );
    const unsupported = c.parts.filter(
      (p) => !["R", "C", "L", "V"].includes(p.kind)
    );
    if (unsupported.length)
      throw Error(
        "Unsupported models: " + unsupported.map((p) => p.id).join(", ")
      );
    for (const p of c.parts)
      if (!Number.isFinite(p.value) || (p.kind !== "V" && p.value <= 0))
        throw Error(p.id + ": parameter must be finite and positive");
    const nodes = [...new Set(c.parts.flatMap((p) => [p.a, p.b]))].filter(
      (n) => n !== "0"
    );
    if (!c.parts.some((p) => p.a === "0" || p.b === "0"))
      throw Error("No connected reference ground");
    const index = new Map(nodes.map((n, i) => [n, i])),
      sources = c.parts.filter(
        (p) => p.kind === "V" || (mode === "dc" && p.kind === "L")
      ),
      n = nodes.length + sources.length;
    if (n > 150) throw Error("Prototype limit: 150 unknowns");
    const trace = [],
      history = {},
      warnings = [];
    function one(t) {
      const ac = mode === "ac",
        size = ac ? n * 2 : n,
        A = Array.from({ length: size }, () => Array(size).fill(0)),
        b = Array(size).fill(0),
        idx = (x) => (x === "0" ? -1 : index.get(x));
      const add = (r, col, re, im = 0) => {
        if (r < 0 || col < 0) return;
        A[r][col] += re;
        if (ac) {
          A[r][col + n] -= im;
          A[r + n][col] += im;
          A[r + n][col + n] += re;
        }
      };
      const current = (a, bb, i) => {
        const x = idx(a),
          y = idx(bb);
        if (x >= 0) b[x] -= i;
        if (y >= 0) b[y] += i;
      };
      const conduct = (a, bb, re, im = 0) => {
        const x = idx(a),
          y = idx(bb);
        add(x, x, re, im);
        add(y, y, re, im);
        add(x, y, -re, -im);
        add(y, x, -re, -im);
      };
      const omega = 2 * Math.PI * frequency;
      for (const p of c.parts) {
        if (p.kind === "R") conduct(p.a, p.b, 1 / p.value);
        if (p.kind === "C") {
          if (ac) conduct(p.a, p.b, 0, omega * p.value);
          else if (mode === "transient") {
            const g = p.value / dt;
            conduct(p.a, p.b, g);
            current(p.a, p.b, -g * (history[p.id]?.v || 0));
          }
        }
        if (p.kind === "L") {
          if (ac) {
            if (frequency <= 0) throw Error("AC frequency must be positive");
            conduct(p.a, p.b, 0, -1 / (omega * p.value));
          } else if (mode === "transient") {
            conduct(p.a, p.b, dt / p.value);
            current(p.a, p.b, history[p.id]?.i || 0);
          }
        }
      }
      sources.forEach((p, j) => {
        const k = nodes.length + j,
          x = idx(p.a),
          y = idx(p.b);
        add(x, k, 1);
        add(y, k, -1);
        add(k, x, 1);
        add(k, y, -1);
        b[k] =
          p.kind === "L"
            ? 0
            : p.wave === "sine" && mode === "transient"
            ? p.value * Math.sin(2 * Math.PI * (p.frequency || frequency) * t)
            : p.wave === "square" && mode === "transient"
            ? p.value *
              (Math.sin(2 * Math.PI * (p.frequency || frequency) * t) >= 0
                ? 1
                : -1)
            : p.wave === "triangle" && mode === "transient"
            ? ((p.value * 2) / Math.PI) *
              Math.asin(Math.sin(2 * Math.PI * (p.frequency || frequency) * t))
            : p.value;
      });
      const x = solve(A, b),
        voltages = { 0: 0 },
        phasors = {},
        currents = {},
        powers = {};
      nodes.forEach((id, j) => {
        voltages[id] = x[j];
        if (ac)
          phasors[id] = {
            real: x[j],
            imag: x[j + n],
            magnitude: Math.hypot(x[j], x[j + n]),
            phase: Math.atan2(x[j + n], x[j]),
          };
      });
      for (const p of c.parts) {
        const v = (voltages[p.a] || 0) - (voltages[p.b] || 0);
        let i =
          p.kind === "R"
            ? v / p.value
            : p.kind === "V" || (mode === "dc" && p.kind === "L")
            ? x[nodes.length + sources.indexOf(p)]
            : p.kind === "C" && mode === "transient"
            ? (p.value / dt) * (v - (history[p.id]?.v || 0))
            : p.kind === "L" && mode === "transient"
            ? (history[p.id]?.i || 0) + (dt / p.value) * v
            : 0;
        currents[p.id] = i;
        powers[p.id] = v * i;
        if (mode === "transient") history[p.id] = { v, i };
        if (
          p.maxPower &&
          Math.abs(powers[p.id]) > p.maxPower &&
          !warnings.includes(p.id + ": power rating exceeded")
        )
          warnings.push(p.id + ": power rating exceeded");
      }
      return { time: t, voltages, phasors, currents, powers };
    }
    if (mode === "transient") {
      trace.push({
        time: 0,
        voltages: Object.fromEntries(["0", ...nodes].map((n) => [n, 0])),
        currents: {},
        powers: {},
        phasors: {},
      });
      for (let step = 1; step <= Math.floor(duration / dt + 1e-9); step++)
        trace.push(one(step * dt));
    } else trace.push(one(0));
    return {
      mode,
      trace,
      warnings,
      method:
        mode === "transient"
          ? "Modified nodal analysis · backward Euler · zero initial energy"
          : mode === "ac"
          ? "Complex modified nodal analysis · peak phasors"
          : "Modified nodal analysis · linear DC",
      limitations:
        "Ideal linear R/C/L/voltage sources only. No semiconductor, temperature, saturation, ESR or parasitic model.",
    };
  }
  const api = { solve, run };
  if (typeof module !== "undefined") module.exports = api;
  root.ParanodeElectronics = api;
})(typeof window === "undefined" ? globalThis : window);
