(function (root) {
  const clone = (v) => JSON.parse(JSON.stringify(v));
  function distance(a, b) {
    const rad = Math.PI / 180,
      dlat = (b.lat - a.lat) * rad,
      dlon = (b.lon - a.lon) * rad;
    const h =
      Math.sin(dlat / 2) ** 2 +
      Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dlon / 2) ** 2;
    return 6371000 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));
  }
  function graphErrors(g) {
    const errors = [],
      ids = new Set(g.nodes.map((n) => n.id)),
      incoming = new Map(g.nodes.map((n) => [n.id, 0]));
    for (const [a, b] of g.edges) {
      if (!ids.has(a) || !ids.has(b))
        errors.push("Connection references a missing node");
      else incoming.set(b, incoming.get(b) + 1);
    }
    const queue = [...incoming].filter((x) => !x[1]).map((x) => x[0]);
    let count = 0;
    while (queue.length) {
      const id = queue.shift();
      count++;
      g.edges
        .filter((e) => e[0] === id)
        .forEach(([, b]) => {
          incoming.set(b, incoming.get(b) - 1);
          if (!incoming.get(b)) queue.push(b);
        });
    }
    if (count !== g.nodes.length) errors.push("Graph contains a cycle");
    return errors;
  }
  function runGraph(g, signals, previous = {}, now = 0) {
    const errors = graphErrors(g),
      states = {},
      outputs = {},
      timers = {},
      events = [];
    if (errors.length) return { states, outputs, timers, events, errors };
    const done = new Set();
    function visit(n) {
      if (done.has(n.id)) return states[n.id];
      done.add(n.id);
      const parents = g.edges
        .filter((e) => e[1] === n.id)
        .map((e) => g.nodes.find((n) => n.id === e[0]));
      const inputs = parents.map(visit);
      const p = n.props || {},
        prior = previous[n.id] || {},
        input = parents.length ? inputs.every((v) => v.active) : true;
      let active = false,
        waiting = false,
        since = prior.since ?? now;
      const value = signals[p.signal || "distance"];
      if (n.type === "WHERE") {
        const a = Number(value),
          b = Number(p.threshold ?? 20);
        active =
          input &&
          (p.operator === ">"
            ? a > b
            : p.operator === "="
            ? a === b
            : p.operator === "true"
            ? !!value
            : a < b);
      } else if (n.type === "EVENT") {
        active = input && value !== prior.value && prior.initialized === true;
      } else if (n.type === "TIMER") {
        since = input ? (prior.input ? since : now) : now;
        active =
          input && now - since >= Math.max(0, Number(p.seconds ?? 0)) * 1000;
        waiting = input && !active;
        timers[n.id] = waiting ? since + Number(p.seconds || 0) * 1000 : null;
      } else if (n.type === "RELEASE") {
        active = parents.length ? !inputs.every((v) => v.active) : true;
        if (active) outputs[p.target || "servo"] = Number(p.value ?? 0);
      } else if (n.type === "THEN") {
        active = input;
        if (active) outputs[p.target || "servo"] = Number(p.value ?? 90);
      }
      const st = { active, waiting, since, input, value, initialized: true };
      states[n.id] = st;
      if (active !== prior.active || waiting !== prior.waiting)
        events.push(
          `${n.type} #${n.id}: ${
            waiting ? "WAITING" : active ? "ACTIVE" : "IDLE"
          }`
        );
      return st;
    }
    g.nodes.forEach(visit);
    return { states, outputs, timers, events, errors };
  }
  function netModel(board) {
    const parent = new Map(),
      rails = new Map();
    function find(a) {
      if (!parent.has(a)) parent.set(a, a);
      if (parent.get(a) !== a) parent.set(a, find(parent.get(a)));
      return parent.get(a);
    }
    function join(a, b) {
      parent.set(find(a), find(b));
    }
    for (const side of ["a", "b"])
      for (let row = 1; row <= 10; row++)
        for (let col = 1; col < 5; col++)
          join(`${side}${row}:0`, `${side}${row}:${col}`);
    for (const rail of ["+", "-"])
      for (let i = 1; i < 20; i++) join(`rail${rail}:0`, `rail${rail}:${i}`);
    (board?.jumpers || []).forEach((e) => join(e[0], e[1]));
    for (const [anchor, v] of Object.entries(board?.supplies || {})) {
      const net = find(anchor);
      if (!rails.has(net)) rails.set(net, new Set());
      rails.get(net).add(v);
    }
    return {
      same: (a, b) => find(a) === find(b),
      voltage: (a) => [...(rails.get(find(a)) || [])],
      errors: [...rails]
        .filter(([, v]) => v.size > 1)
        .map(([net]) => `Short circuit on ${net}: incompatible power rails`),
    };
  }
  const api = { clone, distance, runGraph, graphErrors, netModel };
  if (typeof module !== "undefined") module.exports = api;
  root.ParanodeEngine = api;
})(typeof window === "undefined" ? globalThis : window);
