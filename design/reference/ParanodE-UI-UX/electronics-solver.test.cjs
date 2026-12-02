const A = require("node:assert/strict"),
  S = require("./electronics-solver");
const close = (a, b, t = 1e-6) => A.ok(Math.abs(a - b) < t, `${a} != ${b}`);
const divider = {
  parts: [
    { id: "v", kind: "V", a: "in", b: "0", value: 10 },
    { id: "r1", kind: "R", a: "in", b: "out", value: 1000 },
    { id: "r2", kind: "R", a: "out", b: "0", value: 1000 },
  ],
};
let r = S.run(divider).trace[0];
close(r.voltages.out, 5);
close(r.currents.r1, 0.005);
close(r.currents.r1, r.currents.r2);
close(r.powers.v + r.powers.r1 + r.powers.r2, 0);
const rc = {
  parts: [
    { id: "v", kind: "V", a: "in", b: "0", value: 5 },
    { id: "r", kind: "R", a: "in", b: "out", value: 1000 },
    { id: "c", kind: "C", a: "out", b: "0", value: 1e-6 },
  ],
};
r = S.run(rc, { mode: "transient", dt: 1e-5, duration: 0.005 });
close(r.trace[100].voltages.out, 5 * (1 - Math.exp(-1)), 0.02);
close(r.trace.at(-1).voltages.out, 5 * (1 - Math.exp(-5)), 0.002);
r = S.run(rc, { mode: "ac", frequency: 1 / (2 * Math.PI * 0.001) }).trace[0];
close(r.phasors.out.magnitude, 5 / Math.sqrt(2));
close(r.phasors.out.phase, -Math.PI / 4);
const rl = {
  parts: [
    { id: "v", kind: "V", a: "in", b: "0", value: 1 },
    { id: "r", kind: "R", a: "in", b: "out", value: 100 },
    { id: "l", kind: "L", a: "out", b: "0", value: 0.1 },
  ],
};
r = S.run(rl, { mode: "transient", dt: 1e-5, duration: 0.005 });
close(r.trace[100].currents.l, 0.01 * (1 - Math.exp(-1)), 0.00003);
A.throws(
  () =>
    S.run({ parts: [{ id: "d", kind: "diode", a: "a", b: "0", value: 1 }] }),
  /Unsupported/
);
A.throws(
  () => S.run({ parts: [{ id: "r", kind: "R", a: "a", b: "b", value: 1 }] }),
  /ground/
);
console.log(
  "PASS: divider, Ohm/KCL, power balance, RC transient/AC gain+phase, RL transient, unsupported and floating circuit rejection"
);
// Independent RK4 reference integration for the same RC initial-value problem.
let rk = 0;
const h = 1e-5;
for (let k = 0; k < 500; k++) {
  const f = (v) => (5 - v) / 0.001,
    k1 = f(rk),
    k2 = f(rk + (h * k1) / 2),
    k3 = f(rk + (h * k2) / 2),
    k4 = f(rk + h * k3);
  rk += (h * (k1 + 2 * k2 + 2 * k3 + k4)) / 6;
}
const be = S.run(rc, { mode: "transient", dt: h, duration: 0.005 }).trace.at(-1)
  .voltages.out;
close(be, rk, 0.002);
const fine = S.run(rc, {
  mode: "transient",
  dt: h / 2,
  duration: 0.005,
}).trace.at(-1).voltages.out;
A.ok(Math.abs(fine - rk) < Math.abs(be - rk));
const rated = JSON.parse(JSON.stringify(divider));
rated.parts[1].maxPower = 0.001;
A.ok(S.run(rated).warnings.some((w) => w.includes("rating")));
A.throws(() => S.run(rc, { mode: "ac", frequency: 0 }), /positive/);
A.throws(
  () => S.run(rc, { mode: "transient", dt: 0.01, duration: 0.001 }),
  /timestep/
);
console.log(
  `PASS: independent RK4 reference ${rk.toFixed(
    8
  )} V vs backward Euler ${be.toFixed(
    8
  )} V; timestep convergence, ratings and invalid analysis rejection`
);
