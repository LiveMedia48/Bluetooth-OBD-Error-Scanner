import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import external_dtc_database as external


class ExternalDtcDatabaseTests(unittest.TestCase):
    def _make_database(self, path):
        with sqlite3.connect(path) as conn:
            conn.execute(
                "CREATE TABLE dtc_definitions (code TEXT, manufacturer TEXT, "
                "description TEXT, type TEXT, is_generic INTEGER, locale TEXT)"
            )
            conn.executemany(
                "INSERT INTO dtc_definitions VALUES (?, ?, ?, ?, ?, ?)",
                [
                    ("P0301", "GENERIC", "Generic misfire", "Powertrain", 1, "en"),
                    ("P0301", "TOYOTA", "Toyota misfire definition", "Powertrain", 0, "en"),
                ] + [
                    (f"P{i:04d}", "GENERIC", "Definition", "Powertrain", 1, "en")
                    for i in range(1000)
                ],
            )

    def test_database_path_with_spaces_is_readable(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "database folder" / "dtc codes.db"
            path.parent.mkdir()
            self._make_database(path)
            self.assertTrue(external._valid_database(path))

    def test_lookup_prefers_manufacturer_then_generic(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dtc.db"
            self._make_database(path)
            with patch.object(external, "DB_PATH", path):
                result = external.lookup_external_code("p0301", "Toyota")
                self.assertEqual(result["manufacturer"], "TOYOTA")
                generic = external.lookup_external_code("P0301", "Unknown Make")
                self.assertEqual(generic["manufacturer"], "GENERIC")

    def test_manufacturer_alias_normalization(self):
        self.assertEqual(external._manufacturer_key("Mercedes-Benz"), "MERCEDES_BENZ")
        self.assertEqual(external._manufacturer_key("Maruti Suzuki"), "SUZUKI")


if __name__ == "__main__":
    unittest.main()
