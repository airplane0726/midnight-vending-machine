"""UNSCRIPTED AI の Instagram（@moyrr_ailab）投稿（偽の Instagram・偽の Drive・偽の Actions。本番の投稿・通信はしない）。"""
from __future__ import annotations

import json
import unittest
from unittest import mock

from storyengine import ailab, ailab_instagram as ig, tick
from tests import test_ailab as ta
from tests.test_ailab import CH, PF, _sha, SRC

IGPF = "instagram_ailab"
TITLE1 = "I gave an AI $1.50 — can it squeeze lightning out of a cloud? #1"


class FakeIG:
    def __init__(self, username="moyrr_ailab", media=None, fail_at=None):
        self.username, self.media, self.fail_at, self.created, self.published = username, list(media or []), fail_at, [], []
        self.login_mode = "unified"

    def me(self): return {"id": "1784", "username": self.username}
    def publishing_limit(self): return {"quota_usage": 0, "config": {"quota_total": 100}}
    def recent_media(self, limit=25): return self.media[:limit]

    def create_reel(self, url, caption, **kw):
        if self.fail_at == "create":
            raise ig.InstagramError("HTTP 400")
        self.created.append((url, caption))
        return "C1"

    def container_status(self, cid): return {"status_code": "FINISHED"}

    def publish(self, cid):
        if self.fail_at == "publish":
            raise TimeoutError("timed out")
        self.published.append(cid)
        self.media.insert(0, {"id": "M1", "caption": self.created[-1][1], "permalink": "https://www.instagram.com/reel/X1/",
                              "timestamp": "2026-12-09T05:00:00+0000"})
        return "M1"

    def _req(self, method, path, params=None):
        return {"id": path, "permalink": "https://www.instagram.com/reel/X1/", "timestamp": "2026-12-09T05:00:00+0000",
                "username": self.username, "media_product_type": "REELS"}


class FakeStore:
    def __init__(self): self.shared, self.unshared, self.uploaded = [], [], []
    def upload(self, path, key): self.uploaded.append(key); return "gdrive://F1"
    def share_public(self, uri): self.shared.append(uri); return "P1", "https://example.invalid/v"
    def unshare(self, uri, perm): self.unshared.append((uri, perm))


class Base(unittest.TestCase):
    setUp_ = ta.TestAilab.setUp
    tearDown = ta.TestAilab.tearDown
    set_ledger = ta.TestAilab.set_ledger

    @classmethod
    def setUpClass(cls):
        cls.prod = _sha(SRC / "ledger.json")

    @classmethod
    def tearDownClass(cls):
        assert _sha(SRC / "ledger.json") == cls.prod, "本番の ledger.json が変わった"

    def setUp(self):
        self.setUp_()
        cfg = json.loads((SRC / "config.json").read_text(encoding="utf-8"))
        mine = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        mine["instagram"] = dict(cfg["instagram"], verified_username=None)
        (self.root / "config.json").write_text(json.dumps(mine, ensure_ascii=False), encoding="utf-8")
        self.set_ledger(ta.ledger_published())   # 第1回は YouTube 公開済み

    def verify(self):
        cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        cfg["instagram"]["verified_username"] = "moyrr_ailab"
        cfg["scheduler"] = {"enabled": True}
        (self.root / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

    def led(self):
        return json.loads((self.root / "ledger.json").read_text(encoding="utf-8"))["episodes"]["1"]

    def run_remote(self, client, mode, store=None):
        lines = []
        r = ig.remote_run(1, mode, client, store, request_id="ab" * 16, root=self.root, log=lines.append,
                          sleep=lambda s: None)
        self.assertEqual(ig.parse_result("\n".join(lines), "ab" * 16), json.loads(json.dumps(r)))
        return r


class TestRemote(Base):
    def test_caption_strips_only_shorts_and_keeps_approved_text(self):
        cap = ig.caption(1, self.root)
        self.assertTrue(cap.startswith(TITLE1 + "\n\n"))
        self.assertNotIn("#shorts", cap.lower())
        pkg = ailab.package(1, self.root)
        self.assertEqual(cap, pkg["title"].replace(" #shorts", "") + "\n\n" + pkg["description"].strip())

    def test_wrong_account_sends_nothing(self):
        c, s = FakeIG(username="moyrr_s"), FakeStore()
        r = self.run_remote(c, "publish", s)
        self.assertEqual(r["status"], "error")
        self.assertEqual((c.created, s.uploaded, s.shared), ([], [], []))

    def test_publish_once_with_verified_video_and_unshares(self):
        c, s = FakeIG(), FakeStore()
        r = self.run_remote(c, "publish", s)
        self.assertEqual((r["status"], r["media_id"], r["username"]), ("published", "M1", "moyrr_ailab"))
        self.assertEqual(r["video_sha256"], ailab.package(1, self.root)["video"]["sha256"])
        self.assertEqual(c.created[0][1], ig.caption(1, self.root))
        self.assertEqual(s.unshared, [("gdrive://F1", "P1")])

    def test_existing_reel_is_not_sent_again(self):
        c, s = FakeIG(media=[{"id": "M9", "caption": TITLE1 + "\n\n(手動で投稿)", "permalink": "https://www.instagram.com/reel/Z9/"}]), FakeStore()
        r = self.run_remote(c, "publish", s)
        self.assertEqual((r["status"], r["match"]["media_id"], c.created), ("found", "M9", []))

    def test_cut_off_after_publish_request_is_unknown_not_error(self):
        c, s = FakeIG(fail_at="publish"), FakeStore()
        r = self.run_remote(c, "publish", s)
        self.assertEqual(r["status"], "sent_unknown")
        self.assertEqual(s.unshared, [("gdrive://F1", "P1")])

    def test_requires_youtube_public_and_unrecorded(self):
        self.set_ledger(ta.ledger_unpublished())
        with self.assertRaises(ig.AilabInstagramError):
            ig.plan(1, self.root)

    def test_tampered_video_is_refused(self):
        (self.root / "episodes/ep001/video_v2.mp4").write_bytes(b"x")
        r = self.run_remote(FakeIG(), "check")
        self.assertEqual(r["status"], "error")

    def test_client_from_env_never_uses_midnight_secrets(self):
        env = {"INSTAGRAM_ACCESS_TOKEN": "mvm", "INSTAGRAM_USER_ID": "1"}
        with mock.patch.dict("os.environ", env, clear=True):
            with self.assertRaises(ig.AilabInstagramError):
                ig.client_from_env()


class TestPostAndTick(Base):
    def fake(self, results, sent):
        def d(n, mode, **kw):
            sent.append(mode)
            r = results.get(mode)
            r = r() if callable(r) else r
            return (None if r is None else dict(r, episode=n, username="moyrr_ailab")), "cd" * 16
        return d

    PUB = {"status": "published", "media_id": "M1", "url": "https://www.instagram.com/reel/X1/",
           "timestamp": "2026-12-09T05:00:00+0000", "video_sha256": "d3"}

    def test_post_records_once(self):
        sent = []
        with mock.patch.object(ig, "dispatch", side_effect=self.fake({"publish": self.PUB}, sent)):
            ig.post_episode(1, root=self.root)
            self.assertEqual(self.led()["posts"][IGPF]["url"], "https://www.instagram.com/reel/X1/")
            self.assertEqual(self.led()["posts"][IGPF]["published_at"], "2026-12-09T05:00:00+0000")
            with self.assertRaises(ig.AilabInstagramError):
                ig.post_episode(1, root=self.root)
        self.assertEqual(sent, ["publish"])

    def test_unknown_then_find_never_resends(self):
        sent = []
        with mock.patch.object(ig, "dispatch", side_effect=self.fake({"publish": None, "find": {"status": "not_found"}}, sent)):
            with self.assertRaises(ig.AilabInstagramError):
                ig.post_episode(1, root=self.root)
            self.assertTrue(ig.unknown(1, self.root))
            with self.assertRaises(ig.AilabInstagramError):
                ig.post_episode(1, root=self.root)
        self.assertEqual(sent, ["publish", "find"])

    def go(self, results, lock=None):
        sent, notes = [], []
        with mock.patch.object(ig, "dispatch", side_effect=self.fake(results, sent)), \
                mock.patch.object(ailab, "dispatch", side_effect=AssertionError("YouTube には送らない")), \
                mock.patch.object(tick, "notify", side_effect=lambda k, t, key, gh=None: notes.append((k, key))), \
                mock.patch.object(tick, "persist", return_value=True), \
                mock.patch("storyengine.exceptions.is_paused", return_value=False):
            import datetime as dt
            now = dt.datetime(2026, 12, 9, 6, 0, tzinfo=dt.timezone.utc)
            acts = tick.plan_ailab(now, lock or {}, root=self.root)
            res = tick.execute_ailab(acts, now=now, lock=lock or {}, root=self.root, wait=lambda s: None)
        return acts, res, sent, notes

    def test_tick_disabled_until_account_verified(self):
        cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        cfg["scheduler"] = {"enabled": True}
        (self.root / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        acts, _, sent, _ = self.go({"publish": self.PUB})
        self.assertEqual([a["kind"] for a in acts if a["kind"].startswith("ailab_ig")], [])
        self.assertEqual(sent, [])

    def test_tick_posts_after_youtube_and_failure_does_not_stop(self):
        self.verify()
        acts, res, sent, notes = self.go({"publish": {"status": "error", "error": "HTTP 400"}})
        self.assertEqual(sent, ["publish"])
        self.assertEqual(res["stops"], [])                       # Instagram の失敗は tick の停止にしない
        self.assertEqual(notes[0][0], "停止")
        acts, res, sent, _ = self.go({"publish": self.PUB})      # エラーの回は自動で作り直さない
        self.assertEqual(sent, [])
        self.assertNotIn(IGPF, self.led().get("posts", {}))

    def test_tick_success_records_and_notifies(self):
        self.verify()
        _, res, sent, notes = self.go({"publish": self.PUB})
        self.assertEqual((sent, res["stops"]), (["publish"], []))
        self.assertIn(IGPF, self.led()["posts"])
        self.assertIn(("公開完了", "ailab-ig-published-1"), notes)
        _, _, sent, _ = self.go({"publish": self.PUB})
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
