"""Instagram 先行の公開順（Instagram 予約 → 照合 → 同じ日時で YouTube 予約）。

- Work が唯一の Instagram 予約担当（Buffer）。Claude・tick は Instagram を予約しない。
- 制作完了時に受け渡し票（承認済み動画・投稿文・タグ5個以内・AI ラベル・表紙・非公開 Drive の ID/sha/容量・目標 JST）をそろえる。
  YouTube の予約がなくても、Work は目標日時で予約できる。
- tick は、Buffer の実予約（予約 ID・アカウント・日時・Automatic・素材の sha256）が受け渡し票と一致すると記録されるまで、
  その回の YouTube 公開予約を出さない（非公開の下準備は可）。不一致・重複・結果不明・保留は止めて知らせる。
- 設定 instagram_first.json の enabled=false なら従来どおり（何も変えない）。from_episode 未満の回も従来どおり。
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Any

JST = _dt.timezone(_dt.timedelta(hours=9))
BUFFER_ID = re.compile(r"[0-9a-f]{24}")
SHA = re.compile(r"[0-9a-f]{64}")
LAYOUT = {   # 作品ごとのファイルの置き場所（作品のディレクトリからの相対）
    "midnight": {"config": "publish/instagram_first.json", "queue": "publish/instagram_queue.json",
                 "handoff": "publish/ep{n:03d}/instagram_handoff.json"},
    "ailab": {"config": "instagram_first.json", "queue": "instagram_queue.json",
              "handoff": "episodes/ep{n:03d}/instagram_handoff.json"},
}


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _at(v: str | None) -> _dt.datetime | None:
    if not v:
        return None
    try:
        t = _dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else None


def config(base: Path, layout: str) -> dict:
    return _read(base / LAYOUT[layout]["config"]) or {"enabled": False}


def applies(base: Path, layout: str, n: int) -> bool:
    c = config(base, layout)
    return bool(c.get("enabled")) and n >= int(c.get("from_episode", 10**9)) and n not in \
        [int(x) for x in c.get("exempt_episodes", [])]


def handoff(base: Path, layout: str, n: int) -> dict:
    return _read(base / LAYOUT[layout]["handoff"].format(n=n))


def _video(h: dict) -> dict:
    """自販機の票（video.sha256 など）と UNSCRIPTED AI の票（sha256 など）をそろえて読む。"""
    v = h.get("video") if isinstance(h.get("video"), dict) else {}
    drive = h.get("drive") or {}
    dfile = next(iter((drive.get("files") or {}).values()), {}) if isinstance(drive.get("files"), dict) else {}
    cap = h.get("caption") if isinstance(h.get("caption"), dict) else {}
    return {"sha256": v.get("sha256") or h.get("sha256"), "bytes": v.get("bytes") or h.get("size_bytes"),
            "drive_id": h.get("drive_file_id") or str(dfile.get("uri", "")).removeprefix("gdrive://") or None,
            "drive_sha256": dfile.get("sha256") or h.get("sha256"),
            "drive_sharing": h.get("drive_sharing") or ("private" if dfile else None),
            "cover_sec": (h.get("cover") or {}).get("recommended", {}).get("time_sec") if isinstance(h.get("cover"), dict) else h.get("cover_sec"),
            "hashtags": cap.get("hashtags") or h.get("hashtags"),
            "caption": cap.get("file") or h.get("caption_file"),
            "ai_label": h.get("ai_label", True if (h.get("qa") or {}).get("ok") and cap else None),
            "target_at": h.get("target_at") or h.get("instagram_at") or
                         next((c.get("at") for c in ((h.get("schedule") or {}).get("candidates") or [])), None),
            "approved_sha256": h.get("approved_sha256") or v.get("sha256")}


def handoff_errors(base: Path, layout: str, n: int, *, slot: _dt.datetime | None = None) -> list[str]:
    """制作完了時にそろっているべき項目（YouTube の予約は要らない）。"""
    h = handoff(base, layout, n)
    if not h:
        return [f"第{n}回の受け渡し票がない"]
    v, e = _video(h), []
    if not SHA.fullmatch(str(v["sha256"] or "")):
        e.append("動画の sha256 がない")
    if v["approved_sha256"] and v["sha256"] != v["approved_sha256"]:
        e.append("動画が承認済みの版と一致しない")
    if not isinstance(v["bytes"], int) or v["bytes"] <= 0:
        e.append("動画の容量がない")
    if not v["drive_id"] or v["drive_sha256"] != v["sha256"]:
        e.append("非公開 Drive の ID・sha256 照合がない")
    if v["drive_sharing"] != "private":
        e.append("Drive は非公開のまま")
    if not isinstance(v["cover_sec"], (int, float)):
        e.append("表紙の秒がない")
    tags = v["hashtags"] or []
    if not tags or len(tags) > 5 or any(not str(t).startswith("#") for t in tags):
        e.append("タグは # で始まる1〜5個")
    if not v["caption"]:
        e.append("投稿文がない")
    if v["ai_label"] is not True:
        e.append("AI ラベルが ON でない")
    t = _at(v["target_at"])
    if not t:
        e.append("目標日時（JST）がない")
    elif slot and t != slot:
        e.append(f"目標日時 {v['target_at']} が公開枠 {slot.isoformat()} と違う")
    return e


def receipts(base: Path, layout: str, n: int) -> list[dict]:
    q = _read(base / LAYOUT[layout]["queue"])
    acc = config(base, layout).get("account")
    rows = list(q.get("entries") or [])
    return [r for r in rows if int(r.get("episode", 0)) == n and (not acc or r.get("account") == acc)
            and r.get("status") != "withdrawn"]


def receipt_check(base: Path, layout: str, n: int, slot: _dt.datetime) -> tuple[bool, str]:
    """YouTube の公開予約を出してよいか。(True, "") なら可。"""
    c = config(base, layout)
    if n in [int(x) for x in c.get("held_episodes", [])]:
        return False, "保留"
    errs = handoff_errors(base, layout, n, slot=slot)
    if errs:
        return False, "受け渡し票が不完全: " + "／".join(errs)
    rs = receipts(base, layout, n)
    if not rs:
        return False, "Buffer の実予約が未記録（Work の予約待ち。YouTube の公開予約は出さない）"
    if len(rs) > 1:
        return False, f"同じ回の Instagram 予約が {len(rs)} 件（二重予約の疑い。止める）"
    r, v = rs[0], _video(handoff(base, layout, n))
    if r.get("status") not in ("scheduled", "published"):
        return False, f"Buffer の予約の状態が {r.get('status')}（結果不明・失敗は照合だけ）"
    if not BUFFER_ID.fullmatch(str(r.get("buffer_post_id", ""))):
        return False, "Buffer の予約 ID がない"
    if str(r.get("mode", "")).lower() != "automatic":
        return False, "Buffer の予約が Automatic でない"
    if _at(r.get("at")) != slot:
        return False, f"Instagram の予約日時 {r.get('at')} が公開枠 {slot.isoformat()} と違う"
    if r.get("video_sha256") != v["sha256"]:
        return False, "Buffer に入れた素材の sha256 が受け渡し票と一致しない（未記録を含む）"
    if not r.get("verified"):
        return False, "予約の確認者・確認日時（証跡）がない"
    return True, ""


WORKS = {"midnight-vending-machine": ("series/midnight-vending-machine", "midnight"),
         "unscripted-ai": ("works/unscripted-ai", "ailab")}


def base_for(work: str, root: Path | None = None) -> tuple[Path, str]:
    from .budget import REPO_ROOT
    if work not in WORKS:
        raise ValueError(f"作品が違う（{work}。{'/'.join(WORKS)}）")
    rel, layout = WORKS[work]
    return (root or REPO_ROOT) / rel, layout


def record_receipt(base: Path, layout: str, n: int, *, buffer_post_id: str, account: str, at: str, mode: str,
                   video_sha256: str, verified: str, now: str | None = None) -> dict:
    """Work の報告を照合してから写しに記録する（Buffer は操作しない）。同じ回・同じアカウントは一度だけ。
    受け渡し票の sha256・目標日時と一致しない報告は記録しない（書き込む前に止める）。"""
    c = config(base, layout)
    v = _video(handoff(base, layout, n))
    if not v["sha256"]:
        raise ValueError(f"第{n}回の受け渡し票がない")
    if video_sha256 != v["sha256"]:
        raise ValueError("Buffer に入れた素材の sha256 が受け渡し票と一致しない")
    if _at(at) is None or _at(at) != _at(v["target_at"]):
        raise ValueError(f"予約日時 {at} が受け渡し票の目標日時 {v['target_at']} と違う")
    if not str(verified).strip():
        raise ValueError("確認者・確認日時（証跡）がない")
    if c.get("account") and account != c["account"]:
        raise ValueError(f"アカウントが違う（{account}。期待 {c['account']}）")
    if receipts(base, layout, n):
        raise ValueError("同じ回の予約がすでに記録されている（二重に記録しない）")
    if not BUFFER_ID.fullmatch(buffer_post_id) or str(mode).lower() != "automatic" or not _at(at):
        raise ValueError("予約 ID・Automatic・日時のどれかが不正")
    p = base / LAYOUT[layout]["queue"]
    q = _read(p) or {"entries": []}
    row = {"episode": n, "account": account, "at": at, "status": "scheduled", "mode": "Automatic", "route": "buffer",
           "buffer_post_id": buffer_post_id, "video_sha256": video_sha256, "verified": verified,
           "recorded_at": now or _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")}
    q.setdefault("entries", []).append(row)
    from .storage import atomic_write_json
    atomic_write_json(p, q)
    return row


def build_ailab_handoff(base: Path, n: int, *, cover_sec: float, manifest: str, target_at: str) -> dict:
    """UNSCRIPTED AI の受け渡し票を、承認済みの package.json と Drive 保存の目録から作る（YouTube の予約は要らない）。"""
    d = base / f"episodes/ep{n:03d}"
    pkg = _read(d / "package.json")
    man = _read(base / manifest)
    f = next((x for x in man.get("files", []) if x.get("path") == f"episodes/ep{n:03d}/video.mp4"), None)
    if not pkg or not f or not f.get("verified") or f.get("sha256") != (pkg.get("video") or {}).get("sha256"):
        raise ValueError("承認済みの動画と一致する Drive 保存（読み戻し照合済み）がない")
    title = re.sub(r"\s*#shorts\b", "", pkg["title"]).strip()
    title = re.sub(r"\s#(\d+)\b", r" (Ep. \1)", title)
    tags = ["#" + "".join(w if w.isupper() else w.capitalize() for w in re.split(r"[^0-9A-Za-z]+", t))
            for t in pkg.get("tags", []) if t.lower() != "shorts"]
    tags = [t for t in dict.fromkeys(tags) if len(t) > 1][:5]
    cap = f"{title}\n\n{pkg['description'].strip()}\n\n{' '.join(tags)}\n"
    (d / "instagram_caption.txt").write_text(cap, encoding="utf-8")
    import hashlib
    h = {"version": 1, "work": "unscripted-ai", "episode": n, "account": "@" + (config(base, "ailab").get("account") or ""),
         "scheduler": "Work（唯一の予約担当）", "drive_file_id": f["uri"].removeprefix("gdrive://"), "drive_sharing": "private",
         "sha256": f["sha256"], "approved_sha256": pkg["video"]["sha256"], "size_bytes": f["bytes"], "cover_sec": cover_sec,
         "caption_file": f"episodes/ep{n:03d}/instagram_caption.txt", "caption_sha256": hashlib.sha256(cap.encode()).hexdigest(),
         "hashtags": tags, "ai_label": True, "instagram_at": target_at, "target_at": target_at}
    from .storage import atomic_write_json
    atomic_write_json(d / "instagram_handoff.json", h)
    return h


def gate_note(n: int, why: str, label: str, now: _dt.datetime) -> dict:
    return {"kind": "alert", "key": f"igfirst-{label}-{n}-{now.astimezone(JST).date()}",
            "text": f"{label} 第{n}回: Instagram 先行の照合が未完了のため YouTube の公開予約を出さない（{why}）"}
