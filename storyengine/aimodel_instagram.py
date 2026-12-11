"""AIモデル（works/ai-model）の Instagram。投稿先は作品専用のアカウントだけ（自販機・UNSCRIPTED AI の認証は使わない）。

- 認証は INSTAGRAM_AIMODEL_ACCESS_TOKEN／INSTAGRAM_AIMODEL_USER_ID（Actions のシークレット）だけを読む。
- inspect（接続先のユーザー名・ID・投稿数の上限）・list（投稿一覧）・find（同じ投稿の照合）は読み取りだけ。
- publish は1つの投稿（posts/<id>.json）を1回だけ。二重投稿の防止: 台帳に記録済み・前回の結果が不明・前回エラーなら送らない／
  送る直前に投稿一覧を読み、投稿文の1行目が同じものがあれば送らない／結果が分からなければ再送せず find で照合する。
- 動画・表紙は公開リポジトリに入れず、非公開の Google ドライブ（フォルダ「AIモデル」）から取り出して sha256 を照合し、
  取り込みの間だけ公開リンクを付けて必ず外す。
- ユーザー名は config.json の instagram.username（開設後に決まった名前）と一致しなければ止める。
  未確定の間は username_candidates のどれかであることだけを確かめ、ID とともに報告する（記録は利用者の確認後）。
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from .instagram import CAPTION_MAX, HASHTAGS_MAX, InstagramClient, wait_finished
from .storage import exclusive_lock

WORK_DIR = Path(__file__).resolve().parent.parent / "works" / "ai-model"
RESULT_PREFIX = "AIMODEL_IG_RESULT"
WORKFLOW = "aimodel-instagram.yml"
MODES = ("inspect", "list", "find", "publish")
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
    if not uid.isdigit():
        raise AimodelInstagramError(f"{USER_ENV} は数値の Instagram アカウント ID")
    mode = (cfg().get("login_mode") or "instagram")
    return InstagramClient(token, uid, opener=opener, login_mode=mode)


def _me(client: InstagramClient) -> dict[str, Any]:
    """接続先の ID とユーザー名。Instagram Login の /me は user_id（投稿に使う ID）を返すので id にそろえ、
    シークレットの ID と一致することも確かめる。"""
    me = dict(client.me())
    if getattr(client, "login_mode", "unified") == "instagram":
        me["id"] = str(me.get("user_id") or "")
        if me["id"] != str(client.user_id):
            raise AimodelInstagramError(f"接続先の ID（{me['id']}）が {USER_ENV} と違う。何もしない")
    return me


def check_account(client: InstagramClient, root: Path | None = None) -> dict[str, Any]:
    """接続先が作品専用のアカウントか。確定した名前があればそれと、なければ候補と照合する。"""
    c = cfg(root)
    me = _me(client)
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


# ---------------- 投稿（posts/<id>.json）と台帳 ----------------
def _root(root: Path | None) -> Path:
    return root or WORK_DIR


def spec(post: str, root: Path | None = None) -> dict[str, Any]:
    if not post or not post.replace("-", "").replace("_", "").isalnum():
        raise AimodelInstagramError("投稿の ID が不正")
    p = _root(root) / "posts" / f"{post}.json"
    if not p.exists():
        raise AimodelInstagramError(f"posts/{post}.json がない")
    sp = json.loads(p.read_text(encoding="utf-8"))
    cap = sp.get("caption") or ""
    if not cap or _first_line(cap) != sp.get("caption_first_line"):
        raise AimodelInstagramError("投稿文と caption_first_line が合わない")
    if len(cap) > CAPTION_MAX or sum(w.startswith("#") for w in cap.split()) > HASHTAGS_MAX:
        raise AimodelInstagramError("投稿文が Instagram の上限を超える")
    return sp


def _first_line(t: str | None) -> str:
    t = (t or "").strip()
    return t.splitlines()[0].strip() if t else ""


def ledger(root: Path | None = None) -> dict[str, Any]:
    p = _root(root) / "ledger.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"posts": {}}


def _save_ledger(d: dict[str, Any], root: Path | None = None) -> None:
    p = _root(root) / "ledger.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(p)


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def state(post: str, root: Path | None = None) -> str:
    """posted（記録済み）／unknown（結果不明。照合だけ）／error（前回エラー。自動で作り直さない）／new"""
    e = ledger(root)["posts"].get(post) or {}
    if e.get("instagram"):
        return "posted"
    ev = [h.get("event") for h in e.get("history") or []]
    # 起動の記録（instagram_dispatch）の後に確定の記録がなければ結果不明として扱う（途中で止まっても再送しない）
    return {"instagram_unknown": "unknown", "instagram_dispatch": "unknown",
            "instagram_error": "error"}.get(ev[-1] if ev else "", "new")


def plan(post: str, root: Path | None = None) -> dict[str, Any]:
    """送る前の確認（通信なし）。アカウントの照合が記録されていること、まだ送っていないこと、素材が保存済みであること。"""
    c, sp = cfg(root), spec(post, root)
    if not (c.get("username") and c.get("verified_user_id") and c.get("verified_username") == c["username"]):
        raise AimodelInstagramError("専用アカウントのユーザー名と ID の照合が記録されていない（inspect の後に記録する）")
    st = state(post, root)
    if st != "new":
        raise AimodelInstagramError({"posted": f"{post} は記録済み（送らない）",
                                     "unknown": f"{post} は前回の結果が不明（送らず find で照合する）",
                                     "error": f"{post} は前回エラー（自動で作り直さない。利用者の判断待ち）"}[st])
    if not approved(post, root):
        raise AimodelInstagramError(f"{post} は利用者の承認（動画・表紙・投稿文の sha256）が今の中身と一致しない（送らない）")
    for k in ("video", "cover"):
        if not (sp.get(k) or {}).get("drive_uri") or not (sp.get(k) or {}).get("sha256"):
            raise AimodelInstagramError(f"{k} の保存先（drive_uri）・sha256 が記録されていない")
    return {"post": post, "username": c["username"], "user_id": c["verified_user_id"],
            "video_sha256": sp["video"]["sha256"], "cover_sha256": sp["cover"]["sha256"],
            "caption_first_line": sp["caption_first_line"], "caption_chars": len(sp["caption"])}


def approved(post: str, root: Path | None = None) -> bool:
    """利用者の承認（動画・表紙・投稿文の sha256）が今の投稿の中身と一致するか。"""
    sp = spec(post, root)
    a = sp.get("approval") or {}
    return bool(a) and a.get("video_sha256") == sp["video"]["sha256"] and a.get("cover_sha256") == sp["cover"]["sha256"] \
        and a.get("caption_sha256") == hashlib.sha256(sp["caption"].encode()).hexdigest()


def _parse(t: str) -> _dt.datetime:
    d = _dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise AimodelInstagramError(f"publish_at にタイムゾーンがない: {t}")
    return d


def next_action(now: _dt.datetime, root: Path | None = None) -> dict[str, Any] | None:
    """定期処理（auto tick）の次の1件。承認と公開日時がそろい、時刻を過ぎた投稿だけ。なければ None（何もしない）。
    結果不明の投稿は照合だけ、エラーの投稿は止まる（飛ばして次を送らない）。"""
    try:
        c = cfg(root)
    except AimodelInstagramError:
        return None
    if not c.get("auto_post") or not (c.get("username") and c.get("verified_user_id")
                                      and c.get("verified_username") == c["username"]):
        return None
    d = _root(root) / "posts"
    due = []
    for p in sorted(d.glob("*.json")) if d.exists() else []:
        post = p.stem
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            return {"kind": "aimodel_ig_blocked", "post": post, "why": "posts の JSON が読めない"}
        if not raw.get("publish_at"):   # 公開日時のない投稿（手動の初回・企画中）は定期処理で扱わない
            continue
        try:
            sp = spec(post, root)
            st = state(post, root)
            if st == "posted":
                continue
            if st == "unknown":
                return {"kind": "aimodel_ig_reconcile", "post": post}
            if st == "error":
                return {"kind": "aimodel_ig_blocked", "post": post}
            if approved(post, root) and _parse(sp["publish_at"]) <= now:
                due.append((_parse(sp["publish_at"]), post))
        except AimodelInstagramError as e:
            return {"kind": "aimodel_ig_blocked", "post": post, "why": str(e)}
    if not due:
        return None
    return {"kind": "aimodel_ig_post", "post": min(due)[1]}   # 1回の実行で1本だけ


def find(post: str, client: InstagramClient, root: Path | None = None, limit: int = 50) -> dict[str, Any] | None:
    """投稿一覧から同じ投稿（投稿文の1行目が同じ）を探す。手動で上げたものも見つける。"""
    want = spec(post, root)["caption_first_line"]
    for m in client.recent_media(limit):
        if _first_line(m.get("caption")) == want:
            return {"media_id": m["id"], "url": m.get("permalink"), "timestamp": m.get("timestamp")}
    return None


def _fetch_verified(store, uri: str, sha: str, suffix: str) -> Path:
    d = Path(tempfile.mkdtemp(prefix="aimodel-"))
    p = store.download(uri, d / f"f{suffix}")
    if hashlib.sha256(p.read_bytes()).hexdigest() != sha:
        raise AimodelInstagramError(f"保存先の{suffix}が記録の sha256 と一致しない（送らない）")
    return p


def _publish(post: str, client: InstagramClient, store, root, log, sleep, poll_interval, max_wait) -> dict[str, Any]:
    if store is None:
        raise AimodelInstagramError("動画の受け渡し先（Google ドライブ）がない")
    sp = spec(post, root)
    _fetch_verified(store, sp["video"]["drive_uri"], sp["video"]["sha256"], ".mp4")
    _fetch_verified(store, sp["cover"]["drive_uri"], sp["cover"]["sha256"], ".jpg")
    shared: list[tuple[str, str]] = []
    out: dict[str, Any] = {}
    try:
        vperm, vurl = store.share_public(sp["video"]["drive_uri"])
        shared.append((sp["video"]["drive_uri"], vperm))
        cperm, curl = store.share_public(sp["cover"]["drive_uri"])
        shared.append((sp["cover"]["drive_uri"], cperm))
        cid = client.create_reel(vurl, sp["caption"], cover_url=curl)
        out["container_id"] = cid
        log(f"コンテナ {cid}（取り込みを待つ）")
        wait_finished(client, cid, interval=poll_interval, max_wait=max_wait, sleep=sleep)
        out["status"] = "sent_unknown"   # ここから先で途切れたら結果不明（再送しない）
        mid = client.publish(cid)
        d = client._req("GET", mid, {"fields": "id,permalink,timestamp,username,media_product_type"})
        if d.get("username") != cfg(root)["username"]:
            raise AimodelInstagramError(f"公開した投稿のユーザー名が {d.get('username')}")
        out.update(status="published", media_id=mid, url=d.get("permalink"), timestamp=d.get("timestamp"),
                   media_product_type=d.get("media_product_type"))
        return out
    except Exception as e:  # noqa: BLE001  公開の依頼より後で途切れたら sent_unknown のまま
        out.setdefault("status", "error")
        out["error"] = str(e)[:300]
        return out
    finally:
        for uri, perm in shared:
            try:
                store.unshare(uri, perm)
            except Exception as e:  # noqa: BLE001
                log(f"[注意] 公開リンクを外せなかった（手動で外す）: {uri} {e}")


def remote_run(mode: str, client: InstagramClient, store=None, *, request_id: str, post: str = "",
               root: Path | None = None, log: Callable[[str], None] = print, sleep: Callable[[float], None] = time.sleep,
               poll_interval: float = 60, max_wait: float = 600) -> dict[str, Any]:
    res: dict[str, Any] = {"mode": mode, "post": post or None}
    try:
        if mode not in MODES:
            raise AimodelInstagramError(f"mode は {', '.join(MODES)} のどれか")
        me = check_account(client, root)
        res.update(username=me["username"], user_id=str(me.get("id")), matched=me["matched"])
        if mode in ("find", "publish"):
            m = find(post, client, root)
            if m or mode == "find":
                res.update(status="found" if m else "not_found", match=m)
            else:
                if me["matched"] != "username":
                    raise AimodelInstagramError("ユーザー名が config に確定していない（投稿しない）")
                pl = plan(post, root)
                if str(me.get("id")) != str(pl["user_id"]):
                    raise AimodelInstagramError("接続先の ID が記録と違う（投稿しない）")
                res["video_sha256"] = pl["video_sha256"]
                res.update(_publish(post, client, store, root, log, sleep, poll_interval, max_wait))
        elif mode == "inspect":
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


def run_cli(mode: str, request_id: str, post: str = "") -> int:
    """Actions の中だけ。"""
    store = None
    try:
        client = client_from_env()
        if mode == "publish":
            from .google_drive import GoogleDriveStore
            store = GoogleDriveStore({"params": {"folder_name": cfg().get("drive_folder") or "AIモデル"}})
    except Exception as e:  # noqa: BLE001
        print(f"{RESULT_PREFIX} {request_id} " + json.dumps({"mode": mode, "post": post or None, "status": "error",
                                                             "error": str(e)[:300]}, ensure_ascii=False, sort_keys=True))
        return 3
    r = remote_run(mode, client, store, request_id=request_id, post=post)
    return 0 if r.get("status") not in ("error", "sent_unknown") else 3


# ---------------- 起動（Claude 側）と記録 ----------------
def _gh(args: list[str]) -> str:
    from .ailab import _gh as gh
    return gh(args)


def parse_result(log_text: str, request_id: str) -> dict[str, Any] | None:
    key = f"{RESULT_PREFIX} {request_id} "
    for line in log_text.splitlines():
        i = line.find(key)
        if i != -1:
            return json.loads(line[i + len(key):])
    return None


def dispatch(mode: str, post: str = "", *, gh=None, wait=time.sleep, polls: int = 120) -> tuple[dict[str, Any] | None, str]:
    from .auto import _job_log
    gh = gh or _gh
    rid = secrets.token_hex(16)
    gh(["-X", "POST", f"repos/{{owner}}/{{repo}}/actions/workflows/{WORKFLOW}/dispatches", "-f", "ref=main",
        "-f", f"inputs[mode]={mode}", "-f", f"inputs[post]={post}", "-f", f"inputs[request_id]={rid}"])
    run = None
    for _ in range(polls):
        runs = json.loads(gh([f"repos/{{owner}}/{{repo}}/actions/workflows/{WORKFLOW}/runs?per_page=20"]))["workflow_runs"]
        run = next((r for r in runs if rid in (r.get("display_title") or "")), None)
        if run and run["status"] == "completed":
            break
        wait(10)
    if not run or run["status"] != "completed":
        return None, rid
    for j in json.loads(gh([f"repos/{{owner}}/{{repo}}/actions/runs/{run['id']}/jobs"]))["jobs"]:
        res = parse_result(_job_log(gh, j["id"], wait), rid)
        if res:
            return res, rid
    return None, rid


def record(post: str, res: dict[str, Any], *, verification: str, root: Path | None = None) -> dict[str, Any]:
    """公開（published）・照合で見つけたもの（found）を台帳に記録する。二重に記録しない。"""
    c = cfg(root)
    if res.get("post") != post or res.get("username") != c.get("username"):
        raise AimodelInstagramError("結果が別の投稿・別のアカウントのもの（記録しない）")
    st, m = res.get("status"), res.get("match") or {}
    rec = ({"post_id": res.get("media_id"), "url": res.get("url"), "published_at": res.get("timestamp")} if st == "published"
           else {"post_id": m.get("media_id"), "url": m.get("url"), "published_at": m.get("timestamp")} if st == "found" else None)
    if not rec or not rec["post_id"]:
        raise AimodelInstagramError(f"記録できる結果ではない: {st}")
    with exclusive_lock(_root(root) / ".ledger.lock"):
        d = ledger(root)
        e = d["posts"].setdefault(post, {"history": []})
        if e.get("instagram"):
            raise AimodelInstagramError("記録済み（二重に記録しない）")
        e["instagram"] = {"at": _now(), **rec, "account": f"@{c['username']}", "user_id": res.get("user_id"),
                          "video_sha256": res.get("video_sha256") or spec(post, root)["video"]["sha256"],
                          "verification": verification}
        e.setdefault("history", []).append({"at": _now(), "event": f"instagram_{st}", "verification": verification})
        _save_ledger(d, root)
        return e


def mark(post: str, event: str, *, request_id: str, note: str = "", root: Path | None = None) -> None:
    with exclusive_lock(_root(root) / ".ledger.lock"):
        d = ledger(root)
        e = d["posts"].setdefault(post, {"history": []})
        e.setdefault("history", []).append({"at": _now(), "event": event, "request_id": request_id, "note": note[:300]})
        _save_ledger(d, root)


def post_once(post: str, *, gh=None, wait=time.sleep, polls: int = 120, root: Path | None = None) -> dict[str, Any]:
    """1回だけ送って記録する。結果が分からなければ再送せず find で照合し、見つからなければ結果不明として止める。"""
    plan(post, root)
    mark(post, "instagram_dispatch", request_id="-", note="送信の起動（この後の結果で確定）", root=root)
    res, rid = dispatch("publish", post, gh=gh, wait=wait, polls=polls)
    st = (res or {}).get("status")
    if st in ("published", "found"):
        return {"result": res, "entry": record(post, res, verification=f"actions_result:{rid}", root=root)}
    if st == "error":   # 公開の依頼より前の失敗（公開の依頼の後は sent_unknown になる）
        mark(post, "instagram_error", request_id=rid, note=res.get("error", ""), root=root)
        raise AimodelInstagramError(f"{post} の送信はエラー（作り直さない）: {res.get('error')}")
    found, frid = dispatch("find", post, gh=gh, wait=wait, polls=polls)
    if found and found.get("status") == "found":
        return {"result": found, "entry": record(post, found, verification=f"found:{frid}", root=root)}
    mark(post, "instagram_unknown", request_id=rid, note=str(st), root=root)
    raise AimodelInstagramError(f"{post} の送信結果が分からず、投稿一覧にも見つからない（再送しない）")


def reconcile(post: str, *, gh=None, wait=time.sleep, polls: int = 120, root: Path | None = None) -> dict[str, Any] | None:
    found, frid = dispatch("find", post, gh=gh, wait=wait, polls=polls)
    if found and found.get("status") == "found":
        return record(post, found, verification=f"found:{frid}", root=root)
    return None
