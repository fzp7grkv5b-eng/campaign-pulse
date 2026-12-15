import csv
import os
import tempfile
import unittest
from datetime import datetime

import campaign_pulse as cp

ROWS = [
    # ts, session, source, page, action, amount
    ("2026-12-08T10:05", "a1", "ad", "/event", "view", ""),        # bounced ad session
    ("2026-12-08T10:06", "a2", "ad", "/event", "view", ""),
    ("2026-12-08T10:06", "a2", "ad", "/event", "coupon", ""),     # coupon, still bounced
    ("2026-12-08T10:07", "a3", "ad", "/event", "view", ""),
    ("2026-12-08T10:08", "a3", "ad", "/product", "view", ""),
    ("2026-12-08T10:09", "a3", "ad", "/cart", "add_to_cart", ""),
    ("2026-12-08T10:12", "a3", "ad", "/checkout", "order", "30000"),
    ("2026-12-08T11:30", "late", "ad", "/event", "view", ""),     # outside window
    ("2026-12-01T10:10", "b1", "organic", "/home", "view", ""),   # baseline
    ("2026-12-01T10:20", "b1", "organic", "/checkout", "order", "10000"),
]


class CampaignPulseTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(fd, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["ts", "session_id", "source", "page", "action", "amount"])
            w.writerows(ROWS)
        self.rows = cp.load(self.path)

    def tearDown(self):
        os.remove(self.path)

    def test_campaign_window(self):
        s = cp.window_stats(self.rows, datetime(2026, 12, 8, 10), datetime(2026, 12, 8, 11), "/event")
        self.assertEqual((s.sessions, s.ad_sessions), (3, 3))
        self.assertEqual(s.landing_only, 2)
        self.assertAlmostEqual(s.bounce_rate, 2 / 3)
        self.assertEqual((s.coupon_sessions, s.cart_sessions, s.ad_orders), (1, 1, 1))
        self.assertEqual(s.revenue, 30000)

    def test_summary_change(self):
        now = cp.window_stats(self.rows, datetime(2026, 12, 8, 10), datetime(2026, 12, 8, 11), "/event")
        base = cp.window_stats(self.rows, datetime(2026, 12, 1, 10), datetime(2026, 12, 1, 11), "/event")
        s = cp.summarize(now, base)
        self.assertEqual(s["revenue"], [30000, 10000, "+200.0%"])
        self.assertEqual(cp.change(5, 0), "n/a")

    def test_cli_without_grok_key(self):
        out = self.path + ".html"
        try:
            self.assertEqual(cp.main([self.path, "--start", "2026-12-08T10:00", "--out", out]), 0)
            with open(out, encoding="utf-8") as f:
                self.assertIn("landing bounce rate", f.read())
        finally:
            os.remove(out)


if __name__ == "__main__":
    unittest.main()
