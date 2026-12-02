"""次の話を準備する一連の処理（状態の確認・承認待ちでの停止・再開）。既存の処理をつなぐだけで、作り直さない。

工程（status は done / ready / waiting / blocked / not_started）:
  1. series      連載設定と履歴の整合（state.json と登録済みの話）
  2. previous    前の話の公開状態（publish/ledger.json。次の話へ進む条件は publish/config.json の next_episode_gate）
  3. budget      今月の残り（budget/）
  4. draft       承認済みの下書き（series/<id>/plans/epNNN.json）の検証と、承認記録との sha256 照合
  5. estimate    有料工程の見積もり（既定は画像だけ。動画は無料の合成・編集）
  6. paid        有料工程の承認（production/approvals.json の paid。見積もりが承認額以内か）
  7. register    話の登録（commit。無料。前の話の関門と下書きの承認が必要）
  8. images      画像（生成記録で再利用・復元・生成の別。生成は paid の承認が必要）
  9. edit        仮編集の指示（edits/epNNN_roughcut.json）と仮編集の動画
 10. final       投稿用 MP4（finalize）
 11. package     確認用パッケージ（publish package：投稿版・表紙・投稿文）
 12. storage     永続保存と照合（生成記録の storage）
 13. review      公開承認（publish/ledger.json の approved）

- 状態の確認（status）は読み取りだけ。外部 API・有料処理・公開を一切呼ばない。
- 実行（run）は、承認のそろった無料の工程（登録）と、承認額以内の画像生成だけを進め、最初の「待ち」で止まる。
  すでに成功した有料処理は生成記録の条件キーで再利用されるため、再実行しても重複課金しない。
- 承認（approve-draft / approve-paid）は、利用者が明示したときだけ記録する。公開の承認は publish approve（別）。
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from typing import Any

from . import budget, publish
from .commit import plan_commit
from .media import load_records
from .series import Series
from .state import load_episodes
from .storage import atomic_write_json, exclusive_lock, read_json

IMAGE_INPUT_MARGIN_USD = 0.05   # 参照画像・指示文の入力分（実績は1枚あたり約$0.04）を安全側に見込む
RETRY_MARGIN = 1.5              # 失敗・作り直しの余裕（見積もりの上限側）


class PipelineError(RuntimeError):
    pass


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


# ---------------- 承認記録（制作） ----------------
def approvals_path(series: Series) -> Path:
    return series.root / "production" / "approvals.json"


def load_approvals(series: Series) -> dict[str, Any]:
    p = approvals_path(series)
    return read_json(p) if p.exists() else {"version": 1, "episodes": {}}


def plan_path(series: Series, n: int) -> Path:
    return series.root / "plans" / f"ep{n:03d}.json"


def approve_draft(series: Series, n: int, *, note: str = "") -> dict[str, Any]:
    """plans/epNNN.json を、その時点の sha256 で「物語の下書きとして承認済み」と記録する（制作・公開の承認ではない）。"""
    p = plan_path(series, n)
    if not p.exists():
        raise PipelineError(f"{series.rel(p)} がありません")
    sha = publish.file_sha256(p)
    with exclusive_lock(series.root / "production" / ".lock"):
        a = load_approvals(series)
        e = a["episodes"].setdefault(str(n), {})
        e["draft"] = {"file": series.rel(p), "sha256": sha, "at": _now(), "note": note}
        atomic_write_json(approvals_path(series), a)
    return e


def approve_paid(series: Series, n: int, *, max_usd: float, scope: str = "images", note: str = "") -> dict[str, Any]:
    """その回の有料工程（既定は画像）を、上限額つきで承認したと記録する。上限を超える見積もりは進めない。"""
    if max_usd <= 0:
        raise PipelineError("承認額は正の値")
    with exclusive_lock(series.root / "production" / ".lock"):
        a = load_approvals(series)
        e = a["episodes"].setdefault(str(n), {})
        e.setdefault("paid", {})[scope] = {"max_usd": round(float(max_usd), 4), "at": _now(), "note": note}
        atomic_write_json(approvals_path(series), a)
    return e


# ---------------- 前の話の関門 ----------------
def gate_policy(series: Series) -> dict[str, Any]:
    """次の話へ進む条件。publish/config.json の next_episode_gate.required_platforms があればその投稿先だけ、
    無ければ従来どおり「承認台帳が published（全投稿先）か withdrawn」。決めるのは利用者。"""
    return publish.publish_config(series).get("next_episode_gate") or {}


def previous_done(series: Series, n: int) -> tuple[bool, list[str]]:
    """n より前の話が、関門の条件を満たしているか（publish.previous_pending と同じ判定）。"""
    reasons = publish.previous_pending(series, n)
    return (not reasons), reasons


# ---------------- 見積もり ----------------
def image_estimate(series: Series, n: int, cuts: int, *, registered: bool) -> dict[str, Any]:
    """画像の見積もり（通信なし）。登録済みなら生成記録で再利用・復元できるカットを除く。"""
    from .integrations import create_image_generator
    cfg = series.config.get("generation", {}).get("image")
    todo = cuts
    reuse = 0
    if registered:
        from .media import plan_images
        plans, _ = plan_images(series, n)
        # 前のカットの画像を参照するカットは、今は「参照が未完成」で blocked でも、順に生成するので数に入れる
        todo = sum(1 for p in plans if p.action not in ("reuse", "restore"))
        reuse = sum(1 for p in plans if p.action in ("reuse", "restore"))
    try:
        gen = create_image_generator(cfg)
        est = gen.estimate({"references": []}) if gen else {}
    except Exception as e:  # noqa: BLE001
        est = {"error": str(e)}
    per = (est.get("output_usd") or 0.0) + IMAGE_INPUT_MARGIN_USD if est.get("output_usd") is not None else None
    usd = round(per * todo, 4) if per is not None else None
    return {"model": (cfg or {}).get("model"), "to_generate": todo, "reusable": reuse, "per_image_usd": per,
            "usd": usd, "usd_with_retries": round(usd * RETRY_MARGIN, 4) if usd is not None else None,
            "notes": ["料金は series.json に記録した時点の公式資料の単価。実行前にモデルの提供状況と単価を公式資料で再確認する",
                      "参照画像の入力分は1枚 $0.05 の余裕で見込む（実績は約 $0.04）",
                      f"失敗・作り直しの余裕として ×{RETRY_MARGIN} を上限側に表示（自動の作り直しはしない）",
                      "税・為替（1ドル=policy の換算値）で円額は前後する"]}


# ---------------- 状態 ----------------
def _stage(name: str, status: str, detail: str, next_action: str = "") -> dict[str, Any]:
    return {"stage": name, "status": status, "detail": detail, "next": next_action}


def status(series: Series, n: int | None = None) -> dict[str, Any]:
    """全工程の状態（読み取りだけ）。最初の waiting / blocked が「いま止まっている理由」。"""
    from .state import replay
    eps = {e["episode_number"]: e for e in load_episodes(series)}
    nxt = max(eps, default=0) + 1
    if n is None:
        # 既定は「制作中の話」: 最新の登録済みの話が公開承認（approved/published）前ならその話、そうでなければ次の話
        latest = max(eps, default=0)
        st_latest = (publish.load_ledger(series)["episodes"].get(str(latest)) or {}).get("status")
        n = latest if latest and st_latest not in ("approved", "published") + publish.DONE_STATUSES else nxt
    registered = n in eps
    st: list[dict[str, Any]] = []
    # 1. 連載
    try:
        state = replay(series, list(eps.values()))
        ok = state.get("next_episode") == nxt
        st.append(_stage("series", "done" if ok else "blocked", f"登録済み {len(eps)} 話 / 次は第{nxt}話"))
    except Exception as e:  # noqa: BLE001
        st.append(_stage("series", "blocked", f"履歴に矛盾: {e}", "python3 -m storyengine rebuild"))
    # 2. 前の話
    ok, reasons = previous_done(series, n)
    st.append(_stage("previous", "done" if ok else "waiting",
                     "前の話の公開条件を満たしている" if ok else " / ".join(reasons),
                     "" if ok else "利用者の判断: 残りの投稿先の公開を記録するか、publish/config.json の "
                     "next_episode_gate.required_platforms を決める"))
    # 3. 予算
    try:
        b = budget.summary(series=series.id, episode=n)
        st.append(_stage("budget", "done" if b["month_remaining_jpy"] > 0 else "blocked",
                         f"{b['month']} 残り {b['month_remaining_jpy']:.0f}円 / 上限 {b['monthly_cap_jpy']}円"))
    except budget.BudgetError as e:
        b = None
        st.append(_stage("budget", "blocked", f"予算を確認できない（有料処理はしない）: {e}"))
    # 4. 下書き
    appr = (load_approvals(series)["episodes"].get(str(n)) or {})
    draft = None
    if registered:
        st.append(_stage("draft", "done", f"第{n}話は登録済み"))
        draft = eps[n]
    else:
        p = plan_path(series, n)
        if not p.exists():
            st.append(_stage("draft", "waiting", f"{series.rel(p)} がない",
                             "台本を書いて plans/ に置き、利用者が内容を承認したら pipeline approve-draft"))
        else:
            draft = json.loads(p.read_text(encoding="utf-8"))
            pc = plan_commit(series, draft)
            sha = publish.file_sha256(p)
            from . import auto
            a = appr.get("draft") or auto.auto_draft(series, n) or {}
            if not pc.ok:
                st.append(_stage("draft", "blocked", "検証失敗: " + " / ".join(pc.errors[:5]), "下書きを直す"))
            elif a.get("sha256") != sha:
                st.append(_stage("draft", "waiting", f"検証成功・下書きの承認記録なし（または内容が変わった） sha256 {sha[:12]}",
                                 f"利用者が内容を承認したら pipeline approve-draft --episode {n}"))
            else:
                st.append(_stage("draft", "done", f"検証成功・承認済み（sha256 {sha[:12]}）"))
    # 5. 見積もり
    cuts = len((draft or {}).get("cuts", [])) or len(series.format.get("cut_durations", []))
    est = image_estimate(series, n, cuts, registered=registered)
    jpy = budget.to_jpy(budget.load()[0], est["usd_with_retries"]) if est.get("usd_with_retries") is not None else None
    st.append(_stage("estimate", "done" if est.get("usd") is not None else "blocked",
                     f"画像 {est['to_generate']} 枚（再利用 {est['reusable']}）: 約 ${est.get('usd')}"
                     f"（作り直しの余裕込みで最大 ${est.get('usd_with_retries')} ≒ {jpy:.0f}円）。動画は無料の合成・編集"
                     if jpy is not None else "単価が分からないため見積もれない（有料処理はしない）"))
    # 6. 有料の承認
    from . import auto
    paid = (appr.get("paid") or {}).get("images") or auto.standing_paid(series, n)
    need = est.get("usd_with_retries") or 0
    if est.get("to_generate", 0) == 0:
        st.append(_stage("paid", "done", "生成する画像がない（有料処理なし）"))
    elif not paid:
        st.append(_stage("paid", "waiting", f"画像の有料生成は未承認（見積もり最大 ${need}）",
                         f"利用者が見積もりを承認したら pipeline approve-paid --episode {n} --max-usd <額>"))
    elif paid["max_usd"] + 1e-9 < (est.get("usd") or 0):
        st.append(_stage("paid", "blocked", f"承認額 ${paid['max_usd']} が見積もり ${est.get('usd')} を下回る", "承認額を見直す"))
    else:
        st.append(_stage("paid", "done", f"承認額 ${paid['max_usd']}（見積もり ${est.get('usd')}）"))
    # 7. 登録
    if registered:
        st.append(_stage("register", "done", f"第{n}話は登録済み"))
    else:
        prereq = [s["stage"] for s in st if s["stage"] in ("previous", "draft") and s["status"] != "done"]
        names = {"previous": "前の話の関門", "draft": "下書きの承認"}
        st.append(_stage("register", "waiting" if prereq else "ready",
                         "待ち: " + "・".join(names[p] for p in prereq) if prereq else "無料。pipeline run で登録する"))
    # 8〜13. 制作物（登録後）
    rec = load_records(series, n)["slots"] if registered else {}

    def complete(slot: str) -> list[dict[str, Any]]:
        return [v for v in rec.get(slot, {}).get("versions", []) if v.get("status") == "complete"]
    if registered:
        cut_slots = [f"cut{c['cut_number']:02d}_start" for c in eps[n]["cuts"]]
        have = sum(1 for s in cut_slots if complete(s))
        st.append(_stage("images", "done" if have == len(cut_slots) else "waiting",
                         f"採用画像 {have}/{len(cut_slots)}", "" if have == len(cut_slots) else "paid の承認後に pipeline run"))
        edit = series.root / "edits" / f"ep{n:03d}_roughcut.json"
        rc = complete("roughcut")
        st.append(_stage("edit", "done" if rc else ("ready" if edit.exists() else "waiting"),
                         "仮編集あり" if rc else (f"{series.rel(edit)} あり" if edit.exists() else "編集指示（edits/epNNN_roughcut.json）が未作成"),
                         "" if rc else ("python3 -m storyengine roughcut" if edit.exists() else "Claude Code が画像に合わせて編集指示を書く")))
        fin = complete("final")
        st.append(_stage("final", "done" if fin else "waiting", "投稿用 MP4 あり" if fin else "未作成",
                         "" if fin else "python3 -m storyengine finalize"))
        man = publish.package_dir(series, n) / "manifest.json"
        st.append(_stage("package", "done" if man.exists() else "waiting",
                         "確認用パッケージあり" if man.exists() else "未作成", "" if man.exists() else "python3 -m storyengine publish package"))
        vs = [v for s in rec.values() for v in s.get("versions", []) if v.get("status") == "complete"]
        unsaved = [v["file"] for v in vs if (v.get("storage") or {}).get("status") != "persisted"]
        st.append(_stage("storage", "done" if vs and not unsaved else "waiting",
                         f"未保存 {len(unsaved)} / 全 {len(vs)}", "" if not unsaved else "drive-token … --then persist + restore --check"))
        le = publish.load_ledger(series)["episodes"].get(str(n)) or {}
        st.append(_stage("review", "done" if le.get("status") in ("approved", "published") else "waiting",
                         f"承認台帳: {le.get('status', 'preparing')}",
                         "" if le.get("status") in ("approved", "published") else "利用者が動画を確認して publish approve"))
    else:
        for name in ("images", "edit", "final", "package", "storage", "review"):
            st.append(_stage(name, "not_started", "登録後"))
    stop = next((s for s in st if s["status"] in ("waiting", "blocked")), None)
    return {"episode": n, "registered": registered, "stages": st, "estimate": est,
            "stopped_at": stop["stage"] if stop else None, "external_calls": 0}


def run(series: Series, n: int, *, image_runner=None) -> dict[str, Any]:
    """承認のそろった範囲だけ進める。登録（無料）と、承認額以内の画像生成だけ。最初の待ちで止まる。"""
    s = status(series, n)
    by = {x["stage"]: x for x in s["stages"]}
    done: list[str] = []
    for blocker in ("series", "previous", "budget", "draft"):
        if by[blocker]["status"] != "done":
            return {"ran": done, "stopped_at": blocker, "reason": by[blocker]["detail"], "next": by[blocker]["next"]}
    if not s["registered"]:
        from .commit import commit
        draft = json.loads(plan_path(series, n).read_text(encoding="utf-8"))
        plan, _ = commit(series, draft)
        if not plan.ok:
            return {"ran": done, "stopped_at": "register", "reason": " / ".join(plan.errors[:5])}
        done.append("register")
        s = status(series, n)
        by = {x["stage"]: x for x in s["stages"]}
    if by["paid"]["status"] != "done":
        return {"ran": done, "stopped_at": "paid", "reason": by["paid"]["detail"], "next": by["paid"]["next"]}
    if by["images"]["status"] != "done":
        if image_runner is None:
            return {"ran": done, "stopped_at": "images", "reason": "画像生成の実行は images --allow-paid（予算・承認の関門つき）で行う",
                    "next": f"python3 -m storyengine images --episode {n} --allow-paid"}
        image_runner(n)
        done.append("images")
    s = status(series, n)
    return {"ran": done, "stopped_at": s["stopped_at"], "reason": next((x["detail"] for x in s["stages"]
                                                                        if x["stage"] == s["stopped_at"]), "")}


# ---------------- 3日ごとの開始判定 ----------------
def schedule_path(series: Series) -> Path:
    return series.root / "production" / "schedule.json"


def schedule_due(series: Series, now: _dt.datetime | None = None) -> dict[str, Any]:
    """前回の開始日時から interval_days 以上たったか（月境界でも間隔が変わらない）。enabled=false なら常に「止める」。"""
    p = schedule_path(series)
    cfg = read_json(p) if p.exists() else {"enabled": False, "interval_days": 3, "last_started_at": None}
    now = now or _dt.datetime.now(_dt.timezone.utc)
    last = cfg.get("last_started_at")
    nxt = (_dt.datetime.fromisoformat(last) + _dt.timedelta(days=float(cfg.get("interval_days", 3)))) if last else None
    # 起動時刻は毎回同じでも、前回の開始は作業の数分後に記録されるため、grace_hours だけ早めに「開始可」とみなす
    grace = _dt.timedelta(hours=float(cfg.get("grace_hours", 12)))
    due = bool(cfg.get("enabled")) and (nxt is None or now >= nxt - grace)
    return {"enabled": bool(cfg.get("enabled")), "due": due, "last_started_at": last,
            "next_due_at": nxt.isoformat() if nxt else None, "interval_days": cfg.get("interval_days", 3)}


def mark_started(series: Series, now: _dt.datetime | None = None) -> dict[str, Any]:
    """開始したことを記録する（同じ回の二重起動を防ぐため、作業の最初に1回だけ呼ぶ）。"""
    d = schedule_due(series, now)
    if not d["due"]:
        raise PipelineError("まだ開始日時ではない（または無効）")
    p = schedule_path(series)
    cfg = read_json(p) if p.exists() else {"enabled": False, "interval_days": 3}
    cfg["last_started_at"] = (now or _dt.datetime.now(_dt.timezone.utc)).replace(microsecond=0).isoformat()
    atomic_write_json(p, cfg)
    return schedule_due(series, now)


# ---------------- 次の話の台本を作るか（定期実行の入口） ----------------
DRAFT_BRANCH = "auto/ep{n:03d}-draft"   # 定期実行が下書きを置くブランチ（話ごとに1本）


def _remote_branches() -> list[str]:
    """origin の auto/ ブランチ名（git だけ。外部 API・課金なし）。"""
    import subprocess
    out = subprocess.run(["git", "ls-remote", "--heads", "origin", "auto/*"], capture_output=True, text=True,
                         timeout=60, check=True).stdout
    return [ln.split("refs/heads/", 1)[1] for ln in out.splitlines() if "refs/heads/" in ln]


def _open_pr_titles() -> list[str]:
    """開いている PR の題名（gh api の REST。課金なし）。台本 PR の重複を防ぐ。"""
    import subprocess
    out = subprocess.run(["gh", "api", "repos/{owner}/{repo}/pulls?state=open&per_page=100", "--jq", ".[].title"],
                         capture_output=True, text=True, timeout=60, check=True).stdout
    return out.splitlines()


def next_draft(series: Series, *, remote_branches=None, open_pr_titles=None) -> dict[str, Any]:
    """次の話の台本を「いま新しく書いてよいか」を判定する（読み取りだけ）。重複して次話を作らないため、
    制作中・承認待ちの話や、既に下書きのある話・下書きブランチがあれば skip。"""
    eps = {e["episode_number"]: e for e in load_episodes(series)}
    n = max(eps, default=0) + 1

    def skip(reason: str) -> dict[str, Any]:
        return {"action": "skip", "episode": n, "reason": reason}
    ok, reasons = previous_done(series, n)          # 前の話が YouTube・Instagram に公開済みか（next_episode_gate）
    if not ok:
        return skip("前の話が公開条件を満たしていない（制作中・承認待ち）: " + " / ".join(reasons))
    if plan_path(series, n).exists():
        a = (load_approvals(series)["episodes"].get(str(n)) or {}).get("draft")
        return skip(f"第{n}話の下書きが既にある（{'承認済み → pipeline run' if a else '利用者の承認待ち'}）")
    try:
        branches = (remote_branches or _remote_branches)()
    except Exception as e:  # noqa: BLE001
        return skip(f"下書きブランチの有無を確認できない（重複を避けて作らない）: {e}")
    br = DRAFT_BRANCH.format(n=n)
    if br in branches:
        return skip(f"第{n}話の下書きブランチ {br} が既にある（利用者の確認待ち）")
    try:
        titles = (open_pr_titles or _open_pr_titles)()
    except Exception as e:  # noqa: BLE001
        return skip(f"開いている PR を確認できない（重複を避けて作らない）: {e}")
    if any(f"第{n}話 台本" in t for t in titles):
        return skip(f"第{n}話の台本 PR が既に開いている（利用者の確認待ち）")
    return {"action": "write_draft", "episode": n, "branch": br, "plan": series.rel(plan_path(series, n)),
            "reason": "前の話は公開済み。下書きなし"}
