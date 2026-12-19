"""Instagram 受け渡し素材: 投稿文のハッシュタグ上限・AI 明記、投稿候補日時（既存予約・同じ日時の公開を避ける）。"""
import datetime as dt
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from storyengine import instagram_pack as ip
from storyengine.series import load_series
from tests.test_media import SERIES_SRC, ignore_after_first

JST = dt.timezone(dt.timedelta(hours=9))


class InstagramPackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "s"
        shutil.copytree(SERIES_SRC, self.root, ignore=ignore_after_first("drafts", "media", ".lock"))
        self.series = load_series(self.root)
        (self.root / "publish" / "ep001").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_caption(self, text):
        (self.root / "publish" / "ep001" / "instagram.md").write_text(text, encoding="utf-8")

    def test_caption_trims_hashtags_and_requires_ai(self):
        self.write_caption("本文\n※AIで作った絵をもとに制作\n\n#a #b #c #d #e #f #g\n")
        c = ip.caption(self.series, 1)
        self.assertEqual(c["hashtags"], ["#a", "#b", "#c", "#d", "#e"])
        self.assertEqual(c["dropped_hashtags"], ["#f", "#g"])
        self.assertTrue(all(x["ok"] for x in c["checks"]))
        self.write_caption("本文だけ\n#a\n")
        self.assertFalse(next(x for x in ip.caption(self.series, 1)["checks"] if "AI" in x["item"])["ok"])

    def write_queue(self, entries):
        ip.queue_path(self.series).write_text(json.dumps({"post_time": "19:00", "entries": entries}), encoding="utf-8")

    def cal(self, **kw):
        c = {"enabled": True, "first_episode": 1, "first_date": "2026-12-06", "interval_days": 3, "publish_time": "19:00"}
        c.update(kw)
        (self.root / "production" / "publish_calendar.json").write_text(json.dumps(c), encoding="utf-8")

    def q(self, ep, day):
        return {"episode": ep, "account": ip.target(self.series)["username"], "at": f"2026-12-{day}T19:00:00+09:00",
                "status": "scheduled"}

    def test_split_when_same_time_as_other_episode(self):
        self.cal(date_overrides={"5": "2026-12-17"})          # 第6話 12/21、第7話 12/24
        self.write_queue([self.q(k, 18 + k) for k in range(1, 6)])   # 12/19〜23
        s = ip.slot_candidates(self.series, 6, now=dt.datetime(2026, 12, 19, 13, 0, tzinfo=JST))
        self.assertEqual(s["status"], "split")
        self.assertEqual([c["at"][:16] for c in s["candidates"]], ["2026-12-24T19:00", "2026-12-25T19:00"])
        self.assertTrue(s["candidates"][0]["conflict"])

    def test_ready_and_already_queued(self):
        self.cal()
        self.write_queue([self.q(1, 19)])
        s = ip.slot_candidates(self.series, 2, now=dt.datetime(2026, 12, 19, 13, 0, tzinfo=JST))
        self.assertEqual((s["status"], len(s["candidates"])), ("ready", 1))
        self.assertEqual(s["candidates"][0]["at"][:16], "2026-12-20T19:00")
        self.assertEqual(ip.slot_candidates(self.series, 1)["status"], "already_queued")

    def test_adopted_slot_is_used_and_blocks_others(self):
        self.cal(date_overrides={"5": "2026-12-17"})
        e = self.q(6, 24)
        e["status"] = "adopted"
        self.write_queue([self.q(k, 18 + k) for k in range(1, 6)] + [e])
        now = dt.datetime(2026, 12, 19, 13, 0, tzinfo=JST)
        s = ip.slot_candidates(self.series, 6, now=now)
        self.assertEqual((s["status"], s["candidates"][0]["at"][:16]), ("adopted", "2026-12-24T19:00"))
        s7 = ip.slot_candidates(self.series, 7, now=now)        # 第7話は採用済みの 12/24 を避ける
        self.assertNotIn("2026-12-24T19:00", [c["at"][:16] for c in s7["candidates"]])


if __name__ == "__main__":
    unittest.main()
