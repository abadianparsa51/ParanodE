(function (root) {
  const terminals = {
    Capacitor: { A: "PASSIVE", B: "PASSIVE" },
    Inductor: { A: "PASSIVE", B: "PASSIVE" },
    "DC Source": { A: "PASSIVE", B: "PASSIVE" },
    "AC Source": { A: "PASSIVE", B: "PASSIVE" },
    "HC-SR04": { VCC: "5V", TRIG: "GPIO_OUT", ECHO: "GPIO_IN_5V", GND: "GND" },
    "HC-SR505": { VCC: "5V", OUT: "GPIO_IN", GND: "GND" },
    BH1750: {
      VCC: "3V3",
      SDA: "I2C_SDA",
      SCL: "I2C_SCL",
      ADDR: "GPIO_IN",
      GND: "GND",
    },
    ADXL345: {
      VCC: "3V3",
      SDA: "I2C_SDA",
      SCL: "I2C_SCL",
      SDO: "GPIO_IN",
      CS: "GPIO_IN",
      GND: "GND",
    },
    TCRT5000: { VCC: "3V3", AO: "ADC", DO: "GPIO_IN", GND: "GND" },
    SW18010P: { VCC: "3V3", DO: "GPIO_IN", GND: "GND" },
    "NEO-6M": { VCC: "3V3", TX: "UART_RX", RX: "UART_TX", GND: "GND" },
    SG90: { VCC: "5V", PWM: "PWM", GND: "GND" },
    Relay: {
      VCC: "5V",
      IN: "GPIO_OUT",
      COM: "CONTACT",
      NO: "CONTACT",
      NC: "CONTACT",
      GND: "GND",
    },
    ST7735: {
      VCC: "3V3",
      SCK: "SPI_SCK",
      SDA: "SPI_MOSI",
      CS: "SPI_CS",
      DC: "GPIO_OUT",
      RST: "GPIO_OUT",
      BL: "PWM",
      GND: "GND",
    },
    LED: { A: "ANODE", K: "CATHODE" },
    Button: { A: "CONTACT", B: "CONTACT" },
    Battery: { "+": "5V", "-": "GND" },
    Resistor: { A: "PASSIVE", B: "PASSIVE" },
  };
  const boards = {
    "ESP32 DevKit V1": {
      chip: "ESP32-WROOM-32",
      cpu: "Dual core · up to 240 MHz",
      flash: "4 MB typical; verify module",
      ram: "520 KB SRAM",
      pins: [
        36, 39, 34, 35, 32, 33, 25, 26, 27, 14, 12, 13, 23, 22, 1, 3, 21, 19,
        18, 5, 17, 16, 4, 0, 2, 15,
      ],
      input: [34, 35, 36, 39],
      adc: [36, 39, 34, 35, 32, 33, 25, 26, 27, 14, 12, 13, 4, 0, 2, 15],
      reserved: [6, 7, 8, 9, 10, 11],
      strapping: [0, 2, 5, 12, 15],
      note: "30-pin simulation profile. Physical clones vary; verify board revision.",
    },
    "ESP32-CAM": {
      chip: "ESP32 + camera / PSRAM",
      cpu: "Dual core · up to 240 MHz",
      flash: "4 MB typical",
      ram: "520 KB SRAM + variant PSRAM",
      pins: [0, 1, 3, 2, 4, 12, 13, 14, 15, 16],
      input: [],
      adc: [0, 2, 4, 12, 13, 14, 15],
      reserved: [16],
      strapping: [0, 2, 12, 15],
      note: "Camera/SD sharing must be considered. GPIO16 reserved for PSRAM in this profile.",
    },
    "ESP32-S3 Super Mini": {
      chip: "ESP32-S3",
      cpu: "Dual core · up to 240 MHz",
      flash: "Variant dependent",
      ram: "512 KB SRAM; PSRAM variant dependent",
      pins: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
      input: [],
      adc: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
      reserved: [],
      strapping: [3],
      note: "Exposed-pin subset retained from project. Exact PCB revision is unverified.",
    },
  };
  function createNet(project) {
    const parent = new Map(),
      volts = new Map(),
      errors = [],
      valid = new Set();
    const find = (a) => {
      if (!parent.has(a)) parent.set(a, a);
      if (parent.get(a) !== a) parent.set(a, find(parent.get(a)));
      return parent.get(a);
    };
    const join = (a, b) => parent.set(find(a), find(b));
    const anchors = [];
    const add = (a) => {
      valid.add(a);
      find(a);
      anchors.push(a);
    };
    const profile = boards[project.board];
    profile.pins.forEach((p) => add("board:" + p));
    ["3V3", "5V", "GND"].forEach((p) => add("board:" + p));
    for (const part of project.parts)
      Object.keys(terminals[part.type] || {}).forEach((t) =>
        add(part.id + ":" + t)
      );
    for (const b of project.breadboards) {
      for (const side of ["a", "b"])
        for (let row = 1; row <= b.rows; row++)
          for (let col = 0; col < 5; col++) {
            const a = `${b.id}:${side}${row}:${col}`;
            add(a);
            if (col) join(a, `${b.id}:${side}${row}:0`);
          }
      for (const rail of ["+", "-"])
        for (let col = 0; col < b.rows; col++) {
          const a = `${b.id}:rail${rail}:${col}`;
          add(a);
          if (col && !(b.splitRails && col === Math.floor(b.rows / 2)))
            join(a, `${b.id}:rail${rail}:${col - 1}`);
        }
    }
    for (const p of project.parts) {
      if (p.type === "Button" && p.pressed) join(p.id + ":A", p.id + ":B");
      if (p.holes)
        for (const [terminal, hole] of Object.entries(p.holes)) {
          if (valid.has(p.id + ":" + terminal) && valid.has(hole))
            join(p.id + ":" + terminal, hole);
          else
            errors.push({
              message: `${p.id}: invalid hole placement`,
              anchor: hole,
            });
        }
    }
    for (const w of project.wires) {
      if (!valid.has(w.a) || !valid.has(w.b))
        errors.push({
          message: "Wire has a missing pin or hole",
          wire: w.id,
          anchor: !valid.has(w.a) ? w.a : w.b,
        });
      else join(w.a, w.b);
    }
    function supply(a, v) {
      const r = find(a);
      if (!volts.has(r)) volts.set(r, new Set());
      volts.get(r).add(v);
    }
    supply("board:3V3", 3.3);
    supply("board:5V", 5);
    supply("board:GND", 0);
    project.parts
      .filter((p) => p.type === "Battery")
      .forEach((p) => {
        supply(p.id + ":+", p.voltage || 5);
        supply(p.id + ":-", 0);
      });
    for (const [net, levels] of volts)
      if (levels.size > 1)
        errors.push({
          message: `Short circuit: ${[...levels].join(" / ")} V on one net`,
          anchor: anchors.find((a) => find(a) === net),
        });
    const level = (a) => [...(volts.get(find(a)) || [])];
    const gpioFor = (a) =>
      profile.pins.filter((p) => find("board:" + p) === find(a));
    const used = new Map();
    for (const p of project.parts)
      for (const [terminal, kind] of Object.entries(terminals[p.type] || {})) {
        const a = p.id + ":" + terminal,
          levels = level(a);
        if (["5V", "3V3", "GND"].includes(kind)) {
          const expected = kind === "5V" ? 5 : kind === "3V3" ? 3.3 : 0;
          if (levels.some((v) => v !== expected))
            errors.push({
              message: `${p.type} ${terminal}: expected ${expected} V`,
              anchor: a,
            });
        } else {
          const pins = gpioFor(a);
          for (const pin of pins) {
            if (profile.reserved.includes(pin))
              errors.push({
                message: `GPIO ${pin} is reserved`,
                anchor: "board:" + pin,
              });
            if (
              profile.input.includes(pin) &&
              /OUT|PWM|SPI|I2C|UART_TX/.test(kind)
            )
              errors.push({
                message: `GPIO ${pin} is input-only`,
                anchor: "board:" + pin,
              });
            if (kind === "ADC" && !profile.adc.includes(pin))
              errors.push({
                message: `GPIO ${pin} has no ADC`,
                anchor: "board:" + pin,
              });
            if (kind === "GPIO_IN_5V" && !p.levelShift)
              errors.push({
                message: `${p.type} ECHO needs a 5 V → 3.3 V divider`,
                anchor: a,
              });
            if (levels.some((v) => v > 3.3))
              errors.push({
                message: `GPIO ${pin}: overvoltage`,
                anchor: "board:" + pin,
              });
            if (!used.has(pin)) used.set(pin, []);
            used.get(pin).push({ part: p.id, type: p.type, kind, terminal });
          }
        }
      }
    for (const [pin, alloc] of used) {
      if (alloc.length < 2) continue;
      const kinds = new Set(alloc.map((a) => a.kind));
      const shared =
        kinds.size === 1 &&
        ["I2C_SDA", "I2C_SCL", "SPI_SCK", "SPI_MOSI"].includes(alloc[0].kind);
      if (!shared)
        errors.push({
          message: `GPIO ${pin}: resource conflict`,
          anchor: "board:" + pin,
        });
    }
    const addresses = new Map();
    for (const p of project.parts.filter((p) =>
      ["BH1750", "ADXL345"].includes(p.type)
    )) {
      const key =
        gpioFor(p.id + ":SDA").join(",") +
        "/" +
        gpioFor(p.id + ":SCL").join(",") +
        "/" +
        (p.address || (p.type === "BH1750" ? "0x23" : "0x53"));
      if (key.startsWith("//")) continue;
      if (addresses.has(key))
        errors.push({
          message: "I2C address conflict: " + key,
          anchor: p.id + ":SDA",
        });
      addresses.set(key, p.id);
    }
    for (const p of project.parts.filter((p) => p.type === "LED")) {
      const direct =
        level(p.id + ":A").some((v) => v > 0) && level(p.id + ":K").includes(0);
      if (direct)
        errors.push({
          message: "LED requires a series resistor",
          anchor: p.id + ":A",
        });
    }
    for (const p of project.parts.filter((p) => p.type === "Resistor"))
      if ((p.ohms ?? 220) <= 0)
        errors.push({
          message: "Resistance must be greater than zero",
          anchor: p.id + ":A",
        });
    return {
      errors,
      same: (a, b) => find(a) === find(b),
      level,
      gpioFor,
      used,
      valid,
      connected: (a) =>
        project.wires.some(
          (w) => find(w.a) === find(a) || find(w.b) === find(a)
        ) ||
        project.parts.some((p) =>
          Object.values(p.holes || {}).some((h) => find(h) === find(a))
        ),
    };
  }
  function resolveActions(actions, policy = "priority") {
    const outputs = {},
      conflicts = [];
    for (const target of new Set(actions.map((a) => a.target))) {
      const list = actions
        .filter((a) => a.target === target)
        .sort(
          (a, b) =>
            b.priority - a.priority || String(a.id).localeCompare(String(b.id))
        );
      if (new Set(list.map((a) => a.value)).size > 1)
        conflicts.push({ target, nodes: list.map((a) => a.id) });
      if (policy === "block" && new Set(list.map((a) => a.value)).size > 1)
        continue;
      outputs[target] = (
        policy === "last" ? list[list.length - 1] : list[0]
      ).value;
    }
    return { outputs, conflicts };
  }
  const api = { terminals, boards, createNet, resolveActions };
  if (typeof module !== "undefined") module.exports = api;
  root.ParanodeHardware = api;
})(typeof window === "undefined" ? globalThis : window);
