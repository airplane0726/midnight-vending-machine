"""例外の承認（追加費用・運用変更が必要なときだけ）と、作品ごとの停止・再開。

- 依頼には一意の番号（英字1＋数字3、例 A123）を付け、対象作品・実行内容・最大費用・残額・許可すると何が起きるか・有効期限を持つ。
- 返信は「許可 A123」「却下 A123」「停止 <作品>」「再開 <作品>」の形だけ受け付ける（それ以外は何もしない）。
- 期限切れ・未回答・却下は許可ではない。許可は依頼の内容（target_sha）に結びつき、内容が変われば使えない。
- 同じ返信を2回送っても、記録は1回だけ（2回目は「すでに決定済み」）。使えるのは1回だけ（consume）。
- 記録は budget/exceptions.json（main にマージして共有する）。
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import secrets
from pathlib import Path
from typing import Any

from .storage import atomic_write_json, exclusive_lock, read_json

REPO_ROOT = Path(__file__).resolve().parent.parent
REPLY = re.compile(r"^\s*(許可|却下)\s+([A-Z][0-9]{3})\s*$")
CONTROL = re.compile(r"^\s*(停止|再開)\s+([a-z0-9][a-z0-9-]*)\s*$")


class ExceptionError(RuntimeError):
    pass


def _path(root: Path | None) -> Path:
    return (root or REPO_ROOT) / "budget" / "exceptions.json"


def _load(root: Path | None) -> dict[str, Any]:
    p = _path(root)
    return read_json(p) if p.is_file() else {"note": "例外の承認と作品の停止・再開の記録", "requests": [], "paused": {}}


def _now(now: _dt.datetime | None = None) -> _dt.datetime:
    return (now or _dt.datetime.now(_dt.timezone.utc)).replace(microsecond=0)


def target_sha(target: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(target, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def create_request(*, work: str, action: str, max_cost_jpy: float, remaining_jpy: float, effect: str,
                   target: dict[str, Any], ttl_hours: float = 24, root: Path | None = None,
                   now: _dt.datetime | None = None) -> dict[str, Any]:
    """例外の承認依頼を作る（通知の本文も返す）。同じ内容で未決定の依頼があれば、それを返す（二重に作らない）。"""
    t = _now(now)
    sha = target_sha(target)
    with exclusive_lock(_path(root).parent / ".exceptions.lock"):
        d = _load(root)
        for r in d["requests"]:
            if r["target_sha"] == sha and r["status"] == "pending" and _dt.datetime.fromisoformat(r["expires_at"]) > t:
                return r
        used = {r["id"] for r in d["requests"]}
        while True:
            rid = secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") + f"{secrets.randbelow(1000):03d}"
            if rid not in used:
                break
        r = {"id": rid, "work": work, "action": action, "max_cost_jpy": round(max_cost_jpy), "remaining_jpy": round(remaining_jpy),
             "effect": effect, "target": target, "target_sha": sha, "status": "pending", "created_at": t.isoformat(),
             "expires_at": (t + _dt.timedelta(hours=ttl_hours)).isoformat()}
        d["requests"].append(r)
        atomic_write_json(_path(root), d)
    return r


def message(r: dict[str, Any]) -> str:
    exp = _dt.datetime.fromisoformat(r["expires_at"]).astimezone(_dt.timezone(_dt.timedelta(hours=9)))
    return (f"【例外の承認 {r['id']}】対象作品: {r['work']}／実行内容: {r['action']}／最大費用: {r['max_cost_jpy']}円／"
            f"残額: {r['remaining_jpy']}円／許可すると: {r['effect']}／期限: {exp:%m/%d %H:%M}。"
            f"返信は「許可 {r['id']}」か「却下 {r['id']}」。期限切れ・未回答は許可しません。")


def apply_reply(text: str, *, root: Path | None = None, now: _dt.datetime | None = None) -> dict[str, Any]:
    """返信を記録する。形が違う・番号が無い・期限切れ・決定済みなら、変更せずに理由を返す。"""
    t = _now(now)
    m, c = REPLY.match(text or ""), CONTROL.match(text or "")
    if not m and not c:
        return {"applied": False, "reason": "形式が違う（「許可 A123」「却下 A123」「停止 作品名」「再開 作品名」だけ受け付ける）"}
    with exclusive_lock(_path(root).parent / ".exceptions.lock"):
        d = _load(root)
        if c:
            work = c.group(2)
            paused = c.group(1) == "停止"
            if bool(d["paused"].get(work, {}).get("paused")) == paused:
                return {"applied": False, "reason": f"{work} はすでに{'停止' if paused else '再開'}済み", "work": work}
            d["paused"][work] = {"paused": paused, "at": t.isoformat()}
            atomic_write_json(_path(root), d)
            return {"applied": True, "work": work, "paused": paused}
        verb, rid = m.group(1), m.group(2)
        r = next((x for x in d["requests"] if x["id"] == rid), None)
        if not r:
            return {"applied": False, "reason": f"{rid} という依頼はない"}
        if r["status"] != "pending":
            return {"applied": False, "reason": f"{rid} はすでに {r['status']}（二重には記録しない）", "id": rid}
        if _dt.datetime.fromisoformat(r["expires_at"]) <= t:
            r["status"] = "expired"
            atomic_write_json(_path(root), d)
            return {"applied": False, "reason": f"{rid} は期限切れ（許可しない）", "id": rid}
        r["status"] = "approved" if verb == "許可" else "rejected"
        r["decided_at"] = t.isoformat()
        atomic_write_json(_path(root), d)
        return {"applied": True, "id": rid, "status": r["status"]}


def consume(rid: str, target: dict[str, Any], *, root: Path | None = None, now: _dt.datetime | None = None) -> dict[str, Any]:
    """許可を1回だけ使う。内容（target）が依頼時と違う・期限切れ・未許可・使用済みなら ExceptionError。"""
    t = _now(now)
    with exclusive_lock(_path(root).parent / ".exceptions.lock"):
        d = _load(root)
        r = next((x for x in d["requests"] if x["id"] == rid), None)
        if not r or r["status"] != "approved":
            raise ExceptionError(f"{rid} は許可されていない（{r and r['status']}）")
        if r["target_sha"] != target_sha(target):
            raise ExceptionError(f"{rid} の許可は別の内容のもの（流用しない）")
        if _dt.datetime.fromisoformat(r["expires_at"]) <= t:
            raise ExceptionError(f"{rid} は期限切れ")
        r["status"] = "used"
        r["used_at"] = t.isoformat()
        atomic_write_json(_path(root), d)
        return r


def is_paused(work: str, *, root: Path | None = None) -> bool:
    return bool(_load(root)["paused"].get(work, {}).get("paused"))
