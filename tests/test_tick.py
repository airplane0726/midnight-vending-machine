"""Actions の定期処理（auto tick）と YouTube の予約公開（publishAt）。外部への送信はすべて偽物。"""
from __future__ import annotations

import datetime as dt
import json
from unittest import mock

from storyengine import auto, publish, tick, youtube
from tests.test_auto import AutoBase
from tests.test_pipeline import APPROVED_SHA

UTC = dt.timezone.utc
SLOT1 = dt.datetime(2026, 12, 6, 10, 0, tzinfo=UTC)   # 第1話 12/6 19:00 JST
SLOT1_S = "2026-12-06T10:00:00Z"


def at(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s)


class TickBase(AutoBase):
    """第1話: 承認済み・新チャンネルへ非公開アップロード済み・未公開（暦で個別承認された既存アップロード）。"""
    def setUp(self):
        super().setUp()
        self.standing(from_episode=3)
        cp = self.root / "publish" / "config.json"
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        cfg["youtube"]["active_channel"] = "midnight"
        cp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        self.set_gate(["youtube_midnight", "instagram"])
        cal = {"enabled": True, "first_episode": 1, "first_date": "2026-12-06", "interval_days": 3,
               "publish_time": "19:00", "lead_days": 3, "skip_platforms": {"1": ["instagram"]},
               "approved_existing": {"episodes": [1], "approved_by_user_at": "2026-12-04T00:00:00+00:00"}}
        auto.calendar_path(self.series).write_text(json.dumps(cal), encoding="utf-8")
        led = publish.load_ledger(self.series)
        e = led["episodes"]["1"]
        e["status"] = "approved"
        e["posts"] = {"instagram": {"at": "2026-12-02T00:00:00+00:00"}, "youtube": {"at": "2026-12-02T00:00:00+00:00",
                                                                                    "post_id": "OLD"}}
        e["uploads"] = {"youtube_midnight": {"video_id": "NEW1", "url": "https://youtube.com/shorts/NEW1",
                                             "privacy": "private", "post_sha256": APPROVED_SHA}}
        e["history"] = [h for h in e.get("history", []) if h.get("event") in ("approved", "review_requested")]
        publish.save_ledger(self.series, led)
        self.enable(True)
        self.notes: list[tuple[str, str]] = []
        self.sent: list[str] = []

    def enable(self, on: bool):
        auto.scheduler_path(self.series).write_text(json.dumps({"enabled": on}), encoding="utf-8")

    def fake_notify(self, kind, text, *, key, gh=None):
        self.notes.append((kind, key))

    def git(self, args):
        return ""   # 変更なしとして扱う（main への保存はしない）

    def run_tick(self, now, results, lock=None):
        """results: mode -> 結果（関数可）。送ったモードは self.sent に残る。"""
        def fake_dispatch(wf, n, sha16, mode, **kw):
            self.sent.append(mode)
            r = results.get(mode)
            r = r() if callable(r) else r
            return None if r is None else dict(r, _request_id="ab" * 16, _log="")
        with mock.patch.object(auto, "dispatch", side_effect=fake_dispatch), \
                mock.patch.object(tick, "notify", side_effect=self.fake_notify):
            acts = tick.plan(self.series, now, lock)
            return tick.execute(self.series, acts, now=now, git=self.git, wait=lambda s: None, lock=lock)


class TestPlan(TickBase):
    def test_disabled_is_idle_and_old_path_unchanged(self):
        self.enable(False)
        self.assertEqual(tick.plan(self.series, at("2026-12-05T00:00:00+00:00"))[0]["kind"], "idle")
        d = auto.publish_due(self.series, at("2026-12-06T10:30:00+00:00"))
        self.assertEqual(d["targets"], ["youtube_midnight"])   # 従来の公開経路はそのまま

    def test_schedule_before_slot_and_not_too_close(self):
        p = tick.plan(self.series, at("2026-12-05T00:00:00+00:00"))
        self.assertEqual([a["kind"] for a in p], ["schedule"])
        p = tick.plan(self.series, SLOT1 - dt.timedelta(minutes=10))   # 直前は予約しない（即時公開を防ぐ）
        self.assertNotIn("schedule", [a["kind"] for a in p])

    def test_claude_path_never_publishes_when_enabled(self):
        r = auto.next_action(self.series, remote_branches=lambda: [], open_pr_titles=lambda: [],
                             now=at("2026-12-06T10:30:00+00:00"))
        self.assertNotEqual(r["action"], "publish")


class TestSchedule(TickBase):
    def test_schedule_records_and_removes_from_publish_targets(self):
        out = self.run_tick(at("2026-12-05T00:00:00+00:00"),
                            {"schedule": {"status": "scheduled", "publish_at": SLOT1_S}})
        self.assertEqual(self.sent, ["schedule"])
        up = publish.load_ledger(self.series)["episodes"]["1"]["uploads"]["youtube_midnight"]
        self.assertEqual(up["publish_at"], SLOT1_S)
        self.assertNotIn("youtube_midnight", auto.publish_targets(self.series, 1))   # 二重公開しない
        self.assertNotIn("youtube_midnight", (publish.load_ledger(self.series)["episodes"]["1"].get("posts") or {}))
        self.assertFalse(out["stops"])
        # 次の実行は何もしない（予約時刻まで）
        self.sent.clear()
        self.run_tick(at("2026-12-05T01:00:00+00:00"), {})
        self.assertEqual(self.sent, [])

    def test_unknown_schedule_result_is_reconciled_not_resent(self):
        self.run_tick(at("2026-12-05T00:00:00+00:00"),
                      {"schedule": None, "status": {"status": "read", "privacy": "private", "publish_at": SLOT1_S}})
        self.assertEqual(self.sent, ["schedule", "status"])
        up = publish.load_ledger(self.series)["episodes"]["1"]["uploads"]["youtube_midnight"]
        self.assertEqual(up["publish_at"], SLOT1_S)

    def test_unknown_and_not_scheduled_stops(self):
        out = self.run_tick(at("2026-12-05T00:00:00+00:00"),
                            {"schedule": {"status": "no_result", "error": "x"},
                             "status": {"status": "read", "privacy": "private", "publish_at": None}})
        self.assertEqual(self.sent.count("schedule"), 1)
        self.assertTrue(out["stops"])
        self.assertEqual(self.notes[-1][0], "停止")

    def test_lock_held_skips_sending(self):
        lock = {"holder": "someone", "at": "2026-12-05T00:00:00+00:00"}
        self.run_tick(at("2026-12-05T00:30:00+00:00"), {}, lock=lock)
        self.assertEqual(self.sent, [])


class TestConfirm(TickBase):
    def scheduled(self):
        tick.record_schedule(self.series, 1, "youtube_midnight", publish_at=SLOT1_S, verification="test")

    def test_public_after_slot_is_recorded_once_and_post_steps_follow(self):
        self.scheduled()
        pub = {"status": "read", "privacy": "public", "video_id": "NEW1", "url": "https://youtube.com/shorts/NEW1"}
        self.run_tick(SLOT1 + dt.timedelta(minutes=7), {"status": pub})
        e = publish.load_ledger(self.series)["episodes"]["1"]
        self.assertEqual(e["posts"]["youtube_midnight"]["post_id"], "NEW1")
        self.assertIn(("公開完了", "published-1-youtube_midnight"), self.notes)
        self.assertEqual([h["event"] for h in e["history"]].count("scheduled"), 1)
        # 次の実行: 公開は記録済み。後処理だけが予定に入る（main 上の記録を読んでから送る）
        p = tick.plan(self.series, SLOT1 + dt.timedelta(minutes=37))
        self.assertEqual([a["kind"] for a in p], ["post"])

    def test_still_private_within_grace_waits_then_stops_without_resend(self):
        self.scheduled()
        priv = {"status": "read", "privacy": "private", "publish_at": SLOT1_S, "video_id": "NEW1"}
        out = self.run_tick(SLOT1 + dt.timedelta(minutes=10), {"status": priv})
        self.assertFalse(out["stops"])
        out = self.run_tick(SLOT1 + dt.timedelta(hours=1), {"status": priv})
        self.assertTrue(out["stops"])
        self.assertNotIn("publish", self.sent)        # 公開範囲を変えて送り直さない
        self.assertNotIn("youtube_midnight", publish.load_ledger(self.series)["episodes"]["1"].get("posts") or {})

    def test_status_unreadable_is_retried_limited(self):
        self.scheduled()
        self.run_tick(SLOT1 + dt.timedelta(minutes=10), {"status": None})
        self.assertEqual(self.sent.count("status"), tick.READ_RETRIES + 1)


class TestSameDayOtherPlatform(TickBase):
    def test_other_platform_of_same_episode_not_blocked_by_daily_limit(self):
        led = publish.load_ledger(self.series)
        e = led["episodes"]["1"]
        e["posts"].pop("instagram")
        e["posts"]["youtube_midnight"] = {"at": "2026-12-06T10:05:00+00:00", "post_id": "NEW1"}
        publish.save_ledger(self.series, led)
        cal = json.loads(auto.calendar_path(self.series).read_text())
        cal["skip_platforms"] = {}
        auto.calendar_path(self.series).write_text(json.dumps(cal))
        cp = self.root / "publish" / "config.json"
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        cfg.pop("instagram_backlog", None)   # 従来の経路（公開日時に Instagram も送る）
        cp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        d = auto.publish_due(self.series, at("2026-12-06T10:40:00+00:00"))
        self.assertEqual(d.get("targets"), ["instagram"])


class FakeClient:
    def __init__(self, privacy="private", publish_at=None, channel="UCm8qhXwyx3mC4whT5Sk3uDw"):
        self.st = {"privacyStatus": privacy, "embeddable": True}
        if publish_at:
            self.st["publishAt"] = publish_at
        self.channel, self.calls = channel, []

    def my_channel(self):
        return {"id": self.channel, "title": "t"}

    def video(self, vid):
        return {"id": vid, "snippet": {"channelId": self.channel}, "status": dict(self.st)}

    def set_publish_at(self, v, s):
        self.calls.append(s)
        self.st["publishAt"] = s.replace("Z", ".000Z")


class TestYouTubeSchedule(TickBase):
    def go(self, client, now):
        with mock.patch.object(youtube, "_sleep", lambda s: None):
            return youtube.schedule_publish(self.series, 1, expected_sha=APPROVED_SHA[:16], client=client,
                                            log=lambda s: None, channel="midnight", now=now)

    def test_sets_and_reads_back(self):
        c = FakeClient()
        r = self.go(c, at("2026-12-05T00:00:00+00:00"))
        self.assertEqual((r["status"], r["publish_at"], c.calls), ("scheduled", SLOT1_S, [SLOT1_S]))
        r = self.go(c, at("2026-12-05T01:00:00+00:00"))   # 同じ予約は送り直さない
        self.assertEqual((r["already"], len(c.calls)), (True, 1))

    def test_refuses_past_or_near_slot(self):
        for now in (SLOT1 - dt.timedelta(minutes=5), SLOT1 + dt.timedelta(hours=1)):
            c = FakeClient()
            with self.assertRaises(youtube.YouTubeError):
                self.go(c, now)
            self.assertEqual(c.calls, [])

    def test_refuses_public_other_schedule_or_wrong_sha(self):
        for c in (FakeClient(privacy="public"), FakeClient(publish_at="2026-12-07T10:00:00Z")):
            with self.assertRaises(youtube.YouTubeError):
                self.go(c, at("2026-12-05T00:00:00+00:00"))
            self.assertEqual(c.calls, [])
        with self.assertRaises(youtube.YouTubeError):
            youtube.schedule_publish(self.series, 1, expected_sha="0" * 16, client=FakeClient(), log=lambda s: None,
                                     channel="midnight", now=at("2026-12-05T00:00:00+00:00"))

    def test_publish_mode_refuses_scheduled_video(self):
        c = FakeClient(publish_at=SLOT1_S)
        c.make_public = lambda v: self.fail("公開に変えてはいけない")
        with self.assertRaises(youtube.YouTubeError):
            youtube.publish_uploaded(self.series, 1, expected_sha=APPROVED_SHA[:16], client=c, log=lambda s: None,
                                     channel="midnight")


class TestWorkflowStatic(TickBase):
    def test_tick_workflow_has_no_secrets_and_is_scheduled(self):
        from pathlib import Path
        y = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "auto-tick.yml").read_text(encoding="utf-8")
        self.assertNotIn("secrets.", y)                 # 認証情報は youtube-publish / instagram-publish にだけ渡る
        self.assertIn("cron:", y)
        self.assertIn("auto tick", y)
        self.assertIn("group: auto-tick", y)            # 同時に2本走らせない


class TestDispatchAndNotify(TickBase):
    def test_job_log_is_retried_until_ready(self):
        import subprocess
        tries = {"n": 0}

        def gh(args, input_text=None):
            p = args[-1] if args else ""
            if "dispatches" in " ".join(args):
                return ""
            if p.endswith("/runs?per_page=20"):
                rid = gh.rid
                return json.dumps({"workflow_runs": [{"id": 9, "status": "completed", "conclusion": "success",
                                                      "display_title": f"youtube schedule x {rid}"}]})
            if p.endswith("/jobs"):
                return json.dumps({"jobs": [{"id": 5}]})
            if p.endswith("/logs"):
                tries["n"] += 1
                if tries["n"] < 3:
                    raise subprocess.CalledProcessError(1, "gh", stderr="not ready")
                return f'YOUTUBE_RESULT {gh.rid} {{"status": "scheduled"}}'
            raise AssertionError(args)

        import secrets
        with mock.patch.object(secrets, "token_hex", return_value="r" * 32):
            gh.rid = "r" * 32
            r = auto.dispatch("youtube-publish", 2, "a" * 16, "schedule", gh=gh, wait=lambda s: None, channel="midnight")
        self.assertEqual(r["status"], "scheduled")
        self.assertEqual(tries["n"], 3)

    def test_notify_uses_created_issue_and_dedups(self):
        posted = []

        def gh(args, input_text=None):
            s = " ".join(args)
            if s.startswith("repos/{owner}/{repo}/issues?state=open"):
                return "[]"                                   # 一覧への反映が遅れても作った Issue を使う
            if s.startswith("-X POST repos/{owner}/{repo}/issues -f"):
                return json.dumps({"number": 91, "title": tick.ISSUE_TITLE})
            if "/issues/91/comments?" in s:
                return json.dumps([{"body": c} for c in posted])
            if s.startswith("-X POST repos/{owner}/{repo}/issues/91/comments"):
                posted.append(args[-1])
                return "{}"
            raise AssertionError(args)

        tick.notify("停止", "テスト", key="k1", gh=gh)
        tick.notify("停止", "テスト", key="k1", gh=gh)
        self.assertEqual(len(posted), 1)
        self.assertIn("<!-- tick:k1 -->", posted[0])

    def test_notify_failure_does_not_raise(self):
        def gh(args, input_text=None):
            raise RuntimeError("down")
        tick.notify("停止", "テスト", key="k2", gh=gh)   # 例外を外に出さない


class TestSyncAndGuards(TickBase):
    def set_scheduled(self, posted=False):
        led = publish.load_ledger(self.series)
        e = led["episodes"]["1"]
        e["uploads"]["youtube_midnight"]["publish_at"] = SLOT1_S
        if posted:
            e["posts"]["youtube_midnight"] = {"at": SLOT1_S}
        publish.save_ledger(self.series, led)
        return led

    def test_scheduled_unconfirmed_only_after_time_and_until_posted(self):
        self.set_scheduled()
        self.assertIsNone(auto.scheduled_unconfirmed(self.series, 1, SLOT1 - dt.timedelta(minutes=1)))
        self.assertEqual(auto.scheduled_unconfirmed(self.series, 1, SLOT1 + dt.timedelta(minutes=1)), "youtube_midnight")
        self.set_scheduled(posted=True)
        self.assertIsNone(auto.scheduled_unconfirmed(self.series, 1, SLOT1 + dt.timedelta(minutes=1)))
        self.enable(False)
        self.assertIsNone(auto.scheduled_unconfirmed(self.series, 1, SLOT1 + dt.timedelta(minutes=1)))

    def _sync(self, posted_after: int):
        """posted_after 回目の確認で main に記録が入る。起動した tick の数を返す。"""
        led = json.loads(json.dumps(publish.load_ledger(self.series)))
        state = {"checks": 0, "dispatched": 0}

        def git(args):
            if args[0] == "show":
                state["checks"] += 1
                d = json.loads(json.dumps(led))
                if state["checks"] >= posted_after:
                    d["episodes"]["1"].setdefault("posts", {})["youtube_midnight"] = {"at": SLOT1_S}
                return json.dumps(d)
            if args[0] == "rev-parse":
                return str(self.root) + "\n"
            return ""

        rids = []

        def gh(args, input_text=None):
            if "dispatches" in " ".join(args):
                state["dispatched"] += 1
                rids.append(args[-1].split("=", 1)[1])
                return ""
            if not rids:
                return json.dumps({"workflow_runs": []})
            return json.dumps({"workflow_runs": [{"id": 1, "status": "completed", "conclusion": "success",
                                                  "display_title": f"auto tick workflow_dispatch {rids[-1]}"}]})
        r = tick.sync_tick(self.series, 1, "youtube_midnight", gh=gh, git=git, wait=lambda s: None)
        return r, state["dispatched"]

    def test_sync_tick_stops_when_recorded_and_is_bounded(self):
        r, d = self._sync(posted_after=1)          # すでに記録済みなら起動しない
        self.assertTrue(r["posted"]); self.assertEqual(d, 0)
        r, d = self._sync(posted_after=2)          # 1回起動して記録を確認
        self.assertTrue(r["posted"]); self.assertEqual(d, 1)
        r, d = self._sync(posted_after=99)         # 記録されなければ上限回数で止める
        self.assertFalse(r["posted"]); self.assertEqual(d, tick.SYNC_ATTEMPTS)

    def test_cli_refuses_publish_and_post_publish_while_scheduler_enabled(self):
        from storyengine import cli
        for a in ("publish", "post-publish"):
            with mock.patch.object(auto, "publish_episode", side_effect=AssertionError), \
                    mock.patch.object(auto, "post_publish", side_effect=AssertionError):
                rc = cli.main(["--series", str(self.root), "auto", a, "--episode", "1"])
            self.assertEqual(rc, 2)

    def test_notify_failure_becomes_a_stop(self):
        self.set_scheduled(posted=False)
        tick.NOTIFY_FAILURES.clear()
        with mock.patch.object(tick, "_notify", side_effect=RuntimeError("down")):
            res = tick.execute(self.series, [{"kind": "alert", "key": "x", "text": "テスト"}],
                               now=SLOT1, git=self.git, wait=lambda s: None, lock=None)
        self.assertTrue(any("通知に失敗" in s for s in res["stops"]))


class TestJobLogEscape(TickBase):
    def test_retries_with_allow_escape_sequences(self):
        import subprocess
        calls = []

        def gh(args, input_text=None):
            calls.append(list(args))
            if "--allow-escape-sequences" not in args:
                raise subprocess.CalledProcessError(1, "gh", stderr="the response contains terminal escape sequences; "
                                                                   "pass --allow-escape-sequences to output it anyway")
            return "\x1b[36mlog\x1b[0m"
        self.assertIn("log", auto._job_log(gh, 5, lambda s: None))
        self.assertEqual(len(calls), 2)


class TestSyncGuards(TickBase):
    def _git(self, entry):
        def git(args):
            if args[0] == "show":
                return json.dumps({"episodes": {"1": entry}})
            if args[0] == "rev-parse":
                return str(self.root) + "\n"
            return ""
        return git

    def test_waits_for_running_tick_instead_of_dispatching(self):
        state = {"checks": 0, "dispatched": 0}
        entry = {"uploads": {"youtube_midnight": {"video_id": "NEW1"}}}

        def git(args):
            if args[0] == "show":
                state["checks"] += 1
                e = dict(entry)
                if state["checks"] >= 2:
                    e["posts"] = {"youtube_midnight": {"post_id": "NEW1"}}
                return json.dumps({"episodes": {"1": e}})
            return str(self.root) + "\n" if args[0] == "rev-parse" else ""

        calls = {"n": 0}

        def gh2(args, input_text=None):
            if "dispatches" in " ".join(args):
                state["dispatched"] += 1
                return ""
            calls["n"] += 1
            st = "in_progress" if calls["n"] == 1 else "completed"
            return json.dumps({"workflow_runs": [{"id": 77, "status": st, "display_title": "auto tick schedule"}]})
        r = tick.sync_tick(self.series, 1, "youtube_midnight", gh=gh2, git=git, wait=lambda s: None, video_id="NEW1")
        self.assertTrue(r["posted"])
        self.assertEqual(state["dispatched"], 0)          # 動いている tick を待ち、新しく起動しない
        self.assertTrue(r["attempts"][0]["waited_existing"])

    def test_already_posted_does_nothing_and_video_mismatch_stops(self):
        def gh(args, input_text=None):
            raise AssertionError("起動しない")
        ok = {"posts": {"youtube_midnight": {"post_id": "NEW1"}}}
        r = tick.sync_tick(self.series, 1, "youtube_midnight", gh=gh, git=self._git(ok), wait=lambda s: None, video_id="NEW1")
        self.assertEqual(r, {"posted": True, "attempts": []})
        with self.assertRaises(tick.TickError):
            tick.sync_tick(self.series, 1, "youtube_midnight", gh=gh, git=self._git(ok), wait=lambda s: None, video_id="OTHER")


class TestInstagramBacklog(TickBase):
    """2026-12-11: Instagram は公開日時に送らず、決めた時刻に接続を読み、使えれば古い順に1本だけ送る。"""
    def setUp(self):
        super().setUp()
        led = publish.load_ledger(self.series)
        e = led["episodes"]["1"]
        e["posts"].pop("instagram")
        e["posts"]["youtube_midnight"] = {"at": "2026-12-06T10:05:00+00:00", "post_id": "NEW1"}
        publish.save_ledger(self.series, led)
        cal = json.loads(auto.calendar_path(self.series).read_text())
        cal["skip_platforms"] = {}
        auto.calendar_path(self.series).write_text(json.dumps(cal))
        cp = self.root / "publish" / "config.json"
        cfg = json.loads(cp.read_text(encoding="utf-8"))
        cfg["instagram_backlog"] = {"enabled": True, "username": "moyrr_s", "check_hours_jst": [20]}
        cp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        p = mock.patch.object(auto, "post_publish_due", return_value=[])   # 後処理はこのテストの対象外
        p.start()
        self.addCleanup(p.stop)

    def test_publish_due_no_longer_waits_for_instagram(self):
        self.assertIsNone(auto.publish_due(self.series, at("2026-12-06T10:40:00+00:00")))
        self.assertEqual(auto.ig_backlog(self.series), [1])

    def test_check_only_at_configured_hours(self):
        self.assertNotIn("ig_check", [a["kind"] for a in tick.plan(self.series, at("2026-12-06T10:40:00+00:00"))])
        p = tick.plan(self.series, at("2026-12-06T11:07:00+00:00"))   # 20:07 JST
        self.assertEqual([a for a in p if a["kind"] == "ig_check"][0]["episode"], 1)

    def test_blocked_sends_nothing_and_does_not_notify(self):
        r = self.run_tick(at("2026-12-06T11:07:00+00:00"), {"inspect": {"status": "error", "error": "API access blocked."}})
        self.assertEqual(self.sent, ["inspect"])
        self.assertEqual(self.notes, [])
        self.assertIn("まだ使えない", " ".join(r["done"]))

    def test_wrong_account_stops(self):
        self.run_tick(at("2026-12-06T11:07:00+00:00"), {"inspect": {"status": "inspected", "username": "other"}})
        self.assertEqual(self.sent, ["inspect"])
        self.assertEqual(self.notes[0][0], "停止")

    def test_recovered_notifies_and_posts_oldest_once(self):
        with mock.patch.object(auto, "publish_episode", return_value={"instagram": {"url": "https://ig/r/1"}}) as pe:
            self.run_tick(at("2026-12-06T11:07:00+00:00"), {"inspect": {"status": "inspected", "username": "moyrr_s"}})
        pe.assert_called_once()
        self.assertEqual(pe.call_args.args[1], 1)
        self.assertEqual(pe.call_args.kwargs["targets"], ["instagram"])
        self.assertEqual([k for k, _ in self.notes], ["Instagram復旧", "公開完了"])

    def test_instagram_failure_does_not_stop_other_work(self):
        def boom():
            raise auto.AutoError("接続できない")
        r = self.run_tick(at("2026-12-06T11:07:00+00:00"), {"inspect": boom})
        self.assertIn("他の処理は継続", " ".join(r["done"]))
        self.assertEqual(r.get("stops") or [], [])
        self.assertEqual(self.notes[0][0], "停止")
