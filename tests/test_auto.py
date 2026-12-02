from __future__ import annotations

import json
import subprocess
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
        self.standing(monthly_cap_jpy=5000)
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
            self.assertEqual(d.call_count, 2)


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
        r = auto.next_action(self.series, remote_branches=lambda: [], open_pr_titles=lambda: [])
        self.assertEqual((r["action"], r["episode"]), ("manual", 2))   # 下書きあり・事前承認なし
        self.standing()
        r = auto.next_action(self.series, remote_branches=lambda: [], open_pr_titles=lambda: [])
        self.assertEqual((r["action"], r["episode"]), ("resume", 2))
