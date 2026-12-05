"""Persistent records for observed runtimes and acknowledged serial deployments."""

import json
import re
import time

IDENTITY = re.compile(r"DEVICE ([0-9a-f]{12})")
READY = re.compile(r"READY ([0-9a-f]{16}) ([0-9a-f]{16})")


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS managed_devices (
        id TEXT PRIMARY KEY, port TEXT NOT NULL, topology TEXT NOT NULL, reported TEXT NOT NULL,
        seen INTEGER NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS deployment_attempts (
        id TEXT PRIMARY KEY, device_id TEXT, project_id TEXT, board TEXT NOT NULL, port TEXT NOT NULL,
        action TEXT NOT NULL, topology TEXT NOT NULL, desired TEXT NOT NULL, state TEXT NOT NULL,
        project TEXT NOT NULL, started INTEGER NOT NULL, finished INTEGER, detail TEXT
    )""")
    db.execute("""CREATE INDEX IF NOT EXISTS deployment_device_history
        ON deployment_attempts (device_id, topology, finished DESC)""")


def now():
    return time.time_ns() // 1_000_000


def begin(db, identifier, action, project, port, topology, revision):
    db.execute(
        """INSERT INTO deployment_attempts
        (id, project_id, board, port, action, topology, desired, state, project, started)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'running', ?, ?)""",
        (
            identifier,
            project.get("id"),
            project["board"],
            port,
            action,
            topology,
            revision,
            json.dumps(project),
            now(),
        ),
    )


def observe(db, device_id, port, topology, revision):
    if device_id is not None:
        db.execute(
            """INSERT INTO managed_devices VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET port=excluded.port, topology=excluded.topology,
            reported=excluded.reported, seen=excluded.seen""",
            (device_id, port, topology, revision, now()),
        )


def attach(db, attempt, device_id):
    if device_id is not None:
        db.execute(
            "UPDATE deployment_attempts SET device_id = ? WHERE id = ?",
            (device_id, attempt),
        )


def finish(db, attempt, state, detail):
    db.execute(
        "UPDATE deployment_attempts SET state = ?, finished = ?, detail = ? WHERE id = ?",
        (state, now(), detail, attempt),
    )


def previous(db, device_id, topology, revision, project_id):
    row = db.execute(
        """SELECT project FROM deployment_attempts
        WHERE device_id = ? AND topology = ? AND desired <> ? AND project_id = ? AND state = 'verified' AND action IN ('apply', 'flash', 'rollback')
        ORDER BY finished DESC, rowid DESC LIMIT 1""",
        (device_id, topology, revision, project_id),
    ).fetchone()
    return json.loads(row["project"]) if row else None


def inventory(db):
    devices = []
    for row in db.execute("SELECT * FROM managed_devices ORDER BY seen DESC"):
        attempts = list(
            db.execute(
                """SELECT id, project_id, board, port, action, topology, desired,
            state, started, finished, detail FROM deployment_attempts
            WHERE device_id = ? ORDER BY started DESC, rowid DESC LIMIT 20""",
                (row["id"],),
            )
        )
        devices.append(
            {**dict(row), "attempts": [dict(attempt) for attempt in attempts]}
        )
    unlinked = db.execute(
        """SELECT id, board, port, action, desired, state, started, detail
        FROM deployment_attempts WHERE device_id IS NULL ORDER BY started DESC LIMIT 15"""
    )
    return {"devices": devices, "unlinked": [dict(attempt) for attempt in unlinked]}
