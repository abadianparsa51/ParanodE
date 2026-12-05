"""Validate structured receiver observations and derive project-scoped GPS status."""

import math
import re
import json

FIELDS = (
    "latitude",
    "longitude",
    "altitude",
    "speed",
    "heading",
    "utc",
    "satellites",
    "hdop",
    "quality",
)
BOUNDS = (
    (-90, 90),
    (-180, 180),
    (-20000, 100000),
    (0, 500),
    (0, 360),
    None,
    (0, 99),
    (0, 999),
    (0, 8),
)


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS gps_observations (
        sequence INTEGER PRIMARY KEY, device_id TEXT, topology TEXT NOT NULL,
        revision TEXT NOT NULL, at INTEGER NOT NULL, document TEXT NOT NULL
    )""")
    db.execute(
        "CREATE INDEX IF NOT EXISTS gps_topology ON gps_observations(topology, sequence)"
    )


def record(db, device, observation):
    db.execute(
        """INSERT INTO gps_observations(device_id, topology, revision, at, document)
        VALUES (?, ?, ?, ?, ?)""",
        (
            device.get("id"),
            device["topology"],
            device["revision"],
            observation["at"],
            json.dumps(observation, allow_nan=False),
        ),
    )
    db.execute(
        """DELETE FROM gps_observations WHERE sequence <= (
        SELECT sequence FROM gps_observations ORDER BY sequence DESC LIMIT 1 OFFSET 10000)"""
    )


def history(db, topology):
    return [
        {
            "device_id": row["device_id"],
            "topology": row["topology"],
            "revision": row["revision"],
            **json.loads(row["document"]),
        }
        for row in db.execute(
            "SELECT * FROM gps_observations WHERE topology = ? ORDER BY sequence DESC LIMIT 1000",
            (topology,),
        )
    ]


def parse(line, now):
    parts = line.split()
    if len(parts) != 12 or parts[:2] != ["GPS", "neo-6m"]:
        raise ValueError("Invalid GPS record.")
    state = parts[2]
    if state not in ("valid", "waiting", "invalid", "disconnected"):
        raise ValueError("Invalid GPS state.")
    result = {"state": state, "at": now}
    for key, raw, bounds in zip(FIELDS, parts[3:], BOUNDS):
        if raw in ("NA", "-") or raw == "-1" and key in ("satellites", "quality"):
            value = None
        elif key == "utc":
            if not re.fullmatch(
                r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?", raw
            ):
                raise ValueError("Invalid GPS UTC.")
            value = raw
        else:
            value = float(raw)
            if not math.isfinite(value) or not bounds[0] <= value <= bounds[1]:
                raise ValueError("Invalid GPS measurement.")
            if key in ("satellites", "quality") and value != int(value):
                raise ValueError("Invalid GPS count.")
        result[key] = value
    if state == "valid" and any(
        result[key] is None for key in ("latitude", "longitude", "speed")
    ):
        raise ValueError("Valid GPS record is missing fix measurements.")
    if state != "valid":
        for key in ("latitude", "longitude", "altitude", "speed", "heading"):
            result[key] = None
    return result


def status(project, connected, matched, observation, now):
    result = {key: None for key in FIELDS}
    if "neo-6m" not in project.get("modules", []):
        return {**result, "state": "Module Missing"}
    if not connected:
        return {**result, "state": "Module Installed"}
    if not matched or "neo-6m.TX" in project.get("disconnected", []):
        return {**result, "state": "Disconnected"}
    if not observation:
        return {**result, "state": "Waiting for Fix"}
    if now - observation["at"] >= 3500 or observation["state"] == "disconnected":
        return {**result, "state": "Disconnected"}
    labels = {
        "valid": "Valid Fix",
        "waiting": "Waiting for Fix",
        "invalid": "Invalid Data",
    }
    return {**observation, "state": labels[observation["state"]]}


def metres_between(a, b):
    lat1, lat2 = math.radians(a["latitude"]), math.radians(b["latitude"])
    dlat = lat2 - lat1
    dlon = math.radians(b["longitude"] - a["longitude"])
    h = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 12742017.6 * math.asin(math.sqrt(min(1, max(0, h))))


def replay(records, settings=None):
    """Replay stored observations only; never send commands to the connected device."""
    settings = settings or {}
    threshold = settings.get("movementSpeedCms", 50) / 100
    interval = settings.get("distanceStepM", 100)
    noise = settings.get("distanceNoiseCm", 300) / 100
    frames, previous, moving, distance = [], None, False, 0.0
    started = None
    segment = -1
    for row in records:
        if started is None:
            started = row["at"]
        valid = row.get("state") == "valid"
        point = {**row, "elapsed": max(0, row["at"] - started), "segment": None}
        delta, crossed, began, stopped = 0.0, False, False, False
        has_speed = valid and row.get("speed") is not None
        current_moving = has_speed and row["speed"] >= threshold
        if valid:
            contiguous = (
                previous is not None
                and 0 < row["at"] - previous["at"] < 3000
                and row.get("device_id") == previous.get("device_id")
                and row.get("acquisition_revision", row.get("revision"))
                == previous.get("acquisition_revision", previous.get("revision"))
            )
            if not contiguous:
                segment += 1
            else:
                delta = metres_between(previous, row)
                if noise <= delta <= 500 * (row["at"] - previous["at"]) / 1000 + 10:
                    updated = min(1000000.0, distance + delta)
                    crossed = int(distance / interval) != int(updated / interval)
                    distance = updated
                else:
                    if delta > 500 * (row["at"] - previous["at"]) / 1000 + 10:
                        segment += 1
                    delta = 0.0
            point["segment"] = segment
            began, stopped = (
                current_moving and not moving,
                moving and not current_moving,
            )
            previous = row
        else:
            previous = None
        moving = current_moving
        point.update(
            distance=distance if valid else None,
            moving=int(moving) if has_speed else None,
            movement_started=int(began) if has_speed else None,
            movement_stopped=int(stopped) if has_speed else None,
            distance_event=int(crossed) if valid else None,
            step_metres=delta,
        )
        frames.append(point)
    return {
        "mode": "recorded-telemetry-replay",
        "frames": frames,
        "distance_metres": distance,
        "duration_ms": frames[-1]["elapsed"] if frames else 0,
    }
