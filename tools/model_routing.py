"""Capability-aware model routing. Never invent model availability or token metrics."""

import hashlib, json, queue, subprocess, threading, time

ROUTES = (("gpt-6-luna", "low"), ("gpt-6.2-sol", "medium"), ("gpt-6.2-astra", "high"))
TIERS = {"routine": 0, "engineering": 1, "critical": 2}


def discover(command, cwd, timeout=30):
    """Use the installed CLI's authenticated app-server protocol, no inference calls."""
    process = subprocess.Popen(
        [*command, "app-server"],
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    incoming = queue.Queue()

    def drain():
        for line in process.stdout:
            try:
                incoming.put(json.loads(line))
            except ValueError:
                pass
        incoming.put(None)

    threading.Thread(target=drain, daemon=True).start()
    sequence = 0
    deadline = time.monotonic() + timeout

    def send(value):
        process.stdin.write(json.dumps(value) + "\n")
        process.stdin.flush()

    def request(method, params):
        nonlocal sequence
        sequence += 1
        identifier = sequence
        send({"id": identifier, "method": method, "params": params})
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("Model discovery timed out; no model selected.")
            try:
                event = incoming.get(timeout=remaining)
            except queue.Empty:
                raise RuntimeError("Model discovery timed out; no model selected.")
            if event is None:
                raise RuntimeError("CLI model discovery ended unexpectedly.")
            if not isinstance(event, dict) or event.get("id") != identifier:
                continue
            if "error" in event:
                raise RuntimeError(
                    "CLI model discovery failed: "
                    + str(event["error"].get("message", "unknown error"))[:500]
                )
            return event["result"]

    try:
        request(
            "initialize",
            {"clientInfo": {"name": "paranode-development", "version": "1.0.0"}},
        )
        send({"method": "initialized", "params": {}})
        account = request("account/read", {"refreshToken": False})
        if not account.get("account"):
            raise RuntimeError(
                "Authenticated account is unavailable; no model selected."
            )
        fingerprint = hashlib.sha256(
            json.dumps(account["account"], sort_keys=True).encode()
        ).hexdigest()
        models = {}
        cursor = None
        seen = set()
        for _ in range(20):
            params = {"includeHidden": False, "limit": 100}
            if cursor:
                params["cursor"] = cursor
            result = request("model/list", params)
            for model in result.get("data", []):
                if model.get("hidden"):
                    continue
                identifier = model.get("model")
                efforts = [
                    entry["reasoningEffort"]
                    for entry in model.get("supportedReasoningEfforts", [])
                    if isinstance(entry, dict)
                    and isinstance(entry.get("reasoningEffort"), str)
                ]
                if isinstance(identifier, str) and efforts:
                    models[identifier] = efforts
            cursor = result.get("nextCursor")
            if not cursor:
                break
            if cursor in seen:
                raise RuntimeError("Repeated model discovery cursor.")
            seen.add(cursor)
        else:
            raise RuntimeError("Model discovery exceeded page limit.")
        if not models:
            raise RuntimeError("CLI returned no usable model/reasoning combinations.")
        return {
            "source": "authenticated-cli-model-list",
            "captured_epoch": time.time(),
            "account_fingerprint": fingerprint,
            "models": models,
        }
    finally:
        if process.stdin:
            process.stdin.close()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=5)
        process.stdout.close()


def select(task, entry, inventory):
    tier = task.get("routing", "engineering")
    if tier not in TIERS:
        raise ValueError("Unknown task routing tier.")
    minimum = max(TIERS[tier], entry.get("routing_level", 0))
    excluded = set(entry.get("unsupported_models", []))
    prior = entry.get("session_route") or {}
    if (
        entry.get("session_id")
        and prior.get("level", -1) >= minimum
        and prior.get("model") not in excluded
        and prior.get("reasoning_effort")
        in inventory.get("models", {}).get(prior.get("model"), [])
        and prior.get("account_fingerprint") == inventory["account_fingerprint"]
    ):
        return dict(prior)
    for level in range(minimum, len(ROUTES)):
        model, effort = ROUTES[level]
        if model not in excluded and effort in inventory.get("models", {}).get(
            model, []
        ):
            return {
                "model": model,
                "reasoning_effort": effort,
                "level": level,
                "tier": tier,
                "source": inventory["source"],
                "account_fingerprint": inventory["account_fingerprint"],
            }
    raise RuntimeError(
        "No authenticated supported model meets this task routing tier; acceptance is unchanged."
    )


def unsupported(message):
    import re

    return bool(
        re.search(
            r"model.{0,100}(not supported|not available|not found|does not exist|not authorized)|unsupported model",
            message or "",
            re.I,
        )
    )


def escalate(entry, route):
    """One failed acceptance at this tier may move to the next tier; never quota errors."""
    next_level = route["level"] + 1
    if next_level >= len(ROUTES):
        return False
    entry["routing_level"] = next_level
    return True


def agent_arguments(command, session, route, schema, report):
    arguments = [*command, "exec"]
    if session:
        arguments += ["resume", session]
    return arguments + [
        "--model",
        route["model"],
        "-c",
        "model_reasoning_effort=" + json.dumps(route["reasoning_effort"]),
        "--json",
        "-c",
        'sandbox_mode="workspace-write"',
        "-c",
        'approval_policy="never"',
        "--output-schema",
        str(schema),
        "-o",
        str(report),
        "-",
    ]
