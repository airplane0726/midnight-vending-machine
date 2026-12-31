import datetime as dt
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from storyengine import budget, carryover, ig_handoff, provider_balance as pb

ROOT = Path(__file__).resolve().parents[1]


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_with(credits):
    return lambda req, timeout=30: FakeResp(json.dumps({"creditBalance": credits}).encode())


def failing_opener(req, timeout=30):
    raise OSError("proxy refused")


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "budget").mkdir()
        shutil.copy(ROOT / "budget/policy.json", self.root / "budget/policy.json")
        (self.root / "budget/ledger.json").write_text(json.dumps({
            "deposits": [{"month": "2026-11", "provider": "openai", "amount": 5.0, "currency": "USD"}],
            "planned_deposits": [], "other_spends": [
                {"month": "2026-12", "provider": "runway", "usd": 1.0, "work": "unscripted-ai"},
                {"month": "2026-12", "provider": "openai", "usd": 0.5, "work": "unscripted-ai"}]}))
        (self.root / "budget/reservations.json").write_text(json.dumps({"items": []}))
        rec = self.root / "series/x/media/ep001"
        rec.mkdir(parents=True)
        rec.joinpath("records.json").write_text(json.dumps({"episode_number": 1, "slots": {
            "cut01_start": {"versions": [{"cost_usd": 3.0, "created_at": "2026-12-10T00:00:00Z", "status": "complete"}]},
            "cut02_video_trial": {"versions": [{"cost_usd": 0.25, "created_at": "2026-12-10T00:00:00Z"}]}}}))

    def tearDown(self):
        shutil.rmtree(self.root)


class TestProviderBalance(Base):
    def test_openai_is_estimate_not_actual(self):
        e = pb.openai_estimate(self.root)
        self.assertEqual(e["status"], "estimated")
        self.assertAlmostEqual(e["usd"], 1.5)            # 5.0 − 画像 3.0 − other openai 0.5（Runway の動画・other は除く）
        self.assertIn("未確認", e["note"])

    def test_openai_shortage_stops_with_screen_and_target(self):
        pb.check("openai", 1.0, episode="第9話", root=self.root)          # 1.15 ≤ 1.5
        with self.assertRaises(pb.BalanceError) as c:
            pb.check("openai", 1.4, episode="第10話", root=self.root)     # 1.61 > 1.5
        m = str(c.exception)
        for need in ("推定残高", "実残高は未確認", "不足 $0.11", "第10話", "platform.openai.com", "自動ではしない"):
            self.assertIn(need, m)

    def test_openai_without_deposit_record_is_unverified(self):
        (self.root / "budget/ledger.json").write_text(json.dumps({"deposits": [], "other_spends": []}))
        with self.assertRaises(pb.BalanceError) as c:
            pb.check("openai", 0.1, root=self.root)
        self.assertIn("確認できない", str(c.exception))

    def test_runway_actual_balance(self):
        r = pb.check("runway", 0.60, root=self.root, opener=opener_with(567))
        self.assertEqual(r["status"], "actual")
        with self.assertRaises(pb.BalanceError):
            pb.check("runway", 0.60, root=self.root, opener=opener_with(60))      # 0.69 必要
        with self.assertRaises(pb.BalanceError) as c:
            pb.check("runway", 0.60, root=self.root, opener=failing_opener)
        self.assertIn("確認できない", str(c.exception))

    def test_unknown_provider(self):
        with self.assertRaises(pb.BalanceError):
            pb.check("kling", 0.1, root=self.root)


class TestCarryover(Base):
    JAN2 = dt.datetime(2027, 1, 1, 15, 30, tzinfo=dt.timezone.utc)    # JST 1/2 00:30

    def test_close_records_without_raising_cap(self):
        r = carryover.close_month("2026-12", root=self.root, now=self.JAN2)
        self.assertEqual(r["cap_jpy"], 3000)
        self.assertGreater(r["unused_jpy"], 0)
        self.assertEqual(budget.load(self.root, month="2027-01")[0]["monthly_cap_jpy"], 5000)   # 上限は変わらない
        with self.assertRaises(budget.BudgetError):
            carryover.close_month("2026-12", root=self.root, now=self.JAN2)                   # 二度締めない

    def test_not_before_month_end_jst(self):
        before = dt.datetime(2026, 12, 31, 14, 0, tzinfo=dt.timezone.utc)                     # JST 12/31 23:00
        with self.assertRaises(budget.BudgetError):
            carryover.close_month("2026-12", root=self.root, now=before)

    def test_open_reservation_blocks(self):
        (self.root / "budget/reservations.json").write_text(json.dumps({"items": [
            {"id": "r1", "status": "open", "month": "2026-12", "usd": 0.1}]}))
        with self.assertRaises(budget.BudgetError):
            carryover.close_month("2026-12", root=self.root, now=self.JAN2)

    def test_dry_run_writes_nothing(self):
        carryover.close_month("2026-12", root=self.root, now=self.JAN2, dry_run=True)
        self.assertFalse(carryover.path(self.root).exists())


class TestIgHandoff(unittest.TestCase):
    OK = {"work": "unscripted-ai", "episode": 5, "account": "moyrr_ailab", "drive_file_id": "1abc", "sha256": "a" * 64,
          "approved_sha256": "a" * 64, "size_bytes": 1234, "cover_sec": 1.5, "caption": "題と説明",
          "hashtags": ["#ai", "#shorts2", "#exp", "#tech", "#lab"], "ai_label": True, "youtube_video_id": "abc",
          "youtube_publish_at": "2027-01-02T12:00:00Z", "instagram_at": "2027-01-02T21:00:00+09:00", "drive_sharing": "private"}

    def test_ok(self):
        self.assertEqual(ig_handoff.validate(self.OK), [])

    def test_rejects(self):
        bad = [({"hashtags": ["#a"] * 6}, "5個"), ({"ai_label": False}, "ai_label"), ({"drive_sharing": "anyone"}, "private"),
               ({"approved_sha256": "b" * 64}, "一致しない"), ({"caption": "x #tag"}, "混ぜない"),
               ({"instagram_at": "2027-01-02T20:00:00+09:00"}, "より前"), ({"drive_file_id": ""}, "ない")]
        for patch, word in bad:
            errs = ig_handoff.validate({**self.OK, **patch})
            self.assertTrue(any(word in e for e in errs), (patch, errs))


if __name__ == "__main__":
    unittest.main()
