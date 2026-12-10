import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from storyengine import aimodel_instagram as amig


class FakeClient:
    def __init__(self, username="moyur.looks", uid="111"):
        self.username, self.uid = username, uid
        self.posted = False

    def me(self):
        return {"id": self.uid, "username": self.username}

    def publishing_limit(self):
        return {"quota_usage": 0, "config": {"quota_total": 50}}

    def recent_media(self, limit=25):
        return [{"id": "9", "permalink": "https://www.instagram.com/reel/X/", "caption": "first\nsecond", "timestamp": "t"}]

    def create_reel(self, *a, **k):   # 呼ばれてはいけない
        self.posted = True


class TestAimodelInstagram(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.write(username=None)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, **ig):
        c = {"username_candidates": ["moyur.looks", "moyur.lookbook"], "verified_user_id": None}
        c.update(ig)
        (self.root / "config.json").write_text(json.dumps({"instagram": c}), encoding="utf-8")

    def run_(self, mode, client):
        out = []
        r = amig.remote_run(mode, client, request_id="r", root=self.root, log=out.append)
        self.assertTrue(out[0].startswith(f"{amig.RESULT_PREFIX} r "))
        return r

    def test_candidate_matches_before_username_is_fixed(self):
        r = self.run_("inspect", FakeClient("moyur.lookbook", "222"))
        self.assertEqual((r["status"], r["username"], r["user_id"], r["matched"]), ("inspected", "moyur.lookbook", "222", "candidate"))

    def test_other_account_is_refused(self):
        for name in ("moyrr_s", "moyrr_ailab"):
            r = self.run_("inspect", FakeClient(name))
            self.assertEqual(r["status"], "error")
            self.assertNotIn("user_id", r)

    def test_fixed_username_and_id_must_match(self):
        self.write(username="moyur.looks", verified_user_id="111")
        self.assertEqual(self.run_("inspect", FakeClient())["matched"], "username")
        self.assertEqual(self.run_("inspect", FakeClient("moyur.lookbook"))["status"], "error")
        self.assertEqual(self.run_("inspect", FakeClient(uid="999"))["status"], "error")

    def test_list_is_read_only(self):
        c = FakeClient()
        r = self.run_("list", c)
        self.assertEqual((r["status"], r["count"], r["media"][0]["first_line"]), ("listed", 1, "first"))
        self.assertFalse(c.posted)
        self.assertEqual(self.run_("publish", c)["status"], "error")   # 投稿の指定がない・名前が未確定なら送らない
        self.assertFalse(c.posted)

    def test_missing_secrets_does_not_fall_back_to_other_works(self):
        env = {"INSTAGRAM_ACCESS_TOKEN": "x", "INSTAGRAM_USER_ID": "1",
               "INSTAGRAM_AILAB_ACCESS_TOKEN": "y", "INSTAGRAM_AILAB_USER_ID": "2"}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(amig.AimodelInstagramError):
                amig.client_from_env()



VIDEO, COVER = b"video-bytes", b"cover-bytes"


def sha(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()


class PubClient(FakeClient):
    def __init__(self, media=None, *, login_mode="instagram", me_uid="111", user_id="111"):
        super().__init__()
        self.login_mode, self.user_id, self._me_uid = login_mode, user_id, me_uid
        self.media = list(media or [])
        self.reels = []

    def me(self):
        if self.login_mode == "instagram":
            return {"user_id": self._me_uid, "username": self.username, "id": "app-scoped"}
        return {"id": self._me_uid, "username": self.username}

    def recent_media(self, limit=25):
        return self.media

    def create_reel(self, url, caption, cover_url=None, **k):
        self.reels.append((url, caption, cover_url))
        return "C1"

    def container_status(self, cid):
        return {"status_code": "FINISHED"}

    def publish(self, cid):
        self.media.append({"id": "M1", "caption": self.reels[-1][1], "permalink": "https://www.instagram.com/reel/R1/"})
        return "M1"

    def _req(self, method, path, params=None):
        return {"id": path, "permalink": "https://www.instagram.com/reel/R1/", "timestamp": "t",
                "username": self.username, "media_product_type": "REELS"}


class FakeStore:
    def __init__(self, video=VIDEO):
        self.video, self.shared, self.unshared = video, [], []

    def download(self, uri, dest):
        Path(dest).write_bytes(self.video if uri == "gdrive://v" else COVER)
        return Path(dest)

    def share_public(self, uri):
        self.shared.append(uri)
        return "perm-" + uri, "https://example/" + uri

    def unshare(self, uri, perm):
        self.unshared.append(uri)


class TestAimodelPublish(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "posts").mkdir()
        (self.root / "config.json").write_text(json.dumps({"instagram": {
            "username_candidates": ["moyur.looks", "moyur.lookbook"], "username": "moyur.looks",
            "verified_username": "moyur.looks", "verified_user_id": "111", "login_mode": "instagram"}}), encoding="utf-8")
        cap = "LOOK 01｜テスト\n本文\n#AIモデル"
        (self.root / "posts" / "look01.json").write_text(json.dumps({
            "post": "look01", "caption": cap, "caption_first_line": "LOOK 01｜テスト",
            "video": {"sha256": sha(VIDEO), "drive_uri": "gdrive://v"},
            "cover": {"sha256": sha(COVER), "drive_uri": "gdrive://c"}}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self, mode, client, store=None):
        return amig.remote_run(mode, client, store, request_id="r", post="look01", root=self.root,
                               log=lambda s: None, sleep=lambda s: None)

    def test_publish_once_then_found_not_resent(self):
        c, st = PubClient(), FakeStore()
        r = self.run_("publish", c, st)
        self.assertEqual((r["status"], r["url"]), ("published", "https://www.instagram.com/reel/R1/"))
        self.assertEqual(c.reels[0][2], "https://example/gdrive://c")        # 表紙を指定
        self.assertEqual(sorted(st.unshared), ["gdrive://c", "gdrive://v"])  # 公開リンクは必ず外す
        r2 = self.run_("publish", c, st)                                      # 一覧に同じ投稿 → 送らない
        self.assertEqual(r2["status"], "found")
        self.assertEqual(len(c.reels), 1)

    def test_sha_mismatch_sends_nothing(self):
        c = PubClient()
        r = self.run_("publish", c, FakeStore(video=b"other"))
        self.assertEqual(r["status"], "error")
        self.assertEqual(c.reels, [])

    def test_instagram_login_id_must_match_secret(self):
        r = self.run_("inspect", PubClient(me_uid="999"))
        self.assertEqual(r["status"], "error")
        r = self.run_("inspect", PubClient())
        self.assertEqual((r["status"], r["user_id"]), ("inspected", "111"))

    def test_not_verified_does_not_publish(self):
        cfgp = self.root / "config.json"
        c = json.loads(cfgp.read_text())
        c["instagram"]["verified_user_id"] = None
        cfgp.write_text(json.dumps(c))
        cl = PubClient()
        self.assertEqual(self.run_("publish", cl, FakeStore())["status"], "error")
        self.assertEqual(cl.reels, [])

    def gh_with(self, results):
        """dispatch を置き換える: 依頼ごとに results から結果を返す。"""
        calls = []

        def fake(mode, post="", **kw):
            calls.append(mode)
            return results.pop(0), f"rid{len(calls)}"
        return calls, fake

    def test_unknown_result_is_not_resent_and_reconciles(self):
        calls, fake = self.gh_with([None, {"status": "not_found", "post": "look01", "username": "moyur.looks"}])
        with mock.patch.object(amig, "dispatch", side_effect=fake):
            with self.assertRaises(amig.AimodelInstagramError):
                amig.post_once("look01", root=self.root)
        self.assertEqual(calls, ["publish", "find"])
        self.assertEqual(amig.state("look01", self.root), "unknown")
        with self.assertRaises(amig.AimodelInstagramError):
            amig.plan("look01", self.root)                       # 以後は送らない
        found = {"status": "found", "post": "look01", "username": "moyur.looks", "user_id": "111",
                 "match": {"media_id": "M9", "url": "https://www.instagram.com/reel/R9/", "timestamp": "t"}}
        calls, fake = self.gh_with([found])
        with mock.patch.object(amig, "dispatch", side_effect=fake):
            e = amig.reconcile("look01", root=self.root)
        self.assertEqual(e["instagram"]["url"], "https://www.instagram.com/reel/R9/")
        self.assertEqual(amig.state("look01", self.root), "posted")

    def test_published_is_recorded_once(self):
        pub = {"status": "published", "post": "look01", "username": "moyur.looks", "user_id": "111",
               "media_id": "M1", "url": "https://www.instagram.com/reel/R1/", "timestamp": "t", "video_sha256": sha(VIDEO)}
        calls, fake = self.gh_with([pub])
        with mock.patch.object(amig, "dispatch", side_effect=fake):
            out = amig.post_once("look01", root=self.root)
        self.assertEqual(out["entry"]["instagram"]["url"], "https://www.instagram.com/reel/R1/")
        with self.assertRaises(amig.AimodelInstagramError):
            amig.post_once("look01", root=self.root)             # 記録済み
        with self.assertRaises(amig.AimodelInstagramError):
            amig.record("look01", pub, verification="x", root=self.root)

    def test_error_stops_without_retry(self):
        calls, fake = self.gh_with([{"status": "error", "error": "x"}])
        with mock.patch.object(amig, "dispatch", side_effect=fake):
            with self.assertRaises(amig.AimodelInstagramError):
                amig.post_once("look01", root=self.root)
        self.assertEqual(calls, ["publish"])
        self.assertEqual(amig.state("look01", self.root), "error")

    def test_interrupted_after_dispatch_counts_as_unknown(self):
        amig.mark("look01", "instagram_dispatch", request_id="-", root=self.root)
        self.assertEqual(amig.state("look01", self.root), "unknown")


if __name__ == "__main__":
    unittest.main()
