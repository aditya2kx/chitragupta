from __future__ import annotations

import base64
import unittest
from unittest.mock import patch

from skills.gmail.otp_inbox import extract_code, wait_for_code

M = "skills.gmail.otp_inbox"


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _adp_mail(code: str, received_ms: int) -> dict:
    html = (
        "<html><body><p>Here is your ADP verification code.</p>"
        f"<p style='font-size:24px'><b>{code}</b></p>"
        "<p>This code is valid for 10 minutes. Client #30109821</p></body></html>"
    )
    return {
        "internalDate": str(received_ms),
        "payload": {"mimeType": "multipart/alternative", "parts": [
            {"mimeType": "text/plain", "body": {}},
            {"mimeType": "text/html", "body": {"data": _b64(html)}},
        ]},
    }


class TestExtractCode(unittest.TestCase):
    def test_code_in_html_mail(self):
        html = "<p>Your verification code is</p><b>482913</b><p>Client #30109821</p>"
        self.assertEqual(extract_code(html), "482913")

    def test_longer_numbers_and_ids_are_not_codes(self):
        self.assertIsNone(extract_code("Client ID 30109821, ref #123456"))

    def test_no_code(self):
        self.assertIsNone(extract_code(""))


class TestWaitForCode(unittest.TestCase):
    """A multipart ADP mail, as the Gmail API returns it, yields its code."""

    def _run(self, messages, since):
        def get(path, token):
            if path.startswith("messages?"):
                return {"messages": [{"id": k} for k in messages]}
            return messages[path.split("/")[1].split("?")[0]]

        with patch(f"{M}._grant", return_value={}), patch(f"{M}._token", return_value="t"), \
             patch(f"{M}._get", side_effect=get), patch(f"{M}.time.sleep"):
            return wait_for_code("from:adp", since_epoch=since, timeout_s=1, poll_s=0)

    def test_code_from_mail_sent_after_the_request(self):
        mails = {"new": _adp_mail("482913", 1_000_000)}
        self.assertEqual(self._run(mails, since=999.0), "482913")

    def test_older_mail_is_ignored(self):
        mails = {"old": _adp_mail("111111", 500_000)}
        self.assertIsNone(self._run(mails, since=999.0))


if __name__ == "__main__":
    unittest.main()
