import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import mqtt_local, project_core, storage
from engine.native_ipc import NativeSession
from engine.project import new_project
from engine.scenario_packages import openssl


class MQTTTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.workspace = self.root / "workspace"
        with storage.database(self.workspace) as db:
            project_core.ProjectRepository(db).commit(
                "test", 0, project_core.from_legacy(new_project()), {}, "New"
            )

    def request(self, method, **params):
        return NativeSession(self.workspace).handle(
            {"id": 1, "method": method, "params": {"project_id": "test", **params}}
        )

    def configure(self, configuration, revision=1):
        return self.request(
            "command",
            request={
                "expected_revision": revision,
                "command": "ConfigureMQTT",
                "arguments": {"configuration": configuration},
            },
        )

    def tool(self, operation, revision=2, **arguments):
        return self.request(
            "tool", expected_revision=revision, operation=operation, arguments=arguments
        )

    def broker_config(self):
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        return {
            "host": "127.0.0.1",
            "port": port,
            "tls": False,
            "credential": "",
            "publish": ["paos/telemetry"],
            "subscribe": ["paos/command"],
        }

    def broker_binary(self):
        binary = os.environ.get("PAOS_TEST_MOSQUITTO") or shutil.which("mosquitto")
        try:
            import paho.mqtt.client
        except ImportError:
            self.skipTest("Paho MQTT 2 is unavailable.")
        if not binary:
            self.skipTest("A local Mosquitto binary is unavailable.")
        return Path(binary)

    def password_tool(self, broker):
        name = "mosquitto_passwd.exe" if os.name == "nt" else "mosquitto_passwd"
        resolved = broker.resolve()
        for candidate in (
            resolved.with_name(name),
            resolved.parent.parent / "bin" / name,
        ):
            if candidate.is_file():
                return candidate
        raise FileNotFoundError(
            f"{name} was not found in the broker installation at {resolved}"
        )

    def start_broker(self, binary, config, directives):
        filename = self.root / "mosquitto.conf"
        filename.write_text(
            f"listener {config['port']} 127.0.0.1\n" + directives, encoding="utf-8"
        )
        log = (self.root / "broker.log").open("w+")
        self.addCleanup(log.close)
        proc = subprocess.Popen(
            [str(binary), "-c", str(filename)],
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

        def stop():
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)

        self.addCleanup(stop)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                log.seek(0)
                self.fail(log.read())
            try:
                with socket.create_connection(
                    ("127.0.0.1", config["port"]), timeout=0.1
                ):
                    return
            except OSError:
                time.sleep(0.05)
        log.seek(0)
        self.fail(f"Mosquitto did not start within 10 seconds.\n{log.read()}")

    def test_project_configuration_rejects_plaintext_and_unscoped_topics(self):
        config = self.broker_config()
        self.assertIn(
            "error", self.configure({**config, "password": "unaccepted-field"})
        )
        self.assertIn("error", self.configure({**config, "credential": "DEVICE"}))
        self.assertIn("error", self.configure({**config, "subscribe": ["#"]}))
        self.assertIn("result", self.configure(config))
        self.assertIn(
            "error", self.tool("mqtt-queue", topic="outside/topic", payload="blocked")
        )
        queued = self.tool("mqtt-queue", topic="paos/telemetry", payload="observation")[
            "result"
        ]["evidence"]
        self.assertNotIn("payload", queued)
        self.assertIn("result", self.configure({**config, "publish": []}, revision=2))
        state = self.tool("mqtt-outbox", revision=3)["result"]["evidence"]["messages"]
        self.assertTrue(state[0]["stale"])
        self.assertIn("error", self.tool("mqtt-retry", revision=3, id=queued["id"]))
        self.assertIn("result", self.tool("mqtt-discard", revision=3, id=queued["id"]))

    def test_real_mosquitto_publish_subscribe_and_durable_retry(self):
        binary = self.broker_binary()
        import paho.mqtt.client as paho

        config = self.broker_config()
        self.assertIn("result", self.configure(config))
        queued = self.tool(
            "mqtt-queue", topic="paos/telemetry", payload="measured-by-test-publisher"
        )
        message = queued["result"]["evidence"]["id"]
        self.assertEqual(
            self.tool("mqtt-retry", id=message)["result"]["evidence"]["attempts"], 1
        )
        self.start_broker(binary, config, "allow_anonymous true\n")
        subscriber = paho.Client(paho.CallbackAPIVersion.VERSION2)
        subscriber.connect(config["host"], config["port"])
        self.addCleanup(subscriber.disconnect)
        messages = []
        subscriber.on_message = lambda *args: messages.append(args[-1].payload)
        subscriber.subscribe("paos/telemetry", qos=1)
        command = subscriber.publish(
            "paos/command", "local-command", qos=1, retain=True
        )
        for _ in range(30):
            subscriber.loop(0.1)
            if command.is_published():
                break
        self.assertEqual(
            self.tool("mqtt-receive", topic="paos/command")["result"]["evidence"][
                "payload"
            ],
            "local-command",
        )
        waiting = self.tool("mqtt-outbox")["result"]["evidence"]["messages"][0][
            "retry_ms"
        ]
        time.sleep(max(0, waiting / 1000 - time.time()) + 0.02)
        self.assertEqual(
            self.tool("mqtt-retry", id=message)["result"]["evidence"]["state"],
            "acknowledged",
        )
        for _ in range(30):
            subscriber.loop(0.1)
            if messages:
                break
        self.assertEqual(messages, [b"measured-by-test-publisher"])
        self.assertEqual(self.tool("mqtt-outbox")["result"]["evidence"]["messages"], [])

    def test_real_mosquitto_tls_and_credential_alias(self):
        binary = self.broker_binary()
        config = {**self.broker_config(), "tls": True, "credential": "BENCH"}
        key, crt, passwd = (
            self.root / name for name in ("test.key", "test.crt", "test.passwd")
        )
        openssl(
            "req",
            "-x509",
            "-nodes",
            "-newkey",
            "rsa:2048",
            "-keyout",
            str(key),
            "-out",
            str(crt),
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        )
        password = secrets.token_hex(16)
        password_tool = self.password_tool(binary)
        subprocess.run(
            [str(password_tool), "-b", "-c", str(passwd), "fixture", password],
            check=True,
            capture_output=True,
            timeout=5,
        )
        self.start_broker(
            binary,
            config,
            f"allow_anonymous false\ncertfile {crt.as_posix()}\n"
            f"keyfile {key.as_posix()}\npassword_file {passwd.as_posix()}\n",
        )
        saved = self.configure(config)
        self.assertNotIn(password, str(saved))
        with patch.dict(
            os.environ,
            {
                "PAOS_MQTT_BENCH_USERNAME": "fixture",
                "PAOS_MQTT_BENCH_PASSWORD": password,
                "PAOS_MQTT_BENCH_CA_FILE": str(crt),
            },
        ):
            current = self.tool("mqtt-status")["result"]["evidence"]
            self.assertTrue(current["authenticated"])
            self.assertTrue(current["tls"])
            with patch.dict(os.environ, {"PAOS_MQTT_BENCH_PASSWORD": "wrong"}):
                self.assertIn("error", self.tool("mqtt-status"))
            with patch.dict(os.environ, {"PAOS_MQTT_BENCH_CA_FILE": ""}):
                self.assertIn("error", self.tool("mqtt-status"))
        with storage.database(self.workspace) as db:
            for table, field in (
                ("engineering_projects", "model"),
                ("engineering_results", "evidence"),
            ):
                self.assertNotIn(
                    password, str(db.execute(f"SELECT {field} FROM {table}").fetchall())
                )
