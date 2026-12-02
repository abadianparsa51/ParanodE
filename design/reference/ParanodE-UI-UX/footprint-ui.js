const FP = ParanodeFootprints;
generateLayout = function () {
  const source = E.clone(bench()),
    r = FP.generate(source, Number($("#layoutRows")?.value || 30));
  if (!r.ok) {
    $("#footprintResult").textContent =
      "FAIL · " + r.errors.join("; ") + " · " + r.correction;
    return;
  }
  commit(() => {
    sim.circuitViews.reference = CV.signature(source);
    Object.assign(sim.workbench, {
      parts: r.project.parts,
      breadboards: r.project.breadboards,
      wires: r.project.wires,
    });
    sim.circuitViews.step = 0;
    drawBench();
  });
  $("#footprintResult").textContent =
    "PASS · circuit equivalent · pitch, body bounds and 0.5 mm clearance checked";
  refreshCircuitViews();
};
const previousViewStatus = viewStatus;
viewStatus = function () {
  const topology = previousViewStatus(),
    g = FP.validateGeometry(bench());
  return g.ok ? topology : "FAIL · geometry: " + g.errors.join("; ");
};
function installFootprintControls() {
  const bar = $("#circuitViewTools");
  if (!bar || $("#footprintResult")) return;
  const result = document.createElement("p");
  result.id = "footprintResult";
  result.setAttribute("role", "status");
  result.textContent =
    "Package profiles: 5 mm LED / 2.54 mm pitch; axial resistor / formed 7.62 mm pitch. Verify actual purchased parts.";
  bar.after(result);
  const sample = makeButton("Load LED + resistor test circuit", () => {
    localStorage.setItem(
      "paranode-before-footprint-test",
      JSON.stringify(collect())
    );
    commit(() => {
      sim.modules = ["Resistor", "LED"];
      sim.workbench.parts = [
        { id: "resistor1", type: "Resistor", ohms: 220, x: 340, y: 40 },
        { id: "led1", type: "LED", x: 580, y: 40 },
      ];
      sim.workbench.breadboards = [];
      sim.workbench.wires = [
        {
          id: "test1",
          a: "board:3V3",
          b: "resistor1:A",
          color: "#b5ff00",
          route: "curve",
        },
        {
          id: "test2",
          a: "resistor1:B",
          b: "led1:A",
          color: "#b5ff00",
          route: "curve",
        },
        {
          id: "test3",
          a: "led1:K",
          b: "board:GND",
          color: "#aaa",
          route: "curve",
        },
      ];
      sim.wires = [];
      sim.workbench.zoom = 1;
      sim.workbench.boardX = 20;
      sim.workbench.boardY = 25;
      sim.circuitViews.reference = null;
      drawBench();
    });
    result.textContent =
      "Test circuit loaded: 3.3 V → 220 Ω → LED → GND. Previous project backed up locally.";
  });
  bar.append(
    sample,
    makeButton("Restore pre-test project", () => {
      const saved = localStorage.getItem("paranode-before-footprint-test");
      if (!saved) return toast("No pre-test backup");
      loadProject(JSON.parse(saved));
      toast("Previous project restored");
    })
  );
}
const priorWorkbench = renderWorkbench;
renderWorkbench = function () {
  priorWorkbench();
  installFootprintControls();
};
function drawPackageBodies() {
  const c = $("#benchCanvas");
  if (!c) return;
  c.querySelectorAll(".footprint-body").forEach((e) => e.remove());
  const z = sim.workbench.zoom,
    rr = c.getBoundingClientRect();
  for (const part of sim.workbench.parts) {
    const external = c.querySelector(`[data-component="${part.id}"]`);
    if (external) external.style.visibility = part.placement ? "hidden" : "";
    if (!part.placement) continue;
    const fp = FP.library[part.type];
    if (!fp) continue;
    const pins = Object.values(part.holes).map((id) =>
      [...c.querySelectorAll("[data-terminal]")].find(
        (e) => e.dataset.terminal === id
      )
    );
    if (pins.some((p) => !p)) continue;
    const rects = pins.map((p) => p.getBoundingClientRect()),
      first = rects[0],
      last = rects.at(-1),
      span = Math.max(...Object.values(fp.pins).map((p) => p[0]));
    const pxPerMm = Math.abs(last.left - first.left) / z / span;
    if (!Number.isFinite(pxPerMm) || !pxPerMm) continue;
    const body = document.createElement("button");
    body.className = "footprint-body " + part.type.toLowerCase();
    body.style.left =
      ((first.left + first.width / 2 + last.left + last.width / 2) / 2 -
        rr.left) /
        z -
      (fp.width * pxPerMm) / 2 +
      "px";
    body.style.top =
      (first.top + first.height / 2 - rr.top) / z -
      (fp.height * pxPerMm) / 2 +
      "px";
    body.style.width = fp.width * pxPerMm + "px";
    body.style.height = fp.height * pxPerMm + "px";
    body.textContent =
      part.type === "LED" ? "LED" : String(part.ohms ?? 220) + "Ω";
    body.title = fp.name + " · clearance 0.5 mm";
    body.onclick = () => {
      selectedPart = part.id;
      partProperties();
    };
    body.onpointerdown = (e) => {
      e.preventDefault();
      body.setPointerCapture(e.pointerId);
      const x = e.clientX,
        y = e.clientY,
        left = body.offsetLeft,
        top = body.offsetTop;
      body.onpointermove = (v) => {
        body.style.left = left + (v.clientX - x) / z + "px";
        body.style.top = top + (v.clientY - y) / z + "px";
      };
      body.onpointerup = (v) => {
        body.onpointermove = null;
        const holes = [...c.querySelectorAll("[data-hole]")]
          .map((e) => {
            const r = e.getBoundingClientRect();
            return {
              el: e,
              d: Math.hypot(
                r.left + r.width / 2 - v.clientX,
                r.top + r.height / 2 - v.clientY
              ),
            };
          })
          .sort((a, b) => a.d - b.d);
        const near = holes[0],
          match = near?.el.dataset.terminal.match(/^([^:]+):([ab])(\d+):(\d)$/);
        if (!match || near.d > 30) {
          drawPackageBodies();
          return;
        }
        const candidate = E.clone(bench()),
          p = candidate.parts.find((p) => p.id === part.id),
          base = Number(match[3]),
          col = Number(match[4]);
        p.placement = {
          ...p.placement,
          board: match[1],
          bank: match[2],
          startRow: base,
        };
        p.holes = Object.fromEntries(
          Object.entries(fp.pins).map(([terminal, offset]) => [
            terminal,
            `${match[1]}:${match[2]}${
              base + Math.round(offset[0] / FP.pitch)
            }:${col + Math.round(offset[1] / FP.pitch)}`,
          ])
        );
        const geometry = FP.validateGeometry(candidate);
        if (!geometry.ok) {
          $("#footprintResult").textContent =
            "FAIL · move rejected: " + geometry.errors.join("; ");
          drawPackageBodies();
          return;
        }
        if (!CV.equivalent(bench(), candidate)) {
          $("#footprintResult").textContent =
            "FAIL · move would change electrical connections; reconnect wires explicitly first.";
          drawPackageBodies();
          return;
        }
        commit(() => {
          part.holes = p.holes;
          part.placement = p.placement;
          drawBench();
        });
      };
    };
    c.append(body);
  }
  $("#benchWires")
    ?.querySelectorAll('[data-wire="placement"]')
    .forEach((e) => e.remove());
}
const packageDraw = drawBenchWires;
drawBenchWires = function () {
  packageDraw();
  drawPackageBodies();
};
const highlightBeforePackages = highlightTerminal;
highlightTerminal = function (id) {
  const [part, terminal] = id.split(":"),
    p = sim.workbench.parts.find((p) => p.id === part);
  highlightBeforePackages(p?.holes?.[terminal] || id);
};
installFootprintControls();
if ($("#benchCanvas")) drawBenchWires();
$("#circuitViewTools")
  ?.querySelectorAll("button")
  .forEach((b) => {
    if (b.textContent === "Generate layout") b.onclick = generateLayout;
  });
const physicalGuidance = refreshCircuitViews;
refreshCircuitViews = function () {
  physicalGuidance();
  const host = document.querySelector(
    '[id="circuitView-Guided Build"] .view-content'
  );
  if (!host) return;
  const mounted = sim.workbench.parts.filter((p) => p.placement);
  if (!mounted.length) return;
  const card = document.createElement("div");
  card.className = "card";
  const h = document.createElement("h3");
  h.textContent = "First: place components with power disconnected";
  card.append(h);
  for (const p of mounted) {
    const line = document.createElement("p");
    line.textContent =
      p.id +
      " · " +
      p.placement.footprint +
      " · " +
      Object.entries(p.holes)
        .map(([t, h]) => t + " → " + h)
        .join(", ");
    card.append(line);
  }
  host.prepend(card);
};
const physicalProperties = partProperties;
partProperties = function () {
  physicalProperties();
  const p = sim.workbench.parts.find((p) => p.id === selectedPart);
  if (!p) return;
  $("#partProperties")
    ?.querySelectorAll("button")
    .forEach((b) => {
      if (b.textContent === "Lift from breadboard")
        b.onclick = () =>
          commit(() => {
            p.holes = {};
            p.placement = null;
            drawBench();
            refreshCircuitViews();
          });
    });
};
function bindPhysicalViewNavigation() {
  document.querySelectorAll(".circuit-view-window").forEach((w) => {
    for (const op of ["breadboard", "engineering", "guided"]) {
      const b = w.querySelector('[data-op="' + op + '"]');
      if (!b) continue;
      b.onclick = () => {
        w.classList.add("hidden");
        if (op === "breadboard") openApp(2);
        else viewWindow(op === "guided" ? "Guided Build" : "Engineering");
      };
    }
  });
}
const packageViewWindow = viewWindow;
viewWindow = function (mode) {
  packageViewWindow(mode);
  bindPhysicalViewNavigation();
};
const packageHighlight = highlightTerminal;
highlightTerminal = function (id) {
  document
    .querySelectorAll(".circuit-view-window")
    .forEach((w) => w.classList.add("hidden"));
  packageHighlight(id);
};
bindPhysicalViewNavigation();
