// Enhancements share the original workspace and its window lifecycle.
let snapshot;
try {
  snapshot = JSON.parse(localStorage.getItem("paranode-complete") || "null");
} catch {}
if (snapshot) {
  Object.assign(data, snapshot.data);
  $("#projectLabel").textContent = snapshot.project || "Field Station";
}
const originalRender = render;
render = function (i) {
  originalRender(i);
  enhance(i);
};
const originalOpen = openApp;
openApp = function (i) {
  originalOpen(i);
  syncContext();
};
function syncContext() {
  document.querySelectorAll(".toolbar").forEach((t) => {
    const label = t.querySelector(".badge").nextElementSibling;
    label.textContent = $("#projectLabel").textContent + " / " + data.board;
  });
  if ($("#boardname")) $("#boardname").textContent = data.board;
}
function capture() {
  const display = $("#stage0 .screen");
  if (display)
    data.display = [...display.children].map((e) => ({
      text: e.textContent,
      style: e.getAttribute("style"),
    }));
  data.widgets = data.display?.map((w) => w.text) || data.widgets;
  data.project = $("#projectLabel").textContent;
  localStorage.setItem(
    "paranode-complete",
    JSON.stringify({ project: data.project, data })
  );
  $("#status").textContent = "Saved " + new Date().toLocaleTimeString("en-GB");
  toast("Workspace saved locally");
}
document.addEventListener("click", (e) => {
  if (e.target.closest(".save")) capture();
  if (e.target.matches("#core,#nano")) syncContext();
});
$("#rename").onclick = () => {
  let n = prompt("Project name", $("#projectLabel").textContent);
  if (n?.trim()) {
    $("#projectLabel").textContent = n.trim();
    syncContext();
    capture();
  }
};
const actions = document.createElement("div");
actions.className = "workspace-actions";
actions.innerHTML =
  '<button id="exportProject">↓ Export</button><button id="importProject">↑ Import</button><button id="tileWindows">▥ Tile</button><input type="file" id="projectFile" accept="application/json" hidden>';
$("header").insertBefore(actions, $("header .spacer"));
$("#exportProject").onclick = () => {
  capture();
  let a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([localStorage.getItem("paranode-complete")], {
      type: "application/json",
    })
  );
  a.download = "paranode-project.json";
  a.click();
  URL.revokeObjectURL(a.href);
};
$("#importProject").onclick = () => $("#projectFile").click();
$("#projectFile").onchange = async (e) => {
  try {
    let v = JSON.parse(await e.target.files[0].text());
    if (
      !v.data ||
      !Array.isArray(v.data.widgets) ||
      typeof v.project !== "string"
    )
      throw Error();
    localStorage.setItem("paranode-complete", JSON.stringify(v));
    location.reload();
  } catch {
    toast("Invalid project file");
  }
};
$("#tileWindows").onclick = () => {
  const wins = [...document.querySelectorAll(".window:not(.hidden)")];
  wins.forEach((w, i) => {
    w.classList.remove("max");
    w.style.cssText = `left:${(i % 2) * 50}%;top:${
      Math.floor(i / 2) * Math.max(33, 100 / Math.ceil(wins.length / 2))
    }%;width:50%;height:${100 / Math.ceil(wins.length / 2)}%;z-index:${++z}`;
  });
};
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "s") {
    e.preventDefault();
    capture();
  }
  if (e.key === "Escape")
    document
      .querySelectorAll(".window")
      .forEach((w) => w.classList.remove("max"));
});
function enhance(i) {
  const w = $("#w" + i),
    l = $("#left" + i),
    s = $("#stage" + i),
    r = $("#right" + i);
  w.querySelector(".titlebar").ondblclick = (e) => {
    if (!e.target.closest("button")) w.classList.toggle("max");
  };
  for (const [sel, name] of [
    [".min", "Minimize"],
    [".maximise", "Maximize"],
    [".close", "Close"],
  ])
    w.querySelector(sel).setAttribute("aria-label", name);
  const dock = document.createElement("button");
  dock.textContent = "Inspector";
  dock.onclick = () => r.classList.toggle("hidden");
  w.querySelector(".toolbar").append(dock);
  if (i === 0) {
    if (data.display)
      s.querySelectorAll(".widget").forEach((e, j) =>
        e.setAttribute("style", data.display[j]?.style || "")
      );
    let screen = s.querySelector(".screen");
    const resolution = document.createElement("select");
    resolution.innerHTML =
      "<option>360 × 240</option><option>480 × 320</option><option>240 × 240</option>";
    resolution.onchange = () => {
      let [x, y] = resolution.value.split(" × ").map(Number);
      screen.style.width = x + "px";
      screen.style.height = y + "px";
    };
    w.querySelector(".toolbar").append(resolution);
    r.insertAdjacentHTML(
      "beforeend",
      '<label>Font family</label><select id="fontFamily"><option>Segoe UI</option><option>Consolas</option><option>Arial</option></select><button id="duplicateWidget">Duplicate selected</button>'
    );
    let selected;
    s.addEventListener("click", (e) => {
      if (e.target.classList.contains("widget")) {
        s.querySelectorAll(".widget").forEach((v) =>
          v.classList.remove("selected")
        );
        selected = e.target;
        selected.classList.add("selected");
      }
    });
    $("#fontFamily").onchange = (e) => {
      if (selected) selected.style.fontFamily = e.target.value;
    };
    $("#duplicateWidget").onclick = () => {
      if (!selected) return;
      let clone = selected.cloneNode(true);
      clone.style.top = parseInt(selected.style.top || 0) + 20 + "px";
      clone.style.left = parseInt(selected.style.left || 0) + 20 + "px";
      screen.append(clone);
      drag(clone);
      clone.onclick = () => {
        $("#text").value = clone.textContent;
      };
      clone.addEventListener("input", capture);
    };
    $("#text").addEventListener("input", (e) => {
      if (selected) selected.textContent = e.target.value;
    });
    const observer = new MutationObserver(() => {
      const layers = $("#layers");
      if (!layers || !screen.isConnected) { observer.disconnect(); return; }
      layers.replaceChildren();
      screen.querySelectorAll(".widget").forEach((el) => {
        let b = document.createElement("button");
        b.textContent = el.textContent;
        b.onclick = () => el.click();
        layers.append(b);
      });
    });
    observer.observe(screen, {
      childList: true,
      subtree: true,
      characterData: true,
    });
  }
  if (i === 1) {
    r.insertAdjacentHTML(
      "beforeend",
      '<label>Geofence radius</label><input id="radius" type="range" min="40" max="190" value="110"><label>Map zoom</label><input id="mapZoom" type="range" min="1" max="3" step="0.1" value="1"><p>Illustrative local map. No external map service.</p>'
    );
    $("#radius").oninput = (e) => $("#geo").setAttribute("r", e.target.value);
    $("#mapZoom").oninput = (e) =>
      (s.querySelector("svg").style.transform = `scale(${e.target.value})`);
    $("#position").addEventListener("input", () => {
      r.querySelectorAll(".metric")[1].textContent = (
        51.3347 +
        Number($("#position").value) * 0.00012
      ).toFixed(4);
    });
  }
  if (i === 2) {
    s.style.position = "relative";
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "wire-overlay");
    s.append(svg);
    let start;
    const connections = [];
    s.addEventListener("click", (e) => {
      if (!e.target.classList.contains("pin")) return;
      if (!start) {
        start = e.target;
        return;
      }
      if (start === e.target) {
        start = null;
        return;
      }
      const a = start,
        b = e.target;
      connections.push([a, b]);
      start = null;
      draw();
    });
    function draw() {
      svg.replaceChildren();
      connections.forEach(([a, b], j) => {
        if (!a.isConnected || !b.isConnected) return;
        const ar = a.getBoundingClientRect(),
          br = b.getBoundingClientRect(),
          sr = s.getBoundingClientRect();
        let p = document.createElementNS(svg.namespaceURI, "path");
        const x = ar.left - sr.left + ar.width / 2,
          y = ar.top - sr.top + ar.height / 2,
          x2 = br.left - sr.left + br.width / 2,
          y2 = br.top - sr.top + br.height / 2;
        p.setAttribute(
          "d",
          `M${x} ${y} C${x} ${y + 70},${x2} ${y2 - 70},${x2} ${y2}`
        );
        p.setAttribute("stroke", ["#b5ff00", "#56caff", "#ffb454"][j % 3]);
        svg.append(p);
      });
    }
    new ResizeObserver(draw).observe(s);
    r.insertAdjacentHTML(
      "beforeend",
      '<button id="clearWires">Clear connections</button>'
    );
    $("#clearWires").onclick = () => {
      connections.length = 0;
      draw();
      $("#mapping").replaceChildren();
      s.querySelectorAll(".pin").forEach((p) => p.classList.remove("active"));
    };
  }
  if (i === 4) {
    r.insertAdjacentHTML(
      "beforeend",
      '<h3 style="margin-top:24px">Installed modules</h3><div id="installedList"></div>'
    );
    data.installed = data.installed || [];
    const update = () => {
      $("#installedList").textContent =
        data.installed.join(", ") || "No modules installed";
    };
    update();
    s.addEventListener("click", (e) => {
      if (e.target.tagName !== "BUTTON") return;
      const c = e.target.closest(".card");
      if (!c) return;
      const name = c.querySelector("h3").textContent;
      if (e.target.textContent === "Remove") {
        if (!data.installed.includes(name)) data.installed.push(name);
      } else if (e.target.textContent === "Install")
        data.installed = data.installed.filter((n) => n !== name);
      update();
    });
  }
  if (i === 5) {
    $("#alias").value = data.alias || "Field controller";
    r.insertAdjacentHTML(
      "beforeend",
      '<label>Demo serial speed</label><select id="baud"><option>115200</option><option>9600</option><option>57600</option></select><p>USB state is simulated. No device access is requested.</p>'
    );
    $("#apply").addEventListener("click", () => {
      data.baud = $("#baud").value;
      capture();
    });
  }
}
enhance(0);
syncContext();
