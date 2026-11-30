import json
import tempfile
import unittest
from pathlib import Path

from dtc_database import load_database, lookup_code, validate_pack


class DtcDatabaseTests(unittest.TestCase):
    def test_builtin_database_has_starter_codes(self):
        database, warnings = load_database()
        self.assertIn("P0301", database)
        self.assertEqual(warnings, [])

    def test_generic_code_matches_india_market(self):
        records = lookup_code("P0420", market="IN")
        self.assertTrue(records)
        self.assertEqual(records[0]["code"], "P0420")

    def test_invalid_code_is_not_loaded(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text(json.dumps({
                "pack_name": "bad",
                "codes": [{"code": "NOT-A-CODE", "description": "Bad"}]
            }), encoding="utf-8")
            self.assertTrue(validate_pack(path))


if __name__ == "__main__":
    unittest.main()
