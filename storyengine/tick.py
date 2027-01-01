"""Actions の定期処理（auto tick）。Claude を起動せずに、決まった手順だけを行う。

1回の実行でするのは、台帳（承認台帳 publish/ledger.json）と暦（production/publish_calendar.json）から
今やるべき定型の工程を決め（plan）、その工程だけを既存のワークフロー（youtube-publish・instagram-publish）で行い、
結果を台帳に記録して main に保存すること（execute）。

- 予約（schedule）: 承認済み・非公開アップロード済みの動画に、YouTube の予約公開（status.publishAt）を公開日時で設定する。
  公開そのものは YouTube が行うので、この処理が公開時刻ちょうどに動かなくても公開は遅れない。
- 確認（confirm）: 予約時刻を過ぎた動画を読み、public なら「公開済み」として記録する（予約済みと公開済みは別の記録）。
- アップロード（upload）: 承認済みでまだ送っていない話を、公開日の数日前から非公開でアップロードする（再アップロードしない）。
- 公開（publish）: 予約できない投稿先（Instagram など）と、予約が使えなかった YouTube を、公開日時の後に既存の手順で公開する。
- 後処理（post）: 再生リストへの追加・旧チャンネルの非公開（既存の auto.post_publish。失敗しても公開は失敗扱いにしない）。
- 通知: 「公開完了」「停止」だけを GitHub の Issue へ書く（GitHub の通知でスマホ・メールに届く）。同じ内容は1日1回まで。

止まる条件（停止として通知し、再送しない）: 結果不明で照合しても状態が分からない、予約時刻を過ぎても公開されない、
ゲート（承認・sha256・チャンネル）に合わない、main への保存ができない。
有料の処理（生成）はしない。共有ロックは取らない（持ち主のいるロックがある間は、送信を伴う工程を見送る）。
"""
from __future__ import annotations

import datetime as _dt
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from . import auto, publish
from .series import Series

CONFIRM_GRACE = _dt.timedelta(minutes=45)   # 予約時刻からこの時間を過ぎても public でなければ停止
UPLOAD_AHEAD = _dt.timedelta(days=3)        # 公開日のこの日数前から非公開アップロードする
ALERT_AHEAD = _dt.timedelta(hours=24)       # 公開日時まで24時間を切っても未完成なら知らせる
LOCK_STALE = _dt.timedelta(hours=6)         # これより長く保持されたロックは知らせる（外さない）
ISSUE_TITLE = "自動公開の通知（auto tick）"
READ_RETRIES = 2                            # 読み取り（status）だけは結果が取れなければ間を空けて再試行


class TickError(RuntimeError):
    pass


def _parse(v: str | None) -> _dt.datetime | None:
    return _dt.datetime.fromisoformat(v.replace("Z", "+00:00")) if v else None


def _ctx(series: Series) -> tuple[str, str]:
    from . import youtube
    ch = auto.active_channel(series)
    return ch, youtube.channel_cfg(series, ch)["ledger_platform"]


def plan(series: Series, now: _dt.datetime | None = None, lock: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """今やるべき工程（読み取りだけ）。外部への送信・記録はしない。"""
    from . import budget, exceptions, youtube
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if not auto.scheduler_enabled(series):
        return [{"kind": "idle", "reason": "production/scheduler.json が無効（従来の公開経路）"}]
    work = budget.work_of(budget.load()[0], series.id)
    if exceptions.is_paused(work):
        return [{"kind": "idle", "reason": f"{work} は利用者の「停止」中"}]
    ch, ypf = _ctx(series)
    led = publish.load_ledger(series)["episodes"]
    acts: list[dict[str, Any]] = []
    if lock and lock.get("at") and now - _parse(lock["at"]) > LOCK_STALE:
        acts.append({"kind": "alert", "key": f"lock-{lock.get('holder')}-{now.date()}",
                     "text": f"共有ロックが {lock.get('holder')} に {lock.get('at')} から保持されたまま（外していない）。"
                             "持ち主の処理が終わっているか確認が必要"})
    for k in sorted(led, key=int):
        n, e = int(k), led[k]
        slot = auto.slot_at(series, n)
        if slot is None:
            continue
        up = (e.get("uploads") or {}).get(ypf)
        post = (e.get("posts") or {}).get(ypf)
        approved = e.get("status") in ("approved", "published")
        allowed = auto.publish_allowed(series, n)[0]
        if post:
            continue
        if up and up.get("publish_at"):
            if now >= _parse(up["publish_at"]):
                acts.append({"kind": "confirm", "episode": n})
            continue
        if not (approved and allowed) or n in publish.held_episodes(series):   # 公開保留中の話は送らない
            continue
        lead = slot - now
        if up and _dt.timedelta(seconds=youtube.SCHEDULE_MIN_LEAD) <= lead <= _dt.timedelta(days=youtube.SCHEDULE_MAX_AHEAD_DAYS):
            from . import ig_first   # Instagram 先行: Buffer の実予約を照合するまで YouTube の公開予約は出さない（非公開の下準備は可）
            if ig_first.applies(series.root, "midnight", n):
                ok, why = ig_first.receipt_check(series.root, "midnight", n, slot)
                if not ok:
                    if why != "保留":
                        acts.append(ig_first.gate_note(n, why, "自販機", now))
                    continue
            acts.append({"kind": "schedule", "episode": n, "slot": slot.isoformat()})
        elif not up and ypf in auto.publish_targets(series, n) and _dt.timedelta(minutes=30) < lead <= UPLOAD_AHEAD:
            acts.append({"kind": "upload", "episode": n})
    # 次に公開する話が、公開日時が近いのに完成していない（Claude の制作が止まっている可能性）
    for n in _next_unfinished(series, led):
        slot = auto.slot_at(series, n)
        if slot and slot - now <= ALERT_AHEAD:
            acts.append({"kind": "alert", "key": f"unfinished-{n}-{now.astimezone(auto.JST).date()}",
                         "text": f"第{n}話は公開日時 {slot.isoformat()} の24時間前を過ぎても完成していない"
                                 "（承認済みの投稿版がない）。この回は公開しない"})
    pd = auto.publish_due(series, now)
    if pd and not pd.get("blocked"):
        acts.append({"kind": "publish", "episode": pd["episode"], "targets": pd["targets"]})
    for n in auto.post_publish_due(series, now):
        acts.append({"kind": "post", "episode": n})
    # Instagram の未投稿分（YouTube 公開済み）: 決めた時刻にだけ接続を読み（GET）、使えれば古い順に1本送る
    if auto.ig_backlog_enabled(series):
        cfg = auto.ig_backlog_cfg(series)
        jst = now.astimezone(auto.JST)
        hours = cfg.get("check_hours_jst") or [8, 12, 16, 20, 23]
        backlog = auto.ig_backlog(series)
        if backlog and jst.hour in hours and jst.minute < 30:
            acts.append({"kind": "ig_check", "episode": backlog[0], "backlog": backlog})
    return acts


def _next_unfinished(series: Series, led: dict[str, Any]) -> list[int]:
    """暦の上で次に公開する未完成の話（1つ）。"""
    from .state import load_episodes
    eps = {e["episode_number"] for e in load_episodes(series)} | {int(k) for k in led}
    held = publish.held_episodes(series)
    n = 1
    while True:
        e = led.get(str(n)) or {}
        if n not in held and e.get("status") not in ("approved", "published") and auto.slot_at(series, n):
            return [n] if n >= 1 else []
        if n > max(eps, default=0) + 1:
            return []
        n += 1


# ---------------- 実行 ----------------
def _gh(args: list[str], input_text: str | None = None) -> str:
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=True, timeout=120,
                          input=input_text).stdout


def _git(args: list[str]) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True, timeout=120).stdout


def persist(series: Series | None, message: str, *, git=_git, path: Path | None = None) -> bool:
    """台帳の変更を main に保存する（直接 push。押し負けたら取り直して載せ直す。最大3回）。"""
    rel = str(path or publish.ledger_path(series))
    if not git(["status", "--porcelain", "--", rel]).strip():
        return False
    git(["add", "--", rel])
    git(["commit", "-q", "-m", message])
    for i in range(3):
        try:
            git(["push", "-q", "origin", "HEAD:main"])
            return True
        except subprocess.CalledProcessError:
            git(["fetch", "-q", "origin", "main"])
            try:
                git(["rebase", "-q", "origin/main"])
            except subprocess.CalledProcessError:
                git(["rebase", "--abort"])
                raise TickError("main への保存で台帳が競合した（記録は Actions のログにだけある）")
    raise TickError("main への保存（push）が3回失敗した")


NOTIFY_FAILURES: list[str] = []


def notify(kind: str, text: str, *, key: str, gh=_gh) -> bool:
    """Issue「自動公開の通知」にコメントする（無ければ作る）。同じ key のコメントがあれば書かない。
    失敗は握りつぶさない: NOTIFY_FAILURES に残し、標準エラー・ジョブの概要（GITHUB_STEP_SUMMARY）に書き、
    tick の stops に入れてジョブを失敗にする（GitHub の失敗メールと Actions の履歴に残る）。"""
    try:
        _notify(kind, text, key=key, gh=gh)
        return True
    except Exception as ex:  # noqa: BLE001
        msg = f"通知に失敗: [{kind}] {text[:300]} ({type(ex).__name__}: {str(ex)[:200]})"
        NOTIFY_FAILURES.append(msg)
        print(msg, file=sys.stderr)
        import os
        summ = os.environ.get("GITHUB_STEP_SUMMARY")
        if summ:
            try:
                with open(summ, "a", encoding="utf-8") as f:
                    f.write(f"- {msg}\n")
            except OSError:
                pass
        return False


def notify_test(gh=_gh) -> bool:
    """投稿・課金なしの通知テスト（Issue にコメントを1件書くだけ）。"""
    now = _dt.datetime.now(_dt.timezone.utc).astimezone(auto.JST)
    return notify("通知テスト", f"投稿・課金なしの通知テストです（{now:%Y-%m-%d %H:%M} JST）。iPhone に届いたか確認してください。",
                  key=f"test-{now:%Y%m%d%H%M%S}", gh=gh)


def _notify(kind: str, text: str, *, key: str, gh=_gh) -> None:
    issues = json.loads(gh(["repos/{owner}/{repo}/issues?state=open&per_page=50"]))
    issue = next((i for i in issues if i.get("title") == ISSUE_TITLE and not i.get("pull_request")), None)
    mark = f"<!-- tick:{key} -->"
    body = f"**{kind}**: {text}\n\n{mark}"
    if not issue:
        issue = json.loads(gh(["-X", "POST", "repos/{owner}/{repo}/issues", "-f", f"title={ISSUE_TITLE}", "-f",
                               "body=Actions の定期処理（auto tick）からの通知（公開完了・停止）。この Issue は閉じないでください。"]))
    comments = json.loads(gh([f"repos/{{owner}}/{{repo}}/issues/{issue['number']}/comments?per_page=100"]))
    if any(mark in (c.get("body") or "") for c in comments):
        return
    gh(["-X", "POST", f"repos/{{owner}}/{{repo}}/issues/{issue['number']}/comments", "-f", f"body={body}"])


def record_schedule(series: Series, n: int, platform: str, *, publish_at: str, verification: str) -> None:
    """予約公開を設定したことを記録する（公開済みとは別）。"""
    from .storage import exclusive_lock
    with exclusive_lock(series.root / "publish" / ".ledger.lock"):
        led = publish.load_ledger(series)
        e = led["episodes"][str(n)]
        up = e["uploads"][platform]
        if up.get("publish_at") and up["publish_at"] != publish_at:
            raise TickError(f"第{n}話はすでに別の予約日時 {up['publish_at']} で記録されている")
        up["publish_at"] = publish_at
        up["scheduled_verification"] = verification
        e.setdefault("history", []).append({"at": auto._now(), "event": "scheduled", "platform": platform,
                                            "publish_at": publish_at, "verification": verification})
        publish.save_ledger(series, led)


def _read_status(series: Series, n: int, sha16: str, ch: str, *, gh, wait, polls) -> dict[str, Any] | None:
    for i in range(READ_RETRIES + 1):
        if i:
            wait(60)
        r = auto.dispatch("youtube-publish", n, sha16, "status", gh=gh, wait=wait, polls=polls, channel=ch)
        if r and r.get("status") == "read":
            return r
    return None


def execute(series: Series, acts: list[dict[str, Any]], *, now: _dt.datetime | None = None, gh=_gh, git=_git,
            wait: Callable[[float], None] = time.sleep, polls: int = 90,
            lock: dict[str, Any] | None = None) -> dict[str, Any]:
    from . import youtube
    now = now or _dt.datetime.now(_dt.timezone.utc)
    ch, ypf = _ctx(series)
    NOTIFY_FAILURES.clear()
    done: list[str] = []
    stops: list[str] = []
    locked = bool(lock)

    def stop(text: str, key: str) -> None:
        stops.append(text)
        notify("停止", text, key=key, gh=gh)

    for a in acts:
        k, n = a["kind"], a.get("episode")
        try:
            if k == "idle":
                done.append(a["reason"])
                continue
            if k == "alert":
                notify("停止", a["text"], key=a["key"], gh=gh)
                stops.append(a["text"])
                continue
            e = publish.load_ledger(series)["episodes"][str(n)]
            sha16 = e["approved"]["post_sha256"][:16]
            if k == "confirm":
                up = e["uploads"][ypf]
                r = _read_status(series, n, sha16, ch, gh=gh, wait=wait, polls=polls)
                if r is None:
                    if now > _parse(up["publish_at"]) + CONFIRM_GRACE:
                        stop(f"第{n}話の公開状態を読めない（予約 {up['publish_at']}）。次回の実行で読み直す", f"read-{n}-{now.date()}")
                    continue
                if r.get("privacy") == "public":
                    publish.record_post(series, n, ypf, url=r["url"], post_id=r["video_id"],
                                        verified_sha=e["approved"]["post_sha256"],
                                        verification=f"scheduled_publish:{r['_request_id']}")
                    publish.record_event(series, n, "published_by_schedule", platform=ypf, publish_at=up["publish_at"],
                                         request_id=r["_request_id"])
                    persist(series, f"tick: 第{n}話 YouTube 予約公開を確認・記録", git=git)
                    done.append(f"第{n}話 公開を確認 {r['url']}")
                    notify("公開完了", f"第{n}話 {r['url']}（予約 {up['publish_at']}、YouTube で public を確認）",
                           key=f"published-{n}-{ypf}", gh=gh)
                elif now > _parse(up["publish_at"]) + CONFIRM_GRACE:
                    stop(f"第{n}話は予約時刻 {up['publish_at']} を過ぎても public でない（現在 {r.get('privacy')}、"
                         f"publishAt {r.get('publish_at')}）。再送・変更はしていない", f"notpublic-{n}-{now.date()}")
                continue
            if locked:
                done.append(f"第{n}話 {k}: 共有ロックが {lock.get('holder')} に保持中のため見送り")
                continue
            if k == "schedule":
                r = auto.dispatch("youtube-publish", n, sha16, "schedule", gh=gh, wait=wait, polls=polls, channel=ch)
                if r and r.get("status") == "scheduled":
                    record_schedule(series, n, ypf, publish_at=r["publish_at"], verification=f"actions_result:{r['_request_id']}")
                else:
                    # 結果不明・エラー: 送り直さず、実際の状態を読んで照合する
                    s2 = _read_status(series, n, sha16, ch, gh=gh, wait=wait, polls=polls)
                    want = auto.slot_at(series, n).astimezone(_dt.timezone.utc)
                    if s2 and s2.get("privacy") == "private" and _parse(s2.get("publish_at")) == want:
                        record_schedule(series, n, ypf, publish_at=s2["publish_at"], verification=f"status:{s2['_request_id']}")
                    else:
                        stop(f"第{n}話の予約公開を設定できない（{(r or {}).get('error') or (r or {}).get('status') or '結果不明'}）。"
                             f"実際の状態: {s2 and {x: s2.get(x) for x in ('privacy', 'publish_at')}}", f"schedule-{n}-{now.date()}")
                        continue
                persist(series, f"tick: 第{n}話 YouTube 予約公開を設定（{a['slot']}）", git=git)
                done.append(f"第{n}話 予約公開を設定 {a['slot']}")
            elif k == "upload":
                r = auto.dispatch("youtube-publish", n, sha16, "upload", gh=gh, wait=wait, polls=polls, channel=ch)
                if r and r.get("status") == "uploaded_private":
                    tmp = series.root / "production" / f".tick-{r['_request_id']}.log"
                    tmp.write_text(r["_log"], encoding="utf-8")
                    try:
                        youtube.record_from_log(series, n, tmp, r["_request_id"], channel=ch)
                    finally:
                        tmp.unlink(missing_ok=True)
                    persist(series, f"tick: 第{n}話 非公開アップロードを記録", git=git)
                    done.append(f"第{n}話 非公開でアップロード {r.get('url')}")
                else:
                    stop(f"第{n}話の非公開アップロードの結果が分からない（{(r or {}).get('error') or (r or {}).get('status') or '結果不明'}）。"
                         "再送しない。find で照合してから記録が必要", f"upload-{n}")
            elif k == "publish":
                out = auto.publish_episode(series, n, gh=gh, wait=wait, polls=polls, targets=a["targets"])
                persist(series, f"tick: 第{n}話 公開の記録（{', '.join(out)}）", git=git)
                done.append(f"第{n}話 公開 {out}")
                ok = {p: v for p, v in out.items() if not v.get("manual")}
                if ok:
                    notify("公開完了", f"第{n}話 " + " / ".join(f"{p}: {v.get('url')}" for p, v in ok.items()),
                           key=f"published-{n}-{'-'.join(sorted(ok))}", gh=gh)
                for p, v in out.items():
                    if v.get("manual"):
                        notify("手動投稿へ切替", f"第{n}話 {p} の自動投稿は失敗（{v.get('error')}）。自動の再送は止めた。"
                               f"プロフィールで未投稿を確かめてから手動で投稿し、リール URL を Claude に送ってください"
                               f"（publish/ep{n:03d}/instagram.md の投稿文と承認済みの投稿版を使う）",
                               key=f"manual-{n}-{p}", gh=gh)
            elif k == "ig_check":   # Instagram の失敗は YouTube・他作品を止めない（中で受け止めて通知だけ）
                done.append(ig_check_safe(series, n, sha16, a.get("backlog") or [n], now=now, gh=gh, git=git, wait=wait,
                                     polls=polls, stop=stop))
            elif k == "post":
                out = auto.post_publish(series, n, gh=gh, wait=wait, polls=polls, now=now)
                persist(series, f"tick: 第{n}話 公開の後処理の記録", git=git)
                bad = {s: v for s, v in out["steps"].items() if v["status"] == "failed"}
                done.append(f"第{n}話 後処理 {out['steps']}")
                if bad:
                    notify("停止", f"第{n}話の後処理の失敗（公開は完了。{auto.POST_RETRY_HOURS} 時間後に1回だけ再試行）: "
                           + json.dumps(bad, ensure_ascii=False)[:500], key=f"post-{n}-{now.date()}", gh=gh)
        except (auto.AutoError, publish.PublishError, TickError, youtube.YouTubeError) as ex:
            stop(f"第{n}話 {k}: {ex}", f"err-{k}-{n}-{now.date()}")
        except subprocess.CalledProcessError as ex:
            stop(f"第{n}話 {k}: GitHub の操作に失敗（{(ex.stderr or '')[:200]}）", f"gh-{k}-{n}-{now.date()}")
    stops.extend(NOTIFY_FAILURES)
    return {"done": done, "stops": stops}


def ig_check_safe(series: Series, n: int, sha16: str, backlog: list[int], *, now, gh, git, wait, polls, stop) -> str:
    try:
        return ig_check(series, n, sha16, backlog, now=now, gh=gh, git=git, wait=wait, polls=polls, stop=stop)
    except Exception as ex:  # noqa: BLE001  接続・送信のどの失敗も、この実行の他の処理を止めない。再送しない
        notify("停止", f"自販機 第{n}話 Instagram（未投稿分）: {str(ex)[:300]}（再送しない。次の確認時刻に投稿一覧を照合）",
               key=f"ig-backlog-err-{n}-{now.astimezone(auto.JST).date()}", gh=gh)
        return f"第{n}話 Instagram は失敗（他の処理は継続）: {str(ex)[:160]}"


def ig_check(series: Series, n: int, sha16: str, backlog: list[int], *, now, gh, git, wait, polls, stop) -> str:
    """Instagram の接続を GET で読み、使えれば（ユーザー名一致）復旧を知らせて、未投稿の一番古い話を1本だけ送る。
    使えなければ何も送らない（通知もしない。次の確認時刻にまた読む）。"""
    want = auto.ig_backlog_cfg(series).get("username")
    r = auto.dispatch("instagram-publish", n, sha16, "inspect", gh=gh, wait=wait, polls=polls)
    if not r or r.get("status") != "inspected":
        return f"Instagram はまだ使えない（{((r or {}).get('error') or '結果なし')[:160]}）。未投稿 {backlog}"
    if want and r.get("username") != want:
        stop(f"Instagram の接続先が @{r.get('username')}（期待 @{want}）。送らない", f"ig-user-{now.date()}")
        return "Instagram の接続先が違うため送らない"
    notify("Instagram復旧", f"自販機の Instagram @{r.get('username')} が API で使える状態に戻った。未投稿 {backlog} を古い順に1本ずつ送る"
           "（ログインできるかはアプリで確かめてください）", key=f"ig-recovered-{now.astimezone(auto.JST).date()}", gh=gh)
    out = auto.publish_episode(series, n, gh=gh, wait=wait, polls=polls, targets=["instagram"])
    persist(series, f"tick: 第{n}話 Instagram（未投稿分）を記録", git=git)
    v = out.get("instagram") or {}
    if v.get("manual"):
        notify("手動投稿へ切替", f"第{n}話 Instagram の自動投稿は失敗（{v.get('error')}）。自動の再送は止めた", key=f"manual-{n}-instagram", gh=gh)
    elif v.get("url"):
        notify("公開完了", f"第{n}話 instagram: {v['url']}（未投稿分の送信）", key=f"published-{n}-instagram", gh=gh)
    return f"第{n}話 Instagram {v}"


def run(series: Series, *, dry_run: bool = False, now: _dt.datetime | None = None, gh=_gh, git=_git,
        wait=time.sleep, ailab_root: Path | None | bool = None) -> dict[str, Any]:
    """ailab_root=False で UNSCRIPTED AI を扱わない（テスト用）。"""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    try:
        lock = auto.lock_status(series, gh=gh)
    except (auto.AutoError, subprocess.CalledProcessError) as ex:   # 読めないときは、送信を伴う工程を見送る
        lock = {"holder": f"（ロックを読めない: {str(ex)[:120]}）"}
    acts = plan(series, now, lock)
    if dry_run:
        out = {"dry_run": True, "now": now.isoformat(), "lock": lock, "plan": acts}
        if ailab_root is not False:
            out["ailab_plan"] = plan_ailab(now, lock, root=ailab_root)
            out["aimodel_plan"] = plan_aimodel(now)
        return out
    res = execute(series, acts, now=now, gh=gh, git=git, wait=wait, lock=lock)
    res["plan"] = acts
    if ailab_root is not False:
        aacts = plan_ailab(now, lock, root=ailab_root)
        ares = execute_ailab(aacts, now=now, gh=gh, git=git, wait=wait, lock=lock, root=ailab_root)
        res["ailab_plan"] = aacts
        res["done"] += ares["done"]
        res["stops"] += ares["stops"]
        # AIモデルの Instagram（承認と公開日時がそろった投稿だけ1回。対象がなければ何もしない）
        am = plan_aimodel(now)
        res["aimodel_plan"] = am
        if am:
            res["done"].append(execute_aimodel(am, now=now, gh=gh, git=git, wait=wait, lock=lock))
        res["stops"] += [f for f in NOTIFY_FAILURES if f not in res["stops"]]
    return res


# ---------------- AIモデル（works/ai-model）: Instagram の定期投稿 ----------------
def plan_aimodel(now: _dt.datetime, *, root: Path | None = None) -> dict[str, Any] | None:
    from . import aimodel_instagram
    return aimodel_instagram.next_action(now, root)


def execute_aimodel(a: dict[str, Any], *, now: _dt.datetime, gh=_gh, git=_git, wait=time.sleep,
                    lock: dict[str, Any] | None = None, root: Path | None = None, polls: int = 120) -> str:
    """1回だけ送る・結果不明は照合だけ・エラーは作り直さない。例外を外へ出さない（ほかの作品の運用を止めない）。"""
    from . import aimodel_instagram as ig
    k, post = a["kind"], a["post"]
    lpath = (root or ig.WORK_DIR) / "ledger.json"
    try:
        if k == "aimodel_ig_blocked":
            notify("停止", f"AIモデル {post} Instagram: 送れない状態（{a.get('why') or '前回の送信がエラー'}）。自動では作り直さない",
                   key=f"aimodel-ig-blocked-{post}", gh=gh)
            return f"AIモデル {post} Instagram: 停止中（利用者の判断待ち）"
        if k == "aimodel_ig_reconcile":
            e = ig.reconcile(post, gh=gh, wait=wait, polls=polls, root=root)
            if not e:
                notify("停止", f"AIモデル {post} Instagram: 送信結果が分からず、投稿一覧にも見つからない。再送しない",
                       key=f"aimodel-ig-unknown-{post}-{now.date()}", gh=gh)
                return f"AIモデル {post} Instagram: 照合で見つからない（再送しない）"
            persist(None, f"tick: AIモデル {post} Instagram を照合して記録", git=git, path=lpath)
            notify("公開完了", f"AIモデル {post} Instagram {e['instagram']['url']}（照合で確認）", key=f"aimodel-ig-published-{post}", gh=gh)
            return f"AIモデル {post} Instagram 照合・記録"
        if lock:
            return f"AIモデル {post} Instagram: 共有ロックが {lock.get('holder')} に保持中のため見送り"
        r = ig.post_once(post, gh=gh, wait=wait, polls=polls, root=root)
        persist(None, f"tick: AIモデル {post} Instagram 投稿を記録", git=git, path=lpath)
        url = r["entry"]["instagram"]["url"]
        notify("公開完了", f"AIモデル {post} Instagram {url}", key=f"aimodel-ig-published-{post}", gh=gh)
        return f"AIモデル {post} Instagram 投稿・記録 {url}"
    except Exception as ex:  # noqa: BLE001
        try:
            persist(None, f"tick: AIモデル {post} Instagram の停止を記録", git=git, path=lpath)
        except Exception:  # noqa: BLE001
            pass
        notify("停止", f"AIモデル {post} Instagram: {str(ex)[:300]}（再送しない）", key=f"aimodel-ig-err-{post}-{now.date()}", gh=gh)
        return f"AIモデル {post} Instagram 停止: {str(ex)[:200]}"


# ---------------- UNSCRIPTED AI（works/unscripted-ai）: 予約公開と公開の確認 ----------------
def plan_ailab(now: _dt.datetime, lock: dict[str, Any] | None = None, *, root: Path | None = None) -> list[dict[str, Any]]:
    from . import ailab, exceptions
    try:
        cfg = ailab.config(root)
    except FileNotFoundError:
        return []
    if not ailab.scheduler_enabled(root):
        return []
    if exceptions.is_paused(cfg["work"]):
        return [{"kind": "idle", "reason": f"{cfg['work']} は利用者の「停止」中"}]
    pf = cfg["ledger_platform"]
    led = ailab.ledger(root)["episodes"]
    acts: list[dict[str, Any]] = []
    n = 1
    while pf in ((led.get(str(n)) or {}).get("posts") or {}):
        n += 1
    for m in (n, n + 1):
        e = led.get(str(m)) or {}
        up = (e.get("uploads") or {}).get(pf)
        slot = ailab.slot_at(m, root)
        if up and up.get("publish_at"):
            if now >= _parse(up["publish_at"]):
                acts.append({"kind": "ailab_confirm", "episode": m})
            continue
        if up:
            break   # 予約なしの非公開アップロード（利用者の確認待ち）
        if m > n and not (((led.get(str(n)) or {}).get("uploads") or {}).get(pf) or {}).get("publish_at"):
            break
        if ailab.schedule_unknown(m, root):
            acts.append({"kind": "ailab_reconcile", "episode": m})
            break
        why = ailab.schedule_check(m, now, root)
        if not why:
            from . import ig_first   # Instagram 先行: Buffer の実予約を照合するまで予約（アップロード＋公開予約）を出さない
            base = root or ailab.WORK_DIR
            if ig_first.applies(base, "ailab", m):
                ok, w = ig_first.receipt_check(base, "ailab", m, slot)
                if not ok:
                    if w != "保留":
                        acts.append(ig_first.gate_note(m, w, "UNSCRIPTED AI", now))
                    break
        if not why:
            acts.append({"kind": "ailab_schedule", "episode": m, "slot": slot.isoformat()})
        elif now < slot and slot - now <= ALERT_AHEAD:
            acts.append({"kind": "alert", "key": f"ailab-unfinished-{m}-{now.astimezone(auto.JST).date()}",
                         "text": f"UNSCRIPTED AI 第{m}回は公開枠 {slot.isoformat()} の24時間前を過ぎても予約できていない（{why}）。"
                                 "即時公開・日程変更はしない"})
        break
    # Instagram（@moyrr_ailab）: YouTube の公開を記録した回だけ、同じ承認済み動画を1回。初回連携で確認するまでは無効
    from . import ailab_instagram
    ig = ailab_instagram.next_episode(root)
    if ig:
        acts.append(ig)
    return acts


def execute_ailab(acts: list[dict[str, Any]], *, now: _dt.datetime, gh=_gh, git=_git, wait=time.sleep,
                  lock: dict[str, Any] | None = None, root: Path | None = None, polls: int = 120) -> dict[str, Any]:
    from . import ailab
    done: list[str] = []
    stops: list[str] = []
    lpath = (root or ailab.WORK_DIR) / "ledger.json"

    def stop(text: str, key: str) -> None:
        stops.append(text)
        notify("停止", text, key=key, gh=gh)

    for a in acts:
        k, n = a["kind"], a.get("episode")
        try:
            if k == "idle":
                done.append(a["reason"])
                continue
            if k == "alert":
                stop(a["text"], a["key"])
                continue
            if k.startswith("ailab_ig_"):   # Instagram の失敗は YouTube・自販機を止めない（stops に入れない）
                done.append(_ailab_instagram(a, now=now, gh=gh, git=git, wait=wait, lock=lock, root=root, polls=polls))
                continue
            pf = ailab.config(root)["ledger_platform"]
            if k == "ailab_confirm":
                up = ailab.ledger(root)["episodes"][str(n)]["uploads"][pf]
                found, rid = ailab.dispatch(n, "find", gh=gh, wait=wait, polls=polls)
                m = (found or {}).get("match")
                if m and m.get("video_id") == up["video_id"] and m.get("privacy") == "public":
                    ailab.record(n, {"episode": n, "channel_id": found["channel_id"], "status": "found_public",
                                     "video_id": m["video_id"], "url": m["url"]},
                                 verification=f"scheduled_publish:{rid}", root=root)
                    persist(None, f"tick: UNSCRIPTED AI 第{n}回 予約公開を確認・記録", git=git, path=lpath)
                    done.append(f"UNSCRIPTED AI 第{n}回 公開を確認 {m['url']}")
                    notify("公開完了", f"UNSCRIPTED AI 第{n}回 {m['url']}（予約 {up['publish_at']}、YouTube で public を確認）",
                           key=f"ailab-published-{n}", gh=gh)
                elif now > _parse(up["publish_at"]) + CONFIRM_GRACE:
                    stop(f"UNSCRIPTED AI 第{n}回は予約時刻 {up['publish_at']} を過ぎても public を確認できない"
                         f"（{(m or {}).get('privacy') or '読めない'}）。再送・変更はしていない", f"ailab-notpublic-{n}-{now.date()}")
                continue
            if k == "ailab_reconcile":   # 読み取りだけ（送らない）
                found, frid = ailab.dispatch(n, "find", gh=gh, wait=wait, polls=polls)
                m = (found or {}).get("match")
                if m and m.get("privacy") == "private" and ailab._same_time(m.get("publish_at"), ailab.slot_utc(n, root)):
                    ailab.record(n, {"episode": n, "channel_id": found["channel_id"], "status": "scheduled",
                                     "video_id": m["video_id"], "url": m["url"], "publish_at": ailab.slot_utc(n, root)},
                                 verification=f"found:{frid}", root=root)
                    persist(None, f"tick: UNSCRIPTED AI 第{n}回 予約を照合して記録", git=git, path=lpath)
                    done.append(f"UNSCRIPTED AI 第{n}回 予約を照合 {m['url']}")
                elif m:
                    ailab.record(n, {"episode": n, "channel_id": found["channel_id"], "status": "found_" + str(m.get("privacy")),
                                     "video_id": m["video_id"], "url": m["url"]}, verification=f"found:{frid}", root=root)
                    persist(None, f"tick: UNSCRIPTED AI 第{n}回 アップロードを照合して記録", git=git, path=lpath)
                    stop(f"UNSCRIPTED AI 第{n}回: 予約と違う状態の動画 {m['video_id']}（{m.get('privacy')}・{m.get('publish_at')}）が"
                         "見つかった。再送・変更はしていない", f"ailab-mismatch-{n}")
                else:
                    stop(f"UNSCRIPTED AI 第{n}回: 予約の送信結果が分からず、チャンネルにも見つからない。再送はしない"
                         "（利用者が YouTube Studio で確認するまで止める）", f"ailab-unknown-{n}-{now.date()}")
                continue
            if lock:
                done.append(f"UNSCRIPTED AI 第{n}回 {k}: 共有ロックが {lock.get('holder')} に保持中のため見送り")
                continue
            if k == "ailab_schedule":
                res, rid = ailab.dispatch(n, "schedule", gh=gh, wait=wait, polls=polls)
                if not (res and res.get("status") == "scheduled"):
                    # 結果不明・エラー: 送り直さず、チャンネルを読んで照合する（同じ題名・同じ予約なら記録）
                    found, frid = ailab.dispatch(n, "find", gh=gh, wait=wait, polls=polls)
                    m = (found or {}).get("match")
                    if m and m.get("privacy") == "private" and ailab._same_time(m.get("publish_at"), ailab.slot_utc(n, root)):
                        res, rid = {"episode": n, "channel_id": found["channel_id"], "status": "scheduled",
                                    "video_id": m["video_id"], "url": m["url"], "publish_at": ailab.slot_utc(n, root)}, frid
                    else:
                        if not (m or (res and res.get("video_id"))):   # 見つからない: 以後は送らず照合だけ
                            ailab.mark_unknown(n, request_id=rid, root=root)
                            persist(None, f"tick: UNSCRIPTED AI 第{n}回 予約の結果不明を記録", git=git, path=lpath)
                        if m or (res and res.get("video_id")):   # 何かが上がっている: 記録だけして止める（再送しない）
                            r2 = res if (res and res.get("video_id")) else {"episode": n, "channel_id": found["channel_id"],
                                                                            "status": "found_private", "video_id": m["video_id"],
                                                                            "url": m["url"]}
                            ailab.record(n, r2, verification=f"actions_result:{rid}", root=root)
                            persist(None, f"tick: UNSCRIPTED AI 第{n}回 アップロード（予約未確認）を記録", git=git, path=lpath)
                        stop(f"UNSCRIPTED AI 第{n}回の予約公開を確認できない（{(res or {}).get('error') or (res or {}).get('status') or '結果不明'}）。"
                             "再送していない", f"ailab-schedule-{n}-{now.date()}")
                        continue
                ailab.record(n, res, verification=f"actions_result:{rid}", root=root)
                persist(None, f"tick: UNSCRIPTED AI 第{n}回 予約公開 {res['publish_at']} を記録", git=git, path=lpath)
                done.append(f"UNSCRIPTED AI 第{n}回 予約 {res['publish_at']} {res.get('url')}")
        except (ailab.AilabError, TickError) as ex:
            stop(f"UNSCRIPTED AI 第{n}回 {k}: {ex}", f"ailab-err-{k}-{n}-{now.date()}")
        except subprocess.CalledProcessError as ex:
            stop(f"UNSCRIPTED AI 第{n}回 {k}: GitHub の操作に失敗（{(ex.stderr or '')[:200]}）", f"ailab-gh-{k}-{n}-{now.date()}")
    return {"done": done, "stops": stops}


def _ailab_instagram(a: dict[str, Any], *, now, gh, git, wait, lock, root, polls) -> str:
    """UNSCRIPTED AI の Instagram 投稿（1回だけ・結果不明は照合だけ・エラーは作り直さない）。例外を外へ出さない。"""
    from . import ailab, ailab_instagram as ig
    k, n = a["kind"], a["episode"]
    lpath = (root or ailab.WORK_DIR) / "ledger.json"
    try:
        if k == "ailab_ig_blocked":
            return f"UNSCRIPTED AI 第{n}回 Instagram: 前回の送信がエラー。自動では作り直さない（利用者の判断待ち）"
        if k == "ailab_ig_reconcile":
            e = ig.reconcile(n, gh=gh, wait=wait, polls=polls, root=root)
            if not e:
                notify("停止", f"UNSCRIPTED AI 第{n}回 Instagram: 送信結果が分からず、投稿一覧にも見つからない。再送しない"
                       "（YouTube・自販機の運用は続ける）", key=f"ailab-ig-unknown-{n}-{now.date()}", gh=gh)
                return f"UNSCRIPTED AI 第{n}回 Instagram: 照合で見つからない（再送しない）"
            persist(None, f"tick: UNSCRIPTED AI 第{n}回 Instagram を照合して記録", git=git, path=lpath)
            url = e["posts"][ig.cfg(root)["ledger_platform"]]["url"]
            notify("公開完了", f"UNSCRIPTED AI 第{n}回 Instagram {url}（照合で確認）", key=f"ailab-ig-published-{n}", gh=gh)
            return f"UNSCRIPTED AI 第{n}回 Instagram 照合・記録 {url}"
        if lock:
            return f"UNSCRIPTED AI 第{n}回 Instagram: 共有ロックが {lock.get('holder')} に保持中のため見送り"
        r = ig.post_episode(n, gh=gh, wait=wait, polls=polls, root=root)
        persist(None, f"tick: UNSCRIPTED AI 第{n}回 Instagram 投稿を記録", git=git, path=lpath)
        url = r["entry"]["posts"][ig.cfg(root)["ledger_platform"]]["url"]
        notify("公開完了", f"UNSCRIPTED AI 第{n}回 Instagram {url}", key=f"ailab-ig-published-{n}", gh=gh)
        return f"UNSCRIPTED AI 第{n}回 Instagram 投稿・記録 {url}"
    except Exception as ex:  # noqa: BLE001
        try:
            persist(None, f"tick: UNSCRIPTED AI 第{n}回 Instagram の停止を記録", git=git, path=lpath)
        except Exception:  # noqa: BLE001
            pass
        notify("停止", f"UNSCRIPTED AI 第{n}回 Instagram: {str(ex)[:300]}（再送しない。YouTube・自販機の運用は続ける）",
               key=f"ailab-ig-err-{n}-{now.date()}", gh=gh)
        return f"UNSCRIPTED AI 第{n}回 Instagram 停止: {str(ex)[:200]}"


# ---------------- Claude の定期タスクから: 公開の確認・記録を今すぐ行わせる（補助） ----------------
# Claude が動けるときだけの補助。Claude の利用上限への対策の保証ではない。有料の処理は呼ばない（auto-tick を起動するだけ）。
SYNC_ATTEMPTS = 3          # auto-tick を起動する回数の上限
SYNC_RUN_POLLS = 36        # 1回の起動で終わるのを待つ確認回数（10秒ごと＝最大6分）
SYNC_GAP_SECONDS = 180     # 起動と起動の間隔（合計は最大およそ24分）


def _remote_entry(ledger_path: Path, n: int, git=_git) -> dict[str, Any]:
    import os
    git(["fetch", "-q", "origin", "main"])
    top = git(["rev-parse", "--show-toplevel"]).strip()
    rel = os.path.relpath(Path(ledger_path).resolve(), top)
    led = json.loads(git(["show", f"origin/main:{rel}"]))
    return ((led.get("episodes") or {}).get(str(n)) or {})


def _remote_posted(series: Series, n: int, platform: str, git=_git, *, ledger_path: Path | None = None,
                   video_id: str | None = None) -> bool:
    """main の台帳で第n回の platform が公開記録済みか。video_id があれば、その動画の記録であることも確かめる。"""
    e = _remote_entry(ledger_path or publish.ledger_path(series), n, git=git)
    post = (e.get("posts") or {}).get(platform)
    if not post:
        return False
    if video_id:
        got = post.get("post_id") or post.get("video_id") or ((e.get("uploads") or {}).get(platform) or {}).get("video_id")
        if got != video_id:
            raise TickError(f"main の公開記録の動画（{got}）が予約した動画（{video_id}）と違う。停止")
    return True


def _active_tick(gh) -> dict[str, Any] | None:
    runs = json.loads(gh(["repos/{owner}/{repo}/actions/workflows/auto-tick.yml/runs?per_page=20"]))["workflow_runs"]
    return next((r for r in runs if r.get("status") in ("queued", "in_progress", "waiting", "pending", "requested")), None)


def sync_tick(series: Series | None, n: int, platform: str, *, gh=_gh, git=_git, wait=time.sleep,
              attempts: int = SYNC_ATTEMPTS, polls: int = SYNC_RUN_POLLS, ledger_path: Path | None = None,
              video_id: str | None = None) -> dict[str, Any]:
    """auto-tick（送信・記録の本体）を起動して終わるのを待ち、main の台帳に第n回の公開記録が入ったかを見る。
    - すでに記録済みなら何もしない。
    - 動いている・待っている auto-tick があれば新しく起動せず、それが終わるのを待つ（重複起動しない）。
    - 公開・記録そのものは tick だけが行う（ここでは台帳を書かない・YouTube に送らない）。
    - 上限: 起動 attempts 回・各 polls×10秒・間隔 SYNC_GAP_SECONDS 秒。記録されなければ posted=False（停止として報告）。"""
    import secrets
    chk = lambda: _remote_posted(series, n, platform, git=git, ledger_path=ledger_path, video_id=video_id)
    tries: list[dict[str, Any]] = []
    for i in range(attempts):
        if chk():
            return {"posted": True, "attempts": tries}
        act = _active_tick(gh)
        rid = None
        if not act:
            rid = secrets.token_hex(8)
            gh(["-X", "POST", "repos/{owner}/{repo}/actions/workflows/auto-tick.yml/dispatches", "-f", "ref=main",
                "-f", "inputs[dry_run]=false", "-f", f"inputs[request_id]={rid}"])
        run = None
        for _ in range(polls):
            wait(10)
            runs = json.loads(gh(["repos/{owner}/{repo}/actions/workflows/auto-tick.yml/runs?per_page=20"]))["workflow_runs"]
            run = next((r for r in runs if (rid and rid in (r.get("display_title") or "")) or (act and r.get("id") == act.get("id"))), None)
            if run and run["status"] == "completed":
                break
        tries.append({"request_id": rid, "waited_existing": bool(act), "run_id": (run or {}).get("id"),
                      "conclusion": (run or {}).get("conclusion")})
        if chk():
            return {"posted": True, "attempts": tries}
        if i < attempts - 1:
            wait(SYNC_GAP_SECONDS)
    return {"posted": False, "attempts": tries}


def selftest(series: Series, *, gh=_gh, wait=time.sleep) -> dict[str, Any]:
    """読み取りだけの自己確認（投稿・課金なし）: Actions から youtube-publish の status と ailab-publish の find を起動し、
    結果行をジョブログから読めるかを確かめる。台帳は変えない。"""
    from . import ailab
    out: dict[str, Any] = {}
    ch, ypf = _ctx(series)
    led = publish.load_ledger(series)["episodes"]
    n = max((int(k) for k, e in led.items() if (e.get("uploads") or {}).get(ypf) and e.get("approved")), default=0)
    if n:
        r = auto.dispatch("youtube-publish", n, led[str(n)]["approved"]["post_sha256"][:16], "status", gh=gh, wait=wait, channel=ch)
        out["youtube_status"] = {k: (r or {}).get(k) for k in ("status", "privacy", "publish_at", "video_id")} if r else None
    an = max((int(k) for k, e in ailab.ledger()["episodes"].items() if e.get("uploads")), default=0)
    if an:
        r, _ = ailab.dispatch(an, "find", gh=gh, wait=wait)
        out["ailab_find"] = {"episode": an, **{k: ((r or {}).get("match") or {}).get(k) for k in ("video_id", "privacy", "publish_at")}} if r else None
    out["ok"] = all(v is not None for v in out.values())
    return out

