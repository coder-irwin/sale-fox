"""Rediffmail OTP parser on the real inbox text (6 Dec 2026)."""
import unittest
from datetime import datetime
import otp_mailbox as om

INBOX = """Inbox
Rediff Pay
06:54 PM
5 Payments Complete, Reward Unlock!
4 MB
Flipkart . com
07:21 PM
Flipkart Account - 731902 is your verification code for secure access
35 KB
Flipkart . com
25/11/2026 10:37 PM
Flipkart Account - 226464 is your verification code for secure access
35 KB"""


class MailboxTests(unittest.TestCase):
    def test_parse_today_and_older(self):
        now = datetime(2026, 12, 6, 19, 22)
        rows = om.parse_inbox(INBOX, "flipkart", now)
        self.assertEqual(rows, [(datetime(2026, 12, 6, 19, 21), "731902"), (datetime(2026, 11, 25, 22, 37), "226464")])

    def test_only_new_codes_count(self):
        now = datetime(2026, 12, 6, 19, 22)
        since = datetime(2026, 12, 6, 19, 21, 40)
        floor = since.replace(second=0) - om.timedelta(minutes=1)
        fresh = [c for t, c in om.parse_inbox(INBOX, "flipkart", now) if t >= floor]
        self.assertEqual(fresh, ["731902"])  # the November code is never used

    def test_mailbox_profile_detected(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as home, patch.object(Path, "home", return_value=Path(home)):
            self.assertFalse(om.has_mailbox("salefox.demo3@rediffmail.com"))
            (om.profile_dir("salefox.demo3@rediffmail.com") / "Default").mkdir(parents=True)
            self.assertTrue(om.has_mailbox("salefox.demo3@rediffmail.com"))  # case-insensitive


class IdentityTests(unittest.TestCase):
    class FakeDriver:
        def __init__(self, value): self.value = value
        def get_cookies(self): return [{"name": "Rl", "value": self.value}]

    def test_wrong_account_refused(self):
        with self.assertRaises(RuntimeError):
            om.check_identity(self.FakeDriver("salefox.demo4%40rediffmail.com"), "salefox.demo2@rediffmail.com")

    def test_right_account_ok(self):
        om.check_identity(self.FakeDriver("salefox.demo2%40rediffmail.com"), "salefox.demo2@rediffmail.com")


if __name__ == "__main__":
    unittest.main()
