import unittest

from obd_scanner import clean_hex_response, decode_dtc_bytes


class DtcDecoderTests(unittest.TestCase):
    def test_decode_p0301(self):
        self.assertEqual(decode_dtc_bytes(bytes.fromhex("03 01")), ["P0301"])

    def test_decode_multiple_codes(self):
        self.assertEqual(
            decode_dtc_bytes(bytes.fromhex("03 00 04 20")),
            ["P0300", "P0420"],
        )

    def test_ignore_padding(self):
        self.assertEqual(decode_dtc_bytes(bytes.fromhex("03 01 00 00")), ["P0301"])

    def test_clean_elm_hex_response(self):
        self.assertEqual(clean_hex_response("43 01 33\r>"), bytes.fromhex("43 01 33"))


if __name__ == "__main__":
    unittest.main()
