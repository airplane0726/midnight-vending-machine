"""制作費の上限（月・1本）の確認と集計。

- 方針: budget/policy.json（月の上限・1本の上限・円換算レートなど）
- 入金と、生成記録に載らない費用: budget/ledger.json
- 生成の消費額: 各連載の media/epNNN/records.json の cost_usd（失敗分も含む）
- 月は policy の timezone（既定 Asia/Tokyo）で区切る。

有料の処理は、送る前に check() を通す。月の上限を超える依頼は送らない（常に優先）。
1本の上限は原則で、超える場合は利用者の明示の指示（allow_over_episode）が必要。
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .storage import read_json

REPO_ROOT = Path(__file__).resolve().parent.parent


class BudgetError(RuntimeError):
    pass


def _paths(root: Path | None = None) -> tuple[Path, Path]:
    base = (root or REPO_ROOT) / "budget"
    return base / "policy.json", base / "ledger.json"


_MONTHLY_LIMIT_KEYS = frozenset({
    "monthly_cap_jpy", "reserve_jpy", "series_caps_jpy", "series_episode_caps_jpy",
})


def load(root: Path | None = None, *, month: str | None = None,
         now: _dt.datetime | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """対象月に有効な上限を読む。台帳・予約の金額や換算レートは切り替えない。"""
    pol, led = _paths(root)
    if not pol.is_file():
        raise BudgetError(f"予算方針がありません: {pol}")
    ledger = read_json(led) if led.is_file() else {"deposits": [], "planned_deposits": [], "other_spends": []}
    policy = read_json(pol)
    if month is None:
        tz = policy.get("timezone", "Asia/Tokyo")
        month = current_month(tz) if now is None else current_month(tz, now)
    effective = policy.get("effective_monthly_limits", {})
    if not isinstance(effective, dict):
        raise BudgetError("effective_monthly_limits は YYYY-MM をキーにする必要があります")
    for start, limits in effective.items():
        try:
            valid_month = _dt.date.fromisoformat(start + "-01").isoformat()[:7] == start
        except (TypeError, ValueError):
            valid_month = False
        if not valid_month or not isinstance(limits, dict) or limits.keys() != _MONTHLY_LIMIT_KEYS:
            raise BudgetError("effective_monthly_limits には正しい適用開始月と4種類の上限を指定してください")
    starts = [start for start in effective if start <= month]
    if starts:
        # 最新の適用開始月の限度額だけを選択。将来分を過去月に適用しない。
        policy.update(effective[max(starts)])
    return {**policy, "budget_month": month}, ledger


def month_of(ts: str, tz: str) -> str:
    t = _dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=_dt.timezone.utc)
    return t.astimezone(ZoneInfo(tz)).strftime("%Y-%m")


def current_month(tz: str, now: _dt.datetime | None = None) -> str:
    return (now or _dt.datetime.now(_dt.timezone.utc)).astimezone(ZoneInfo(tz)).strftime("%Y-%m")


def spends(root: Path | None = None, *, policy: dict[str, Any] | None = None,
           ledger: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """生成記録と ledger の other_spends から、費用の一覧を作る。"""
    if policy is None or ledger is None:
        policy, ledger = load(root)
    tz = policy.get("timezone", "Asia/Tokyo")
    out = []
    base = root or REPO_ROOT
    for rec_path in sorted((base / "series").glob("*/media/ep*/records.json")):
        rec = read_json(rec_path)
        series_id = rec_path.parts[-4]
        for slot, entry in rec.get("slots", {}).items():
            for v in entry.get("versions", []):
                usd = v.get("cost_usd")
                if usd is None or not v.get("created_at"):
                    continue
                out.append({"month": month_of(v["created_at"], tz), "series": series_id,
                            "episode": rec.get("episode_number"), "item": slot, "status": v.get("status"),
                            "usd": float(usd), "source": "generation_record"})
    for s in ledger.get("other_spends", []):
        out.append({**s, "source": "ledger"})
    return out


def to_jpy(policy: dict[str, Any], usd: float) -> float:
    return usd * float(policy["usd_jpy_rate"])


def work_of(policy: dict[str, Any], series_id: str | None) -> str | None:
    """生成記録・台帳の series 名を、予算を配分する「作品」の名前にそろえる（例: strange-factory → unscripted-ai）。"""
    if series_id is None:
        return None
    return (policy.get("series_aliases") or {}).get(series_id, series_id)


def episode_cap(policy: dict[str, Any], series_id: str | None) -> float:
    """作品別の設定がある場合は対象月の1本上限を返す。"""
    return (policy.get("series_episode_caps_jpy") or {}).get(work_of(policy, series_id), policy["per_episode_cap_jpy"])


def reservations_path(root: Path | None = None) -> Path:
    return (root or REPO_ROOT) / "budget" / "reservations.json"


def load_reservations(root: Path | None = None) -> dict[str, Any]:
    p = reservations_path(root)
    return read_json(p) if p.is_file() else {"note": "有料処理の前に予約した最大額（実行中・結果不明のもの）。確定したら settled、使わなければ released。", "items": []}


def open_reservations(root: Path | None = None, *, month: str | None = None) -> list[dict[str, Any]]:
    return [r for r in load_reservations(root)["items"] if r.get("status") == "open" and (month is None or r.get("month") == month)]


def summary(root: Path | None = None, *, month: str | None = None, series: str | None = None,
            episode: int | None = None) -> dict[str, Any]:
    policy, ledger = load(root, month=month)
    return _summary(root, policy, ledger, series=series, episode=episode)


def _summary(root: Path | None, policy: dict[str, Any], ledger: dict[str, Any], *,
             series: str | None, episode: int | None) -> dict[str, Any]:
    month = policy["budget_month"]
    rows = spends(root, policy=policy, ledger=ledger)
    m_usd = sum(r["usd"] for r in rows if r["month"] == month)
    e_usd = sum(r["usd"] for r in rows if series and r.get("series") == series and r.get("episode") == episode)
    w = work_of(policy, series)
    by_work: dict[str, float] = {}
    for r in rows:   # 1件の消費は1つの作品にだけ数える（二重計上しない）
        if r["month"] == month:
            k = work_of(policy, r.get("series")) or "（作品なし）"
            by_work[k] = by_work.get(k, 0.0) + to_jpy(policy, r["usd"])
    caps = policy.get("series_caps_jpy") or {}
    res = open_reservations(root, month=month)
    # 予備から充当した消費（台帳の行に funding="reserve"。利用者が個別に許可したものだけ）。予備の枠で数え、自動で使える枠からは引かない
    reserve_used = sum(to_jpy(policy, r["usd"]) for r in rows if r["month"] == month and r.get("funding") == "reserve")
    return {"reserve_used_jpy": reserve_used,"month": month, "month_spent_jpy": to_jpy(policy, m_usd), "month_spent_usd": m_usd,
            "work": w, "work_spent_jpy": by_work.get(w, 0.0) if w else None, "work_cap_jpy": caps.get(w) if w else None,
            "by_work_jpy": by_work, "series_caps_jpy": caps, "reserve_jpy": policy.get("reserve_jpy", 0),
            "reserved_open_jpy": sum(r["jpy"] for r in res),
            "monthly_cap_jpy": policy["monthly_cap_jpy"],
            "month_remaining_jpy": policy["monthly_cap_jpy"] - to_jpy(policy, m_usd),
            "episode_spent_jpy": to_jpy(policy, e_usd),
            "per_episode_cap_jpy": episode_cap(policy, series),
            "deposits": ledger.get("deposits", []), "planned_deposits": ledger.get("planned_deposits", []),
            "rate": policy["usd_jpy_rate"]}


def check(estimate_usd: float, *, series: str, episode: int, root: Path | None = None,
          allow_over_episode: bool = False, exclude_reservation: str | None = None,
          now: _dt.datetime | None = None) -> dict[str, Any]:
    """これから使う見積もり額が上限内か。超えるなら BudgetError（送らない）。
    見積もりは estimate_margin（為替・入力料金の余裕）を掛けて円にする。予約済み（実行中・結果不明）の額も使用中として数える。
    月の上限は、全作品の合計（予備 reserve_jpy は自動では使わない）と、作品ごとの上限（series_caps_jpy）の両方で見る。"""
    policy, ledger = load(root, now=now)
    s = _summary(root, policy, ledger, series=series, episode=episode)
    add = to_jpy(policy, estimate_usd) * float(policy.get("estimate_margin", 1.0))
    held = sum(r["jpy"] for r in open_reservations(root, month=s["month"]) if r.get("id") != exclude_reservation)
    held_work = sum(r["jpy"] for r in open_reservations(root, month=s["month"])
                    if r.get("id") != exclude_reservation and work_of(policy, r.get("series")) == s["work"])
    total_cap = float(policy["monthly_cap_jpy"]) - (0 if policy.get("reserve_auto_use") else float(policy.get("reserve_jpy", 0)))
    reserve_used = min(float(s.get("reserve_used_jpy") or 0), float(policy.get("reserve_jpy", 0)))
    auto_spent = s["month_spent_jpy"] - (0 if policy.get("reserve_auto_use") else reserve_used)
    if auto_spent + held + add > total_cap + 1e-9:
        raise BudgetError(f"全作品の月の上限（{policy['monthly_cap_jpy']}円、うち予備 {policy.get('reserve_jpy', 0)}円は自動で使わない）を超えるため送りません"
                          f"（今月の消費 {auto_spent:.0f}円（予備からの充当を除く）＋予約中 {held:.0f}円＋見積もり {add:.0f}円）")
    caps = policy.get("series_caps_jpy") or {}
    if caps:
        if s["work"] not in caps:
            raise BudgetError(f"作品 {s['work']} の月の上限が決まっていないため送りません（budget/policy.json の series_caps_jpy）")
        if (s["work_spent_jpy"] or 0) + held_work + add > float(caps[s["work"]]) + 1e-9:
            raise BudgetError(f"{s['work']} の月の上限 {caps[s['work']]}円を超えるため送りません"
                              f"（今月の消費 {s['work_spent_jpy']:.0f}円＋予約中 {held_work:.0f}円＋見積もり {add:.0f}円）")
    ep_cap = float(s["per_episode_cap_jpy"])
    if s["episode_spent_jpy"] + add > ep_cap + 1e-9 and not allow_over_episode:
        raise BudgetError(f"1本の上限 {ep_cap:.0f}円（原則）を超えます"
                          f"（この話の消費 {s['episode_spent_jpy']:.0f}円＋見積もり {add:.0f}円）。"
                          "超えて進める場合は利用者の明示の指示が必要です")
    return {**s, "estimate_jpy": add, "reserved_other_jpy": held}


def reserve(max_usd: float, *, series: str, episode: int, holder: str, root: Path | None = None,
            now: _dt.datetime | None = None) -> dict[str, Any]:
    """有料処理の前に、その工程の最大額を予約する（check を通った場合だけ）。予約は消費が記録されるまで使用中として数える。"""
    import secrets
    from .storage import atomic_write_json, exclusive_lock
    with exclusive_lock((root or REPO_ROOT) / "budget" / ".reservations.lock"):
        now = now or _dt.datetime.now(_dt.timezone.utc)
        c = check(max_usd, series=series, episode=episode, root=root, now=now)
        item = {"id": secrets.token_hex(8), "month": c["month"], "series": series, "episode": episode,
                "jpy": round(c["estimate_jpy"], 2), "usd": max_usd, "holder": holder, "status": "open",
                "at": now.replace(microsecond=0).isoformat()}
        d = load_reservations(root)
        d["items"].append(item)
        atomic_write_json(reservations_path(root), d)
    return item


def close_reservation(res_id: str, status: str, *, root: Path | None = None, note: str = "") -> dict[str, Any]:
    """settled（消費が記録された）か released（使わなかった）にする。結果が分からないときは閉じない（使用中のまま止める）。"""
    from .storage import atomic_write_json, exclusive_lock
    if status not in ("settled", "released"):
        raise BudgetError("status は settled か released")
    with exclusive_lock((root or REPO_ROOT) / "budget" / ".reservations.lock"):
        d = load_reservations(root)
        for r in d["items"]:
            if r["id"] == res_id:
                if r["status"] != "open":
                    raise BudgetError(f"予約 {res_id} はすでに {r['status']}")
                r.update(status=status, closed_note=note)
                atomic_write_json(reservations_path(root), d)
                return r
    raise BudgetError(f"予約 {res_id} がありません")


def reserve_one_off(max_usd: float, *, series: str, episode: int, holder: str, approval_id: str,
                    root: Path | None = None, now: _dt.datetime | None = None, note: str = "") -> dict[str, Any]:
    """利用者が個別に明示承認した「予備からの単発充当」で、1工程の最大額を予約する。
    承認は budget/exceptions.json の reserve_approvals（id・作品・上限円・有効期限）に記録されたものだけ使う。
    確かめること: 承認が有効・作品が一致・この承認での予約の合計（使わなかった分を除く）が上限以内・
    予備の残り（予備からの充当済み＋予備からの予約中を引いた額）以内・全作品の月の上限（予備込み）以内。
    作品の月の枠・1本の上限・予備の総額は変えない（予備は作品の枠の外にある別枠として数える）。"""
    import secrets
    from .storage import atomic_write_json, exclusive_lock
    with exclusive_lock((root or REPO_ROOT) / "budget" / ".reservations.lock"):
        now = (now or _dt.datetime.now(_dt.timezone.utc)).replace(microsecond=0)
        ex_path = (root or REPO_ROOT) / "budget" / "exceptions.json"
        ex = json.loads(ex_path.read_text(encoding="utf-8")) if ex_path.is_file() else {}
        ap = next((a for a in ex.get("reserve_approvals", []) if a.get("id") == approval_id), None)
        if not ap:
            raise BudgetError(f"予備からの単発承認 {approval_id} の記録がないため送りません")
        if ap.get("status") != "approved":
            raise BudgetError(f"承認 {approval_id} は {ap.get('status')}（有効ではない）")
        if _dt.datetime.fromisoformat(ap["expires_at"]) < now:
            raise BudgetError(f"承認 {approval_id} は期限切れ")
        policy, ledger = load(root, now=now)
        if work_of(policy, series) != ap["work"]:
            raise BudgetError(f"承認 {approval_id} の作品（{ap['work']}）と一致しない")
        s = _summary(root, policy, ledger, series=series, episode=episode)
        if ap.get("month") and ap["month"] != s["month"]:
            raise BudgetError(f"承認 {approval_id} は {ap['month']} 分（今は {s['month']}）")
        add = round(to_jpy(policy, max_usd) * float(policy.get("estimate_margin", 1.0)), 2)
        items = load_reservations(root)["items"]
        mine = sum(r["jpy"] for r in items if r.get("approval_id") == approval_id and r.get("status") != "released")
        if mine + add > float(ap["max_jpy"]) + 1e-9:
            raise BudgetError(f"承認 {approval_id} の上限 {ap['max_jpy']}円を超えるため送りません（予約済み {mine:.2f}円＋見積もり {add:.2f}円）")
        opens = open_reservations(root, month=s["month"])
        held_reserve = sum(r["jpy"] for r in opens if r.get("funding") == "reserve")
        reserve_left = float(policy.get("reserve_jpy", 0)) - float(s.get("reserve_used_jpy") or 0) - held_reserve
        if add > reserve_left + 1e-9:
            raise BudgetError(f"予備の残り {reserve_left:.2f}円を超えるため送りません（見積もり {add:.2f}円）")
        held = sum(r["jpy"] for r in opens)
        if s["month_spent_jpy"] + held + add > float(policy["monthly_cap_jpy"]) + 1e-9:
            raise BudgetError(f"全作品の月の上限 {policy['monthly_cap_jpy']}円（予備込み）を超えるため送りません")
        item = {"id": secrets.token_hex(8), "month": s["month"], "series": series, "episode": episode,
                "jpy": add, "usd": max_usd, "holder": holder, "status": "open", "at": now.isoformat(),
                "funding": "reserve", "approval_id": approval_id, "note": note}
        d = load_reservations(root)
        d["items"].append(item)
        atomic_write_json(reservations_path(root), d)
    return item
