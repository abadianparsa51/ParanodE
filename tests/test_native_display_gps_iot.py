import json
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import geospatial, gps, gpsd, project_core, storage
from engine.native_ipc import NativeSession
from engine.scenario_packages import openssl
from test_display_lvgl import lvgl_project
import test_mqtt_integration as mqtt_tests


class GPSAcquisitionTests(unittest.TestCase):
    def test_fragmented_gpsd_fixture_and_offline_map_preserve_acquisition(self):
        source = "/dev/ttyUSB0"
        report = {
            "class": "TPV",
            "device": source,
            "mode": 2,
            "lat": 11.0,
            "lon": -180.0,
        }
        reports = [
            {"class": "TPV", "device": "/dev/other", "mode": 3},
            {**report, "time": "2026-12-03T03:00:00Z"},
            {**report, "time": "2026-12-03T03:00:01Z", "lon": -179.9999},
        ]
        with tempfile.TemporaryDirectory() as folder, socket.socket() as server:
            root = Path(folder)
            session = NativeSession(root)
            project = lvgl_project()
            configuration = {**project["gpsConfiguration"], "gpsd_device": source}
            project["gpsConfiguration"] = configuration
            with storage.database(root) as db:
                project_core.ProjectRepository(db).commit(
                    "bench", 0, project_core.from_legacy(project), {}, "Seed"
                )
            server.bind(("127.0.0.1", 0))
            server.listen()
            server.settimeout(4)
            port = server.getsockname()[1]
            watches = []

            def serve():
                for position in reports[1:]:
                    connection, _ = server.accept()
                    with connection, connection.makefile("rb") as reader:
                        connection.settimeout(3)
                        watches.append(reader.readline(500))
                        wrong, frame = (
                            json.dumps(row).encode() + b"\r\n"
                            for row in (reports[0], position)
                        )
                        connection.sendall(wrong + frame[:35])
                        connection.sendall(frame[35:])

            def request(method, **params):
                result = session.handle(
                    {
                        "id": 1,
                        "method": method,
                        "params": {"project_id": "bench", **params},
                    }
                )
                self.assertNotIn("error", result, result)
                return result["result"]

            def tool(revision, operation, **arguments):
                return request(
                    "tool",
                    expected_revision=revision,
                    operation=operation,
                    arguments=arguments,
                )["evidence"]

            thread = threading.Thread(target=serve)
            thread.start()
            reader = gpsd.read
            try:
                with patch(
                    "engine.gpsd.read",
                    side_effect=lambda device: reader(device, port=port),
                ):
                    first = tool(1, "gps-record")
                    self.assertIsNone(first["observation"]["speed"])
                    request(
                        "command",
                        request={
                            "expected_revision": 1,
                            "command": "ConfigureGPS",
                            "arguments": {
                                "configuration": {
                                    **configuration,
                                    "map_lines": [[[11, 179], [11, -179]]],
                                }
                            },
                        },
                    )
                    tool(2, "gps-record")
            finally:
                thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(len(watches), 2)
            for watch in watches:
                self.assertEqual(
                    json.loads(watch.decode().strip()[7:-1])["device"], source
                )
            route = tool(2, "gps-replay", source="gpsd")
            self.assertEqual([frame["segment"] for frame in route["frames"]], [0, 0])
            self.assertEqual(
                [frame["source_revision"] for frame in route["frames"]], [1, 2]
            )
            self.assertEqual(
                [frame["inside"] for frame in route["frames"]], [True, True]
            )

    def test_circle_outline_uses_predicate_distance_across_antimeridian(self):
        centre = {"latitude": 51.0, "longitude": 179.999}
        outline = geospatial.circle_outline(centre, 750)
        self.assertTrue(any(lon < 0 for _, lon in outline))
        for lat, lon in outline:
            self.assertAlmostEqual(
                gps.metres_between(centre, {"latitude": lat, "longitude": lon}),
                750,
                places=5,
            )


class NativeDisplayTests(unittest.TestCase):
    def test_widget_creation_save_and_button_preview(self):
        from PySide6.QtCore import Qt, QUrl
        from PySide6.QtGui import QColor, QGuiApplication, QImage
        from PySide6.QtQuick import QQuickWindow
        from PySide6.QtTest import QTest
        from native.app import NativeDesktop

        app = QGuiApplication.instance() or QGuiApplication([])
        with tempfile.TemporaryDirectory() as folder:
            with storage.database(Path(folder)) as db:
                project_core.ProjectRepository(db).commit(
                    "bench", 0, project_core.from_legacy(lvgl_project()), {}, "Seed"
                )
            desktop = NativeDesktop(folder)
            bridge, window = desktop.bridge, desktop.window
            self.assertIsInstance(window, QQuickWindow)

            def item(name):
                stack = [window.contentItem()]
                while stack:
                    control = stack.pop()
                    if control.objectName() == name:
                        return control
                    stack.extend(control.childItems())
                self.fail(f"No visual item named {name}")

            def click(name):
                control = item(name)
                self.assertTrue(control.isVisible() and control.isEnabled(), name)
                QTest.mouseClick(
                    window,
                    Qt.LeftButton,
                    Qt.NoModifier,
                    control.mapToScene(control.boundingRect().center()).toPoint(),
                )
                app.processEvents()

            def wait(predicate):
                for _ in range(250):
                    if predicate():
                        return
                    QTest.qWait(20)
                self.fail(bridge.status)

            try:
                wait(
                    lambda: window.isExposed() and bridge.snapshot.get("id") == "bench"
                )
                click("openDisplay")
                item("displayScreen").setProperty("currentIndex", 0)
                item("displayWidgetType").setProperty("currentIndex", 0)
                click("displayAddWidget")
                editor = item("displayDocument")
                doc = json.loads(editor.property("text"))
                screen = doc["st7735r-adafruit-358"]["screens"][0]
                self.assertEqual(screen["widgets"][-1]["text"], "LABEL")
                bridge.saveStudioDocument(
                    "display", "bench", 1, editor.property("text")
                )
                wait(lambda: bridge.snapshot["revision"] == 2)
                click("displayPreview")
                button = next(
                    i
                    for i, widget in enumerate(screen["widgets"])
                    if widget["type"] == "button"
                )
                click(f"displayCanvasWidget-{button}")
                self.assertEqual(item("displayScreen").property("currentIndex"), 1)

                filename = Path(folder) / "pixels.png"
                image = QImage(2, 1, QImage.Format.Format_ARGB32)
                image.fill(Qt.GlobalColor.transparent)
                image.setPixelColor(0, 0, QColor("#ff0000"))
                self.assertTrue(image.save(str(filename)))
                pixels = bridge.displayImage(
                    QUrl.fromLocalFile(str(filename)), "#0000ff", 64, 64
                )
                self.assertEqual(
                    pixels,
                    {"format": "rgb565", "width": 2, "height": 1, "data": "f800001f"},
                )
            finally:
                desktop.close()
                app.processEvents()


class MQTTProvisioningTests(unittest.TestCase):
    def test_provisioned_profile_requires_broker_enforced_tls_authentication(self):
        bench = mqtt_tests.MQTTTests()
        self.addCleanup(bench.doCleanups)
        bench.setUp()
        binary = bench.broker_binary()
        config = {**bench.broker_config(), "tls": True, "credential": "DEVICE"}
        key, crt, passwd = (
            bench.root / name
            for name in ("fixture.key", "fixture.crt", "fixture.passwd")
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
        tool = bench.password_tool(binary)
        subprocess.run(
            [str(tool), "-b", "-c", str(passwd), "fixture", password],
            check=True,
            capture_output=True,
            timeout=5,
        )
        auth = f"certfile {crt.as_posix()}\nkeyfile {key.as_posix()}\n"
        bench.start_broker(
            binary,
            config,
            "allow_anonymous false\n" + auth + f"password_file {passwd.as_posix()}\n",
        )
        self.assertIn("result", bench.configure(config))
        with patch.dict(
            os.environ,
            {
                "PAOS_MQTT_DEVICE_USERNAME": "fixture",
                "PAOS_MQTT_DEVICE_PASSWORD": password,
                "PAOS_MQTT_DEVICE_CA_FILE": str(crt),
            },
        ):
            profile = bench.tool("mqtt-provision")["result"]["evidence"]["profile"]
            self.assertEqual(profile, {**config, "protocol": "MQTT 5.0", "qos": 1})
            anon = {**config, "port": bench.broker_config()["port"]}
            bench.start_broker(binary, anon, "allow_anonymous true\n" + auth)
            self.assertIn("result", bench.configure(anon, revision=2))
            self.assertIn(
                "accepts anonymous",
                bench.tool("mqtt-provision", revision=3)["error"]["message"],
            )


if __name__ == "__main__":
    unittest.main()
