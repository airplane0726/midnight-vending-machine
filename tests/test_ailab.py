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
PF = "youtube_ailab"
TEST_VID = "TESTVID0001"   # テスト専用の架空の動画 ID（本番の動画ではない）


def _sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ledger_unpublished() -> dict:
    """未公開: 記録なし。"""
    return {"note": "テスト用", "episodes": {}}


def ledger_published(at: str = "2026-12-12T12:05:00+00:00") -> dict:
    """公開済み: 非公開アップロード → 公開の記録まで。"""
    up = {"at": at, "video_id": TEST_VID, "url": f"https://youtube.com/shorts/{TEST_VID}", "video_sha256": "0" * 64}
    post = {"at": at, "post_id": TEST_VID, "url": up["url"], "verification": "test"}
    return {"note": "テスト用", "episodes": {"1": {
        "history": [{"at": at, "event": "published", "verification": "test"}],
        "uploads": {PF: up}, "posts": {PF: post}}}}


def ledger_uploaded_unconfirmed(at: str = "2026-12-12T12:05:00+00:00") -> dict:
    """送信結果不明: 非公開のアップロードだけが記録され、公開は確かめられていない。"""
    d = ledger_published(at)
    del d["episodes"]["1"]["posts"]
    d["episodes"]["1"]["history"][0]["event"] = "uploaded_private"
    return d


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
    @classmethod
    def setUpClass(cls):
        cls.prod_ledger_sha = _sha(SRC / "ledger.json")

    @classmethod
    def tearDownClass(cls):
        # 本番の台帳はテストで一切変わらない
        assert _sha(SRC / "ledger.json") == cls.prod_ledger_sha, "本番の ledger.json が変わった"

    def set_ledger(self, d: dict) -> None:
        (self.root / "ledger.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "w"
        shutil.copytree(SRC, self.root, ignore=shutil.ignore_patterns("*.mp4", "*.png", "*.jpg"))
        for d in (self.root / "episodes").glob("ep[0-9][0-9][0-9]"):   # 本番で増えた回に左右されない（第1回だけで確かめる）
            if d.name != "ep001":
                shutil.rmtree(d)
        for f in ("video.mp4", "video_v2.mp4"):   # 動画は sha256 の照合に必要なものだけ写す
            if (SRC / "episodes/ep001" / f).exists():
                shutil.copy2(SRC / "episodes/ep001" / f, self.root / "episodes/ep001" / f)
        cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        cfg.pop("hold_episodes", None)   # 本番の一時保留は外して、仕組みだけを確かめる
        cfg.pop("scheduler", None)       # 予約公開（auto tick）は test_ailab_schedule で有効にして確かめる
        cfg["calendar"]["first_date"] = "2026-12-12"   # 暦の計算は固定の日付で確かめる
        (self.root / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        # 本番の公開記録（第1回は公開済み）に左右されないよう、台帳はテスト用に置き換える。既定は「未公開」
        self.set_ledger(ledger_unpublished())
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

    # ---- 状態ごとの確認（テスト用の台帳） ----
    def test_state_unpublished_is_due_at_slot(self):
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            r = ailab.next_action(self.root, self.at("2026-12-12T21:01:00+09:00"))
        self.assertEqual((r["action"], r["episode"]), ("publish", 1))

    def test_state_published_never_resends_and_moves_on(self):
        self.set_ledger(ledger_published())
        yt = FakeYT()
        with self.assertRaises(ailab.AilabError):
            self.run_remote(yt)                                    # 公開済みは送らない
        self.assertEqual(yt.uploaded, [])
        with self.assertRaises(ailab.AilabError):
            ailab.record(1, {"episode": 1, "channel_id": CH, "status": "published", "video_id": "V9",
                             "url": "u"}, verification="test", root=self.root)   # 二重に記録しない
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            same_day = ailab.next_action(self.root, self.at("2026-12-12T23:00:00+09:00"))
            self.assertEqual(same_day["action"], "idle")           # 同じ日に2本目を出さない
            before = ailab.next_action(self.root, self.at("2026-12-19T20:59:00+09:00"))
            self.assertEqual((before["action"], before["episode"]), ("idle", 2))   # 次は第2回
            after = ailab.next_action(self.root, self.at("2026-12-19T21:01:00+09:00"))
            self.assertEqual(after["episode"], 2)
            self.assertNotEqual(after["action"], "publish")        # 第2回の投稿版・品質確認がないので出さない

    def test_state_upload_unconfirmed_blocks_and_never_resends(self):
        self.set_ledger(ledger_uploaded_unconfirmed())
        with mock.patch("storyengine.exceptions.is_paused", return_value=False):
            r = ailab.next_action(self.root, self.at("2026-12-12T21:30:00+09:00"))
        self.assertEqual((r["action"], r["episode"]), ("blocked", 1))
        self.assertIn("非公開のアップロード", r["reason"])
        yt = FakeYT()
        with self.assertRaises(ailab.AilabError):
            self.run_remote(yt)                                    # 記録済みのアップロードは再送しない
        self.assertEqual(yt.uploaded, [])

    def _publish_with_unknown_result(self, match):
        calls = []

        def fake_dispatch(n, mode, **kw):
            calls.append(mode)
            return ({"status": "found" if match else "not_found", "match": match, "channel_id": CH}, "r") \
                if mode == "find" else (None, "r")
        with mock.patch.object(ailab, "dispatch", side_effect=fake_dispatch), \
                mock.patch.object(ailab, "next_action", return_value={"action": "publish", "episode": 1}):
            try:
                return ailab.publish_episode(1, root=self.root), calls
            except ailab.AilabError as e:
                return e, calls

    def test_state_result_unknown_found_public_is_recorded_once(self):
        m = {"video_id": TEST_VID, "url": f"https://youtube.com/shorts/{TEST_VID}", "privacy": "public"}
        res, calls = self._publish_with_unknown_result(m)
        self.assertEqual(calls, ["auto", "find"])                  # 送るのは1回、あとは照合だけ
        self.assertEqual(res["posts"][PF]["post_id"], TEST_VID)
        self.assertEqual(res["history"][-1]["event"], "found_public")

    def test_state_result_unknown_found_private_records_and_stops(self):
        m = {"video_id": TEST_VID, "url": f"https://youtube.com/shorts/{TEST_VID}", "privacy": "private"}
        res, calls = self._publish_with_unknown_result(m)
        self.assertIsInstance(res, ailab.AilabError)
        self.assertEqual(calls, ["auto", "find"])
        e = ailab.ledger(self.root)["episodes"]["1"]
        self.assertIn(PF, e["uploads"])
        self.assertNotIn(PF, e.get("posts") or {})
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
        self.assertEqual(ailab.ledger(self.root)["episodes"], {})   # 何も見つからなければ記録もしない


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


if __name__ == "__main__":
    unittest.main()
