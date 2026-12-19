"""予備からの単発充当（利用者が個別に承認したものだけ）の予約。"""
import datetime as dt
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from storyengine import budget

ROOT = Path(__file__).resolve().parent.parent
NOW = dt.datetime(2026, 12, 19, 6, 30, tzinfo=dt.timezone.utc)


class ReserveOneOffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        b = self.tmp / "budget"; b.mkdir()
        pol = json.loads((ROOT / "budget" / "policy.json").read_text())
        pol.pop("effective_monthly_limits", None)
        pol.update(monthly_cap_jpy=3000, reserve_jpy=300, reserve_auto_use=False, usd_jpy_rate=160, estimate_margin=1.15,
                   series_caps_jpy={"ai-model": 100, "other": 2600})
        (b / "policy.json").write_text(json.dumps(pol))
        (b / "ledger.json").write_text(json.dumps({"deposits": [], "other_spends": [
            {"month": "2026-12", "series": "ai-model", "episode": 1, "usd": 0.6, "funding": "reserve"}]}))  # 予備から96円使用済み
        (b / "reservations.json").write_text(json.dumps({"items": []}))
        self.ex = {"requests": [], "paused": {}, "reserve_approvals": [
            {"id": "X1", "work": "ai-model", "month": "2026-12", "max_jpy": 120, "status": "approved",
             "expires_at": "2026-12-26T00:00:00+00:00"}]}
        self._write()

    def _write(self):
        (self.tmp / "budget" / "exceptions.json").write_text(json.dumps(self.ex))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def r(self, usd, aid="X1"):
        return budget.reserve_one_off(usd, series="ai-model", episode=4, holder="h", approval_id=aid, root=self.tmp, now=NOW)

    def test_within_approval_and_outside_work_cap(self):
        a = self.r(0.08); b = self.r(0.25); c = self.r(0.25)   # 14.72+46+46=106.72
        self.assertEqual([a["funding"], a["approval_id"]], ["reserve", "X1"])
        self.assertAlmostEqual(a["jpy"] + b["jpy"] + c["jpy"], 106.72, places=2)
        with self.assertRaises(budget.BudgetError):
            self.r(0.08)   # 合計が承認の120円を超える
        with self.assertRaises(budget.BudgetError):   # 通常の予約（作品の月の枠100円）は変わらず通らない
            budget.reserve(0.08, series="ai-model", episode=4, holder="h", root=self.tmp, now=NOW)

    def test_released_does_not_count(self):
        a = self.r(0.25)
        budget.close_reservation(a["id"], "released", root=self.tmp)
        self.r(0.25); self.r(0.25)

    def test_reserve_left_and_validity(self):
        self.ex["reserve_approvals"][0]["max_jpy"] = 500; self._write()
        self.r(0.5); self.r(0.25)   # 92+46 = 138 ≦ 残り204
        with self.assertRaises(budget.BudgetError):
            self.r(0.5)   # 予備の残りを超える
        for change in ({"status": "pending"}, {"expires_at": "2026-12-18T00:00:00+00:00"}, {"work": "other"}):
            self.ex["reserve_approvals"][0].update({"status": "approved", "expires_at": "2026-12-26T00:00:00+00:00", "work": "ai-model", **change})
            self._write()
            with self.assertRaises(budget.BudgetError):
                self.r(0.01)
        with self.assertRaises(budget.BudgetError):
            self.r(0.01, aid="NOPE")


if __name__ == "__main__":
    unittest.main()
