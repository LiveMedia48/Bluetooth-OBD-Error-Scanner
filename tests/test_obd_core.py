import unittest

from obd_core.elm327 import ELM327Client, ELM327Config
from obd_core.modes import decode_dtc_payload, response_bytes, supported_pid_bitmap
from obd_core.models import DTC
from obd_core.transport import TransportTimeout


class FakeTransport:
    def __init__(self, replies):
        self.replies = list(replies)
        self.writes = []
    def write(self, data):
        self.writes.append(data)
    def read_until(self, terminator, timeout):
        value = self.replies.pop(0)
        if isinstance(value, Exception):
            raise value
        return value if isinstance(value, bytes) else value.encode("ascii")
    def close(self):
        pass


class CoreTests(unittest.TestCase):
    def test_response_classification(self):
        transport = FakeTransport([b"NO DATA\r>"])
        client = ELM327Client(transport)
        self.assertEqual(client.command("010C").status, "no_data")

    def test_decode_dtc(self):
        self.assertEqual(decode_dtc_payload(bytes.fromhex("01 33"))[0].code, "P0133")

    def test_response_bytes_ignores_words(self):
        self.assertEqual(response_bytes("SEARCHING...\r41 0C 1A F8>"), bytes.fromhex("41 0C 1A F8"))

    def test_pid_bitmap(self):
        transport = FakeTransport([ "41 00 80 00 00 00\r>" ])
        client = ELM327Client(transport)
        self.assertEqual(supported_pid_bitmap(client, 0), {1})

    def test_timeout_propagates(self):
        transport = FakeTransport([TransportTimeout("late")])
        client = ELM327Client(transport)
        with self.assertRaises(TransportTimeout):
            client.command("010C")


if __name__ == "__main__":
    unittest.main()
