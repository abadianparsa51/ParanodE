"""Local MQTT transport and a bounded QoS 1 outbox with explicit retry."""

import hashlib
import ipaddress
import os
import re
import ssl
import time
import uuid


class Unavailable(RuntimeError):
    """The broker did not complete the requested operation."""


class AuthenticationRejected(Unavailable):
    """The broker explicitly rejected the connection's authentication."""


class ClosingSSLSocket(ssl.SSLSocket):
    def do_handshake(self, block=False):
        try:
            return super().do_handshake(block)
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
            raise
        except OSError:
            # Paho has not attached this socket to the client during handshake.
            self.close()
            raise


def topic(value):
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", value)
        or len(value) > 160
    ):
        raise ValueError("An MQTT topic must be an exact, bounded topic name.")
    return value


def validate(config):
    if config == {} and isinstance(config, dict):
        return
    if not isinstance(config, dict) or set(config) != {
        "host",
        "port",
        "tls",
        "credential",
        "publish",
        "subscribe",
    }:
        raise ValueError(
            "MQTT setup requires a local broker, TLS policy, credential alias and topic lists."
        )
    host = config["host"]
    try:
        local = isinstance(host, str) and (
            host == "localhost" or ipaddress.ip_address(host).is_loopback
        )
    except ValueError:
        local = False
    if not local or type(config["port"]) is not int or not 1 <= config["port"] <= 65535:
        raise ValueError("Choose a loopback broker address and a valid port.")
    alias = config["credential"]
    if (
        type(config["tls"]) is not bool
        or not isinstance(alias, str)
        or (
            alias
            and (not re.fullmatch(r"[A-Z][A-Z0-9_]{0,31}", alias) or not config["tls"])
        )
    ):
        raise ValueError("Credentials require TLS and a provisioned uppercase alias.")
    for key in ("publish", "subscribe"):
        values = config[key]
        if not isinstance(values, list) or len(values) > 32:
            raise ValueError("Each MQTT direction supports up to 32 topics.")
        if len({topic(value) for value in values}) != len(values):
            raise ValueError("MQTT topics must be unique within each direction.")


def exchange(
    config, operation, *, name=None, payload=None, timeout=3.0, use_credentials=True
):
    try:
        import paho.mqtt.client as mqtt
    except ImportError as error:
        raise RuntimeError("Install Paho MQTT 2 for the local MQTT adapter.") from error
    alias = config["credential"]
    prefix = f"PAOS_MQTT_{alias}_" if alias else "PAOS_MQTT_"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    client.connect_timeout = timeout
    if alias and use_credentials:
        username, password = os.environ.get(prefix + "USERNAME"), os.environ.get(
            prefix + "PASSWORD"
        )
        if not username or not password:
            raise ValueError(
                "The selected MQTT credential alias has not been provisioned on this host."
            )
        client.username_pw_set(username, password)
    if config["tls"]:
        try:
            context = ssl.create_default_context(
                cafile=os.environ.get(prefix + "CA_FILE")
            )
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.sslsocket_class = ClosingSSLSocket
            client.tls_set_context(context)
        except (OSError, ssl.SSLError) as error:
            raise ValueError(
                "The configured broker trust store cannot be loaded."
            ) from error
    outcome = {}

    def connected(conn, userdata, flags, reason, properties):
        if reason.is_failure:
            outcome.update(
                error="The broker rejected the connection.",
                authentication_rejected=reason.value in (134, 135),
            )
        elif operation == "status":
            outcome.update(
                state="connected",
                tls=config["tls"],
                authenticated=bool(alias and use_credentials),
            )
        elif operation == "publish":
            conn.publish(name, payload, qos=1)
        else:
            conn.subscribe(name, qos=1)

    def published(conn, userdata, mid, reason, properties):
        if reason.is_failure:
            outcome.update(error="The broker rejected the publication.")
        else:
            outcome.update(
                state="acknowledged",
                topic=name,
                qos=1,
                matched_subscribers=reason.value != 16,
            )

    def subscribed(conn, userdata, mid, reasons, properties):
        if any(reason.is_failure for reason in reasons):
            outcome.update(error="The broker refused the subscription.")

    def received(conn, userdata, message):
        if message.topic != name:
            return
        if len(message.payload) > 4096:
            outcome.update(error="Received MQTT payload exceeds 4096 bytes.")
            return
        try:
            content = message.payload.decode("utf-8")
        except UnicodeDecodeError:
            outcome.update(error="Received MQTT payload must be UTF-8.")
            return
        outcome.update(
            state="received",
            topic=name,
            payload=content,
            qos=message.qos,
            retained=bool(message.retain),
        )

    client.on_connect, client.on_publish = connected, published
    client.on_subscribe, client.on_message = subscribed, received
    deadline = time.monotonic() + timeout
    try:
        client.connect(config["host"], config["port"], keepalive=15)
        while not outcome and time.monotonic() < deadline:
            if (
                client.loop(timeout=max(0, min(0.1, deadline - time.monotonic())))
                != mqtt.MQTT_ERR_SUCCESS
            ):
                break
    except (OSError, mqtt.WebsocketConnectionError) as error:
        raise Unavailable(
            "The local MQTT connection failed or TLS verification was rejected."
        ) from error
    finally:
        try:
            client.disconnect()
        finally:
            active = client.socket()
            if active is not None:
                active.close()
    if outcome.get("authentication_rejected"):
        raise AuthenticationRejected(outcome["error"])
    if "error" in outcome or not outcome:
        raise Unavailable(
            outcome.get(
                "error",
                "The local broker did not acknowledge the operation before timeout.",
            )
        )
    return outcome


def provision(config):
    """Verify a host-provisioned MQTT identity and return only public client settings."""
    if not config["tls"] or not config["credential"]:
        raise ValueError(
            "Provisioning requires a TLS broker and a host credential alias."
        )
    status = exchange(config, "status")
    try:
        exchange(config, "status", use_credentials=False)
    except AuthenticationRejected:
        pass
    else:
        raise ValueError(
            "The TLS broker accepts anonymous connections on this listener."
        )
    return {
        **status,
        "state": "verified",
        "profile": {**config, "protocol": "MQTT 5.0", "qos": 1},
    }


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS mqtt_outbox (
        id TEXT PRIMARY KEY, project_id TEXT NOT NULL, revision INTEGER NOT NULL,
        semantic_hash TEXT NOT NULL, topic TEXT NOT NULL, payload TEXT NOT NULL,
        created_ms INTEGER NOT NULL, retry_ms INTEGER NOT NULL, attempts INTEGER NOT NULL
    )""")
    db.execute(
        "CREATE INDEX IF NOT EXISTS mqtt_outbox_project ON mqtt_outbox(project_id, created_ms, id)"
    )


def enqueue(db, snapshot, name, payload):
    if not isinstance(payload, str):
        raise ValueError("MQTT payload must be text of up to 4096 UTF-8 bytes.")
    try:
        content = payload.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError("MQTT payload must be valid UTF-8.") from error
    if len(content) > 4096:
        raise ValueError("MQTT payload must be text of up to 4096 UTF-8 bytes.")
    if (
        db.execute(
            "SELECT COUNT(*) FROM mqtt_outbox WHERE project_id=?", (snapshot.id,)
        ).fetchone()[0]
        >= 100
    ):
        raise ValueError("MQTT outbox is full. Deliver or discard existing entries.")
    identifier = uuid.uuid4().hex
    now = time.time_ns() // 1000000
    db.execute(
        "INSERT INTO mqtt_outbox VALUES(?,?,?,?,?,?,?,?,0)",
        (
            identifier,
            snapshot.id,
            snapshot.revision,
            snapshot.semantic_hash,
            name,
            payload,
            now,
            now,
        ),
    )
    return {
        "state": "queued",
        "id": identifier,
        "topic": name,
        "payload_sha256": hashlib.sha256(content).hexdigest(),
    }


def retry(db, snapshot, config, identifier):
    row = db.execute(
        "SELECT * FROM mqtt_outbox WHERE project_id=? AND id=?",
        (snapshot.id, identifier),
    ).fetchone()
    if not row:
        raise ValueError("Select an existing MQTT outbox entry.")
    if row["semantic_hash"] != snapshot.semantic_hash:
        raise ValueError(
            "The MQTT message belongs to older engineering inputs. Discard and requeue it explicitly."
        )
    now = time.time_ns() // 1000000
    if row["retry_ms"] > now:
        return {"state": "waiting", "id": identifier, "retry_ms": row["retry_ms"]}
    try:
        result = exchange(config, "publish", name=row["topic"], payload=row["payload"])
    except Unavailable as error:
        attempts = row["attempts"] + 1
        after = now + min(60, 2 ** min(attempts, 6)) * 1000
        db.execute(
            "UPDATE mqtt_outbox SET attempts=?,retry_ms=? WHERE id=?",
            (attempts, after, identifier),
        )
        return {
            "state": "queued",
            "id": identifier,
            "attempts": attempts,
            "retry_ms": after,
            "detail": str(error),
        }
    db.execute("DELETE FROM mqtt_outbox WHERE id=?", (identifier,))
    return {"id": identifier, "queued_revision": row["revision"], **result}
