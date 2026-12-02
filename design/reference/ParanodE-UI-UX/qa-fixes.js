// Regression fixes: persistence, graph gating and lifecycle synchronization.
const circuitReady = pipelineReady;
pipelineReady = function () {
  if (!circuitReady()) return false;
  const g = sim.graph;
  if (!g) return true;
  const nodes = g.nodes;
  const byType = (t) => nodes.filter((n) => n.type === t);
  if (["WHERE", "THEN", "RELEASE"].some((t) => !byType(t).length)) return false;
  const reaches = (a, b, seen = new Set()) => {
    if (a === b) return true;
    if (seen.has(a)) return false;
    seen.add(a);
    return g.edges
      .filter((e) => e[0] === a)
      .some((e) => reaches(e[1], b, seen));
  };
  return byType("WHERE").some((a) =>
    byType("THEN").some(
      (b) =>
        reaches(a.id, b.id) &&
        byType("RELEASE").some((c) => reaches(b.id, c.id))
    )
  );
};
const persistBase = capture;
capture = function () {
  const screen = $("#stage0 .screen");
  if (screen)
    data.display = [...screen.children].map((e) => ({
      text: e.textContent,
      style: e.getAttribute("style"),
      binding: e.dataset.binding || null,
    }));
  const display = data.display;
  persistBase();
  data.display = display;
  persistSim();
};
function restoreBindings() {
  if (!data.display) return;
  $("#stage0")
    ?.querySelectorAll(".widget")
    .forEach((e, j) => {
      if (data.display[j]?.binding) {
        e.dataset.binding = data.display[j].binding;
        e.classList.add("signal-widget");
      }
    });
  paint();
}
restoreBindings();
const renderFixed = render;
render = function (i) {
  renderFixed(i);
  if (i === 0) restoreBindings();
  if (i === 3 && $("#validateScenario")) {
    const old = $("#validateScenario").onclick;
    $("#validateScenario").onclick = () => {
      old();
      if (!pipelineReady()) {
        $("#graphValidation").insertAdjacentHTML(
          "beforeend",
          '<p style="color:#ffae72">Execution blocked: check required signal wires and WHERE → THEN → RELEASE path.</p>'
        );
      }
    };
  }
};
const hardwareFixed = renderHardwareStudio;
renderHardwareStudio = function (i) {
  hardwareFixed(i);
  if (typeof enhanceLive === "function") enhanceLive(i);
  if (i === 3) {
    const canvas = $("#scenarioNodes");
    canvas.addEventListener("click", () => queueMicrotask(updateSimulation));
    const observer = new MutationObserver(() => {
      if (canvas.isConnected) queueMicrotask(updateSimulation);
    });
    observer.observe(canvas, { childList: true });
  }
};
const displayObserver = new MutationObserver(() => {
  document.querySelectorAll(".signal-widget").forEach((e) => {
    e.onclick = () => {
      $("#text").value = e.textContent;
    };
  });
});
displayObserver.observe($("#stage0 .screen"), { childList: true });
document.addEventListener("projectchange", () => {
  if ($("#ruleSource")) $("#ruleSource").value = sim.source;
  document
    .querySelectorAll(".node-state")
    .forEach((e) =>
      e.classList.toggle(
        "executing",
        pipelineReady() && sim.running && sim.enabled
      )
    );
});
updateSimulation();

// Display persistence is owned by the shared project payload in interaction-fixes.js.
// Contextual guidance keeps the engineering workflow discoverable.
const uxRender = render;
render = function (i) {
  uxRender(i);
  improveStudioUX(i);
};
function improveStudioUX(i) {
  const w = $("#w" + i);
  if (!w || w.querySelector(".workflow-help")) return;
  const help = document.createElement("div");
  help.className = "workflow-help";
  const hints = [
    "Add a widget → select it → edit properties. Bind project signals for a live preview.",
    "Move playback to enter the geofence (35–75%). Send its signal to Scenario Studio.",
    "Install components → assign GPIO and rail → resolve validation → run Scenario.",
    "Connect WHERE → THEN → RELEASE. Apply properties, then move the sensor slider.",
    "Install a module here. It becomes available across the shared project.",
    "Choose a board first. Existing wires are checked against its exposed GPIO.",
  ];
  help.textContent = hints[i];
  w.querySelector(".body").before(help);
  const nav = document.createElement("div");
  nav.className = "studio-shortcuts";
  [
    [5, "Board"],
    [4, "Modules"],
    [2, "Wiring"],
    [3, "Scenario"],
    [0, "Display"],
    [1, "GPS"],
  ].forEach(([n, label]) => {
    let b = document.createElement("button");
    b.textContent = label;
    b.classList.toggle("active", n === i);
    b.onclick = () => openApp(n);
    nav.append(b);
  });
  w.querySelector(".toolbar").after(nav);
  w.querySelectorAll("input,select").forEach((e) => {
    if (!e.id) return;
    const previous = e.previousElementSibling;
    if (previous?.tagName === "LABEL") previous.htmlFor = e.id;
  });
}
const guide = document.createElement("button");
guide.textContent = "Start guided workflow";
guide.className = "primary";
guide.id = "guidedStart";
guide.onclick = () => {
  openApp(5);
  toast("1. Select a board, then open Modules from the studio tabs");
};
document
  .querySelector(".wallpaper")
  .insertBefore(guide, document.querySelector("#launchCards"));
improveStudioUX(0);
