"""UNSCRIPTED AI（works/unscripted-ai）の Instagram リール投稿。投稿先は作品専用の @moyrr_ailab だけ。

- 認証は INSTAGRAM_AILAB_ACCESS_TOKEN／INSTAGRAM_AILAB_USER_ID（Actions のシークレット）だけを読む。
  自販機の INSTAGRAM_ACCESS_TOKEN／INSTAGRAM_USER_ID には切り替えない（読まない）。
- どのモードでも、最初に読み取りでユーザー名が config.json の instagram.username と一致することを確かめる。違えば何も送らない。
- 動画は YouTube に出したのと同じ承認済みの投稿版（package.json の sha256 と全文一致）。作り直さない。
  投稿文は承認済みの題・説明文から「#shorts」だけを外したもの（承認記録がある回は題・説明の sha256 も照合）。
- 送る前に投稿一覧を読み、同じ回（投稿文の1行目＝題が同じ）があれば送らない。結果が分からなければ再送せず、読んで照合する。
- 動画の受け渡しは自販機と同じ方式（非公開の Google ドライブに置き、取り込みの間だけ公開リンクを付けて必ず外す）。
- 失敗しても自動で作り直さない。Instagram の失敗で YouTube の公開・記録や自販機の運用を止めない（tick 側で分けて扱う）。
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import secrets
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from . import ailab
from .instagram import CAPTION_MAX, HASHTAGS_MAX, InstagramClient, InstagramError, wait_finished
from .storage import exclusive_lock

RESULT_PREFIX = "AILAB_IG_RESULT"
WORKFLOW = "ailab-instagram.yml"
MODES = ("inspect", "check", "find", "publish")
TOKEN_ENV, USER_ENV = "INSTAGRAM_AILAB_ACCESS_TOKEN", "INSTAGRAM_AILAB_USER_ID"
_SHORTS = re.compile(r"[ \t]*#shorts\b", re.IGNORECASE)


class AilabInstagramError(RuntimeError):
    pass


def cfg(root: Path | None = None) -> dict[str, Any]:
    c = ailab.config(root).get("instagram") or {}
    if not c.get("username") or not c.get("ledger_platform"):
        raise AilabInstagramError("config.json の instagram（username・ledger_platform）が未設定")
    return c


def enabled(root: Path | None = None) -> bool:
    """YouTube 公開後の自動投稿が有効か（初回連携でユーザー名を確認するまでは false のまま）。"""
    try:
        c = cfg(root)
    except AilabInstagramError:
        return False
    return bool(c.get("auto_after_youtube") and c.get("verified_username") == c["username"])


def _h(t: str) -> str:
    return hashlib.sha256(str(t).encode()).hexdigest()


def caption(n: int, root: Path | None = None) -> str:
    """承認済みの題・説明文から #shorts だけを外す。承認記録がある回は、承認した題・説明と一致するときだけ。"""
    pkg = ailab.package(n, root)
    if not pkg:
        raise AilabInstagramError(f"第{n}回の投稿版（package.json）がない")
    ap = ailab.ep_dir(n, root) / "approval.json"
    if ap.exists():
        a = json.loads(ap.read_text(encoding="utf-8"))
        if a.get("title_sha256") != _h(pkg["title"]) or a.get("description_sha256") != _h(pkg["description"]):
            raise AilabInstagramError("投稿版の題・説明が利用者の承認した版と違う（送らない）")
    title = _SHORTS.sub("", pkg["title"]).strip()
    desc = _SHORTS.sub("", pkg["description"]).strip()
    text = f"{title}\n\n{desc}".strip()
    if len(text) > CAPTION_MAX:
        raise AilabInstagramError(f"投稿文が {len(text)} 文字で、上限 {CAPTION_MAX} を超える")
    if sum(w.startswith("#") for w in text.split()) > HASHTAGS_MAX:
        raise AilabInstagramError(f"ハッシュタグが上限 {HASHTAGS_MAX} 個を超える")
    return text


def _first_line(t: str | None) -> str:
    return (t or "").strip().splitlines()[0].strip() if (t or "").strip() else ""


def verified_video(n: int, root: Path | None = None) -> tuple[Path, str]:
    """YouTube に出したのと同じ承認済み動画（sha256 全文一致）。品質確認・承認の照合も通す。"""
    ok, why = ailab.qa_passed(n, root)
    if not ok:
        raise AilabInstagramError(why)
    pkg = ailab.package(n, root)
    p = (root or ailab.WORK_DIR) / pkg["video"]["file"]
    if not p.exists():
        raise AilabInstagramError("投稿版の動画ファイルがない")
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    if digest != pkg["video"]["sha256"]:
        raise AilabInstagramError("動画の sha256 が投稿版と一致しない（送らない）")
    return p, digest


def _entry(n: int, root: Path | None = None) -> dict[str, Any]:
    return ailab.ledger(root)["episodes"].get(str(n)) or {}


def youtube_public(n: int, root: Path | None = None) -> bool:
    return ailab.config(root)["ledger_platform"] in (_entry(n, root).get("posts") or {})


def posted(n: int, root: Path | None = None) -> bool:
    return cfg(root)["ledger_platform"] in (_entry(n, root).get("posts") or {})


def unknown(n: int, root: Path | None = None) -> bool:
    """送信の結果が分からず、まだ照合で確定していない（以後は送らず読むだけ）。"""
    ev = [h.get("event") for h in _entry(n, root).get("history") or [] if str(h.get("event", "")).startswith("instagram_")]
    return bool(ev) and ev[-1] == "instagram_unknown" and not posted(n, root)


def failed(n: int, root: Path | None = None) -> bool:
    """以前の送信がエラーで終わった（自動では作り直さない。利用者の判断待ち）。"""
    ev = [h.get("event") for h in _entry(n, root).get("history") or [] if str(h.get("event", "")).startswith("instagram_")]
    return bool(ev) and ev[-1] == "instagram_error" and not posted(n, root)


def plan(n: int, root: Path | None = None) -> dict[str, Any]:
    """送る前の確認（通信なし）。"""
    c = cfg(root)
    if posted(n, root):
        raise AilabInstagramError(f"第{n}回は Instagram に記録済み（送らない）")
    if unknown(n, root):
        raise AilabInstagramError(f"第{n}回は前回の送信結果が分からない（送らず find で照合する）")
    if not youtube_public(n, root):
        raise AilabInstagramError(f"第{n}回は YouTube の公開が記録されていない（YouTube の公開確認の後に送る）")
    path, digest = verified_video(n, root)
    cap = caption(n, root)
    return {"episode": n, "username": c["username"], "video_file": str(path.relative_to(root or ailab.WORK_DIR)),
            "video_sha256": digest, "caption_chars": len(cap), "caption_first_line": _first_line(cap)}


# ---------------- Actions の中で動く部分 ----------------
def client_from_env(opener=None) -> InstagramClient:
    token, uid = os.environ.get(TOKEN_ENV, ""), os.environ.get(USER_ENV, "")
    if not token or not uid:
        raise AilabInstagramError(f"{TOKEN_ENV}／{USER_ENV} が Actions のシークレットに登録されていない（初回連携が必要）")
    return InstagramClient(token, uid, opener=opener, login_mode="unified")


def _check_account(client: InstagramClient, root: Path | None = None) -> dict[str, Any]:
    me = client.me()
    want = cfg(root)["username"]
    if me.get("username") != want:
        raise AilabInstagramError(f"接続先のユーザー名が {me.get('username')}（期待 {want}）。何も送らない")
    return me


def find(n: int, client: InstagramClient, root: Path | None = None, limit: int = 50) -> dict[str, Any] | None:
    """投稿一覧から同じ回を探す（投稿文の1行目＝題が同じ）。手動で上げたものも見つける。"""
    want = _first_line(caption(n, root))
    for m in client.recent_media(limit):
        if _first_line(m.get("caption")) == want:
            return {"media_id": m["id"], "url": m.get("permalink"), "timestamp": m.get("timestamp")}
    return None


def _details(client: InstagramClient, media_id: str) -> dict[str, Any]:
    return client._req("GET", media_id, {"fields": "id,permalink,timestamp,username,media_product_type"})


def remote_run(n: int | None, mode: str, client: InstagramClient, store=None, *, request_id: str,
               root: Path | None = None, log: Callable[[str], None] = print, sleep: Callable[[float], None] = time.sleep,
               poll_interval: float = 60, max_wait: float = 600) -> dict[str, Any]:
    res: dict[str, Any] = {"episode": n, "mode": mode}
    try:
        if mode not in MODES:
            raise AilabInstagramError(f"mode は {', '.join(MODES)} のどれか")
        me = _check_account(client, root)
        res.update(username=me["username"], user_id=str(me.get("id")))
        if mode == "inspect":
            lim = client.publishing_limit()
            res.update(status="inspected", quota_usage=lim.get("quota_usage"),
                       quota_total=(lim.get("config") or {}).get("quota_total"))
        elif mode == "find":
            m = find(n, client, root)
            res.update(status="found" if m else "not_found", match=m)
        elif mode == "check":
            pl = plan(n, root)
            m = find(n, client, root)
            res.update(status="found" if m else "checked", match=m, video_sha256=pl["video_sha256"])
        else:   # publish
            pl = plan(n, root)
            m = find(n, client, root)
            if m:   # すでにある（手動投稿・前回の送信）: 送らずに返す
                res.update(status="found", match=m, video_sha256=pl["video_sha256"])
            else:
                res["video_sha256"] = pl["video_sha256"]
                res.update(_publish(n, client, store, pl, root=root, log=log, sleep=sleep,
                                    poll_interval=poll_interval, max_wait=max_wait))
    except Exception as e:  # noqa: BLE001  送る前の失敗（認証・照合・保存先）はすべて error（何も公開していない）
        res.update(status="error", error=str(e)[:300])
    log(f"{RESULT_PREFIX} {request_id} {json.dumps(res, ensure_ascii=False, sort_keys=True)}")
    return res


def _publish(n: int, client: InstagramClient, store, pl: dict[str, Any], *, root, log, sleep, poll_interval, max_wait):
    if store is None:
        raise AilabInstagramError("動画の受け渡し先（Google ドライブ）がない")
    path = (root or ailab.WORK_DIR) / pl["video_file"]
    uri = store.upload(path, f"unscripted-ai/{pl['video_file']}")   # 非公開に保存し、取り出して一致を確認済み
    perm, url = store.share_public(uri)
    out: dict[str, Any] = {}
    try:
        cid = client.create_reel(url, caption(n, root))
        out["container_id"] = cid
        log(f"コンテナ {cid}（取り込みを待つ）")
        wait_finished(client, cid, interval=poll_interval, max_wait=max_wait, sleep=sleep)
        out["status"] = "sent_unknown"   # ここから先で途切れたら結果不明（再送しない）
        mid = client.publish(cid)
        d = _details(client, mid)
        if d.get("username") != cfg(root)["username"]:
            raise AilabInstagramError(f"公開した投稿のユーザー名が {d.get('username')}")
        out.update(status="published", media_id=mid, url=d.get("permalink"), timestamp=d.get("timestamp"),
                   media_product_type=d.get("media_product_type"))
        return out
    except Exception as e:  # noqa: BLE001  公開の依頼より後で途切れたら sent_unknown のまま（再送しない）
        out.setdefault("status", "error")
        out["error"] = str(e)[:300]
        return out
    finally:
        try:
            store.unshare(uri, perm)
        except Exception as e:  # noqa: BLE001
            log(f"[注意] 公開リンクを外せなかった（手動で外す）: {uri} {e}")


# ---------------- 記録（台帳）と、起動 ----------------
def parse_result(log_text: str, request_id: str) -> dict[str, Any] | None:
    key = f"{RESULT_PREFIX} {request_id} "
    for line in log_text.splitlines():
        i = line.find(key)
        if i != -1:
            return json.loads(line[i + len(key):])
    return None


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def record(n: int, res: dict[str, Any], *, verification: str, root: Path | None = None) -> dict[str, Any]:
    """公開（published）・照合で見つけたもの（found）を台帳に記録する。二重に記録しない。"""
    c = cfg(root)
    if res.get("episode") != n or res.get("username") != c["username"]:
        raise AilabInstagramError("結果が別の回・別のアカウントのもの（記録しない）")
    st = res.get("status")
    m = res.get("match") or {}
    post = ({"post_id": res.get("media_id"), "url": res.get("url"), "published_at": res.get("timestamp")} if st == "published"
            else {"post_id": m.get("media_id"), "url": m.get("url"), "published_at": m.get("timestamp")} if st == "found" else None)
    if not post or not post["post_id"]:
        raise AilabInstagramError(f"記録できる結果ではない: {st}")
    with exclusive_lock((root or ailab.WORK_DIR) / ".ledger.lock"):
        d = ailab.ledger(root)
        e = d["episodes"].setdefault(str(n), {"history": []})
        if c["ledger_platform"] in (e.get("posts") or {}):
            raise AilabInstagramError("Instagram に記録済み（二重に記録しない）")
        e.setdefault("posts", {})[c["ledger_platform"]] = {
            "at": _now(), **post, "account": f"@{c['username']}", "video_sha256": res.get("video_sha256"),
            "verification": verification}
        e.setdefault("history", []).append({"at": _now(), "event": f"instagram_{st}", "verification": verification})
        ailab._save_ledger(d, root)
        return e


def mark(n: int, event: str, *, request_id: str, note: str = "", root: Path | None = None) -> None:
    """instagram_unknown（結果不明。以後は読むだけ）・instagram_error（自動で作り直さない）を履歴に残す。"""
    with exclusive_lock((root or ailab.WORK_DIR) / ".ledger.lock"):
        d = ailab.ledger(root)
        e = d["episodes"].setdefault(str(n), {"history": []})
        e.setdefault("history", []).append({"at": _now(), "event": event, "request_id": request_id, "note": note[:300]})
        ailab._save_ledger(d, root)


def dispatch(n: int | None, mode: str, *, gh=ailab._gh, wait=time.sleep, polls: int = 120) -> tuple[dict[str, Any] | None, str]:
    from .auto import _job_log
    rid = secrets.token_hex(16)
    gh(["-X", "POST", f"repos/{{owner}}/{{repo}}/actions/workflows/{WORKFLOW}/dispatches", "-f", "ref=main",
        "-f", f"inputs[episode]={n or ''}", "-f", f"inputs[mode]={mode}", "-f", f"inputs[request_id]={rid}"])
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


def post_episode(n: int, *, gh=ailab._gh, wait=time.sleep, polls: int = 120, root: Path | None = None) -> dict[str, Any]:
    """1回だけ送って記録する。結果が分からなければ再送せず find で照合し、見つからなければ結果不明として止める。"""
    plan(n, root)
    res, rid = dispatch(n, "publish", gh=gh, wait=wait, polls=polls)
    st = (res or {}).get("status")
    if st in ("published", "found"):
        return {"result": res, "entry": record(n, res, verification=f"actions_result:{rid}", root=root)}
    if st == "error":
        mark(n, "instagram_error", request_id=rid, note=res.get("error", ""), root=root)
        raise AilabInstagramError(f"第{n}回の Instagram 送信はエラー（作り直さない）: {res.get('error')}")
    found, frid = dispatch(n, "find", gh=gh, wait=wait, polls=polls)
    if found and found.get("status") == "found":
        return {"result": found, "entry": record(n, found, verification=f"found:{frid}", root=root)}
    mark(n, "instagram_unknown", request_id=rid, note=str(st), root=root)
    raise AilabInstagramError(f"第{n}回の送信結果が分からず、投稿一覧にも見つからない（再送しない）")


def reconcile(n: int, *, gh=ailab._gh, wait=time.sleep, polls: int = 120, root: Path | None = None) -> dict[str, Any] | None:
    """結果不明の回を読み取りだけで照合する（送らない）。見つかれば記録、なければ None。"""
    found, frid = dispatch(n, "find", gh=gh, wait=wait, polls=polls)
    if found and found.get("status") == "found":
        return record(n, found, verification=f"found:{frid}", root=root)
    return None


def next_episode(root: Path | None = None) -> dict[str, Any] | None:
    """自動投稿の次の対象（YouTube 公開済み・Instagram 未記録の最も古い回）。エラーの回で止まる（飛ばさない）。"""
    if not enabled(root):
        return None
    for k in sorted(ailab.ledger(root)["episodes"], key=int):
        n = int(k)
        if not youtube_public(n, root) or posted(n, root):
            continue
        if unknown(n, root):
            return {"kind": "ailab_ig_reconcile", "episode": n}
        if failed(n, root):
            return {"kind": "ailab_ig_blocked", "episode": n}
        return {"kind": "ailab_ig_post", "episode": n}
    return None
