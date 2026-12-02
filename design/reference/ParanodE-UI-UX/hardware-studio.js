const H = ParanodeHardware;
sim.workbench = sim.workbench || {
  parts: sim.modules.map((type, i) => ({
    id: "part" + i,
    type,
    x: 320 + (i % 3) * 225,
    y: 35 + Math.floor(i / 3) * 260,
    levelShift: type === "HC-SR04",
  })),
  breadboards: [],
  wires: [],
  zoom: 1,
  color: "#b5ff00",
  next: 100,
};
sim.actionPolicy = sim.actionPolicy || "priority";
function bench() {
  const b = sim.workbench;
  b.parts = b.parts.filter((p) => sim.modules.includes(p.type));
  sim.modules.forEach((type) => {
    if (!b.parts.some((p) => p.type === type))
      b.parts.push({
        id: "part" + b.next++,
        type,
        x: 320 + (b.parts.length % 3) * 225,
        y: 35 + Math.floor(b.parts.length / 3) * 260,
        levelShift: false,
      });
  });
  return { ...b, board: sim.board };
}
function net() {
  return H.createNet(bench());
}
let activeWire = null,
  pendingPin = null,
  continuityPin = null,
  selectedPart = null;
const runNodes = E.runGraph;
E.runGraph = function (g, signals, previous, now) {
  const r = runNodes(g, signals, previous, now),
    actions = g.nodes
      .filter(
        (n) => r.states[n.id]?.active && ["THEN", "RELEASE"].includes(n.type)
      )
      .map((n) => ({
        id: n.id,
        target: n.props?.target || "servo",
        value: Number(n.props?.value ?? (n.type === "THEN" ? 90 : 0)),
        priority: Number(n.props?.priority || 0),
      }));
  const resolved = H.resolveActions(actions, sim.actionPolicy);
  r.outputs = resolved.outputs;
  r.conflicts = resolved.conflicts;
  r.events.push(
    ...resolved.conflicts.map(
      (c) =>
        `Action conflict on ${c.target}: ${
          sim.actionPolicy === "block"
            ? "BLOCKED"
            : "resolved by " + sim.actionPolicy
        }`
    )
  );
  if (sim.actionPolicy === "block")
    resolved.conflicts.forEach((c) => {
      if (c.target === "servo") sim.servo = sim.release;
      sim.actuators[c.target] = c.target === "servo" ? sim.release : 0;
    });
  return r;
};
const specificProps = nodeProperties;
nodeProperties = function (id) {
  specificProps(id);
  const n = sim.graph.nodes.find((n) => n.id === id);
  if (!n || !["THEN", "RELEASE"].includes(n.type)) return;
  const box = $("#specificProperties");
  const label = document.createElement("label");
  label.textContent = "Action priority (higher wins)";
  const input = document.createElement("input");
  input.type = "number";
  input.id = "actionPriority";
  input.value = n.props.priority || 0;
  input.oninput = () =>
    commit(() => {
      n.props.priority = Number(input.value);
      updateSimulation();
    });
  box.append(label, input);
};
const previousHardwareStudio = renderHardwareStudio;
renderHardwareStudio = function (i) {
  if (i === 2) {
    renderWorkbench();
    improveStudioUX(2);
    return;
  }
  if (i === 5) {
    renderBoardManager();
    improveStudioUX(5);
    return;
  }
  previousHardwareStudio(i);
  if (i === 3) {
    const b = document.createElement("select");
    b.id = "conflictPolicy";
    b.setAttribute("aria-label", "Action conflict policy");
    b.innerHTML =
      '<option value="priority">Highest priority wins</option><option value="block">Block conflicting actions</option><option value="last">Lowest priority wins</option>';
    b.value = sim.actionPolicy;
    b.onchange = () => commit(() => (sim.actionPolicy = b.value));
    $("#left3").append(b);
  }
};
function makeButton(label, fn) {
  const b = document.createElement("button");
  b.textContent = label;
  b.onclick = fn;
  return b;
}
function field(host, label, element) {
  const l = document.createElement("label");
  l.textContent = label;
  host.append(l, element);
  return element;
}
function renderWorkbench() {
  const l = $("#left2"),
    s = $("#stage2"),
    r = $("#right2");
  l.innerHTML =
    '<h3>Parts & breadboards</h3><input id="partSearch" placeholder="Search installed parts"><div id="partCatalog"></div><h3>Breadboard size</h3><select id="breadboardSize"><option value="17">Mini · 170 holes</option><option value="30">Half · 300 holes + rails</option><option value="63">Full · 630 holes + rails</option></select><button id="addBreadboard">+ Add breadboard</button><button id="loadCircuit" class="primary">Load sample circuit</button><p>Click two terminals to connect. Drag parts onto holes to place them. Select a wire to edit or reconnect.</p>';
  s.innerHTML =
    '<div class="sectiontitle">Conceptual layout — not a verified electrical wiring diagram.</div><div class="bench-viewport" id="benchViewport"><div id="benchCanvas"><svg id="benchWires"></svg></div></div>';
  r.innerHTML =
    '<h3>Wire inspector</h3><label>Wire color</label><input id="wireColor" type="color"><label>Routing</label><select id="wireRoute"><option value="curve">Curve</option><option value="orthogonal">Orthogonal</option><option value="direct">Direct</option></select><div id="wireSelection">Select two pin anchors</div><button id="reconnectWire">Reconnect selected end</button><button id="deleteWire">Delete selected wire</button><h3>Electrical inspection</h3><div id="netInspection"></div><div id="benchErrors"></div><h3>Part properties</h3><div id="partProperties">Select a part or breadboard</div>';
  const tools = document.createElement("div");
  tools.className = "bench-tools";
  tools.innerHTML =
    '<button id="panMode">Pan canvas</button><button id="fitBench">Reset view</button><label>Zoom <input id="benchZoom" type="range" min="0.4" max="1.5" step="0.1"></label><button id="probeMode">Continuity probe</button>';
  s.prepend(tools);
  $("#benchZoom").value = sim.workbench.zoom;
  $("#benchZoom").oninput = (e) => {
    sim.workbench.zoom = Number(e.target.value);
    $("#benchCanvas").style.zoom = e.target.value;
    drawBenchWires();
  };
  $("#fitBench").onclick = () =>
    commit(() => {
      sim.workbench.zoom = 1;
      $("#benchZoom").value = 1;
      $("#benchCanvas").style.zoom = 1;
      $("#benchViewport").scrollTo(0, 0);
      drawBenchWires();
    });
  let panning = false,
    probing = false;
  $("#panMode").onclick = () => {
    $("#panMode").classList.toggle("active");
    panning = !panning;
  };
  $("#probeMode").onclick = () => {
    probing = !probing;
    continuityPin = null;
    $("#probeMode").classList.toggle("active");
  };
  const vp = $("#benchViewport");
  vp.onpointerdown = (e) => {
    if (!panning || e.target.closest("button,input,select,h3")) return;
    const x = e.clientX,
      y = e.clientY,
      left = vp.scrollLeft,
      top = vp.scrollTop;
    vp.setPointerCapture(e.pointerId);
    vp.onpointermove = (e) => {
      vp.scrollLeft = left + x - e.clientX;
      vp.scrollTop = top + y - e.clientY;
    };
    vp.onpointerup = () => (vp.onpointermove = null);
  };
  $("#wireColor").value = sim.workbench.color;
  $("#wireColor").oninput = (e) =>
    commit(() => {
      sim.workbench.color = e.target.value;
      const w = sim.workbench.wires.find((w) => w.id === activeWire);
      if (w) w.color = e.target.value;
      drawBenchWires();
    });
  $("#wireRoute").onchange = (e) =>
    commit(() => {
      const w = sim.workbench.wires.find((w) => w.id === activeWire);
      if (w) w.route = e.target.value;
      drawBenchWires();
    });
  $("#deleteWire").onclick = () => {
    if (!activeWire) return toast("Select a wire first");
    commit(() => {
      sim.workbench.wires = sim.workbench.wires.filter(
        (w) => w.id !== activeWire
      );
      activeWire = null;
      drawBenchWires();
      inspectNet();
    });
  };
  $("#reconnectWire").onclick = () => {
    if (!activeWire) return toast("Select a wire first");
    pendingPin = { reconnect: activeWire };
    toast("Select replacement destination terminal");
  };
  $("#addBreadboard").onclick = () =>
    commit(() => {
      sim.workbench.breadboards.push({
        id: "bb" + sim.workbench.next++,
        rows: Number($("#breadboardSize").value),
        splitRails: true,
        x: 30,
        y: 520 + sim.workbench.breadboards.length * 320,
      });
      drawBench();
    });
  $("#loadCircuit").onclick = loadSampleCircuit;
  $("#partSearch").oninput = listParts;
  function listParts() {
    const host = $("#partCatalog");
    host.replaceChildren();
    sim.modules
      .filter((n) =>
        n.toLowerCase().includes($("#partSearch").value.toLowerCase())
      )
      .forEach((type) => {
        const b = makeButton(type, () => {
          selectedPart = sim.workbench.parts.find((p) => p.type === type)?.id;
          partProperties();
        });
        b.draggable = true;
        b.ondragstart = (e) =>
          e.dataTransfer.setData("application/paranode-component", type);
        host.append(b);
      });
  }
  listParts();
  s.ondragover = (e) => e.preventDefault();
  s.ondrop = (e) => {
    const type =
      e.dataTransfer.getData("application/paranode-component") ||
      e.dataTransfer.getData("application/paranode-module");
    if (!H.terminals[type]) return;
    e.preventDefault();
    commit(() => {
      if (!sim.modules.includes(type)) sim.modules.push(type);
      bench();
      const part = sim.workbench.parts.find((p) => p.type === type),
        rr = $("#benchCanvas").getBoundingClientRect(),
        z = sim.workbench.zoom;
      part.x = Math.max(0, (e.clientX - rr.left) / z);
      part.y = Math.max(0, (e.clientY - rr.top) / z);
      drawBench();
    });
  };
  s.dataset.probing = "";
  s.addEventListener("click", (e) => {
    const a = e.target.closest("[data-terminal]");
    if (a) connectAnchor(a.dataset.terminal, probing);
  });
  drawBench();
}
function pinButton(id, label) {
  const b = document.createElement("button");
  b.className = "terminal";
  b.dataset.terminal = id;
  b.textContent = label;
  b.title = id;
  b.setAttribute("aria-label", id);
  return b;
}
function placeDraggable(el, item) {
  const h = el.querySelector("h3");
  h.tabIndex = 0;
  h.onkeydown = (e) => {
    const d = {
      ArrowLeft: [-10, 0],
      ArrowRight: [10, 0],
      ArrowUp: [0, -10],
      ArrowDown: [0, 10],
    }[e.key];
    if (d) {
      e.preventDefault();
      commit(() => {
        item.x = Math.max(0, item.x + d[0]);
        item.y = Math.max(0, item.y + d[1]);
        el.style.left = item.x + "px";
        el.style.top = item.y + "px";
        drawBenchWires();
      });
    }
  };
  h.onpointerdown = (e) => {
    if (e.target.closest("button")) return;
    e.preventDefault();
    const start = { x: e.clientX, y: e.clientY, left: item.x, top: item.y },
      z = sim.workbench.zoom;
    h.setPointerCapture(e.pointerId);
    h.onpointermove = (v) => {
      item.x = Math.max(0, start.left + (v.clientX - start.x) / z);
      item.y = Math.max(0, start.top + (v.clientY - start.y) / z);
      el.style.left = item.x + "px";
      el.style.top = item.y + "px";
      drawBenchWires();
    };
    h.onpointerup = (v) => {
      h.onpointermove = null;
      if (item.type) {
        const holes = [...$("#benchCanvas").querySelectorAll("[data-hole]")];
        const near = holes
          .map((b) => ({ b, r: b.getBoundingClientRect() }))
          .map((o) => ({
            ...o,
            d: Math.hypot(
              o.r.left + o.r.width / 2 - v.clientX,
              o.r.top + o.r.height / 2 - v.clientY
            ),
          }))
          .sort((a, b) => a.d - b.d)[0];
        if (!near || near.d >= 28) item.holes = {};
        if (near?.d < 28) {
          const match = near.b.dataset.terminal.match(
            /^([^:]+):([ab])(\d+):(\d)$/
          );
          if (match) {
            const terms = Object.keys(H.terminals[item.type]);
            item.holes = {};
            terms.forEach((t, j) => {
              const col = Number(match[4]) + j,
                row = Number(match[3]) + Math.floor(col / 5);
              const key = `${match[1]}:${match[2]}${row}:${col % 5}`;
              if (net().valid.has(key)) item.holes[t] = key;
            });
            toast("Terminals placed into breadboard holes");
          }
        }
      }
      persistSim();
      inspectNet();
      drawBenchWires();
    };
  };
}
function drawBench() {
  const c = $("#benchCanvas");
  if (!c) return;
  bench();
  c.replaceChildren();
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.id = "benchWires";
  c.append(svg);
  const board = document.createElement("div");
  board.className = "bench-part board-pcb";
  board.style.left = (sim.workbench.boardX || 20) + "px";
  board.style.top = (sim.workbench.boardY || 25) + "px";
  board.innerHTML =
    "<h3>" + sim.board + "</h3>" + boardSVG(sim.board, !!sim.boardBack);
  const pins = document.createElement("div");
  pins.className = "board-terminal-grid";
  H.boards[sim.board].pins.forEach((pin) =>
    pins.append(pinButton("board:" + pin, "IO" + pin))
  );
  ["3V3", "5V", "GND"].forEach((t) => pins.append(pinButton("board:" + t, t)));
  board.append(pins);
  c.append(board);
  const boardPosition = {
    x: sim.workbench.boardX || 20,
    y: sim.workbench.boardY || 25,
  };
  placeDraggable(board, boardPosition);
  board.addEventListener("pointerup", () => {
    sim.workbench.boardX = boardPosition.x;
    sim.workbench.boardY = boardPosition.y;
    persistSim();
  });
  for (const p of sim.workbench.parts) {
    const el = document.createElement("div");
    el.className = "bench-part card";
    el.dataset.component = p.id;
    el.style.left = p.x + "px";
    el.style.top = p.y + "px";
    el.innerHTML = "<h3>" + p.type + "</h3>" + hardware(p.type);
    const ts = document.createElement("div");
    ts.className = "part-terminals";
    Object.keys(H.terminals[p.type]).forEach((t) =>
      ts.append(pinButton(p.id + ":" + t, t))
    );
    el.append(ts);
    el.onclick = (e) => {
      if (!e.target.closest("button")) {
        selectedPart = p.id;
        partProperties();
      }
    };
    if (p.type === "LED")
      el.insertAdjacentHTML("beforeend", '<span class="led-lamp"></span>');
    if (p.type === "Resistor")
      el.insertAdjacentHTML(
        "beforeend",
        "<small>" + (p.ohms || 220) + " Ω</small>"
      );
    c.append(el);
    placeDraggable(el, p);
  }
  for (const b of sim.workbench.breadboards) {
    const el = document.createElement("div");
    el.className = "real-breadboard";
    el.dataset.breadboard = b.id;
    el.style.left = b.x + "px";
    el.style.top = b.y + "px";
    el.innerHTML = "<h3>" + b.id + " · " + b.rows * 10 + " tie points</h3>";
    for (const rail of ["+", "-"]) {
      const line = document.createElement("div");
      line.className = "bread-rail " + (rail === "+" ? "positive" : "negative");
      for (let col = 0; col < b.rows; col++) {
        const hole = pinButton(`${b.id}:rail${rail}:${col}`, rail);
        hole.dataset.hole = "true";
        if (b.splitRails && col === Math.floor(b.rows / 2))
          hole.style.marginLeft = "12px";
        line.append(hole);
      }
      el.append(line);
    }
    for (const side of ["a", "b"]) {
      const bank = document.createElement("div");
      bank.className = "bread-bank";
      bank.style.gridTemplateColumns = `repeat(${b.rows}, 15px)`;
      for (let col = 0; col < 5; col++)
        for (let row = 1; row <= b.rows; row++) {
          const hole = pinButton(`${b.id}:${side}${row}:${col}`, "");
          hole.dataset.hole = "true";
          bank.append(hole);
        }
      el.append(bank);
    }
    el.onclick = (e) => {
      if (!e.target.closest("button")) {
        selectedPart = b.id;
        partProperties();
      }
    };
    c.append(el);
    placeDraggable(el, b);
  }
  c.style.zoom = sim.workbench.zoom;
  c.style.width =
    Math.max(
      1200,
      ...sim.workbench.breadboards.map((b) => b.x + b.rows * 15 + 70)
    ) + "px";
  c.style.height =
    Math.max(
      1000,
      ...sim.workbench.breadboards.map((b) => b.y + 340),
      ...sim.workbench.parts.map((p) => p.y + 280)
    ) + "px";
  drawBenchWires();
  inspectNet();
}
function connectAnchor(id, probe = false) {
  if (probe) {
    if (!continuityPin) {
      continuityPin = id;
      $("#netInspection").textContent = "Probe start: " + id;
      return;
    }
    const model = net();
    $("#netInspection").textContent = `${continuityPin} ↔ ${id}: ${
      model.same(continuityPin, id) ? "CONTINUITY" : "OPEN"
    }`;
    continuityPin = null;
    return;
  }
  if (pendingPin?.reconnect) {
    commit(() => {
      const w = sim.workbench.wires.find((w) => w.id === pendingPin.reconnect);
      if (w) w.b = id;
      pendingPin = null;
      drawBenchWires();
      inspectNet();
    });
    return;
  }
  if (!pendingPin) {
    pendingPin = id;
    $("#wireSelection").textContent = "From " + id + " · select destination";
    return;
  }
  if (pendingPin === id) {
    pendingPin = null;
    return;
  }
  commit(() => {
    sim.workbench.wires.push({
      id: "wire" + sim.workbench.next++,
      a: pendingPin,
      b: id,
      color: sim.workbench.color,
      route: $("#wireRoute").value,
    });
    pendingPin = null;
    drawBenchWires();
    inspectNet();
  });
}
function drawBenchWires() {
  const c = $("#benchCanvas"),
    svg = $("#benchWires");
  if (!c || !svg) return;
  svg.replaceChildren();
  const anchors = new Map(
      [...c.querySelectorAll("[data-terminal]")].map((e) => [
        e.dataset.terminal,
        e,
      ])
    ),
    rr = c.getBoundingClientRect(),
    z = sim.workbench.zoom;
  const point = (id) => {
    const a = anchors.get(id);
    if (!a) return null;
    const r = a.getBoundingClientRect();
    return [
      (r.left + r.width / 2 - rr.left) / z,
      (r.top + r.height / 2 - rr.top) / z,
    ];
  };
  const wires = [...sim.workbench.wires];
  for (const p of sim.workbench.parts)
    for (const [terminal, hole] of Object.entries(p.holes || {}))
      wires.push({
        id: "placement",
        a: p.id + ":" + terminal,
        b: hole,
        color: "#8eab69",
        route: "direct",
      });
  wires.forEach((w) => {
    const a = point(w.a),
      b = point(w.b);
    if (!a || !b) return;
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.dataset.wire = w.id;
    path.setAttribute(
      "d",
      w.route === "direct"
        ? `M${a}L${b}`
        : w.route === "orthogonal"
        ? `M${a}H${(a[0] + b[0]) / 2}V${b[1]}H${b[0]}`
        : `M${a}C${a[0] + 70},${a[1]} ${b[0] - 70},${b[1]} ${b}`
    );
    path.setAttribute("stroke", w.color);
    if (w.id !== "placement")
      path.onclick = (e) => {
        e.stopPropagation();
        activeWire = w.id;
        $("#wireSelection").textContent = w.a + " → " + w.b;
        $("#wireColor").value = w.color;
        $("#wireRoute").value = w.route;
      };
    svg.append(path);
  });
}
function partProperties() {
  const box = $("#partProperties");
  if (!box) return;
  box.replaceChildren();
  const p = sim.workbench.parts.find((p) => p.id === selectedPart),
    b = sim.workbench.breadboards.find((b) => b.id === selectedPart);
  if (b) {
    box.append(document.createTextNode(b.id + " / " + b.rows + " columns"));
    const split = document.createElement("input");
    split.type = "checkbox";
    split.checked = b.splitRails;
    split.onchange = () =>
      commit(() => {
        b.splitRails = split.checked;
        inspectNet();
      });
    field(box, "Split power rails at midpoint", split);
    box.append(
      makeButton("Remove breadboard", () =>
        commit(() => {
          sim.workbench.breadboards = sim.workbench.breadboards.filter(
            (x) => x.id !== b.id
          );
          sim.workbench.wires = sim.workbench.wires.filter(
            (w) => !w.a.startsWith(b.id + ":") && !w.b.startsWith(b.id + ":")
          );
          sim.workbench.parts.forEach((p) => {
            for (const [t, h] of Object.entries(p.holes || {}))
              if (h.startsWith(b.id + ":")) delete p.holes[t];
          });
          drawBench();
        })
      )
    );
    return;
  }
  if (!p) return;
  box.append(document.createTextNode(p.type + " · " + p.id));
  if (p.type === "Resistor" || p.type === "Battery") {
    const input = document.createElement("input");
    input.type = "number";
    input.min = p.type === "Resistor" ? 1 : 0;
    input.value = p.type === "Resistor" ? p.ohms || 220 : p.voltage || 5;
    input.oninput = () =>
      commit(() => {
        p[p.type === "Resistor" ? "ohms" : "voltage"] = Number(input.value);
        inspectNet();
      });
    field(box, p.type === "Resistor" ? "Resistance Ω" : "Voltage V", input);
  }
  if (p.type === "HC-SR04") {
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = p.levelShift;
    input.onchange = () =>
      commit(() => {
        p.levelShift = input.checked;
        inspectNet();
      });
    field(box, "Echo level divider installed", input);
  }
  if (["BH1750", "ADXL345"].includes(p.type)) {
    const input = document.createElement("input");
    input.value = p.address || (p.type === "BH1750" ? "0x23" : "0x53");
    input.onchange = () =>
      commit(() => {
        p.address = input.value;
        inspectNet();
      });
    field(box, "I²C address", input);
  }
  if (p.type === "Button")
    box.append(
      makeButton(p.pressed ? "Release button" : "Press button", () =>
        commit(() => {
          p.pressed = !p.pressed;
          partProperties();
          inspectNet();
        })
      )
    );
  box.append(
    makeButton("Lift from breadboard", () =>
      commit(() => {
        p.holes = {};
        drawBench();
      })
    )
  );
}
function inspectNet() {
  const model = net(),
    host = $("#benchErrors");
  if (!host) return;
  host.replaceChildren();
  (model.errors.length
    ? model.errors
    : [{ message: "No modeled electrical conflicts" }]
  ).forEach((err) => {
    const b = makeButton(err.message, () => {
      const a = [...document.querySelectorAll("[data-terminal]")].find(
        (e) => e.dataset.terminal === err.anchor
      );
      a?.scrollIntoView({ block: "nearest", inline: "nearest" });
      document
        .querySelectorAll(".terminal.error-focus")
        .forEach((e) => e.classList.remove("error-focus"));
      a?.classList.add("error-focus");
      $("#netInspection").textContent =
        err.anchor +
        " · correct pin, supply, or remove the highlighted connection";
    });
    b.className = "validation-error";
    if (err.anchor) host.append(b);
    else {
      const status = document.createElement("p");
      status.textContent = err.message;
      status.setAttribute("role", "status");
      host.append(status);
    }
  });
  document.querySelectorAll("[data-hole]").forEach((e) => {
    e.classList.toggle("hole-connected", model.connected(e.dataset.terminal));
    e.title =
      e.dataset.terminal +
      " · " +
      model.level(e.dataset.terminal).join("/") +
      " V";
  });
  for (const p of sim.workbench.parts.filter((p) => p.type === "LED")) {
    const lamp = document.querySelector(`[data-component="${p.id}"] .led-lamp`);
    const resistors = sim.workbench.parts.filter((p) => p.type === "Resistor");
    const on = resistors.some((r) => {
      const va = model.level(r.id + ":A"),
        vb = model.level(r.id + ":B");
      return (
        ((va.some((v) => v > 1.8) && model.same(r.id + ":B", p.id + ":A")) ||
          (vb.some((v) => v > 1.8) && model.same(r.id + ":A", p.id + ":A"))) &&
        model.level(p.id + ":K").includes(0)
      );
    });
    lamp?.classList.toggle("on", on);
  }
  updateBoardPinStyles();
}
function loadSampleCircuit() {
  commit(() => {
    sim.modules = [
      ...new Set([
        ...sim.modules,
        "HC-SR04",
        "SG90",
        "NEO-6M",
        "Resistor",
        "LED",
      ]),
    ];
    bench();
    sim.workbench.wires = [];
    sim.workbench.parts.forEach((p) => (p.holes = {}));
    const p = (t) => sim.workbench.parts.find((p) => p.type === t).id,
      add = (a, b) =>
        sim.workbench.wires.push({
          id: "wire" + sim.workbench.next++,
          a,
          b,
          color: "#b5ff00",
          route: "curve",
        });
    const pins = H.boards[sim.board].pins.filter(
      (n) =>
        !H.boards[sim.board].input.includes(n) &&
        !H.boards[sim.board].reserved.includes(n)
    );
    for (const t of ["HC-SR04", "SG90", "NEO-6M"]) {
      add("board:" + (t === "NEO-6M" ? "3V3" : "5V"), p(t) + ":VCC");
      add("board:GND", p(t) + ":GND");
    }
    add("board:" + pins[0], p("HC-SR04") + ":TRIG");
    add("board:" + pins[1], p("HC-SR04") + ":ECHO");
    add("board:" + pins[2], p("SG90") + ":PWM");
    add("board:" + pins[3], p("NEO-6M") + ":TX");
    add("board:" + pins[4], p("NEO-6M") + ":RX");
    add("board:3V3", p("Resistor") + ":A");
    add(p("Resistor") + ":B", p("LED") + ":A");
    add("board:GND", p("LED") + ":K");
    sim.workbench.parts.find((p) => p.type === "HC-SR04").levelShift = true;
    sim.wires = [
      { module: "HC-SR04", pin: pins[1], rail: 5, shift: true },
      { module: "SG90", pin: pins[2], rail: 5 },
      { module: "NEO-6M", pin: pins[3], rail: 3.3 },
    ];
    sim.breadboard.jumpers = [];
    sim.physicalLinks = [];
    drawBench();
  });
}
function boardSVG(name, back) {
  const b = H.boards[name],
    cam = name === "ESP32-CAM",
    s3 = name.includes("S3");
  return `<svg class="detailed-pcb" viewBox="0 0 180 260" role="img" aria-label="${name} ${
    back ? "back" : "front"
  } conceptual PCB"><rect x="20" y="7" width="140" height="245" rx="9" fill="${
    back ? "#143629" : "#172e25"
  }" stroke="#809b75" stroke-width="2"/>${Array.from(
    { length: 15 },
    (_, i) =>
      `<rect x="25" y="${
        18 + i * 15
      }" width="9" height="8" fill="#c4b47c"/><rect x="146" y="${
        18 + i * 15
      }" width="9" height="8" fill="#c4b47c"/>`
  ).join("")}${
    back
      ? '<path d="M45 30H120V90H70V160H130V225M52 45V210H105V120H140" stroke="#527b49" stroke-width="3" fill="none"/><text x="90" y="125" text-anchor="middle" fill="#d9e1cd" font-size="12">PCB BACK</text>'
      : `<rect x="48" y="35" width="85" height="105" rx="3" fill="#9caaa5"/><path d="M54 42h65v10H65v10h54v10H65" stroke="#28332e" stroke-width="4" fill="none"/><rect x="66" y="92" width="50" height="35" fill="#202624"/><text x="90" y="113" text-anchor="middle" fill="white" font-size="9">${
          s3 ? "ESP32-S3" : "ESP32"
        }</text>${
          cam
            ? '<circle cx="90" cy="174" r="27" fill="#202426" stroke="#7d8980"/><circle cx="90" cy="174" r="15" fill="#111e2a"/>'
            : '<rect x="75" y="225" width="30" height="28" rx="3" fill="#adb5b0"/><rect x="52" y="164" width="24" height="17" fill="#111"/><rect x="105" y="164" width="24" height="17" fill="#111"/>'
        }`
  }<text x="90" y="215" text-anchor="middle" fill="#b5ff00" font-size="10">ParanodE · ${
    back ? "BACK" : "FRONT"
  }</text></svg>`;
}
function renderBoardManager() {
  const l = $("#left5"),
    s = $("#stage5"),
    r = $("#right5");
  l.innerHTML =
    '<h3>Board library</h3><input id="boardSearch" placeholder="Search boards"><label>Family</label><select id="boardFamily"><option>All families</option><option>ESP32</option><option>ESP32-S3</option></select><div id="boardCards"></div>';
  s.innerHTML =
    '<div class="board-view-toolbar"><button id="pcbSide">Front / back</button><button id="compareBoards">Compare boards</button></div><div id="boardPCB"></div><div id="boardPinout" class="pinout-grid"></div><div id="boardCompare" hidden></div>';
  r.innerHTML =
    '<h3>Board specifications</h3><div id="boardSpecs"></div><h3>Pin inspector</h3><div id="pinDetails">Choose a GPIO to inspect allocation.</div><h3>Resource map</h3><div id="resourceMap"></div>';
  function cards() {
    const host = $("#boardCards");
    host.replaceChildren();
    Object.entries(H.boards)
      .filter(
        ([name]) =>
          name.toLowerCase().includes($("#boardSearch").value.toLowerCase()) &&
          ($("#boardFamily").value === "All families" ||
            ($("#boardFamily").value === "ESP32-S3"
              ? name.includes("S3")
              : !name.includes("S3")))
      )
      .forEach(([name, b]) => {
        const c = document.createElement("button");
        c.className =
          "professional-board-card" + (sim.board === name ? " active" : "");
        c.innerHTML =
          boardSVG(name, false) +
          "<strong>" +
          name +
          "</strong><small>" +
          b.chip +
          "</small>";
        c.onclick = () =>
          commit(() => {
            sim.board = name;
            data.board = name;
            Object.assign(profiles[name], {
              pins: b.pins,
              input: b.input,
              adc: b.adc,
            });
            cards();
            detail();
            if ($("#benchCanvas")) drawBench();
            syncContext();
          });
        host.append(c);
      });
  }
  function detail() {
    const b = H.boards[sim.board];
    $("#boardPCB").innerHTML = boardSVG(sim.board, sim.boardBack);
    $("#boardSpecs").replaceChildren();
    for (const [label, value] of [
      ["Chip", b.chip],
      ["CPU", b.cpu],
      ["Flash", b.flash],
      ["RAM", b.ram],
      ["GPIO logic", "3.3 V"],
      ["Interfaces", "GPIO · ADC · PWM · I²C · SPI · UART"],
    ]) {
      const row = document.createElement("div");
      row.className = "row";
      row.textContent = label + ": " + value;
      $("#boardSpecs").append(row);
    }
    const note = document.createElement("p");
    note.textContent = b.note;
    $("#boardSpecs").append(note);
    $("#boardPinout").replaceChildren();
    [...new Set([...b.pins, ...b.reserved])].forEach((pin) => {
      const button = makeButton("GPIO " + pin, () => {
        const alloc = net().used.get(pin) || [];
        $("#pinDetails").textContent = `GPIO ${pin} · ${
          b.reserved.includes(pin)
            ? "RESERVED"
            : b.input.includes(pin)
            ? "INPUT ONLY"
            : "GPIO / PWM / serial matrix"
        }${b.adc.includes(pin) ? " / ADC" : ""}${
          b.strapping.includes(pin) ? " / BOOT STRAPPING" : ""
        } · ${
          alloc.map((a) => a.type + " " + a.terminal).join(", ") || "Available"
        } · 3.3 V`;
      });
      button.dataset.boardPin = pin;
      $("#boardPinout").append(button);
    });
    updateBoardPinStyles();
  }
  $("#boardSearch").oninput = cards;
  $("#boardFamily").onchange = cards;
  $("#pcbSide").onclick = () =>
    commit(() => {
      sim.boardBack = !sim.boardBack;
      detail();
    });
  $("#compareBoards").onclick = () => {
    const box = $("#boardCompare");
    box.hidden = !box.hidden;
    if (!box.hidden) {
      box.replaceChildren();
      Object.entries(H.boards).forEach(([name, b]) => {
        const p = document.createElement("p");
        p.textContent = name + " · " + b.cpu + " · " + b.flash + " · " + b.ram;
        box.append(p);
      });
    }
  };
  cards();
  detail();
}
function updateBoardPinStyles() {
  if (!$("#boardPinout")) return;
  const model = net(),
    b = H.boards[sim.board];
  document.querySelectorAll("[data-board-pin]").forEach((el) => {
    const pin = Number(el.dataset.boardPin);
    el.classList.toggle("pin-occupied", model.used.has(pin));
    el.classList.toggle("pin-reserved", b.reserved.includes(pin));
    el.classList.toggle(
      "pin-incompatible",
      model.errors.some((e) => e.anchor === "board:" + pin)
    );
    el.title =
      model.errors
        .filter((e) => e.anchor === "board:" + pin)
        .map((e) => e.message)
        .join("; ") || (model.used.has(pin) ? "Occupied" : "Available");
  });
  const host = $("#resourceMap");
  if (host) {
    host.replaceChildren();
    for (const [pin, alloc] of model.used) {
      const p = document.createElement("p");
      p.textContent =
        "IO" +
        pin +
        " → " +
        alloc.map((a) => a.type + " " + a.terminal).join(" / ");
      host.append(p);
    }
  }
}
const oldValidation = validate;
validate = function () {
  const v = oldValidation();
  if (sim.workbench.wires.length)
    v.errors.push(...net().errors.map((e) => e.message));
  return v;
};
const oldReady = pipelineReady;
pipelineReady = function () {
  if (!sim.workbench.wires.length) return oldReady();
  const model = net();
  if (model.errors.length) return false;
  const needed = new Set();
  for (const n of sim.graph.nodes) {
    const p = n.props || {};
    if (p.signal === "distance") needed.add("HC-SR04");
    if (["gpsInside", "gpsLatitude", "gpsLongitude"].includes(p.signal))
      needed.add("NEO-6M");
    if (p.target === "servo") needed.add("SG90");
    if (p.target === "relay") needed.add("Relay");
    if (p.target === "led") needed.add("LED");
  }
  return [...needed].every((type) => {
    const p = sim.workbench.parts.find((p) => p.type === type);
    if (!p) return false;
    const terms = H.terminals[type];
    return Object.entries(terms)
      .filter(
        ([, k]) =>
          !["GPIO_IN", "CONTACT", "PASSIVE", "ANODE", "CATHODE"].includes(k)
      )
      .every(([t, k]) =>
        k === "GND"
          ? model.level(p.id + ":" + t).includes(0)
          : k === "5V"
          ? model.level(p.id + ":" + t).includes(5)
          : k === "3V3"
          ? model.level(p.id + ":" + t).includes(3.3)
          : model.gpioFor(p.id + ":" + t).length > 0
      );
  });
};
const previousProjectLoad = loadProject;
loadProject = function (v) {
  const copy = E.clone(v);
  copy.data.sim.workbench = copy.data.sim.workbench || {
    parts: [],
    breadboards: [],
    wires: [],
    zoom: 1,
    color: "#b5ff00",
    next: 100,
  };
  copy.data.sim.actionPolicy = copy.data.sim.actionPolicy || "priority";
  previousProjectLoad(copy);
  bench();
};
document.addEventListener("projectchange", () => {
  if ($("#benchCanvas")) inspectNet();
  updateBoardPinStyles();
});
// Replace only the two upgraded studios; the preferred Scenario composition is untouched.
for (const i of [2, 5])
  if ($("#w" + i)) {
    renderHardwareStudio(i);
    studioFixes(i);
  }
const drawBeforeWorkbench = drawHardware;
drawHardware = function () {
  if ($("#benchCanvas")) drawBench();
  else drawBeforeWorkbench();
};
const validationBeforeWorkbench = validate;
validate = function () {
  if (!sim.workbench.wires.length) return validationBeforeWorkbench();
  const model = net(),
    load = sim.workbench.parts.reduce(
      (s, p) => s + (catalog.find((m) => m[0] === p.type)?.[3] || 0),
      0
    ),
    errors = model.errors.map((e) => e.message);
  if (load > sim.budget)
    errors.push(`Power overload: ${load} mA exceeds ${sim.budget} mA`);
  return { errors, load };
};
const historyTools = document.createElement("div");
historyTools.className = "workspace-actions global-history";
historyTools.append($("#undoSim"), $("#redoSim"));
$("header").insertBefore(historyTools, $("header .spacer"));
if ($("#w3")) {
  renderHardwareStudio(3);
  studioFixes(3);
}
const hardwarePaint = paint;
paint = function () {
  hardwarePaint();
  const metrics = document.querySelectorAll("#right1 .metric");
  if (metrics.length >= 2) {
    metrics[0].textContent = sim.gps.lat.toFixed(5);
    metrics[1].textContent = sim.gps.lon.toFixed(5);
  }
  document.querySelectorAll("#realModules .card").forEach((c) => {
    const seen = new Set();
    for (const p of c.querySelectorAll("p")) {
      if (seen.has(p.textContent)) p.remove();
      else seen.add(p.textContent);
    }
  });
};
let cachedTopology = "",
  cachedNet = null;
net = function () {
  const p = bench();
  const key = JSON.stringify({
    board: p.board,
    parts: p.parts.map(({ x, y, ...electrical }) => electrical),
    breadboards: p.breadboards.map(({ x, y, ...electrical }) => electrical),
    wires: p.wires,
  });
  if (key !== cachedTopology) {
    cachedTopology = key;
    cachedNet = H.createNet(p);
  }
  return cachedNet;
};
const accessibleWires = drawBenchWires;
drawBenchWires = function () {
  accessibleWires();
  $("#benchWires")
    ?.querySelectorAll("path[data-wire]")
    .forEach((p) => {
      if (p.dataset.wire === "placement") return;
      p.setAttribute("tabindex", "0");
      p.setAttribute("role", "button");
      p.setAttribute("aria-label", "Select wire " + p.dataset.wire);
      p.onkeydown = (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          p.onclick(e);
        }
      };
    });
};
if ($("#benchCanvas")) drawBenchWires();
function modeledPower() {
  const model = net();
  return sim.workbench.parts.reduce((sum, p) => {
    const types = H.terminals[p.type],
      vcc = types?.VCC;
    if (!vcc || !model.level(p.id + ":VCC").some((v) => v > 0)) return sum;
    return sum + (catalog.find((m) => m[0] === p.type)?.[3] || 0);
  }, 0);
}
const inspectPowerBase = inspectNet;
inspectNet = function () {
  inspectPowerBase();
  const host = $("#benchErrors");
  if (!host) return;
  const current = modeledPower();
  const p = document.createElement("p");
  p.textContent = `Modeled peak load: ${current} / ${sim.budget} mA`;
  p.style.color = current > sim.budget ? "#ffad70" : "#b5ff00";
  host.append(p);
  if (current > sim.budget) {
    const b = makeButton(
      "Power overload — increase supply budget or disconnect loads",
      () => $("#supplyBudget")?.focus()
    );
    b.className = "validation-error";
    host.append(b);
  }
};
const renderPowerBench = renderWorkbench;
renderWorkbench = function () {
  renderPowerBench();
  const input = document.createElement("input");
  input.id = "supplyBudget";
  input.type = "number";
  input.min = 1;
  input.value = sim.budget;
  input.oninput = () =>
    commit(() => {
      sim.budget = Math.max(1, Number(input.value) || 1);
      inspectNet();
    });
  field($("#right2"), "Supply current budget (mA)", input);
};
const readyPowerBase = pipelineReady;
pipelineReady = function () {
  return readyPowerBase() && modeledPower() <= sim.budget;
};
if ($("#benchCanvas")) {
  renderWorkbench();
  studioFixes(2);
}
updateSimulation();
