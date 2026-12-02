sim.breadboardUX = sim.breadboardUX || { mode: "beginner", collapsed: false };
let hoverTimer = null,
  spacePan = false;
function addBenchPart(type) {
  if (!H.terminals[type]) return toast("No terminal model for " + type);
  commit(() => {
    if (!sim.modules.includes(type)) sim.modules.push(type);
    sim.workbench.parts.push({
      id: "component" + sim.workbench.next++,
      type,
      x: 340 + (sim.workbench.parts.length % 3) * 215,
      y: 30 + Math.floor(sim.workbench.parts.length / 3) * 240,
      ...(type === "Resistor" ? { ohms: 220 } : {}),
    });
    drawBench();
  });
}
function removeBenchPart() {
  const p = sim.workbench.parts.find((p) => p.id === selectedPart);
  if (!p) return toast("Select a component first");
  commit(() => {
    sim.workbench.parts = sim.workbench.parts.filter((x) => x.id !== p.id);
    sim.workbench.wires = sim.workbench.wires.filter(
      (w) => !w.a.startsWith(p.id + ":") && !w.b.startsWith(p.id + ":")
    );
    if (!sim.workbench.parts.some((x) => x.type === p.type))
      sim.modules = sim.modules.filter((t) => t !== p.type);
    selectedPart = null;
    drawBench();
    $("#partProperties").textContent =
      "Component deleted; check circuit equivalence.";
  });
}
function duplicateBenchPart() {
  const p = sim.workbench.parts.find((p) => p.id === selectedPart);
  if (!p) return toast("Select a component first");
  commit(() => {
    const copy = E.clone(p);
    copy.id = "component" + sim.workbench.next++;
    copy.x += 35;
    copy.y += 35;
    copy.holes = {};
    copy.placement = null;
    sim.workbench.parts.push(copy);
    selectedPart = copy.id;
    drawBench();
    partProperties();
  });
}
function rotateBenchPart() {
  const p = sim.workbench.parts.find((p) => p.id === selectedPart);
  if (!p) return toast("Select a component first");
  if (p.placement) {
    toast(
      "Lift the mounted component before rotating; no lead connections were changed"
    );
    return;
  }
  commit(() => {
    p.rotation = ((p.rotation || 0) + 90) % 360;
    drawBench();
  });
}
function fitBreadboard() {
  const c = $("#benchCanvas"),
    v = $("#benchViewport");
  if (!c || !v) return;
  const z = Math.max(
    0.4,
    Math.min(
      1.5,
      Math.min(v.clientWidth / c.offsetWidth, v.clientHeight / c.offsetHeight) *
        0.94
    )
  );
  sim.workbench.zoom = z;
  c.style.zoom = z;
  $("#benchZoom").value = z;
  v.scrollTo(0, 0);
  drawBenchWires();
  persistSim();
  drawMinimap();
}
function annotateBreadboards() {
  document.querySelectorAll(".real-breadboard").forEach((board) => {
    if (board.querySelector(".bread-row-numbers")) return;
    const id = board.dataset.breadboard,
      b = sim.workbench.breadboards.find((b) => b.id === id);
    if (!b) return;
    const numbers = document.createElement("div");
    numbers.className = "bread-row-numbers";
    numbers.style.gridTemplateColumns = `repeat(${b.rows},15px)`;
    for (let n = 1; n <= b.rows; n++) {
      const s = document.createElement("span");
      s.textContent = n;
      numbers.append(s);
    }
    board.insertBefore(numbers, board.querySelector(".bread-bank"));
    board.querySelectorAll(".bread-bank").forEach((bank, index) => {
      const legend = document.createElement("div");
      legend.className = "bread-column-legend";
      legend.textContent = index === 0 ? "A  B  C  D  E" : "F  G  H  I  J";
      bank.before(legend);
    });
    board.querySelectorAll("[data-hole]").forEach((hole) => {
      const a = hole.dataset.terminal,
        m = a.match(/:([ab])(\d+):(\d)$/);
      const rail = a.match(/:rail([+-]):(\d+)$/);
      hole.setAttribute(
        "aria-label",
        m
          ? `${id} row ${m[2]} ${String.fromCharCode(
              (m[1] === "a" ? 65 : 70) + Number(m[3])
            )}`
          : `${id} ${rail?.[1] === "+" ? "positive" : "negative"} rail ${
              rail?.[2]
            }`
      );
    });
  });
  document.querySelectorAll(".bench-part[data-component]").forEach((el) => {
    const p = sim.workbench.parts.find((p) => p.id === el.dataset.component);
    if (p) {
      const svg = el.querySelector("svg");
      if (svg) svg.style.transform = `rotate(${p.rotation || 0}deg)`;
      el.querySelectorAll(".terminal").forEach((pin) => {
        pin.classList.toggle(
          "positive-pin",
          /:(VCC|A|\+)$/.test(pin.dataset.terminal)
        );
        pin.classList.toggle(
          "ground-pin",
          /:(GND|K|-)$/.test(pin.dataset.terminal)
        );
      });
    }
  });
}
function drawMinimap() {
  const svg = $("#breadMinimap"),
    c = $("#benchCanvas"),
    v = $("#benchViewport");
  if (!svg || !c || !v) return;
  svg.replaceChildren();
  const w = c.offsetWidth,
    h = c.offsetHeight;
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  for (const el of c.querySelectorAll(".bench-part,.real-breadboard")) {
    if (el.style.visibility === "hidden") continue;
    const rect = document.createElementNS(svg.namespaceURI, "rect");
    rect.setAttribute("x", el.offsetLeft);
    rect.setAttribute("y", el.offsetTop);
    rect.setAttribute("width", el.offsetWidth);
    rect.setAttribute("height", el.offsetHeight);
    rect.setAttribute(
      "fill",
      el.classList.contains("real-breadboard") ? "#abb49c" : "#729442"
    );
    svg.append(rect);
  }
  const rect = document.createElementNS(svg.namespaceURI, "rect"),
    z = sim.workbench.zoom;
  rect.setAttribute("x", v.scrollLeft / z);
  rect.setAttribute("y", v.scrollTop / z);
  rect.setAttribute("width", v.clientWidth / z);
  rect.setAttribute("height", v.clientHeight / z);
  rect.setAttribute("fill", "none");
  rect.setAttribute("stroke", "#b5ff00");
  rect.setAttribute("stroke-width", "8");
  svg.append(rect);
}
function installBreadboardUX() {
  if (!$("#w2") || $("#breadUXTools")) return;
  const l = $("#left2"),
    r = $("#right2"),
    s = $("#stage2");
  $("#w2 .titlebar strong").textContent = "ParanodE / Breadboard Studio";
  const tools = document.createElement("div");
  tools.id = "breadUXTools";
  tools.className = "bread-ux-tools";
  const mode = document.createElement("select");
  mode.id = "breadMode";
  mode.setAttribute("aria-label", "Breadboard interaction mode");
  mode.innerHTML =
    '<option value="beginner">Beginner</option><option value="engineering">Engineering</option><option value="auto">Auto Layout</option>';
  mode.value = sim.breadboardUX.mode;
  mode.onchange = () => {
    sim.breadboardUX.mode = mode.value;
    $("#breadHelp").textContent =
      mode.value === "beginner"
        ? "1 Add a board · 2 Place parts · 3 Click two compatible pins · 4 Validate · 5 Guided Build"
        : mode.value === "auto"
        ? "Generate only from supported footprints; equivalence and body clearance must pass."
        : "Electrical edits are unrestricted and immediately validated. No topology changes are silently accepted.";
    if (mode.value === "auto") $("#layoutRows")?.focus();
    persistSim();
  };
  tools.append(
    mode,
    makeButton("Fit", fitBreadboard),
    makeButton("Rotate R", rotateBenchPart),
    makeButton("Duplicate Ctrl+D", duplicateBenchPart),
    makeButton("Delete", removeBenchPart),
    makeButton("Guidance", () => viewWindow("Guided Build")),
    makeButton("Library", () => l.classList.toggle("hidden")),
    makeButton("Inspector", () => r.classList.toggle("hidden"))
  );
  s.prepend(tools);
  const help = document.createElement("p");
  help.id = "breadHelp";
  help.className = "bread-help";
  help.textContent =
    "1 Add a breadboard · 2 Place parts · 3 Connect pins · 4 Check errors. Hover a hole to inspect its connected group.";
  tools.after(help);
  const library = $("#partCatalog"),
    search = $("#partSearch");
  function list() {
    library.replaceChildren();
    Object.keys(H.terminals)
      .filter((t) => t.toLowerCase().includes(search.value.toLowerCase()))
      .forEach((type) => {
        const b = makeButton(
          type + " " + (FP.library[type] ? "· physical" : "· external"),
          () => addBenchPart(type)
        );
        b.draggable = true;
        b.ondragstart = (e) =>
          e.dataTransfer.setData("application/paranode-component", type);
        b.title = FP.library[type]
          ? FP.library[type].name
          : "Terminal model available; automatic physical placement requires a verified footprint";
        library.append(b);
      });
  }
  search.placeholder = "Search all components…";
  search.oninput = list;
  list();
  $("#breadMeasurements")?.remove();
  const bottom = document.createElement("div");
  bottom.id = "breadMeasurements";
  bottom.className = "bread-measurements";
  bottom.innerHTML =
    '<span class="badge">SIMULATION</span><span id="breadMeasurementText">Hover a terminal for connectivity and voltage</span><button id="breadSolve">Run numerical analysis</button><button id="breadValidate">Validate circuit</button>';
  $("#w2 .footnote").before(bottom);
  $("#breadSolve").onclick = () => {
    viewWindow("Electronics");
    runElectrical();
  };
  $("#breadValidate").onclick = () => {
    inspectNet();
    const errors = net().errors,
      geometry = FP.validateGeometry(bench());
    $("#breadMeasurementText").textContent =
      errors.length || !geometry.ok
        ? [...errors.map((e) => e.message), ...geometry.errors].join("; ")
        : "PASS · modeled electrical connections and placed geometry valid";
  };
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.id = "breadMinimap";
  svg.setAttribute("aria-label", "Canvas minimap");
  svg.onclick = (e) => {
    const rect = svg.getBoundingClientRect(),
      v = $("#benchViewport"),
      c = $("#benchCanvas"),
      z = sim.workbench.zoom;
    v.scrollTo(
      ((e.clientX - rect.left) / rect.width) * c.offsetWidth * z -
        v.clientWidth / 2,
      ((e.clientY - rect.top) / rect.height) * c.offsetHeight * z -
        v.clientHeight / 2
    );
  };
  s.append(svg);
  $("#breadTooltip")?.remove();
  const tooltip = document.createElement("div");
  tooltip.id = "breadTooltip";
  tooltip.hidden = true;
  document.body.append(tooltip);
  const vp = $("#benchViewport");
  vp.addEventListener("scroll", drawMinimap);
  vp.addEventListener("pointerover", (e) => {
    const a = e.target.closest("[data-terminal]");
    if (!a) return;
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(() => {
      const model = net(),
        id = a.dataset.terminal;
      vp.querySelectorAll("[data-terminal]").forEach((b) =>
        b.classList.toggle("net-hover", model.same(id, b.dataset.terminal))
      );
      const v = model.level(id);
      const voltage = electricalResult
        ? (() => {
            try {
              const key = extractElectrical().ids.get(id);
              return electricalResult.trace.at(-1).voltages[key];
            } catch {
              return undefined;
            }
          })()
        : undefined;
      const text =
        id +
        " · " +
        (voltage !== undefined
          ? voltage.toPrecision(5) + " V (solved)"
          : v.length
          ? v.join("/") + " V rail"
          : "voltage not solved") +
        " · " +
        (model.connected(id) ? "Connected" : "Open");
      tooltip.textContent = text;
      tooltip.style.left = Math.min(innerWidth - 330, e.clientX + 14) + "px";
      tooltip.style.top = Math.min(innerHeight - 70, e.clientY + 14) + "px";
      tooltip.hidden = false;
      $("#breadMeasurementText").textContent = text;
    }, 90);
  });
  vp.addEventListener("pointerout", (e) => {
    if (e.target.closest("[data-terminal]")) {
      clearTimeout(hoverTimer);
      tooltip.hidden = true;
      vp.querySelectorAll(".net-hover").forEach((e) =>
        e.classList.remove("net-hover")
      );
    }
  });
  vp.addEventListener("click", (e) => {
    const a = e.target.closest("[data-terminal]");
    if (!a) return;
    const active = typeof pendingPin === "string" ? pendingPin : null;
    vp.querySelectorAll("[data-terminal]").forEach((b) => {
      b.classList.remove("compatible-terminal", "incompatible-terminal");
      if (!active || b === a) return;
      const levelsA = net().level(active),
        levelsB = net().level(b.dataset.terminal);
      b.classList.add(
        levelsA.length &&
          levelsB.length &&
          levelsA.some((v) => !levelsB.includes(v))
          ? "incompatible-terminal"
          : "compatible-terminal"
      );
    });
  });
  vp.addEventListener("contextmenu", (e) => {
    const part = e.target.closest("[data-component]"),
      body = e.target.closest(".footprint-body");
    if (!part && !body) return;
    e.preventDefault();
    if (part) selectedPart = part.dataset.component;
    else {
      const index = [...vp.querySelectorAll(".footprint-body")].indexOf(body);
      selectedPart = sim.workbench.parts.filter((p) => p.placement)[index]?.id;
    }
    document.querySelector("#breadContext")?.remove();
    const menu = document.createElement("div");
    menu.id = "breadContext";
    menu.style.left = Math.min(innerWidth - 190, e.clientX) + "px";
    menu.style.top = Math.min(innerHeight - 150, e.clientY) + "px";
    for (const [name, fn] of [
      ["Inspect", partProperties],
      ["Rotate", rotateBenchPart],
      ["Duplicate", duplicateBenchPart],
      ["Delete", removeBenchPart],
    ])
      menu.append(
        makeButton(name, () => {
          menu.remove();
          fn();
        })
      );
    document.body.append(menu);
  });
  annotateBreadboards();
  drawMinimap();
}
const uxDraw = drawBench;
drawBench = function () {
  uxDraw();
  annotateBreadboards();
  drawMinimap();
};
const uxWires = drawBenchWires;
drawBenchWires = function () {
  uxWires();
  annotateBreadboards();
  drawMinimap();
};
const uxWorkbench = renderWorkbench;
renderWorkbench = function () {
  uxWorkbench();
  installBreadboardUX();
};
document.addEventListener("keydown", (e) => {
  if (e.target.matches("input,textarea,select") || !$("#benchCanvas")) return;
  if (e.key === "Escape") {
    $("#breadContext")?.remove();
    pendingPin = null;
    return;
  }
  if (e.key === "Delete") {
    e.preventDefault();
    removeBenchPart();
  }
  if (e.key.toLowerCase() === "r" && !e.ctrlKey) rotateBenchPart();
  if (e.key.toLowerCase() === "f" && !e.ctrlKey) fitBreadboard();
  if (e.ctrlKey && e.key.toLowerCase() === "d") {
    e.preventDefault();
    duplicateBenchPart();
  }
});
document.addEventListener("click", (e) => {
  if (!e.target.closest("#breadContext")) $("#breadContext")?.remove();
});
installBreadboardUX();
function snapPart(part, x, y) {
  const fp = FP.library[part.type];
  if (!fp)
    return {
      ok: false,
      message:
        "External component: verified footprint required for hole placement",
    };
  const holes = [...document.querySelectorAll("[data-hole]")]
      .map((el) => {
        const r = el.getBoundingClientRect();
        return {
          el,
          d: Math.hypot(r.left + r.width / 2 - x, r.top + r.height / 2 - y),
        };
      })
      .sort((a, b) => a.d - b.d),
    near = holes[0],
    match = near?.el.dataset.terminal.match(/^([^:]+):([ab])(\d+):(\d)$/);
  if (!match || near.d > 32)
    return { ok: false, message: "No hole within magnetic snap distance" };
  const candidate = E.clone(bench()),
    p = candidate.parts.find((p) => p.id === part.id),
    row = Number(match[3]),
    col = Number(match[4]);
  p.holes = Object.fromEntries(
    Object.entries(fp.pins).map(([t, offset]) => [
      t,
      `${match[1]}:${match[2]}${row + Math.round(offset[0] / FP.pitch)}:${
        col + Math.round(offset[1] / FP.pitch)
      }`,
    ])
  );
  p.placement = {
    board: match[1],
    bank: match[2],
    startRow: row,
    rotation: 0,
    footprint: fp.name,
    clearance: 0.5,
  };
  const g = FP.validateGeometry(candidate);
  if (!g.ok) return { ok: false, message: g.errors.join("; ") };
  if (part.placement && !CV.equivalent(bench(), candidate))
    return {
      ok: false,
      message: "Move changes topology; lift/reconnect explicitly first",
    };
  part.holes = p.holes;
  part.placement = p.placement;
  return {
    ok: true,
    message: "Snapped · exact " + FP.pitch + " mm grid; geometry checked",
  };
}
const draggableBeforeUX = placeDraggable;
placeDraggable = function (el, item) {
  if (!item.type) return draggableBeforeUX(el, item);
  const h = el.querySelector("h3");
  h.tabIndex = 0;
  h.onpointerdown = (e) => {
    e.preventDefault();
    const original = { x: item.x, y: item.y },
      z = sim.workbench.zoom,
      x = e.clientX,
      y = e.clientY;
    h.setPointerCapture(e.pointerId);
    h.onpointermove = (v) => {
      item.x = Math.max(0, original.x + (v.clientX - x) / z);
      item.y = Math.max(0, original.y + (v.clientY - y) / z);
      el.style.left = item.x + "px";
      el.style.top = item.y + "px";
      drawBenchWires();
    };
    h.onpointerup = (v) => {
      h.onpointermove = null;
      const result = snapPart(item, v.clientX, v.clientY);
      toast(result.message);
      drawBench();
      collect();
      persistSim();
      updateSimulation();
    };
  };
  h.onkeydown = (e) => {
    const delta = {
      ArrowLeft: [-10, 0],
      ArrowRight: [10, 0],
      ArrowUp: [0, -10],
      ArrowDown: [0, 10],
    }[e.key];
    if (delta) {
      e.preventDefault();
      commit(() => {
        item.x = Math.max(0, item.x + delta[0]);
        item.y = Math.max(0, item.y + delta[1]);
        drawBench();
      });
    }
  };
};
const rotateExternal = rotateBenchPart;
rotateBenchPart = function () {
  const p = sim.workbench.parts.find((p) => p.id === selectedPart);
  if (!p?.placement) return rotateExternal();
  const entries = Object.entries(p.holes);
  if (entries.length !== 2)
    return toast("This footprint does not support mounted rotation");
  const candidate = E.clone(bench()),
    part = candidate.parts.find((x) => x.id === p.id),
    a = entries[0][1],
    b = entries[1][1],
    swap = (x) => (x === a ? b : x === b ? a : x);
  part.holes = Object.fromEntries(entries.map(([t, h]) => [t, swap(h)]));
  part.placement.rotation = part.placement.rotation === 180 ? 0 : 180;
  candidate.wires = candidate.wires.map((w) => ({
    ...w,
    a: swap(w.a),
    b: swap(w.b),
  }));
  const g = FP.validateGeometry(candidate);
  if (!g.ok || !CV.equivalent(bench(), candidate))
    return toast("Rotation rejected: collision or netlist change");
  commit(() => {
    p.holes = part.holes;
    p.placement = part.placement;
    sim.workbench.wires = candidate.wires;
    drawBench();
    partProperties();
  });
};
const installBeforeSnap = installBreadboardUX;
installBreadboardUX = function () {
  installBeforeSnap();
  const s = $("#stage2");
  if (!s || s.dataset.snapDrops) return;
  s.dataset.snapDrops = "true";
  s.addEventListener(
    "drop",
    (e) => {
      const type = e.dataTransfer.getData("application/paranode-component");
      if (!type || !H.terminals[type]) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      commit(() => {
        if (!sim.modules.includes(type)) sim.modules.push(type);
        const c = $("#benchCanvas").getBoundingClientRect(),
          z = sim.workbench.zoom,
          p = {
            id: "component" + sim.workbench.next++,
            type,
            x: Math.max(0, (e.clientX - c.left) / z),
            y: Math.max(0, (e.clientY - c.top) / z),
            holes: {},
            ohms: type === "Resistor" ? 220 : undefined,
          };
        sim.workbench.parts.push(p);
        const result = snapPart(p, e.clientX, e.clientY);
        toast(result.message);
        drawBench();
      });
    },
    true
  );
};
installBreadboardUX();
if ($("#benchCanvas")) drawBench();
function terminalVoltage(id) {
  const values = net().level(id);
  if (values.length) return values;
  const [pid, t] = id.split(":");
  if (pid === "board" && /^\d+$/.test(t)) return [0, 3.3];
  const p = sim.workbench.parts.find((p) => p.id === pid),
    kind = p && H.terminals[p.type]?.[t];
  return kind === "5V"
    ? [5]
    : kind === "3V3"
    ? [3.3]
    : kind === "GND"
    ? [0]
    : [];
}
function guardConnections() {
  const vp = $("#benchViewport");
  if (!vp || vp.dataset.guardInstalled) return;
  vp.dataset.guardInstalled = "true";
  vp.addEventListener(
    "click",
    (e) => {
      const a = e.target.closest("[data-terminal]");
      if (!a || typeof pendingPin !== "string") return;
      const first = terminalVoltage(pendingPin),
        second = terminalVoltage(a.dataset.terminal),
        bad =
          first.length &&
          second.length &&
          !first.some((v) => second.includes(v));
      if (bad && sim.breadboardUX.mode === "beginner") {
        e.stopImmediatePropagation();
        e.stopPropagation();
        toast(
          "Connection blocked: incompatible voltage. Select the correct rail or use Engineering mode."
        );
      }
    },
    true
  );
}
const finalBreadInstall = installBreadboardUX;
installBreadboardUX = function () {
  finalBreadInstall();
  guardConnections();
  $("#breadUXTools")
    ?.querySelectorAll("button")
    .forEach((b) => {
      if (b.textContent.startsWith("Rotate"))
        b.onclick = () => rotateBenchPart();
    });
};
installBreadboardUX();
function compactBreadboard() {
  const w = $("#w2"),
    tools = $("#breadUXTools");
  if (!w || !tools) return;
  w.querySelector(".workflow-help")?.classList.add("hidden");
  if (!$("#breadAdvanced")) {
    const details = document.createElement("details");
    details.id = "breadAdvanced";
    details.innerHTML =
      "<summary>Project, validated layout & examples</summary>";
    const bar = $("#circuitViewTools");
    if (bar) {
      bar.before(details);
      details.append(bar);
      if ($("#footprintResult")) details.append($("#footprintResult"));
    }
  }
  for (const id of ["panMode", "fitBench", "probeMode"])
    if ($("#" + id) && !tools.contains($("#" + id))) tools.append($("#" + id));
  const zoom = $("#benchZoom");
  if (zoom && !tools.contains(zoom)) tools.append(zoom.parentElement);
  const old = $("#stage2 .bench-tools");
  if (old) old.hidden = true;
  const mode = $("#breadMode");
  if (mode && !mode.dataset.compact) {
    mode.dataset.compact = "true";
    mode.addEventListener("change", () => {
      $("#breadAdvanced").open = mode.value === "auto";
    });
  }
  document.querySelectorAll(".bread-column-legend").forEach((el) => {
    const letters = el.textContent.replace(/\s/g, "");
    el.replaceChildren(
      ...[...letters].map((letter) => {
        const span = document.createElement("span");
        span.textContent = letter;
        return span;
      })
    );
  });
}
fitBreadboard = function () {
  const c = $("#benchCanvas"),
    v = $("#benchViewport");
  if (!c || !v) return;
  const parts = [
    ...c.querySelectorAll(":scope > .bench-part,:scope > .real-breadboard"),
  ].filter((e) => e.style.visibility !== "hidden");
  const right = Math.max(
      500,
      ...parts.map((e) => e.offsetLeft + e.offsetWidth + 25)
    ),
    bottom = Math.max(
      300,
      ...parts.map((e) => e.offsetTop + e.offsetHeight + 25)
    );
  const z = Math.max(
    0.4,
    Math.min(1.5, v.clientWidth / right, v.clientHeight / bottom) * 0.94
  );
  sim.workbench.zoom = z;
  c.style.zoom = z;
  $("#benchZoom").value = z;
  v.scrollTo(0, 0);
  drawBenchWires();
  persistSim();
  drawMinimap();
};
const compactInstall = installBreadboardUX;
installBreadboardUX = function () {
  compactInstall();
  compactBreadboard();
  $("#breadUXTools")
    ?.querySelectorAll("button")
    .forEach((b) => {
      if (b.textContent === "Fit") b.onclick = () => fitBreadboard();
    });
};
const annotateUX = annotateBreadboards;
annotateBreadboards = function () {
  annotateUX();
  compactBreadboard();
};
installBreadboardUX();
const bodyAlignedAnnotation = annotateBreadboards;
annotateBreadboards = function () {
  bodyAlignedAnnotation();
  if ($("#benchCanvas")) drawPackageBodies();
};
const validationInstall = installBreadboardUX;
installBreadboardUX = function () {
  validationInstall();
  if ($("#breadValidate"))
    $("#breadValidate").onclick = () => {
      inspectNet();
      const model = net(),
        g = FP.validateGeometry(bench()),
        errors = [...model.errors.map((e) => e.message), ...g.errors],
        terminals = CV.partition(bench()).flat(),
        open = [];
      for (const p of sim.workbench.parts.filter((p) =>
        ["Resistor", "Capacitor", "Inductor", "LED"].includes(p.type)
      ))
        for (const t of Object.keys(H.terminals[p.type])) {
          const id = p.id + ":" + t;
          if (!terminals.some((other) => other !== id && model.same(id, other)))
            open.push(id);
        }
      $("#breadMeasurementText").textContent = errors.length
        ? "FAIL · " + errors.join("; ")
        : open.length
        ? "WARN · open terminals: " + open.join(", ")
        : "PASS · modeled connections and placed geometry valid";
    };
};
installBreadboardUX();
