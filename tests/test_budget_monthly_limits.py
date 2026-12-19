"""Japan-time policy changes apply to both reports and paid-operation guards."""
from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from storyengine import budget

ROOT = Path(__file__).resolve().parent.parent
DECEMBER = dt.datetime(2026, 12, 31, 14, 59, 59, tzinfo=dt.timezone.utc)
JANUARY = DECEMBER + dt.timedelta(seconds=1)


class TestMonthlyLimits(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dir = self.root / "budget"
        self.dir.mkdir()
        self.policy = self.dir / "policy.json"
        self.policy.write_bytes((ROOT / "budget" / "policy.json").read_bytes())

    @staticmethod
    def estimate(jpy):
        return jpy / 160 / 1.15

    def test_reports_and_load_switch_on_tokyo_month(self):
        p_dec, _ = budget.load(self.root, now=DECEMBER)
        p_jan, _ = budget.load(self.root, now=JANUARY)
        self.assertEqual((p_dec["budget_month"], p_dec["monthly_cap_jpy"], p_dec["reserve_jpy"]),
                         ("2026-12", 3000, 300))
        self.assertEqual((p_jan["budget_month"], p_jan["monthly_cap_jpy"], p_jan["reserve_jpy"]),
                         ("2027-01", 5000, 500))
        self.assertFalse(p_dec["reserve_auto_use"])
        self.assertFalse(p_jan["reserve_auto_use"])
        for month, expected in [
            ("2026-12", (1400, 1200, 100, 30)),
            ("2027-01", (2800, 1200, 500, 70)),
            ("2027-02", (2800, 1200, 500, 70)),
        ]:
            with self.subTest(month=month):
                s = budget.summary(self.root, month=month, series="ai-model", episode=1)
                caps = s["series_caps_jpy"]
                self.assertEqual((caps["midnight-vending-machine"], caps["unscripted-ai"],
                                  s["work_cap_jpy"], s["per_episode_cap_jpy"]), expected)

    def test_december_spending_does_not_expand_until_january(self):
        bill = self.dir / "ledger.json"
        bill.write_text(json.dumps({"other_spends": [
            {"month": "2026-12", "series": "midnight-vending-machine", "episode": 3, "usd": 8.5},
            {"month": "2026-12", "series": "ai-model", "episode": 3, "usd": 0.1, "funding": "reserve"},
        ]}), encoding="utf-8")
        bill_before = bill.read_bytes()
        with self.assertRaisesRegex(budget.BudgetError, "月の上限 1400円"):
            budget.check(self.estimate(41), series="midnight-vending-machine", episode=4,
                         root=self.root, now=DECEMBER)
        result = budget.check(self.estimate(41), series="midnight-vending-machine", episode=4,
                              root=self.root, now=JANUARY)
        self.assertEqual((result["month"], result["month_spent_jpy"]), ("2027-01", 0))
        prev = budget.summary(self.root, month="2026-12", series="midnight-vending-machine")
        self.assertEqual((prev["month_spent_jpy"], prev["reserve_used_jpy"]), (1376, 16))
        self.assertEqual(bill.read_bytes(), bill_before)

    def test_reservation_and_approval_use_the_same_month(self):
        pending = budget.reserve(self.estimate(25), series="ai-model", episode=1,
                                 holder="dec", root=self.root, now=DECEMBER)
        self.assertEqual((pending["month"], pending["jpy"]), ("2026-12", 25))
        with self.assertRaisesRegex(budget.BudgetError, "1本の上限 30円"):
            budget.reserve(self.estimate(40), series="ai-model", episode=2,
                           holder="dec-refused", root=self.root, now=DECEMBER)
        new = budget.reserve(self.estimate(40), series="ai-model", episode=2,
                             holder="jan", root=self.root, now=JANUARY)
        self.assertEqual((new["month"], new["jpy"]), ("2027-01", 40))
        self.assertEqual(budget.open_reservations(self.root, month="2026-12"), [pending])
        self.assertEqual(budget.open_reservations(self.root, month="2027-01"), [new])

    def test_malformed_future_limit_fails_closed(self):
        raw = json.loads(self.policy.read_text())
        raw["effective_monthly_limits"]["2027-01"].pop("reserve_jpy")
        self.policy.write_text(json.dumps(raw))
        with self.assertRaises(budget.BudgetError):
            budget.check(self.estimate(1), series="ai-model", episode=1, root=self.root, now=DECEMBER)


if __name__ == "__main__":
    unittest.main()
