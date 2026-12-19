from __future__ import annotations

import datetime as dt
import json
import shutil
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from storyengine import budget, pipeline, publish
from storyengine.commit import rebuild_state
from storyengine.series import load_series
from tests.test_media import SERIES_SRC, ignore_after_first

APPROVED_SHA = "e267b707af45d97fc794af7f5fb19e5b110eeb312cf7a5526d0237060b4ae5fc"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "s"
        # 素材（media の動画・画像）は写さない。台帳・manifest・下書き・承認記録は写す
        # 第2話以降は実データでは登録済み。登録前の状態から試すため、第2話の登録と素材は写さず、履歴を作り直す
        shutil.copytree(SERIES_SRC, self.root,
                        ignore=ignore_after_first("drafts", "videos", "images", "covers", ".lock"))
        self.set_gate(None)  # 既定（従来どおり全投稿先）から始め、各テストで条件を明示する
        # 実データの公開暦・送信先チャンネルは写さない（暦なし・旧チャンネルの従来の動きから試す。暦は個別のテストで作る）
        (self.root / "production" / "publish_calendar.json").unlink(missing_ok=True)
        cp = self.root / "publish" / "config.json"
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        cfg["youtube"]["active_channel"] = "legacy"
        cp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        self.series = load_series(self.root)
        rebuild_state(self.series)
        # 実データの第2話の承認台帳（確認待ち・承認済み）も写さない（登録前の状態に合わせる）
        led = publish.load_ledger(self.series)
        [led["episodes"].pop(k) for k in [k for k in led["episodes"] if k != "1"]]
        publish.save_ledger(self.series, led)
        # 実データの有料承認（第2話 $0.70）は写さない。下書きの承認だけ残して、承認前の状態から試す
        ap = pipeline.load_approvals(self.series)
        for e in ap["episodes"].values():
            e.pop("paid", None)
        pipeline.approvals_path(self.series).write_text(json.dumps(ap, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def set_gate(self, platforms):
        p = self.root / "publish" / "config.json"
        c = json.loads(p.read_text(encoding="utf-8"))
        if platforms is None:
            c.pop("next_episode_gate", None)
        else:
            c["next_episode_gate"] = {"required_platforms": platforms}
        p.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")

    def stage(self, r, name):
        return next(x for x in r["stages"] if x["stage"] == name)


class TestPipelineStatus(Base):
    def test_status_makes_no_external_calls(self):
        with mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("通信してはいけない")):
            r = pipeline.status(self.series)
        self.assertEqual(r["episode"], 2)
        self.assertEqual(r["stopped_at"], "previous")  # 第1話は TikTok・X・note が未記録
        self.assertEqual(self.stage(r, "draft")["status"], "done")  # PR #7 の下書きは承認済みとして記録
        self.assertEqual(self.stage(r, "paid")["status"], "waiting")

    def test_gate_policy_does_not_rewrite_ledger(self):
        before = (self.root / "publish" / "ledger.json").read_text(encoding="utf-8")
        self.set_gate(["youtube", "instagram"])
        r = pipeline.status(self.series)
        self.assertEqual(self.stage(r, "previous")["status"], "done")
        self.assertEqual((self.root / "publish" / "ledger.json").read_text(encoding="utf-8"), before)
        self.set_gate(["youtube", "instagram", "tiktok"])
        self.assertEqual(self.stage(pipeline.status(self.series), "previous")["status"], "waiting")
        with self.assertRaises(publish.GateError):  # CLI の関門（commit・images）も同じ判定
            publish.assert_can_generate(self.series, 2)

    def test_changed_draft_needs_new_approval(self):
        p = pipeline.plan_path(self.series, 2)
        d = json.loads(p.read_text(encoding="utf-8"))
        d["logline"] = d["logline"] + "（変更）"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self.stage(pipeline.status(self.series), "draft")["status"], "waiting")

    def test_budget_unknown_or_exhausted_blocks(self):
        with mock.patch.object(budget, "summary", side_effect=budget.BudgetError("読めない")):
            self.assertEqual(self.stage(pipeline.status(self.series), "budget")["status"], "blocked")
        fake = {"month": "2026-12", "month_remaining_jpy": 0, "monthly_cap_jpy": 3000}
        with mock.patch.object(budget, "summary", return_value=fake):
            self.assertEqual(self.stage(pipeline.status(self.series), "budget")["status"], "blocked")


class TestPipelineRun(Base):
    def test_run_registers_then_stops_at_paid_and_is_idempotent(self):
        r = pipeline.run(self.series, 2)
        self.assertEqual((r["ran"], r["stopped_at"]), ([], "previous"))  # 関門があるうちは登録もしない
        self.set_gate(["youtube", "instagram"])
        r = pipeline.run(self.series, 2)
        self.assertEqual((r["ran"], r["stopped_at"]), (["register"], "paid"))
        r2 = pipeline.run(self.series, 2)
        self.assertEqual((r2["ran"], r2["stopped_at"]), ([], "paid"))  # 二重に登録しない
        st = pipeline.status(self.series)  # 既定は制作中の第2話
        self.assertEqual(st["episode"], 2)
        self.assertEqual(st["estimate"]["to_generate"], 5)  # 前カットを参照するカットも見積もりに入れる

    def test_paid_approval_below_estimate_blocks_and_runner_not_called(self):
        self.set_gate(["youtube", "instagram"])
        pipeline.approve_paid(self.series, 2, max_usd=0.01)
        called = []
        r = pipeline.run(self.series, 2, image_runner=lambda n: called.append(n))
        self.assertEqual(r["stopped_at"], "paid")
        self.assertEqual(called, [])

    def test_paid_approval_lets_runner_run_once(self):
        self.set_gate(["youtube", "instagram"])
        pipeline.approve_paid(self.series, 2, max_usd=1.0)
        called = []
        pipeline.run(self.series, 2, image_runner=lambda n: called.append(n))
        self.assertEqual(called, [2])


class TestPaidApprovalGuard(Base):
    def test_guard_refuses_over_approved_amount(self):
        from storyengine.cli import _paid_approval_guard
        _paid_approval_guard(self.series, 2, 0.1)  # 承認記録が無い話は従来どおり（予算の関門だけ）
        pipeline.approve_paid(self.series, 2, max_usd=0.20)
        _paid_approval_guard(self.series, 2, 0.19)
        with self.assertRaises(budget.BudgetError):
            _paid_approval_guard(self.series, 2, 0.21)


class TestSchedule(Base):
    def write(self, **kw):
        p = pipeline.schedule_path(self.series)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(dict({"enabled": True, "interval_days": 3, "last_started_at": None}, **kw)))

    def test_disabled_is_never_due(self):
        self.write(enabled=False)
        self.assertFalse(pipeline.schedule_due(self.series)["due"])

    def test_interval_across_month_boundary_and_no_double_start(self):
        self.write(last_started_at="2026-01-30T10:00:00+00:00")
        before = dt.datetime(2026, 2, 1, 21, tzinfo=dt.timezone.utc)  # 3日後の12時間前（余裕）より前
        self.assertFalse(pipeline.schedule_due(self.series, before)["due"])
        self.assertTrue(pipeline.schedule_due(self.series, dt.datetime(2026, 2, 2, 9, 55, tzinfo=dt.timezone.utc))["due"])  # 数分早い起動でも開始
        at = dt.datetime(2026, 2, 2, 10, tzinfo=dt.timezone.utc)
        self.assertTrue(pipeline.schedule_due(self.series, at)["due"])
        pipeline.mark_started(self.series, at)
        with self.assertRaises(pipeline.PipelineError):  # 同じ回の二重開始を防ぐ
            pipeline.mark_started(self.series, at)
        self.assertEqual(pipeline.schedule_due(self.series, at)["next_due_at"], "2026-02-05T10:00:00+00:00")
        self.assertFalse(pipeline.schedule_due(self.series, at + dt.timedelta(days=1))["due"])


class TestRecordWithoutLocalFile(Base):
    def test_missing_local_requires_exact_verified_sha(self):
        self.assertFalse(self.series.resolve("media/ep001/videos/ep001-post-24fa0afd687c3ea5.mp4").exists())
        with self.assertRaises(publish.GateError):  # 手元に無く、照合した sha256 も無い
            publish.record_post(self.series, 1, "tiktok", url="https://example.invalid/t")
        with self.assertRaises(publish.GateError):  # 不一致は受け付けない
            publish.record_post(self.series, 1, "tiktok", url="https://example.invalid/t", verified_sha="0" * 64)
        e = publish.record_post(self.series, 1, "tiktok", url="https://example.invalid/t", verified_sha=APPROVED_SHA,
                                verification="manual_declared_sha")
        self.assertEqual(e["posts"]["tiktok"]["verification"], "manual_declared_sha")
        self.assertEqual(e["status"], "approved")  # 全投稿先がそろうまで published にしない
        with self.assertRaises(publish.GateError):  # 二重記録の防止
            publish.record_post(self.series, 1, "tiktok", url="x", verified_sha=APPROVED_SHA)

    def test_instagram_result_log_records_without_local_file(self):
        from storyengine import instagram
        led = publish.load_ledger(self.series)
        led["episodes"]["1"]["posts"].pop("instagram")
        publish.save_ledger(self.series, led)
        rid = "ab" * 16
        good = {"episode": 1, "status": "published", "media_id": "m1", "permalink": "https://www.instagram.com/reel/X/",
                "video_sha256": APPROVED_SHA}
        log = self.tmp / "job.log"
        log.write_text("t " + f"{instagram.RESULT_PREFIX} {rid} {json.dumps(dict(good, video_sha256='f' * 64))}\n",
                       encoding="utf-8")
        with self.assertRaises(publish.GateError):  # 結果ログの sha256 が承認と違えば記録しない
            instagram.record_from_log(self.series, 1, log, rid)
        log.write_text("t " + f"{instagram.RESULT_PREFIX} {rid} {json.dumps(good)}\n", encoding="utf-8")
        e = instagram.record_from_log(self.series, 1, log, rid)
        self.assertEqual(e["posts"]["instagram"]["verification"], f"actions_result:{rid}")


class TestDoneFlagRefused(Base):
    def test_cli_refuses_done(self):
        from storyengine.cli import main
        with mock.patch("sys.argv", ["storyengine", "--series", str(self.root), "publish", "record", "--episode", "1",
                                     "--platform", "tiktok", "--url", "x", "--done"]):
            self.assertEqual(main(), 1)
        self.assertNotIn("tiktok", publish.load_ledger(self.series)["episodes"]["1"]["posts"])


class TestNextDraft(Base):
    def test_no_duplicate_next_episode(self):
        r = pipeline.next_draft(self.series, open_pr_titles=lambda: [], remote_branches=lambda: [])
        self.assertEqual((r["action"], r["episode"]), ("skip", 2))  # 前の話が関門を満たさない（全投稿先が既定）
        self.set_gate(["youtube", "instagram"])
        r = pipeline.next_draft(self.series, open_pr_titles=lambda: [], remote_branches=lambda: [])
        self.assertEqual(r["action"], "skip")  # plans/ep002.json が既にある
        pipeline.plan_path(self.series, 2).unlink()
        self.assertEqual(pipeline.next_draft(self.series, open_pr_titles=lambda: [], remote_branches=lambda: ["auto/ep002-draft"])["action"], "skip")

        def broken():
            raise OSError("network")
        self.assertEqual(pipeline.next_draft(self.series, open_pr_titles=lambda: [], remote_branches=broken)["action"], "skip")  # 不明なら作らない
        self.assertEqual(pipeline.next_draft(self.series, remote_branches=lambda: [],
                                             open_pr_titles=lambda: ["第2話 台本（承認待ち）"])["action"], "skip")
        r = pipeline.next_draft(self.series, open_pr_titles=lambda: [], remote_branches=lambda: ["auto/ep009-draft"])
        self.assertEqual((r["action"], r["episode"], r["branch"]), ("write_draft", 2, "auto/ep002-draft"))


class TestManualSheet(Base):
    def test_sheet_has_drive_link_and_texts(self):
        out = publish.manual_sheet(self.series, 1)
        t = out.read_text(encoding="utf-8")
        self.assertIn("https://drive.google.com/file/d/", t)
        self.assertIn("## tiktok（未投稿）", t)
        self.assertIn("publish record --episode 1 --platform tiktok", t)


if __name__ == "__main__":
    unittest.main()
