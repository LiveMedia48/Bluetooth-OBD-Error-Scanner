import unittest

from obd_core.elm327 import ELM327Client
from obd_core.modes import (
    decode_freeze_frame_payload,
    decode_vin_payload,
    response_bytes,
)


class FakeTransport:
    def __init__(self, reply=b"OK>"):
        self.reply = reply
        self.timeouts = []

    def write(self, data):
        self.last_write = data

    def read_until(self, terminator, timeout):
        self.timeouts.append(timeout)
        return self.reply

    def close(self):
        pass


class AdvancedModeDecoderTests(unittest.TestCase):
    def test_decode_vin_payload(self):
        payload = bytes.fromhex("49 02 01") + b"1M8GDM9AXKP042788"
        self.assertEqual(decode_vin_payload(payload), "1M8GDM9AXKP042788")

    def test_decode_vin_rejects_invalid_length(self):
        payload = bytes.fromhex("49 02 01") + b"1M8GDM9AXKP"
        self.assertIsNone(decode_vin_payload(payload))

    def test_decode_vin_rejects_forbidden_characters(self):
        payload = bytes.fromhex("49 02 01") + b"1M8GDM9AOKP042788"
        self.assertIsNone(decode_vin_payload(payload))

    def test_freeze_frame_payload_validation(self):
        payload = bytes.fromhex("42 0C 00 1A F8")
        self.assertEqual(
            decode_freeze_frame_payload(payload, 0x0C, 0),
            bytes.fromhex("1A F8"),
        )

    def test_freeze_frame_rejects_wrong_frame(self):
        payload = bytes.fromhex("42 0C 01 1A F8")
        self.assertIsNone(decode_freeze_frame_payload(payload, 0x0C, 0))

    def test_response_bytes_compact_hex(self):
        self.assertEqual(
            response_bytes("410C1AF8"),
            bytes.fromhex("41 0C 1A F8"),
        )

    def test_response_bytes_spaced_hex_and_status_text(self):
        self.assertEqual(
            response_bytes("SEARCHING...\\r41 0C 1A F8>"),
            bytes.fromhex("41 0C 1A F8"),
        )

    def test_zero_timeout_is_preserved(self):
        transport = FakeTransport()
        client = ELM327Client(transport)
        client.command("010C", timeout=0)
        self.assertEqual(transport.timeouts[-1], 0)


if __name__ == "__main__":
    unittest.main()
