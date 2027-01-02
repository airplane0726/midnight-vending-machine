"""chiharu 一般向け（非性的なファッション）写真・動画の Fanvue 販売の枠組み。

初期状態は無効・ドライランだけ。送信クライアントは未接続（FanvueClient は抽象のみ。エンドポイントは推測しない）。
公式の公開情報（config.official_public）と、実アカウントで将来確かめる事実（config.account_facts）を混同しない。
止める条件: 無効／アカウント未照合／本人の KYC・日本での受取が未確認／公式 API 文書が未確認／価格不明・範囲外・未承認／
QA 不合格／AI 表示なし／権利未確認／素材・商品の重複／審査 NG／試行記録あり（送信済み・結果不明・実行中）。
試行は送信前に永続記録（attempts.json）へ書き、結果不明は照合（読み取り）だけ。再試行しない。
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Protocol

from . import budget
from .storage import atomic_write_json

BASE = Path("works/ai-model/fanvue")
SHA = re.compile(r"[0-9a-f]{64}")
PID = re.compile(r"fv-chiharu-[a-z0-9]+-\d{3}")
UNVERIFIED = "未確認"


class FanvueStop(budget.BudgetError):
    """販売の処理を止める理由（再試行しない）。"""


def _dir(root: Path | None) -> Path:
    return (root or budget.REPO_ROOT) / BASE


def load(root: Path | None = None) -> tuple[dict, dict, dict]:
    b = _dir(root)
    return tuple(json.loads((b / f).read_text()) for f in ("config.json", "catalog.json", "sales_ledger.json"))


def price_range(config: dict) -> tuple[float, float]:
    r = (config.get("official_public") or {}).get("post_price_usd") or {}
    return float(r.get("min", 3)), float(r.get("max", 500))


def price_errors(pr: dict, config: dict) -> list[str]:
    u = pr.get("usd")
    if isinstance(u, bool) or not isinstance(u, (int, float)) or not math.isfinite(u):
        return ["価格が不明・数値でない"]
    lo, hi = price_range(config)
    e = []
    if not lo <= u <= hi:
        e.append(f"価格 ${u} は投稿単価の範囲 ${lo:g}〜${hi:g} の外")
    if round(u, 2) != u:
        e.append("価格は小数第2位（セント）まで")
    if pr.get("approved") is not True or not pr.get("approval_id"):
        e.append("価格が本人に承認されていない")
    return e


def validate_product(p: dict[str, Any], catalog: dict[str, Any], config: dict | None = None) -> list[str]:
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
    e += price_errors(p.get("price") or {}, config or {})
    ap = p.get("approval") or {}
    if ap.get("status") != "approved" or sorted(ap.get("sha256s") or []) != sorted(a.get("sha256") for a in assets):
        e.append("販売の承認がない、または承認した素材と一致しない")
    return e


# ---- 試行記録（永続・重複なし） ----

def attempt_key(p: dict) -> str:
    """商品・素材・価格で決まる試行キー。同じ内容は二度送らない。"""
    body = json.dumps([p["product_id"], sorted(a["sha256"] for a in p["assets"]), p["price"]["usd"]], sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()[:24]


def _attempts_path(root) -> Path:
    return _dir(root) / "attempts.json"


def attempts(root=None) -> dict:
    p = _attempts_path(root)
    return json.loads(p.read_text()) if p.exists() else {"items": []}


@contextlib.contextmanager
def _lock(root):
    lp = _dir(root) / ".attempts.lock"
    try:
        fd = os.open(lp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise FanvueStop("別の実行が試行記録を使用中。待たずに止める（ロックは解除しない）")
    try:
        os.write(fd, str(os.getpid()).encode()); os.close(fd)
        yield
    finally:
        lp.unlink(missing_ok=True)


def _blocking(root, p) -> dict | None:
    k = attempt_key(p)
    return next((a for a in attempts(root)["items"]
                 if a["product_id"] == p["product_id"] or a["key"] == k), None)


def _save(root, data):
    atomic_write_json(_attempts_path(root), data)


def gate(config: dict, product: dict, catalog: dict, *, root=None, send: bool = False) -> None:
    errs = validate_product(product, catalog, config)
    if errs:
        raise FanvueStop("商品の条件を満たさない: " + "／".join(errs))
    if product.get("review_status") == "rejected":
        raise FanvueStop("Fanvue の審査 NG。作り直し・再申請は本人の判断")
    a = _blocking(root, product)
    if a:
        raise FanvueStop(f"{product['product_id']} は試行記録あり（{a['status']}・{a['attempt_id']}）。再送しない"
                         + ("。結果不明は reconcile で照合だけ" if a["status"] in ("pending", "unknown") else ""))
    if not send:
        return
    need = {"enabled": "販売の自動化が無効", "docs_verified": "公式 API 文書（OAuth・媒体・予約・売上）が未確認"}
    missing = [m for k, m in need.items() if config.get(k) is not True]
    af = config.get("account_facts") or {}
    for k, m in (("account_verified", "アカウント照合が未実施"), ("kyc_confirmed", "本人の KYC が未確認"),
                 ("payout_method_confirmed", "日本での受取方法（本人の口座で使えるか）が未確認")):
        if af.get(k) is not True:
            missing.append(m)
    if config.get("mode") != "send":
        missing.append("mode が send でない（初期は dry_run）")
    if not (config.get("first_send_approval") or {}).get(product["product_id"]):
        missing.append("初回の実送信の個別承認がない")
    if missing:
        raise FanvueStop("送信しない: " + "／".join(missing))


def link_allowed(config: dict) -> bool:
    l = config.get("link") or {}
    return all(l.get(k) is True for k in ("fanvue_terms_checked", "instagram_terms_checked", "owner_approved"))


class FanvueClient(Protocol):   # 実装は公式 API 文書を確認してから。今は未接続
    def upload_media(self, asset: dict, *, idempotency_key: str) -> dict: ...
    def create_post(self, product: dict, media_ids: list[str], *, idempotency_key: str) -> dict: ...
    def find_post(self, idempotency_key: str) -> dict | None: ...   # 照合（読み取りだけ）


def plan(config, product, catalog, *, root=None) -> dict:
    gate(config, product, catalog, root=root, send=False)
    return {"product_id": product["product_id"], "attempt_key": attempt_key(product), "mode": config.get("mode"),
            "steps": [f"媒体登録 {a['path']}（sha256 {a['sha256'][:16]}）" for a in product["assets"]] +
                     [f"有料投稿 ${product['price']['usd']}（AI 表示 ON）予定 {product.get('publish_at') or '未定'}"]}


def _now():
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def run(config, product, catalog, client: FanvueClient, *, root=None) -> dict:
    """送信（テストではモック）。送信前に pending を永続記録し、途中で例外・不明なら unknown にして止める。"""
    with _lock(root):
        gate(config, product, catalog, root=root, send=True)
        data = attempts(root)
        k = attempt_key(product)
        a = {"attempt_id": f"fva-{k[:12]}", "key": k, "product_id": product["product_id"], "status": "pending",
             "started_at": _now(), "media_ids": []}
        data["items"].append(a)
        _save(root, data)                                 # ここまで書けなければ送らない
    try:
        for asset in product["assets"]:
            r = client.upload_media(asset, idempotency_key=f"{k}-{asset['sha256'][:12]}")
            if r.get("status") != "ready" or not r.get("id"):
                raise FanvueStop(f"媒体登録の結果が不明・失敗: {asset['path']}")
            a["media_ids"].append(r["id"])
        r = client.create_post(product, a["media_ids"], idempotency_key=k)
        if not r.get("id") or r.get("status") not in ("scheduled", "published"):
            raise FanvueStop("投稿の作成結果が不明")
        a.update(status="sent", post_id=r["id"], post_status=r["status"], finished_at=_now())
    except Exception as ex:                                # 失敗・例外は全部「不明」。再試行しない
        a.update(status="unknown", error=str(ex), finished_at=_now())
        raise FanvueStop(f"送信の結果が不明（{a['attempt_id']}）。再送せず reconcile で照合: {ex}") from ex
    finally:
        with _lock(root):
            d = attempts(root)
            d["items"] = [a if x["attempt_id"] == a["attempt_id"] else x for x in d["items"]]
            _save(root, d)
    return a


def reconcile(attempt_id: str, client: FanvueClient, *, root=None) -> dict:
    """結果不明の試行を照合だけする（送らない）。見つかれば sent、なければ unknown のまま（本人の判断）。"""
    with _lock(root):
        d = attempts(root)
        a = next((x for x in d["items"] if x["attempt_id"] == attempt_id), None)
        if not a or a["status"] not in ("pending", "unknown"):
            raise FanvueStop("照合する結果不明の試行がない")
        found = client.find_post(a["key"])
        a["reconciled_at"] = _now()
        if found and found.get("id"):
            a.update(status="sent", post_id=found["id"], post_status=found.get("status"))
        else:
            a["reconcile_note"] = "見つからない。再送するかは本人の判断（自動では送らない）"
        _save(root, d)
        return a


# ---- 売上・出金の計測 ----

def earnings_summary(sales: list[dict], config: dict, *, account: dict | None = None) -> dict:
    """推定（売上から計算）と、アカウントの画面で確かめる値（利用可能残高・適格アップロード数）を分ける。"""
    off = config.get("official_public") or {}
    fee = (off.get("platform_fee_rate") or {}).get("value", 0.20)
    gross = sum(s.get("gross_usd", 0) for s in sales if s.get("kind", "sale") == "sale")
    refunds = sum(s.get("gross_usd", 0) for s in sales if s.get("kind") == "refund")
    est_fee = round(gross * fee, 2)
    acc = account or {}
    bal, up = acc.get("available_balance_usd"), acc.get("eligible_uploaded_contents")
    pm = off.get("payout_minimum") or {}
    if isinstance(bal, (int, float)) and isinstance(up, int):
        met: Any = bal >= pm.get("available_balance_usd", 20) and up >= pm.get("uploaded_contents", 5)
    else:
        met = UNVERIFIED
    return {"estimated": {"gross_usd": round(gross, 2), "refunds_usd": round(refunds, 2), "fee_usd": est_fee,
                          "net_usd": round(gross - refunds - est_fee, 2),
                          "note": "売上台帳からの推定。返金時の手数料の扱い・税金・チャージバック・為替は含めない"},
            "sold_products": len({s.get("product_id") for s in sales if s.get("kind", "sale") == "sale"}),
            "account": {"available_balance_usd": bal if bal is not None else UNVERIFIED,
                        "eligible_uploaded_contents": up if up is not None else UNVERIFIED,
                        "source": acc.get("source") or "実アカウントなし"},
            "payout_threshold_met": met,
            "payout_note": "出金条件は利用可能残高とアップロード済みコンテンツ数（売れた数や推定手取りではない）。地域差あり"}
