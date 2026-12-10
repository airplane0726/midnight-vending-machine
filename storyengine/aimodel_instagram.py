"""AIモデル（works/ai-model）の Instagram。投稿先は作品専用のアカウントだけ（自販機・UNSCRIPTED AI の認証は使わない）。

- 認証は INSTAGRAM_AIMODEL_ACCESS_TOKEN／INSTAGRAM_AIMODEL_USER_ID（Actions のシークレット）だけを読む。
- 今あるのは読み取りだけ: inspect（接続先のユーザー名・ID・投稿数の上限）と list（投稿一覧）。投稿（publish）はまだない。
- ユーザー名は config.json の instagram.username（開設後に決まった名前）と一致しなければ止める。
  未確定の間は username_candidates のどれかであることだけを確かめ、ID とともに報告する（記録は利用者の確認後）。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

from .instagram import InstagramClient

WORK_DIR = Path(__file__).resolve().parent.parent / "works" / "ai-model"
RESULT_PREFIX = "AIMODEL_IG_RESULT"
WORKFLOW = "aimodel-instagram.yml"
MODES = ("inspect", "list")
TOKEN_ENV, USER_ENV = "INSTAGRAM_AIMODEL_ACCESS_TOKEN", "INSTAGRAM_AIMODEL_USER_ID"


class AimodelInstagramError(RuntimeError):
    pass


def cfg(root: Path | None = None) -> dict[str, Any]:
    p = (root or WORK_DIR) / "config.json"
    if not p.exists():
        raise AimodelInstagramError("works/ai-model/config.json がない")
    c = json.loads(p.read_text(encoding="utf-8")).get("instagram") or {}
    if not (c.get("username") or c.get("username_candidates")):
        raise AimodelInstagramError("config.json の instagram.username（または username_candidates）が未設定")
    return c


def client_from_env(opener=None) -> InstagramClient:
    token, uid = os.environ.get(TOKEN_ENV, ""), os.environ.get(USER_ENV, "")
    if not token or not uid:
        raise AimodelInstagramError(f"{TOKEN_ENV}／{USER_ENV} が Actions のシークレットに登録されていない（初回連携が必要）")
    return InstagramClient(token, uid, opener=opener, login_mode="unified")


def check_account(client: InstagramClient, root: Path | None = None) -> dict[str, Any]:
    """接続先が作品専用のアカウントか。確定した名前があればそれと、なければ候補と照合する。"""
    c = cfg(root)
    me = client.me()
    name = me.get("username")
    if c.get("username"):
        if name != c["username"]:
            raise AimodelInstagramError(f"接続先のユーザー名が {name}（期待 {c['username']}）。何もしない")
        if c.get("verified_user_id") and str(me.get("id")) != str(c["verified_user_id"]):
            raise AimodelInstagramError(f"接続先の ID が記録と違う（{me.get('id')}）。何もしない")
        me["matched"] = "username"
    else:
        if name not in (c.get("username_candidates") or []):
            raise AimodelInstagramError(f"接続先のユーザー名 {name} は候補 {c.get('username_candidates')} にない。何もしない")
        me["matched"] = "candidate"
    return me


def remote_run(mode: str, client: InstagramClient, *, request_id: str, root: Path | None = None,
               log: Callable[[str], None] = print) -> dict[str, Any]:
    res: dict[str, Any] = {"mode": mode}
    try:
        if mode not in MODES:
            raise AimodelInstagramError(f"mode は {', '.join(MODES)} のどれか")
        me = check_account(client, root)
        res.update(username=me["username"], user_id=str(me.get("id")), matched=me["matched"])
        if mode == "inspect":
            lim = client.publishing_limit()
            res.update(status="inspected", quota_usage=lim.get("quota_usage"),
                       quota_total=(lim.get("config") or {}).get("quota_total"))
        else:
            media = client.recent_media(50)
            res.update(status="listed", count=len(media),
                       media=[{"id": m.get("id"), "url": m.get("permalink"), "timestamp": m.get("timestamp"),
                               "first_line": ((m.get("caption") or "").strip().splitlines() or [""])[0][:80]}
                              for m in media])
    except Exception as e:  # noqa: BLE001  読み取りだけ。何も送っていない
        res.update(status="error", error=str(e)[:300])
    log(f"{RESULT_PREFIX} {request_id} {json.dumps(res, ensure_ascii=False, sort_keys=True)}")
    return res


def run_cli(mode: str, request_id: str) -> int:
    try:
        client = client_from_env()
    except AimodelInstagramError as e:
        print(f"{RESULT_PREFIX} {request_id} " + json.dumps({"mode": mode, "status": "error", "error": str(e)},
                                                            ensure_ascii=False, sort_keys=True))
        return 3
    r = remote_run(mode, client, request_id=request_id)
    return 0 if r.get("status") != "error" else 3
