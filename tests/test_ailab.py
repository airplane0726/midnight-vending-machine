"""UNSCRIPTED AI の公開・記録・重複防止（偽の YouTube。本番の投稿・課金はしない）。"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from storyengine import ailab

SRC = Path(__file__).resolve().parent.parent / "works" / "unscripted-ai"
CH = "UC8WV84HPTfKe48jRAqjCI7A"


class FakeYT:
    def __init__(self, channel=CH, fail_public=False):
        self.channel, self.fail_public, self.videos, self.uploaded = channel, fail_public, {}, []

    def my_channel(self): return {"id": self.channel}
    def uploads_playlist_id(self): return "UU"
    def playlist_video_ids(self, pid): return list(self.videos)
    def video(self, vid): return self.videos.get(vid)

    def upload_private(self, path, meta):
        vid = f"V{len(self.videos) + 1}"
        self.videos[vid] = {"id": vid, "snippet": {"title": meta["snippet"]["title"]}, "status": {"privacyStatus": "private"}}
        self.uploaded.append((path.name, meta))
        return vid

    def make_public(self, v):
        if self.fail_public:
            raise RuntimeError("HTTP 500")
        self.videos[v["id"]]["status"]["privacyStatus"] = "public"


class TestAilab(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "w"
        shutil.copytree(SRC, self.root)
        cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        cfg.pop("hold_episodes", None)   # 本番の一時保留は外して、仕組みだけを確かめる
        cfg["calendar"]["first_date"] = "2026-12-12"   # 暦の計算は固定の日付で確かめる
        (self.root / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        self.at = lambda s: dt.datetime.fromisoformat(s)

    def test_approval_bound_to_files(self):
        self.assertEqual(ailab.qa_passed(1, self.root), (True, ""))
        pkg = json.loads((self.root / "episodes/ep001/package.json").read_text(encoding="utf-8"))
        pkg["title"] += " (edited)"
        (self.root / "episodes/ep001/package.json").write_text(json.dumps(pkg, ensure_ascii=False), encoding="utf-8")
        ok, why = ailab.qa_passed(1, self.root)
        self.assertFalse(ok)
        self.assertIn("承認", why)

    def test_hold_blocks_publish_until_user_review(self):
        cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        cfg["hold_episodes"] = {"1": "再編集版の確認待ち"}
        (self.root / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            r = ailab.next_action(self.root, self.at("2026-12-12T21:01:00+09:00"))
        self.assertEqual(r["action"], "blocked")
        self.assertIn("確認待ち", r["reason"])
        with self.assertRaises(ailab.AilabError):
            self.run_remote(FakeYT())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_remote(self, client, mode="auto"):
        lines = []
        res = ailab.remote_run(1, mode, client, request_id="ab" * 16, root=self.root, log=lines.append)
        self.assertEqual(ailab.parse_result("\n".join(lines), "ab" * 16), json.loads(json.dumps(res)))
        return res

    def test_calendar_weekly_saturday_21(self):
        self.assertEqual(ailab.slot_at(1, self.root).isoformat(), "2026-12-12T21:00:00+09:00")
        self.assertEqual(ailab.slot_at(4, self.root).isoformat(), "2027-01-02T21:00:00+09:00")
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            self.assertEqual(ailab.next_action(self.root, self.at("2026-12-12T20:59:00+09:00"))["action"], "idle")
            self.assertEqual(ailab.next_action(self.root, self.at("2026-12-12T21:01:00+09:00"))["action"], "publish")

    def test_publish_records_and_never_resends(self):
        yt = FakeYT()
        res = self.run_remote(yt)
        self.assertEqual(res["status"], "published")
        self.assertEqual(yt.uploaded[0][1]["status"]["containsSyntheticMedia"], True)   # AI 生成素材の表示
        ailab.record(1, res, verification="test", root=self.root)
        with self.assertRaises(ailab.AilabError):
            self.run_remote(yt)                                   # 記録済みは送らない
        with self.assertRaises(ailab.AilabError):
            ailab.record(1, res, verification="test", root=self.root)   # 二重に記録しない
        self.assertEqual(len(yt.uploaded), 1)
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            self.assertNotEqual(ailab.next_action(self.root, self.at("2026-12-12T22:00:00+09:00"))["action"], "publish")

    def test_wrong_channel_and_duplicate_title_refused(self):
        with self.assertRaises(ailab.AilabError):
            self.run_remote(FakeYT(channel="UCm8qhXwyx3mC4whT5Sk3uDw"))
        yt = FakeYT()
        yt.videos["X"] = {"id": "X", "snippet": {"title": ailab.package(1, self.root)["title"]}, "status": {"privacyStatus": "public"}}
        with self.assertRaises(ailab.AilabError):
            self.run_remote(yt)
        self.assertEqual(yt.uploaded, [])

    def test_qa_and_video_hash_required(self):
        q = json.loads((self.root / "episodes/ep001/qa.json").read_text())
        q["result"] = "fail"
        (self.root / "episodes/ep001/qa.json").write_text(json.dumps(q))
        self.assertFalse(ailab.qa_passed(1, self.root)[0])
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            self.assertEqual(ailab.next_action(self.root, self.at("2026-12-12T21:30:00+09:00"))["action"], "blocked")
        q["result"] = "pass"
        (self.root / "episodes/ep001/qa.json").write_text(json.dumps(q))
        with open(self.root / ailab.package(1, self.root)["video"]["file"], "ab") as f:
            f.write(b"x")
        with self.assertRaises(ailab.AilabError):
            self.run_remote(FakeYT())

    def test_publish_failure_records_private_upload_and_stops(self):
        res = self.run_remote(FakeYT(fail_public=True))
        self.assertEqual(res["status"], "uploaded_private")
        ailab.record(1, res, verification="test", root=self.root)
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            self.assertEqual(ailab.next_action(self.root, self.at("2026-12-12T21:30:00+09:00"))["action"], "blocked")

    def test_unknown_result_without_match_stops_without_resend(self):
        calls = []

        def fake_dispatch(n, mode, **kw):
            calls.append(mode)
            return ({"status": "not_found", "match": None, "channel_id": CH}, "r") if mode == "find" else (None, "r")
        with mock.patch.object(ailab, "dispatch", side_effect=fake_dispatch), \
                mock.patch.object(ailab, "next_action", return_value={"action": "publish", "episode": 1}):
            with self.assertRaises(ailab.AilabError):
                ailab.publish_episode(1, root=self.root)
        self.assertEqual(calls, ["auto", "find"])


if __name__ == "__main__":
    unittest.main()


class TestAilabCLI(unittest.TestCase):
    def test_cli_next_runs_without_network(self):
        import io
        from contextlib import redirect_stdout
        from storyengine.cli import main
        buf = io.StringIO()
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network")), redirect_stdout(buf):
            code = main(["ailab", "next"])
        self.assertEqual(code, 0)
        self.assertIn('"action"', buf.getvalue())

    def test_cli_run_requires_token_and_stops(self):
        import io
        import os
        from contextlib import redirect_stderr
        from storyengine.cli import main
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"YOUTUBE_AILAB_REFRESH_TOKEN": ""}), redirect_stderr(err):
            code = main(["ailab", "run", "--episode", "1", "--mode", "check", "--request-id", "ab" * 16])
        self.assertEqual(code, 3)
