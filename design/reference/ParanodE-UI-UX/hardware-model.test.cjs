const A = require("node:assert/strict"),
  H = require("./hardware-model");
const p = {
  board: "ESP32 DevKit V1",
  parts: [{ id: "led1", type: "LED" }],
  breadboards: [{ id: "bb1", rows: 30, splitRails: true }],
  wires: [],
};
let n = H.createNet(p);
A.equal(n.same("bb1:a1:0", "bb1:a1:4"), true);
A.equal(n.same("bb1:a1:0", "bb1:b1:0"), false);
A.equal(n.same("bb1:rail+:0", "bb1:rail+:29"), false);
p.wires.push(
  { id: 1, a: "board:5V", b: "bb1:rail+:0" },
  { id: 2, a: "board:GND", b: "bb1:rail+:1" }
);
A.ok(H.createNet(p).errors.some((e) => e.message.includes("Short circuit")));
p.wires = [
  { id: 1, a: "board:5V", b: "led1:A" },
  { id: 2, a: "board:GND", b: "led1:K" },
];
A.ok(H.createNet(p).errors.some((e) => e.message.includes("resistor")));
p.parts = [{ id: "s1", type: "SG90" }];
p.wires = [{ a: "board:34", b: "s1:PWM" }];
A.ok(H.createNet(p).errors.some((e) => e.message.includes("input-only")));
p.wires = [{ a: "missing", b: "s1:PWM" }];
A.ok(H.createNet(p).errors.some((e) => e.message.includes("missing")));
A.deepEqual(
  H.resolveActions([
    { id: 1, target: "servo", value: 90, priority: 1 },
    { id: 2, target: "servo", value: 45, priority: 3 },
  ]).outputs,
  { servo: 45 }
);
A.deepEqual(
  H.resolveActions(
    [
      { id: 1, target: "servo", value: 90, priority: 1 },
      { id: 2, target: "servo", value: 45, priority: 3 },
    ],
    "block"
  ).outputs,
  {}
);
console.log(
  "PASS: hole banks, split rails, shorts, LED protection, GPIO capabilities, invalid anchors, action priority and conflict blocking"
);
const i2c = {
  board: "ESP32 DevKit V1",
  parts: [
    { id: "lux", type: "BH1750" },
    { id: "imu", type: "ADXL345" },
  ],
  breadboards: [],
  wires: [
    { a: "board:21", b: "lux:SDA" },
    { a: "board:21", b: "imu:SDA" },
    { a: "board:22", b: "lux:SCL" },
    { a: "board:22", b: "imu:SCL" },
  ],
};
A.equal(H.createNet(i2c).errors.length, 0);
i2c.parts.push({ id: "lux2", type: "BH1750" });
i2c.wires.push(
  { a: "board:21", b: "lux2:SDA" },
  { a: "board:22", b: "lux2:SCL" }
);
A.ok(
  H.createNet(i2c).errors.some((e) => e.message.includes("address conflict"))
);
i2c.parts[2].address = "0x5c";
A.equal(H.createNet(i2c).errors.length, 0);
for (const rows of [17, 30, 63]) {
  const board = {
    board: "ESP32 DevKit V1",
    parts: [],
    breadboards: [{ id: "b", rows, splitRails: true }],
    wires: [],
  };
  const m = H.createNet(board);
  A.equal([...m.valid].filter((x) => x.startsWith("b:")).length, rows * 12);
}
const serial = {
  board: "ESP32 DevKit V1",
  parts: [
    { id: "gps1", type: "NEO-6M" },
    { id: "gps2", type: "NEO-6M" },
  ],
  breadboards: [],
  wires: [
    { a: "board:16", b: "gps1:TX" },
    { a: "board:16", b: "gps2:TX" },
  ],
};
A.ok(
  H.createNet(serial).errors.some((e) =>
    e.message.includes("resource conflict")
  )
);
console.log(
  "PASS: 17/30/63-column identity counts, shared I2C bus, I2C addresses and UART resource conflicts"
);
const placed = {
  board: "ESP32 DevKit V1",
  parts: [
    { id: "l", type: "LED", x: 0, y: 0, holes: { A: "b:a1:0", K: "b:b1:0" } },
  ],
  breadboards: [{ id: "b", rows: 17, splitRails: true }],
  wires: [],
};
A.equal(H.createNet(placed).same("l:A", "b:a1:4"), true);
placed.parts[0].x = 400;
A.equal(H.createNet(placed).same("l:A", "b:a1:4"), true);
placed.parts[0].holes.A = "b:a99:0";
A.ok(
  H.createNet(placed).errors.some((e) => e.message.includes("invalid hole"))
);
console.log(
  "PASS: component terminal placement, movement-independent identity and invalid placement"
);
