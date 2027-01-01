"""Instagram（Buffer 経由）へ渡す投稿素材一式を作る。投稿・予約・Buffer の登録はしない。

作るもの（第N話。費用 0円。既存の原版だけを使う）:
- 動画: ロゴなしの原版（final）に、投稿先アカウント名（publish/config.json の instagram_target.username）を
  作者表記として重ねた Instagram 専用版（生成記録の post_instagram 枠）。静止イントロは足さない。
- 表紙: 別画像を指定できない運用（Buffer）でも選べるよう、動画内のフレームを候補として書き出す
  （秒・フレーム番号・プロフィール一覧の 3:4 切り抜きの確認用画像）。
- 投稿文: publish/epNNN/instagram.md をもとに、AI 使用の明記を確かめ、ハッシュタグを上限以内にする。
- 受け渡しの記録: publish/epNNN/instagram_handoff.json（ファイル・ハッシュ・Drive の識別子・表紙フレーム・
  投稿先・品質確認・投稿候補日時）。Drive の受け渡しフォルダへ保存し、読み戻して照合する。

投稿候補日時は publish/instagram_queue.json（Buffer に入っている予約。本人か Dot が読み取りで更新）と
公開暦（YouTube の各話の公開日時）から決め、同じ日時に別の話の公開があれば「候補を分ける」にする。
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from . import publish
from .media import inspect_media, load_records
from .series import Series
from .storage import atomic_write_json, atomic_write_text, read_json

HANDOFF_VERSION = 1
MAX_HASHTAGS = 5
CAPTION_MAX = 2200
GRID_RATIO = (3, 4)          # プロフィール一覧の切り抜き（縦長の中央）
JST = _dt.timezone(_dt.timedelta(hours=9))


class PackError(RuntimeError):
    pass


def target(series: Series) -> dict[str, Any]:
    t = publish.publish_config(series).get("instagram_target") or {}
    if not t.get("username"):
        raise PackError("publish/config.json の instagram_target.username がありません")
    return t


def queue_path(series: Series) -> Path:
    return series.root / "publish" / "instagram_queue.json"


def load_queue(series: Series) -> dict[str, Any]:
    p = queue_path(series)
    return read_json(p) if p.exists() else {"entries": []}


def handoff_path(series: Series, n: int) -> Path:
    return publish.package_dir(series, n) / "instagram_handoff.json"


# ---------------------------------------------------------------- 投稿文
def caption(series: Series, n: int) -> dict[str, Any]:
    src = publish.package_dir(series, n) / "instagram.md"
    if not src.exists():
        raise PackError(f"{series.rel(src)} がありません（先に publish package）")
    text = src.read_text(encoding="utf-8").strip()
    lines = text.splitlines()
    tags: list[str] = []
    body: list[str] = []
    for ln in lines:
        found = re.findall(r"#[^\s#]+", ln)
        if found and not re.sub(r"#[^\s#]+", "", ln).strip():
            tags += [t for t in found if t not in tags]
        else:
            body.append(ln)
    while body and not body[-1].strip():
        body.pop()
    kept = tags[:MAX_HASHTAGS]
    out = "\n".join(body + ([""] if kept else []) + ([" ".join(kept)] if kept else [])) + "\n"
    checks = [
        {"item": "AI 使用の明記", "ok": bool(re.search(r"AI", out)), "value": "あり" if "AI" in out else "なし"},
        {"item": f"ハッシュタグ {MAX_HASHTAGS} 個以内", "ok": len(kept) <= MAX_HASHTAGS,
         "value": f"{len(kept)} 個（元 {len(tags)} 個）"},
        {"item": f"{CAPTION_MAX} 文字以内", "ok": len(out) <= CAPTION_MAX, "value": f"{len(out)} 文字"},
    ]
    return {"text": out, "hashtags": kept, "dropped_hashtags": tags[MAX_HASHTAGS:], "checks": checks,
            "source": series.rel(src)}


# ---------------------------------------------------------------- 表紙フレーム
def _frame(video: Path, idx: int, out: Path, vf: str = "") -> None:
    chain = f"select=eq(n\\,{idx})" + (f",{vf}" if vf else "")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-vf", chain,
                        "-frames:v", "1", "-fps_mode", "passthrough", str(out)], capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        raise PackError(f"フレームを書き出せません: {r.stderr[-300:]}")


def _luma(png: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-f", "lavfi", "-i",
                        f"movie={png},signalstats", "-show_entries", "frame_tags=lavfi.signalstats.YAVG",
                        "-of", "csv=p=0"], capture_output=True, text=True)
    try:
        return float(r.stdout.strip().splitlines()[0])
    except (IndexError, ValueError):
        return -1.0


def cover_candidates(series: Series, n: int, video: Path, fps: float, duration: float) -> list[dict[str, Any]]:
    """表紙案（edits/epNNN_covers.json）の時刻を先に、なければ静止画の時刻から候補を作る。"""
    times: list[tuple[float, str]] = []
    spec = series.root / "edits" / f"ep{n:03d}_covers.json"
    if spec.exists():
        for c in read_json(spec).get("covers", []):
            if "time" in c:
                times.append((float(c["time"]), c.get("label") or c.get("name", "")))
    man = publish.package_dir(series, n) / "manifest.json"
    if man.exists():
        for s in read_json(man).get("stills", []):
            times.append((float(s["time"]), "静止画の候補"))
    seen, cands = set(), []
    out_dir = series.resolve(f"media/ep{n:03d}/covers")
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = GRID_RATIO
    for t, label in times:
        idx = int(round(t * fps))
        if idx in seen or not (0.3 <= t <= duration - 0.3):
            continue
        seen.add(idx)
        full = out_dir / f"ig-frame-{t:05.2f}s.png"
        grid = out_dir / f"ig-frame-{t:05.2f}s-grid3x4.png"
        _frame(video, idx, full)
        _frame(video, idx, grid, f"crop=iw:iw*{h}/{w}")       # 1080x1920 → 中央 1080x1440（3:4）
        y = _luma(full)
        cands.append({"time_sec": round(idx / fps, 3), "frame_index": idx, "timecode": _tc(idx, fps),
                      "label": label, "file": series.rel(full), "grid_preview": series.rel(grid),
                      "sha256": hashlib.sha256(full.read_bytes()).hexdigest(), "bytes": full.stat().st_size,
                      "grid_sha256": hashlib.sha256(grid.read_bytes()).hexdigest(), "grid_bytes": grid.stat().st_size,
                      "mean_luma": round(y, 1), "ok": y >= 30})
    if not cands:
        raise PackError("表紙の候補にできる時刻がありません（edits/epNNN_covers.json か manifest の stills）")
    return cands


def _tc(idx: int, fps: float) -> str:
    f = int(round(fps))
    s, fr = divmod(idx, f)
    return f"00:00:{s:02d}:{fr:02d}"


# ---------------------------------------------------------------- 投稿候補日時
def slot_candidates(series: Series, n: int, now: _dt.datetime | None = None) -> dict[str, Any]:
    from . import auto
    now = now or _dt.datetime.now(JST)
    q = load_queue(series)
    t = target(series)
    hour, minute = map(int, str(q.get("post_time") or "19:00").split(":"))
    taken = {}
    for e in q.get("entries", []):
        if e.get("account") == t["username"] and e.get("status") in ("scheduled", "published", "adopted"):
            taken[e["at"]] = e
            if int(e.get("episode", 0)) == n:
                # adopted＝利用者が枠を採用済み（Buffer への登録は Dot 側）。scheduled/published＝Buffer に入っている
                st = "adopted" if e["status"] == "adopted" else "already_queued"
                return {"status": st, "entry": e, "candidates": [{"at": e["at"], "conflict": []}],
                        "note": e.get("note", "")}
    from . import ig_first
    slot = auto.slot_at(series, n) if ig_first.applies(series.root, "midnight", n) else None
    if slot:   # Instagram 先行: 目標は暦の公開枠そのもの（YouTube の予約は待たない）。ずらさない
        clash = taken.get(slot.isoformat())
        return {"status": "ready" if not clash else "split", "target_at": slot.isoformat(),
                "candidates": [{"at": slot.isoformat(), "conflict": [f"第{clash.get('episode')}話の Instagram 予約と同じ日時"] if clash else []}],
                "rule": "Instagram 先行: 暦の公開枠（YouTube も同じ日時で、Buffer の実予約の照合後に予約）。枠が埋まっていれば予約せず本人に確認"}
    last = max((_dt.datetime.fromisoformat(a) for a in taken), default=None)
    yt = {}
    for k in range(1, n + 3):
        try:
            d = auto.slot_date(series, k)
            yt[k] = _dt.datetime.combine(d, _dt.time(hour, minute), JST)
        except Exception:      # 暦がない作品
            pass
    start = max(filter(None, [now + _dt.timedelta(hours=2), yt.get(n),
                              (last + _dt.timedelta(days=1)) if last else None]))
    day = start.date() if start.time() <= _dt.time(hour, minute) else start.date() + _dt.timedelta(days=1)
    cands = []
    while len(cands) < 2:
        at = _dt.datetime.combine(day, _dt.time(hour, minute), JST)
        if at.isoformat() not in taken:
            clash = [k for k, v in yt.items() if v == at and k != n]
            cands.append({"at": at.isoformat(), "conflict": [f"第{k}話の YouTube 公開と同じ日時" for k in clash]})
            if not clash and len(cands) == 1:
                break
        day += _dt.timedelta(days=1)
    status = "ready" if not cands[0]["conflict"] else "split"
    return {"status": status, "candidates": cands,
            "rule": "Buffer の既存予約の翌日以降・その話の YouTube 公開以降の 19:00。別の話の公開と同じ日時なら予約せず候補を分ける"}


# ---------------------------------------------------------------- まとめ
def build(series: Series, n: int, *, now: _dt.datetime | None = None) -> dict[str, Any]:
    t = target(series)
    res = publish.post_video(series, n, slot_name="post_instagram", logo_text=t["username"])
    v = res["version"]
    video = series.resolve(v["file"])
    info = inspect_media(video)
    master = next(x for x in load_records(series, n)["slots"]["final"]["versions"] if x["sha256"] == v["conditions"]["master_sha256"])
    fps = 30.0
    for it in v["checks"]["items"]:
        if "フレームレート" in it["item"]:
            fps = float(re.findall(r"[\d.]+", it["value"])[0])
    covers = cover_candidates(series, n, video, fps, info["duration"])
    cap = caption(series, n)
    cap_file = publish.package_dir(series, n) / "instagram_poco.txt"
    atomic_write_text(cap_file, cap["text"])
    rec_cover = next((c for c in covers if c["ok"]), covers[0])
    qa = [
        {"item": "動画の書き出し確認（大きさ・fps・音量・音割れ・長さ・faststart）", "ok": bool(v["checks"]["ok"])},
        {"item": "作者表記", "ok": v["conditions"]["logo"]["text"] == t["username"], "value": v["conditions"]["logo"]["text"]},
        {"item": "静止イントロなし（原版と同じ長さ）", "ok": abs(info["duration"] - master["duration"]) < 0.05,
         "value": f"{info['duration']:.3f}秒（原版 {master['duration']}秒）"},
        {"item": "表紙フレームの明るさ", "ok": rec_cover["ok"], "value": f"平均 {rec_cover['mean_luma']}"},
        *cap["checks"],
    ]
    sched = slot_candidates(series, n, now)
    handoff = {
        "version": HANDOFF_VERSION, "episode": n, "title": publish.episode(series, n).get("title"),
        "created_at": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "destination": {"platform": "instagram", "account": "@" + t["username"], "route": t.get("route"),
                        "type": "reel", "not_to": ["@" + t["legacy_username"]] if t.get("legacy_username") else []},
        "video": {"file": v["file"], "sha256": v["sha256"], "bytes": v["bytes"], "duration": v["duration"],
                  "width": v["width"], "height": v["height"], "fps": fps,
                  "master": {"file": master["file"], "sha256": master["sha256"]},
                  "logo": v["conditions"]["logo"]["text"]},
        "cover": {"recommended": {k: rec_cover[k] for k in ("time_sec", "frame_index", "timecode", "label")},
                  "how": "Buffer・Instagram の「カバー」で動画内のフレームを選ぶ（別画像の指定は不要）。上の秒・フレームに合わせる",
                  "candidates": covers},
        "caption": {"file": series.rel(cap_file), "sha256": hashlib.sha256(cap["text"].encode()).hexdigest(),
                    "bytes": len(cap["text"].encode()),
                    "hashtags": cap["hashtags"], "dropped_hashtags": cap["dropped_hashtags"]},
        "qa": {"ok": all(q["ok"] for q in qa), "items": qa, "by": "ai"},
        "schedule": sched,
        "target_at": sched.get("target_at") or (sched.get("candidates") or [{}])[0].get("at"),
        "ai_label": True,
        "rules": ["投稿・予約は Buffer で本人（または承認を受けた Dot）が行う。このファイルは素材の受け渡しだけ",
                  "同じ話を二度予約しない（publish/instagram_queue.json と台帳で確認）",
                  "旧アカウントへは投稿しない", "Instagram の「AI 情報」ラベルは投稿時に付ける（Buffer で付けられない場合は投稿後にアプリで付ける）"],
        "drive": None,
    }
    atomic_write_json(handoff_path(series, n), handoff)
    return handoff


def persist(series: Series, n: int, store=None) -> dict[str, Any]:
    """受け渡しフォルダ（Drive）へ動画・表紙フレーム・投稿文を保存し、読み戻して照合。最後に handoff 自体を保存する。"""
    from . import google_drive
    h = read_json(handoff_path(series, n))
    folder = (publish.publish_config(series).get("instagram_target") or {}).get("drive_folder") or "poco.midnight Instagram 受け渡し"
    store = store or google_drive.GoogleDriveStore({"params": {"folder_name": folder}})
    files = [h["video"]["file"], h["caption"]["file"]] + [c["file"] for c in h["cover"]["candidates"]] \
        + [c["grid_preview"] for c in h["cover"]["candidates"]]
    out = {}
    for rel in files:
        p = series.resolve(rel)
        key = f"ep{n:03d}/{p.name}"
        uri = store.upload(p, key)           # 保存後にダウンロードして sha256 照合済み（違えば DriveError）
        fid = uri.removeprefix("gdrive://")
        out[rel] = {"uri": uri, "web": f"https://drive.google.com/file/d/{fid}/view",
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size, "verified": True}
    h["drive"] = {"folder": folder, "files": out,
                  "verified_at": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()}
    atomic_write_json(handoff_path(series, n), h)
    hp = handoff_path(series, n)
    uri = store.upload(hp, f"ep{n:03d}/{hp.name}")
    return {"folder": folder, "files": out, "handoff": uri}
