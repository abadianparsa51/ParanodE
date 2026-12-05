const A = require('node:assert/strict'),
  F = require('./footprint-layout'),
  V = require('./circuit-views-model');
const p = {
  board: 'ESP32 DevKit V1',
  parts: [
    { id: 'r', type: 'Resistor', ohms: 220 },
    { id: 'l', type: 'LED' },
  ],
  breadboards: [],
  wires: [
    { a: 'board:3V3', b: 'r:A' },
    { a: 'r:B', b: 'l:A' },
    { a: 'l:K', b: 'board:GND' },
  ],
};
const original = JSON.stringify(p),
  r = F.generate(p);
A.ok(r.ok, JSON.stringify(r.errors));
A.ok(V.equivalent(p, r.project));
A.equal(JSON.stringify(p), original);
A.equal(F.validateGeometry(r.project).ok, true);
const bad = JSON.parse(JSON.stringify(r.project));
bad.parts[1].holes.K = bad.parts[1].holes.A;
A.ok(F.validateGeometry(bad).errors.some((e) => e.includes('pitch')));
const overlap = JSON.parse(JSON.stringify(r.project));
overlap.parts[1].holes = { A: 'physicalbb0:a2:2', K: 'physicalbb0:a3:2' };
A.ok(F.validateGeometry(overlap).errors.some((e) => e.includes('collides')));
const unknown = JSON.parse(original);
unknown.parts.push({ id: 'u', type: 'SG90' });
A.equal(F.generate(unknown).ok, false);
A.equal(F.generate(p, 5).ok, false);
console.log(
  'PASS: 2.54 mm pitch, 7.62 mm resistor span, body bounds, collision rejection, unknown footprint rejection, small-board rejection, equivalence and source preservation',
);
