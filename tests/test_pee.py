import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from engine import pee, project_core, server
from engine.project import new_project


class PeeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.context = patch.object(server, "DATA", Path(self.temp.name))
        self.context.start()
        self.addCleanup(self.context.stop)
        self.saved = server.save_project(new_project("proximity-led"))
        self.id = self.saved["id"]

    def command(self, name, args, revision=None):
        with server.database() as db:
            db.execute("BEGIN IMMEDIATE")
            engine = server.engineering_engine(db)
            if revision is None:
                revision = engine.projects.get(self.id).revision
            return engine.command(
                self.id,
                {"expected_revision": revision, "command": name, "arguments": args},
            )

    def test_commands_update_compatibility_projection_and_keep_scenario_gpio_independent(
        self,
    ):
        with server.database() as db:
            before = server.engineering_engine(db).projects.get(self.id)
        signal = next(
            w
            for w in server.validate(self.saved)["connections"]
            if w.get("key") == "led.ANODE"
        )
        gpio = next(
            pin
            for pin in signal["options"]
            if pin != signal["gpio"]
            and pin
            not in [w.get("gpio") for w in server.validate(self.saved)["connections"]]
        )
        result = self.command(
            "ReconnectPin", {"signal": "led.ANODE", "gpio": gpio, "disconnect": False}
        )
        self.assertEqual(result["model"]["behavior"], before.model["behavior"])
        self.assertEqual(result["model"]["circuit"]["confirmations"], [])
        with server.database() as db:
            stored = json.loads(
                db.execute(
                    "SELECT document FROM projects WHERE id=?", (self.id,)
                ).fetchone()[0]
            )
        self.assertEqual(stored["wiring"]["led.ANODE"], gpio)
        with self.assertRaises(project_core.Conflict):
            self.command("RenameProject", {"name": "Stale"}, before.revision)

    def test_results_become_stale_only_after_semantic_change(self):
        with server.database() as db:
            engine = server.engineering_engine(db)
            snapshot = engine.projects.get(self.id)
            result = engine.record_result(
                self.id,
                snapshot.revision,
                snapshot.semantic_hash,
                "validation",
                {"errors": []},
            )
        self.command("SetWorkspace", {"workspace": {"layout": {"zoom": 2}}})
        with server.database() as db:
            self.assertFalse(
                server.engineering_engine(db).result(self.id, result["id"])["stale"]
            )
        self.command("ReplaceBoard", {"board": "esp32-s3-mini"})
        with server.database() as db:
            engine = server.engineering_engine(db)
            self.assertTrue(engine.result(self.id, result["id"])["stale"])
            with self.assertRaises(project_core.Conflict):
                engine.record_result(
                    self.id, snapshot.revision, snapshot.semantic_hash, "simulation", {}
                )

    def test_remove_preserves_broken_rules_for_explicit_repair_and_restore(self):
        result = self.command("RemoveComponent", {"component_id": "hc-sr04"})
        self.assertTrue(result["validation"]["errors"])
        self.assertEqual(len(result["model"]["behavior"]["rules"]), 1)
        restored = self.command("RestoreRevision", {"revision": 1})
        self.assertFalse(restored["validation"]["errors"])
        self.assertEqual(restored["revision"], 3)

    def test_unknown_commands_and_arguments_rollback(self):
        for name, args in [
            ("RunShell", {"command": "x"}),
            ("ReplaceBoard", {"board": "invalid"}),
            ("SetWorkspace", {"workspace": []}),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.command(name, args)
        with server.database() as db:
            self.assertEqual(
                server.engineering_engine(db).projects.get(self.id).revision, 1
            )

    def test_legacy_adapter_cannot_erase_circuit_sections_or_component_identities(self):
        with server.database() as db:
            repo = server.engineering_engine(db).projects
            snapshot = repo.get(self.id)
            model = snapshot.model
            model["circuit"]["nets"] = [{"id": "retained-net", "terminals": []}]
            model["circuit"]["breadboards"] = [{"id": "retained-breadboard"}]
            model["hardware"]["components"][0]["id"] = "stable-sensor-instance"
            repo.commit(
                self.id,
                snapshot.revision,
                model,
                snapshot.workspace,
                "ImportCircuitMetadata",
            )
        result = self.command(
            "ReplaceScenario", {"rules": self.saved["rules"], "interval": 250}
        )
        self.assertEqual(result["model"]["circuit"]["nets"][0]["id"], "retained-net")
        self.assertEqual(
            result["model"]["circuit"]["breadboards"][0]["id"], "retained-breadboard"
        )
        self.assertEqual(
            result["model"]["hardware"]["components"][0]["id"], "stable-sensor-instance"
        )
