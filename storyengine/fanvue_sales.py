"""chiharu 一般向け（非性的なファッション）写真・動画の Fanvue 販売の枠組み。

初期状態は無効。読み取り・ドライランだけ。実際の送信クライアントは未接続（FanvueClient は抽象のみ）。
止める条件: 無効／アカウント未照合／本人の KYC・日本での受取方法が未確認／公式 API 文書が未確認／
価格不明・未承認／QA 不合格／AI 表示なし／権利未確認／同じ素材・商品の重複／審査 NG／送信結果不明。
秘密（OAuth トークン）はこのモジュールでは扱わない（専用の Actions シークレットだけ。Drive・YouTube・Instagram と別）。
一般向けの Buffer 投稿（instagram_queue・ledger）とは、商品目録・売上台帳を分ける。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Protocol

from . import budget

BASE = Path("works/ai-model/fanvue")
SHA = re.compile(r"[0-9a-f]{64}")
PID = re.compile(r"fv-chiharu-[a-z0-9]+-\d{3}")


class FanvueStop(budget.BudgetError):
    """販売の処理を止める理由（再試行しない）。"""


def load(root: Path | None = None) -> tuple[dict, dict, dict]:
    b = (root or budget.REPO_ROOT) / BASE
    return tuple(json.loads((b / f).read_text()) for f in ("config.json", "catalog.json", "sales_ledger.json"))


def validate_product(p: dict[str, Any], catalog: dict[str, Any]) -> list[str]:
    e: list[str] = []
    if not PID.fullmatch(str(p.get("product_id", ""))):
        e.append("product_id の形式が違う（fv-chiharu-<名前>-NNN）")
    others = [x for x in catalog.get("products", []) if x is not p]
    if any(x.get("product_id") == p.get("product_id") for x in others):
        e.append("同じ product_id の商品がある")
    if p.get("work") != "ai-model" or p.get("audience") != "general" or p.get("nonsexual") is not True:
        e.append("一般向け・非性的な chiharu の商品だけ扱う")
    if p.get("adult_appearance_checked") is not True:
        e.append("明確に成人に見えることの確認がない")
    assets = p.get("assets") or []
    if not assets:
        e.append("素材がない")
    used = {a.get("sha256") for x in others for a in x.get("assets", [])}
    seen: set = set()
    for a in assets:
        s = a.get("sha256", "")
        if not SHA.fullmatch(s):
            e.append(f"{a.get('path')}: sha256 がない")
        if s in used or s in seen:
            e.append(f"{a.get('path')}: 同じ素材が別の商品・同じ商品にある")
        seen.add(s)
        if not str(a.get("drive_uri", "")).startswith("gdrive://") or a.get("drive_verified") is not True:
            e.append(f"{a.get('path')}: 非公開 Drive の保存・照合がない")
        if a.get("drive_sharing") != "private":
            e.append(f"{a.get('path')}: Drive は非公開のまま")
        if (a.get("qa") or {}).get("result") != "pass":
            e.append(f"{a.get('path')}: QA 合格でない")
    if p.get("ai_label") is not True:
        e.append("AI 生成の表示がない")
    r = p.get("rights") or {}
    if not (r.get("original_ai") is True and r.get("real_person_likeness") is False and r.get("references_owned") is True):
        e.append("権利の確認（AI 生成・実在人物に似せない・参照は自前）がそろわない")
    pr = p.get("price") or {}
    if not isinstance(pr.get("usd"), (int, float)) or pr["usd"] <= 0:
        e.append("価格が不明")
    if pr.get("approved") is not True or not pr.get("approval_id"):
        e.append("価格が本人に承認されていない")
    ap = p.get("approval") or {}
    if ap.get("status") != "approved" or sorted(ap.get("sha256s") or []) != sorted(a.get("sha256") for a in assets):
        e.append("販売の承認がない、または承認した素材と一致しない")
    return e


def gate(config: dict, product: dict, catalog: dict, ledger: dict, *, send: bool = False) -> None:
    """送信してよいか。send=False（ドライラン）でも、商品の欠けは止める。"""
    errs = validate_product(product, catalog)
    if errs:
        raise FanvueStop("商品の条件を満たさない: " + "／".join(errs))
    if product.get("review_status") == "rejected":
        raise FanvueStop("Fanvue の審査 NG。作り直し・再申請は本人の判断")
    for ent in ledger.get("entries", []):
        if ent.get("product_id") == product["product_id"] and ent.get("status") in ("unknown", "sent", "published"):
            raise FanvueStop(f"{product['product_id']} は送信済みか結果不明（{ent['status']}）。再送しない")
    if not send:
        return
    need = {"enabled": "販売の自動化が無効", "docs_verified": "公式 API 文書（OAuth・媒体登録・予約・売上）が未確認",
            "account_verified": "アカウント照合が未実施", "kyc_confirmed": "本人の KYC が未確認",
            "payout_jp_confirmed": "日本での受取方法が未確認"}
    missing = [m for k, m in need.items() if config.get(k) is not True]
    if config.get("mode") != "send":
        missing.append("mode が send でない（初期は dry_run）")
    if missing:
        raise FanvueStop("送信しない: " + "／".join(missing))


def link_allowed(config: dict) -> bool:
    """一般向け SNS への販売リンク掲載は、双方の規約確認と本人の承認がそろうときだけ。"""
    l = config.get("link") or {}
    return all(l.get(k) is True for k in ("fanvue_terms_checked", "instagram_terms_checked", "owner_approved"))


class FanvueClient(Protocol):   # 実装は公式文書の確認後。今は未接続
    def upload_media(self, asset: dict) -> dict: ...
    def create_post(self, product: dict, media_ids: list[str]) -> dict: ...


def plan(config, product, catalog, ledger) -> dict:
    """通信なしの送信計画。"""
    gate(config, product, catalog, ledger, send=False)
    return {"product_id": product["product_id"], "mode": config.get("mode"), "steps":
            [f"媒体登録 {a['path']}（sha256 {a['sha256'][:16]}）" for a in product["assets"]] +
            [f"有料投稿 ${product['price']['usd']}（AI 表示 ON）予定 {product.get('publish_at') or '未定'}"]}


def run(config, product, catalog, ledger, client: FanvueClient) -> dict:
    """送信（テストではモック）。結果が不明なら unknown を記録して止める。再試行しない。"""
    gate(config, product, catalog, ledger, send=True)
    entry = {"product_id": product["product_id"], "status": "unknown", "media_ids": []}
    ledger.setdefault("entries", []).append(entry)
    for a in product["assets"]:
        r = client.upload_media(a)
        if r.get("status") != "ready" or not r.get("id"):
            entry["error"] = f"媒体登録の結果が不明・失敗: {a['path']}"
            raise FanvueStop(entry["error"])
        entry["media_ids"].append(r["id"])
    r = client.create_post(product, entry["media_ids"])
    if not r.get("id") or r.get("status") not in ("scheduled", "published"):
        entry["error"] = "投稿の作成結果が不明"
        raise FanvueStop(entry["error"])
    entry.update(status="sent", post_id=r["id"], post_status=r["status"])
    return entry


def earnings_summary(sales: list[dict], config: dict) -> dict:
    """売上の計測（手数料・出金目安）。税金・返金・為替・地域差は別に扱う。"""
    fee = config.get("platform_fee_rate", 0.20)
    gross = round(sum(s.get("gross_usd", 0) for s in sales), 2)
    net = round(gross * (1 - fee), 2)
    pm = config.get("payout_minimum") or {}
    contents = len({s.get("product_id") for s in sales})
    return {"gross_usd": gross, "fee_usd": round(gross - net, 2), "net_usd": net, "contents": contents,
            "payout_threshold_met": net >= pm.get("usd", 20) and contents >= pm.get("contents", 5),
            "note": "手数料・出金目安は本人申告の値（公式で未確認）。税金・返金・チャージバック・地域差・為替は含まない"}
