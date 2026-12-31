"""生成サービスの残高の事前確認（有料処理の前・読み取りだけ）。

- Runway: 公式 API の GET /v1/organization の creditBalance（実残高）を読む。読めなければ「未確認」。
- OpenAI: 公式 API は前払いの実残高を返さない（Costs は使用額であり残高ではない）。
  入金（budget/ledger.json の deposits）− 実費（生成記録の cost_usd・other_spends）の**推定**だけを出し、
  「実残高は未確認」と必ず明記する。
- 判定: 残高（推定を含む）が「見積もり×1.15」に足りない、または残高を確認できないときは止める。
  止めるときは サービス・不足額・公式の画面・対象の回 を返す（自動入金はしない）。
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from . import budget

RUNWAY_ORG = "https://api.dev.runwayml.com/v1/organization"
RUNWAY_VERSION = "2024-11-06"
RUNWAY_USD_PER_CREDIT = 0.01
SCREENS = {"openai": "https://platform.openai.com/settings/organization/billing/overview",
           "runway": "https://dev.runwayml.com/ （開発者ポータルの Billing）"}


class BalanceError(budget.BudgetError):
    pass


def runway_balance(opener: Callable | None = None) -> dict[str, Any]:
    """Runway の実残高（クレジット）。読めなければ status=unverified。"""
    opener = opener or urllib.request.urlopen
    key = os.environ.get("RUNWAYML_API_SECRET") or "injected-by-environment-proxy"
    req = urllib.request.Request(RUNWAY_ORG, headers={"Authorization": f"Bearer {key}", "X-Runway-Version": RUNWAY_VERSION})
    try:
        with opener(req, timeout=30) as r:
            credits = json.loads(r.read().decode() or "{}").get("creditBalance")
    except (urllib.error.URLError, OSError, ValueError) as e:
        return {"provider": "runway", "status": "unverified", "error": str(e)[:200]}
    if not isinstance(credits, (int, float)):
        return {"provider": "runway", "status": "unverified", "error": "creditBalance がない"}
    return {"provider": "runway", "status": "actual", "credits": credits, "usd": round(credits * RUNWAY_USD_PER_CREDIT, 4)}


def openai_estimate(root: Path | None = None) -> dict[str, Any]:
    """OpenAI の前払いの推定残高（入金−実費）。実残高ではない。"""
    policy, ledger = budget.load(root)
    deposits = [d for d in ledger.get("deposits", []) if d.get("provider") == "openai"]
    if not deposits:
        return {"provider": "openai", "status": "unverified", "error": "OpenAI の入金の記録がない"}
    dep = sum(float(d.get("amount") or 0) for d in deposits if (d.get("currency") or "USD") == "USD")
    used = 0.0
    for s in budget.spends(root, policy=policy, ledger=ledger):
        if s["source"] == "generation_record":
            if not str(s.get("item", "")).endswith("_video_trial"):   # 動画の試作は Runway
                used += s["usd"]
        elif s.get("provider") == "openai":
            used += float(s.get("usd") or 0)
    return {"provider": "openai", "status": "estimated", "deposit_usd": round(dep, 4), "used_usd": round(used, 4),
            "usd": round(dep - used, 4),
            "note": "入金−実費の推定。OpenAI の公式 API は前払いの実残高を返さないため実残高は未確認（Costs の使用額とは別物）"}


def check(provider: str, need_usd: float, *, episode: str = "", root: Path | None = None,
          opener: Callable | None = None, margin: float | None = None) -> dict[str, Any]:
    """見積もり×余裕に残高が足りるか。足りない・確認できないときは BalanceError（有料処理に進まない）。"""
    if margin is None:
        margin = float(budget.load(root)[0].get("estimate_margin", 1.15))
    bal = runway_balance(opener) if provider == "runway" else openai_estimate(root) if provider == "openai" else None
    if bal is None:
        raise BalanceError(f"残高を確認する方法が決まっていないサービス: {provider}")
    want = round(need_usd * margin, 4)
    where = SCREENS.get(provider, "")
    target = f"（対象: {episode}）" if episode else ""
    if bal["status"] == "unverified":
        raise BalanceError(f"{provider} の残高を確認できないため有料処理をしない{target}: {bal.get('error')}。公式の画面: {where}")
    if bal["usd"] + 1e-9 < want:
        kind = "推定残高（実残高は未確認）" if bal["status"] == "estimated" else "残高"
        raise BalanceError(f"{provider} の{kind} ${bal['usd']:.2f} が必要額 ${want:.2f}（見積もり ${need_usd:.2f}×{margin}）に"
                           f"足りない。不足 ${want - bal['usd']:.2f}{target}。入金は自動ではしない。公式の画面: {where}")
    return {**bal, "need_usd": need_usd, "want_usd": want, "ok": True}
