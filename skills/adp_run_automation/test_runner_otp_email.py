"""ADP 2FA code source: inbox first when emailed, Slack ask as the fallback."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from agents.bhaga.scripts.otp_gate import OtpWaitTimeout
from skills.adp_run_automation.runner import _await_adp_code

INBOX = "skills.gmail.otp_inbox.wait_for_code"
SLACK = "skills.slack.adapter.request_otp"


class TestAwaitAdpCode(unittest.TestCase):
    def test_emailed_code_read_from_inbox_without_slack(self):
        with patch(INBOX, return_value="482913") as inbox, patch(SLACK) as slack:
            code = _await_adp_code(via_email=True, sent_at=100.0, wait_s=540, store="houston")
        self.assertEqual(code, "482913")
        self.assertEqual(inbox.call_args.kwargs["since_epoch"], 100.0)
        slack.assert_not_called()

    def test_email_wait_is_capped_below_the_passcode_window(self):
        with patch(INBOX, return_value="482913") as inbox, patch(SLACK):
            _await_adp_code(via_email=True, sent_at=0.0, wait_s=540, store="palmetto")
        self.assertLessEqual(inbox.call_args.kwargs["timeout_s"], 180)

    def test_missing_email_falls_back_to_slack(self):
        with patch(INBOX, return_value=None), patch(SLACK, return_value="111222") as slack:
            code = _await_adp_code(via_email=True, sent_at=0.0, wait_s=540, store="palmetto")
        self.assertEqual(code, "111222")
        self.assertIn("emailed", slack.call_args.kwargs["phone_hint"])

    def test_sms_path_never_reads_the_inbox(self):
        with patch(INBOX) as inbox, patch(SLACK, return_value="333444"):
            code = _await_adp_code(via_email=False, sent_at=0.0, wait_s=540, store="palmetto")
        self.assertEqual(code, "333444")
        inbox.assert_not_called()

    def test_no_code_anywhere_times_out(self):
        with patch(INBOX, return_value=None), patch(SLACK, return_value=None):
            with self.assertRaises(OtpWaitTimeout):
                _await_adp_code(via_email=True, sent_at=0.0, wait_s=540, store="palmetto")


if __name__ == "__main__":
    unittest.main()
