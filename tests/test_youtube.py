from __future__ import annotations

import io
import json
import re
import urllib.error
import shutil
import unittest
import urllib.parse
from pathlib import Path

from storyengine import publish, youtube
from tests import test_instagram as ti

ROOT = Path(__file__).resolve().parents[1]


class Resp(io.BytesIO):
    def __init__(self, body=b"", headers=None):
        super().__init__(body)
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeGoogle:
    def __init__(self, channel=True, video_channel="UC1", forbid_update=False, missing_video=False,
                 new_playlist_unreadable=True):
        self.requests, self.channel = [], channel
        self.video_channel, self.forbid_update, self.missing_video = video_channel, forbid_update, missing_video
        self.updates, self.playlists, self.pl_items = [], [], []
        self.new_playlist_unreadable, self.just_created = new_playlist_unreadable, False
        self.vstatus = {"privacyStatus": "private", "embeddable": True, "license": "youtube",
                        "publicStatsViewable": True, "selfDeclaredMadeForKids": False, "uploadStatus": "processed"}

    def __call__(self, req, timeout=None):
        self.requests.append((req.get_method(), req.full_url, req.data, dict(req.header_items())))
        u = req.full_url
        if u.startswith(youtube.TOKEN_URL):
            return Resp(json.dumps({"access_token": "AT-SECRET", "expires_in": 3600}).encode())
        if "/channels?" in u:
            items = [{"id": "UC1", "snippet": {"title": "moyrr_s", "customUrl": "@moyrr_s"}}] if self.channel else []
            return Resp(json.dumps({"items": items}).encode())
        if u.startswith(youtube.UPLOAD) and req.get_method() == "POST":
            return Resp(b"", {"Location": youtube.UPLOAD + "?upload_id=XYZ"})
        if "/videoCategories?" in u:
            return Resp(json.dumps({"items": [{"id": "1", "snippet": {"title": "映画とアニメ"}}]}).encode())
        if "/playlistItems?" in u and req.get_method() == "GET" and self.new_playlist_unreadable and self.just_created:
            self.just_created = False
            raise urllib.error.HTTPError(u, 404, "Not Found", {}, io.BytesIO(
                json.dumps({"error": {"message": "playlist cannot be found"}}).encode()))
        if "/playlistItems?" in u and req.get_method() == "GET":
            return Resp(json.dumps({"items": [{"contentDetails": {"videoId": v}} for v in self.pl_items]}).encode())
        if "/playlistItems?" in u and req.get_method() == "POST":
            self.just_created = False   # 追加の後は読めるようになる
            self.pl_items.append(json.loads(req.data)["snippet"]["resourceId"]["videoId"])
            return Resp(json.dumps({"id": "pli1"}).encode())
        if "/playlists?" in u and req.get_method() == "GET":
            return Resp(json.dumps({"items": self.playlists}).encode())
        if "/playlists?" in u and req.get_method() == "POST":
            body = json.loads(req.data)
            self.just_created = True
            self.playlists.append({"id": "PL1", "snippet": body["snippet"], "status": body["status"],
                                   "contentDetails": {"itemCount": 0}})
            return Resp(json.dumps({"id": "PL1"}).encode())
        if "/channels?" in u and "brandingSettings" in u:
            return Resp(json.dumps({"items": [{"id": "UC1", "snippet": {"title": "moyu", "customUrl": "@moyrr_s",
                                                                       "description": ""},
                                               "brandingSettings": {"channel": {}, "image": {}},
                                               "status": {"madeForKids": False}}]}).encode())
        if "/videos?" in u and req.get_method() == "GET" and not u.startswith(youtube.UPLOAD):
            items = [] if self.missing_video else [{"id": "vid123", "snippet": {"channelId": self.video_channel, "categoryId": "1"},
                                                    "status": dict(self.vstatus)}]
            return Resp(json.dumps({"items": items}).encode())
        if "/videos?" in u and req.get_method() == "PUT" and not u.startswith(youtube.UPLOAD):
            if self.forbid_update:
                raise urllib.error.HTTPError(u, 403, "Forbidden", {}, io.BytesIO(
                    json.dumps({"error": {"message": "Request had insufficient authentication scopes."}}).encode()))
            body = json.loads(req.data)
            self.updates.append(body)
            self.vstatus = dict(body["status"], uploadStatus="processed")
            return Resp(json.dumps(body).encode())
        if req.get_method() == "PUT":
            return Resp(json.dumps({"id": "vid123", "status": {"privacyStatus": "private"}}).encode())
        return Resp(b"{}")

    def methods(self):
        return [m for m, *_ in self.requests]


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg が必要")
class TestYouTube(unittest.TestCase):
    tearDown = ti.TestInstagram.tearDown

    def setUp(self):
        ti.TestInstagram.setUp(self)
        self._sleep, youtube._sleep = youtube._sleep, (lambda s: None)   # 読み直しの待ち時間はテストでは省く
        self.addCleanup(setattr, youtube, "_sleep", self._sleep)
        # 実際の設定には旧チャンネルの ID が登録されている。テストの偽チャンネル（UC1）に合わせる
        p = self.series.root / "publish" / "config.json"
        if p.exists():
            cfg = json.loads(p.read_text(encoding="utf-8"))
            leg = ((cfg.get("youtube") or {}).get("channels") or {}).get("legacy")
            if leg:
                leg["expected_channel_id"] = "UC1"
                p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

    def test_legacy_channel_id_mismatch_refuses(self):
        self.approve()
        p = self.series.root / "publish" / "config.json"
        cfg = json.loads(p.read_text(encoding="utf-8"))
        cfg.setdefault("youtube", {}).setdefault("channels", {})["legacy"] = {"expected_channel_id": "UC_REAL"}
        p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        c, g = self.client()
        with self.assertRaises(youtube.YouTubeError):
            self.go("upload", c)
        self.assertNotIn("PUT", g.methods())
    approve = ti.TestInstagram.approve

    def client(self, **kw):
        g = FakeGoogle(**kw)
        return youtube.YouTubeClient("cid", "csecret", "RT-SECRET", opener=g), g

    def go(self, mode, client, sha=None, logs=None):
        return youtube.run(self.series, 1, mode=mode, expected_sha=sha or self.sha[:16], client=client,
                           store=self.store, request_id="cd" * 16,
                           log=(logs.append if logs is not None else lambda s: None))

    def test_refuses_unapproved_or_wrong_sha_without_contacting(self):
        c, g = self.client()
        with self.assertRaises(publish.PublishError):
            self.go("upload", c)
        self.approve()
        with self.assertRaises(youtube.YouTubeError):
            self.go("upload", c, sha="0" * 16)
        self.assertEqual(g.requests, [])

    def test_check_sends_no_video(self):
        self.approve()
        c, g = self.client()
        logs = []
        res = self.go("check", c, logs=logs)
        self.assertEqual((res["status"], res["channel"]), ("checked", "@moyrr_s"))
        self.assertNotIn("PUT", g.methods())
        joined = "\n".join(logs)
        for secret in ("AT-SECRET", "RT-SECRET", "csecret"):
            self.assertNotIn(secret, joined)

    def test_upload_is_always_private_with_package_metadata(self):
        self.approve()
        c, g = self.client()
        res = self.go("upload", c)
        self.assertEqual((res["status"], res["video_id"]), ("uploaded_private", "vid123"))
        meta = json.loads(next(d for m, u, d, h in g.requests if m == "POST" and u.startswith(youtube.UPLOAD)))
        self.assertEqual(meta["status"]["privacyStatus"], "private")
        self.assertFalse(meta["status"]["selfDeclaredMadeForKids"])
        self.assertTrue(meta["snippet"]["title"].startswith("The Rain Cube"))
        self.assertIn("Made from AI-generated images", meta["snippet"]["description"])
        put = next(r for r in g.requests if r[0] == "PUT")
        self.assertEqual(len(put[2]), self.series.resolve(self.post_rel).stat().st_size)
        self.assertEqual(g.methods().count("PUT"), 1)  # 作り直さない

    def test_record_upload_and_refuse_second_upload(self):
        self.approve()
        c, g = self.client()
        logs = []
        self.go("upload", c, logs=logs)
        log = self.tmp / "job.log"
        log.write_text("\n".join("2026-01-01T00:00:00Z " + x for x in logs), encoding="utf-8")
        e = youtube.record_from_log(self.series, 1, log, "cd" * 16)
        self.assertEqual(e["uploads"]["youtube"]["video_id"], "vid123")
        self.assertEqual(e["status"], "approved")  # 非公開は「公開済み」にしない
        with self.assertRaises(publish.PublishError):
            youtube.record_from_log(self.series, 1, log, "cd" * 16)
        c2, g2 = self.client()
        with self.assertRaises(publish.PublishError):  # 二度目のアップロードは送らない
            self.go("upload", c2)
        self.assertEqual(g2.requests, [])
        self.go("check", c2)  # 確認はできる

    def uploaded(self):
        self.approve()
        c, g = self.client()
        logs = []
        self.go("upload", c, logs=logs)
        log = self.tmp / "up.log"
        log.write_text("\n".join("t " + x for x in logs), encoding="utf-8")
        youtube.record_from_log(self.series, 1, log, "cd" * 16)

    def test_publish_changes_only_privacy_and_records(self):
        self.uploaded()
        c, g = self.client()
        logs = []
        res = self.go("publish", c, logs=logs)
        self.assertEqual((res["status"], res["privacy_before"], res["privacy_after"]), ("published", "private", "public"))
        self.assertNotIn(youtube.UPLOAD, " ".join(u for _, u, _, _ in g.requests))  # 再アップロードしない
        self.assertEqual(len(g.updates), 1)
        st = g.updates[0]["status"]
        self.assertEqual((st["privacyStatus"], st["selfDeclaredMadeForKids"], st["embeddable"]), ("public", False, True))
        self.assertNotIn("publishAt", st)
        log = self.tmp / "pub.log"
        log.write_text("\n".join("t " + x for x in logs), encoding="utf-8")
        e = youtube.record_from_log(self.series, 1, log, "cd" * 16)
        self.assertEqual(e["posts"]["youtube"]["url"], "https://youtube.com/shorts/vid123")
        c2, g2 = self.client()
        with self.assertRaises(youtube.YouTubeError):  # 公開済みとして記録した後は、もう変更しない
            self.go("publish", c2)
        self.assertEqual(g2.requests, [])

    def test_publish_requires_recorded_upload_and_own_channel(self):
        self.approve()
        c, g = self.client()
        with self.assertRaises(youtube.YouTubeError):  # アップロードの記録がない
            self.go("publish", c)
        self.assertEqual(g.requests, [])
        self.uploaded()
        for kw in ({"video_channel": "UC_other"}, {"missing_video": True}):
            c, g = self.client(**kw)
            with self.assertRaises(youtube.YouTubeError):
                self.go("publish", c)
            self.assertEqual(g.updates, [])

    def test_publish_without_scope_explains_and_does_not_reupload(self):
        self.uploaded()
        c, g = self.client(forbid_update=True)
        with self.assertRaises(youtube.YouTubeError) as cm:
            self.go("publish", c)
        self.assertIn("youtube.force-ssl", str(cm.exception))
        self.assertNotIn(youtube.UPLOAD, " ".join(u for _, u, _, _ in g.requests))

    def test_inspect_reads_only_and_reports_missing_channel_items(self):
        self.uploaded()
        c, g = self.client()
        res = self.go("inspect", c)
        writes = [m for m, u, *_ in g.requests if m != "GET" and not u.startswith(youtube.TOKEN_URL)]
        self.assertEqual(writes, [])  # 読み取りだけ
        v, ch = res["video"], res["channel"]
        self.assertEqual((v["category_id"], v["category_title"], v["privacy"]), ("1", "映画とアニメ", "private"))
        self.assertFalse(ch["description_set"])
        self.assertFalse(ch["banner_set"])
        self.assertFalse(ch["series_playlist_exists"])

    def test_playlist_requires_publish_and_is_idempotent(self):
        self.uploaded()
        c, g = self.client()
        with self.assertRaises(youtube.YouTubeError):  # 公開記録の前は入れない
            self.go("playlist", c)
        self.assertEqual(g.requests, [])
        logs = []
        self.go("publish", c, logs=logs)
        log = self.tmp / "pub.log"
        log.write_text("\n".join("t " + x for x in logs), encoding="utf-8")
        youtube.record_from_log(self.series, 1, log, "cd" * 16)
        r1 = self.go("playlist", c)
        self.assertEqual((r1["playlist_created"], r1["added"]), (True, True))
        r2 = self.go("playlist", c)
        self.assertEqual((r2["playlist_created"], r2["added"]), (False, False))  # 二重に作らない・入れない
        self.assertEqual(len(g.playlists), 1)
        self.assertEqual(g.pl_items, ["vid123"])
        self.assertEqual(g.playlists[0]["status"]["privacyStatus"], "public")

    def test_missing_channel_stops_before_upload(self):
        self.approve()
        c, g = self.client(channel=False)
        with self.assertRaises(youtube.YouTubeError):
            self.go("upload", c)
        self.assertNotIn("PUT", g.methods())


class TestYouTubeStatic(unittest.TestCase):
    def test_workflow_and_scopes(self):
        y = (ROOT / ".github" / "workflows" / "youtube-publish.yml").read_text(encoding="utf-8")
        self.assertNotRegex(y, r"(?m)^\s*-?\s*uses:")
        self.assertNotRegex(y, r"contents:\s*write")
        self.assertIn("options: [check, upload, publish, inspect, playlist, auto, find, whoami, hide-legacy, stats, schedule, status]", y)
        self.assertIn("options: [legacy, midnight, ailab]", y)
        self.assertIn("YOUTUBE_MIDNIGHT_REFRESH_TOKEN: ${{ secrets.YOUTUBE_MIDNIGHT_REFRESH_TOKEN }}", y)
        self.assertIn('--channel "$CHANNEL"', y)
        for block in re.findall(r"run: \|\n((?:\s{10}.*\n?)+)", y):
            self.assertNotIn("${{", block)
        self.assertIn("secrets.YOUTUBE_REFRESH_TOKEN", y)
        self.assertEqual(youtube.REDIRECT_URI, "https://developers.google.com/oauthplayground")
        self.assertNotIn("https://www.googleapis.com/auth/youtube\"", json.dumps(youtube.SCOPES))  # 全権限は求めない


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg が必要")
class TestYouTubeChannels(unittest.TestCase):
    """新旧チャンネルの取り違え防止と、台帳の投稿先名の分離。"""
    setUp = TestYouTube.setUp
    tearDown = ti.TestInstagram.tearDown
    approve = ti.TestInstagram.approve
    client = TestYouTube.client

    def set_channel(self, expected):
        p = publish.publish_config_path(self.series) if hasattr(publish, "publish_config_path") else self.series.root / "publish" / "config.json"
        cfg = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        cfg.setdefault("youtube", {})["channels"] = {"midnight": {
            "ledger_platform": "youtube_midnight", "token_env": "YOUTUBE_MIDNIGHT_REFRESH_TOKEN",
            "expected_channel_id": expected, "playlist": {}}}
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

    def go(self, mode, client, channel, logs=None):
        return youtube.run(self.series, 1, mode=mode, expected_sha=self.sha[:16], client=client, store=self.store,
                           request_id="ef" * 16, log=(logs.append if logs is not None else lambda s: None), channel=channel)

    def test_unregistered_new_channel_only_allows_whoami(self):
        self.approve()
        self.set_channel(None)
        c, g = self.client()
        with self.assertRaises(youtube.YouTubeError):
            self.go("upload", c, "midnight")
        self.assertEqual(g.requests, [])
        res = self.go("whoami", c, "midnight")
        self.assertEqual((res["channel_id"], res["channel_key"]), ("UC1", "midnight"))
        self.assertNotIn("PUT", g.methods())

    def test_wrong_channel_is_refused_before_upload(self):
        self.approve()
        self.set_channel("UC_OTHER")
        c, g = self.client()
        with self.assertRaises(youtube.YouTubeError):
            self.go("upload", c, "midnight")
        self.assertNotIn("PUT", g.methods())
        self.assertFalse(any(u.startswith(youtube.UPLOAD) for _, u, _, _ in g.requests))

    def test_new_channel_records_separately_from_legacy(self):
        self.approve()
        self.set_channel("UC1")
        c, g = self.client()
        logs = []
        self.go("upload", c, "midnight", logs)
        log = self.tmp / "m.log"
        log.write_text("\n".join("t " + x for x in logs), encoding="utf-8")
        with self.assertRaises(youtube.YouTubeError):   # 旧チャンネルとしては記録しない
            youtube.record_from_log(self.series, 1, log, "ef" * 16)
        e = youtube.record_from_log(self.series, 1, log, "ef" * 16, "midnight")
        self.assertIn("youtube_midnight", e["uploads"])
        self.assertNotIn("youtube", e["uploads"])

    def test_description_replace_only_for_that_channel(self):
        self.approve()
        self.set_channel("UC1")
        p = self.series.root / "publish" / "config.json"
        cfg = json.loads(p.read_text(encoding="utf-8"))
        legacy_desc = youtube.metadata_for(self.series, 1)["snippet"]["description"]
        old = "https://example.invalid/OLD_LINK"
        (youtube.publish.package_dir(self.series, 1) / "youtube.md").write_text(
            "# タイトル\nT\n\n# 説明\n本文 " + old + "\n\n# タグ\na\n", encoding="utf-8")
        cfg["youtube"]["channels"]["midnight"]["description_replace"] = [[old, "https://example.invalid/NEW"]]
        p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        self.assertIn("NEW", youtube.metadata_for(self.series, 1, "midnight")["snippet"]["description"])
        self.assertIn("OLD_LINK", youtube.metadata_for(self.series, 1)["snippet"]["description"])   # 旧チャンネルは元のまま
        cfg["youtube"]["channels"]["midnight"]["description_replace"] = [["only-one"]]
        p.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(youtube.YouTubeError):
            youtube.metadata_for(self.series, 1, "midnight")
        self.assertTrue(legacy_desc)

    def test_missing_token_is_not_replaced_by_legacy(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"YOUTUBE_REFRESH_TOKEN": "x"}, clear=False):
            os.environ.pop("YOUTUBE_MIDNIGHT_REFRESH_TOKEN", None)
            with self.assertRaises(youtube.YouTubeError):
                youtube.from_env(token_env="YOUTUBE_MIDNIGHT_REFRESH_TOKEN")


class TestStatsStates(unittest.TestCase):
    """取得不能・反映待ち・集計なし・データ不足を区別し、0 として扱わない。"""
    def run_stats(self, analytics, days):
        import datetime as dt
        from unittest import mock as m
        at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).isoformat()

        class C:
            def statistics(s, vid): return {"statistics": {"viewCount": "7"}, "contentDetails": {"duration": "PT21S"}}
            def analytics(s, *a):
                if isinstance(analytics, Exception):
                    raise analytics
                return analytics
        led = {"episodes": {"1": {"posts": {"youtube": {"post_id": "V", "at": at}}}}}
        with m.patch.object(youtube.publish, "load_ledger", return_value=led), \
                m.patch.object(youtube, "channel_cfg", return_value={"ledger_platform": "youtube"}):
            return youtube.stats(None, 1, client=C(), log=lambda x: None)

    def test_states(self):
        r1, r10 = self.run_stats({"rows": []}, 1), self.run_stats({"rows": []}, 10)
        self.assertEqual((r1["analytics_state"], r10["analytics_state"]), ("no_rows", "no_rows"))   # 経過日数で原因を決めない
        self.assertIn("原因未確定", r1["unavailable"]["analytics"])
        self.assertEqual(r1["metrics"]["viewCount"], 7)            # 取れた実測値は残す
        r = self.run_stats(youtube.YouTubeError("HTTP 403"), 10)
        self.assertEqual((r["analytics_state"], r["judgement"]), ("unavailable", "hold"))
        self.assertNotIn("views", r["metrics"])                     # 0 で埋めない
        ok = self.run_stats({"columnHeaders": [{"name": "views"}], "rows": [[5]]}, 10)
        self.assertEqual((ok["analytics_state"], ok["metrics"]["views"], ok["judgement"]), ("ok", 5, "hold"))  # 少ない再生は保留


class TestSettleAfterWrite(unittest.TestCase):
    """書き込み直後の読み直しの遅れ（2026-12-06 第1話の旧動画・再生リスト 409）。送り直さず、間を空けて読み直す。"""
    def setUp(self):
        self._sleep, youtube._sleep = youtube._sleep, (lambda s: None)
        self.addCleanup(setattr, youtube, "_sleep", self._sleep)

    class PL:
        def __init__(self, items=(), fail_add=None, appear_after=0):
            self.items, self.fail_add, self.appear_after = list(items), fail_add, appear_after
            self.adds, self.reads, self.created = 0, 0, []

        def my_playlists(self):
            return [{"id": "PL", "snippet": {"title": "T"}}]

        def create_playlist(self, *a):
            self.created.append(a)
            return "PL"

        def playlist_video_ids(self, pid):
            self.reads += 1
            if self.adds and self.reads > self.appear_after and "V" not in self.items and self.fail_add == "lost-ok":
                self.items.append("V")
            return list(self.items)

        def add_to_playlist(self, pid, vid):
            self.adds += 1
            if self.fail_add:
                raise youtube.YouTubeError("YouTube API エラー HTTP 409 The operation was aborted.")
            self.items.append(vid)

    def test_already_in_playlist_sends_nothing(self):
        c = self.PL(items=["V"])
        self.assertEqual(youtube._add_to_series_playlist(c, {"title": "T"}, "V"), ("PL", False, False))
        self.assertEqual(c.adds, 0)

    def test_409_but_actually_added_is_success_without_resend(self):
        c = self.PL(fail_add="lost-ok", appear_after=3)
        self.assertEqual(youtube._add_to_series_playlist(c, {"title": "T"}, "V"), ("PL", False, True))
        self.assertEqual(c.adds, 1)

    def test_409_and_not_found_stops_without_second_add(self):
        c = self.PL(fail_add="always")
        with self.assertRaises(youtube.YouTubeError):
            youtube._add_to_series_playlist(c, {"title": "T"}, "V")
        self.assertEqual(c.adds, 1)

    def test_hide_legacy_waits_for_private_without_resending(self):
        root = Path(__file__).resolve().parents[1] / "series" / "midnight-vending-machine"
        tmp = Path(__import__("tempfile").mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copytree(root, tmp / "s", ignore=shutil.ignore_patterns("media", "drafts", "references"))
        from storyengine.series import load_series
        series = load_series(tmp / "s")
        led = publish.load_ledger(series)
        led["episodes"]["1"]["posts"].update({"youtube": {"post_id": "LEG1", "at": "2026-12-02T00:00:00+00:00"},
                                              "youtube_midnight": {"post_id": "NEW1", "at": "2026-12-06T10:06:35+00:00"}})
        publish.save_ledger(series, led)

        class C:
            def __init__(s): s.puts, s.reads = 0, 0
            def my_channel(s): return {"id": "UCold"}
            def make_private(s, v): s.puts += 1
            def video(s, vid):
                if vid == "NEW1":
                    return {"status": {"privacyStatus": "public"}}
                s.reads += 1
                st = "private" if s.puts and s.reads >= 4 else "public"   # 送った後も、しばらく古い値が返る
                return {"id": vid, "snippet": {"channelId": "UCold"}, "status": {"privacyStatus": st}}
        c = C()
        r = youtube.hide_legacy(series, 1, client=c, log=lambda m: None)
        self.assertEqual((r["status"], c.puts), ("hidden", 1))
        c2 = C()
        c2.reads = -100   # ずっと古い値 → 送り直さずに「確かめられない」で止まる
        with self.assertRaises(youtube.YouTubeError):
            youtube.hide_legacy(series, 1, client=c2, log=lambda m: None)
        self.assertEqual(c2.puts, 1)
