"""公開保留中の話（next_episode_gate.held_episodes）: 素材・台帳を残したまま、承認・公開の対象から外し、次の話へ進める。"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from storyengine import auto, publish, tick
from storyengine.series import load_series
from tests.test_auto import TestCalendar


class TestHeldEpisode(TestCalendar):
    def hold(self, eps, platforms=("youtube_midnight",)):
        p = self.root / "publish" / "config.json"
        c = json.loads(p.read_text(encoding="utf-8"))
        c["next_episode_gate"] = {"required_platforms": list(platforms), "held_episodes": list(eps)}
        p.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")

    def test_previous_pending_skips_held_without_changing_ledger(self):
        self.hold([])
        self.assertTrue(publish.previous_pending(self.series, 2))   # 第1話は YouTube 未公開
        before = publish.load_ledger(self.series)["episodes"]["1"]["status"]
        self.hold([1])
        self.assertEqual(publish.previous_pending(self.series, 2), [])
        self.assertEqual(publish.load_ledger(self.series)["episodes"]["1"]["status"], before)   # 台帳は変えない

    def test_held_episode_is_not_published_even_when_due_and_approved(self):
        self.write_cal(publish_time="19:00")
        self.assertEqual(auto.publish_due(self.series, self.at("2026-12-05T19:30:00+09:00"))["episode"], 1)
        self.hold([1])
        self.assertIsNone(auto.publish_due(self.series, self.at("2026-12-05T19:30:00+09:00")))

    def test_held_episode_cannot_be_approved(self):
        self.hold([1])
        with self.assertRaises(auto.AutoError) as cm:
            auto.approve_publish(self.series, 1)
        self.assertIn("保留", str(cm.exception))

    def test_tick_does_not_alert_or_send_held_episode(self):
        self.write_cal(publish_time="19:00")
        self.hold([1])
        led = publish.load_ledger(self.series)["episodes"]
        self.assertNotIn(1, tick._next_unfinished(self.series, led))
        acts = tick.plan(self.series, self.at("2026-12-05T19:30:00+09:00"))
        self.assertFalse([a for a in acts if a.get("episode") == 1])


class TestRealSeriesHold(unittest.TestCase):
    """本番の設定（2026-12-27 もゆ承認）: 第7話を保留し、第8話 12/30・第9話 1/2（各 19:00 JST）。"""
    def setUp(self):
        self.series = load_series(Path(__file__).resolve().parents[1] / "series" / "midnight-vending-machine")

    def test_episode7_held_and_episode8_gate_open(self):
        self.assertIn(7, publish.held_episodes(self.series))
        self.assertEqual(publish.previous_pending(self.series, 8), [])

    def test_slots_after_shift(self):
        got = {n: auto.slot_at(self.series, n).isoformat() for n in (5, 7, 8, 9)}
        self.assertEqual(got, {5: "2026-12-17T19:00:00+09:00", 7: "2026-12-27T19:00:00+09:00",
                               8: "2026-12-30T19:00:00+09:00", 9: "2027-01-02T19:00:00+09:00"})

    def test_published_episodes_are_not_resent(self):
        import datetime as dt
        led = publish.load_ledger(self.series)["episodes"]
        ypf = "youtube_midnight"
        for n in range(1, 7):
            self.assertIn(ypf, (led.get(str(n)) or {}).get("posts") or {}, f"第{n}話")
        d = auto.publish_due(self.series, dt.datetime(2026, 12, 28, 19, 30, tzinfo=auto.JST))
        self.assertIsNone(d)


if __name__ == "__main__":
    unittest.main()
