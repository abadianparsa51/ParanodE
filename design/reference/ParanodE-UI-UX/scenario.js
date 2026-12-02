// Preserve the original library / dotted canvas / inspector composition.
const hardwareStudioBase = renderHardwareStudio;
renderHardwareStudio = function (i) {
  if (i !== 3) return hardwareStudioBase(i);
  const l = $("#left3"),
    s = $("#stage3"),
    r = $("#right3");
  l.innerHTML =
    '<h3>Behavior blocks</h3><button data-block="WHERE">+ WHERE · Condition</button><button data-block="THEN">+ THEN · Action</button><button data-block="RELEASE">+ RELEASE · Reset</button><button data-block="TIMER">+ TIMER · Delay</button><button data-block="EVENT">+ EVENT · Sensor update</button><h3 style="margin-top:24px">Linked hardware</h3><div id="scenarioHardware"></div><p>Drag blocks onto the canvas. Select a block to edit its properties. Connect output and input ports.</p><button id="validateScenario">✓ Validate graph</button><div id="graphValidation"></div>';
  s.innerHTML =
    '<div class="sectiontitle">Visual scenario / shared project</div><svg class="wire-overlay" id="scenarioLinks"></svg><div id="scenarioNodes"></div><div class="canvas-feedback" id="executionPreview"></div>';
  r.innerHTML =
    '<h3>Block properties</h3><span class="badge" id="selectedBlock">WHERE</span><label>Condition threshold (cm)</label><input id="ruleThreshold" type="number" min="2" max="400"><label>THEN · Servo angle</label><input id="ruleAngle" type="number" min="0" max="180"><label>RELEASE · Idle angle</label><input id="releaseAngle" type="number" min="0" max="180"><label>Timer / delay (seconds)</label><input id="ruleDelay" type="number" min="0" max="30"><label><input id="ruleEnabled" type="checkbox" style="width:auto"> Rule enabled</label><button class="primary" id="applyRule">Apply properties</button><button id="deleteBlock">Delete selected block</button><hr>' +
    simulationControls();
  [
    ["ruleThreshold", "threshold"],
    ["ruleAngle", "angle"],
    ["releaseAngle", "release"],
    ["ruleDelay", "delay"],
  ].forEach(([id, k]) => ($("#" + id).value = sim[k]));
  $("#ruleEnabled").checked = sim.enabled;
  sim.graph = sim.graph || {
    nodes: [
      { id: 1, type: "WHERE", x: 25, y: 60 },
      { id: 2, type: "THEN", x: 220, y: 165 },
      { id: 3, type: "RELEASE", x: 415, y: 60 },
    ],
    edges: [
      [1, 2],
      [2, 3],
    ],
  };
  let selected = sim.graph.nodes[0]?.id,
    source = null;
  function label(t) {
    return t === "WHERE"
      ? `HC-SR04 distance < ${sim.threshold} cm`
      : t === "THEN"
      ? `SG90 → ${sim.angle}°`
      : t === "RELEASE"
      ? `SG90 → ${sim.release}°`
      : t === "TIMER"
      ? `Wait ${sim.delay} seconds`
      : "On sensor value change";
  }
  function links() {
    const svg = $("#scenarioLinks");
    svg.replaceChildren();
    sim.graph.edges.forEach(([a, b]) => {
      const aa = sim.graph.nodes.find((n) => n.id === a),
        bb = sim.graph.nodes.find((n) => n.id === b);
      if (!aa || !bb) return;
      let p = document.createElementNS(svg.namespaceURI, "path");
      const x = aa.x + 165,
        y = aa.y + 65,
        x2 = bb.x,
        y2 = bb.y + 65;
      p.setAttribute(
        "d",
        `M${x} ${y}C${x + 65} ${y},${x2 - 65} ${y2},${x2} ${y2}`
      );
      p.setAttribute("stroke", "#b5ff00");
      svg.append(p);
    });
  }
  function draw() {
    const host = $("#scenarioNodes");
    host.replaceChildren();
    sim.graph.nodes.forEach((n) => {
      let e = document.createElement("div");
      e.className =
        "node scenario-block" + (n.id === selected ? " selected" : "");
      e.style.left = n.x + "px";
      e.style.top = n.y + "px";
      e.innerHTML = `<strong>${n.type}</strong><p>${label(
        n.type
      )}</p><div class="node-state">${
        n.type === "WHERE"
          ? "<b data-condition></b>"
          : n.type === "THEN" || n.type === "RELEASE"
          ? "<b data-servo></b>"
          : "Event / timer"
      }</div><div class="node-ports"><button class="in-port" aria-label="Connect input">○</button><button class="out-port" aria-label="Connect output">●</button></div>`;
      host.append(e);
      drag(e, e.querySelector("strong"));
      e.onclick = () => {
        selected = n.id;
        $("#selectedBlock").textContent = n.type;
        host
          .querySelectorAll(".node")
          .forEach((v) => v.classList.remove("selected"));
        e.classList.add("selected");
      };
      e.querySelector(".out-port").onclick = (ev) => {
        ev.stopPropagation();
        source = n.id;
        toast("Select an input port");
      };
      e.querySelector(".in-port").onclick = (ev) => {
        ev.stopPropagation();
        if (
          source &&
          source !== n.id &&
          !sim.graph.edges.some((x) => x[0] === source && x[1] === n.id)
        ) {
          sim.graph.edges.push([source, n.id]);
          source = null;
          links();
          persistSim();
        }
      };
      e.addEventListener("pointermove", () => {
        n.x = e.offsetLeft;
        n.y = e.offsetTop;
        links();
      });
      e.addEventListener("pointerup", () => {
        n.x = e.offsetLeft;
        n.y = e.offsetTop;
        links();
        persistSim();
      });
    });
    links();
    paint();
    refresh();
  }
  function add(type, x = 35, y = 70) {
    commit(() => {
      sim.graph.nodes.push({ id: Date.now(), type, x, y });
      draw();
    });
  }
  l.querySelectorAll("[data-block]").forEach((b) => {
    b.draggable = true;
    b.onclick = () =>
      add(
        b.dataset.block,
        30 + (sim.graph.nodes.length % 3) * 190,
        80 + Math.floor(sim.graph.nodes.length / 3) * 155
      );
    b.ondragstart = (e) => e.dataTransfer.setData("text", b.dataset.block);
  });
  s.ondragover = (e) => e.preventDefault();
  s.ondrop = (e) => {
    e.preventDefault();
    const type = e.dataTransfer.getData("text");
    if (["WHERE", "THEN", "RELEASE", "TIMER", "EVENT"].includes(type)) {
      const box = s.getBoundingClientRect();
      add(type, e.clientX - box.left, e.clientY - box.top);
    }
  };
  $("#deleteBlock").onclick = () =>
    commit(() => {
      sim.graph.nodes = sim.graph.nodes.filter((n) => n.id !== selected);
      sim.graph.edges = sim.graph.edges.filter((e) => !e.includes(selected));
      selected = null;
      draw();
    });
  function validateGraph() {
    const errors = [];
    for (const type of ["WHERE", "THEN", "RELEASE"])
      if (!sim.graph.nodes.some((n) => n.type === type))
        errors.push(`Missing ${type} block`);
    if (
      sim.source === "GPS geofence"
        ? !sim.modules.includes("NEO-6M")
        : !sim.modules.includes("HC-SR04")
    )
      errors.push("Required sensor is not installed");
    if (!sim.modules.includes("SG90")) errors.push("SG90 is not installed");
    sim.graph.nodes.forEach((n) => {
      if (!sim.graph.edges.some((e) => e.includes(n.id)))
        errors.push(`${n.type}: disconnected block`);
    });
    errors.push(...validate().errors);
    $("#graphValidation").replaceChildren();
    (errors.length ? errors : ["Graph ready · conceptual simulation"]).forEach(
      (t) => {
        let p = document.createElement("p");
        p.textContent = t;
        p.style.color = errors.length ? "#ffae72" : "#b5ff00";
        $("#graphValidation").append(p);
      }
    );
    return errors;
  }
  $("#validateScenario").onclick = validateGraph;
  $("#applyRule").onclick = () => {
    const threshold = +$("#ruleThreshold").value,
      angle = +$("#ruleAngle").value,
      release = +$("#releaseAngle").value,
      delay = +$("#ruleDelay").value;
    if (
      threshold < 2 ||
      threshold > 400 ||
      angle < 0 ||
      angle > 180 ||
      release < 0 ||
      release > 180 ||
      delay < 0 ||
      delay > 30
    ) {
      toast("Check threshold, angle and timer ranges");
      return;
    }
    commit(() => {
      Object.assign(sim, {
        threshold,
        angle,
        release,
        delay,
        enabled: $("#ruleEnabled").checked,
      });
      lastCondition = null;
      draw();
    });
    validateGraph();
  };
  function refresh() {
    if (!s.isConnected) return;
    $("#scenarioHardware").textContent =
      sim.board + " / " + sim.modules.join(" / ");
    $("#executionPreview").textContent = `${
      typeof pipelineReady === "function" && !pipelineReady()
        ? "BLOCKED · Check wiring"
        : sim.running
        ? "RUNNING"
        : "PAUSED"
    } · ${sim.source} ${
      (
        typeof ruleCondition === "function"
          ? ruleCondition()
          : sim.distance < sim.threshold
      )
        ? "TRUE"
        : "FALSE"
    } → SG90 ${sim.servo}° · ${sim.delay}s action delay`;
    s.querySelectorAll(".node-state").forEach((e) =>
      e.classList.toggle("executing", sim.running)
    );
  }
  bindControls();
  draw();
  validateGraph();
  const watch = setInterval(() => {
    if (!s.isConnected) {
      clearInterval(watch);
      return;
    }
    refresh();
  }, 250);
};
const scenarioPaint = paint;
paint = function () {
  scenarioPaint();
  if ($("#executionPreview"))
    $("#executionPreview").textContent = `${
      typeof pipelineReady === "function" && !pipelineReady()
        ? "BLOCKED · Check wiring"
        : sim.running
        ? "RUNNING"
        : "PAUSED"
    } · Sensor ${sim.distance} cm → WHERE ${
      (
        typeof ruleCondition === "function"
          ? ruleCondition()
          : sim.distance < sim.threshold
      )
        ? "TRUE"
        : "FALSE"
    } → Servo ${sim.servo}°`;
};
