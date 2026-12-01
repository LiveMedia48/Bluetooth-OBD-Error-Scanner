import tempfile
import unittest
from pathlib import Path

from obd_core.elm327 import ELM327Client
from obd_core.testing import MockTransport, ReplayTransport
from obd_core.transport import TransportError, TransportTimeout


class MockTransportTests(unittest.TestCase):
    def test_records_commands_and_returns_reply(self):
        transport = MockTransport(["41 0C 1A F8\\r>"])
        client = ELM327Client(transport)
        response = client.command("010C")
        self.assertEqual(response.raw, "41 0C 1A F8")
        self.assertEqual(transport.writes, [b"010C\\r"])

    def test_empty_queue_times_out(self):
        with self.assertRaises(TransportTimeout):
            MockTransport().read_until(b">", 0.1)

    def test_close_blocks_io(self):
        transport = MockTransport()
        transport.close()
        with self.assertRaises(TransportError):
            transport.write(b"ATZ")


class ReplayTransportTests(unittest.TestCase):
    def test_replays_golden_session(self):
        fixture = Path(__file__).parent / "fixtures" / "elm_basic_session.json"
        transport = ReplayTransport(fixture)
        client = ELM327Client(transport)
        self.assertIn("ELM327", client.command("ATI").raw)
        self.assertIn("ISO 15765", client.command("ATDP").raw)
        self.assertEqual(client.command("010C").raw, "41 0C 1A F8")
        self.assertEqual(transport.pending_replies, 0)
        self.assertEqual(len(transport.expected_commands), 0)


if __name__ == "__main__":
    unittest.main()
