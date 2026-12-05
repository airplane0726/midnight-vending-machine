"""作品別の月の上限・予備・見積もりの余裕・予約（並行でも上限を超えない）。本番の生成・投稿は呼ばない。"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from storyengine import budget


class TestWorkBudget(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "budget").mkdir()
        pol = {"monthly_cap_jpy": 3000, "per_episode_cap_jpy": 300, "timezone": "Asia/Tokyo", "usd_jpy_rate": 160,
               "series_caps_jpy": {"midnight-vending-machine": 1500, "unscripted-ai": 1200},
               "series_episode_caps_jpy": {"unscripted-ai": 240}, "reserve_jpy": 300, "reserve_auto_use": False,
               "series_aliases": {"strange-factory": "unscripted-ai"}, "estimate_margin": 1.15}
        (self.root / "budget" / "policy.json").write_text(json.dumps(pol), encoding="utf-8")
        self.month = budget.current_month("Asia/Tokyo")
        self.spend("midnight-vending-machine", 2, 0.4608)
        self.spend("strange-factory", None, 0.77)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def spend(self, series, ep, usd):
        p = self.root / "budget" / "ledger.json"
        d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"deposits": [], "other_spends": []}
        d["other_spends"].append({"month": self.month, "series": series, "episode": ep, "usd": usd})
        p.write_text(json.dumps(d), encoding="utf-8")

    def test_used_cost_split_by_work_without_double_count(self):
        s = budget.summary(self.root, series="midnight-vending-machine", episode=3)
        self.assertAlmostEqual(s["by_work_jpy"]["midnight-vending-machine"], 73.728, places=2)
        self.assertAlmostEqual(s["by_work_jpy"]["unscripted-ai"], 123.2, places=2)
        self.assertAlmostEqual(sum(s["by_work_jpy"].values()), s["month_spent_jpy"], places=6)

    def test_work_cap_and_episode_cap(self):
        # UNSCRIPTED AI は1企画240円まで（見積もりは1.15倍）
        budget.check(1.30, series="unscripted-ai", episode=2, root=self.root)          # 239.2円
        with self.assertRaises(budget.BudgetError):
            budget.check(1.31, series="unscripted-ai", episode=2, root=self.root)      # 241円
        for ep in range(10, 16):                                                       # 作品の月上限 1,200円
            self.spend("unscripted-ai", ep, 1.2)
        with self.assertRaises(budget.BudgetError) as cm:
            budget.check(0.5, series="unscripted-ai", episode=20, root=self.root)
        self.assertIn("unscripted-ai の月の上限", str(cm.exception))
        budget.check(0.5, series="midnight-vending-machine", episode=3, root=self.root)  # 自販機は別枠

    def test_unknown_work_is_refused(self):
        with self.assertRaises(budget.BudgetError):
            budget.check(0.1, series="other-show", episode=1, root=self.root)

    def test_reservations_count_until_closed(self):
        r1 = budget.reserve(0.7, series="midnight-vending-machine", episode=3, holder="a", root=self.root)
        self.assertAlmostEqual(r1["jpy"], 128.8, places=1)
        # 予約は使用中として数える: 自販機 1,500円 − 消費 74円 − 予約 129円 の範囲を超える依頼は通らない
        with self.assertRaises(budget.BudgetError):
            budget.check(7.0, series="midnight-vending-machine", episode=4, root=self.root)
        budget.close_reservation(r1["id"], "released", root=self.root)
        budget.check(7.0, series="midnight-vending-machine", episode=4, allow_over_episode=True, root=self.root)
        with self.assertRaises(budget.BudgetError):
            budget.close_reservation(r1["id"], "settled", root=self.root)               # 二重に閉じない

    def test_reserve_not_used_automatically(self):
        # 自販機 1,500＋UNSCRIPTED AI 1,200＝2,700円が自動で使える上限（予備 300円は使わない）
        for ep in range(30, 42):
            self.spend("midnight-vending-machine", ep, 0.75)                            # 1,440円 + 74円
        with self.assertRaises(budget.BudgetError):
            budget.check(0.2, series="midnight-vending-machine", episode=50, root=self.root)


if __name__ == "__main__":
    unittest.main()


class TestReserveFunding(TestWorkBudget):
    """利用者が個別に許可した予備からの充当（funding=reserve）。全体の消費には1回だけ数え、自動で使える枠からは引かない。"""

    def add_ai_model(self, **extra):
        p = self.root / "budget" / "ledger.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["other_spends"].append({"month": self.month, "series": "ai-model", "episode": 1, "usd": 0.45, **extra})
        p.write_text(json.dumps(d), encoding="utf-8")
        pol = json.loads((self.root / "budget" / "policy.json").read_text(encoding="utf-8"))
        pol.pop("series_caps_jpy")   # 全体の枠だけを確かめる
        (self.root / "budget" / "policy.json").write_text(json.dumps(pol), encoding="utf-8")

    def estimate_usd(self, jpy):
        return jpy / 160 / 1.15

    def test_reserve_funded_spend_counted_once_and_not_against_auto_pool(self):
        self.add_ai_model(funding="reserve")
        s = budget.summary(self.root, series="midnight-vending-machine", episode=3)
        self.assertAlmostEqual(s["reserve_used_jpy"], 72.0, places=6)
        self.assertAlmostEqual(s["month_spent_jpy"], 73.728 + 123.2 + 72.0, places=2)   # 1回だけ
        # 自動で使える枠 2,700円 − 196.9円 = 2,503.1円。予備からの72円は引かない → 2,490円の見積もりは通る
        budget.check(self.estimate_usd(2490), series="midnight-vending-machine", episode=3, root=self.root, allow_over_episode=True)
        with self.assertRaises(budget.BudgetError):
            budget.check(self.estimate_usd(2510), series="midnight-vending-machine", episode=3, root=self.root, allow_over_episode=True)

    def test_without_funding_flag_counts_against_auto_pool(self):
        self.add_ai_model()
        s = budget.summary(self.root, series="midnight-vending-machine", episode=3)
        self.assertEqual(s["reserve_used_jpy"], 0)
        with self.assertRaises(budget.BudgetError):   # 196.9 + 72 + 2,490 > 2,700
            budget.check(self.estimate_usd(2490), series="midnight-vending-machine", episode=3, root=self.root, allow_over_episode=True)
