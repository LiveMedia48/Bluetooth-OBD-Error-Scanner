import unittest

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


if __name__ == "__main__":
    unittest.main()
