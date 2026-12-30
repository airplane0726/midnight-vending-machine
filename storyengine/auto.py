"""事前承認（standing approval）による自動制作・自動公開の関門。

- 事前承認は production/standing_approval.json に、話ごとの承認（production/approvals.json・publish/ledger.json）とは別に置く。
  既存の承認記録は書き換えない。enabled=false の間は何も変わらない（従来の承認制）。
- 自動で通した判断（下書き・品質確認・試行回数・停止理由）は production/auto_log.json に残す。
- 停止の原則: 予算超過・品質確認の不合格・状態が分からない（費用不明、結果不明、ロック不明）ときは止めて報告する。
  自動の作り直しはしない（技術的な失敗だけ、カットごとの試行回数の上限まで）。
"""
from __future__ import annotations

import datetime as _dt
import fnmatch
import json
import subprocess
import tempfile
import shutil
import re
import time
from pathlib import Path
from typing import Any, Callable

from . import budget, publish
from .series import Series
from .storage import atomic_write_json, exclusive_lock, read_json


class AutoError(RuntimeError):
    """止めて報告する理由。"""


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


# ---------------- 事前承認 ----------------
def standing_path(series: Series) -> Path:
    return series.root / "production" / "standing_approval.json"


def load_standing(series: Series) -> dict[str, Any]:
    p = standing_path(series)
    return read_json(p) if p.exists() else {"enabled": False}


def standing_active(series: Series, n: int) -> tuple[bool, str]:
    """第n話に事前承認を使えるか。使えない理由も返す（使えないときは従来の承認制）。"""
    s = load_standing(series)
    if not s.get("enabled"):
        return False, "事前承認は無効"
    if not s.get("approved_by_user_at"):
        return False, "事前承認に利用者の承認日時がない"
    if s.get("series_id") != series.id:
        return False, "事前承認の対象作品が違う"
    if n < int(s.get("from_episode", 10 ** 9)):
        return False, f"第{n}話は事前承認の対象外（第{s.get('from_episode')}話から）"
    pol = budget.load()[0]
    if float(s.get("monthly_cap_jpy", 0)) > float(pol.get("monthly_cap_jpy", 0)) or \
            float(s.get("episode_cap_jpy", 0)) > float(pol.get("per_episode_cap_jpy", 0)):
        return False, "事前承認の上限が budget/policy.json の上限を超えている"
    return True, ""


def standing_paid(series: Series, n: int) -> dict[str, Any] | None:
    ok, _ = standing_active(series, n)
    if not ok:
        return None
    s = load_standing(series)
    return {"max_usd": float(s["image_max_usd_per_episode"]), "source": "standing_approval"}


def video_approval(series: Series, n: int) -> dict[str, Any] | None:
    """話ごとの動画化の個別承認（standing_approval.json の video_episode_approvals）。その話だけに効く。"""
    a = (load_standing(series).get("video_episode_approvals") or {}).get(str(n))
    if not a or not a.get("approved_by_user_at"):
        return None
    return a


def video_config_for(series: Series, n: int, base: dict[str, Any] | None) -> dict[str, Any] | None:
    """動画生成の設定。個別承認のある話だけ、承認のモデルと1回の上限に置き換える（他の話は series.json のまま）。"""
    a = video_approval(series, n)
    if not a or base is None:
        return base
    params = dict(base.get("params") or {})
    params["max_cost_usd"] = float(a["max_usd"])
    return {**base, "model": a["model"], "params": params}


def video_approval_block(series: Series, n: int, duration_sec: int, records: dict[str, Any], again: bool) -> str | None:
    """個別承認の条件に合わなければ理由を返す（送らない）。合えば None。"""
    a = video_approval(series, n)
    if not a:
        return None
    if again:
        return f"第{n}話の動画化は1回だけの承認のため、作り直し（again）はしない"
    if int(duration_sec) != int(a["duration_sec"]):
        return f"第{n}話の動画化の承認は {a['duration_sec']} 秒（指示は {duration_sec} 秒）"
    tries = [v for k, slot in (records.get("slots") or {}).items() if k.endswith("_video_trial")
             for v in slot.get("versions", [])]
    if len(tries) >= int(a.get("attempts", 1)):
        return f"第{n}話の動画化は承認の回数（{a.get('attempts', 1)} 回）を使い切っている。作り直さず合成版を使う"
    return None


# ---------------- 自動の記録 ----------------
def log_path(series: Series) -> Path:
    return series.root / "production" / "auto_log.json"


def load_log(series: Series) -> dict[str, Any]:
    p = log_path(series)
    return read_json(p) if p.exists() else {"version": 1, "episodes": {}}


def _update(series: Series, n: int, fn: Callable[[dict[str, Any]], Any]) -> Any:
    with exclusive_lock(series.root / "production" / ".lock"):
        a = load_log(series)
        e = a["episodes"].setdefault(str(n), {})
        out = fn(e)
        atomic_write_json(log_path(series), a)
    return out


def auto_draft(series: Series, n: int) -> dict[str, Any] | None:
    """事前承認で通した下書き（sha256 つき）。事前承認が無効なら None（従来の approve-draft だけが有効）。"""
    if not standing_active(series, n)[0]:
        return None
    return (load_log(series)["episodes"].get(str(n)) or {}).get("draft")


def approve_draft(series: Series, n: int) -> dict[str, Any]:
    """事前承認の範囲で下書きを通す。検証（世界観・人物・形式の規則）に合格し、前の話が公開済みのときだけ。"""
    from .commit import plan_commit
    from .pipeline import plan_path, previous_done
    ok, why = standing_active(series, n)
    if not ok:
        raise AutoError(why)
    done, reasons = previous_done(series, n)
    if not done:
        raise AutoError("前の話が公開条件を満たしていない: " + " / ".join(reasons))
    p = plan_path(series, n)
    if not p.exists():
        raise AutoError(f"{series.rel(p)} がない")
    pc = plan_commit(series, json.loads(p.read_text(encoding="utf-8")))
    if not pc.ok:
        raise AutoError("下書きの検証に不合格: " + " / ".join(pc.errors[:5]))
    sha = publish.file_sha256(p)

    def f(e):
        e["draft"] = {"file": series.rel(p), "sha256": sha, "at": _now(), "by": "standing_approval"}
        return e["draft"]
    return _update(series, n, f)


# ---------------- 画像の試行回数・費用不明 ----------------
def before_paid_image(series: Series, n: int, slot: str) -> None:
    """有料の画像1枚を送る直前に呼ぶ（事前承認のときだけ）。試行回数の上限と、費用不明の失敗を確かめてから数える。"""
    if not standing_active(series, n)[0]:
        return
    from .media import load_records
    slots = load_records(series, n)["slots"]
    for s, ent in slots.items():
        for v in ent.get("versions", []):
            if not s.endswith("_start") or v.get("status") == "complete":
                continue
            if v.get("failure_kind") == "insufficient_balance":
                raise AutoError(f"{s}: 残高不足（課金なし）。入金するまで停止")
            if v.get("cost_usd") is None:
                raise AutoError(f"{s} の失敗した試行の課金結果が分からない（自動で再試行せず停止）")
    limit = int(load_standing(series).get("max_attempts_per_cut", 2))
    att0 = ((load_log(series)["episodes"].get(str(n)) or {}).get("attempts") or {})
    for s, k in att0.items():   # 送ったのに記録が無い（途中で止まった）＝課金結果不明
        if k > len(slots.get(s, {}).get("versions", [])):
            raise AutoError(f"{s} の送信 {k} 回に対して記録が足りない（課金結果不明。停止）")

    def f(e):
        att = e.setdefault("attempts", {})
        if att.get(slot, 0) >= limit:
            raise AutoError(f"{slot} の試行回数が上限 {limit} 回に達した（停止。自動の作り直しはしない）")
        att[slot] = att.get(slot, 0) + 1
    _update(series, n, f)


# ---------------- 品質確認 ----------------
def _image_targets(series: Series, n: int) -> dict[str, str]:
    from .media import load_records
    from .state import load_episodes
    ep = next((e for e in load_episodes(series) if e["episode_number"] == n), None)
    if ep is None:
        raise AutoError(f"第{n}話は登録されていない")
    rec = load_records(series, n)["slots"]
    out = {}
    for c in ep["cuts"]:
        slot = f"cut{c['cut_number']:02d}_start"
        vs = [v for v in rec.get(slot, {}).get("versions", []) if v.get("status") == "complete"]
        if not vs:
            raise AutoError(f"{slot} の採用画像がない")
        v = vs[-1]
        f = series.resolve(v["file"])
        if not f.exists() or publish.file_sha256(f) != v["sha256"]:
            raise AutoError(f"{v['file']} が手元に無いか、記録と一致しない")
        out[v["file"]] = v["sha256"]
    return out


def _video_targets(series: Series, n: int) -> dict[str, str]:
    mp = publish.package_dir(series, n) / "manifest.json"
    if not mp.exists():
        raise AutoError("投稿パッケージがない")
    man = read_json(mp)
    post = man["video"]["post"]
    if not post.get("checks_ok"):
        raise AutoError("投稿版の自動確認（finalize の仕様・音量・長さなど）に不合格")
    if publish.file_sha256(series.resolve(post["file"])) != post["sha256"]:
        raise AutoError("投稿版のファイルが manifest と一致しない")
    return {post["file"]: post["sha256"], "manifest": man["package_sha256"]}


def qa_record(series: Series, n: int, stage: str, *, passed: bool, checks: list[dict[str, Any]], notes: str = "") -> dict[str, Any]:
    """品質確認の結果を、確認した時点のファイルの sha256 に結びつけて残す。項目が1つでも不合格なら不合格。"""
    if stage not in ("images", "video"):
        raise AutoError("stage は images か video")
    if not checks:
        raise AutoError("確認項目がない")
    targets = _image_targets(series, n) if stage == "images" else _video_targets(series, n)
    ok = passed and all(c.get("ok") is True for c in checks)

    def f(e):
        e.setdefault("qa", {})[stage] = {"passed": ok, "targets": targets, "checks": checks, "notes": notes, "at": _now()}
        return e["qa"][stage]
    return _update(series, n, f)


def qa_ok(series: Series, n: int, stage: str) -> bool:
    q = ((load_log(series)["episodes"].get(str(n)) or {}).get("qa") or {}).get(stage)
    if not q or not q.get("passed"):
        return False
    try:
        cur = _image_targets(series, n) if stage == "images" else _video_targets(series, n)
    except AutoError:
        return False
    return cur == q["targets"]


def approve_publish(series: Series, n: int) -> dict[str, Any]:
    """事前承認の範囲で投稿版を承認する。画像・完成動画の品質確認に合格し、全素材が保存・照合済みのときだけ。"""
    from .media import load_records
    if n in publish.held_episodes(series):
        raise AutoError(f"第{n}話は公開保留中（publish/config.json の next_episode_gate.held_episodes）。承認しない")
    ok, why = standing_active(series, n)
    if not ok:
        raise AutoError(why)
    for st in ("images", "video"):
        if not qa_ok(series, n, st):
            raise AutoError(f"品質確認（{st}）が合格していない、または確認後にファイルが変わった")
    vs = [v for s in load_records(series, n)["slots"].values() for v in s.get("versions", []) if v.get("status") == "complete"]
    if any((v.get("storage") or {}).get("status") != "persisted" for v in vs):
        raise AutoError("保存先（Google ドライブ）への保存・照合が済んでいない素材がある")
    man = read_json(publish.package_dir(series, n) / "manifest.json")
    sh = publish.file_sha256(standing_path(series))[:12]
    return publish.approve(series, n, man["video"]["post"]["sha256"], note=f"standing_approval {sh}（品質確認 合格）")


# ---------------- 同時実行の防止（main 上のロックファイルを PR のマージで取る） ----------------
# GitHub の ref を API で直接作ることはこの環境では許されないため、production/lock.json を変える PR をマージして取る。
# 2つの実行が同時に取ろうとしても、同じ行を違う内容に変える PR は後の方が競合してマージできない（＝取れずに停止）。
def _gh(args: list[str], input_text: str | None = None) -> str:
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=120, input=input_text)
    if r.returncode != 0:
        raise subprocess.CalledProcessError(r.returncode, ["gh", "api", *args], r.stdout, r.stderr)
    return r.stdout


def _git(args: list[str]) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise AutoError(f"git {' '.join(args[:2])} に失敗: {(r.stderr or r.stdout)[:300]}")
    return r.stdout


def lock_file(series: Series) -> Path:
    return series.root / "production" / "lock.json"


def lock_status(series: Series, *, gh=_gh) -> dict[str, Any] | None:
    """main 上のロック（持ち主が無ければ None）。読めなければ状態不明として止める。"""
    path = f"series/{series.id}/production/lock.json"
    try:
        d = json.loads(gh([f"repos/{{owner}}/{{repo}}/contents/{path}?ref=main"]))
    except subprocess.CalledProcessError as e:
        if "404" in (e.stderr or "") + (e.stdout or ""):
            return None
        raise AutoError(f"ロックの状態を確認できない: {(e.stderr or str(e))[:200]}") from e
    import base64
    cur = json.loads(base64.b64decode(d["content"]).decode())
    return cur if cur.get("holder") else None


def _lock_branch_name(content: dict[str, Any], title: str) -> str:
    """ロック専用の一時ブランチ名（毎回新しい名前なので強制 push は要らない）。"""
    who = content.get("holder") or content.get("last_holder") or "holder"
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", str(who)).strip("-.")[:40] or "holder"
    kind = "unlock" if content.get("holder") is None else "lock"
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d%H%M%S%f")
    return f"lock/{slug}-{kind}-{stamp}"


def _write_lock_and_merge(series: Series, content: dict[str, Any], title: str, branch: str | None = None, *,
                          gh, git, wait) -> str:
    """lock.json だけを変える PR を作ってマージする。

    呼び出し元の作業ブランチと作業ツリーには一切触れない（2026-12-05、作業ブランチを main に戻して
    未マージのコミットが外れた事故の再発防止）。origin/main から一時的な作業ディレクトリ（git worktree）を作り、
    ロック専用の新しいブランチ（lock/<持ち主>-<lock|unlock>-<時刻>）でコミットして push する（強制 push なし）。
    引数 branch は互換のために残すが使わない。戻り値はロック専用ブランチ名。"""
    del branch
    lock_branch = _lock_branch_name(content, title)
    top = Path(git(["rev-parse", "--show-toplevel"]).strip())
    rel = lock_file(series).resolve().relative_to(top.resolve())
    git(["fetch", "-q", "origin", "main"])
    tmp = Path(tempfile.mkdtemp(prefix="storyengine-lock-"))
    wt = tmp / "wt"
    git(["worktree", "add", "-q", "--detach", str(wt), "origin/main"])
    try:
        target = wt / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        git(["-C", str(wt), "add", str(rel)])
        git(["-C", str(wt), "commit", "-q", "-m", title])
        git(["-C", str(wt), "push", "-q", "origin", f"HEAD:refs/heads/{lock_branch}"])
    finally:
        try:
            git(["worktree", "remove", "--force", str(wt)])
        except AutoError:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
    pr = json.loads(gh(["-X", "POST", "repos/{owner}/{repo}/pulls", "-f", f"title={title}", "-f", f"head={lock_branch}",
                        "-f", "base=main", "-f", "body=自動制作のロック（production/lock.json だけ）"]))["number"]
    try:
        merge_record_pr(series, 0, pr, gh=gh, wait=wait)
    except (AutoError, subprocess.CalledProcessError) as e:
        try:   # 競合して取れなかった PR は閉じる（main は変わっていない）
            gh(["-X", "PATCH", f"repos/{{owner}}/{{repo}}/pulls/{pr}", "-f", "state=closed"])
        except subprocess.CalledProcessError:
            pass
        raise AutoError(f"ロックの PR をマージできなかった（別の実行が先に取った可能性）: {e}") from None
    return lock_branch


def other_locks(series: Series, *, gh=_gh) -> list[str]:
    """ほかの作品の実行がロックを持っていないか（作品をまたいで同時に動かさない。共有の予算を守るため）。"""
    root = series.root.parent
    held = []
    for d in sorted(root.iterdir()) if root.is_dir() else []:
        if d.is_dir() and d.resolve() != series.root.resolve() and d.name != series.id and (d / "series.json").exists():
            path = f"series/{d.name}/production/lock.json"
            try:
                raw = json.loads(gh([f"repos/{{owner}}/{{repo}}/contents/{path}?ref=main"]))
            except subprocess.CalledProcessError as e:
                if "404" in (e.stderr or "") + (e.stdout or ""):
                    continue
                raise AutoError(f"{d.name} のロックの状態を確認できない（停止）") from e
            import base64
            cur = json.loads(base64.b64decode(raw["content"]).decode())
            if cur.get("holder"):
                held.append(f"{d.name}: {cur['holder']}")
    return held


def lock_acquire(series: Series, holder: str, branch: str, *, gh=_gh, git=_git, wait=time.sleep) -> dict[str, Any]:
    if not holder:
        raise AutoError("ロックの持ち主（--holder）が必要")
    cur = lock_status(series, gh=gh)
    if cur:
        raise AutoError(f"別の実行がロックを持っている（{cur}）。奪わずに停止")
    others = other_locks(series, gh=gh)
    if others:
        raise AutoError(f"ほかの作品の実行が動いている（{', '.join(others)}）。同時に動かさず停止")
    _write_lock_and_merge(series, {"holder": holder, "at": _now()}, f"auto lock: {holder}", branch, gh=gh, git=git, wait=wait)
    cur = lock_status(series, gh=gh)
    if not cur or cur.get("holder") != holder:
        raise AutoError(f"ロックを取れなかった（現在: {cur}）。停止")
    others = other_locks(series, gh=gh)   # 同時に取った場合は、こちらが外して止まる（両方止まっても安全側）
    if others:
        lock_release(series, holder, branch, gh=gh, git=git, wait=wait)
        raise AutoError(f"ほかの作品と同時にロックを取った（{', '.join(others)}）。外して停止")
    return cur


def lock_release(series: Series, holder: str, branch: str, *, gh=_gh, git=_git, wait=time.sleep) -> bool:
    cur = lock_status(series, gh=gh)
    if cur is None:
        return False
    if cur.get("holder") != holder:
        raise AutoError(f"ロックの持ち主が違う（{cur.get('holder')}）。外さない")
    _write_lock_and_merge(series, {"holder": None, "released_at": _now(), "last_holder": holder},
                          f"auto unlock: {holder}", branch, gh=gh, git=git, wait=wait)
    return True



# ---------------- 公開日（暦）: 月をまたいでも一定間隔。時刻は利用者が決める ----------------
JST = _dt.timezone(_dt.timedelta(hours=9))


def calendar_path(series: Series) -> Path:
    return series.root / "production" / "publish_calendar.json"


def load_calendar(series: Series) -> dict[str, Any] | None:
    p = calendar_path(series)
    return read_json(p) if p.exists() else None


def slot_date(series: Series, n: int) -> _dt.date | None:
    """第n話の公開日（日本時間の日付）。first_date + (n - first_episode) * interval_days。"""
    c = load_calendar(series)
    if not c or not c.get("enabled"):
        return None
    ov = (c.get("date_overrides") or {}).get(str(n))   # 話ごとの公開日の例外（利用者の指示があるときだけ。ほかの話の日付は動かさない）
    if ov:
        return _dt.date.fromisoformat(ov)
    first = _dt.date.fromisoformat(c["first_date"])
    return first + _dt.timedelta(days=int(c.get("interval_days", 3)) * (n - int(c.get("first_episode", 1))))


def slot_at(series: Series, n: int) -> _dt.datetime | None:
    """第n話の公開日時（publish_time が未設定なら None＝まだ公開しない）。"""
    d, c = slot_date(series, n), load_calendar(series) or {}
    t = c.get("publish_time")
    if d is None or not t:
        return None
    hh, mm = (int(x) for x in t.split(":"))
    return _dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=JST)


def publish_targets(series: Series, n: int) -> list[str]:
    """第n話でまだ記録のない公開先（台帳の名前）。YouTube は送信先チャンネル（チャンネル ID で固定）の台帳名。
    calendar.skip_platforms（例: 第1・2話の Instagram は投稿済みで再投稿しない）は除く。"""
    from . import youtube
    c = load_calendar(series) or {}
    yt = youtube.channel_cfg(series, active_channel(series))["ledger_platform"]
    want = [yt if p == "youtube" else p for p in load_standing(series).get("platforms", [])]
    skip = set((c.get("skip_platforms") or {}).get(str(n), []))
    skip |= publish.manual_pending(series, n)   # 手動投稿に切り替えた投稿先は自動で送らない
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    posts = e.get("posts") or {}
    # YouTube の予約公開（publishAt）を設定済みの話は、YouTube 側が公開する。ここでは送らない（auto tick が公開を確かめて記録する）
    if ((e.get("uploads") or {}).get(yt) or {}).get("publish_at"):
        skip.add(yt)
    return [p for p in want if p not in posts and p not in skip]


def scheduler_path(series: Series) -> Path:
    return series.root / "production" / "scheduler.json"


def load_scheduler(series: Series) -> dict[str, Any]:
    """Actions の定期処理（auto tick）の設定。enabled=true の間、公開・予約・記録・後処理は tick だけが行い、
    Claude の定期実行（auto next）は公開を返さない（二重公開を防ぐ）。無い・false なら従来どおり。"""
    p = scheduler_path(series)
    return read_json(p) if p.exists() else {"enabled": False}


def scheduler_enabled(series: Series) -> bool:
    return bool(load_scheduler(series).get("enabled"))


def scheduled_unconfirmed(series: Series, n: int, now: _dt.datetime | None = None) -> str | None:
    """第n話に予約公開（uploads.*.publish_at）があり、その時刻を過ぎたのに公開の記録（posts）がない投稿先。"""
    if n < 1 or not scheduler_enabled(series):
        return None
    now = now or _dt.datetime.now(_dt.timezone.utc)
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    for pf, up in (e.get("uploads") or {}).items():
        at = up.get("publish_at")
        if at and pf not in (e.get("posts") or {}) and \
                _dt.datetime.fromisoformat(at.replace("Z", "+00:00")) <= now:
            return pf
    return None


def active_channel(series: Series) -> str:
    return (publish.publish_config(series).get("youtube") or {}).get("active_channel", "legacy")


def publish_allowed(series: Series, n: int) -> tuple[bool, str]:
    """公開してよいか: 事前承認（第3話から）か、暦で個別に承認された既存アップロード（approved_existing）か。"""
    ok, why = standing_active(series, n)
    if ok:
        return True, ""
    c = load_calendar(series) or {}
    if n in [int(x) for x in (c.get("approved_existing") or {}).get("episodes", [])] and \
            (c.get("approved_existing") or {}).get("approved_by_user_at"):
        return True, ""
    return False, why


def published_today(series: Series, now: _dt.datetime) -> list[int]:
    """今日（日本時間）すでに公開を記録した話。1日に2本は出さない（遅れた回をまとめて出さない）。"""
    today = now.astimezone(JST).date()
    out = []
    for k, e in publish.load_ledger(series)["episodes"].items():
        for pf, post in (e.get("posts") or {}).items():
            at = post.get("at") or post.get("recorded_at")
            if at and _dt.datetime.fromisoformat(at).astimezone(JST).date() == today:
                out.append(int(k))
    return sorted(set(out))


def publish_due(series: Series, now: _dt.datetime | None = None) -> dict[str, Any] | None:
    """今公開すべき話（なければ None）。公開日時を過ぎ、未公開の先がある一番小さい話を1本だけ。
    その話が未完成（承認前）なら公開しない（{"blocked": 理由}）。"""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    if not load_calendar(series):
        return None
    led = publish.load_ledger(series)["episodes"]
    from .state import load_episodes
    eps = sorted({e["episode_number"] for e in load_episodes(series)} | {int(k) for k in led})
    held = publish.held_episodes(series)
    for n in eps:
        if n in held:   # 公開保留中の話は公開しない（次の話の公開を妨げない）
            continue
        at = slot_at(series, n)
        if at is None:
            return None if slot_date(series, n) is None else {"episode": n, "blocked": "公開時刻が未設定"}
        targets = publish_targets(series, n)
        if ig_backlog_enabled(series):   # Instagram は確認できたときに古い順で送る（tick の ig_check）。ここでは待たない
            targets = [t for t in targets if t != "instagram"]
        if not targets:
            continue
        if now < at:
            return None
        if [m for m in published_today(series, now) if m != n]:   # 同じ話の別の投稿先（予約公開の後の Instagram など）は続けてよい
            return {"episode": n, "blocked": "今日はすでに1話公開した（遅れた回をまとめて出さない）"}
        ok, why = publish_allowed(series, n)
        st = (led.get(str(n)) or {}).get("status")
        if not ok:
            return {"episode": n, "blocked": why}
        if st not in ("approved", "published"):
            return {"episode": n, "blocked": f"第{n}話は未完成（{st or '未登録'}）。公開しない"}
        return {"episode": n, "targets": targets, "slot": at.isoformat()}
    return None


def ig_backlog_cfg(series: Series) -> dict[str, Any]:
    """publish/config.json の instagram_backlog（利用者の指示 2026-12-11）。enabled の間、Instagram は公開日時に送らず、
    接続を確かめられたときに YouTube 公開済みの話を古い順に1本ずつ送る。"""
    return publish.publish_config(series).get("instagram_backlog") or {}


def ig_backlog_enabled(series: Series) -> bool:
    return bool(ig_backlog_cfg(series).get("enabled"))


def ig_backlog(series: Series) -> list[int]:
    """YouTube（送信先チャンネル）で公開済み・承認済みで、Instagram が未記録の話（古い順）。
    calendar.skip_platforms・手動投稿へ切り替えた話は除く（publish_targets と同じ判定）。"""
    from . import youtube
    if "instagram" not in load_standing(series).get("platforms", []):
        return []
    ypf = youtube.channel_cfg(series, active_channel(series))["ledger_platform"]
    out = []
    for k, e in sorted(publish.load_ledger(series)["episodes"].items(), key=lambda kv: int(kv[0])):
        if e.get("status") not in ("approved", "published") or ypf not in (e.get("posts") or {}):
            continue
        if "instagram" in publish_targets(series, int(k)):
            out.append(int(k))
    return out


def production_due(series: Series, n: int, now: _dt.datetime | None = None) -> tuple[bool, str]:
    """第n話の制作を始めてよい時期か（暦があるとき）: 公開日の lead_days 日前から。"""
    c = load_calendar(series)
    if not c:
        return True, ""
    d = slot_date(series, n)
    if d is None:
        return False, "公開日の暦が無効"
    now = (now or _dt.datetime.now(_dt.timezone.utc)).astimezone(JST)
    start = _dt.datetime(d.year, d.month, d.day, tzinfo=JST) - _dt.timedelta(days=int(c.get("lead_days", 3)))
    if now < start:
        return False, f"第{n}話の制作開始は {start.date().isoformat()} 以降（公開日 {d.isoformat()}）"
    return True, ""

# ---------------- 次に何をするか ----------------
def next_action(series: Series, *, remote_branches=None, open_pr_titles=None,
                now: _dt.datetime | None = None) -> dict[str, Any]:
    """定期実行の入口（読み取りだけ）。制作中の話があれば再開、なければ間隔を満たすときだけ新しい話。"""
    from . import pipeline, exceptions
    from .state import load_episodes
    work = budget.work_of(budget.load()[0], series.id)
    if exceptions.is_paused(work):
        return {"action": "idle", "reason": f"{work} は利用者の「停止」で止めている（「再開 {work}」で再開）"}
    pd = None if scheduler_enabled(series) else publish_due(series, now)   # 有効なら公開は Actions の tick だけ
    if pd and not pd.get("blocked"):
        return {"action": "publish", "episode": pd["episode"], "targets": pd["targets"], "slot": pd["slot"]}
    ppd = None if scheduler_enabled(series) else post_publish_due(series, now)   # 有効なら後処理も tick が行い、制作は待たない
    if ppd:   # 公開済みの話の後処理（再生リスト・旧チャンネル）が残っている。済めば次の auto next で制作へ進む
        return {"action": "post_publish", "episode": ppd[0], "steps": post_publish_state(series, ppd[0], now)}
    eps = {e["episode_number"] for e in load_episodes(series)}
    latest = max(eps, default=0)
    led = publish.load_ledger(series)["episodes"]
    req = set((pipeline.gate_policy(series).get("required_platforms")) or [])
    held = publish.held_episodes(series)
    for n in (latest, latest + 1):
        if n < 1 or n in held:   # 公開保留中の話は再開しない（素材はそのまま）
            continue
        active, why = standing_active(series, n)
        posted = set(((led.get(str(n)) or {}).get("posts") or {}).keys())
        if load_calendar(series) and (led.get(str(n)) or {}).get("status") in ("approved", "published"):
            continue   # 制作は終わり、暦の公開日時を待っている（公開は publish_due が扱う）
        in_progress = (n in eps or pipeline.plan_path(series, n).exists()) and not (req and req <= posted)
        if in_progress:
            if not active:
                return {"action": "manual", "episode": n, "reason": f"第{n}話は制作中。{why}（従来の承認制で進める）"}
            stage = pipeline.status(series, n)["stopped_at"]
            if n not in eps and stage == "previous":
                w = scheduled_unconfirmed(series, n - 1, now)
                if w:   # 前の話は予約公開の時刻を過ぎたが、Actions の確認・記録がまだ main にない
                    vid = (((led.get(str(n - 1)) or {}).get("uploads") or {}).get(w) or {}).get("video_id")
                    return {"action": "sync", "episode": n - 1, "platform": w, "video_id": vid,
                            "reason": f"第{n - 1}話は予約公開の時刻を過ぎたが公開の記録がまだない（auto sync-tick で確認・記録してから制作へ）"}
                # 下書き（plans/）だけがあり、前の話の公開を待っている: 制作できることはないので待つ（停止・ロック保持にしない）
                return {"action": "idle", "episode": n, "reason": f"第{n}話の下書きは前の話の公開待ち"}
            if n not in eps:
                ok, why = production_due(series, n, now)
                if not ok:
                    return {"action": "idle", "episode": n, "reason": why}
            return {"action": "resume", "episode": n, "stage": stage}
    if load_calendar(series) is None:
        d = pipeline.schedule_due(series)
        if not d["due"]:
            return {"action": "idle", "reason": f"次の開始は {d['next_due_at']} 以降" if d["enabled"] else "定期実行は無効"}
    nd = pipeline.next_draft(series, remote_branches=remote_branches, open_pr_titles=open_pr_titles)
    if nd["action"] != "write_draft":
        why = nd["reason"] + (f"／公開: {pd['blocked']}" if pd and pd.get("blocked") else "")
        return {"action": "idle", "reason": why}
    ok, why = production_due(series, nd["episode"], now)
    if not ok:
        return {"action": "idle", "reason": why + (f"／公開: {pd['blocked']}" if pd and pd.get("blocked") else "")}
    active, why = standing_active(series, nd["episode"])
    return {"action": "new" if active else "draft_only", "episode": nd["episode"], "branch": nd["branch"],
            "reason": "" if active else why}


# ---------------- 記録 PR の自動マージ（指定ファイルだけ） ----------------
def merge_allowlist(series: Series, n: int) -> list[str]:
    """n=0 はロックだけ。自動マージしてよいファイル（その話の制作記録・出力と、台帳・履歴・引き継ぎ）。コード・設定・承認ルール・ワークフローは含めない。"""
    s = f"series/{series.id}"
    if n == 0:
        return [f"{s}/production/lock.json"]
    p = f"ep{n:03d}"
    return [f"{s}/plans/{p}.json", f"{s}/episodes/{p}/*", f"{s}/state.json",
            f"{s}/edits/{p}_roughcut.json", f"{s}/edits/{p}_covers.json", f"{s}/edits/{p}_publish.json",
            f"{s}/media/{p}/records.json", f"{s}/publish/{p}/*", f"{s}/publish/ledger.json",
            f"{s}/production/auto_log.json", f"{s}/production/schedule.json", f"{s}/production/lock.json",
            f"{s}/production/analytics.json", f"{s}/production/experiments.json",
            "budget/reservations.json", "budget/exceptions.json",
            "docs/HANDOFF.md"]


def check_pr_files(series: Series, n: int, files: list[dict[str, Any]], allow: list[str] | None = None) -> list[str]:
    allow = allow if allow is not None else merge_allowlist(series, n)
    bad = []
    for f in files:
        name = f["filename"]
        if f.get("status") in ("removed", "renamed") or not any(fnmatch.fnmatchcase(name, a) for a in allow):
            bad.append(name)
    return bad


def merge_record_pr(series: Series | None, n: int, pr: int, *, gh=_gh, wait=time.sleep,
                    allow: list[str] | None = None) -> dict[str, Any]:
    info = json.loads(gh([f"repos/{{owner}}/{{repo}}/pulls/{pr}"]))
    if info["base"]["ref"] != "main" or info["state"] != "open":
        raise AutoError("main 向けの開いた PR ではない")
    files = json.loads(gh(["--paginate", f"repos/{{owner}}/{{repo}}/pulls/{pr}/files?per_page=100"]))
    bad = check_pr_files(series, n, files, allow)
    if bad or not files:
        raise AutoError("自動マージできないファイルを含む: " + ", ".join(bad[:10]))
    for _ in range(12):
        info = json.loads(gh([f"repos/{{owner}}/{{repo}}/pulls/{pr}"]))
        if info.get("mergeable") is not None:
            break
        wait(5)
    if info.get("mergeable") is not True:
        raise AutoError("PR をマージできる状態か分からない（停止）")
    head = info["head"]["sha"]
    r = json.loads(gh(["-X", "PUT", f"repos/{{owner}}/{{repo}}/pulls/{pr}/merge", "-f", "merge_method=merge", "-f", f"sha={head}"]))
    if not r.get("merged"):
        raise AutoError("マージできなかった")
    return {"pr": pr, "merged": True, "files": [f["filename"] for f in files]}


# ---------------- 自動公開（Actions の起動・結果の取得・照合） ----------------
def _job_log(gh, job_id: int, wait, tries: int = 8) -> str:
    """ジョブログを取る。新しい gh は色の制御文字を含む応答を出力しない（--allow-escape-sequences が必要）ので、
    そう言われたら付けて取り直す。完了直後はログがまだ用意されていないことがあるので、間を置いて取り直す。"""
    import subprocess
    path = f"repos/{{owner}}/{{repo}}/actions/jobs/{job_id}/logs"
    extra: list[str] = []
    for i in range(tries):
        try:
            return gh(extra + [path])
        except subprocess.CalledProcessError as ex:
            if "allow-escape-sequences" in str(ex.stderr or "") and not extra:
                extra = ["--allow-escape-sequences"]
                continue
            if i == tries - 1:
                raise
            wait(15)
    return ""


def dispatch(workflow: str, n: int, sha16: str, mode: str, *, gh=_gh, wait=time.sleep, polls: int = 120,
             channel: str | None = None) -> dict[str, Any] | None:
    """main 上のワークフローを起動し、結果行を返す。結果が取れなければ None（＝結果不明。再送しない）。
    channel は YouTube の送信先（publish/config.json の channels のキー。ID は設定で固定）。"""
    import secrets
    rid = secrets.token_hex(16)
    extra = ["-f", f"inputs[channel]={channel}"] if channel else []
    gh(["-X", "POST", f"repos/{{owner}}/{{repo}}/actions/workflows/{workflow}.yml/dispatches", "-f", "ref=main",
        "-f", f"inputs[episode]={n}", "-f", f"inputs[sha]={sha16}", "-f", f"inputs[mode]={mode}", "-f", f"inputs[request_id]={rid}"]
       + extra)
    run = None
    for _ in range(polls):
        runs = json.loads(gh([f"repos/{{owner}}/{{repo}}/actions/workflows/{workflow}.yml/runs?per_page=20"]))["workflow_runs"]
        run = next((r for r in runs if rid in (r.get("display_title") or "")), None)
        if run and run["status"] == "completed":
            break
        wait(10)
    if not run or run["status"] != "completed":
        return None
    jobs = json.loads(gh([f"repos/{{owner}}/{{repo}}/actions/runs/{run['id']}/jobs"]))["jobs"]
    prefix = "YOUTUBE_RESULT" if workflow.startswith("youtube") else "INSTAGRAM_RESULT"
    logs = {j["id"]: _job_log(gh, j["id"], wait) for j in jobs}
    for j in jobs:
        log = logs[j["id"]]
        for line in log.splitlines():
            i = line.find(f"{prefix} {rid} ")
            if i != -1:
                res = json.loads(line[i + len(prefix) + len(rid) + 2:])
                res["_request_id"] = rid
                res["_log"] = log
                return res
    err = ""
    for j in jobs:
        for line in logs[j["id"]].splitlines():
            if "エラー:" in line:
                err = line[line.find("エラー:"):][:300]
    return {"status": "no_result", "conclusion": run.get("conclusion"), "_request_id": rid, "error": err}


def manual_fallback(series: Series, n: int) -> list[str]:
    """暦の manual_fallback: 自動送信に失敗したら手動投稿へ切り替える投稿先（利用者がその回だけ決める）。"""
    return list(((load_calendar(series) or {}).get("manual_fallback") or {}).get(str(n), []))


def publish_episode(series: Series, n: int, *, gh=_gh, wait=time.sleep, polls: int = 120,
                    targets: list[str] | None = None) -> dict[str, Any]:
    """事前承認（または暦で個別に承認された既存アップロード）の範囲で、YouTube（送信先チャンネル）・Instagram に
    公開して記録する。記録済みの投稿先・calendar.skip_platforms は送らない。
    YouTube は、非公開アップロードの記録があれば再送せずに公開範囲だけ変える（mode=publish）。無ければ auto。
    結果が分からないときは再送せず、find（読み取り）で既存の投稿を照合し、見つかれば記録、無ければ停止。"""
    from . import instagram, youtube
    ok, why = publish_allowed(series, n)
    if not ok:
        raise AutoError(why)
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    if e.get("status") not in ("approved", "published"):
        raise AutoError(f"第{n}話は承認されていない")
    sha = e["approved"]["post_sha256"]
    ch = active_channel(series)
    ypf = youtube.channel_cfg(series, ch)["ledger_platform"]
    out: dict[str, Any] = {}
    for pf in publish_targets(series, n):
        if targets is not None and pf not in targets:
            continue
        is_yt = pf == ypf
        wf = "youtube-publish" if is_yt else f"{pf}-publish"
        has_upload = is_yt and ypf in (e.get("uploads") or {})
        mode = ("publish" if has_upload else "auto") if is_yt else "publish"
        kw = {"channel": ch} if is_yt else {}
        res = dispatch(wf, n, sha[:16], mode, gh=gh, wait=wait, polls=polls, **kw)
        if res is None or res.get("status") not in ("published", "auto_published"):
            found = dispatch(wf, n, sha[:16], "find", gh=gh, wait=wait, polls=polls, **kw)
            if not found or not found.get("match"):
                if not is_yt and pf in manual_fallback(series, n):
                    # 利用者が決めた手動投稿への切り替え（自動は1回だけ。以後は送らない。投稿は利用者が確認してから）
                    why = (res or {}).get("error") or (res or {}).get("status") or "結果なし"
                    publish.mark_manual_pending(series, n, pf, f"自動送信が失敗: {why}")
                    out[pf] = {"url": None, "manual": "pending", "error": str(why)[:200]}
                    continue
                raise AutoError(f"{pf} の結果が分からず、既存の投稿も見つからない（再送せず停止）: {res and res.get('status')}")
            m = found["match"]
            if is_yt and m.get("privacy") != "public":
                raise AutoError(f"YouTube に非公開の動画 {m.get('video_id')} が見つかった（公開・再送はせず停止）")
            publish.record_post(series, n, pf, url=m["url"], post_id=m["id"], verification=f"found:{found['_request_id']}")
            out[pf] = {"url": m["url"], "verified": "found"}
        else:
            tmp = series.root / "production" / f".{pf}-{res['_request_id']}.log"
            tmp.write_text(res["_log"], encoding="utf-8")
            try:
                if is_yt:
                    youtube.record_from_log(series, n, tmp, res["_request_id"], channel=ch)
                else:
                    instagram.record_from_log(series, n, tmp, res["_request_id"])
            finally:
                tmp.unlink(missing_ok=True)
            out[pf] = {"url": res.get("url") or res.get("permalink"), "verified": "actions_result"}
        if is_yt:
            # 再生リスト・旧チャンネルの非公開は、ここでは行わない。Actions は main を読むので、この記録が main に
            # 入る前に起動すると「公開記録なし」で断られる（2026-12-06 第1話）。記録 PR のマージ後に auto post-publish で行う
            out[pf]["post_publish"] = "pending"
    return out


# ---------------- 公開の後処理（再生リスト・旧チャンネルの非公開）。公開記録が main に入ってから ----------------
POST_STEPS = ("playlist", "legacy")
POST_DONE = {"playlist": "playlist_added", "legacy": "legacy_private"}
POST_RETRY_HOURS = 20     # 失敗した後処理は、次の日の定期実行まで送り直さない（短い間隔で繰り返さない）


def remote_post(series: Series, n: int, platform: str, *, gh=_gh) -> dict[str, Any] | None:
    """main 上の承認台帳にある第n話の公開記録（Actions が読むのと同じもの）。読めなければ止める。"""
    import base64
    path = f"series/{series.id}/publish/ledger.json"
    try:
        raw = json.loads(gh([f"repos/{{owner}}/{{repo}}/contents/{path}?ref=main"]))
    except subprocess.CalledProcessError as e:
        raise AutoError(f"main の承認台帳を読めない（後処理しない）: {(e.stderr or str(e))[:200]}") from e
    if raw.get("content"):
        text = base64.b64decode(raw["content"]).decode()
    else:   # 1MB を超えると contents API は本文を返さない
        text = gh(["-H", "Accept: application/vnd.github.raw", f"repos/{{owner}}/{{repo}}/contents/{path}?ref=main"])
    led = json.loads(text)
    return ((led.get("episodes", {}).get(str(n)) or {}).get("posts") or {}).get(platform)


def _post_history(series: Series, n: int) -> list[dict[str, Any]]:
    return (publish.load_ledger(series)["episodes"].get(str(n)) or {}).get("history") or []


def post_publish_state(series: Series, n: int, now: _dt.datetime | None = None) -> dict[str, str]:
    """後処理ごとの状態: done（済み）／todo（未実施）／wait（失敗後、POST_RETRY_HOURS 以内）／skip（対象外）。"""
    from . import youtube
    now = now or _dt.datetime.now(_dt.timezone.utc)
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    ch = active_channel(series)
    ypf = youtube.channel_cfg(series, ch)["ledger_platform"]
    post = (e.get("posts") or {}).get(ypf)
    out: dict[str, str] = {}
    for step in POST_STEPS:
        if not post or not post.get("post_id"):
            out[step] = "skip"
            continue
        if step == "playlist" and not (youtube.channel_cfg(series, ch).get("playlist") or {}).get("title"):
            out[step] = "skip"
            continue
        if step == "legacy" and (ch == "legacy" or "youtube" not in (e.get("posts") or {})):
            out[step] = "skip"
            continue
        hist = [h for h in _post_history(series, n) if h.get("step") == step or h.get("event") == POST_DONE[step]]
        if any(h.get("event") == POST_DONE[step] for h in hist):
            out[step] = "done"
            continue
        tries = [h for h in hist if h.get("event") == "post_publish_failed"]
        if tries and now - _dt.datetime.fromisoformat(tries[-1]["at"]) < _dt.timedelta(hours=POST_RETRY_HOURS):
            out[step] = "wait"
        else:
            out[step] = "todo"
    return out


def post_publish_due(series: Series, now: _dt.datetime | None = None) -> list[int]:
    """後処理が残っていて、今送ってよい話（定期実行の最後に見る）。"""
    eps = sorted(int(k) for k in publish.load_ledger(series)["episodes"])
    return [n for n in eps if "todo" in post_publish_state(series, n, now).values()]


def post_publish(series: Series, n: int, *, gh=_gh, wait=time.sleep, polls: int = 120,
                 now: _dt.datetime | None = None) -> dict[str, Any]:
    """公開済みの第n話の後処理。順序: 公開記録が main にあること（Actions はそれを読む）→ 再生リスト → 旧チャンネルの非公開。
    新チャンネルで public であることは、hide-legacy が送る前に YouTube で確かめる。
    - 済んだもの・失敗から POST_RETRY_HOURS 以内のものは送らない（重複・短い間隔の繰り返しを防ぐ）。
    - 後処理の失敗は公開の失敗ではない。例外にせず結果を返し、台帳の履歴に残す（ロックは通常どおり外してよい）。"""
    from . import youtube
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    ch = active_channel(series)
    ypf = youtube.channel_cfg(series, ch)["ledger_platform"]
    post = (e.get("posts") or {}).get(ypf)
    if not post or not post.get("post_id"):
        raise AutoError(f"第{n}話は {ypf} の公開記録がない（後処理しない）")
    rp = remote_post(series, n, ypf, gh=gh)
    if not rp or rp.get("post_id") != post["post_id"]:
        raise AutoError(f"第{n}話の公開記録がまだ main に入っていない（記録 PR をマージしてから後処理する）")
    sha16 = e["approved"]["post_sha256"][:16]
    state = post_publish_state(series, n, now)
    out: dict[str, Any] = {"episode": n, "video_id": post["post_id"], "steps": {}}
    for step in POST_STEPS:
        if state[step] != "todo":
            out["steps"][step] = {"status": state[step]}
            continue
        mode, chan = ("playlist", ch) if step == "playlist" else ("hide-legacy", "legacy")
        res = dispatch("youtube-publish", n, sha16, mode, gh=gh, wait=wait, polls=polls, channel=chan)
        st = (res or {}).get("status", "unknown")
        good = {"playlist": "in_playlist", "legacy": "hidden"}[step]
        rid = (res or {}).get("_request_id")
        if st == good:
            kw = {"platform": ypf, "playlist_id": res.get("playlist_id"), "added": res.get("added")} if step == "playlist" \
                else {"platform": "youtube", "video_id": res.get("video_id")}
            publish.record_event(series, n, POST_DONE[step], step=step, request_id=rid, **kw)
            out["steps"][step] = {"status": "done", "request_id": rid}
        else:
            err = (res or {}).get("error") or ("結果不明（Actions の結果が取れない）" if res is None else st)
            publish.record_event(series, n, "post_publish_failed", step=step, request_id=rid, error=str(err)[:300])
            out["steps"][step] = {"status": "failed", "request_id": rid, "error": str(err)[:300]}
    out["complete"] = all(v["status"] in ("done", "skip") for v in out["steps"].values())
    return out


# ---------------- 分析（読み取りだけ。公開7日後と月末） ----------------
def analytics_path(series: Series) -> Path:
    return series.root / "production" / "analytics.json"


def load_analytics(series: Series) -> dict[str, Any]:
    p = analytics_path(series)
    return read_json(p) if p.exists() else {"note": "公開7日後と月末の指標（読み取りだけ）。analytics_state: ok／no_rows＝行なし（原因未確定。経過日数で決めない）／unavailable＝取得できなかった（エラー内容を残す）。judgement=hold は判断保留（再生100未満などの目安。実測値は残す）。取れない項目は 0 とは扱わない。", "records": []}


def analytics_due(series: Series, now: _dt.datetime | None = None) -> list[dict[str, Any]]:
    """集計すべき（話, 種類）。day7＝公開から7日以上たった最初の1回、month_end＝月末日（日本時間）に公開済みの全話。"""
    from . import youtube
    now = now or _dt.datetime.now(_dt.timezone.utc)
    pf = youtube.channel_cfg(series, active_channel(series))["ledger_platform"]
    have = {(r["episode"], r["kind"]) for r in load_analytics(series)["records"]}
    j = now.astimezone(JST)
    month_end = (j + _dt.timedelta(days=1)).month != j.month
    out = []
    for k, e in sorted(publish.load_ledger(series)["episodes"].items(), key=lambda x: int(x[0])):
        post = (e.get("posts") or {}).get(pf)
        if not post:
            continue
        n = int(k)
        if now >= _dt.datetime.fromisoformat(post["at"]) + _dt.timedelta(days=7) and (n, "day7") not in have:
            out.append({"episode": n, "kind": "day7"})
        if month_end and (n, f"month_end:{j:%Y-%m}") not in have:
            out.append({"episode": n, "kind": f"month_end:{j:%Y-%m}"})
    return out


def collect_analytics(series: Series, n: int, kind: str, *, gh=_gh, wait=time.sleep, polls: int = 60) -> dict[str, Any]:
    """stats（読み取り）を1回だけ動かして記録する。結果が取れなければ記録せず止める（推測で埋めない）。"""
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    sha = (e.get("approved") or {}).get("post_sha256") or "0" * 16
    ch = active_channel(series)
    res = dispatch("youtube-publish", n, sha[:16], "stats", gh=gh, wait=wait, polls=polls, channel=ch)
    if not res or res.get("status") != "ok":
        raise AutoError(f"第{n}話の指標を取得できなかった（{(res or {}).get('status', '結果不明')}）。記録しない")
    dur = res.get("duration") or ""
    import re
    m = re.fullmatch(r"PT(?:(\d+)M)?(?:(\d+)S)?", dur)
    secs = (int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) if m else None
    cost = budget.summary(series=series.id, episode=n)["episode_spent_jpy"]
    rec = {"episode": n, "kind": kind, "collected_at": _now(), "channel_key": ch, "video_id": res.get("video_id"),
           "format": ("short" if secs is not None and secs <= 180 else "long" if secs else "unknown"),
           "duration_sec": secs, "days_since_publish": res.get("days_since_publish"),
           "metrics": res.get("metrics") or {}, "unavailable": res.get("unavailable") or {},
           "analytics_state": res.get("analytics_state", "unknown"), "judgement": res.get("judgement", "hold"),
           "cost_jpy": round(cost), "request_id": res.get("_request_id")}
    with exclusive_lock(series.root / "production" / ".analytics.lock"):
        d = load_analytics(series)
        if any(r["episode"] == n and r["kind"] == kind for r in d["records"]):
            raise AutoError(f"第{n}話の {kind} は記録済み")
        d["records"].append(rec)
        atomic_write_json(analytics_path(series), d)
    return rec
