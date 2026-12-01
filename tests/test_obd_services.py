import unittest

from obd_services import clear_dtcs, read_dtc_mode, read_live_pid, read_freeze_frame, _decode_pid

class FakeScanner:
    def __init__(self, responses):
        self.responses = responses
        self.commands = []

    def command(self, command, wait=0.25):
        self.commands.append(command)
        return self.responses.get(command, "NO DATA")

class OBDServiceTests(unittest.TestCase):
    def test_pending_dtc_decode(self):
        scanner = FakeScanner({"07": "47 01 33"})
        codes, raw = read_dtc_mode(scanner, "pending")
        self.assertEqual(codes, ["P0133"])
        self.assertEqual(scanner.commands, ["07"])

    def test_permanent_dtc_decode(self):
        scanner = FakeScanner({"0A": "4A 01 33"})
        codes, _ = read_dtc_mode(scanner, "permanent")
        self.assertEqual(codes, ["P0133"])

    def test_live_rpm_scaling(self):
        scanner = FakeScanner({"010C": "41 0C 1A F8"})
        label, value, _ = read_live_pid(scanner, 0x0C)
        self.assertEqual(label, "Engine RPM")
        self.assertEqual(value, 1726.0)

    def test_coolant_temperature_scaling(self):
        self.assertEqual(_decode_pid(0x05, bytes([90])), 50)

    def test_freeze_frame_rpm(self):
        scanner = FakeScanner({"020C00": "42 0C 00 1A F8"})
        frame = read_freeze_frame(scanner, 0)
        self.assertEqual(frame[0x0C][0], "Engine RPM")
        self.assertEqual(frame[0x0C][1], 1726.0)

    def test_clear_requires_positive_ack(self):
        scanner = FakeScanner({"04": "44"})
        self.assertEqual(clear_dtcs(scanner), "44")

    def test_clear_rejects_error(self):
        scanner = FakeScanner({"04": "CAN ERROR"})
        with self.assertRaises(RuntimeError):
            clear_dtcs(scanner)

if __name__ == "__main__":
    unittest.main()
