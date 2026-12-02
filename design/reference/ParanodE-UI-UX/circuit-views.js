const CV = ParanodeCircuitViews;
sim.circuitViews = sim.circuitViews || { reference: null, step: 0 };
function viewStatus() {
  const ref = sim.circuitViews.reference;
  if (!ref) return "No source baseline — generate a layout first";
  if (Array.isArray(ref))
    return "Legacy topology baseline — regenerate to verify component values";
  const expected = ref.nets ? ref : CV.signature(ref);
  return JSON.stringify(expected) === JSON.stringify(CV.signature(bench()))
    ? "PASS · circuit connections and component values match source"
    : "FAIL · circuit changed — review before accepting";
}
function generateLayout() {
  const source = E.clone(bench()),
    r = CV.generate(source, Number($("#layoutRows")?.value || 30));
  if (!r.ok) {
    toast(r.errors.join("; ") + " " + r.correction);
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
  refreshCircuitViews();
  toast("Layout generated · equivalence PASS");
}
function viewWindow(mode) {
  let w = document.getElementById("circuitView-" + mode);
  if (w) {
    w.classList.remove("hidden");
    w.style.zIndex = ++z;
    return;
  }
  w = document.createElement("section");
  w.id = "circuitView-" + mode;
  w.className = "window circuit-view-window";
  w.style.cssText = "left:7%;top:8%;width:80%;height:78%;z-index:" + ++z;
  w.innerHTML =
    '<div class="titlebar"><strong>Wiring Studio / ' +
    mode +
    '</strong><span class="spacer"></span><button data-op="dock">Dock left</button><button data-op="min">—</button><button data-op="max">□</button><button data-op="close">×</button></div><div class="toolbar"><span class="badge">ONE SHARED CIRCUIT</span><button data-op="engineering">Engineering</button><button data-op="breadboard">Breadboard</button><button data-op="guided">Guided Build</button></div><div class="view-content"></div>';
  $("#desktop").append(w);
  drag(w, w.querySelector(".titlebar"));
  w.onpointerdown = () => (w.style.zIndex = ++z);
  w.querySelectorAll("[data-op]").forEach(
    (b) =>
      (b.onclick = () => {
        const op = b.dataset.op;
        if (op === "close") {
          w.remove();
          $("#viewtask-" + mode)?.remove();
        } else if (op === "min") w.classList.add("hidden");
        else if (op === "max") w.classList.toggle("max");
        else if (op === "dock") {
          w.classList.remove("max");
          w.style.left = "0";
          w.style.top = "0";
          w.style.width = "50%";
          w.style.height = "100%";
        } else if (op === "breadboard") {
          openApp(2);
          $("#benchViewport")?.focus();
        } else viewWindow(op === "guided" ? "Guided Build" : "Engineering");
      })
  );
  const task = makeButton(mode, () => viewWindow(mode));
  task.id = "viewtask-" + mode;
  $("#tasks").append(task);
  refreshCircuitViews();
}
function highlightTerminal(id) {
  openApp(2);
  const a = [...document.querySelectorAll("[data-terminal]")].find(
    (a) => a.dataset.terminal === id
  );
  document
    .querySelectorAll(".terminal.error-focus")
    .forEach((e) => e.classList.remove("error-focus"));
  a?.classList.add("error-focus");
  a?.scrollIntoView({ block: "nearest", inline: "nearest" });
}
function refreshCircuitViews() {
  document.querySelectorAll(".circuit-view-window").forEach((w) => {
    const host = w.querySelector(".view-content"),
      guided = w.id.endsWith("Guided Build");
    host.replaceChildren();
    const status = document.createElement("p");
    status.className = "badge";
    status.textContent = viewStatus();
    host.append(status);
    if (!guided) {
      const help = document.createElement("p");
      help.textContent =
        "Engineering net groups derive from the same terminal model. Click an endpoint to inspect/edit it in the wiring canvas.";
      host.append(help);
      CV.partition(bench())
        .filter((g) => g.length > 1)
        .forEach((g, i) => {
          const row = document.createElement("div");
          row.className = "card engineering-net";
          row.append(document.createTextNode("NET " + (i + 1) + " ━ "));
          g.forEach((id) =>
            row.append(makeButton(id, () => highlightTerminal(id)))
          );
          host.append(row);
        });
      return;
    }
    const wires = sim.workbench.wires,
      step = Math.min(sim.circuitViews.step, Math.max(0, wires.length - 1)),
      wire = wires[step];
    const title = document.createElement("h2");
    title.textContent = "Assembly " + (step + 1) + " / " + wires.length;
    host.append(title);
    const list = document.createElement("p");
    list.textContent =
      "Components: " +
      sim.workbench.parts.map((p) => p.type).join(", ") +
      " · Breadboards: " +
      sim.workbench.breadboards.length;
    host.append(list);
    if (wire) {
      const card = document.createElement("div");
      card.className = "card";
      const text = document.createElement("p");
      text.textContent =
        "With power disconnected, connect " +
        wire.a +
        " → " +
        wire.b +
        ". This joins these endpoints into one electrical net.";
      card.append(text);
      const color = document.createElement("span");
      color.className = "wire-swatch";
      color.style.background = wire.color;
      card.append(
        color,
        makeButton("Highlight start", () => highlightTerminal(wire.a)),
        makeButton("Highlight destination", () => highlightTerminal(wire.b))
      );
      host.append(card);
    }
    const errors = net().errors;
    const safety = document.createElement("p");
    safety.textContent = errors.length
      ? "STOP: " + errors.map((e) => e.message).join("; ")
      : "Safety check: no modeled shorts or incompatible connections. Keep physical power disconnected; this is simulation guidance.";
    host.append(safety);
    const prev = makeButton("Previous", () => {
        sim.circuitViews.step = Math.max(0, step - 1);
        refreshCircuitViews();
        persistSim();
      }),
      next = makeButton("Next", () => {
        sim.circuitViews.step = Math.min(wires.length - 1, step + 1);
        refreshCircuitViews();
        persistSim();
      });
    prev.disabled = step === 0;
    next.disabled = step >= wires.length - 1;
    host.append(prev, next);
  });
}
function installCircuitViews() {
  if (!$("#w2") || $("#circuitViewTools")) return;
  const bar = document.createElement("div");
  bar.id = "circuitViewTools";
  bar.className = "toolbar";
  bar.append(
    makeButton("Engineering view", () => viewWindow("Engineering")),
    makeButton("Breadboard view", () => {
      openApp(2);
      $("#benchViewport")?.focus();
    }),
    makeButton("Guided Build", () => viewWindow("Guided Build"))
  );
  const size = document.createElement("select");
  size.id = "layoutRows";
  size.setAttribute("aria-label", "Generated breadboard size");
  size.innerHTML =
    '<option value="30">30-column boards</option><option value="63">63-column boards</option>';
  bar.append(
    size,
    makeButton("Generate layout", generateLayout),
    makeButton("Validate equivalence", () => toast(viewStatus())),
    makeButton("Accept explicit topology changes", () => {
      if (!sim.circuitViews.reference)
        return toast("Generate a source baseline first");
      if (
        !confirm(
          "Replace the source reference with the current edited topology? This explicitly accepts electrical changes."
        )
      )
        return;
      commit(() => (sim.circuitViews.reference = CV.signature(bench())));
      refreshCircuitViews();
    })
  );
  $("#w2 .body").before(bar);
}
const renderCircuitWorkbench = renderWorkbench;
renderWorkbench = function () {
  renderCircuitWorkbench();
  installCircuitViews();
  refreshCircuitViews();
};
const circuitCommit = commit;
commit = function (fn) {
  circuitCommit(fn);
  refreshCircuitViews();
};
const circuitRestore = loadProject;
loadProject = function (v) {
  circuitRestore(v);
  sim.circuitViews = sim.circuitViews || { reference: null, step: 0 };
  installCircuitViews();
  refreshCircuitViews();
};
installCircuitViews();
document.addEventListener("projectchange", refreshCircuitViews);
syncContext = function () {
  document.querySelectorAll('.window[id^="w"] > .toolbar').forEach((t) => {
    const badge = t.querySelector(".badge"),
      label = badge?.nextElementSibling;
    if (
      label &&
      label.tagName === "SPAN" &&
      !label.classList.contains("spacer")
    )
      label.textContent = $("#projectLabel").textContent + " / " + sim.board;
  });
  if ($("#boardname")) $("#boardname").textContent = sim.board;
};
const renderConnectedViews = refreshCircuitViews;
refreshCircuitViews = function () {
  renderConnectedViews();
  const host = $("#circuitView-Engineering .view-content");
  if (!host) return;
  const controls = document.createElement("div");
  controls.className = "toolbar";
  const a = document.createElement("select"),
    b = document.createElement("select");
  a.setAttribute("aria-label", "Engineering source terminal");
  b.setAttribute("aria-label", "Engineering destination terminal");
  const all = CV.partition(bench()).flat();
  for (const id of all) {
    const x = document.createElement("option");
    x.textContent = id;
    a.append(x);
    const y = document.createElement("option");
    y.textContent = id;
    b.append(y);
  }
  controls.append(
    a,
    b,
    makeButton("Connect direct wire", () => {
      if (a.value === b.value) return toast("Choose two different terminals");
      commit(() =>
        sim.workbench.wires.push({
          id: "viewwire" + sim.workbench.next++,
          a: a.value,
          b: b.value,
          color: sim.workbench.color,
          route: "curve",
        })
      );
      if ($("#benchCanvas")) drawBench();
    })
  );
  host.prepend(controls);
  host.querySelectorAll(".engineering-net button").forEach((button) => {
    button.draggable = true;
    button.ondragstart = (e) =>
      e.dataTransfer.setData(
        "application/paranode-terminal",
        button.textContent
      );
    button.ondragover = (e) => e.preventDefault();
    button.ondrop = (e) => {
      e.preventDefault();
      const source = e.dataTransfer.getData("application/paranode-terminal"),
        destination = button.textContent;
      if (!all.includes(source) || source === destination) return;
      commit(() =>
        sim.workbench.wires.push({
          id: "viewwire" + sim.workbench.next++,
          a: source,
          b: destination,
          color: sim.workbench.color,
          route: "curve",
        })
      );
      if ($("#benchCanvas")) drawBench();
    };
  });
};
document.removeEventListener("projectchange", renderConnectedViews);
document.addEventListener("projectchange", () => refreshCircuitViews());
for (const key of Object.keys(sim.layout || {}))
  if (!/^\d+$/.test(key)) delete sim.layout[key];
const collectViewLayout = collect;
collect = function () {
  sim.circuitViews.windows = {};
  document.querySelectorAll(".circuit-view-window").forEach((w) => {
    sim.circuitViews.windows[w.id.slice("circuitView-".length)] = {
      style: w.getAttribute("style"),
      max: w.classList.contains("max"),
      hidden: w.classList.contains("hidden"),
    };
  });
  return collectViewLayout();
};
const openCircuitView = viewWindow;
viewWindow = function (mode) {
  const existed = !!document.getElementById("circuitView-" + mode);
  openCircuitView(mode);
  const w = document.getElementById("circuitView-" + mode),
    saved = sim.circuitViews.windows?.[mode];
  if (w && !existed && saved) {
    if (saved.style) w.setAttribute("style", saved.style);
    w.classList.toggle("max", saved.max);
    w.style.zIndex = ++z;
  }
  if (w) w.classList.remove("hidden");
};
for (const [mode, layout] of Object.entries(sim.circuitViews.windows || {}))
  if (["Engineering", "Guided Build"].includes(mode) && !layout.hidden)
    viewWindow(mode);
if ($("#w2 .titlebar strong"))
  $("#w2 .titlebar strong").textContent = "Wiring Studio / Breadboard";
