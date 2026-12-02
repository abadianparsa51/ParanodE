const ES = ParanodeElectronics;
let electricalResult = null,
  electricalError = "",
  electricalKey = "",
  electricalTimer = null;
const linearTypes = {
  Resistor: { kind: "R", value: 1000, unit: "Ω" },
  Capacitor: { kind: "C", value: 1e-6, unit: "F" },
  Inductor: { kind: "L", value: 0.001, unit: "H" },
  "DC Source": { kind: "V", value: 5, unit: "V" },
  "AC Source": { kind: "V", value: 1, unit: "V" },
};
for (const [type, t] of Object.entries(linearTypes)) {
  if (!H.terminals[type]) H.terminals[type] = { A: "PASSIVE", B: "PASSIVE" };
  if (!catalog.some((m) => m[0] === type))
    catalog.push([type, "Passive", 0, 0]);
}
const unavailable = [
  "Potentiometer",
  "Transformer",
  "Diode",
  "LED",
  "Zener diode",
  "NPN BJT",
  "PNP BJT",
  "MOSFET",
  "Photodiode",
  "555 timer",
  "Op-amp",
  "Logic gate",
  "Flip-flop",
  "Counter",
  "Regulator",
  "Comparator",
  "ADC",
  "DAC",
  "Motor driver",
  "Shift register",
  "Converter",
  "Switch",
  "Fuse",
  "Relay",
];
sim.electronics = sim.electronics || {
  mode: "dc",
  frequency: 1000,
  dt: 1e-5,
  duration: 0.005,
  probe: "",
  auto: false,
};
function extractElectrical() {
  const project = bench(),
    model = net(),
    terminals = [...model.valid].filter(
      (a) =>
        a.startsWith("board:") ||
        project.parts.some((p) => a.startsWith(p.id + ":"))
    ),
    groups = [];
  for (const t of terminals) {
    const group = groups.find((g) => model.same(g[0], t));
    if (group) group.push(t);
    else groups.push([t]);
  }
  const ids = new Map();
  groups.forEach((g, i) =>
    g.forEach((t) => ids.set(t, g.includes("board:GND") ? "0" : "n" + i))
  );
  const parts = [];
  for (const p of project.parts) {
    const spec = linearTypes[p.type];
    if (!spec)
      throw Error(
        p.type +
          ": no validated electrical model. Existing hardware simulation is separate; no numeric semiconductor result will be invented."
      );
    const names = Object.keys(H.terminals[p.type]),
      value =
        p.type === "Resistor" ? p.ohms ?? spec.value : p.eValue ?? spec.value;
    parts.push({
      id: p.id,
      kind: spec.kind,
      a: ids.get(p.id + ":" + names[0]),
      b: ids.get(p.id + ":" + names[1]),
      value,
      wave: p.wave || "dc",
      frequency: p.frequency || sim.electronics.frequency,
      maxPower: p.maxPower,
    });
  }
  for (const [rail, value] of [
    ["3V3", 3.3],
    ["5V", 5],
  ])
    if (
      project.wires.some(
        (w) => w.a === "board:" + rail || w.b === "board:" + rail
      )
    )
      parts.push({
        id: "board supply " + rail,
        kind: "V",
        a: ids.get("board:" + rail),
        b: "0",
        value,
      });
  return { parts, groups, ids };
}
function runElectrical() {
  try {
    const circuit = extractElectrical();
    electricalResult = ES.run(circuit, sim.electronics);
    electricalResult.groups = circuit.groups;
    electricalError = "";
    const last = electricalResult.trace.at(-1);
    if (
      !last.voltages[sim.electronics.probe] &&
      !(sim.electronics.probe in last.voltages)
    )
      sim.electronics.probe =
        circuit.parts.find((p) => p.kind === "C")?.a ||
        circuit.parts.filter((p) => p.kind === "R").at(-1)?.a ||
        Object.keys(last.voltages).find((x) => x !== "0") ||
        "0";
    sim.values["Circuit probe voltage"] =
      electricalResult.mode === "ac"
        ? last.phasors[sim.electronics.probe]?.magnitude || 0
        : last.voltages[sim.electronics.probe] || 0;
    electricalKey = JSON.stringify({
      parts: circuit.parts,
      settings: { ...sim.electronics, probe: null, auto: null },
    });
    updateSimulation();
    persistSim();
  } catch (e) {
    electricalResult = null;
    electricalError = e.message;
  }
  renderInstruments();
}
function loadElectricalSample(type) {
  localStorage.setItem(
    "paranode-before-electronics",
    JSON.stringify(collect())
  );
  commit(() => {
    const rc = type === "RC";
    sim.modules = rc
      ? ["DC Source", "Resistor", "Capacitor"]
      : ["DC Source", "Resistor"];
    sim.workbench.parts = [
      { id: "source", type: "DC Source", eValue: rc ? 5 : 10, x: 320, y: 30 },
      { id: "r1", type: "Resistor", ohms: 1000, x: 550, y: 30 },
      {
        id: rc ? "c1" : "r2",
        type: rc ? "Capacitor" : "Resistor",
        ohms: 1000,
        eValue: 1e-6,
        x: 780,
        y: 30,
      },
    ];
    sim.workbench.breadboards = [];
    sim.workbench.wires = [
      { id: "e1", a: "source:B", b: "board:GND" },
      { id: "e2", a: "source:A", b: "r1:A" },
      { id: "e3", a: "r1:B", b: (rc ? "c1" : "r2") + ":A" },
      { id: "e4", a: (rc ? "c1" : "r2") + ":B", b: "board:GND" },
    ].map((w) => ({ ...w, color: "#b5ff00", route: "curve" }));
    sim.wires = [];
    sim.electronics.mode = rc ? "transient" : "dc";
    sim.electronics.probe = "";
    if ($("#benchCanvas")) drawBench();
  });
  runElectrical();
}
function renderInstruments() {
  const host = document.querySelector(
    '[id="circuitView-Electronics"] .view-content'
  );
  if (!host) return;
  host.replaceChildren();
  const title = document.createElement("h2");
  title.textContent = "ParanodE Electronics Engine";
  host.append(title);
  const warning = document.createElement("p");
  warning.textContent =
    "Validated domain: ideal linear R/C/L and voltage sources. Semiconductor / IC models are unsupported. Results are numerical simulation, not physical measurements.";
  host.append(warning);
  const controls = document.createElement("div");
  controls.className = "toolbar";
  controls.append(
    makeButton("Load resistor divider", () => loadElectricalSample("divider")),
    makeButton("Load RC experiment", () => loadElectricalSample("RC")),
    makeButton("Restore prior project", () => {
      const v = localStorage.getItem("paranode-before-electronics");
      if (v) loadProject(JSON.parse(v));
      electricalResult = null;
      renderInstruments();
    })
  );
  host.append(controls);
  const settings = document.createElement("div");
  settings.className = "grid";
  const analysis = document.createElement("select");
  analysis.setAttribute("aria-label", "Electrical analysis");
  for (const t of ["dc", "transient", "ac"]) {
    const o = document.createElement("option");
    o.textContent = t.toUpperCase();
    o.value = t;
    analysis.append(o);
  }
  analysis.value = sim.electronics.mode;
  analysis.onchange = () => {
    sim.electronics.mode = analysis.value;
    persistSim();
  };
  field(settings, "Analysis", analysis);
  for (const [key, label] of [
    ["frequency", "Frequency Hz"],
    ["dt", "Timestep seconds"],
    ["duration", "Duration seconds"],
  ]) {
    const input = document.createElement("input");
    input.type = "number";
    input.step = "any";
    input.value = sim.electronics[key];
    input.setAttribute("aria-label", label);
    input.onchange = () => {
      sim.electronics[key] = Number(input.value);
      persistSim();
    };
    field(settings, label, input);
  }
  host.append(settings, makeButton("Run analysis", runElectrical));
  const error = document.createElement("p");
  error.setAttribute("role", "alert");
  error.style.color = "#ffad70";
  error.textContent = electricalError;
  host.append(error);
  if (electricalResult) {
    const result = electricalResult,
      last = result.trace.at(-1),
      probe = document.createElement("select");
    probe.setAttribute("aria-label", "Voltage probe");
    for (const name of Object.keys(last.voltages)) {
      const o = document.createElement("option");
      o.value = name;
      o.textContent =
        name +
        " · " +
        (
          result.groups.find((g) =>
            g.some((t) => extractElectrical().ids.get(t) === name)
          ) || []
        ).join(", ");
      probe.append(o);
    }
    probe.value = sim.electronics.probe;
    probe.onchange = () => {
      sim.electronics.probe = probe.value;
      sim.values["Circuit probe voltage"] =
        result.mode === "ac"
          ? last.phasors[probe.value]?.magnitude || 0
          : last.voltages[probe.value];
      paint();
      renderInstruments();
    };
    host.append(probe);
    const meter = document.createElement("div");
    meter.className = "grid";
    const v =
      result.mode === "ac"
        ? last.phasors[sim.electronics.probe]?.magnitude || 0
        : last.voltages[sim.electronics.probe] || 0;
    meter.innerHTML =
      '<div class="card"><small>VOLTAGE ' +
      (result.mode === "ac" ? "PEAK MAGNITUDE" : "DC / FINAL SAMPLE") +
      '</small><div class="metric">' +
      v.toPrecision(6) +
      " V</div></div>";
    for (const p of extractElectrical().parts) {
      const c = document.createElement("div");
      c.className = "card";
      c.textContent =
        p.id +
        " · " +
        (last.currents[p.id] || 0).toPrecision(5) +
        " A · " +
        (last.powers[p.id] || 0).toPrecision(5) +
        " W";
      if (result.mode === "ac")
        c.textContent = p.id + " · AC current/power readout unsupported";
      meter.append(c);
    }
    host.append(meter);
    const note = document.createElement("p");
    note.textContent =
      result.method +
      " · " +
      result.trace.length +
      " sample(s). " +
      result.limitations;
    host.append(note);
    if (result.mode === "transient") {
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", "0 0 800 220");
      svg.style.cssText =
        "width:100%;max-height:240px;background:#080808;border:1px solid #40572c";
      const samples = result.trace.filter(
          (_, i) => i % Math.max(1, Math.floor(result.trace.length / 700)) === 0
        ),
        values = samples.map((s) => s.voltages[sim.electronics.probe] || 0),
        min = Math.min(0, ...values),
        max = Math.max(...values, min + 1e-12),
        path = document.createElementNS(svg.namespaceURI, "path");
      path.setAttribute(
        "d",
        values
          .map(
            (v, i) =>
              (i ? "L" : "M") +
              (10 + (i / (values.length - 1)) * 780) +
              " " +
              (205 - ((v - min) / (max - min)) * 190)
          )
          .join("")
      );
      path.setAttribute("stroke", "#b5ff00");
      path.setAttribute("fill", "none");
      svg.append(path);
      host.append(svg);
      const caption = document.createElement("p");
      caption.textContent =
        "Oscilloscope: 0–" +
        sim.electronics.duration +
        " s · " +
        min.toPrecision(4) +
        " to " +
        max.toPrecision(4) +
        " V · " +
        sim.electronics.probe;
      host.append(caption);
    }
    for (const w of result.warnings) {
      const p = document.createElement("p");
      p.textContent = w;
      p.style.color = "#ffad70";
      host.append(p);
    }
  }
  const library = document.createElement("details");
  library.innerHTML =
    "<summary>Component library · supported and unsupported models</summary>";
  for (const [name, spec] of Object.entries(linearTypes)) {
    const row = document.createElement("div");
    row.className = "row";
    row.textContent = name + " · " + spec.kind + " · ideal linear model";
    row.append(
      makeButton("Add", () =>
        commit(() => {
          if (!sim.modules.includes(name)) sim.modules.push(name);
          const p = {
            id: "electrical" + sim.workbench.next++,
            type: name,
            eValue: spec.value,
            x: 340 + (sim.workbench.parts.length % 3) * 220,
            y: 40 + Math.floor(sim.workbench.parts.length / 3) * 250,
          };
          if (name === "Resistor") p.ohms = spec.value;
          sim.workbench.parts.push(p);
          if ($("#benchCanvas")) drawBench();
        })
      )
    );
    library.append(row);
  }
  for (const name of unavailable) {
    const p = document.createElement("p");
    p.textContent = name + " — UNSUPPORTED numerical model";
    library.append(p);
  }
  const references = document.createElement("p");
  references.innerHTML =
    'Method reference: <a href="https://ngspice.sourceforge.io/docs/ngspice-manual.pdf" target="_blank" rel="noopener">ngspice manual</a>. This implementation is a separate linear MNA solver, not ngspice and not a manufacturer SPICE model.';
  library.append(references);
  host.append(library);
}
const oldElectricalRefresh = refreshCircuitViews;
refreshCircuitViews = function () {
  oldElectricalRefresh();
  renderInstruments();
};
const oldElectricalProps = partProperties;
partProperties = function () {
  oldElectricalProps();
  const p = sim.workbench.parts.find((p) => p.id === selectedPart),
    spec = p && linearTypes[p.type];
  if (!spec) return;
  const input = document.createElement("input");
  input.type = "number";
  input.step = "any";
  input.value =
    p.type === "Resistor" ? p.ohms ?? spec.value : p.eValue ?? spec.value;
  input.oninput = () => {
    const v = Number(input.value);
    if (p.type === "Resistor") p.ohms = v;
    else p.eValue = v;
    persistSim();
    electricalResult = null;
    electricalError = "Parameters changed; run analysis again";
    renderInstruments();
  };
  field($("#partProperties"), "Electrical value (" + spec.unit + ")", input);
  if (spec.kind === "V") {
    const wave = document.createElement("select");
    for (const t of ["dc", "sine", "square", "triangle"]) {
      const o = document.createElement("option");
      o.textContent = t;
      wave.append(o);
    }
    wave.value = p.wave || "dc";
    wave.onchange = () => {
      p.wave = wave.value;
      persistSim();
    };
    field($("#partProperties"), "Signal generator waveform", wave);
  }
};
function attachElectronics() {
  if (!$("#circuitViewTools") || $("#openElectronics")) return;
  const b = makeButton("Electronics & instruments", () => {
    viewWindow("Electronics");
    renderInstruments();
  });
  b.id = "openElectronics";
  $("#circuitViewTools").append(b);
}
const oldElectricalWorkbench = renderWorkbench;
renderWorkbench = function () {
  oldElectricalWorkbench();
  attachElectronics();
};
attachElectronics();
const electricalPaint = paint;
paint = function () {
  electricalPaint();
  document.querySelectorAll(".signal-widget").forEach((e) => {
    if (e.dataset.binding === "Circuit probe voltage")
      e.textContent =
        (sim.values["Circuit probe voltage"] || 0).toPrecision(5) + " V";
  });
};
const electricalStudio = studioFixes;
studioFixes = function (i) {
  electricalStudio(i);
  if (
    i === 0 &&
    $("#displaySignal") &&
    ![...$("#displaySignal").options].some(
      (o) => o.value === "Circuit probe voltage"
    )
  ) {
    const o = document.createElement("option");
    o.textContent = "Circuit probe voltage";
    $("#displaySignal").append(o);
  }
};
studioFixes(0);
const electricalImport = loadProject;
loadProject = function (v) {
  const copy = E.clone(v);
  copy.data.sim.electronics = copy.data.sim.electronics || {
    mode: "dc",
    frequency: 1000,
    dt: 1e-5,
    duration: 0.005,
    probe: "",
    auto: false,
  };
  electricalResult = null;
  electricalError =
    "Project restored; run analysis to obtain numerical results";
  electricalImport(copy);
};
const liveInstrumentRenderer = renderInstruments;
renderInstruments = function () {
  liveInstrumentRenderer();
  const host = document.querySelector(
    '[id="circuitView-Electronics"] .view-content'
  );
  if (!host) return;
  const label = document.createElement("label"),
    check = document.createElement("input");
  check.type = "checkbox";
  check.style.width = "auto";
  check.checked = sim.electronics.auto;
  check.onchange = () => {
    sim.electronics.auto = check.checked;
    if (check.checked) runElectrical();
    persistSim();
  };
  label.append(
    check,
    document.createTextNode(" Recompute automatically after circuit changes")
  );
  host.prepend(label);
};
document.addEventListener("projectchange", () => {
  if (!sim.electronics?.auto) return;
  let key;
  try {
    key = JSON.stringify({
      parts: extractElectrical().parts,
      settings: { ...sim.electronics, probe: null, auto: null },
    });
  } catch (e) {
    key = e.message;
  }
  if (key === electricalKey) return;
  clearTimeout(electricalTimer);
  electricalTimer = setTimeout(runElectrical, 150);
});
const liveElectricalPaint = paint;
paint = function () {
  liveElectricalPaint();
  document.querySelectorAll(".signal-widget").forEach((e) => {
    if (e.dataset.binding === "Circuit probe voltage" && !electricalResult)
      e.textContent = "Not solved";
  });
};
const educationProps = partProperties;
partProperties = function () {
  educationProps();
  const p = sim.workbench.parts.find((p) => p.id === selectedPart);
  if (!p || !linearTypes[p.type]) return;
  const help = document.createElement("p");
  help.textContent =
    p.type === "Resistor"
      ? "A/B: bidirectional. V = I·R; P = V·I. Resistance changes current and voltage division. Ideal model; no temperature coefficient."
      : p.type === "Capacitor"
      ? "A/B: non-polar ideal capacitor. I = C·dV/dt; E = ½CV². Backward Euler transient starts with zero stored energy."
      : p.type === "Inductor"
      ? "A/B: ideal inductor. V = L·dI/dt; E = ½LI². No saturation or winding resistance."
      : "A is positive; B is negative. Ideal voltage source. Connect circuit reference to board:GND. Sine/square/triangle apply to transient analysis; AC uses peak phasors.";
  $("#partProperties").append(help);
  const rating = document.createElement("input");
  rating.type = "number";
  rating.step = "any";
  rating.min = 0;
  rating.value = p.maxPower || "";
  rating.placeholder = "Unspecified";
  rating.onchange = () => {
    p.maxPower = rating.value ? Number(rating.value) : undefined;
    persistSim();
  };
  field(
    $("#partProperties"),
    "User-specified power rating W (no thermal model)",
    rating
  );
};
// Numeric instrument settings commit on input, not only on focus loss.
document.addEventListener("input", (e) => {
  const label = e.target.getAttribute("aria-label"),
    map = {
      "Frequency Hz": "frequency",
      "Timestep seconds": "dt",
      "Duration seconds": "duration",
    };
  if (map[label]) {
    sim.electronics[map[label]] = Number(e.target.value);
    persistSim();
  }
});
document.addEventListener("projectchange", () => {
  if (!electricalResult || sim.electronics.auto) return;
  let key;
  try {
    key = JSON.stringify({
      parts: extractElectrical().parts,
      settings: { ...sim.electronics, probe: null, auto: null },
    });
  } catch (e) {
    key = e.message;
  }
  if (key !== electricalKey) {
    electricalResult = null;
    electricalError =
      "Circuit changed. Run analysis again; previous readings are invalid.";
    delete sim.values["Circuit probe voltage"];
    renderInstruments();
    queueMicrotask(updateSimulation);
  }
});
const linearSymbol = hardware;
hardware = function (name) {
  if (!["Capacitor", "Inductor", "DC Source", "AC Source"].includes(name))
    return linearSymbol(name);
  const shape =
    name === "Capacitor"
      ? '<path d="M15 57H88M112 57H185M88 28V87M112 28V87"/>'
      : name === "Inductor"
      ? '<path d="M15 65H40C40 15 70 15 70 65C70 15 100 15 100 65C100 15 130 15 130 65C130 15 160 15 160 65H185"/>'
      : name === "DC Source"
      ? '<circle cx="100" cy="57" r="35"/><path d="M15 57H65M135 57H185M80 57H94M87 50V64M108 57H122"/>'
      : '<circle cx="100" cy="57" r="35"/><path d="M15 57H65M135 57H185M77 57Q88 29 100 57T123 57"/>';
  return (
    '<svg class="hardware" viewBox="0 0 200 115" role="img" aria-label="' +
    name +
    ' ideal schematic symbol"><g stroke="#b5ff00" stroke-width="3" fill="none">' +
    shape +
    "</g></svg>"
  );
};
