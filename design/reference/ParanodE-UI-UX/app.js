const apps = [
  "Display Designer",
  "GPS Studio",
  "Wiring Studio",
  "Scenario Studio",
  "Module Store",
  "Board Manager",
];
let z = 1;
const $ = (s) => document.querySelector(s);
const data = { widgets: ["Field Station", "24.8 °C"], board: "PN Core 32" };
function toast(t) {
  $("#toast").textContent = t;
  $("#toast").style.display = "block";
  setTimeout(() => ($("#toast").style.display = "none"), 2000);
}
function drag(el, h = el) {
  h.onpointerdown = (e) => {
    if (e.target.closest("button,input,select")) return;
    const x = e.clientX - el.offsetLeft,
      y = e.clientY - el.offsetTop;
    h.setPointerCapture(e.pointerId);
    h.onpointermove = (e) => {
      el.style.left = Math.max(0, e.clientX - x) + "px";
      el.style.top = Math.max(0, e.clientY - y) + "px";
    };
    h.onpointerup = () => (h.onpointermove = null);
  };
}
apps.forEach((n, i) => {
  $("#rail").insertAdjacentHTML(
    "beforeend",
    `<button onclick="openApp(${i})" title="${n}">${
      ["▣", "⌖", "⌁", "⋈", "▦", "▤"][i]
    }</button>`
  );
  $("#launchCards").insertAdjacentHTML(
    "beforeend",
    `<button class="launch" onclick="openApp(${i})"><i>0${
      i + 1
    } ↗</i><strong>${n}</strong><small>Open studio</small></button>`
  );
});
$("#launcher").onclick = () =>
  document
    .querySelectorAll(".window")
    .forEach((w) => w.classList.add("hidden"));
$("#rename").onclick = () => {
  const n = prompt("Project name", $("#projectLabel").textContent);
  if (n) $("#projectLabel").textContent = n;
};
setInterval(
  () => ($("#clock").textContent = new Date().toLocaleTimeString("en-GB")),
  1000
);
function board() {
  return '<div class="board"><div class="usb"></div><div class="chip">ParanodE<br>CORE 32<br>DEMO</div></div>';
}
function openApp(i) {
  let w = $("#w" + i);
  if (w) {
    w.classList.remove("hidden");
    w.style.zIndex = ++z;
    return;
  }
  w = document.createElement("section");
  w.className = "window";
  w.id = "w" + i;
  w.style.zIndex = ++z;
  w.innerHTML = `<div class="titlebar"><strong>${
    apps[i]
  }</strong><small>Shared project / interactive demo</small><span class="spacer"></span><button class="min">—</button><button class="maximise">□</button><button class="close">×</button></div><div class="toolbar"><span class="badge">SIMULATED</span><span>${
    $("#projectLabel").textContent
  } / ${
    data.board
  }</span><span class="spacer"></span><button class="save">Save project</button></div><div class="body"><div class="panel" id="left${i}"></div><div class="stage" id="stage${i}"></div><div class="panel right" id="right${i}"></div></div><div class="footnote">Local UI prototype · Fictional hardware profiles · No backend or hardware integration</div>`;
  $("#desktop").append(w);
  drag(w, w.querySelector(".titlebar"));
  w.onpointerdown = () => (w.style.zIndex = ++z);
  w.querySelector(".min").onclick = () => w.classList.add("hidden");
  w.querySelector(".maximise").onclick = () => w.classList.toggle("max");
  w.querySelector(".close").onclick = () => {
    w.remove();
    $("#task" + i).remove();
  };
  w.querySelector(".save").onclick = () => {
    localStorage.setItem("paranode-demo", JSON.stringify(data));
    toast("Demo project saved locally");
  };
  $("#tasks").insertAdjacentHTML(
    "beforeend",
    `<button id="task${i}" onclick="openApp(${i})">${apps[i]}</button>`
  );
  render(i);
}
function render(i) {
  const l = $("#left" + i),
    s = $("#stage" + i),
    r = $("#right" + i);
  if (i === 0) {
    l.innerHTML =
      "<h3>Widget library</h3>" +
      ["Text label", "25 °C", "▰ 78%", "● Online"]
        .map((t) => `<button draggable="true">${t}</button>`)
        .join("") +
      '<h3>Layers</h3><div id="layers"></div>';
    s.innerHTML =
      '<div class="sectiontitle">Device canvas / 360 × 240</div><div class="screen"></div><button id="preview">▶ Live preview</button>';
    r.innerHTML =
      '<h3>Properties</h3><label>Text</label><input id="text"><label>Color</label><input type="color" id="color" value="#b5ff00"><label>Size</label><input type="range" id="size" min="12" max="44"><button id="delete">Delete selected</button>';
    let selected;
    function add(t) {
      let el = document.createElement("div");
      el.className = "widget";
      el.textContent = t;
      el.style.top = s.querySelectorAll(".widget").length * 45 + 15 + "px";
      el.style.left = "20px";
      s.querySelector(".screen").append(el);
      drag(el);
      el.onclick = () => {
        selected = el;
        $("#text").value = el.textContent;
      };
      let b = document.createElement("button");
      b.textContent = t;
      b.onclick = () => el.click();
      $("#layers").append(b);
    }
    data.widgets.forEach(add);
    l.querySelectorAll("button").forEach((b) => {
      b.onclick = () => add(b.textContent);
      b.ondragstart = (e) => e.dataTransfer.setData("text", b.textContent);
    });
    s.ondragover = (e) => e.preventDefault();
    s.ondrop = (e) => {
      e.preventDefault();
      add(e.dataTransfer.getData("text"));
    };
    $("#text").oninput = (e) => {
      if (selected) selected.textContent = e.target.value;
    };
    $("#color").oninput = (e) => {
      if (selected) selected.style.color = e.target.value;
    };
    $("#size").oninput = (e) => {
      if (selected) selected.style.fontSize = e.target.value + "px";
    };
    $("#delete").onclick = () => {
      if (selected) {
        selected.remove();
        selected = null;
      }
    };
    $("#preview").onclick = (e) => {
      e.target.classList.toggle("active");
      s.querySelector(".screen").style.boxShadow = e.target.classList.contains(
        "active"
      )
        ? "0 0 30px #b5ff0040"
        : "";
    };
  }
  if (i === 1) {
    l.innerHTML =
      '<h3>Route control</h3><b>North Ridge Survey</b><p>Demo route · 2.4 km</p><button id="play">▶ Play / pause</button><button id="fence">Toggle geofence</button><label>Playback</label><input id="position" type="range" min="0" max="100" value="0">';
    s.innerHTML =
      '<svg viewBox="0 0 700 500" class="map"><defs><pattern id="roads" width="80" height="75" patternUnits="userSpaceOnUse"><path d="M0 20H80M25 0V75" stroke="#34452f" stroke-width="8"/></pattern></defs><rect width="700" height="500" fill="url(#roads)"/><path d="M0 400Q200 180 400 330T700 180" fill="none" stroke="#29484b" stroke-width="45"/><text x="70" y="70">NORTH RIDGE / DEMO MAP</text><circle id="geo" cx="350" cy="250" r="110" fill="#b5ff0015" stroke="#b5ff00" stroke-dasharray="8"/><path d="M100 350L520 100" stroke="#b5ff00" stroke-width="4"/><circle id="marker" cx="100" cy="350" r="9" fill="white"/></svg>';
    r.innerHTML =
      '<h3>Telemetry</h3><span class="badge">SIMULATED</span><label>Latitude</label><div class="metric" id="lat">35.7219</div><label>Longitude</label><div class="metric">51.3347</div><div class="row">Altitude <b>1,280 m</b></div><div class="row">Speed <b>18 km/h</b></div>';
    let timer;
    function update() {
      let n = +$("#position").value;
      $("#marker").setAttribute("cx", 100 + n * 4.2);
      $("#marker").setAttribute("cy", 350 - n * 2.5);
      $("#lat").textContent = (35.7219 + n * 0.0001).toFixed(4);
    }
    $("#position").oninput = update;
    $("#play").onclick = () => {
      if (timer) {
        clearInterval(timer);
        timer = null;
      } else
        timer = setInterval(() => {
          if (!s.isConnected) return clearInterval(timer);
          $("#position").value = (+$("#position").value + 1) % 101;
          update();
        }, 180);
    };
    $("#fence").onclick = () => $("#geo").classList.toggle("hidden");
  }
  if (i === 2) {
    l.innerHTML =
      '<h3>Hardware catalog</h3><button draggable="true" id="sensor">⊞ Temperature sensor</button><p>Drag onto canvas or click to add. Select two pins to connect.</p><button id="flip">↻ Front / back</button><button id="validate">Validate demo wiring</button>';
    s.innerHTML =
      board() +
      '<div class="pins">' +
      ["3V3", "GND", "GPIO 21", "GPIO 22"]
        .map((p) => `<button class="pin">${p}</button>`)
        .join("") +
      '</div><div id="sensors"></div>';
    r.innerHTML =
      '<h3>Pin mapping</h3><div id="mapping"></div><label>Power budget / demo</label><div class="metric">42 / 500 mA</div><progress value="42" max="500"></progress><p id="validation">Not checked</p>';
    let first;
    function add() {
      $("#sensors").innerHTML =
        '<div class="card" style="margin-top:30px">Temperature sensor<div class="pins"><button class="pin">VCC</button><button class="pin">GND</button><button class="pin">SDA</button></div></div>';
    }
    $("#sensor").onclick = add;
    $("#sensor").ondragstart = (e) => e.dataTransfer.setData("text", "sensor");
    s.ondragover = (e) => e.preventDefault();
    s.ondrop = (e) => {
      e.preventDefault();
      add();
    };
    s.onclick = (e) => {
      if (e.target.classList.contains("pin")) {
        e.target.classList.add("active");
        if (first) {
          $("#mapping").insertAdjacentHTML(
            "beforeend",
            `<div class="row" style="color:#b5ff00">${first} ━ ${e.target.textContent}</div>`
          );
          first = null;
        } else first = e.target.textContent;
      }
    };
    $("#flip").onclick = () =>
      (s.querySelector(".chip").textContent = s
        .querySelector(".chip")
        .textContent.includes("BACK")
        ? "ParanodE CORE 32"
        : "BACK / PIN ROUTING");
    $("#validate").onclick = () =>
      ($("#validation").textContent = $("#mapping").children.length
        ? "Demo connections recorded. Electrical validation is simulated."
        : "Connect pins first.");
  }
  if (i === 3) {
    l.innerHTML =
      "<h3>Behavior blocks</h3>" +
      ["WHERE", "THEN", "RELEASE"]
        .map((t) => `<button>${t}</button>`)
        .join("") +
      '<label>Threshold °C</label><input id="threshold" type="number" value="30"><label>Timer seconds</label><input id="timer" type="number" value="5" min="0"><button id="run">▶ Simulate</button>';
    r.innerHTML =
      '<h3>Simulation</h3><label>Temperature</label><input id="temp" type="range" min="0" max="60" value="35"><div id="result">Ready</div>';
    let n = 0;
    function add(t) {
      let e = document.createElement("div");
      e.className = "node";
      e.style.left = 20 + (n % 3) * 185 + "px";
      e.style.top = 55 + Math.floor(n / 3) * 145 + "px";
      e.innerHTML = `<strong>${t}</strong><p>${
        t === "WHERE"
          ? "Temperature > threshold"
          : t === "THEN"
          ? "Activate cooling"
          : "Reset after timer"
      }</p>`;
      s.append(e);
      drag(e);
      n++;
    }
    ["WHERE", "THEN", "RELEASE"].forEach(add);
    l.querySelectorAll("button").forEach((b, j) => {
      if (j < 3) b.onclick = () => add(b.textContent);
    });
    $("#run").onclick = () =>
      ($("#result").textContent =
        +$("#temp").value > +$("#threshold").value
          ? `WHERE true → THEN cooling active → RELEASE after ${
              $("#timer").value
            }s (simulated)`
          : "WHERE false → output idle");
  }
  if (i === 4) {
    l.innerHTML =
      '<h3>Catalog filters</h3><input id="search" placeholder="Search modules"><select id="category"><option>All</option><option>Sensors</option><option>Displays</option><option>Connectivity</option></select><label><input id="compatible" type="checkbox" style="width:auto"> Compatible only</label>';
    r.innerHTML =
      '<h3>Module details</h3><div id="details">Select a module to inspect its demonstration specifications.</div>';
    const modules = [
      ["Climate Sensor", "Sensors", true],
      ["OLED 128 × 64", "Displays", true],
      ["GNSS Receiver", "Connectivity", true],
      ["Industrial LCD", "Displays", false],
    ];
    let installed = new Set();
    function list() {
      s.innerHTML = '<div class="grid"></div>';
      modules
        .filter(
          (m) =>
            m[0].toLowerCase().includes($("#search").value.toLowerCase()) &&
            ($("#category").value === "All" || m[1] === $("#category").value) &&
            (!$("#compatible").checked || m[2])
        )
        .forEach((m) => {
          let c = document.createElement("div");
          c.className = "card";
          c.innerHTML = `<div style="font-size:50px;color:#b5ff00;text-align:center">⊞</div><span class="badge">${
            m[1]
          }</span><h3>${m[0]}</h3><p>${
            m[2] ? "Compatible" : "Alternate board required"
          } · Demo hardware</p><button>${
            installed.has(m[0]) ? "Remove" : "Install"
          }</button> <button>Details</button>`;
          c.querySelectorAll("button")[0].onclick = () => {
            installed.has(m[0]) ? installed.delete(m[0]) : installed.add(m[0]);
            list();
          };
          c.querySelectorAll("button")[1].onclick = () =>
            ($("#details").textContent =
              m[0] +
              " / Fictional demo profile · 3.3 V · Digital interface. Installation changes prototype state only.");
          s.firstChild.append(c);
        });
    }
    list();
    ["search", "category", "compatible"].forEach(
      (id) => ($("#" + id).oninput = list)
    );
  }
  if (i === 5) {
    l.innerHTML =
      '<h3>Board profiles</h3><button id="core">PN Core 32</button><button id="nano">PN Nano</button><p>Fictional demonstration hardware</p><button id="connect">Connect simulated USB</button>';
    s.innerHTML =
      '<h2 id="boardname">' +
      data.board +
      "</h2>" +
      board() +
      '<div class="pins">' +
      ["3V3", "GND", "VIN", "GPIO 21", "GPIO 22", "RX", "TX"]
        .map((p) => `<button class="pin">${p}</button>`)
        .join("") +
      '</div><p id="pininfo">Select a pin</p>';
    r.innerHTML =
      '<h3>Specifications</h3><div class="row">Logic <b>3.3 V</b></div><div class="row">Flash <b>4 MB</b></div><div class="row">Digital pins <b>22</b></div><label>USB status</label><span id="usb" class="badge">Disconnected</span><label>Device alias</label><input id="alias" value="Field controller"><button id="apply">Apply configuration</button>';
    ["core", "nano"].forEach(
      (id) =>
        ($("#" + id).onclick = () => {
          data.board = $("#" + id).textContent;
          $("#boardname").textContent = data.board;
          toast("Shared board selection updated");
        })
    );
    let connected = false;
    $("#connect").onclick = () => {
      $("#usb").textContent = (connected = !connected)
        ? "Simulated connection"
        : "Disconnected";
    };
    s.querySelectorAll(".pin").forEach(
      (p) =>
        (p.onclick = () =>
          ($("#pininfo").textContent =
            p.textContent + " / Demo pin profile / 3.3 V logic"))
    );
    $("#apply").onclick = () => {
      data.alias = $("#alias").value;
      toast("Demo configuration applied");
    };
  }
}
openApp(0);
