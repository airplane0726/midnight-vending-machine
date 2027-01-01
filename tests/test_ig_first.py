"""Instagram 先行の公開順（Buffer の実予約を照合してから YouTube の公開予約）。外部への送信はすべて偽物。"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from storyengine import ig_first, tick
from tests import test_ailab_schedule as tas
from tests.test_tick import TickBase, at

SHA = "ab" * 32
JST = dt.timezone(dt.timedelta(hours=9))


def mid_handoff(target: str, **kw) -> dict:
    h = {"video": {"sha256": SHA, "bytes": 1234}, "cover": {"recommended": {"time_sec": 10.2}},
         "caption": {"file": "publish/ep001/instagram_poco.txt", "hashtags": ["#a", "#b", "#c", "#d", "#e"]},
         "qa": {"ok": True}, "ai_label": True, "target_at": target,
         "drive": {"files": {"x.mp4": {"uri": "gdrive://DRIVE1", "sha256": SHA}}}}
    h.update(kw)
    return h


def ai_handoff(target: str, **kw) -> dict:
    h = {"sha256": SHA, "approved_sha256": SHA, "size_bytes": 99, "drive_file_id": "DRIVE2", "drive_sharing": "private",
         "cover_sec": 1.0, "caption_file": "episodes/ep001/instagram_caption.txt", "hashtags": ["#AI"], "ai_label": True,
         "instagram_at": target}
    h.update(kw)
    return h


def receipt(n: int, account: str, at_: str, **kw) -> dict:
    r = {"episode": n, "account": account, "at": at_, "status": "scheduled", "mode": "Automatic",
         "buffer_post_id": "6b3702d94ded4d9c91b392c0", "video_sha256": SHA, "verified": "Work 2027-01-01"}
    r.update(kw)
    return r


def put(base: Path, rel: str, obj) -> None:
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


class TestReceiptCheck(unittest.TestCase):
    SLOT = dt.datetime(2027, 1, 5, 19, 0, tzinfo=JST)
    T = "2027-01-05T19:00:00+09:00"

    def setUp(self):
        self.b = Path(tempfile.mkdtemp())
        put(self.b, "publish/instagram_first.json", {"enabled": True, "from_episode": 10, "account": "poco.midnight",
                                                     "held_episodes": [7]})
        put(self.b, "publish/ep010/instagram_handoff.json", mid_handoff(self.T))

    def tearDown(self):
        shutil.rmtree(self.b)

    def q(self, *rows):
        put(self.b, "publish/instagram_queue.json", {"entries": list(rows)})

    def chk(self, n=10):
        return ig_first.receipt_check(self.b, "midnight", n, self.SLOT)

    def test_applies_only_when_enabled_and_from_episode(self):
        self.assertTrue(ig_first.applies(self.b, "midnight", 10))
        self.assertFalse(ig_first.applies(self.b, "midnight", 9))
        put(self.b, "publish/instagram_first.json", {"enabled": False, "from_episode": 1})
        self.assertFalse(ig_first.applies(self.b, "midnight", 10))

    def test_ok_only_with_matching_receipt(self):
        self.assertIn("未記録", self.chk()[1])
        self.q(receipt(10, "poco.midnight", self.T))
        self.assertEqual(self.chk(), (True, ""))

    def test_rejections(self):
        cases = [({"at": "2027-01-05T20:00:00+09:00"}, "違う"), ({"mode": "Manual"}, "Automatic"),
                 ({"video_sha256": "cd" * 32}, "sha256"), ({"video_sha256": None}, "sha256"),
                 ({"status": "unknown"}, "結果不明"), ({"status": "failed"}, "結果不明"),
                 ({"buffer_post_id": ""}, "予約 ID"), ({"verified": ""}, "証跡")]
        for kw, w in cases:
            self.q(receipt(10, "poco.midnight", self.T, **kw))
            ok, why = self.chk()
            self.assertFalse(ok, kw); self.assertIn(w, why, kw)

    def test_duplicate_and_other_account(self):
        self.q(receipt(10, "poco.midnight", self.T), receipt(10, "poco.midnight", self.T, buffer_post_id="1" * 24))
        self.assertIn("二重", self.chk()[1])
        self.q(receipt(10, "moyrr_s", self.T))          # 別アカウントの予約は数えない
        self.assertIn("未記録", self.chk()[1])

    def test_held_and_incomplete_handoff(self):
        self.assertEqual(self.chk(7), (False, "保留"))
        for patch, w in (({"ai_label": None, "qa": {}}, "AI ラベル"), ({"drive": {}}, "Drive"),
                         ({"target_at": "2027-01-06T19:00:00+09:00"}, "と違う"),
                         ({"caption": {"file": "x", "hashtags": ["#a"] * 6}}, "タグ"),
                         ({"cover": {"recommended": {}}}, "表紙")):
            put(self.b, "publish/ep010/instagram_handoff.json", mid_handoff(self.T, **patch))
            self.q(receipt(10, "poco.midnight", self.T))
            ok, why = self.chk()
            self.assertFalse(ok); self.assertIn(w, why, patch)

    def test_handoff_complete_without_youtube(self):
        """制作完了時点（YouTube 未予約）で受け渡し票はそろう。"""
        self.assertEqual(ig_first.handoff_errors(self.b, "midnight", 10, slot=self.SLOT), [])
        put(self.b, "episodes/ep006/instagram_handoff.json", ai_handoff(self.T))
        self.assertEqual(ig_first.handoff_errors(self.b, "ailab", 6, slot=self.SLOT), [])

    def test_record_receipt_checks_and_no_double(self):
        self.q()
        with self.assertRaises(ValueError):
            ig_first.record_receipt(self.b, "midnight", 10, buffer_post_id="6b3702d94ded4d9c91b392c0", account="moyrr_s",
                                    at=self.T, mode="Automatic", video_sha256=SHA, verified="w")
        ig_first.record_receipt(self.b, "midnight", 10, buffer_post_id="6b3702d94ded4d9c91b392c0",
                                account="poco.midnight", at=self.T, mode="Automatic", video_sha256=SHA, verified="w")
        self.assertEqual(self.chk(), (True, ""))
        with self.assertRaises(ValueError):
            ig_first.record_receipt(self.b, "midnight", 10, buffer_post_id="1" * 24, account="poco.midnight",
                                    at=self.T, mode="Automatic", video_sha256=SHA, verified="w")


class TestTickMidnight(TickBase):
    T = "2026-12-06T19:00:00+09:00"
    NOW = at("2026-12-05T00:00:00+00:00")

    def on(self, **kw):
        kw.pop("entries_set", None)
        put(self.root, "publish/instagram_first.json", dict({"enabled": True, "from_episode": 1,
                                                              "account": "poco.midnight"}, **kw))
        put(self.root, "publish/ep001/instagram_handoff.json", mid_handoff(self.T))
        if "entries_set" not in kw:
            put(self.root, "publish/instagram_queue.json", {"entries": []})

    def kinds(self, now=None):
        return [a["kind"] for a in tick.plan(self.series, now or self.NOW)]

    def test_disabled_keeps_current_order(self):
        self.assertEqual(self.kinds(), ["schedule"])

    def test_no_receipt_no_youtube_schedule_but_alert(self):
        self.on()
        p = tick.plan(self.series, self.NOW)
        self.assertEqual([a["kind"] for a in p], ["alert"])
        self.assertIn("Buffer の実予約が未記録", p[0]["text"])

    def test_matching_receipt_then_schedule_same_slot(self):
        self.on()
        put(self.root, "publish/instagram_queue.json", {"entries": [receipt(1, "poco.midnight", self.T)]})
        p = tick.plan(self.series, self.NOW)
        self.assertEqual([(a["kind"], a.get("slot")) for a in p], [("schedule", "2026-12-06T19:00:00+09:00")])

    def test_delayed_receipt_after_min_lead_never_schedules(self):
        self.on()
        put(self.root, "publish/instagram_queue.json", {"entries": [receipt(1, "poco.midnight", self.T)]})
        self.assertNotIn("schedule", self.kinds(at("2026-12-06T09:50:00+00:00")))   # 直前は即時公開になるので出さない

    def test_mismatch_and_held_and_from_episode(self):
        self.on()
        put(self.root, "publish/instagram_queue.json", {"entries": [receipt(1, "poco.midnight", "2026-12-07T19:00:00+09:00")]})
        self.assertEqual(self.kinds(), ["alert"])
        self.on(held_episodes=[1])
        self.assertEqual(self.kinds(), [])                     # 明示保留: 知らせずに待つ
        self.on(from_episode=2)
        self.assertEqual(self.kinds(), ["schedule"])           # 切替前の回は従来どおり


class TestTickAilab(tas.TestTickAilab):
    T = "2026-12-12T21:00:00+09:00"

    def on(self):
        self.enable()
        put(self.root, "instagram_first.json", {"enabled": True, "from_episode": 1, "account": "moyrr_ailab"})
        put(self.root, "episodes/ep001/instagram_handoff.json", ai_handoff(self.T))

    def test_no_receipt_no_upload_no_schedule(self):
        self.on()
        acts, res, sent, notes = self.go("2026-12-10T00:00:00+00:00", {})
        self.assertEqual(sent, [])
        self.assertEqual([a["kind"] for a in acts if a["kind"] != "idle"][:1], ["alert"])

    def test_receipt_then_schedule_once(self):
        self.on()
        put(self.root, "instagram_queue.json", {"entries": [receipt(1, "moyrr_ailab", self.T)]})
        sch = {"status": "scheduled", "video_id": "V1", "url": "https://youtube.com/shorts/V1", "publish_at": tas.SLOT1}
        _, _, sent, _ = self.go("2026-12-10T00:00:00+00:00", {"schedule": sch})
        self.assertEqual(sent, ["schedule"])
        _, _, sent, _ = self.go("2026-12-10T01:00:00+00:00", {"schedule": sch})
        self.assertEqual(sent, [])                              # 二重に予約しない

    def test_unknown_receipt_stops(self):
        self.on()
        put(self.root, "instagram_queue.json", {"entries": [receipt(1, "moyrr_ailab", self.T, status="unknown")]})
        _, _, sent, _ = self.go("2026-12-10T00:00:00+00:00", {})
        self.assertEqual(sent, [])


del TickBase   # 親クラスのテストをここで二重に走らせない
for _n in [n for n in dir(TestTickAilab) if n.startswith("test_") and n not in
           ("test_no_receipt_no_upload_no_schedule", "test_receipt_then_schedule_once", "test_unknown_receipt_stops")]:
    setattr(TestTickAilab, _n, None)

if __name__ == "__main__":
    unittest.main()


class TestReceiptPath(unittest.TestCase):
    """Work → ig-receipt（Actions）→ 写し → tick の経路。"""
    T = "2027-01-09T21:00:00+09:00"

    def setUp(self):
        self.b = Path(tempfile.mkdtemp())
        put(self.b, "instagram_first.json", {"enabled": False, "from_episode": 6, "account": "moyrr_ailab"})
        put(self.b, "episodes/ep006/package.json", {"title": "Paper boat sails itself #6 #shorts", "description": "AI log.\n映像は画像・動画生成AI（Runway）で作っています。",
                                                     "tags": ["AI", "generative AI", "Runway", "shorts", "making-of", "paper", "origami"],
                                                     "video": {"sha256": SHA}})
        put(self.b, "storage_manifest_ep006.json", {"files": [{"path": "episodes/ep006/video.mp4", "sha256": SHA, "bytes": 555,
                                                                "uri": "gdrive://D6", "verified": True}]})

    def tearDown(self):
        shutil.rmtree(self.b)

    def build(self):
        return ig_first.build_ailab_handoff(self.b, 6, cover_sec=0.8, manifest="storage_manifest_ep006.json", target_at=self.T)

    def test_build_ailab_handoff_complete_without_youtube(self):
        h = self.build()
        self.assertEqual((h["drive_file_id"], h["size_bytes"], h["drive_sharing"], h["ai_label"]), ("D6", 555, "private", True))
        self.assertEqual(h["hashtags"], ["#AI", "#GenerativeAI", "#Runway", "#MakingOf", "#Paper"])
        cap = (self.b / h["caption_file"]).read_text(encoding="utf-8")
        self.assertIn("(Ep. 6)", cap); self.assertNotIn("#shorts", cap); self.assertNotIn("#6", cap)
        self.assertIn("生成AI", cap)
        self.assertEqual(ig_first.handoff_errors(self.b, "ailab", 6), [])

    def test_build_refuses_unverified_or_other_video(self):
        put(self.b, "storage_manifest_ep006.json", {"files": [{"path": "episodes/ep006/video.mp4", "sha256": "cd" * 32,
                                                                "bytes": 1, "uri": "gdrive://X", "verified": True}]})
        with self.assertRaises(ValueError):
            self.build()

    def test_record_refuses_mismatch_before_writing(self):
        self.build()
        base = dict(buffer_post_id="6b3702d94ded4d9c91b392c0", account="moyrr_ailab", at=self.T, mode="Automatic",
                    video_sha256=SHA, verified="Work 2027-01-09T13:05+09:00")
        for kw in ({"video_sha256": "cd" * 32}, {"at": "2027-01-09T20:00:00+09:00"}, {"verified": " "},
                   {"mode": "Manual"}, {"account": "poco.midnight"}, {"buffer_post_id": "xyz"}):
            with self.assertRaises(ValueError, msg=kw):
                ig_first.record_receipt(self.b, "ailab", 6, **{**base, **kw})
        self.assertFalse((self.b / "instagram_queue.json").exists())      # 何も書いていない
        ig_first.record_receipt(self.b, "ailab", 6, **base)
        put(self.b, "instagram_first.json", {"enabled": True, "from_episode": 6, "account": "moyrr_ailab"})
        slot = dt.datetime(2027, 1, 9, 21, 0, tzinfo=JST)
        self.assertEqual(ig_first.receipt_check(self.b, "ailab", 6, slot), (True, ""))   # tick が読む写しに届く

    def test_workflow_is_dispatch_only_without_secrets(self):
        wf = (Path(__file__).resolve().parents[1] / ".github/workflows/ig-receipt.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch", wf); self.assertNotIn("schedule:", wf)
        self.assertNotIn("secrets.", wf); self.assertIn("contents: write", wf)
        self.assertNotIn("actions: write", wf)
        self.assertIn("default: true", wf)            # dry_run が既定
        self.assertIn("group: ig-receipt", wf)        # 二重実行を並べない
        self.assertIn("ig-first record", wf)

    def test_real_handoffs_pass_check(self):
        root = Path(__file__).resolve().parents[1]
        for work, n in (("midnight-vending-machine", 9), ("unscripted-ai", 5)):
            b, lay = ig_first.base_for(work, root)
            self.assertEqual(ig_first.handoff_errors(b, lay, n), [], work)
        with self.assertRaises(ValueError):
            ig_first.base_for("ai-model", root)
