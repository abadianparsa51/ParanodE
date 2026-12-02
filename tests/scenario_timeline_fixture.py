"""A sensorless UPM scenario with two subscriptions and a scheduled servo."""
from engine.project import new_project


def event_guard():
    return {"kind": "event", "id": "advance"}


def transitions():
    return [
        {"variable": "phase", "from": "idle", "to": "armed", "when": event_guard()},
        {"variable": "phase", "from": "idle", "to": "running", "when": event_guard()},
        {"variable": "phase", "from": "armed", "to": "running"},
        {"variable": "phase", "from": "running", "to": "idle", "when": event_guard()},
    ]


def rule(uid, runtime, actions, release=None):
    return {"uid": uid, "composer": {
        "where": {"kind": "always"}, "runtime": runtime, "actions": actions,
        "release": release or {"mode": "immediate"},
    }}


def project():
    state = rule("phase-monitor", {
        "variables": [
            {"id": "phase", "type": "state", "states": ["idle", "armed", "running"], "initial": "idle"},
            {"id": "ready", "type": "boolean", "initial": False},
        ],
        "effects": [{"target": "ready", "delayMs": 100, "value": {"kind": "literal", "value": True}}],
        "events": [{"id": "advance", "external": True}], "transitions": transitions(),
    }, [])
    scheduled = rule("servo-schedule", {
        "functions": [{"id": "double", "params": [{"id": "x", "type": "number"}], "returns": "number",
                       "body": {"kind": "operator", "op": "mul", "args": [
                           {"kind": "argument", "id": "x"}, {"kind": "literal", "value": 2}]}}],
        "parameters": [{"id": "angle", "type": "number", "initial": 30, "min": 0, "max": 90}],
        "arbitration": "sum", "schedule": {"startMs": 100, "everyMs": 300, "endMs": 800}, "timeoutMs": 200,
    }, [{"target": "sg90", "value": 0, "delayMs": 100,
         "expression": {"kind": "call", "id": "double", "args": [{"kind": "parameter", "id": "angle"}]}}],
        {"mode": "duration", "ms": 300})
    pulse = rule("servo-event", {
        "events": [{"id": "kick", "external": True}], "trigger": "kick", "priority": 1, "arbitration": "sum",
    }, [{"target": "sg90", "value": 15}])
    model = new_project()
    model.update(modules=["sg90"], interval=100, rules=[{"uid": "disabled", "enabled": False}, state, scheduled, pulse])
    return model
