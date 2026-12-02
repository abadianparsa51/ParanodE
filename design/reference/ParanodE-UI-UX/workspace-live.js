// One shared simulation pipeline for all studio windows.
sim.source = sim.source || "Distance";
sim.gps = sim.gps || { position: 0, lat: 35.7219, lon: 51.3347, inside: false };
sim.positions = sim.positions || {};
function pipelineReady() {
  const required =
    sim.source === "GPS geofence" ? ["NEO-6M", "SG90"] : ["HC-SR04", "SG90"];
  return (
    required.every(
      (n) => sim.modules.includes(n) && sim.wires.some((w) => w.module === n)
    ) && !validate().errors.length
  );
}
function ruleCondition() {
  return sim.source === "GPS geofence"
    ? sim.gps.inside
    : sim.distance < sim.threshold;
}
updateSimulation = function () {
  const ready = pipelineReady(),
    condition = ruleCondition(),
    key = [
      ready,
      condition,
      sim.running,
      sim.enabled,
      sim.angle,
      sim.release,
      sim.delay,
    ].join(":");
  if (key !== lastCondition) {
    lastCondition = key;
    clearTimeout(pending);
    if (!ready || !sim.enabled) {
      sim.servo = sim.release;
      sim.events.unshift(
        "[BLOCKED] Install and wire required modules; resolve validation errors."
      );
    } else if (sim.running) {
      const target = condition ? sim.angle : sim.release;
      sim.events.unshift(
        `[RULE] ${sim.source}: ${condition ? "TRUE" : "FALSE"}`
      );
      const apply = () => {
        sim.servo = target;
        sim.events.unshift(`[ACTION] SG90 → ${target}°`);
        paint();
        persistSim();
      };
      if (sim.delay > 0) pending = setTimeout(apply, sim.delay * 1000);
      else apply();
    }
  }
  sim.events = sim.events.slice(0, 12);
  paint();
  persistSim();
  document.dispatchEvent(new CustomEvent("projectchange"));
};
const livePaintBase = paint;
paint = function () {
  livePaintBase();
  document
    .querySelectorAll("[data-condition]")
    .forEach((e) => (e.textContent = ruleCondition() ? "TRUE" : "FALSE"));
  if ($("#executionPreview"))
    $("#executionPreview").textContent = `${
      pipelineReady()
        ? sim.running
          ? "RUNNING"
          : "PAUSED"
        : "BLOCKED · Check wiring"
    } · ${sim.source} ${ruleCondition() ? "TRUE" : "FALSE"} → SG90 ${
      sim.servo
    }°`;
  document
    .querySelectorAll("[data-gps-live]")
    .forEach(
      (e) =>
        (e.textContent = `${sim.gps.lat.toFixed(5)}, ${sim.gps.lon.toFixed(
          5
        )} · ${sim.gps.inside ? "Inside" : "Outside"} geofence`)
    );
};
let boardSignature = "",
  moduleSignature = "";
document.addEventListener("projectchange", () => {
  syncContext();
  const bs = sim.board,
    ms = sim.modules.join("|");
  if (bs !== boardSignature || ms !== moduleSignature) {
    boardSignature = bs;
    moduleSignature = ms;
    if ($("#hardwareCanvas")) drawHardware();
    if ($("#w4")) {
      renderHardwareStudio(4);
      enhanceLive(4);
    }
  }
  if ($("#scenarioHardware"))
    $("#scenarioHardware").textContent =
      sim.board + " / " + sim.modules.join(" / ");
});
const liveRenderBase = render;
render = function (i) {
  liveRenderBase(i);
  enhanceLive(i);
};
function enhanceLive(i) {
  const w = $("#w" + i);
  if (!w) return;
  if (i === 2) {
    const l = $("#left2");
    if (!$("#demoCircuit")) {
      let b = document.createElement("button");
      b.id = "demoCircuit";
      b.className = "primary";
      b.textContent = "Load working demo circuit";
      b.onclick = () =>
        commit(() => {
          sim.modules = [
            ...new Set([...sim.modules, "HC-SR04", "SG90", "NEO-6M"]),
          ];
          sim.wires = [
            {
              module: "HC-SR04",
              pin: profiles[sim.board].pins[0],
              rail: 5,
              shift: true,
            },
            {
              module: "SG90",
              pin: profiles[sim.board].pins[1],
              rail: 5,
              shift: false,
            },
            {
              module: "NEO-6M",
              pin: profiles[sim.board].pins[2],
              rail: 3.3,
              shift: false,
            },
          ];
          sim.budget = 1000;
          drawHardware();
          if ($("#budget")) $("#budget").value = 1000;
        });
      l.prepend(b);
    }
    if (!$("#wiringFlip")) {
      let b = document.createElement("button");
      b.id = "wiringFlip";
      b.textContent = "↻ Board front / back";
      b.onclick = () =>
        $("#hardwareCanvas .hardware-board svg")?.classList.toggle("back-view");
      l.append(b);
    }
  }
  if (i === 3 && !$("#ruleSource")) {
    const select = document.createElement("select");
    select.id = "ruleSource";
    select.setAttribute("aria-label", "Rule signal source");
    select.innerHTML = "<option>Distance</option><option>GPS geofence</option>";
    select.value = sim.source;
    select.onchange = () =>
      commit(() => {
        sim.source = select.value;
        lastCondition = null;
      });
    $("#left3").insertBefore(select, $("#scenarioHardware"));
    let b = document.createElement("button");
    b.textContent = "Open linked wiring";
    b.onclick = () => openApp(2);
    $("#left3").append(b);
    $("#sensorDistance")?.addEventListener("input", () => {
      if ($("#graphValidation")) $("#validateScenario").click();
    });
  }
  if (i === 4) {
    $("#realModules")
      ?.querySelectorAll(".card")
      .forEach((c) => {
        const name = c.querySelector("h3").textContent;
        c.draggable = true;
        c.ondragstart = (e) =>
          e.dataTransfer.setData("application/paranode-module", name);
        let p = document.createElement("p");
        p.textContent = `${sim.board} · ${
          catalog.find((m) => m[0] === name)[1]
        } via pin assignment`;
        c.append(p);
      });
  }
  if (i === 1 && !$("#gpsSignal")) {
    const r = $("#right1");
    r.insertAdjacentHTML(
      "beforeend",
      '<h3>Project GPS signal</h3><p data-gps-live id="gpsSignal"></p><button id="gpsToScenario">Use geofence in Scenario</button>'
    );
    $("#gpsToScenario").onclick = () => {
      commit(() => (sim.source = "GPS geofence"));
      openApp(3);
      if ($("#ruleSource")) $("#ruleSource").value = sim.source;
    };
    let last = -1;
    const timer = setInterval(() => {
      if (!r.isConnected) return clearInterval(timer);
      const pos = +($("#position")?.value || 0);
      if (last === pos) return;
      last = pos;
      sim.gps = {
        position: pos,
        lat: 35.7219 + pos * 0.0001,
        lon: 51.3347 + pos * 0.00012,
        inside: pos >= 35 && pos <= 75,
      };
      updateSimulation();
    }, 200);
  }
  if (i === 0 && !$("#displaySignal")) {
    $("#right0").insertAdjacentHTML(
      "beforeend",
      '<label>Project signal binding</label><select id="displaySignal"><option>Distance</option><option>Servo angle</option><option>GPS location</option></select><button id="bindDisplay">Add live signal widget</button>'
    );
    $("#bindDisplay").onclick = () => {
      const e = document.createElement("div");
      e.className = "widget signal-widget";
      e.dataset.binding = $("#displaySignal").value;
      e.style.left = "15px";
      e.style.top = "150px";
      $("#stage0 .screen").append(e);
      drag(e);
      paint();
    };
  }
  w.addEventListener("dragover", (e) => {
    if (e.dataTransfer.types.includes("application/paranode-module"))
      e.preventDefault();
  });
  w.addEventListener("drop", (e) => {
    const name = e.dataTransfer.getData("application/paranode-module");
    if (!name) return;
    e.preventDefault();
    commit(() => {
      if (!sim.modules.includes(name)) sim.modules.push(name);
    });
    if (i === 2) drawHardware();
    toast(name + " installed in shared project");
  });
}
const liveSignalPaint = paint;
paint = function () {
  liveSignalPaint();
  document
    .querySelectorAll(".signal-widget")
    .forEach(
      (e) =>
        (e.textContent =
          e.dataset.binding === "Distance"
            ? sim.distance + " cm"
            : e.dataset.binding === "Servo angle"
            ? sim.servo + "°"
            : `${sim.gps.lat.toFixed(4)}, ${sim.gps.lon.toFixed(4)}`)
    );
};
const originalHardwareDraw = drawHardware;
drawHardware = function () {
  originalHardwareDraw();
  const c = $("#hardwareCanvas");
  if (!c) return;
  c.querySelectorAll(".hardware-device").forEach((e) => {
    const name = e.querySelector("h3").textContent;
    e.draggable = true;
    e.ondragstart = (ev) =>
      ev.dataTransfer.setData("application/paranode-part", name);
  });
  c.ondragover = (e) => e.preventDefault();
  c.ondrop = (e) => {
    e.preventDefault();
    const name = e.dataTransfer.getData("application/paranode-part");
    if (!name) return;
    const el = [...c.querySelectorAll(".hardware-device")].find(
      (e) => e.querySelector("h3").textContent === name
    );
    if (el) {
      el.style.gridColumn = "auto";
      el.style.transform = `translate(${Math.max(
        -60,
        Math.min(60, e.offsetX - 80)
      )}px, 12px)`;
      sim.positions[name] = el.style.transform;
      persistSim();
    }
  };
  c.querySelectorAll(".hardware-device").forEach(
    (e) =>
      (e.style.transform =
        sim.positions[e.querySelector("h3").textContent] || "")
  );
  const wires = c.querySelector(".wire-list");
  if (wires && sim.wires.length) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 600 90");
    svg.classList.add("project-wire-visual");
    sim.wires.forEach((wire, j) => {
      const p = document.createElementNS(svg.namespaceURI, "path");
      p.setAttribute(
        "d",
        `M30 ${15 + j * 18} C180 ${15 + j * 18},200 75,${280 + j * 90} 20`
      );
      p.setAttribute("stroke", ["#b5ff00", "#55c9ff", "#ffb454"][j % 3]);
      svg.append(p);
    });
    wires.before(svg);
  }
};
enhanceLive(0);
updateSimulation();
