from __future__ import annotations

import io
import json
import re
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
    def __init__(self, channel=True):
        self.requests, self.channel = [], channel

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
        if req.get_method() == "PUT":
            return Resp(json.dumps({"id": "vid123", "status": {"privacyStatus": "private"}}).encode())
        return Resp(b"{}")

    def methods(self):
        return [m for m, *_ in self.requests]


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg が必要")
class TestYouTube(unittest.TestCase):
    setUp = ti.TestInstagram.setUp
    tearDown = ti.TestInstagram.tearDown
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
        self.assertIn("options: [check, upload]", y)
        for block in re.findall(r"run: \|\n((?:\s{10}.*\n?)+)", y):
            self.assertNotIn("${{", block)
        self.assertIn("secrets.YOUTUBE_REFRESH_TOKEN", y)
        self.assertEqual(youtube.REDIRECT_URI, "https://developers.google.com/oauthplayground")
        self.assertNotIn("https://www.googleapis.com/auth/youtube\"", json.dumps(youtube.SCOPES))  # 全権限は求めない


if __name__ == "__main__":
    unittest.main()
