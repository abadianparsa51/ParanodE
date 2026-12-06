"""Authenticated, revision-consistent subscriptions to the existing PEE outbox."""

import base64
import hmac
import json
import os
import re
import select
import threading
import time

from .project_core import ProjectRepository

STREAM_SLOTS = threading.BoundedSemaphore(12)


def operator_secret():
    return os.environ.get("PAOS_GATEWAY_TOKEN", "")


def authorized(header, secret):
    expected = base64.b64encode(f"operator:{secret}".encode()).decode()
    return hmac.compare_digest(header.encode(), f"Basic {expected}".encode())


def issue_ticket(scope, secret):
    expires = str(int(time.time()) + 30)
    signature = hmac.digest(secret.encode(), f"{scope}:{expires}".encode(), "sha256")
    return f"paos.{expires}.{signature.hex()}"


def valid_ticket(scope, secret, ticket):
    match = re.fullmatch(r"paos\.([0-9]{1,12})\.([a-f0-9]{64})", ticket)
    if not secret or not match or int(match[1]) < time.time():
        return False
    expected = hmac.digest(secret.encode(), f"{scope}:{match[1]}".encode(), "sha256")
    return hmac.compare_digest(expected.hex(), match[2])


def event_batch(database, identifier, after):
    with database() as db:
        db.execute("BEGIN")
        repository = ProjectRepository(db)
        row = db.execute(
            "SELECT revision FROM engineering_projects WHERE id=?", (identifier,)
        ).fetchone()
        if row is None:
            raise FileNotFoundError("Project does not exist.")
        events = repository.events(identifier, after)
    return {
        "project_id": identifier,
        "revision": row["revision"],
        "events": events,
        "cursor": events[-1]["sequence"] if events else after,
    }


def stream(handler, database, project_id, initial):
    from websockets.datastructures import Headers
    from websockets.http11 import Request
    from websockets.protocol import State
    from websockets.server import ServerProtocol
    from websockets.typing import Subprotocol

    if not STREAM_SLOTS.acquire(False):
        return handler.json({"error": "Project event stream capacity reached."}, 503)
    try:
        ticket = Subprotocol(handler.headers["Sec-WebSocket-Protocol"])
        protocol = ServerProtocol(subprotocols=[ticket], max_size=1024)
        response = protocol.accept(Request(handler.path, Headers(handler.headers.raw_items())))
        protocol.send_response(response)
        handler.close_connection = True
        handler.connection.settimeout(0.5)

        def flush():
            for data in protocol.data_to_send():
                if data:
                    handler.connection.sendall(data)

        flush()
        handler.log_request(response.status_code)
        if response.status_code != 101:
            return

        deadline = time.monotonic() + 90
        batch = initial
        sent_revision = None
        while protocol.state is State.OPEN and time.monotonic() < deadline:
            if batch["events"] or batch["revision"] != sent_revision:
                protocol.send_text(json.dumps(batch, separators=(",", ":")).encode())
                flush()
                sent_revision = batch["revision"]
            if select.select([handler.connection], [], [], 0.5)[0]:
                incoming = handler.rfile.read1(4096)
                if not incoming:
                    break
                protocol.receive_data(incoming)
                flush()
            batch = event_batch(database, project_id, batch["cursor"])
        if protocol.state is State.OPEN:
            protocol.send_close(1000)
            flush()
    except (ConnectionError, TimeoutError, FileNotFoundError):
        pass
    finally:
        STREAM_SLOTS.release()
