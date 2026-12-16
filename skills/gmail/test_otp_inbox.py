from __future__ import annotations

import unittest

from skills.gmail.otp_inbox import extract_code


class TestExtractCode(unittest.TestCase):
    def test_code_in_html_mail(self):
        html = "<p>Your verification code is</p><b>482913</b><p>Client #30109821</p>"
        self.assertEqual(extract_code(html), "482913")

    def test_longer_numbers_and_ids_are_not_codes(self):
        self.assertIsNone(extract_code("Client ID 30109821, ref #123456"))

    def test_no_code(self):
        self.assertIsNone(extract_code(""))


if __name__ == "__main__":
    unittest.main()
