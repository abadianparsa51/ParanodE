/* Completes existing prototype interactions without replacing the workspace shell. */
const E = ParanodeEngine;
let nodeStates = {},
  engineTimer = null,
  selectedNode = null,
  selectedAnchor = null,
  restoring = false;
sim.graph = sim.graph || {
  nodes: [
    { id: 1, type: "WHERE", x: 25, y: 60 },
    { id: 2, type: "THEN", x: 220, y: 165 },
    { id: 3, type: "RELEASE", x: 415, y: 60 },
  ],
  edges: [
    [1, 2],
    [1, 3],
  ],
};
sim.graph.nodes.forEach((n) => {
  n.props = n.props || defaults(n.type);
});
sim.breadboard = sim.breadboard || {
  enabled: false,
  jumpers: [],
  supplies: { "rail+:0": 5, "rail-:0": 0 },
};
sim.actuators = sim.actuators || {};
sim.layout = sim.layout || {};
sim.geo = sim.geo || { lat: 35.7269, lon: 51.3407, radius: 200 };
function defaults(type) {
  return type === "WHERE"
    ? { signal: "distance", operator: "<", threshold: sim.threshold }
    : type === "EVENT"
    ? { signal: "distance" }
    : type === "TIMER"
    ? { seconds: sim.delay }
    : { target: "servo", value: type === "THEN" ? sim.angle : sim.release };
}
// Migrate legacy RELEASE edges to a false branch of their condition.
if (!sim.graph.version) {
  sim.graph.edges = sim.graph.edges.map(([a, b]) => {
    const from = sim.graph.nodes.find((n) => n.id === a),
      to = sim.graph.nodes.find((n) => n.id === b);
    if (from?.type === "THEN" && to?.type === "RELEASE") {
      const root = sim.graph.edges.find((e) => e[1] === a);
      return [root?.[0] || a, b];
    }
    return [a, b];
  });
  sim.graph.version = 2;
}
function collect() {
  const screen = $("#stage0 .screen");
  if (screen) {
    data.display = [...screen.querySelectorAll(".widget")].map((e) => ({
      text: e.textContent,
      style: e.getAttribute("style"),
      binding: e.dataset.binding || null,
    }));
    data.resolution = {
      width: screen.style.width,
      height: screen.style.height,
    };
  }
  document.querySelectorAll('.window[id^="w"]').forEach((w) => {
    const i = +w.id.slice(1);
    sim.layout[i] = {
      style: w.getAttribute("style"),
      max: w.classList.contains("max"),
      hidden: w.classList.contains("hidden"),
      panels: [...w.querySelectorAll(".panel")].map((p) => ({
        id: p.id,
        style: p.getAttribute("style"),
        dock: p.dataset.dock || "",
        hidden: p.classList.contains("hidden"),
      })),
    };
  });
  data.sim = sim;
  data.project = $("#projectLabel").textContent;
  data.board = sim.board;
  data.widgets = data.display?.map((v) => v.text) || data.widgets;
  return E.clone({ version: 3, project: data.project, data });
}
persistSim = function () {
  if (restoring) return;
  data.sim = sim;
  data.board = sim.board;
  localStorage.setItem(
    "paranode-complete",
    JSON.stringify({
      version: 3,
      project: $("#projectLabel").textContent,
      data,
    })
  );
};
capture = function () {
  collect();
  persistSim();
  localStorage.removeItem("paranode-display-v2");
  toast("Complete project saved");
  $("#status").textContent = "All studios saved";
};
function loadProject(v) {
  if (
    !v ||
    typeof v.project !== "string" ||
    !v.data ||
    !v.data.sim ||
    !Array.isArray(v.data.sim.modules) ||
    !profiles[v.data.sim.board] ||
    !Array.isArray(v.data.sim.graph?.nodes) ||
    !Array.isArray(v.data.sim.graph?.edges) ||
    !Array.isArray(v.data.display) ||
    v.data.display.some((x) => typeof x.text !== "string")
  )
    throw Error("Invalid project structure");
  restoring = true;
  clearTimeout(engineTimer);
  Object.keys(data).forEach((k) => delete data[k]);
  Object.assign(data, E.clone(v.data));
  sim = data.sim;
  $("#projectLabel").textContent = v.project;
  nodeStates = {};
  restoring = false;
  document.querySelectorAll('.window[id^="w"]').forEach((w) => {
    const i = +w.id.slice(1);
    if ([2, 3, 4, 5].includes(i)) renderHardwareStudio(i);
    else if (i === 0) restoreDisplay();
    applyWindowLayout(w, i);
  });
  persistSim();
  updateSimulation();
  syncContext();
}
function restoreDisplay() {
  const screen = $("#stage0 .screen");
  if (!screen || !data.display) return;
  screen.replaceChildren();
  for (const v of data.display) {
    const e = document.createElement("div");
    e.className = "widget" + (v.binding ? " signal-widget" : "");
    e.textContent = v.text;
    e.setAttribute("style", v.style || "");
    if (v.binding) e.dataset.binding = v.binding;
    screen.append(e);
    drag(e);
    e.onclick = () => selectWidget(e);
  }
  if (data.resolution) Object.assign(screen.style, data.resolution);
}
let selectedWidget;
function selectWidget(e) {
  selectedWidget = e;
  document
    .querySelectorAll(".widget")
    .forEach((w) => w.classList.toggle("selected", w === e));
  if ($("#text")) $("#text").value = e.textContent;
}
$("#exportProject").onclick = () => {
  capture();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(collect(), null, 2)], { type: "application/json" })
  );
  a.download = "paranode-project.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 0);
};
$("#projectFile").onchange = async (e) => {
  try {
    const v = JSON.parse(await e.target.files[0].text());
    loadProject(v);
    toast("Project restored across all studios");
  } catch (err) {
    toast("Import rejected: " + err.message);
  }
  e.target.value = "";
};
const undoStack = [],
  redoStack = [];
let beforeEdit;
function checkpoint() {
  return JSON.stringify(collect());
}
function record(before) {
  if (restoring || !before) return;
  const after = checkpoint();
  if (before !== after) {
    undoStack.push(before);
    if (undoStack.length > 40) undoStack.shift();
    redoStack.length = 0;
  }
}
commit = function (fn) {
  const before = checkpoint();
  fn();
  record(before);
  updateSimulation();
  persistSim();
};
document.addEventListener(
  "pointerdown",
  (e) => {
    if (e.target.closest(".window,header")) beforeEdit = checkpoint();
  },
  true
);
document.addEventListener(
  "pointerup",
  () => {
    if (beforeEdit) {
      const b = beforeEdit;
      beforeEdit = null;
      queueMicrotask(() => record(b));
    }
  },
  true
);
document.addEventListener("focusin", (e) => {
  if (e.target.matches("input,select"))
    e.target.dataset.beforeEdit = checkpoint();
});
document.addEventListener("change", (e) => {
  if (e.target.dataset.beforeEdit) {
    record(e.target.dataset.beforeEdit);
    delete e.target.dataset.beforeEdit;
  }
  collect();
  persistSim();
});
function timeTravel(from, to) {
  if (!from.length) return toast("No edits to restore");
  to.push(checkpoint());
  const v = JSON.parse(from.pop());
  loadProject(v);
  toast("Edit restored");
}
$("#undoSim").onclick = () => timeTravel(undoStack, redoStack);
$("#redoSim").onclick = () => timeTravel(redoStack, undoStack);
document.addEventListener("keydown", (e) => {
  if (
    (e.ctrlKey || e.metaKey) &&
    e.key.toLowerCase() === "z" &&
    !e.target.matches("input,textarea")
  ) {
    e.preventDefault();
    timeTravel(
      e.shiftKey ? redoStack : undoStack,
      e.shiftKey ? undoStack : redoStack
    );
  }
});
const electricalBase = validate;
validate = function () {
  const v = electricalBase();
  v.errors.push(...E.netModel(sim.breadboard).errors);
  return v;
};
function compatible(name) {
  const m = catalog.find((m) => m[0] === name),
    p = profiles[sim.board];
  return (
    !!m &&
    (m[1] !== "ADC" || p.adc.length > 0) &&
    (m[1] !== "PWM" || p.pins.some((n) => !p.input.includes(n)))
  );
}
pipelineReady = function () {
  const needed = sim.source === "GPS geofence" ? "NEO-6M" : "HC-SR04";
  return (
    sim.modules.includes(needed) &&
    sim.modules.includes("SG90") &&
    [needed, "SG90"].every((n) => sim.wires.some((w) => w.module === n)) &&
    !validate().errors.length &&
    !E.graphErrors(sim.graph).length
  );
};
updateSimulation = function () {
  clearTimeout(engineTimer);
  if (restoring) return;
  sim.gps.inside = E.distance(sim.gps, sim.geo) <= sim.geo.radius;
  const signals = {
    distance: sim.distance,
    gpsInside: sim.gps.inside,
    gpsLatitude: sim.gps.lat,
    gpsLongitude: sim.gps.lon,
    ...sim.values,
  };
  if (sim.running && sim.enabled && pipelineReady()) {
    const result = E.runGraph(sim.graph, signals, nodeStates, Date.now());
    nodeStates = result.states;
    for (const [k, v] of Object.entries(result.outputs)) {
      sim.actuators[k] = v;
      if (k === "servo") sim.servo = v;
    }
    sim.events.unshift(...result.events.map((x) => "[NODE] " + x));
    const due = Object.values(result.timers).filter((x) => x != null);
    if (due.length)
      engineTimer = setTimeout(
        updateSimulation,
        Math.max(5, Math.min(...due) - Date.now())
      );
  } else if (!pipelineReady() || !sim.enabled) {
    sim.servo = sim.release;
    nodeStates = {};
  }
  sim.events = sim.events.slice(0, 30);
  paint();
  persistSim();
  document.dispatchEvent(new CustomEvent("projectchange"));
};
const existingPaint = paint;
paint = function () {
  existingPaint();
  document.querySelectorAll("[data-node-id]").forEach((e) => {
    const st = nodeStates[e.dataset.nodeId];
    e.classList.toggle("node-active", !!st?.active);
    const status = e.querySelector(".node-status");
    if (status)
      status.textContent = !pipelineReady()
        ? "BLOCKED"
        : st?.waiting
        ? "WAITING"
        : st?.active
        ? "ACTIVE"
        : "IDLE";
  });
  if ($("#graphErrors")) showGraphErrors();
  if ($("#executionPreview"))
    $("#executionPreview").textContent = `${
      !pipelineReady()
        ? "BLOCKED"
        : !sim.enabled
        ? "DISABLED"
        : sim.running
        ? "RUNNING"
        : "PAUSED"
    } · ${sim.source} → SG90 ${sim.servo}°`;
  paintAnchors();
};
const priorHardwareRenderer = renderHardwareStudio;
renderHardwareStudio = function (i) {
  if (i === 3) {
    renderScenario();
    improveStudioUX(3);
    enhanceLive(3);
    return;
  }
  priorHardwareRenderer(i);
  if (i === 2) installWiring();
  if (i === 4) installCompatibility();
};
function renderScenario() {
  const l = $("#left3"),
    s = $("#stage3"),
    r = $("#right3");
  l.innerHTML =
    "<h3>Behavior blocks</h3>" +
    ["WHERE", "THEN", "RELEASE", "TIMER", "EVENT"]
      .map(
        (t) => `<button draggable="true" data-new-type="${t}">+ ${t}</button>`
      )
      .join("") +
    '<h3 style="margin-top:20px">Linked project</h3><div id="scenarioHardware"></div><button id="validateGraphNow">Validate graph</button><div id="graphErrors"></div>';
  s.innerHTML =
    '<div class="sectiontitle">Visual scenario / shared project</div><svg id="scenarioLinks" class="wire-overlay"></svg><div id="scenarioNodes"></div><div id="executionPreview" class="canvas-feedback"></div>';
  r.innerHTML =
    '<h3>Block properties</h3><div id="specificProperties">Select a block</div><details open><summary>Sensor controls</summary>' +
    simulationControls() +
    "</details>";
  l.querySelectorAll("[data-new-type]").forEach((b) => {
    b.onclick = () =>
      addNode(
        b.dataset.newType,
        40 + (sim.graph.nodes.length % 3) * 190,
        60 + Math.floor(sim.graph.nodes.length / 3) * 160
      );
    b.ondragstart = (e) =>
      e.dataTransfer.setData("application/paranode-node", b.dataset.newType);
  });
  s.ondragover = (e) => e.preventDefault();
  s.ondrop = (e) => {
    e.preventDefault();
    const type = e.dataTransfer.getData("application/paranode-node");
    if (["WHERE", "THEN", "RELEASE", "TIMER", "EVENT"].includes(type)) {
      const box = s.getBoundingClientRect();
      addNode(
        type,
        e.clientX - box.left + s.scrollLeft,
        e.clientY - box.top + s.scrollTop
      );
    }
  };
  $("#validateGraphNow").onclick = showGraphErrors;
  bindControls();
  drawNodes();
  if (selectedNode) nodeProperties(selectedNode);
}
function addNode(type, x, y) {
  commit(() => {
    const n = { id: Date.now(), type, x, y, props: defaults(type) };
    sim.graph.nodes.push(n);
    selectedNode = n.id;
    drawNodes();
    nodeProperties(n.id);
  });
}
function drawNodes() {
  const host = $("#scenarioNodes");
  if (!host) return;
  host.replaceChildren();
  for (const n of sim.graph.nodes) {
    n.props = n.props || defaults(n.type);
    const e = document.createElement("div");
    e.className = "node scenario-block";
    e.dataset.nodeId = n.id;
    e.style.left = n.x + "px";
    e.style.top = n.y + "px";
    const title = document.createElement("strong");
    title.textContent = n.type;
    e.append(title);
    const desc = document.createElement("p");
    desc.textContent =
      n.type === "WHERE"
        ? `${n.props.signal} ${n.props.operator} ${n.props.threshold}`
        : n.type === "TIMER"
        ? `Wait ${n.props.seconds}s`
        : n.type === "EVENT"
        ? `On ${n.props.signal} change`
        : `${n.props.target} → ${n.props.value}`;
    e.append(desc);
    e.insertAdjacentHTML(
      "beforeend",
      '<div class="node-status">IDLE</div><div class="node-ports"><button class="in-port" aria-label="Connect input">○</button><button class="out-port" aria-label="Connect output">●</button></div>'
    );
    host.append(e);
    drag(e, title);
    e.onclick = () => {
      selectedNode = n.id;
      nodeProperties(n.id);
    };
    e.querySelector(".out-port").onclick = (ev) => {
      ev.stopPropagation();
      selectedAnchor = n.id;
      toast("Select a node input");
    };
    e.querySelector(".in-port").onclick = (ev) => {
      ev.stopPropagation();
      if (selectedAnchor != null && selectedAnchor !== n.id) {
        const pair = [selectedAnchor, n.id];
        commit(() => {
          if (
            !sim.graph.edges.some((e) => e[0] === pair[0] && e[1] === pair[1])
          )
            sim.graph.edges.push(pair);
          selectedAnchor = null;
          drawNodeLinks();
        });
      }
    };
    e.onpointermove = () => {
      n.x = e.offsetLeft;
      n.y = e.offsetTop;
      drawNodeLinks();
    };
    e.onpointerup = () => {
      n.x = e.offsetLeft;
      n.y = e.offsetTop;
      persistSim();
    };
  }
  drawNodeLinks();
  paint();
}
function drawNodeLinks() {
  const svg = $("#scenarioLinks");
  if (!svg) return;
  svg.replaceChildren();
  sim.graph.edges.forEach(([a, b], j) => {
    const x = sim.graph.nodes.find((n) => n.id === a),
      y = sim.graph.nodes.find((n) => n.id === b);
    if (!x || !y) return;
    const p = document.createElementNS(svg.namespaceURI, "path");
    p.setAttribute(
      "d",
      `M${x.x + 148} ${x.y + 110} C${x.x + 220} ${x.y + 110},${y.x - 60} ${
        y.y + 110
      },${y.x + 18} ${y.y + 110}`
    );
    p.setAttribute("stroke", "#b5ff00");
    p.style.pointerEvents = "stroke";
    p.style.cursor = "pointer";
    p.onclick = () =>
      commit(() => {
        sim.graph.edges.splice(j, 1);
        drawNodeLinks();
      });
    p.append(document.createElementNS(svg.namespaceURI, "title"));
    p.firstChild.textContent = "Click to remove connection";
    svg.append(p);
  });
}
function nodeProperties(id) {
  const n = sim.graph.nodes.find((n) => n.id === id),
    box = $("#specificProperties");
  if (!n || !box) return;
  box.replaceChildren();
  const badge = document.createElement("span");
  badge.className = "badge";
  badge.textContent = n.type + " #" + id;
  box.append(badge);
  function field(label, key, type, options) {
    const lab = document.createElement("label");
    lab.textContent = label;
    const input = document.createElement(options ? "select" : "input");
    input.id = "prop-" + key;
    lab.htmlFor = input.id;
    if (options)
      options.forEach((v) => {
        const o = document.createElement("option");
        o.textContent = v;
        o.value = v;
        input.append(o);
      });
    else input.type = type;
    input.value = n.props[key];
    input.onchange = () =>
      commit(() => {
        const value = type === "number" ? Number(input.value) : input.value;
        if (type === "number" && !Number.isFinite(value)) return;
        n.props[key] = value;
        nodeStates = {};
        drawNodes();
      });
    box.append(lab, input);
  }
  if (["WHERE", "EVENT"].includes(n.type))
    field("Project signal", "signal", "text", [
      "distance",
      "gpsInside",
      "gpsLatitude",
      "gpsLongitude",
      ...Object.keys(sim.values),
    ]);
  if (n.type === "WHERE") {
    field("Comparison", "operator", "text", ["<", ">", "=", "true"]);
    field("Threshold", "threshold", "number");
  }
  if (n.type === "TIMER") field("Delay (seconds)", "seconds", "number");
  if (["THEN", "RELEASE"].includes(n.type)) {
    field("Actuator / display signal", "target", "text", [
      "servo",
      "relay",
      "led",
      "display",
    ]);
    field("Output value", "value", "number");
  }
  const remove = document.createElement("button");
  remove.textContent = "Delete block";
  remove.onclick = () =>
    commit(() => {
      sim.graph.nodes = sim.graph.nodes.filter((x) => x.id !== id);
      sim.graph.edges = sim.graph.edges.filter((e) => !e.includes(id));
      selectedNode = null;
      drawNodes();
      box.textContent = "Select a block";
    });
  box.append(remove);
}
function showGraphErrors() {
  const host = $("#graphErrors");
  if (!host) return;
  host.replaceChildren();
  const errors = E.graphErrors(sim.graph);
  for (const n of sim.graph.nodes)
    if (
      !sim.graph.edges.some((e) => e.includes(n.id)) &&
      sim.graph.nodes.length > 1
    )
      errors.push(
        `Node ${n.id}: isolated; connect ports or run as an independent root`
      );
  errors.push(...validate().errors);
  if (!pipelineReady())
    errors.push(
      "Circuit not ready: install and connect the selected sensor and SG90"
    );
  if (!errors.length) errors.push("Graph and circuit ready");
  errors.forEach((t) => {
    const b = document.createElement("button");
    b.textContent = t;
    b.className = "validation-error";
    b.onclick = () => {
      const id = Number(t.match(/Node (\d+)/)?.[1]);
      if (id) {
        nodeProperties(id);
        const el = document.querySelector(`[data-node-id="${id}"]`);
        el?.scrollIntoView({ block: "nearest" });
        el?.classList.add("error-focus");
      } else {
        openApp(2);
        $("#wirePin")?.focus();
      }
    };
    host.append(b);
  });
}
let wireStart = null;
function installWiring() {
  if ($("#physicalParts")) return;
  $("#hardwareCanvas").replaceChildren();
  const root = document.createElement("div");
  root.id = "physicalParts";
  root.className = "physical-parts";
  root.innerHTML = '<svg class="physical-wires"></svg>';
  $("#hardwareCanvas").append(root);
  drawPhysical();
  $("#assign").onclick = () =>
    commit(() => {
      sim.wires.push({
        module: $("#wireModule").value,
        pin: +$("#wirePin").value,
        rail: +$("#wireRail").value,
        shift: $("#levelShift").checked,
      });
      drawPhysical();
    });
  $("#clearAllWires").onclick = () =>
    commit(() => {
      sim.wires = [];
      drawPhysical();
    });
  $("#breadboard").onclick = () =>
    commit(() => {
      sim.breadboard.enabled = !sim.breadboard.enabled;
      drawPhysical();
    });
  const zoom = document.createElement("input");
  zoom.type = "range";
  zoom.min = 0.5;
  zoom.max = 1.5;
  zoom.step = 0.1;
  zoom.value = sim.wiringZoom || 1;
  zoom.setAttribute("aria-label", "Wiring zoom");
  zoom.oninput = () => {
    sim.wiringZoom = +zoom.value;
    root.style.zoom = zoom.value;
    paintAnchors();
  };
  $("#left2").append(zoom);
  const continuity = document.createElement("p");
  continuity.id = "continuityResult";
  $("#right2").append(continuity);
}
const oldDrawHardware = drawHardware;
drawHardware = function () {
  if ($("#physicalParts")) drawPhysical();
  else oldDrawHardware();
};
function drawPhysical() {
  const root = $("#physicalParts");
  if (!root) return;
  root.replaceChildren();
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("physical-wires");
  root.append(svg);
  const makePart = (name, index) => {
    const e = document.createElement("div");
    e.className = "physical-part card";
    e.dataset.part = name;
    const pos = sim.positions[name];
    e.style.left =
      (typeof pos === "object"
        ? pos.x
        : index === 0
        ? 20
        : 300 + ((index - 1) % 3) * 210) + "px";
    e.style.top =
      (typeof pos === "object"
        ? pos.y
        : index === 0
        ? 30
        : 30 + Math.floor((index - 1) / 3) * 240) + "px";
    const h = document.createElement("h3");
    h.textContent = name;
    e.append(h);
    e.insertAdjacentHTML("beforeend", hardware(name));
    const pins = document.createElement("div");
    pins.className = "physical-pins";
    if (index === 0) {
      profiles[sim.board].pins.forEach((pin) =>
        pins.append(anchor("board:" + pin, "GPIO " + pin))
      );
      ["3V3", "5V", "GND"].forEach((p) => pins.append(anchor("board:" + p, p)));
    } else {
      pins.append(anchor(name + ":signal", "SIGNAL"));
      pins.append(anchor(name + ":power", "VCC"));
      pins.append(anchor(name + ":gnd", "GND"));
      if (name === "SG90")
        e.insertAdjacentHTML("beforeend", "<b data-servo></b>");
      if (name === "HC-SR04")
        e.insertAdjacentHTML("beforeend", "<b data-distance></b>");
    }
    e.append(pins);
    root.append(e);
    drag(e, h);
    e.addEventListener("pointermove", () => {
      sim.positions[name] = { x: e.offsetLeft, y: e.offsetTop };
      paintAnchors();
    });
    e.addEventListener("pointerup", () => {
      sim.positions[name] = { x: e.offsetLeft, y: e.offsetTop };
      persistSim();
    });
  };
  makePart(sim.board, 0);
  sim.modules.forEach((name, j) => makePart(name, j + 1));
  if (sim.breadboard.enabled) {
    const bread = document.createElement("div");
    bread.className = "physical-breadboard card";
    bread.style.top = 300 + Math.ceil(sim.modules.length / 3) * 240 + "px";
    bread.innerHTML = "<h3>Breadboard · select two holes to add a jumper</h3>";
    for (const rail of ["+", "-"]) {
      const row = document.createElement("div");
      for (let c = 0; c < 20; c++)
        row.append(anchor("bb:rail" + rail + ":" + c, rail + c));
      bread.append(row);
    }
    for (let row = 1; row <= 10; row++) {
      const line = document.createElement("div");
      for (const side of ["a", "b"])
        for (let c = 0; c < 5; c++)
          line.append(anchor(`bb:${side}${row}:${c}`, `${side}${row}.${c}`));
      bread.append(line);
    }
    root.append(bread);
  }
  root.style.minHeight =
    (sim.breadboard.enabled
      ? 900 + Math.ceil(sim.modules.length / 3) * 240
      : 400 + Math.ceil(sim.modules.length / 3) * 240) + "px";
  root.style.zoom = sim.wiringZoom || 1;
  const select = $("#wireModule");
  if (select) {
    select.replaceChildren();
    sim.modules.forEach((n) => {
      const o = document.createElement("option");
      o.textContent = n;
      select.append(o);
    });
  }
  paintAnchors();
}
function anchor(id, label) {
  const b = document.createElement("button");
  b.className = "pin-anchor";
  b.dataset.anchor = id;
  b.title = id;
  b.textContent = label;
  b.onclick = () => {
    if (!wireStart) {
      wireStart = id;
      b.classList.add("active");
      toast("Select destination pin / hole");
      return;
    }
    const a = wireStart;
    wireStart = null;
    commit(() => {
      if (a.startsWith("bb:") && id.startsWith("bb:")) {
        sim.breadboard.jumpers.push([a.slice(3), id.slice(3)]);
        const same = E.netModel(sim.breadboard).same(a.slice(3), id.slice(3));
        if ($("#continuityResult"))
          $("#continuityResult").textContent =
            "Continuity: " + (same ? "connected" : "open");
      } else {
        const board = a.startsWith("board:")
            ? a
            : id.startsWith("board:")
            ? id
            : null,
          part = board === a ? id : a;
        if (board && !part.startsWith("board:")) {
          const module = part.split(":")[0];
          if (catalog.some((m) => m[0] === module) && /^board:\d+$/.test(board))
            sim.wires.push({
              module,
              pin: +board.slice(6),
              rail: catalog.find((m) => m[0] === module)[2],
              shift: $("#levelShift")?.checked || false,
              from: board,
              to: part,
            });
        }
      }
      drawPhysical();
    });
  };
  return b;
}
function paintAnchors() {
  const root = $("#physicalParts"),
    svg = root?.querySelector("svg.physical-wires");
  if (!svg) return;
  svg.replaceChildren();
  const find = (id) =>
    [...root.querySelectorAll("[data-anchor]")].find(
      (e) => e.dataset.anchor === id
    );
  const wires = sim.wires.map((w, j) => ({
    a: w.from || "board:" + w.pin,
    b: w.to || w.module + ":signal",
    remove: () => sim.wires.splice(j, 1),
  }));
  sim.breadboard.jumpers.forEach((w, j) =>
    wires.push({
      a: "bb:" + w[0],
      b: "bb:" + w[1],
      remove: () => sim.breadboard.jumpers.splice(j, 1),
    })
  );
  const sr = root.getBoundingClientRect(),
    zoom = sim.wiringZoom || 1;
  wires.forEach((wire, j) => {
    const a = find(wire.a),
      b = find(wire.b);
    if (!a || !b) return;
    const ar = a.getBoundingClientRect(),
      br = b.getBoundingClientRect(),
      x = (ar.left + ar.width / 2 - sr.left) / zoom,
      y = (ar.top + ar.height / 2 - sr.top) / zoom,
      x2 = (br.left + br.width / 2 - sr.left) / zoom,
      y2 = (br.top + br.height / 2 - sr.top) / zoom;
    const p = document.createElementNS(svg.namespaceURI, "path");
    p.setAttribute(
      "d",
      `M${x} ${y}C${x + 80} ${y},${x2 - 80} ${y2},${x2} ${y2}`
    );
    p.setAttribute("stroke", ["#b5ff00", "#55c9ff", "#ffb454"][j % 3]);
    p.onclick = () =>
      commit(() => {
        wire.remove();
        drawPhysical();
      });
    svg.append(p);
  });
}
function installCompatibility() {
  const l = $("#left4");
  if (!l || $("#compatibilityOnly")) return;
  const label = document.createElement("label");
  label.innerHTML =
    '<input id="compatibilityOnly" type="checkbox" style="width:auto"> Compatible signal interface only';
  l.append(label);
  const apply = () => {
    $("#realModules")
      ?.querySelectorAll(".card")
      .forEach((c) => {
        const name = c.querySelector("h3").textContent,
          ok = compatible(name);
        c.hidden = $("#compatibilityOnly").checked && !ok;
        if (!c.querySelector(".compat-note")) {
          const p = document.createElement("p");
          p.className = "compat-note";
          p.textContent = ok
            ? "Signal interface available · check supply voltage"
            : "No compatible signal pin";
          c.append(p);
        }
      });
  };
  label.onchange = apply;
  $("#moduleQuery").addEventListener("input", () => queueMicrotask(apply));
  $("#interfaceFilter").addEventListener("change", () => queueMicrotask(apply));
  apply();
}
function applyWindowLayout(w, i) {
  const l = sim.layout[i];
  if (!l) return;
  if (l.style) w.setAttribute("style", l.style);
  w.classList.toggle("max", !!l.max);
  w.classList.toggle("hidden", !!l.hidden);
  for (const p of l.panels || []) {
    const el = document.getElementById(p.id);
    if (el) {
      el.setAttribute("style", p.style || "");
      el.classList.toggle("hidden", !!p.hidden);
      dockPanel(el, p.dock || "");
    }
  }
}
function dockPanel(panel, dock) {
  panel.dataset.dock = dock;
  const body = panel.closest(".body");
  if (!body) return;
  if (dock === "left") {
    body.prepend(panel);
    panel.style.order = "-1";
  } else if (dock === "right") {
    body.append(panel);
    panel.style.order = "3";
  } else if (dock === "bottom") {
    panel.style.order = "4";
    panel.style.flexBasis = "100%";
    panel.style.width = "100%";
    panel.style.maxWidth = "none";
    panel.style.height = "160px";
    body.style.flexWrap = "wrap";
  } else if (dock === "float") {
    panel.style.position = "absolute";
    panel.style.zIndex = "20";
    panel.style.right = "30px";
    panel.style.top = "180px";
    panel.style.height = "300px";
    drag(panel, panel.querySelector(".dock-handle"));
  }
  if (dock !== "float") {
    panel.style.position = "";
    panel.style.zIndex = "";
    panel.style.right = "";
    panel.style.top = "";
    if (dock !== "bottom") {
      panel.style.flexBasis = "";
      panel.style.maxWidth = "";
      panel.style.height = "";
      panel.style.width = "210px";
    }
  }
}
function studioFixes(i) {
  const w = $("#w" + i);
  if (!w) return;
  w.querySelectorAll(".panel").forEach((p) => {
    if (p.querySelector(".dock-handle")) return;
    const bar = document.createElement("div");
    bar.className = "dock-handle";
    bar.draggable = true;
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", "Panel docking");
    sel.innerHTML =
      '<option value="">Dock panel…</option><option value="left">Left</option><option value="right">Right</option><option value="bottom">Bottom</option><option value="float">Float</option>';
    sel.onchange = () => commit(() => dockPanel(p, sel.value));
    bar.append(sel);
    bar.ondragstart = (e) =>
      e.dataTransfer.setData("application/paranode-panel", p.id);
    p.prepend(bar);
  });
  w.ondragover = (e) => {
    if (e.dataTransfer.types.includes("application/paranode-panel"))
      e.preventDefault();
  };
  w.ondrop = (e) => {
    const id = e.dataTransfer.getData("application/paranode-panel");
    if (id) {
      e.preventDefault();
      const rect = w.getBoundingClientRect();
      commit(() =>
        dockPanel(
          document.getElementById(id),
          e.clientY > rect.bottom - 100
            ? "bottom"
            : e.clientX < rect.left + rect.width / 2
            ? "left"
            : "right"
        )
      );
    }
  };
  if (i === 1) installGeo();
  if (i === 0) {
    restoreDisplay();
    const screen = $("#stage0 .screen");
    screen.addEventListener("click", (e) => {
      if (e.target.classList.contains("widget")) selectWidget(e.target);
    });
    for (const id of ["text", "color", "size", "fontFamily"]) {
      const el = $("#" + id);
      if (el)
        el.oninput = () => {
          if (!selectedWidget) return;
          if (id === "text") {
            delete selectedWidget.dataset.binding;
            selectedWidget.classList.remove("signal-widget");
            selectedWidget.textContent = el.value;
          } else
            selectedWidget.style[
              id === "color"
                ? "color"
                : id === "size"
                ? "fontSize"
                : "fontFamily"
            ] = el.value + (id === "size" ? "px" : "");
        };
    }
    $("#delete").onclick = () => {
      selectedWidget?.remove();
      selectedWidget = null;
    };
    $("#duplicateWidget").onclick = () => {
      if (!selectedWidget) return;
      const e = selectedWidget.cloneNode(true);
      e.style.top = (parseInt(e.style.top) || 0) + 20 + "px";
      screen.append(e);
      drag(e);
    };
  }
}
function installGeo() {
  if (!$("#radius")) return;
  $("#radius").min = 20;
  $("#radius").max = 1000;
  $("#radius").value = sim.geo.radius;
  $("#radius").setAttribute("aria-label", "Geofence radius meters");
  const update = () => {
    const pos = +$("#position").value;
    sim.gps = {
      position: pos,
      lat: 35.7219 + pos * 0.0001,
      lon: 51.3347 + pos * 0.00012,
      inside: false,
    };
    sim.geo.radius = +$("#radius").value;
    const circle = $("#geo");
    circle.setAttribute("cx", 350);
    circle.setAttribute("cy", 250);
    const p0 = { lat: 35.7219, lon: 51.3347 },
      p1 = { lat: 35.7319, lon: 51.3467 };
    const scale = E.distance(p0, p1) / Math.hypot(420, 250);
    circle.setAttribute("r", sim.geo.radius / scale);
    $("#marker").setAttribute("cx", 100 + pos * 4.2);
    $("#marker").setAttribute("cy", 350 - pos * 2.5);
    $("#geo").setAttribute("cx", 310);
    $("#geo").setAttribute("cy", 225);
    $("#lat").textContent = sim.gps.lat.toFixed(5);
    $("#right1 .metric:nth-of-type(2)")?.replaceChildren(
      document.createTextNode(sim.gps.lon.toFixed(5))
    );
    updateSimulation();
  };
  $("#radius").oninput = update;
  $("#position").addEventListener("input", update);
  const timer = setInterval(() => {
    if (!$("#position")) return clearInterval(timer);
    if (sim.gps.position !== +$("#position").value) update();
  }, 180);
  $("#position").value = sim.gps.position || 0;
  update();
  const help = $("#w1 .workflow-help");
  if (help)
    help.textContent =
      "Move along the route. The rendered geofence and rule use the same radius in meters.";
}
const finalRender = render;
render = function (i) {
  finalRender(i);
  studioFixes(i);
};
// New import/export uses one project payload; migrate the old display-only key once.
try {
  const saved = JSON.parse(localStorage.getItem("paranode-complete") || "null");
  if (saved?.version === 3 && saved.data.display) {
    data.display = saved.data.display;
    restoreDisplay();
  }
} catch {}
const studioFixesBase = studioFixes;
studioFixes = function (i) {
  studioFixesBase(i);
  if (i === 2 && $("#wiringFlip"))
    $("#wiringFlip").onclick = () => {
      const svg = $("#physicalParts .physical-part svg");
      if (svg) {
        sim.boardBack = !sim.boardBack;
        svg.classList.toggle("back-view", sim.boardBack);
      }
    };
  if (i === 3 && $("#ruleSource"))
    $("#ruleSource").onchange = () =>
      commit(() => {
        sim.source = $("#ruleSource").value;
        sim.graph.nodes
          .filter((n) => n.type === "WHERE")
          .forEach((n) => {
            n.props.signal =
              sim.source === "GPS geofence" ? "gpsInside" : "distance";
            n.props.operator = sim.source === "GPS geofence" ? "true" : "<";
          });
        nodeStates = {};
        drawNodes();
      });
};
sim.physicalLinks = sim.physicalLinks || [];
const originalAnchor = anchor;
anchor = function (id, label) {
  const b = originalAnchor(id, label);
  b.onclick = () => {
    if (!wireStart) {
      wireStart = id;
      b.classList.add("active");
      toast("Select destination anchor");
      return;
    }
    const a = wireStart;
    wireStart = null;
    if (a === id) return;
    commit(() => {
      const board = a.startsWith("board:")
          ? a
          : id.startsWith("board:")
          ? id
          : null,
        other = board === a ? id : a;
      if (a.startsWith("bb:") && id.startsWith("bb:"))
        sim.breadboard.jumpers.push([a.slice(3), id.slice(3)]);
      else if (
        board &&
        /^board:\d+$/.test(board) &&
        catalog.some((m) => other === m[0] + ":signal")
      ) {
        const module = other.split(":")[0];
        sim.wires.push({
          module,
          pin: +board.slice(6),
          rail: catalog.find((m) => m[0] === module)[2],
          shift: $("#levelShift")?.checked || false,
          from: board,
          to: other,
        });
      } else {
        sim.physicalLinks.push([a, id]);
        if (board && other.startsWith("bb:")) {
          const rail = board.slice(6),
            v =
              rail === "GND"
                ? 0
                : rail === "3V3"
                ? 3.3
                : rail === "5V"
                ? 5
                : null;
          if (v != null) sim.breadboard.supplies[other.slice(3)] = v;
        }
      }
      const net = E.netModel(sim.breadboard);
      if ($("#continuityResult"))
        $("#continuityResult").textContent =
          a.startsWith("bb:") && id.startsWith("bb:")
            ? "Continuity: " +
              (net.same(a.slice(3), id.slice(3)) ? "connected" : "open")
            : "Anchors connected";
      drawPhysical();
    });
  };
  return b;
};
const anchorPainter = paintAnchors;
paintAnchors = function () {
  anchorPainter();
  const root = $("#physicalParts"),
    svg = root?.querySelector(".physical-wires");
  if (!root || !svg) return;
  for (const [index, [a, b]] of sim.physicalLinks.entries()) {
    const el = (id) =>
        [...root.querySelectorAll("[data-anchor]")].find(
          (e) => e.dataset.anchor === id
        ),
      aa = el(a),
      bb = el(b);
    if (!aa || !bb) continue;
    const ar = aa.getBoundingClientRect(),
      br = bb.getBoundingClientRect(),
      rr = root.getBoundingClientRect(),
      z = sim.wiringZoom || 1,
      x = (ar.left + ar.width / 2 - rr.left) / z,
      y = (ar.top + ar.height / 2 - rr.top) / z,
      x2 = (br.left + br.width / 2 - rr.left) / z,
      y2 = (br.top + br.height / 2 - rr.top) / z;
    const p = document.createElementNS(svg.namespaceURI, "path");
    p.setAttribute("d", `M${x} ${y}L${x2} ${y2}`);
    p.setAttribute(
      "stroke",
      a.includes("GND") || b.includes("GND") ? "#aaa" : "#ffb454"
    );
    p.onclick = () =>
      commit(() => {
        sim.physicalLinks.splice(index, 1);
        drawPhysical();
      });
    svg.append(p);
  }
};
const validatePhysical = validate;
validate = function () {
  const v = validatePhysical(),
    net = E.netModel(sim.breadboard);
  for (const name of sim.modules) {
    const links = sim.physicalLinks.filter((e) => e.includes(name + ":power"));
    for (const link of links) {
      const other = link.find((p) => p !== name + ":power");
      const levels = other.startsWith("bb:")
        ? net.voltage(other.slice(3))
        : other === "board:5V"
        ? [5]
        : other === "board:3V3"
        ? [3.3]
        : other === "board:GND"
        ? [0]
        : [];
      const nominal = catalog.find((m) => m[0] === name)?.[2];
      if (levels.some((n) => n !== nominal))
        v.errors.push(
          `${name}: breadboard / rail voltage mismatch; use ${nominal} V`
        );
    }
  }
  return v;
};
// Keep node signal source and geographic condition synchronized after GPS navigation.
let lastSource = sim.source;
document.addEventListener("projectchange", () => {
  if (lastSource !== sim.source) {
    lastSource = sim.source;
    sim.graph.nodes
      .filter((n) => n.type === "WHERE")
      .forEach((n) => {
        n.props.signal =
          sim.source === "GPS geofence" ? "gpsInside" : "distance";
        n.props.operator = sim.source === "GPS geofence" ? "true" : "<";
      });
    nodeStates = {};
    if ($("#scenarioNodes")) drawNodes();
    queueMicrotask(updateSimulation);
  }
});
const importDialog = document.createElement("dialog");
importDialog.className = "import-dialog";
importDialog.innerHTML =
  '<h2>Restore project</h2><p>Choose a JSON project file or paste its contents. Current work is saved before restoration.</p><button id="chooseProjectFile">Choose JSON file</button><label for="projectJson">Project JSON</label><textarea id="projectJson" rows="9" spellcheck="false" placeholder="Paste exported project JSON"></textarea><p id="importError" role="alert"></p><div><button id="restoreJson" class="primary">Restore project</button> <button id="cancelImport">Cancel</button></div>';
document.body.append(importDialog);
$("#importProject").onclick = () => importDialog.showModal();
$("#chooseProjectFile").onclick = () => $("#projectFile").click();
$("#cancelImport").onclick = () => importDialog.close();
$("#restoreJson").onclick = () => {
  try {
    const v = JSON.parse($("#projectJson").value);
    capture();
    loadProject(v);
    importDialog.close();
    toast("Complete project restored");
  } catch (err) {
    $("#importError").textContent = "Cannot restore: " + err.message;
  }
};
const brand = $(".brand");
brand.replaceChildren();
const logo = document.createElement("img");
logo.src = "assets/paranode-master.png";
logo.alt = "ParanodE OS";
logo.style.cssText =
  "width:52px;height:42px;object-fit:cover;object-position:center";
brand.append(logo, document.createTextNode(" ParanodE OS"));
const activateStudioBase = openApp;
openApp = function (i) {
  z =
    Math.max(
      z,
      ...[...document.querySelectorAll(".window")].map(
        (w) => Number(w.style.zIndex) || 0
      )
    ) + 1;
  activateStudioBase(i);
  const w = $("#w" + i);
  if (w) {
    w.style.zIndex = ++z;
    w.classList.remove("hidden");
  }
};
studioFixes(0);
updateSimulation();
// Delegate property edits so keyboard and automation commit the same input event.
document.addEventListener("input", (e) => {
  if (!e.target.id.startsWith("prop-")) return;
  const n = sim.graph.nodes.find((n) => n.id === selectedNode);
  if (!n) return;
  const key = e.target.id.slice(5);
  const value =
    e.target.type === "number" ? Number(e.target.value) : e.target.value;
  if (
    typeof value === "number" &&
    (!Number.isFinite(value) || (key === "seconds" && value < 0))
  )
    return;
  n.props[key] = value;
  nodeStates = {};
  updateSimulation();
  const el = document.querySelector(`[data-node-id="${n.id}"] p`);
  if (el)
    el.textContent =
      n.type === "WHERE"
        ? `${n.props.signal} ${n.props.operator} ${n.props.threshold}`
        : n.type === "TIMER"
        ? `Wait ${n.props.seconds}s`
        : n.type === "EVENT"
        ? `On ${n.props.signal} change`
        : `${n.props.target} → ${n.props.value}`;
});
const restoreComplete = loadProject;
loadProject = function (v) {
  const copy = E.clone(v);
  if (copy.data?.sim) {
    const s = copy.data.sim;
    s.physicalLinks = s.physicalLinks || [];
    s.breadboard = s.breadboard || {
      enabled: false,
      jumpers: [],
      supplies: { "rail+:0": 5, "rail-:0": 0 },
    };
    s.geo = s.geo || { lat: 35.7269, lon: 51.3407, radius: 200 };
    s.layout = s.layout || {};
    s.positions = s.positions || {};
    s.actuators = s.actuators || {};
    s.graph?.nodes.forEach((n) => (n.props = n.props || defaults(n.type)));
    if (s.graph && !s.graph.version) {
      s.graph.edges = s.graph.edges.map(([a, b]) => {
        const from = s.graph.nodes.find((n) => n.id === a),
          to = s.graph.nodes.find((n) => n.id === b);
        return from?.type === "THEN" && to?.type === "RELEASE"
          ? [s.graph.edges.find((e) => e[1] === a)?.[0] || a, b]
          : [a, b];
      });
      s.graph.version = 2;
    }
  }
  restoreComplete(copy);
  document
    .querySelectorAll(".window")
    .forEach((w) => studioFixes(+w.id.slice(1)));
};
const physicalDrawWithSignals = drawPhysical;
drawPhysical = function () {
  physicalDrawWithSignals();
  for (const name of sim.modules) {
    const e = [...document.querySelectorAll(".physical-part")].find(
      (e) => e.dataset.part === name
    );
    if (!e) continue;
    const key = name === "Relay" ? "relay" : name === "LED" ? "led" : null;
    if (key) {
      const status = document.createElement("div");
      status.className = "actuator-state";
      status.dataset.actuator = key;
      e.append(status);
    }
  }
  paint();
};
const paintAllSignals = paint;
paint = function () {
  paintAllSignals();
  document.querySelectorAll("[data-actuator]").forEach((e) => {
    const v = sim.actuators[e.dataset.actuator] || 0;
    e.textContent = v ? "ON · " + v : "OFF";
    e.style.color = v ? "#b5ff00" : "#8c9586";
  });
  document.querySelectorAll(".signal-widget").forEach((e) => {
    if (e.dataset.binding === "Relay")
      e.textContent = sim.actuators.relay ? "Relay ON" : "Relay OFF";
    if (e.dataset.binding === "LED")
      e.textContent = sim.actuators.led ? "LED ON" : "LED OFF";
    if (e.dataset.binding === "Display output")
      e.textContent = "Output " + (sim.actuators.display || 0);
  });
};
const studioSignals = studioFixes;
studioFixes = function (i) {
  studioSignals(i);
  if (i === 0) {
    const sel = $("#displaySignal");
    for (const text of ["Relay", "LED", "Display output"])
      if (![...sel.options].some((o) => o.value === text)) {
        const o = document.createElement("option");
        o.textContent = text;
        sel.append(o);
      }
  }
  if (i === 3) {
    const props = $("#specificProperties");
    if (!$("#additionalSensors")) {
      const box = document.createElement("details");
      box.id = "additionalSensors";
      box.innerHTML = "<summary>Other installed sensor inputs</summary>";
      sim.modules
        .filter(
          (n) =>
            ![
              "HC-SR04",
              "SG90",
              "Relay",
              "LED",
              "Battery",
              "Resistor",
              "ST7735",
            ].includes(n)
        )
        .forEach((name) => {
          sim.values[name] = sim.values[name] ?? 0;
          const label = document.createElement("label");
          label.textContent = name;
          const input = document.createElement("input");
          input.type = "number";
          input.value = sim.values[name];
          input.setAttribute("aria-label", name + " simulated value");
          input.oninput = () => {
            sim.values[name] = Number(input.value);
            updateSimulation();
          };
          box.append(label, input);
        });
      props?.after(box);
    }
  }
};
const liveNodeProps = nodeProperties;
nodeProperties = function (id) {
  liveNodeProps(id);
  const n = sim.graph.nodes.find((n) => n.id === id);
  if (!n) return;
  if (n.type === "TIMER") {
    $("#prop-seconds").min = 0;
    $("#prop-seconds").max = 3600;
  }
  if (["THEN", "RELEASE"].includes(n.type) && $("#prop-value")) {
    if (n.props.target === "servo") {
      $("#prop-value").min = 0;
      $("#prop-value").max = 180;
    }
  }
};
const clickErrorsPaint = paint;
paint = function () {
  clickErrorsPaint();
  $("#validationList")
    ?.querySelectorAll("p")
    .forEach((p) => {
      if (p.textContent.startsWith("No conflicts")) return;
      p.tabIndex = 0;
      p.setAttribute("role", "button");
      p.title = "Inspect affected pin and correction";
      const inspect = () => {
        const pin = p.textContent.match(/GPIO (\d+)/)?.[1];
        document
          .querySelectorAll(".pin-anchor")
          .forEach((e) => e.classList.remove("error-focus"));
        if (pin) {
          const el = document.querySelector(`[data-anchor="board:${pin}"]`);
          el?.classList.add("error-focus");
          el?.scrollIntoView({ block: "nearest" });
          $("#wirePin").value = pin;
          $("#wirePin").focus();
        } else $("#wireRail")?.focus();
        toast(
          "Correct pin / supply assignment, or click the wire to remove it"
        );
      };
      p.onclick = inspect;
      p.onkeydown = (e) => {
        if (e.key === "Enter") inspect();
      };
    });
};
studioFixes(0);
paint();
function editKey(snapshot) {
  const v =
    typeof snapshot === "string" ? JSON.parse(snapshot) : E.clone(snapshot);
  if (v.data?.sim) {
    delete v.data.sim.events;
    delete v.data.sim.servo;
    delete v.data.sim.actuators;
    for (const l of Object.values(v.data.sim.layout || {}))
      if (l.style) l.style = l.style.replace(/z-index:\s*\d+;?/g, "");
  }
  return JSON.stringify(v);
}
record = function (before) {
  if (restoring || !before) return;
  const after = checkpoint();
  if (
    editKey(before) !== editKey(after) &&
    (!undoStack.length ||
      editKey(undoStack[undoStack.length - 1]) !== editKey(before))
  ) {
    undoStack.push(before);
    if (undoStack.length > 40) undoStack.shift();
    redoStack.length = 0;
  }
};
timeTravel = function (from, to) {
  if (!from.length) return toast("No edits to restore");
  const current = checkpoint(),
    key = editKey(current);
  let snapshot;
  while (from.length) {
    const candidate = from.pop();
    if (editKey(candidate) !== key) {
      snapshot = candidate;
      break;
    }
  }
  if (!snapshot) return toast("No edits to restore");
  to.push(current);
  loadProject(JSON.parse(snapshot));
  toast("Edit restored");
};
const renderKeyboardNodes = drawNodes;
drawNodes = function () {
  renderKeyboardNodes();
  document.querySelectorAll("[data-node-id]").forEach((e) => {
    e.tabIndex = 0;
    e.setAttribute(
      "aria-label",
      "Logic block " + e.querySelector("strong").textContent
    );
    e.onkeydown = (event) => {
      const moves = {
        ArrowLeft: [-10, 0],
        ArrowRight: [10, 0],
        ArrowUp: [0, -10],
        ArrowDown: [0, 10],
      };
      if (moves[event.key]) {
        event.preventDefault();
        const n = sim.graph.nodes.find(
          (n) => String(n.id) === e.dataset.nodeId
        );
        commit(() => {
          n.x = Math.max(0, n.x + moves[event.key][0]);
          n.y = Math.max(0, n.y + moves[event.key][1]);
          e.style.left = n.x + "px";
          e.style.top = n.y + "px";
          drawNodeLinks();
        });
      }
    };
  });
};
const activationWithLayout = openApp;
openApp = function (i) {
  const existed = !!$("#w" + i);
  activationWithLayout(i);
  const w = $("#w" + i);
  if (!existed && sim.layout[i]) applyWindowLayout(w, i);
  w.classList.remove("hidden");
  w.style.zIndex = ++z;
  sim.activeStudio = i;
};
const finalCollection = collect;
collect = function () {
  const result = finalCollection();
  result.data.sim.activeStudio = sim.activeStudio || 0;
  return result;
};
const oldDrag = drag;
drag = function (el, handle = el) {
  handle.onpointerdown = (e) => {
    if (e.target.closest("button,input,select")) return;
    e.preventDefault();
    const parent = el.offsetParent,
      scale = parent?.offsetWidth
        ? parent.getBoundingClientRect().width / parent.offsetWidth
        : 1;
    const start = {
      x: e.clientX,
      y: e.clientY,
      left: el.offsetLeft,
      top: el.offsetTop,
    };
    handle.setPointerCapture(e.pointerId);
    handle.onpointermove = (event) => {
      el.style.left =
        Math.max(0, start.left + (event.clientX - start.x) / scale) + "px";
      el.style.top =
        Math.max(0, start.top + (event.clientY - start.y) / scale) + "px";
      if (el.classList.contains("physical-part")) {
        sim.positions[el.dataset.part] = { x: el.offsetLeft, y: el.offsetTop };
        paintAnchors();
      }
    };
    handle.onpointerup = () => {
      handle.onpointermove = null;
      if (el.classList.contains("window") && parent) {
        if (el.offsetTop < 8) el.classList.add("max");
        else if (el.offsetLeft < 8) {
          el.style.left = "0";
          el.style.width = "50%";
          el.style.height = "95%";
        }
      }
      collect();
      persistSim();
    };
  };
};
// Reopen saved studio windows after state migration; preserve the active studio.
const savedActive = sim.activeStudio || 0;
for (const id of Object.keys(sim.layout || {})) {
  if (/^\d+$/.test(id) && +id > 0 && +id < 6 && !sim.layout[id].hidden)
    openApp(+id);
}
if ($("#w" + savedActive)) openApp(savedActive);
// Required hardware is derived from graph signals and action targets, not a fixed demo pair.
pipelineReady = function () {
  const needed = new Set();
  for (const n of sim.graph.nodes) {
    const p = n.props || defaults(n.type);
    if (["WHERE", "EVENT"].includes(n.type)) {
      if (p.signal === "distance") needed.add("HC-SR04");
      else if (["gpsInside", "gpsLatitude", "gpsLongitude"].includes(p.signal))
        needed.add("NEO-6M");
      else if (catalog.some((m) => m[0] === p.signal)) needed.add(p.signal);
    }
    if (["THEN", "RELEASE"].includes(n.type)) {
      const map = { servo: "SG90", relay: "Relay", led: "LED" };
      if (map[p.target]) needed.add(map[p.target]);
    }
  }
  return (
    [...needed].every(
      (n) => sim.modules.includes(n) && sim.wires.some((w) => w.module === n)
    ) &&
    !validate().errors.length &&
    !E.graphErrors(sim.graph).length
  );
};
// Front/back toggles preserve labels and pin positions; reverse-side detail remains illustrative.
const frontBackStudio = studioFixes;
studioFixes = function (i) {
  frontBackStudio(i);
  const flip = i === 2 ? $("#wiringFlip") : i === 5 ? $("#boardFlip") : null;
  if (flip)
    flip.onclick = () => {
      const target =
        i === 2 ? $("#physicalParts .physical-part") : $("#stage5");
      const svg = target?.querySelector("svg");
      if (!svg) return;
      sim.boardBack = !sim.boardBack;
      svg.classList.remove("back-view");
      svg.style.filter = sim.boardBack ? "hue-rotate(35deg)" : "";
      let note = target.querySelector(".board-side");
      if (!note) {
        note = document.createElement("p");
        note.className = "board-side";
        target.append(note);
      }
      note.textContent = sim.boardBack
        ? "Back · illustrative PCB routing"
        : "Front · component side";
      persistSim();
    };
};
