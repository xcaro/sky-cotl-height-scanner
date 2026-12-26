import base64
import unittest

from sky_height.calculator import calculate_height, decode_and_calculate


def encode(data: str) -> str:
    return base64.urlsafe_b64encode(data.encode()).decode().rstrip("=")


class CalculatorTests(unittest.TestCase):
    def test_both_qr_formats_match_reference(self):
        payloads = [
            "https://example.org/?o=" + encode('{"h":1.2,"s":0.05}'),
            "sky://" + encode('"body":{"height":1.2,"scale":50000000}'),
            encode('{"h":1.2,"s":5e-2}'),
            encode('{"h":1.2,"s":50000000}'),
            encode("h:1.2,s:0.05"),
            encode('1.2,"s":0.05'),
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                result = decode_and_calculate(payload)
                self.assertAlmostEqual(result["current"], 3.585)
                self.assertAlmostEqual(result["tallest"], 1.185)
                self.assertAlmostEqual(result["shortest"], 13.185)
                self.assertEqual(result["scale"], 0.05)
                self.assertEqual(result["height_raw"], 1.2)

    def test_url_safe_alphabet_and_query_suffix(self):
        data = b'\xfb\xff{"h":-0.25,"s":-50000000}'
        value = base64.urlsafe_b64encode(data).decode().rstrip("=")
        result = decode_and_calculate(f"https://example.org/?o={value}&other=1")
        self.assertEqual(result, calculate_height(-0.25, -0.05))

    def test_height_limits(self):
        self.assertEqual(
            calculate_height(2, 0)["current"], calculate_height(0, 0)["tallest"]
        )
        self.assertEqual(
            calculate_height(-2, 0)["current"], calculate_height(0, 0)["shortest"]
        )
        for height in [-4, 4, float("nan"), float("inf")]:
            with (
                self.subTest(height=height),
                self.assertRaisesRegex(ValueError, "range"),
            ):
                calculate_height(height, 0.05)

    def test_invalid_data(self):
        for raw in [
            "",
            "???",
            "o=bad!",
            encode('{"s":0.05}'),
            encode('{"h":1}'),
            encode('"body":{"height":1.2}'),
        ]:
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "height QR"):
                decode_and_calculate(raw)
