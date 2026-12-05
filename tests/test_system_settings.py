from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from engine import host_control, server, storage, system_settings

CONNECTION = "12345678-1234-1234-1234-123456789abc"


class Timer:
    def __init__(self, seconds, callback):
        self.seconds = seconds
        self.callback = callback
        self.started = False
        self.cancelled = False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True


class Commands:
    def __init__(self):
        self.calls = []
        self.activation_failures = 0
        self.profile = {
            "ipv4.method": "auto",
            "ipv4.addresses": "",
            "ipv4.gateway": "",
            "ipv4.dns": "",
            "ipv4.ignore-auto-dns": "no",
        }
        self.display = {
            "output": "HDMI-A-1",
            "width": 1920,
            "height": 1080,
            "refresh": 60000,
            "scale": 1.0,
            "transform": "normal",
        }
        self.writes = []

    def run(self, args):
        self.calls.append(list(args))
        if "DEVICE,TYPE,STATE,CONNECTION" in args:
            return "eth0:ethernet:connected:Wired\nwlan0:wifi:disconnected:--\n"
        if "UUID,NAME,TYPE,DEVICE" in args:
            return CONNECTION + ":Wired:802-3-ethernet:eth0\n"
        if "-g" in args:
            return "\n".join(self.profile.values()) + "\n"
        if args[1:3] == ["connection", "modify"]:
            for key, value in zip(args[5::2], args[6::2]):
                self.profile[key] = value
            return ""
        if "up" in args and self.activation_failures:
            self.activation_failures -= 1
            raise RuntimeError("activation failed")
        if "IN-USE,SSID,SIGNAL,SECURITY" in args:
            return "*:Home\\:Lab:80:WPA2\n:Guest:50:--\n"
        return ""

    def wlr(self, args):
        if args:
            self.writes.append(list(args))
            mode = args[args.index("--mode") + 1]
            size, refresh = mode.split("@")
            width, height = size.split("x")
            self.display.update(
                width=int(width),
                height=int(height),
                refresh=round(float(refresh.removesuffix("Hz")) * 1000),
                scale=float(args[args.index("--scale") + 1]),
                transform=args[args.index("--transform") + 1],
            )
            return ""
        lines = ['HDMI-A-1 "Verified monitor fixture"', "  Enabled: yes", "  Modes:"]
        for w, h in ((1920, 1080), (1280, 720)):
            flags = []
            if w == 1920:
                flags.append("preferred")
            if (w, h) == (self.display["width"], self.display["height"]):
                flags.append("current")
            lines.append(
                f"    {w}x{h} px, 60.000000 Hz"
                + (" (" + ", ".join(flags) + ")" if flags else "")
            )
        lines += [
            "  Position: 0,0",
            "  Transform: " + self.display["transform"],
            "  Scale: " + str(self.display["scale"]),
        ]
        return "\n".join(lines)


class PreferencesTests(unittest.TestCase):
    def test_preferences_revision_persistence_backup_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "data"
            root.mkdir()
            self.assertFalse(system_settings.preferences(root)["firstBootComplete"])
            self.assertTrue(
                system_settings.preferences(root, True)["firstBootComplete"]
            )
            payload = {
                "expected_revision": 0,
                "locale": "fa",
                "experience": "guided",
                "firstBootComplete": True,
            }
            saved = system_settings.save_preferences(root, payload)
            self.assertEqual(system_settings.preferences(root), saved)
            with self.assertRaisesRegex(ValueError, "changed elsewhere"):
                system_settings.save_preferences(root, payload)
            backup = storage.create_backup(root)
            restored = Path(directory) / "restored"
            storage.restore_backup(root / "recovery" / backup["name"], restored)
            self.assertEqual(system_settings.preferences(restored), saved)

    def test_host_controls_are_honestly_unavailable_outside_linux(self):
        with patch.object(
            system_settings.platform, "system", return_value="Windows"
        ), patch.object(
            system_settings.socket,
            "socket",
            side_effect=AssertionError("No host socket should be used"),
        ):
            self.assertFalse(system_settings.control({"action": "status"})["available"])
            with self.assertRaises(RuntimeError):
                system_settings.control(
                    {"action": "power", "operation": "reboot", "confirmed": True}
                )

    def test_busy_firmware_blocks_mutating_host_actions(self):
        with patch.object(server, "job", {"state": "running"}), patch.object(
            server.system_settings, "control"
        ) as control:
            with self.assertRaisesRegex(RuntimeError, "Wait for firmware"):
                server.host_action({"action": "network-apply"})
            control.assert_not_called()

    def test_unavailable_power_does_not_disconnect_a_monitor(self):
        with patch.object(server, "job", None), patch.object(
            server, "backup_running", False
        ), patch.object(server, "host_action_running", False), patch.object(
            server.system_settings, "control", return_value={"available": False}
        ), patch.object(
            server, "stop_monitor"
        ) as stop:
            with self.assertRaises(RuntimeError):
                server.host_action(
                    {"action": "power", "operation": "reboot", "confirmed": True}
                )
            stop.assert_not_called()


class HostControllerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.state = Path(self.temporary.name)
        self.commands = Commands()
        self.now = 100.0
        self.writer = MagicMock(return_value=(CONNECTION, MagicMock()))
        self.controller = host_control.Controller(
            self.state,
            self.commands.run,
            self.commands.wlr,
            self.writer,
            lambda: self.now,
            Timer,
        )

    def candidate(self):
        return {
            "output": "HDMI-A-1",
            "width": 1280,
            "height": 720,
            "refresh": 60000,
            "scale": 1.25,
            "transform": "90",
        }

    def test_peer_authentication_and_exact_action_whitelist(self):
        host_control.authorize_peer(0, 1000)
        host_control.authorize_peer(1000, 1000)
        with self.assertRaises(ValueError):
            host_control.authorize_peer(1001, 1000)
        with self.assertRaises(ValueError):
            host_control.authorize_peer(False, 1000)
        for request in [
            {"action": "shell", "command": "reboot"},
            {"action": "power", "operation": "reboot", "confirmed": False},
            {"action": "power", "operation": "reboot", "confirmed": True, "extra": "x"},
        ]:
            with self.subTest(request=request), self.assertRaises(ValueError):
                self.controller.dispatch(request)
        self.assertFalse(self.commands.calls)

    def test_network_validation_activation_and_rollback(self):
        request = {
            "action": "network-apply",
            "uuid": CONNECTION,
            "method": "manual",
            "address": "192.168.2.10/24",
            "gateway": "192.168.2.1",
            "dns": "1.1.1.1,8.8.8.8",
        }
        invalid = {**request, "gateway": "10.0.0.1"}
        with self.assertRaisesRegex(ValueError, "subnet"):
            self.controller.dispatch(invalid)
        self.assertFalse(any("modify" in args for args in self.commands.calls))
        previous = dict(self.commands.profile)
        self.commands.activation_failures = 1
        with self.assertRaisesRegex(
            RuntimeError, "previous profile configuration was restored"
        ):
            self.controller.dispatch(request)
        self.assertEqual(self.commands.profile, previous)
        self.assertTrue(self.controller.dispatch(request)["applied"])
        self.assertEqual(self.commands.profile["ipv4.addresses"], "192.168.2.10/24")

    def test_wifi_secrets_never_enter_subprocess_arguments(self):
        request = {
            "action": "wifi-join",
            "interface": "wlan0",
            "ssid": "Home:Lab",
            "security": "wpa-psk",
            "password": "private-test-secret",
        }
        self.assertTrue(self.controller.dispatch(request)["applied"])
        self.assertFalse(
            any(
                "private-test-secret" in argument
                for args in self.commands.calls
                for argument in args
            )
        )
        points = self.controller.dispatch(
            {"action": "wifi-scan", "interface": "wlan0"}
        )["access_points"]
        self.assertEqual(points[0]["ssid"], "Home:Lab")
        with self.assertRaises(ValueError):
            self.controller.dispatch({**request, "password": "short"})
        self.commands.activation_failures = 1
        with self.assertRaisesRegex(RuntimeError, "reverted"):
            self.controller.dispatch(request)
        self.writer.return_value[1].assert_called_once()

    def test_display_trial_confirmation_observation_and_expiry(self):
        trial = self.controller.dispatch(
            {"action": "display-apply", "configuration": self.candidate()}
        )
        timer = self.controller.timer
        self.assertTrue(timer.started)
        self.assertEqual(timer.seconds, 30)
        token = trial["pending_display"]["token"]
        self.assertEqual(self.commands.display["width"], 1280)
        with self.assertRaises(ValueError):
            self.controller.dispatch({"action": "display-confirm", "token": "wrong"})
        self.commands.display["scale"] = 1
        with self.assertRaisesRegex(ValueError, "did not confirm"):
            self.controller.dispatch({"action": "display-confirm", "token": token})
        self.commands.display["scale"] = 1.25
        self.now = 131
        with self.assertRaisesRegex(ValueError, "expired"):
            self.controller.dispatch({"action": "display-confirm", "token": token})
        timer.callback()
        self.assertEqual(self.commands.display["width"], 1920)
        self.assertIsNone(self.controller.pending)

    def test_confirmed_display_persists_and_interrupted_trial_recovers(self):
        trial = self.controller.dispatch(
            {"action": "display-apply", "configuration": self.candidate()}
        )
        self.controller.dispatch(
            {"action": "display-confirm", "token": trial["pending_display"]["token"]}
        )
        self.assertEqual(
            json.loads((self.state / "display.json").read_text())["configuration"],
            self.candidate(),
        )
        previous = dict(self.commands.display)
        candidate = {
            **previous,
            "width": 1920,
            "height": 1080,
            "scale": 1.0,
            "transform": "normal",
        }
        self.controller.dispatch(
            {"action": "display-apply", "configuration": candidate}
        )
        recovered = host_control.Controller(
            self.state,
            self.commands.run,
            self.commands.wlr,
            self.writer,
            lambda: self.now,
            Timer,
        )
        self.assertEqual(recovered.status()["pending_display"]["seconds"], 0)
        recovered.recover_display()
        self.assertEqual(self.commands.display, previous)
        self.assertIsNone(recovered.pending)

    def test_unsupported_display_mode_never_changes_compositor(self):
        with self.assertRaisesRegex(ValueError, "does not report"):
            self.controller.dispatch(
                {
                    "action": "display-apply",
                    "configuration": {**self.candidate(), "width": 999},
                }
            )
        self.assertFalse(self.commands.writes)
        self.assertIsNone(self.controller.pending)

    def test_power_requires_confirmation_and_no_display_trial(self):
        self.controller.dispatch(
            {"action": "display-apply", "configuration": self.candidate()}
        )
        with self.assertRaisesRegex(ValueError, "display trial"):
            self.controller.dispatch(
                {"action": "power", "operation": "reboot", "confirmed": True}
            )
        self.controller.dispatch({"action": "display-revert"})
        self.assertEqual(
            self.controller.dispatch(
                {"action": "power", "operation": "reboot", "confirmed": True}
            ),
            {"requested": "reboot"},
        )
        self.assertEqual(
            self.commands.calls[-1], ["/usr/bin/systemctl", "--no-block", "reboot"]
        )

    def test_failed_display_rollback_retries_until_compositor_returns(self):
        trial = self.controller.dispatch(
            {"action": "display-apply", "configuration": self.candidate()}
        )
        with patch.object(
            self.controller,
            "set_display",
            side_effect=RuntimeError("Compositor disconnected"),
        ):
            self.now = 131
            self.controller.timer.callback()
            retry = self.controller.timer
            self.assertTrue(retry.started)
            self.assertEqual(retry.seconds, 2)
            self.assertIsNotNone(self.controller.pending)
            self.assertTrue((self.state / "pending-display.json").is_file())
        retry.callback()
        self.assertEqual(self.commands.display["width"], 1920)
        self.assertIsNone(self.controller.pending)
        self.assertFalse((self.state / "pending-display.json").exists())

    def test_stale_expiry_callback_cannot_revert_a_new_trial(self):
        first = self.controller.dispatch(
            {"action": "display-apply", "configuration": self.candidate()}
        )
        old_timer = self.controller.timer
        self.controller.dispatch(
            {"action": "display-confirm", "token": first["pending_display"]["token"]}
        )
        second = self.controller.dispatch(
            {
                "action": "display-apply",
                "configuration": {**self.candidate(), "width": 1920, "height": 1080},
            }
        )
        old_timer.callback()
        self.assertEqual(
            self.controller.pending["token"], second["pending_display"]["token"]
        )
        self.assertEqual(self.commands.display["width"], 1920)
