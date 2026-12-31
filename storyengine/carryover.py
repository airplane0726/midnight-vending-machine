"""未使用の制作予算の繰越記録（月末締め）。

- 記録先は budget/carryover.json（予算台帳・前払いクレジットとは別）。
- 締めは JST の実行日がその月の翌月以降のときだけ。未精算の予約が残っていれば締めない。
- 繰越は記録だけで、各月の支出上限（monthly_cap_jpy。2027-01 から 5,000円）は増やさない。
  繰越を使う支出は、別に利用者の判断が要る（コードはどの上限も上げない）。
- 同じ月を二度締めない（締めた後の訂正は利用者の指示で別に行う）。
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any

from . import budget
from .storage import read_json, atomic_write_json


def path(root: Path | None = None) -> Path:
    return (root or budget.REPO_ROOT) / "budget" / "carryover.json"


def load(root: Path | None = None) -> dict[str, Any]:
    p = path(root)
    return read_json(p) if p.is_file() else {"_note": "未使用の制作予算の繰越記録。月の支出上限は増やさない（使うには利用者の判断が別に要る）",
                                               "months": {}}


def close_month(month: str, *, root: Path | None = None, now: _dt.datetime | None = None,
                dry_run: bool = False) -> dict[str, Any]:
    policy, _ = budget.load(root, month=month)
    tz = policy.get("timezone", "Asia/Tokyo")
    today = budget.current_month(tz, now) if now else budget.current_month(tz)
    if today <= month:
        raise budget.BudgetError(f"{month} はまだ終わっていない（JST の実行月 {today}）。締めない")
    if budget.open_reservations(root, month=month):
        raise budget.BudgetError(f"{month} に未精算の予約が残っている。精算してから締める")
    data = load(root)
    if month in data["months"]:
        raise budget.BudgetError(f"{month} は締め済み（{data['months'][month]['closed_at']}）。二度締めない")
    s = budget.summary(root, month=month)
    unused = max(0.0, float(s["monthly_cap_jpy"]) - float(s["month_spent_jpy"]))
    prev = sum(float(m["unused_jpy"]) for m in data["months"].values())
    entry = {"month": month, "cap_jpy": s["monthly_cap_jpy"], "spent_jpy": round(s["month_spent_jpy"], 2),
             "unused_jpy": round(unused, 2), "cumulative_jpy": round(prev + unused, 2),
             "closed_at": (now or _dt.datetime.now(_dt.timezone.utc)).isoformat(timespec="seconds"),
             "note": "記録だけ。どの月の支出上限も増やさない"}
    if not dry_run:
        data["months"][month] = entry
        atomic_write_json(path(root), data)
    return {**entry, "dry_run": dry_run}
