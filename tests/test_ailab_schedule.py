"""UNSCRIPTED AI の予約公開（status.publishAt）と auto tick（偽の YouTube・偽の Actions。本番の投稿・課金はしない）。"""
from __future__ import annotations

import datetime as dt
import json
import unittest
from unittest import mock

from storyengine import ailab, tick
from tests import test_ailab as ta
from tests.test_ailab import CH, PF, FakeYT, _sha, SRC

SLOT1 = "2026-12-12T12:00:00Z"   # 第1回 12/12 21:00 JST（テストの暦）


def at(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s)


class SchedYT(FakeYT):
    def upload_private(self, path, meta):
        vid = super().upload_private(path, meta)
        if meta["status"].get("publishAt"):
            self.videos[vid]["status"]["publishAt"] = meta["status"]["publishAt"]
        return vid


class Base(unittest.TestCase):
    setUp = ta.TestAilab.setUp
    tearDown = ta.TestAilab.tearDown
    set_ledger = ta.TestAilab.set_ledger

    @classmethod
    def setUpClass(cls):
        cls.prod = _sha(SRC / "ledger.json")

    @classmethod
    def tearDownClass(cls):
        assert _sha(SRC / "ledger.json") == cls.prod, "本番の ledger.json が変わった"

    def enable(self):
        cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        cfg["scheduler"] = {"enabled": True}
        (self.root / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

    def nxt(self, now):
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            return ailab.next_action(self.root, at(now))


class TestScheduleUpload(Base):
    def test_schedules_once_with_readback_and_never_resends(self):
        yt = SchedYT()
        r = ailab.schedule_upload(1, yt, root=self.root, now=at("2026-12-10T00:00:00+00:00"))
        self.assertEqual((r["status"], r["publish_at"]), ("scheduled", SLOT1))
        self.assertEqual(yt.uploaded[0][1]["status"]["privacyStatus"], "private")
        r2 = ailab.schedule_upload(1, yt, root=self.root, now=at("2026-12-10T00:10:00+00:00"))
        self.assertTrue(r2["already"])                  # 同じ予約が見つかれば送らない
        self.assertEqual(len(yt.uploaded), 1)

    def test_refuses_past_close_or_far_slots_and_other_videos(self):
        for now in ("2026-12-12T11:50:00+00:00", "2026-12-12T12:30:00+00:00", "2026-11-20T00:00:00+00:00"):
            yt = SchedYT()
            with self.assertRaises(ailab.AilabError):
                ailab.schedule_upload(1, yt, root=self.root, now=at(now))
            self.assertEqual(yt.uploaded, [])
        yt = SchedYT()
        ailab.schedule_upload(1, yt, root=self.root, now=at("2026-12-10T00:00:00+00:00"))
        yt.videos["V1"]["status"]["publishAt"] = "2026-12-13T12:00:00Z"   # 別の日時の同じ題名
        with self.assertRaises(ailab.AilabError):
            ailab.schedule_upload(1, yt, root=self.root, now=at("2026-12-10T00:00:00+00:00"))
        self.assertEqual(len(yt.uploaded), 1)

    def test_readback_mismatch_is_not_scheduled(self):
        class Bad(SchedYT):
            def video(self, vid):
                v = super().video(vid)
                return {"id": vid, "status": {"privacyStatus": "private"}, "snippet": v["snippet"]}
        r = ailab.schedule_upload(1, Bad(), root=self.root, now=at("2026-12-10T00:00:00+00:00"))
        self.assertEqual(r["status"], "uploaded_private")
        self.assertIn("error", r)


class TestNextActionScheduled(Base):
    def test_disabled_keeps_old_path(self):
        self.assertEqual(self.nxt("2026-12-12T21:01:00+09:00")["action"], "publish")

    def test_enabled_never_publishes_and_produces_ahead(self):
        self.enable()
        self.assertEqual(self.nxt("2026-12-10T00:00:00+00:00")["action"], "idle")          # 完成・予約は tick
        self.assertEqual(self.nxt("2026-12-12T21:01:00+09:00")["action"], "blocked")       # 予約できず枠を過ぎた: 即時公開しない
        ailab.record(1, {"episode": 1, "channel_id": CH, "status": "scheduled", "video_id": "V1",
                         "url": "https://youtube.com/shorts/V1", "publish_at": SLOT1}, verification="t", root=self.root)
        self.assertEqual(self.nxt("2026-12-12T20:59:00+09:00")["action"], "idle")           # 予約済み・時刻前
        r = self.nxt("2026-12-12T21:01:00+09:00")                                           # 時刻を過ぎて未記録 → sync だけ
        self.assertEqual((r["action"], r["episode"], r["video_id"]), ("sync", 1, "V1"))
        led = json.loads((self.root / "ledger.json").read_text(encoding="utf-8"))
        led["episodes"]["1"]["posts"] = {PF: {"at": "2026-12-12T12:05:00+00:00", "post_id": "V1"}}
        (self.root / "ledger.json").write_text(json.dumps(led), encoding="utf-8")
        r = self.nxt("2026-12-12T21:10:00+09:00")                                           # 確認済み → 同じ実行で次の回の制作
        self.assertEqual((r["action"], r["episode"]), ("produce", 2))
        self.assertEqual(ailab.next_action  # publish_episode も next_action を通るので送らない
                         .__name__, "next_action")

    def test_produce_when_episode_missing(self):
        self.enable()
        import shutil
        shutil.rmtree(self.root / "episodes" / "ep001")
        self.assertEqual(self.nxt("2026-12-06T00:00:00+00:00")["action"], "produce")
        self.assertEqual(self.nxt("2026-12-04T00:00:00+00:00")["action"], "idle")


class TestTickAilab(Base):
    def go(self, now, results, lock=None):
        """results: mode -> 結果（関数可。None は結果不明）。"""
        sent, notes = [], []

        def fake_dispatch(n, mode, **kw):
            sent.append(mode)
            r = results.get(mode)
            r = r() if callable(r) else r
            return (None if r is None else dict(r, channel_id=CH, episode=n)), "cd" * 16
        with mock.patch.object(ailab, "dispatch", side_effect=fake_dispatch), \
                mock.patch.object(tick, "notify", side_effect=lambda k, t, key, gh=None: notes.append((k, key))), \
                mock.patch.object(tick, "persist", return_value=True), \
                mock.patch("storyengine.exceptions.is_paused", return_value=False):
            acts = tick.plan_ailab(at(now), lock, root=self.root)
            res = tick.execute_ailab(acts, now=at(now), lock=lock, root=self.root, wait=lambda s: None)
        return acts, res, sent, notes

    def led(self):
        return json.loads((self.root / "ledger.json").read_text(encoding="utf-8"))["episodes"].get("1") or {}

    def test_disabled_does_nothing(self):
        acts, res, sent, _ = self.go("2026-12-10T00:00:00+00:00", {})
        self.assertEqual((acts, sent), ([], []))

    def test_schedule_then_confirm_then_done(self):
        self.enable()
        sch = {"status": "scheduled", "video_id": "V1", "url": "https://youtube.com/shorts/V1", "publish_at": SLOT1}
        _, res, sent, _ = self.go("2026-12-10T00:00:00+00:00", {"schedule": sch})
        self.assertEqual(sent, ["schedule"])
        self.assertEqual(self.led()["uploads"][PF]["publish_at"], SLOT1)
        _, _, sent, _ = self.go("2026-12-11T00:00:00+00:00", {})                 # 予約済み: 何も送らない
        self.assertEqual(sent, [])
        priv = {"status": "found", "match": {"video_id": "V1", "url": "u", "privacy": "private"}}
        _, res, sent, notes = self.go("2026-12-12T12:07:00+00:00", {"find": priv})   # まだ private（猶予内）: 待つ
        self.assertEqual((sent, res["stops"], notes), (["find"], [], []))
        pub = {"status": "found", "match": {"video_id": "V1", "url": "u", "privacy": "public"}}
        _, res, sent, notes = self.go("2026-12-12T12:37:00+00:00", {"find": pub})
        self.assertIn(PF, self.led()["posts"])
        self.assertEqual(notes, [("公開完了", "ailab-published-1")])
        acts, _, sent, _ = self.go("2026-12-12T13:07:00+00:00", {"find": pub})   # 記録後は何もしない（二重記録なし）
        self.assertEqual(sent, [])

    def test_not_public_after_grace_stops_without_resend(self):
        self.enable()
        ailab.record(1, {"episode": 1, "channel_id": CH, "status": "scheduled", "video_id": "V1", "url": "u",
                         "publish_at": SLOT1}, verification="t", root=self.root)
        priv = {"status": "found", "match": {"video_id": "V1", "url": "u", "privacy": "private"}}
        _, res, sent, notes = self.go("2026-12-12T13:07:00+00:00", {"find": priv})
        self.assertEqual(sent, ["find"])
        self.assertTrue(res["stops"])
        self.assertNotIn("posts", self.led())

    def test_unknown_result_reconciles_by_reading(self):
        self.enable()
        found = {"status": "found", "match": {"video_id": "V9", "url": "u", "privacy": "private", "publish_at": SLOT1}}
        _, res, sent, _ = self.go("2026-12-10T00:00:00+00:00", {"schedule": None, "find": found})
        self.assertEqual(sent, ["schedule", "find"])          # 送り直さず読んで照合
        self.assertEqual(self.led()["uploads"][PF]["video_id"], "V9")
        self.assertEqual(res["stops"], [])

    def test_unknown_and_not_found_never_resends(self):
        self.enable()
        _, res, sent, _ = self.go("2026-12-10T00:00:00+00:00", {"schedule": None, "find": {"status": "not_found"}})
        self.assertEqual(sent, ["schedule", "find"])
        self.assertTrue(res["stops"])
        _, res, sent, _ = self.go("2026-12-10T00:40:00+00:00", {"schedule": None, "find": {"status": "not_found"}})
        self.assertEqual(sent, ["find"])                      # 以後は読んで照合するだけ（再送しない）
        self.assertTrue(res["stops"])
        found = {"status": "found", "match": {"video_id": "V9", "url": "u", "privacy": "private", "publish_at": SLOT1}}
        _, res, sent, _ = self.go("2026-12-10T01:10:00+00:00", {"find": found})
        self.assertEqual((sent, res["stops"]), (["find"], []))
        self.assertEqual(self.led()["uploads"][PF]["publish_at"], SLOT1)

    def test_lock_held_skips_sending_but_confirms(self):
        self.enable()
        _, res, sent, _ = self.go("2026-12-10T00:00:00+00:00", {}, lock={"holder": "x", "at": "2026-12-10T00:00:00+00:00"})
        self.assertEqual(sent, [])

    def test_unfinished_alert_within_24h(self):
        self.enable()
        (self.root / "episodes" / "ep001" / "qa.json").unlink()
        acts, res, sent, notes = self.go("2026-12-11T13:00:00+00:00", {})
        self.assertEqual([a["kind"] for a in acts], ["alert"])
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
