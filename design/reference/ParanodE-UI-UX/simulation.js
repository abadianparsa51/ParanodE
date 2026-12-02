/* Local conceptual electrical model; never accesses devices. */
const catalog = [
  ["HC-SR04", "GPIO", 5, 15],
  ["HC-SR505", "GPIO", 5, 1],
  ["BH1750", "I²C", 3.3, 1],
  ["ADXL345", "I²C", 3.3, 1],
  ["TCRT5000", "ADC", 3.3, 20],
  ["SW18010P", "GPIO", 3.3, 1],
  ["NEO-6M", "UART", 3.3, 45],
  ["SG90", "PWM", 5, 650],
  ["Relay", "GPIO", 5, 70],
  ["ST7735", "SPI", 3.3, 40],
  ["LED", "GPIO", 3.3, 10],
  ["Button", "GPIO", 3.3, 0],
  ["Battery", "Power", 5, 0],
  ["Resistor", "Passive", 3.3, 0],
];
const profiles = {
  "ESP32 DevKit V1": {
    pins: [
      2, 4, 5, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33,
      34, 35, 36, 39,
    ],
    input: [34, 35, 36, 39],
    adc: [32, 33, 34, 35, 36, 39],
  },
  "ESP32-CAM": {
    pins: [2, 4, 12, 13, 14, 15, 16],
    input: [],
    adc: [2, 4, 12, 13, 14, 15],
  },
  "ESP32-S3 Super Mini": {
    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
    input: [],
    adc: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
  },
};
let sim = Object.assign(
  {
    distance: 35,
    threshold: 20,
    angle: 90,
    release: 0,
    delay: 0,
    enabled: true,
    running: true,
    board: "ESP32 DevKit V1",
    modules: ["HC-SR04", "SG90"],
    wires: [],
    voltage: 5,
    budget: 1000,
    servo: 0,
    events: [],
    values: {},
  },
  data.sim || {}
);
data.sim = sim;
data.board = sim.board;
let history = [],
  future = [],
  pending = null,
  lastCondition = null;
function commit(fn) {
  history.push(JSON.stringify(sim));
  history = history.slice(-40);
  future = [];
  fn();
  persistSim();
  updateSimulation();
}
function persistSim() {
  data.sim = sim;
  data.board = sim.board;
  localStorage.setItem(
    "paranode-complete",
    JSON.stringify({ project: $("#projectLabel").textContent, data })
  );
}
function hardware(name) {
  let kind =
    name === "HC-SR04" ? "sonar" : name === "SG90" ? "servo" : "module";
  return `<svg class="hardware ${kind}" viewBox="0 0 200 115" role="img" aria-label="${name} illustration"><rect x="8" y="10" width="184" height="90" rx="8" fill="${
    kind === "servo" ? "#2460a0" : "#264c39"
  }" stroke="#83a678" stroke-width="2"/>${
    kind === "sonar"
      ? '<circle cx="55" cy="50" r="30" fill="#a7afb1"/><circle cx="145" cy="50" r="30" fill="#a7afb1"/><circle cx="55" cy="50" r="23" fill="#333e43"/><circle cx="145" cy="50" r="23" fill="#333e43"/>'
      : kind === "servo"
      ? '<circle cx="100" cy="48" r="20" fill="#eee"/><g class="servo-arm" style="transform-origin:100px 48px"><rect x="94" y="15" width="12" height="65" rx="6" fill="white"/></g>'
      : '<rect x="65" y="23" width="70" height="45" fill="#111" stroke="#a0aa91"/>'
  }<text x="100" y="91" text-anchor="middle" fill="white" font-size="10">${name}</text><path d="M80 100v12m10-12v12m10-12v12m10-12v12m10-12v12" stroke="#d8c179" stroke-width="4"/></svg>`;
}
function validate() {
  const p = profiles[sim.board],
    errors = [],
    used = new Set();
  for (const wire of sim.wires) {
    const m = catalog.find((m) => m[0] === wire.module);
    if (!m) continue;
    if (!p.pins.includes(+wire.pin))
      errors.push(`${wire.module}: GPIO ${wire.pin} is unavailable`);
    if (used.has(wire.pin))
      errors.push(`GPIO ${wire.pin}: assignment conflict`);
    used.add(wire.pin);
    if (
      ["PWM", "GPIO", "SPI", "UART"].includes(m[1]) &&
      p.input.includes(+wire.pin)
    )
      errors.push(`${wire.module}: GPIO ${wire.pin} is input-only`);
    if (m[1] === "ADC" && !p.adc.includes(+wire.pin))
      errors.push(`${wire.module}: GPIO ${wire.pin} has no modeled ADC`);
    if (+wire.rail < m[2])
      errors.push(`${wire.module}: supply ${wire.rail} V below ${m[2]} V`);
    if (+wire.rail > m[2])
      errors.push(`${wire.module}: supply voltage mismatch`);
    if (wire.module === "HC-SR04" && !wire.shift)
      errors.push(
        "HC-SR04: 5 V echo needs a divider / level shifter for 3.3 V GPIO"
      );
  }
  const load = sim.modules.reduce(
    (n, name) => n + (catalog.find((m) => m[0] === name)?.[3] || 0),
    0
  );
  if (load > sim.budget)
    errors.push(`Power overload: ${load} mA exceeds ${sim.budget} mA`);
  return { errors, load };
}
function updateSimulation() {
  let condition = sim.distance < sim.threshold;
  if (sim.running && sim.enabled) {
    const target = condition ? sim.angle : sim.release;
    if (condition !== lastCondition) {
      clearTimeout(pending);
      lastCondition = condition;
      sim.events.unshift(
        `[SENSOR] HC-SR04 ${sim.distance} cm · [RULE] ${
          condition ? "TRUE" : "FALSE"
        }`
      );
      if (sim.delay > 0) {
        pending = setTimeout(() => {
          sim.servo = target;
          sim.events.unshift(`[ACTION] SG90 → ${target}°`);
          paint();
        }, sim.delay * 1000);
      } else {
        sim.servo = target;
        sim.events.unshift(`[ACTION] SG90 → ${target}°`);
      }
    }
  }
  sim.events = sim.events.slice(0, 12);
  paint();
  persistSim();
}
function paint() {
  document
    .querySelectorAll("[data-distance]")
    .forEach((e) => (e.textContent = sim.distance + " cm"));
  document
    .querySelectorAll("[data-servo]")
    .forEach((e) => (e.textContent = sim.servo + "°"));
  document.querySelectorAll("[data-condition]").forEach((e) => {
    e.textContent = sim.distance < sim.threshold ? "TRUE" : "FALSE";
    e.style.color = sim.distance < sim.threshold ? "#b5ff00" : "#ffa85b";
  });
  document
    .querySelectorAll(".servo-arm")
    .forEach((e) => (e.style.transform = `rotate(${sim.servo}deg)`));
  document
    .querySelectorAll("[data-log]")
    .forEach((e) => (e.textContent = sim.events.join("\n")));
  document
    .querySelectorAll("[data-signal]")
    .forEach((e) =>
      e.setAttribute(
        "d",
        `M0 35H30V${sim.servo ? 5 : 35}H${50 + sim.servo / 2}V35H180`
      )
    );
  document
    .querySelectorAll("[data-running]")
    .forEach((e) => (e.textContent = sim.running ? "Ⅱ Pause" : "▶ Resume"));
  if ($("#validationList")) {
    let v = validate();
    $("#validationList").replaceChildren();
    (v.errors.length
      ? v.errors
      : ["No conflicts in the simplified model"]
    ).forEach((t) => {
      let p = document.createElement("p");
      p.textContent = t;
      p.style.color = v.errors.length ? "#ffae72" : "#b5ff00";
      $("#validationList").append(p);
    });
    $("#powerLoad").textContent = v.load + " / " + sim.budget + " mA";
  }
  document
    .querySelectorAll(".shared-readout")
    .forEach(
      (e) =>
        (e.textContent = `HC-SR04 ${sim.distance} cm  →  SG90 ${sim.servo}°`)
    );
}
const priorRender = render;
render = function (i) {
  priorRender(i);
  if ([2, 3, 4, 5].includes(i)) renderHardwareStudio(i);
  attachSim(i);
  paint();
};
function attachSim(i) {
  let w = $("#w" + i);
  if (w.querySelector(".shared-readout")) return;
  let strip = document.createElement("span");
  strip.className = "shared-readout badge";
  w.querySelector(".toolbar").append(strip);
  if (i === 0) {
    let card = document.createElement("div");
    card.className = "card live-display";
    card.innerHTML =
      '<small>LIVE SIMULATION DATA</small><div data-distance class="metric"></div><span>Servo <b data-servo></b></span>';
    $("#stage0").append(card);
  }
  if (i === 1) {
    $("#right1").insertAdjacentHTML(
      "beforeend",
      '<h3 style="margin-top:18px">Shared hardware state</h3><p>Distance <b data-distance></b></p><p>Servo <b data-servo></b></p>'
    );
  }
}
function renderHardwareStudio(i) {
  const l = $("#left" + i),
    s = $("#stage" + i),
    r = $("#right" + i);
  l.replaceChildren();
  s.replaceChildren();
  r.replaceChildren();
  if (i === 2) {
    l.innerHTML =
      '<h3>Hardware catalog</h3><input id="hardwareSearch" placeholder="Find component"><div id="hardwareList"></div><button id="breadboard">+ Breadboard</button>';
    function list() {
      const box = $("#hardwareList");
      box.replaceChildren();
      catalog
        .filter((m) =>
          m[0].toLowerCase().includes($("#hardwareSearch").value.toLowerCase())
        )
        .forEach((m) => {
          let b = document.createElement("button");
          b.textContent = m[0] + " · " + m[1];
          b.draggable = true;
          b.ondragstart = (e) => e.dataTransfer.setData("text", m[0]);
          b.onclick = () => addModule(m[0]);
          box.append(b);
        });
    }
    list();
    $("#hardwareSearch").oninput = list;
    s.innerHTML =
      '<div class="sectiontitle">Wiring canvas / click module pins to assign</div><div id="hardwareCanvas" class="hardware-canvas"></div>';
    r.innerHTML =
      '<h3>Pin assignment</h3><label>Module</label><select id="wireModule"></select><label>Board GPIO</label><input id="wirePin" type="number" value="18"><label>Power rail</label><select id="wireRail"><option>5</option><option>3.3</option></select><label><input type="checkbox" id="levelShift" style="width:auto"> Level shifter / divider</label><button id="assign">Connect signal</button><h3>Validation · simplified model</h3><label>Supply budget (mA)</label><input id="budget" type="number" min="1"><div id="powerLoad" class="metric"></div><div id="validationList"></div><button id="clearAllWires">Clear wires</button>';
    $("#budget").value = sim.budget;
    $("#budget").onchange = (e) =>
      commit(() => (sim.budget = Math.max(1, +e.target.value)));
    $("#assign").onclick = () =>
      commit(() => {
        sim.wires.push({
          module: $("#wireModule").value,
          pin: +$("#wirePin").value,
          rail: +$("#wireRail").value,
          shift: $("#levelShift").checked,
        });
        drawHardware();
      });
    $("#clearAllWires").onclick = () =>
      commit(() => {
        sim.wires = [];
        drawHardware();
      });
    s.ondragover = (e) => e.preventDefault();
    s.ondrop = (e) => {
      e.preventDefault();
      addModule(e.dataTransfer.getData("text"));
    };
    $("#breadboard").onclick = () => {
      if (!s.querySelector(".breadboard"))
        s.insertAdjacentHTML(
          "beforeend",
          '<div class="breadboard">Breadboard · simulated power rails + / −</div>'
        );
    };
    drawHardware();
  }
  if (i === 3) {
    l.innerHTML =
      '<h3>Scenario engine</h3><label>Condition</label><select><option>HC-SR04 distance below threshold</option></select><label>Threshold (cm)</label><input id="ruleThreshold" type="number" min="2" max="400"><label>THEN servo angle</label><input id="ruleAngle" type="number" min="0" max="180"><label>RELEASE angle</label><input id="releaseAngle" type="number" min="0" max="180"><label>Action delay (seconds)</label><input id="ruleDelay" type="number" min="0" max="30"><label><input id="ruleEnabled" type="checkbox" style="width:auto"> Rule enabled</label><button id="applyRule">Apply rule</button>';
    s.innerHTML =
      '<div class="sectiontitle">Live event graph · HC-SR04 → board GPIO → SG90 PWM</div><div class="ruleflow"><div class="card"><span class="badge">WHERE</span><h3>Distance &lt; threshold</h3><b data-condition></b></div><div class="flow-arrow">→</div><div class="card"><span class="badge">THEN</span><h3>Set servo angle</h3><div data-servo class="metric"></div></div><div class="flow-arrow">→</div><div class="card"><span class="badge">RELEASE</span><h3>Restore idle angle</h3><p>When condition becomes false</p></div></div><div class="grid simulation-pair"><div class="card">' +
      hardware("HC-SR04") +
      '<div data-distance class="metric"></div></div><div class="card">' +
      hardware("SG90") +
      '<div data-servo class="metric"></div></div></div>';
    r.innerHTML = simulationControls();
    [
      ["ruleThreshold", "threshold"],
      ["ruleAngle", "angle"],
      ["releaseAngle", "release"],
      ["ruleDelay", "delay"],
    ].forEach(([id, k]) => ($("#" + id).value = sim[k]));
    $("#ruleEnabled").checked = sim.enabled;
    $("#applyRule").onclick = () =>
      commit(() => {
        sim.threshold = Math.max(2, Math.min(400, +$("#ruleThreshold").value));
        sim.angle = Math.max(0, Math.min(180, +$("#ruleAngle").value));
        sim.release = Math.max(0, Math.min(180, +$("#releaseAngle").value));
        sim.delay = Math.max(0, Math.min(30, +$("#ruleDelay").value));
        sim.enabled = $("#ruleEnabled").checked;
        lastCondition = null;
      });
    bindControls();
  }
  if (i === 4) {
    l.innerHTML =
      '<h3>Module catalog</h3><input id="moduleQuery" placeholder="Search hardware"><label>Interface</label><select id="interfaceFilter"><option>All</option>' +
      ["GPIO", "ADC", "PWM", "I²C", "SPI", "UART", "Power", "Passive"]
        .map((t) => `<option>${t}</option>`)
        .join("") +
      "</select>";
    s.innerHTML =
      '<div class="sectiontitle">Simulation hardware library / 14 modules</div><div class="grid" id="realModules"></div>';
    r.innerHTML =
      '<h3>Module properties</h3><div id="moduleProperties">Select a module</div><p>Specifications are nominal simulation presets. Exact variants require their own datasheets.</p>';
    function list() {
      const box = $("#realModules");
      box.replaceChildren();
      catalog
        .filter(
          (m) =>
            m[0]
              .toLowerCase()
              .includes($("#moduleQuery").value.toLowerCase()) &&
            ($("#interfaceFilter").value === "All" ||
              m[1] === $("#interfaceFilter").value)
        )
        .forEach((m) => {
          let c = document.createElement("div");
          c.className = "card";
          c.innerHTML =
            hardware(m[0]) +
            `<h3>${m[0]}</h3><span class="badge">${m[1]}</span><p>${m[2]} V · ${
              m[3]
            } mA modeled peak</p><button>${
              sim.modules.includes(m[0]) ? "Remove" : "Install"
            }</button> <button>Properties</button>`;
          c.querySelectorAll("button")[0].onclick = () => {
            commit(() => {
              if (sim.modules.includes(m[0])) {
                sim.modules = sim.modules.filter((n) => n !== m[0]);
                sim.wires = sim.wires.filter((w) => w.module !== m[0]);
              } else sim.modules.push(m[0]);
            });
            list();
            if ($("#hardwareCanvas")) drawHardware();
          };
          c.querySelectorAll("button")[1].onclick = () => {
            $("#moduleProperties").textContent = `${m[0]} · ${m[1]} · ${
              m[2]
            } V · ${m[3]} mA. ${
              m[0] === "HC-SR04"
                ? "Echo is modeled as 5 V; use a divider or level shifter."
                : "Nominal demonstration profile."
            }`;
          };
          box.append(c);
        });
    }
    list();
    $("#moduleQuery").oninput = list;
    $("#interfaceFilter").onchange = list;
  }
  if (i === 5) {
    l.innerHTML = "<h3>Board selection</h3>";
    Object.keys(profiles).forEach((name) => {
      let b = document.createElement("button");
      b.textContent = name;
      b.onclick = () =>
        commit(() => {
          sim.board = name;
          data.board = name;
          renderHardwareStudio(5);
          syncContext();
          if ($("#hardwareCanvas")) drawHardware();
        });
      l.append(b);
    });
    l.insertAdjacentHTML(
      "beforeend",
      '<button id="boardFlip">↻ Front / back</button><p>Pin capabilities are a simplified exposed-pin subset. Reserved peripheral pins are excluded where modeled.</p>'
    );
    s.innerHTML = `<h2>${sim.board}</h2>${hardware(
      sim.board
    )}<div id="pinGrid" class="pins"></div><p id="pinDescription">Select a GPIO to inspect capabilities</p>`;
    profiles[sim.board].pins.forEach((pin) => {
      let b = document.createElement("button");
      b.textContent = "GPIO " + pin;
      b.onclick = () =>
        ($("#pinDescription").textContent = `GPIO ${pin} · ${
          profiles[sim.board].input.includes(pin) ? "Input only" : "GPIO / PWM"
        }${
          profiles[sim.board].adc.includes(pin) ? " / ADC" : ""
        } · 3.3 V logic`);
      $("#pinGrid").append(b);
    });
    r.innerHTML =
      '<h3>Board configuration</h3><div class="row">Logic level <b>3.3 V</b></div><div class="row">Interfaces <b>GPIO ADC PWM I²C SPI UART</b></div><label>Connection</label><span class="badge">SIMULATION ONLY</span><label>Device alias</label><input id="boardAlias"><button id="saveBoard">Save configuration</button>';
    $("#boardAlias").value = data.alias || "Field controller";
    $("#saveBoard").onclick = () =>
      commit(() => (data.alias = $("#boardAlias").value));
    $("#boardFlip").onclick = () => {
      const svg = s.querySelector("svg");
      svg.classList.toggle("back-view");
      $("#pinDescription").textContent = svg.classList.contains("back-view")
        ? "Back view · conceptual trace illustration"
        : "Front view · component side";
    };
  }
}
function simulationControls() {
  return (
    '<h3>ParanodE simulation</h3><button data-running id="simRun"></button><label>HC-SR04 distance (cm)</label><input id="sensorDistance" type="range" min="2" max="100" value="' +
    sim.distance +
    '"><div data-distance class="metric"></div><label>Servo response</label><div data-servo class="metric"></div><svg viewBox="0 0 180 45"><path data-signal fill="none" stroke="#b5ff00" stroke-width="2"/></svg><h3>Simulation log</h3><pre data-log></pre>'
  );
}
function bindControls() {
  $("#sensorDistance").oninput = (e) =>
    commit(() => (sim.distance = +e.target.value));
  $("#simRun").onclick = () =>
    commit(() => {
      sim.running = !sim.running;
      if (!sim.running) clearTimeout(pending);
      else lastCondition = null;
    });
}
function addModule(name) {
  if (!catalog.some((m) => m[0] === name)) return;
  commit(() => {
    if (!sim.modules.includes(name)) sim.modules.push(name);
    drawHardware();
  });
}
function drawHardware() {
  let c = $("#hardwareCanvas");
  if (!c) return;
  c.replaceChildren();
  c.insertAdjacentHTML(
    "beforeend",
    `<div class="card hardware-board"><h3>${sim.board}</h3>${hardware(
      sim.board
    )}<small>3.3 V GPIO · external 5 V servo rail</small></div>`
  );
  sim.modules.forEach((name) => {
    let e = document.createElement("div");
    e.className = "card hardware-device";
    e.innerHTML =
      hardware(name) +
      `<h3>${name}</h3>` +
      (name === "HC-SR04"
        ? "<b data-distance></b>"
        : name === "SG90"
        ? "<b data-servo></b>"
        : '<span class="badge">' +
          (catalog.find((m) => m[0] === name)?.[1] || "External") +
          "</span>") +
      '<button class="assign-module">Assign pin</button>';
    e.querySelector("button").onclick = () => ($("#wireModule").value = name);
    c.append(e);
  });
  const select = $("#wireModule");
  select.replaceChildren();
  sim.modules.forEach((n) => {
    let o = document.createElement("option");
    o.textContent = n;
    select.append(o);
  });
  const wires = document.createElement("div");
  wires.className = "wire-list";
  sim.wires.forEach((wire, j) => {
    let b = document.createElement("button");
    b.textContent = `${wire.module} ━ GPIO ${wire.pin} / ${wire.rail} V ×`;
    b.onclick = () =>
      commit(() => {
        sim.wires.splice(j, 1);
        drawHardware();
      });
    wires.append(b);
  });
  c.append(wires);
  paint();
}
const simBar = document.createElement("div");
simBar.className = "simulation-bar";
simBar.innerHTML =
  '<span class="badge">LIVE SIMULATION</span><span data-distance></span> → <span data-servo></span><button id="openSimulation">Open simulation</button><button id="undoSim">↶ Undo</button><button id="redoSim">↷ Redo</button>';
$("#desktop").append(simBar);
$("#openSimulation").onclick = () => openApp(3);
$("#undoSim").onclick = () => restore(history, future);
$("#redoSim").onclick = () => restore(future, history);
function restore(from, to) {
  if (!from.length) return;
  to.push(JSON.stringify(sim));
  sim = JSON.parse(from.pop());
  data.sim = sim;
  lastCondition = null;
  updateSimulation();
  [2, 3, 4, 5].forEach((i) => {
    if ($("#w" + i)) renderHardwareStudio(i);
  });
  if ($("#sensorDistance")) bindControls();
  syncContext();
}
attachSim(0);
updateSimulation();
