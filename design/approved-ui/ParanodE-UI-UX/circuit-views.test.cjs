const A = require('node:assert/strict'),
  V = require('./circuit-views-model');
const p = {
  board: 'ESP32 DevKit V1',
  parts: [{ id: 's', type: 'SG90' }],
  breadboards: [],
  wires: [
    { a: 'board:5V', b: 's:VCC' },
    { a: 'board:GND', b: 's:GND' },
    { a: 'board:18', b: 's:PWM' },
  ],
};
const before = JSON.stringify(p),
  r = V.generate(p);
A.ok(r.ok);
A.ok(V.equivalent(p, r.project));
A.equal(JSON.stringify(p), before);
r.project.wires = r.project.wires.filter((w) => w.a !== 's:PWM');
A.equal(V.equivalent(p, r.project), false);
A.equal(V.generate(p, 1, 1).ok, false);
const short = JSON.parse(before);
short.wires.push({ a: 'board:5V', b: 'board:GND' });
A.equal(V.generate(short).ok, false);
console.log(
  'PASS: source immutability, generated equivalence, changed connection detection, capacity rejection and short rejection',
);
const resistor = JSON.parse(before);
resistor.parts.push({ id: 'r', type: 'Resistor', ohms: 220 });
const routed = V.generate(resistor);
A.ok(routed.ok);
routed.project.parts.find((p) => p.id === 'r').ohms = 1000;
A.equal(V.equivalent(resistor, routed.project), false);
console.log('PASS: component value changes invalidate equivalence');
