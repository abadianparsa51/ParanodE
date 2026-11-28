import tempfile
import unittest
from pathlib import Path
from engine import gps, storage


class GpsHistoryTests(unittest.TestCase):
    def test_persistent_topology_scoped_history_survives_backup_restore(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "data"
            record = gps.parse("GPS neo-6m valid -1 11 1234 0 0 12:00:00 8 1 1", 100)
            device = {"id": "a" * 12, "topology": "b" * 16, "revision": "c" * 16}
            with storage.database(root) as db:
                gps.record(db, device, record)
                self.assertEqual(len(gps.history(db, device["topology"])), 1)
                self.assertEqual(gps.history(db, "d" * 16), [])
            with storage.database(root) as db:
                persisted = gps.history(db, device["topology"])[0]
                self.assertEqual(persisted["latitude"], -1)
            backup = storage.create_backup(root)
            destination = Path(temporary) / "restored"
            storage.restore_backup(root / "recovery" / backup["name"], destination)
            with storage.database(destination) as db:
                self.assertEqual(gps.history(db, device["topology"])[0], persisted)
