"""UNSCRIPTED AI（works/unscripted-ai）の自動公開・記録（自販機の連載とは別の記録・別の台帳）。

- 送信先はチャンネル ID（config.json の channel_id）で固定。違うチャンネルなら書き込み前に止める。
- 公開は暦（毎週土曜21:00以降）で、その回の投稿版（package.json の sha256 と一致）と品質確認（qa.json の pass）がそろったときだけ。
- 1日に公開するのは1本まで。遅れた回はまとめて出さない。
- 記録済みなら送らない。結果が分からなければ再送せず、find（読み取り）で照合し、見つからなければ止める。
- 予算は budget.py の作品別上限（unscripted-ai）と予約で確認する（ここでは費用のかかる処理をしない）。
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import secrets
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from .storage import atomic_write_json, exclusive_lock, read_json

REPO_ROOT = Path(__file__).resolve().parent.parent
WORK_DIR = REPO_ROOT / "works" / "unscripted-ai"
RESULT_PREFIX = "AILAB_RESULT"
JST = _dt.timezone(_dt.timedelta(hours=9))


class AilabError(RuntimeError):
    pass


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def config(root: Path | None = None) -> dict[str, Any]:
    return read_json((root or WORK_DIR) / "config.json")


def ep_dir(n: int, root: Path | None = None) -> Path:
    return (root or WORK_DIR) / "episodes" / f"ep{n:03d}"


def package(n: int, root: Path | None = None) -> dict[str, Any] | None:
    p = ep_dir(n, root) / "package.json"
    return read_json(p) if p.exists() else None


def held(n: int, root: Path | None = None) -> str:
    """利用者が確認するまで公開しない回（config.json の hold_episodes）。理由を返す（なければ空）。"""
    return str((config(root).get("hold_episodes") or {}).get(str(n)) or "")


def qa_passed(n: int, root: Path | None = None) -> tuple[bool, str]:
    why = held(n, root)
    if why:
        return False, f"利用者の確認待ち（公開しない）: {why}"
    pkg, p = package(n, root), ep_dir(n, root) / "qa.json"
    if not pkg:
        return False, "投稿版（package.json）がない"
    if not p.exists():
        return False, "品質確認（qa.json）がない"
    q = read_json(p)
    if q.get("result") != "pass" or not all(c.get("ok") for c in q.get("checks", [])):
        return False, "品質確認が不合格"
    if q.get("video_sha256") != pkg["video"]["sha256"]:
        return False, "品質確認した動画と投稿版が違う（作り直した後は確認し直す）"
    ap = ep_dir(n, root) / "approval.json"
    if ap.exists():   # 利用者の承認がある回は、承認した動画・題・説明と一致するときだけ
        a = read_json(ap)
        h = lambda t: hashlib.sha256(str(t).encode()).hexdigest()
        if (a.get("video_sha256") != pkg["video"]["sha256"] or a.get("title_sha256") != h(pkg["title"])
                or a.get("description_sha256") != h(pkg["description"])):
            return False, "利用者が承認した版と投稿版が違う（承認を流用しない）"
    return True, ""


def ledger(root: Path | None = None) -> dict[str, Any]:
    return read_json((root or WORK_DIR) / "ledger.json")


def _save_ledger(d: dict[str, Any], root: Path | None = None) -> None:
    atomic_write_json((root or WORK_DIR) / "ledger.json", d)


def slot_at(n: int, root: Path | None = None) -> _dt.datetime:
    c = config(root)["calendar"]
    d = _dt.date.fromisoformat(c["first_date"]) + _dt.timedelta(days=int(c["interval_days"]) * (n - int(c["first_episode"])))
    hh, mm = (int(x) for x in c["publish_time"].split(":"))
    return _dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=JST)


def episodes(root: Path | None = None) -> list[int]:
    base = (root or WORK_DIR) / "episodes"
    return sorted(int(p.name[2:]) for p in base.glob("ep[0-9][0-9][0-9]") if p.is_dir())


def next_action(root: Path | None = None, now: _dt.datetime | None = None) -> dict[str, Any]:
    """読み取りだけ。公開日時を過ぎた未公開の回を1本（品質確認・投稿版がそろっているときだけ）。"""
    from . import exceptions
    now = now or _dt.datetime.now(_dt.timezone.utc)
    cfg = config(root)
    if exceptions.is_paused(cfg["work"]):
        return {"action": "idle", "reason": f"{cfg['work']} は利用者の「停止」で止めている"}
    led = ledger(root)["episodes"]
    pf = cfg["ledger_platform"]
    today = now.astimezone(JST).date()
    # 予約公開（tick）のときは、公開は暦の枠で1本ずつに限られるので、同じ日の制作を止めない
    if not scheduler_enabled(root) and any(_dt.datetime.fromisoformat(p["at"]).astimezone(JST).date() == today
                                           for e in led.values() for p in (e.get("posts") or {}).values()):
        return {"action": "idle", "reason": "今日はすでに1本公開した（遅れた回をまとめて出さない）"}
    n = 1
    while pf in ((led.get(str(n)) or {}).get("posts") or {}):
        n += 1
    at = slot_at(n, root)
    if scheduler_enabled(root):
        return _next_scheduled(n, now, root)
    if now < at:
        return {"action": "idle", "reason": f"第{n}回の公開は {at.isoformat()} 以降", "episode": n, "slot": at.isoformat()}
    ok, why = qa_passed(n, root)
    if not ok:
        return {"action": "blocked", "episode": n, "reason": f"第{n}回は公開しない: {why}", "slot": at.isoformat()}
    if pf in ((led.get(str(n)) or {}).get("uploads") or {}):
        return {"action": "blocked", "episode": n, "reason": "非公開のアップロードが記録されている（状態を利用者が確かめるまで送らない）"}
    return {"action": "publish", "episode": n, "slot": at.isoformat()}


PRODUCE_AHEAD_DAYS = 7   # 公開枠の7日前から制作する（前の回の公開枠の時刻から）


def _next_scheduled(n: int, now: _dt.datetime, root: Path | None = None) -> dict[str, Any]:
    """予約公開（Actions の auto tick）を使うときの次の作業。公開・予約は tick だけが行い、ここでは返さない。
    - 制作: その回の episodes/epNNN が無く、公開枠の7日前を過ぎていれば produce（未完成の途中なら resume）
    - 予約済みの回は公開確認を tick に任せ、次の回の制作へ進む"""
    led = ledger(root)["episodes"]
    pf = config(root)["ledger_platform"]
    up0 = ((led.get(str(n)) or {}).get("uploads") or {}).get(pf) or {}
    if up0.get("publish_at") and now >= _dt.datetime.fromisoformat(up0["publish_at"].replace("Z", "+00:00")):
        # 予約時刻を過ぎたが公開の記録がない: Claude が動けるときの補助として ailab sync-tick（tick の起動だけ）
        return {"action": "sync", "episode": n, "platform": pf, "video_id": up0.get("video_id"),
                "publish_at": up0["publish_at"],
                "reason": f"第{n}回は予約時刻 {up0['publish_at']} を過ぎたが公開の記録がない（ailab sync-tick で確認・記録を待ってから制作へ）"}
    for m in (n, n + 1):
        at = slot_at(m, root)
        up = ((led.get(str(m)) or {}).get("uploads") or {}).get(pf)
        if up and up.get("publish_at"):
            continue   # 予約済み（公開の確認と記録は tick）
        if up:
            return {"action": "blocked", "episode": m, "reason": "予約なしの非公開アップロードが記録されている（利用者が確かめるまで送らない）"}
        if m > n and not (((led.get(str(n)) or {}).get("uploads") or {}).get(pf) or {}).get("publish_at"):
            break
        if now >= at:
            return {"action": "blocked", "episode": m, "slot": at.isoformat(),
                    "reason": f"第{m}回は公開枠 {at.isoformat()} までに予約できなかった（即時公開・日程変更はしない）"}
        if not ep_dir(m, root).exists() or not package(m, root):
            start = at - _dt.timedelta(days=PRODUCE_AHEAD_DAYS)
            if now < start:
                return {"action": "idle", "episode": m, "reason": f"第{m}回の制作は {start.isoformat()} 以降"}
            return {"action": "produce" if not ep_dir(m, root).exists() else "resume", "episode": m,
                    "slot": at.isoformat(), "reason": f"第{m}回を制作し、品質確認に合格したら tick が {at.isoformat()} に予約する"}
        ok, why = qa_passed(m, root)
        if not ok:
            return {"action": "resume", "episode": m, "slot": at.isoformat(), "reason": f"第{m}回は制作途中: {why}"}
        return {"action": "idle", "episode": m, "slot": at.isoformat(), "reason": f"第{m}回は完成。予約は Actions の auto tick が行う"}
    return {"action": "idle", "episode": n, "reason": f"第{n}回は予約済み（公開の確認・記録は Actions の auto tick）"}


# ---------------- Actions の中で動く部分（チャンネル固定・照合つき） ----------------
def metadata(n: int, root: Path | None = None) -> dict[str, Any]:
    pkg = package(n, root)
    if not pkg:
        raise AilabError(f"第{n}回の投稿版がない")
    if not pkg["title"] or len(pkg["title"]) > 100 or len(pkg["description"]) > 5000 or "<" in pkg["description"]:
        raise AilabError("題名・説明が YouTube の制限を超える")
    return {"snippet": {"title": pkg["title"], "description": pkg["description"], "tags": pkg.get("tags", []),
                        "categoryId": str(pkg.get("category_id", "28"))},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": bool(pkg.get("made_for_kids", False)),
                       "embeddable": True, "containsSyntheticMedia": bool(pkg.get("contains_synthetic_media", True))}}


def _verified_video(n: int, root: Path | None = None) -> Path:
    pkg = package(n, root)
    p = (root or WORK_DIR) / pkg["video"]["file"]
    if not p.exists():
        raise AilabError("投稿版の動画ファイルがない")
    if hashlib.sha256(p.read_bytes()).hexdigest() != pkg["video"]["sha256"]:
        raise AilabError("動画の sha256 が投稿版と一致しない（送らない）")
    return p


def _check_channel(client, cfg: dict[str, Any]) -> dict[str, Any]:
    ch = client.my_channel()
    if ch.get("id") != cfg["channel_id"]:
        raise AilabError(f"接続先が違う（{ch.get('id')}、期待 {cfg['channel_id']}）。書き込まない")
    return ch


def find(n: int, client, root: Path | None = None) -> dict[str, Any] | None:
    want = metadata(n, root)["snippet"]["title"]
    for vid in client.playlist_video_ids(client.uploads_playlist_id()):
        v = client.video(vid) or {}
        if (v.get("snippet") or {}).get("title") == want:
            return {"id": vid, "video_id": vid, "url": f"https://youtube.com/shorts/{vid}",
                    "privacy": (v.get("status") or {}).get("privacyStatus"),
                    "publish_at": (v.get("status") or {}).get("publishAt")}
    return None


def remote_run(n: int, mode: str, client, *, request_id: str, root: Path | None = None,
               log: Callable[[str], None] = print) -> dict[str, Any]:
    cfg = config(root)
    ch = _check_channel(client, cfg)
    res: dict[str, Any] = {"episode": n, "mode": mode, "channel_id": ch["id"]}
    if mode == "check":
        _verified_video(n, root)
        metadata(n, root)
        res["status"] = "checked"
    elif mode == "find":
        m = find(n, client, root)
        res.update(status="found" if m else "not_found", match=m)
    elif mode == "auto":
        led = ledger(root)["episodes"].get(str(n)) or {}
        if cfg["ledger_platform"] in (led.get("posts") or {}) or cfg["ledger_platform"] in (led.get("uploads") or {}):
            raise AilabError("記録済み（送らない）")
        ok, why = qa_passed(n, root)
        if not ok:
            raise AilabError(why)
        if find(n, client, root):
            raise AilabError("同じ題名の動画がチャンネルにすでにある（重複して送らない）")
        path = _verified_video(n, root)
        vid = client.upload_private(path, metadata(n, root))
        res.update(status="uploaded_private", video_id=vid, url=f"https://youtube.com/shorts/{vid}",
                   video_sha256=package(n, root)["video"]["sha256"])
        try:
            client.make_public(client.video(vid))
            after = ((client.video(vid) or {}).get("status") or {}).get("privacyStatus")
            if after == "public":
                res["status"] = "published"
            else:
                res["error"] = f"公開範囲が public にならない（{after}）"
        except Exception as e:   # 公開に失敗しても作り直さない（非公開アップロードまでを記録して止める）
            res["error"] = str(e)[:200]
    elif mode == "schedule":
        res.update(schedule_upload(n, client, root=root))
    else:
        raise AilabError("mode は check / find / auto / schedule")
    log(f"{RESULT_PREFIX} {request_id} {json.dumps(res, ensure_ascii=False, sort_keys=True)}")
    return res


# ---------------- 予約公開（status.publishAt） ----------------
SCHEDULE_MIN_LEAD = 15 * 60          # これより近い日時には予約しない（過去・直前の日時は即時公開になるため）
SCHEDULE_MAX_AHEAD_DAYS = 14


def scheduler_enabled(root: Path | None = None) -> bool:
    return bool((config(root).get("scheduler") or {}).get("enabled"))


def slot_utc(n: int, root: Path | None = None) -> str:
    return slot_at(n, root).astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _same_time(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    f = lambda t: _dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
    return f(a) == f(b)


def schedule_check(n: int, now: _dt.datetime | None = None, root: Path | None = None) -> str:
    """予約してよいか（空文字なら可）。暦の公開枠だけ・15分〜14日先だけ・品質確認済み・未記録。"""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    cfg = config(root)
    e = ledger(root)["episodes"].get(str(n)) or {}
    pf = cfg["ledger_platform"]
    if pf in (e.get("posts") or {}) or pf in (e.get("uploads") or {}):
        return "記録済み（送らない）"
    if any(h.get("event") == "schedule_unknown" for h in e.get("history") or []):
        return "前回の予約の結果が分からない（送らず、読んで照合するだけ）"
    ok, why = qa_passed(n, root)
    if not ok:
        return why
    lead = (slot_at(n, root) - now).total_seconds()
    if lead < SCHEDULE_MIN_LEAD:
        return f"公開枠 {slot_at(n, root).isoformat()} まで15分未満か過ぎている（即時公開になるため予約しない）"
    if lead > SCHEDULE_MAX_AHEAD_DAYS * 86400:
        return "公開枠が14日より先（まだ予約しない）"
    return ""


def schedule_upload(n: int, client, *, root: Path | None = None, now: _dt.datetime | None = None) -> dict[str, Any]:
    """非公開でアップロードし、status.publishAt に暦の公開枠を入れる（1回だけ）。読み直して確かめる。
    同じ題名の動画がすでにあれば、同じ予約なら記録用に返し（再送しない）、違えば止める。"""
    want = slot_utc(n, root)
    m = find(n, client, root)
    if m:
        if m.get("privacy") == "private" and _same_time(m.get("publish_at"), want):
            return {"status": "scheduled", "already": True, "video_id": m["video_id"], "url": m["url"],
                    "publish_at": want, "video_sha256": None}
        raise AilabError(f"同じ題名の動画がチャンネルにすでにある（{m['video_id']}・{m.get('privacy')}）。送らない")
    why = schedule_check(n, now, root)
    if why:
        raise AilabError(why)
    path = _verified_video(n, root)
    meta = metadata(n, root)
    meta["status"]["publishAt"] = want
    vid = client.upload_private(path, meta)
    out = {"status": "uploaded_private", "video_id": vid, "url": f"https://youtube.com/shorts/{vid}",
           "video_sha256": package(n, root)["video"]["sha256"], "publish_at": want, "already": False}
    st = ((client.video(vid) or {}).get("status") or {})
    if st.get("privacyStatus") == "private" and _same_time(st.get("publishAt"), want):
        out["status"] = "scheduled"
    else:
        out["error"] = f"読み直しで予約が確認できない（{st.get('privacyStatus')}・{st.get('publishAt')}）"
    return out


def mark_unknown(n: int, *, request_id: str, root: Path | None = None) -> None:
    """予約の送信結果が分からず、チャンネルにもまだ見つからない。以後は送らず、読んで照合するだけにする。"""
    with exclusive_lock((root or WORK_DIR) / ".ledger.lock"):
        d = ledger(root)
        e = d["episodes"].setdefault(str(n), {"history": []})
        e.setdefault("history", []).append({"at": _now(), "event": "schedule_unknown", "request_id": request_id})
        _save_ledger(d, root)


def schedule_unknown(n: int, root: Path | None = None) -> bool:
    e = ledger(root)["episodes"].get(str(n)) or {}
    return any(h.get("event") == "schedule_unknown" for h in e.get("history") or []) and \
        not (e.get("uploads") or {}).get(config(root)["ledger_platform"])


# ---------------- 記録（台帳）と、予約タスクからの実行 ----------------
def parse_result(log_text: str, request_id: str) -> dict[str, Any] | None:
    for line in log_text.splitlines():
        i = line.find(f"{RESULT_PREFIX} {request_id} ")
        if i != -1:
            return json.loads(line[i + len(RESULT_PREFIX) + len(request_id) + 2:])
    return None


def record(n: int, res: dict[str, Any], *, verification: str, root: Path | None = None) -> dict[str, Any]:
    cfg = config(root)
    if res.get("channel_id") != cfg["channel_id"] or res.get("episode") != n:
        raise AilabError("結果が別のチャンネル・別の回のもの（記録しない）")
    pf = cfg["ledger_platform"]
    with exclusive_lock((root or WORK_DIR) / ".ledger.lock"):
        d = ledger(root)
        e = d["episodes"].setdefault(str(n), {"history": []})
        if pf in (e.get("posts") or {}):
            raise AilabError("公開済みとして記録済み（二重に記録しない）")
        cur = (e.get("uploads") or {}).get(pf)
        if res.get("video_id") and not (cur and cur.get("video_id") == res["video_id"]):
            if cur:
                raise AilabError("別の動画のアップロードが記録されている（記録しない）")
            e.setdefault("uploads", {})[pf] = {"at": _now(), "video_id": res["video_id"], "url": res["url"],
                                               "video_sha256": res.get("video_sha256")}
        if res.get("status") == "scheduled" and res.get("publish_at"):
            e["uploads"][pf]["publish_at"] = res["publish_at"]
        if res.get("status") in ("published", "found_public"):
            e.setdefault("posts", {})[pf] = {"at": _now(), "post_id": res["video_id"], "url": res["url"],
                                             "verification": verification}
        e["history"].append({"at": _now(), "event": res.get("status"), "verification": verification})
        _save_ledger(d, root)
        return e


def _gh(args: list[str]) -> str:
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=True, timeout=120).stdout


def dispatch(n: int, mode: str, *, gh=_gh, wait=time.sleep, polls: int = 120) -> tuple[dict[str, Any] | None, str]:
    rid = secrets.token_hex(16)
    gh(["-X", "POST", "repos/{owner}/{repo}/actions/workflows/ailab-publish.yml/dispatches", "-f", "ref=main",
        "-f", f"inputs[episode]={n}", "-f", f"inputs[mode]={mode}", "-f", f"inputs[request_id]={rid}"])
    run = None
    for _ in range(polls):
        runs = json.loads(gh(["repos/{owner}/{repo}/actions/workflows/ailab-publish.yml/runs?per_page=20"]))["workflow_runs"]
        run = next((r for r in runs if rid in (r.get("display_title") or "")), None)
        if run and run["status"] == "completed":
            break
        wait(10)
    if not run or run["status"] != "completed":
        return None, rid
    for j in json.loads(gh([f"repos/{{owner}}/{{repo}}/actions/runs/{run['id']}/jobs"]))["jobs"]:
        from .auto import _job_log
        res = parse_result(_job_log(gh, j["id"], wait), rid)
        if res:
            return res, rid
    return None, rid


def publish_episode(n: int, *, gh=_gh, wait=time.sleep, polls: int = 120, root: Path | None = None) -> dict[str, Any]:
    """暦・品質確認・未記録を確かめて1回だけ送る。結果不明なら find で照合し、見つからなければ停止（再送しない）。"""
    act = next_action(root)
    if act.get("action") != "publish" or act.get("episode") != n:
        raise AilabError(f"公開しない: {act.get('reason') or act}")
    res, rid = dispatch(n, "auto", gh=gh, wait=wait, polls=polls)
    if res and res.get("status") == "published":
        return record(n, res, verification=f"actions_result:{rid}", root=root)
    if res and res.get("status") == "uploaded_private":
        record(n, res, verification=f"actions_result:{rid}", root=root)
        raise AilabError(f"非公開のアップロードまでを記録（公開は未完了: {res.get('error')}）。再送しない")
    found, frid = dispatch(n, "find", gh=gh, wait=wait, polls=polls)
    m = (found or {}).get("match")
    if not m:
        raise AilabError(f"結果が分からず、チャンネルにも見つからない（再送せず停止）: {res and res.get('status')}")
    status = "found_public" if m.get("privacy") == "public" else "found_private"
    record(n, {"episode": n, "channel_id": found["channel_id"], "status": status, "video_id": m["video_id"],
               "url": m["url"]}, verification=f"found:{frid}", root=root)
    if status != "found_public":
        raise AilabError(f"非公開の動画 {m['video_id']} が見つかった（公開・再送はせず停止）")
    return ledger(root)["episodes"][str(n)]


def merge_allowlist(n: int) -> list[str]:
    """自動マージしてよいファイル（その回の制作物・記録、台帳、予算の予約・例外の記録、引き継ぎ）。コード・設定は含めない。"""
    w = "works/unscripted-ai"
    return [f"{w}/episodes/ep{n:03d}/*", f"{w}/ledger.json", f"{w}/analytics.json", f"{w}/experiments.json",
            "budget/reservations.json", "budget/exceptions.json", "budget/ledger.json", "docs/HANDOFF.md"]


def merge_record_pr(n: int, pr: int, **kw) -> dict[str, Any]:
    from . import auto
    return auto.merge_record_pr(None, n, pr, allow=merge_allowlist(n), **kw)
