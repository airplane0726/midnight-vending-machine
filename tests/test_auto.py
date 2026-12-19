from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from storyengine import auto, budget, instagram, pipeline, publish, youtube
from storyengine.media import load_records, save_records
from tests.test_pipeline import APPROVED_SHA, Base


class AutoBase(Base):
    def standing(self, **kw):
        d = {"enabled": True, "approved_by_user_at": "2026-12-02T00:00:00+00:00", "series_id": self.series.id,
             "platforms": ["youtube", "instagram"], "from_episode": 2, "image_max_usd_per_episode": 0.70,
             "episode_cap_jpy": 300, "monthly_cap_jpy": 3000, "max_attempts_per_cut": 2}
        d.update(kw)
        auto.standing_path(self.series).write_text(json.dumps(d), encoding="utf-8")


class TestStanding(AutoBase):
    def test_disabled_by_default_keeps_manual_approval(self):
        self.assertIsNone(auto.standing_paid(self.series, 2))
        self.set_gate(["youtube", "instagram"])
        st = pipeline.status(self.series, 2)
        self.assertEqual(self.stage(st, "paid")["status"], "waiting")

    def test_active_only_in_scope_and_within_policy(self):
        self.standing()
        self.assertTrue(auto.standing_active(self.series, 2)[0])
        self.assertFalse(auto.standing_active(self.series, 1)[0])   # 対象より前の話
        cap = budget.load()[0]["monthly_cap_jpy"]
        self.standing(monthly_cap_jpy=cap + 1000)
        self.assertFalse(auto.standing_active(self.series, 2)[0])   # policy より大きい上限は無効
        self.standing(approved_by_user_at=None)
        self.assertFalse(auto.standing_active(self.series, 2)[0])

    def test_standing_paid_used_by_status_and_guard_without_touching_approvals(self):
        before = pipeline.approvals_path(self.series).read_text(encoding="utf-8")
        self.standing()
        self.set_gate(["youtube", "instagram"])
        self.assertEqual(self.stage(pipeline.status(self.series, 2), "paid")["status"], "done")
        from storyengine.cli import _paid_approval_guard
        _paid_approval_guard(self.series, 2, 0.69)
        with self.assertRaises(budget.BudgetError):
            _paid_approval_guard(self.series, 2, 0.71)
        self.assertEqual(pipeline.approvals_path(self.series).read_text(encoding="utf-8"), before)

    def test_auto_draft_requires_gate_and_validation(self):
        self.standing()
        with self.assertRaises(auto.AutoError):   # 前の話の関門（既定は全投稿先）
            auto.approve_draft(self.series, 2)
        self.set_gate(["youtube", "instagram"])
        auto.approve_draft(self.series, 2)
        self.assertEqual(self.stage(pipeline.status(self.series, 2), "draft")["status"], "done")
        self.assertNotIn("draft", (pipeline.load_approvals(self.series)["episodes"].get("2") or {}).get("x", {}))


class TestAttempts(AutoBase):
    def add_failed(self, slot, cost):
        rec = load_records(self.series, 2)
        rec["slots"].setdefault(slot, {"kind": "image", "versions": []})["versions"].append(
            {"status": "failed", "error": "x", **({"cost_usd": cost} if cost is not None else {})})
        save_records(self.series, 2, rec)

    def test_attempt_limit_and_unknown_cost_stop(self):
        self.standing()
        auto.before_paid_image(self.series, 2, "cut01_start")
        self.add_failed("cut01_start", 0.0)          # 課金なしと分かっている技術的な失敗
        auto.before_paid_image(self.series, 2, "cut01_start")
        self.add_failed("cut01_start", 0.0)
        with self.assertRaises(auto.AutoError):      # 上限2回
            auto.before_paid_image(self.series, 2, "cut01_start")
        auto.before_paid_image(self.series, 2, "cut04_start")
        with self.assertRaises(auto.AutoError):      # 送ったのに記録が無い＝課金結果不明
            auto.before_paid_image(self.series, 2, "cut05_start")

    def test_insufficient_balance_is_distinct_and_stops(self):
        from storyengine.media import failure_kind
        self.assertEqual(failure_kind("OpenAI API エラー HTTP 429 insufficient_quota/insufficient_quota: ...", {}), "insufficient_balance")
        self.assertEqual(failure_kind("timeout", {}), "billing_unknown")
        self.assertEqual(failure_kind("bad", {"cost_usd": 0.01}), "cost_known")
        self.standing()
        rec = load_records(self.series, 2)
        rec["slots"]["cut02_start"] = {"kind": "image", "versions": [
            {"status": "failed", "failure_kind": "insufficient_balance", "cost_usd": 0.0}]}
        save_records(self.series, 2, rec)
        with self.assertRaisesRegex(auto.AutoError, "残高不足"):
            auto.before_paid_image(self.series, 2, "cut02_start")

    def test_failed_without_cost_stops(self):
        self.standing()
        rec = load_records(self.series, 2)
        rec["slots"]["cut02_start"] = {"kind": "image", "versions": [{"status": "failed", "error": "timeout"}]}
        save_records(self.series, 2, rec)
        with self.assertRaises(auto.AutoError):   # 課金の有無が分からない失敗は、再試行せず停止
            auto.before_paid_image(self.series, 2, "cut02_start")

    def test_inactive_does_nothing(self):
        auto.before_paid_image(self.series, 2, "cut01_start")
        self.assertNotIn("2", auto.load_log(self.series)["episodes"])


class TestQA(AutoBase):
    def test_qa_binds_to_files_and_fail_stops(self):
        self.standing()
        t = {"a.png": "1" * 64}
        with mock.patch.object(auto, "_image_targets", return_value=t):
            r = auto.qa_record(self.series, 2, "images", passed=True, checks=[{"item": "立方体", "ok": False}])
            self.assertFalse(r["passed"])  # 1項目でも不合格なら不合格
            self.assertFalse(auto.qa_ok(self.series, 2, "images"))
            auto.qa_record(self.series, 2, "images", passed=True, checks=[{"item": "立方体", "ok": True}])
            self.assertTrue(auto.qa_ok(self.series, 2, "images"))
        with mock.patch.object(auto, "_image_targets", return_value={"a.png": "2" * 64}):
            self.assertFalse(auto.qa_ok(self.series, 2, "images"))  # 確認後にファイルが変わった
        with self.assertRaises(auto.AutoError):
            auto.approve_publish(self.series, 2)


class TestLock(AutoBase):
    """main 上の lock.json を PR のマージで変える。後から来た方は競合でマージできない。"""

    def setUp(self):
        super().setUp()
        self.main = {"holder": None}

    def gh(self, args, input_text=None):
        import base64
        if "contents/" in args[0]:
            return json.dumps({"content": base64.b64encode(json.dumps(self.main).encode()).decode()})
        raise AssertionError(args)

    def merge(self, base_seen):
        def f(series, content, title, branch, **kw):
            if self.main != base_seen:          # 読んだ後に main が変わっていれば競合
                raise auto.AutoError("競合")
            self.main = content
        return f

    def test_second_holder_refused_and_not_stolen(self):
        with mock.patch.object(auto, "_write_lock_and_merge", side_effect=self.merge(dict(self.main))):
            auto.lock_acquire(self.series, "A", "b", gh=self.gh)
        with mock.patch.object(auto, "_write_lock_and_merge", side_effect=AssertionError("送らない")):
            with self.assertRaises(auto.AutoError):
                auto.lock_acquire(self.series, "B", "b", gh=self.gh)
            with self.assertRaises(auto.AutoError):
                auto.lock_release(self.series, "B", "b", gh=self.gh)
        self.assertEqual(auto.lock_status(self.series, gh=self.gh)["holder"], "A")
        with mock.patch.object(auto, "_write_lock_and_merge", side_effect=self.merge(dict(self.main))):
            self.assertTrue(auto.lock_release(self.series, "A", "b", gh=self.gh))
        self.assertIsNone(auto.lock_status(self.series, gh=self.gh))

    def test_race_loser_stops(self):
        seen = dict(self.main)                   # B も「空き」と読んだが、A が先にマージした
        self.main = {"holder": "A", "at": "t"}
        with mock.patch.object(auto, "lock_status", return_value=None), \
                mock.patch.object(auto, "_write_lock_and_merge", side_effect=self.merge(seen)):
            with self.assertRaises(auto.AutoError):
                auto.lock_acquire(self.series, "B", "b", gh=self.gh)
        self.assertEqual(self.main["holder"], "A")

    def test_unreadable_lock_stops(self):
        def gh(args, input_text=None):
            raise subprocess.CalledProcessError(1, "gh", "", "HTTP 500")
        with self.assertRaises(auto.AutoError):
            auto.lock_status(self.series, gh=gh)


class TestMergeAllowlist(AutoBase):
    def test_only_designated_record_files(self):
        s = f"series/{self.series.id}"
        ok = [{"filename": f"{s}/publish/ledger.json", "status": "modified"},
              {"filename": f"{s}/episodes/ep003/episode.json", "status": "added"},
              {"filename": f"{s}/media/ep003/records.json", "status": "modified"}]
        self.assertEqual(auto.check_pr_files(self.series, 3, ok), [])
        for bad in (".github/workflows/youtube-publish.yml", "storyengine/auto.py", f"{s}/production/standing_approval.json",
                    f"{s}/production/approvals.json", f"{s}/series.json", f"{s}/episodes/ep002/episode.json",
                    "budget/policy.json"):
            self.assertEqual(auto.check_pr_files(self.series, 3, [{"filename": bad, "status": "modified"}]), [bad])
        self.assertTrue(auto.check_pr_files(self.series, 3, [{"filename": f"{s}/publish/ledger.json", "status": "removed"}]))
        self.assertEqual(auto.check_pr_files(self.series, 0, [{"filename": f"{s}/production/lock.json", "status": "modified"}]), [])
        self.assertTrue(auto.check_pr_files(self.series, 0, [{"filename": f"{s}/publish/ledger.json", "status": "modified"}]))

    def test_merge_refused_without_merge_call(self):
        calls = []

        def gh(args, input_text=None):
            calls.append(args)
            if args[0].endswith("/pulls/5"):
                return json.dumps({"base": {"ref": "main"}, "state": "open", "mergeable": True, "head": {"sha": "h"}})
            return json.dumps([{"filename": "storyengine/auto.py", "status": "modified"}])
        with self.assertRaises(auto.AutoError):
            auto.merge_record_pr(self.series, 3, 5, gh=gh, wait=lambda s: None)
        self.assertFalse(any("merge" in " ".join(a) for a in calls))


class TestPublishFlow(AutoBase):
    def setUp(self):
        super().setUp()
        self.standing(from_episode=1)
        led = publish.load_ledger(self.series)
        e = led["episodes"]["1"]
        e["posts"] = {}
        e.pop("uploads", None)
        publish.save_ledger(self.series, led)

    def test_unknown_result_does_not_resend(self):
        sent = []

        def fake_dispatch(wf, n, sha, mode, **kw):
            sent.append((wf, mode))
            if mode == "find":
                return {"status": "not_found", "match": None, "_request_id": "r"}
            return {"status": "no_result", "_request_id": "r"}
        with mock.patch.object(auto, "dispatch", side_effect=fake_dispatch):
            with self.assertRaises(auto.AutoError):
                auto.publish_episode(self.series, 1)
        self.assertEqual(sent, [("youtube-publish", "auto"), ("youtube-publish", "find")])  # 再送しない

    def test_success_records_both_and_skips_recorded(self):
        def fake_dispatch(wf, n, sha, mode, **kw):
            rid = "ab" * 16
            if wf.startswith("youtube"):
                res = {"episode": 1, "mode": "auto", "status": "auto_published", "video_id": "V1",
                       "url": "https://youtube.com/shorts/V1", "video_sha256": APPROVED_SHA}
                pre = youtube.RESULT_PREFIX
            else:
                res = {"episode": 1, "mode": "publish", "status": "published", "media_id": "M1",
                       "permalink": "https://www.instagram.com/reel/X/", "video_sha256": APPROVED_SHA}
                pre = instagram.RESULT_PREFIX
            return dict(res, _request_id=rid, _log=f"t {pre} {rid} {json.dumps(res)}\n")
        with mock.patch.object(auto, "dispatch", side_effect=fake_dispatch) as d:
            out = auto.publish_episode(self.series, 1)
            self.assertEqual(set(out), {"youtube", "instagram"})
            e = publish.load_ledger(self.series)["episodes"]["1"]
            self.assertEqual(set(e["posts"]), {"youtube", "instagram"})
            self.assertEqual(auto.publish_episode(self.series, 1), {})  # 記録済みは送らない
            # 再生リスト・旧チャンネルは公開の中では送らない（記録が main に入ってから auto post-publish）
            self.assertEqual([c.args[3] for c in d.call_args_list], ["auto", "publish"])
            self.assertEqual(out["youtube"]["post_publish"], "pending")


    def test_manual_fallback_stops_resend_for_that_platform_only(self):
        auto.calendar_path(self.series).write_text(json.dumps({"manual_fallback": {"1": ["instagram"]}}), encoding="utf-8")
        sent = []

        def fake_dispatch(wf, n, sha, mode, **kw):
            sent.append((wf, mode))
            rid = "ef" * 16
            if wf.startswith("youtube"):
                res = {"episode": 1, "mode": "auto", "status": "auto_published", "video_id": "V1",
                       "url": "https://youtube.com/shorts/V1", "video_sha256": APPROVED_SHA}
                return dict(res, _request_id=rid, _log=f"t {youtube.RESULT_PREFIX} {rid} {json.dumps(res)}\n")
            if mode == "find":
                return {"status": "not_found", "match": None, "_request_id": rid}
            return {"status": "error", "error": "API access blocked", "_request_id": rid}
        with mock.patch.object(auto, "dispatch", side_effect=fake_dispatch):
            out = auto.publish_episode(self.series, 1)
            self.assertEqual(out["instagram"]["manual"], "pending")
            self.assertEqual(publish.manual_pending(self.series, 1), {"instagram"})
            self.assertNotIn("instagram", auto.publish_targets(self.series, 1))
            sent.clear()
            self.assertEqual(auto.publish_episode(self.series, 1), {})   # 自動では再送しない
            self.assertEqual(sent, [])
        e = publish.load_ledger(self.series)["episodes"]["1"]
        self.assertNotIn("instagram", e["posts"])
        # 利用者が返した URL を記録すれば、手動待ちは解ける
        publish.record_post(self.series, 1, "instagram", url="https://www.instagram.com/reel/M/", verification="test",
                           verified_sha=APPROVED_SHA)
        self.assertEqual(publish.manual_pending(self.series, 1), set())

    def test_without_manual_fallback_unknown_instagram_still_stops(self):
        def fake_dispatch(wf, n, sha, mode, **kw):
            if wf.startswith("youtube"):
                rid = "ef" * 16
                res = {"episode": 1, "mode": "auto", "status": "auto_published", "video_id": "V1",
                       "url": "https://youtube.com/shorts/V1", "video_sha256": APPROVED_SHA}
                return dict(res, _request_id=rid, _log=f"t {youtube.RESULT_PREFIX} {rid} {json.dumps(res)}\n")
            return {"status": "not_found" if mode == "find" else "error", "match": None, "_request_id": "r"}
        with mock.patch.object(auto, "dispatch", side_effect=fake_dispatch):
            with self.assertRaises(auto.AutoError):
                auto.publish_episode(self.series, 1)
        self.assertEqual(publish.manual_pending(self.series, 1), set())

class TestFind(AutoBase):
    def test_youtube_auto_refused_without_standing(self):
        auto.standing_path(self.series).unlink(missing_ok=True)
        with self.assertRaises(youtube.YouTubeError):
            youtube.auto_publish(self.series, 1, expected_sha=APPROVED_SHA[:16], client=None, store=None)

    def test_instagram_find_matches_exact_caption(self):
        cap = instagram.caption_for(self.series, 1)

        class C:
            def recent_media(self, limit=25):
                return [{"id": "1", "caption": "other"}, {"id": "2", "caption": cap, "permalink": "https://i/2"}]
        r = instagram.find(self.series, 1, client=C(), log=lambda s: None)
        self.assertEqual(r["match"]["id"], "2")

    def test_youtube_find_matches_title(self):
        title = youtube.metadata_for(self.series, 1)["snippet"]["title"]

        class C:
            def uploads_playlist_id(self):
                return "UU"

            def playlist_video_ids(self, pid):
                return ["a", "b"]

            def video(self, vid):
                return {"snippet": {"title": title if vid == "b" else "x"}, "status": {"privacyStatus": "public"}}
        r = youtube.find(self.series, 1, client=C(), log=lambda s: None)
        self.assertEqual((r["match"]["id"], r["match"]["privacy"]), ("b", "public"))


class TestNextAction(AutoBase):
    def test_resume_or_manual_for_in_progress(self):
        self.set_gate(["youtube", "instagram"])
        if auto.post_publish_due(self.series):     # 公開済みの話の後処理が残っていれば、先にそれを返す
            r = auto.next_action(self.series, remote_branches=lambda: [], open_pr_titles=lambda: [])
            self.assertEqual(r["action"], "post_publish")
            for k in auto.post_publish_due(self.series):
                for step, ev in auto.POST_DONE.items():
                    publish.record_event(self.series, k, ev, step=step)
        r = auto.next_action(self.series, remote_branches=lambda: [], open_pr_titles=lambda: [])
        self.assertEqual((r["action"], r["episode"]), ("manual", 2))   # 下書きあり・事前承認なし
        self.standing()
        r = auto.next_action(self.series, remote_branches=lambda: [], open_pr_titles=lambda: [])
        self.assertEqual((r["action"], r["episode"]), ("resume", 2))


class TestCalendar(AutoBase):
    """公開日の暦（月をまたいでも3日ごと・時刻は利用者が決める・1日1話・既存アップロードは再送しない）。"""
    def setUp(self):
        super().setUp()
        import datetime as dt
        self.dt = dt
        self.standing(from_episode=3)
        cp = self.root / "publish" / "config.json"
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        cfg["youtube"]["active_channel"] = "midnight"
        cp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        self.cal = {"enabled": True, "first_episode": 1, "first_date": "2026-12-05", "interval_days": 3,
                    "publish_time": None, "lead_days": 3, "skip_platforms": {"1": ["instagram"]},
                    "approved_existing": {"episodes": [1], "approved_by_user_at": "2026-12-04T00:00:00+00:00"}}
        self.write_cal()
        led = publish.load_ledger(self.series)
        e = led["episodes"]["1"]
        e["status"] = "approved"
        e["posts"] = {"instagram": {"at": "2026-12-02T00:00:00+00:00"}}
        e["uploads"] = {"youtube_midnight": {"video_id": "OLDUP", "url": "https://youtube.com/shorts/OLDUP",
                                             "privacy": "private", "post_sha256": APPROVED_SHA}}
        # 本番の後処理の記録（第1話の再生リスト・旧動画の非公開）は写さない（未実施の状態から試す）
        e["history"] = [h for h in e.get("history", [])
                        if h.get("event") not in ("playlist_added", "legacy_private", "post_publish_failed")]
        publish.save_ledger(self.series, led)

    def write_cal(self, **kw):
        self.cal.update(kw)
        auto.calendar_path(self.series).write_text(json.dumps(self.cal), encoding="utf-8")

    def at(self, s):
        return self.dt.datetime.fromisoformat(s)

    def test_slots_cross_month_with_fixed_interval(self):
        self.assertEqual(str(auto.slot_date(self.series, 1)), "2026-12-05")
        self.assertEqual(str(auto.slot_date(self.series, 10)), "2027-01-01")   # 27日後（3日×9）
        self.assertEqual(str(auto.slot_date(self.series, 11)), "2027-01-04")

    def test_no_publish_until_time_is_set(self):
        d = auto.publish_due(self.series, self.at("2026-12-05T23:00:00+09:00"))
        self.assertEqual(d.get("blocked"), "公開時刻が未設定")

    def test_publish_due_only_after_time_and_only_missing_targets(self):
        self.write_cal(publish_time="19:00")
        self.assertIsNone(auto.publish_due(self.series, self.at("2026-12-05T18:59:00+09:00")))
        d = auto.publish_due(self.series, self.at("2026-12-05T19:00:00+09:00"))
        self.assertEqual((d["episode"], d["targets"]), (1, ["youtube_midnight"]))   # Instagram は投稿済み・除外

    def test_one_episode_per_day(self):
        self.write_cal(publish_time="19:00")
        led = publish.load_ledger(self.series)
        led["episodes"]["1"]["posts"]["youtube_midnight"] = {"at": "2026-12-08T10:01:00+00:00"}  # 12/8 19:01 JST
        publish.save_ledger(self.series, led)
        self.assertEqual(auto.published_today(self.series, self.at("2026-12-08T20:00:00+09:00")), [1])

    def test_existing_upload_is_published_without_resend(self):
        self.write_cal(publish_time="19:00")
        sent = []

        def fake_dispatch(wf, n, sha, mode, **kw):
            sent.append((wf, mode, kw.get("channel")))
            rid = "cd" * 16
            if mode == "playlist":
                return {"status": "in_playlist", "_request_id": rid, "_log": ""}
            res = {"episode": 1, "mode": "publish", "status": "published", "video_id": "OLDUP",
                   "url": "https://youtube.com/shorts/OLDUP", "video_sha256": APPROVED_SHA, "channel_key": "midnight"}
            return dict(res, _request_id=rid, _log=f"t {youtube.RESULT_PREFIX} {rid} {json.dumps(res)}\n")
        with mock.patch.object(auto, "dispatch", side_effect=fake_dispatch):
            out = auto.publish_episode(self.series, 1)
        self.assertEqual(sent, [("youtube-publish", "publish", "midnight")])   # 後処理は main 反映後
        self.assertEqual(set(out), {"youtube_midnight"})
        self.assertIn("youtube_midnight", publish.load_ledger(self.series)["episodes"]["1"]["posts"])

    def test_unapproved_existing_episode_is_not_published(self):
        self.write_cal(publish_time="19:00", approved_existing={})
        d = auto.publish_due(self.series, self.at("2026-12-05T19:30:00+09:00"))
        self.assertIn("blocked", d)

    def test_plan_waits_for_previous_and_lead_days_without_stopping(self):
        """下書き（plans/）だけの話は、前の話の公開と制作開始日を待つ間は idle（停止・ロック保持にしない）。"""
        self.standing(from_episode=2)
        self.set_gate(["youtube_midnight"])
        nxt = lambda t: auto.next_action(self.series, remote_branches=lambda: [], open_pr_titles=lambda: [],
                                         now=self.at(t))
        r = nxt("2026-12-05T10:00:00+09:00")
        self.assertEqual((r["action"], r["episode"]), ("idle", 2))
        self.assertIn("前の話の公開待ち", r["reason"])
        led = publish.load_ledger(self.series)
        led["episodes"]["1"]["posts"]["youtube_midnight"] = {"at": "2026-12-05T10:05:00+00:00"}
        publish.save_ledger(self.series, led)
        self.write_cal(first_date="2026-12-06")          # 第2話の公開日 12/9 → 制作開始 12/6
        r = nxt("2026-12-05T23:00:00+09:00")
        self.assertEqual((r["action"], r["episode"]), ("idle", 2))
        self.assertIn("制作開始", r["reason"])
        r = nxt("2026-12-06T20:00:00+09:00")
        self.assertEqual((r["action"], r["episode"]), ("resume", 2))

    def test_production_starts_lead_days_before_slot(self):
        self.assertFalse(auto.production_due(self.series, 3, self.at("2026-12-07T23:59:00+09:00"))[0])
        self.assertTrue(auto.production_due(self.series, 3, self.at("2026-12-08T00:00:00+09:00"))[0])


class TestLegacyHideAndAnalytics(TestCalendar):
    def test_hide_legacy_requires_new_channel_public(self):
        led = publish.load_ledger(self.series)
        e = led["episodes"]["1"]
        e["posts"]["youtube"] = {"at": "2026-12-02T00:00:00+00:00", "post_id": "LEG1"}
        publish.save_ledger(self.series, led)

        class C:
            def __init__(s, new_status): s.new_status, s.changed = new_status, []
            def video(s, vid):
                if vid == "NEW1":
                    return {"id": vid, "status": {"privacyStatus": s.new_status}}
                return {"id": vid, "snippet": {"channelId": "UCold"}, "status": {"privacyStatus": "private" if s.changed else "public"}}
            def my_channel(s): return {"id": "UCold"}
            def make_private(s, v): s.changed.append(v["id"])
        with self.assertRaises(youtube.YouTubeError):     # 新チャンネルでの公開記録がない
            youtube.hide_legacy(self.series, 1, client=C("public"), log=lambda m: None)
        led = publish.load_ledger(self.series)
        led["episodes"]["1"]["posts"]["youtube_midnight"] = {"at": "2026-12-05T10:00:00+00:00", "post_id": "NEW1"}
        publish.save_ledger(self.series, led)
        c = C("private")
        with self.assertRaises(youtube.YouTubeError):     # 新チャンネルの動画が public でない
            youtube.hide_legacy(self.series, 1, client=c, log=lambda m: None)
        self.assertEqual(c.changed, [])
        c = C("public")
        r = youtube.hide_legacy(self.series, 1, client=c, log=lambda m: None)
        self.assertEqual((r["status"], c.changed), ("hidden", ["LEG1"]))

    def _published_new_and_legacy(self):
        led = publish.load_ledger(self.series)
        e = led["episodes"]["1"]
        e["posts"]["youtube"] = {"at": "2026-12-02T00:00:00+00:00", "post_id": "LEG1"}
        e["posts"]["youtube_midnight"] = {"at": "2026-12-06T10:06:35+00:00", "post_id": "NEW1"}
        publish.save_ledger(self.series, led)

    def test_post_publish_waits_for_main_record(self):
        """公開記録が main に入る前は、再生リスト・旧チャンネルを送らない（2026-12-06 第1話の再発防止）。"""
        self._published_new_and_legacy()
        sent = []
        with mock.patch.object(auto, "remote_post", return_value=None), \
                mock.patch.object(auto, "dispatch", side_effect=lambda *a, **k: sent.append(a)):
            with self.assertRaises(auto.AutoError):
                auto.post_publish(self.series, 1)
        self.assertEqual(sent, [])

    def test_post_publish_order_records_and_skips_done(self):
        self._published_new_and_legacy()
        sent = []

        def fake(wf, n, sha, mode, **kw):
            sent.append((mode, kw.get("channel")))
            if mode == "playlist":
                return {"status": "in_playlist", "playlist_id": "PL", "added": True, "_request_id": "p1"}
            return {"status": "hidden", "video_id": "LEG1", "_request_id": "h1"}
        with mock.patch.object(auto, "remote_post", return_value={"post_id": "NEW1"}), \
                mock.patch.object(auto, "dispatch", side_effect=fake):
            r = auto.post_publish(self.series, 1)
            self.assertTrue(r["complete"])
            self.assertEqual(sent, [("playlist", "midnight"), ("hide-legacy", "legacy")])
            r2 = auto.post_publish(self.series, 1)          # 再実行しても送らない（重複追加・再送なし）
        self.assertEqual(len(sent), 2)
        self.assertEqual({k: v["status"] for k, v in r2["steps"].items()}, {"playlist": "done", "legacy": "done"})
        self.assertEqual(auto.post_publish_due(self.series), [])

    def test_post_publish_failure_is_not_a_stop_and_waits_a_day(self):
        """再生リストだけ失敗しても例外にしない（公開は成功のまま・ロックを抱えない）。翌日まで送り直さない。"""
        self._published_new_and_legacy()
        sent = []

        def fake(wf, n, sha, mode, **kw):
            sent.append(mode)
            if mode == "playlist":
                return {"status": "no_result", "error": "エラー: YouTube API エラー HTTP 409", "_request_id": "p1"}
            return {"status": "hidden", "video_id": "LEG1", "_request_id": "h1"}
        t0 = self.at("2026-12-06T19:20:00+09:00")
        with mock.patch.object(auto, "remote_post", return_value={"post_id": "NEW1"}), \
                mock.patch.object(auto, "dispatch", side_effect=fake), \
                mock.patch.object(publish, "_now", return_value="2026-12-06T10:20:00+00:00"):
            r = auto.post_publish(self.series, 1, now=t0)
        self.assertFalse(r["complete"])
        self.assertEqual((r["steps"]["playlist"]["status"], r["steps"]["legacy"]["status"]), ("failed", "done"))
        self.assertIn("409", r["steps"]["playlist"]["error"])
        self.assertEqual(auto.post_publish_state(self.series, 1, self.at("2026-12-06T23:00:00+09:00"))["playlist"], "wait")
        self.assertEqual(auto.post_publish_due(self.series, self.at("2026-12-06T23:00:00+09:00")), [])
        self.assertEqual(auto.post_publish_due(self.series, self.at("2026-12-07T19:01:00+09:00")), [1])
        self.assertEqual(sent, ["playlist", "hide-legacy"])

    def test_analytics_due_day7_once(self):
        # 実データの分析記録（第1話 day7 などは記録済み）は写さず、未分析の状態から試す
        auto.analytics_path(self.series).write_text(json.dumps({"records": []}), encoding="utf-8")
        led = publish.load_ledger(self.series)
        led["episodes"]["1"]["posts"]["youtube_midnight"] = {"at": "2026-12-05T10:00:00+00:00", "post_id": "NEW1"}
        publish.save_ledger(self.series, led)
        self.assertEqual(auto.analytics_due(self.series, self.at("2026-12-11T12:00:00+09:00")), [])
        self.assertEqual(auto.analytics_due(self.series, self.at("2026-12-12T20:00:00+09:00")), [{"episode": 1, "kind": "day7"}])
        self.assertIn({"episode": 1, "kind": "month_end:2026-12"}, auto.analytics_due(self.series, self.at("2026-12-31T20:00:00+09:00")))


class TestLockKeepsWorkBranch(unittest.TestCase):
    """ロックの取得・解除が、作業ブランチの未マージのコミットと未コミットの変更を消さない（2026-12-05 の事故の再発防止）。
    本番の GitHub には触れず、手元の一時リポジトリ（bare の origin）だけで確かめる。"""

    def run_git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.clone, check=True, capture_output=True, text=True).stdout

    def setUp(self):
        import types
        self.tmp = Path(tempfile.mkdtemp())
        self.origin = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        seed = self.tmp / "seed"
        subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
        lf = seed / "series/x/production/lock.json"
        lf.parent.mkdir(parents=True)
        lf.write_text('{"holder": null}\n')
        (seed / "README").write_text("seed\n")
        for a in (["config", "user.email", "t@example.invalid"], ["config", "user.name", "t"], ["add", "-A"],
                  ["commit", "-q", "-m", "seed"], ["remote", "add", "origin", str(self.origin)], ["push", "-q", "origin", "main"]):
            self.run_git(*a, cwd=seed)
        self.clone = self.tmp / "clone"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.clone)], check=True)
        for a in (["config", "user.email", "t@example.invalid"], ["config", "user.name", "t"], ["checkout", "-q", "-b", "work"]):
            self.run_git(*a)
        (self.clone / "saved.txt").write_text("unmerged commit\n")
        self.run_git("add", "saved.txt")
        self.run_git("commit", "-q", "-m", "unmerged work")
        self.work_head = self.run_git("rev-parse", "HEAD").strip()
        (self.clone / "README").write_text("uncommitted change\n")      # 未コミットの変更
        (self.clone / "new_untracked.txt").write_text("untracked\n")   # 未追跡のファイル
        self.series = types.SimpleNamespace(root=self.clone / "series/x", id="x")
        self.heads = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def gh(self, args, input_text=None):
        if args[:2] == ["-X", "POST"]:
            self.heads.append(next(a.split("=", 1)[1] for a in args if a.startswith("head=")))
            return json.dumps({"number": len(self.heads)})
        return "{}"

    def fake_merge(self, series, n, pr, *, gh, wait):
        # PR のマージの代わりに、ロック専用ブランチを origin の main へ早送りで反映する
        self.run_git("fetch", "-q", "origin", self.heads[pr - 1])
        self.run_git("push", "-q", "origin", f"FETCH_HEAD:refs/heads/main")

    def git_in_clone(self, args):
        r = subprocess.run(["git", *args], cwd=self.clone, capture_output=True, text=True)
        if r.returncode != 0:
            raise auto.AutoError(r.stderr)
        return r.stdout

    def test_lock_and_unlock_keep_work_branch(self):
        with mock.patch.object(auto, "merge_record_pr", side_effect=self.fake_merge):
            b1 = auto._write_lock_and_merge(self.series, {"holder": "A", "at": "t"}, "auto lock: A", "work",
                                            gh=self.gh, git=self.git_in_clone, wait=lambda s: None)
            b2 = auto._write_lock_and_merge(self.series, {"holder": None, "last_holder": "A"}, "auto unlock: A", "work",
                                            gh=self.gh, git=self.git_in_clone, wait=lambda s: None)
        # 作業ブランチ・コミット・未コミットの変更・未追跡ファイルはそのまま
        self.assertEqual(self.run_git("rev-parse", "--abbrev-ref", "HEAD").strip(), "work")
        self.assertEqual(self.run_git("rev-parse", "HEAD").strip(), self.work_head)
        self.assertEqual((self.clone / "README").read_text(), "uncommitted change\n")
        self.assertTrue((self.clone / "new_untracked.txt").exists())
        self.assertEqual((self.clone / "saved.txt").read_text(), "unmerged commit\n")
        # ロックはロック専用の別ブランチで、毎回違う名前（強制 push 不要）
        self.assertTrue(b1.startswith("lock/A-lock-") and b2.startswith("lock/A-unlock-") and b1 != b2)
        self.assertNotIn("work", (b1, b2))
        # origin の main には最後の内容（解除）が入り、作業ブランチの内容は入っていない
        self.run_git("fetch", "-q", "origin", "main")
        self.assertIn('"last_holder": "A"', self.run_git("show", "origin/main:series/x/production/lock.json"))
        self.assertNotIn("saved.txt", self.run_git("ls-tree", "--name-only", "origin/main"))
        # 一時的な作業ディレクトリは残らない
        self.assertEqual(len(self.run_git("worktree", "list").strip().splitlines()), 1)

    def test_failed_merge_leaves_work_branch(self):
        with mock.patch.object(auto, "merge_record_pr", side_effect=auto.AutoError("conflict")):
            with self.assertRaises(auto.AutoError):
                auto._write_lock_and_merge(self.series, {"holder": "B", "at": "t"}, "auto lock: B", "work",
                                           gh=self.gh, git=self.git_in_clone, wait=lambda s: None)
        self.assertEqual(self.run_git("rev-parse", "HEAD").strip(), self.work_head)
        self.assertEqual((self.clone / "README").read_text(), "uncommitted change\n")
