import unittest
from unittest.mock import patch

import web_dashboard
from web_dashboard import DashboardSession, WEB_ROOT


class DashboardSessionTests(unittest.TestCase):
    def test_initial_state_is_disconnected_and_has_no_fake_values(self):
        session = DashboardSession(refresh_seconds=0.5)
        try:
            state = session.snapshot()
            self.assertFalse(state["connected"])
            self.assertEqual(state["live_data"], [])
            self.assertIsNone(state["vin"])
        finally:
            session.close()

    def test_dashboard_html_exists(self):
        self.assertTrue((WEB_ROOT / "index.html").is_file())

    def test_live_data_records_values_units_and_history(self):
        session = DashboardSession(refresh_seconds=0.5, history_limit=2)
        try:
            for value in (1000.0, 1200.0, 1400.0):
                session._record_live_data({
                    0x0C: ("Engine RPM", value, "41 0C 00 00")
                })

            state = session.snapshot()
            self.assertEqual(state["live_data"][0]["pid"], 0x0C)
            self.assertEqual(state["live_data"][0]["unit"], "rpm")
            self.assertEqual(state["live_data"][0]["value"], 1400.0)
            self.assertEqual(len(state["history"]["12"]), 2)
            self.assertEqual(
                [sample["value"] for sample in state["history"]["12"]],
                [1200.0, 1400.0],
            )
        finally:
            session.close()

    def test_freeze_frame_requires_connection(self):
        session = DashboardSession(refresh_seconds=0.5)
        try:
            with self.assertRaisesRegex(RuntimeError, "Connect to a vehicle ECU"):
                session.freeze_frame()
        finally:
            session.close()

    def test_freeze_frame_returns_unit_aware_ecu_values(self):
        session = DashboardSession(refresh_seconds=0.5)
        try:
            class FakeScanner:
                def close(self):
                    pass

            session.scanner = FakeScanner()
            session.state["connected"] = True
            with patch.object(
                web_dashboard,
                "read_freeze_frame",
                return_value={
                    0x0C: ("Engine RPM", 1726.0, "42 0C 1A F8"),
                    0x05: ("Coolant Temperature", 50, "42 05 5A"),
                },
            ):
                result = session.freeze_frame(0)

            self.assertEqual(result["frame"], 0)
            self.assertIsInstance(result["timestamp"], float)
            self.assertEqual(
                [(item["pid"], item["unit"], item["value"]) for item in result["data"]],
                [(0x05, "celsius", 50), (0x0C, "rpm", 1726.0)],
            )
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
