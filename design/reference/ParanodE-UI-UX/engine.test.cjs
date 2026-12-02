const assert = require("node:assert/strict"),
  E = require("./engine.js");
const g = {
  nodes: [
    { id: 1, type: "WHERE", props: { signal: "distance", threshold: 20 } },
    { id: 2, type: "THEN", props: { target: "servo", value: 90 } },
    { id: 3, type: "RELEASE", props: { target: "servo", value: 0 } },
  ],
  edges: [
    [1, 2],
    [1, 3],
  ],
};
assert.equal(E.runGraph(g, { distance: 10 }).outputs.servo, 90);
assert.equal(E.runGraph(g, { distance: 35 }).outputs.servo, 0);
const t = {
  nodes: [
    { id: 1, type: "WHERE", props: { threshold: 20 } },
    { id: 2, type: "TIMER", props: { seconds: 1 } },
    { id: 3, type: "THEN", props: { value: 75 } },
  ],
  edges: [
    [1, 2],
    [2, 3],
  ],
};
let r = E.runGraph(t, { distance: 10 }, {}, 0);
assert.equal(r.outputs.servo, undefined);
assert.equal(r.states[2].waiting, true);
r = E.runGraph(t, { distance: 10 }, r.states, 1000);
assert.equal(r.outputs.servo, 75);
const ev = {
  nodes: [
    { id: 1, type: "EVENT", props: { signal: "gpsInside" } },
    { id: 2, type: "THEN", props: { value: 45 } },
  ],
  edges: [[1, 2]],
};
r = E.runGraph(ev, { gpsInside: false });
assert.equal(r.outputs.servo, undefined);
r = E.runGraph(ev, { gpsInside: true }, r.states);
assert.equal(r.outputs.servo, 45);
assert.equal(
  E.graphErrors({
    nodes: g.nodes,
    edges: [
      [1, 2],
      [2, 1],
    ],
  }).length,
  1
);
assert.equal(E.distance({ lat: 0, lon: 0 }, { lat: 0, lon: 0 }), 0);
assert.ok(E.distance({ lat: 0, lon: 0 }, { lat: 0, lon: 0.001 }) > 110);
let net = E.netModel({
  jumpers: [["a1:0", "rail+:0"]],
  supplies: { "rail+:1": 5 },
});
assert.ok(net.same("a1:4", "rail+:12"));
assert.deepEqual(net.voltage("a1:3"), [5]);
assert.equal(net.same("a1:0", "b1:0"), false);
net = E.netModel({
  jumpers: [["rail+:0", "rail-:0"]],
  supplies: { "rail+:1": 5, "rail-:1": 0 },
});
assert.equal(net.errors.length, 1);
console.log(
  "PASS: graph branches, independent node properties, timer, events, cycles, geographic distance, breadboard continuity and rail shorts"
);
