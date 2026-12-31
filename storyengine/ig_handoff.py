"""Instagram（Work・Buffer）への受け渡し票の検証（PC なし）。

Work が唯一の予約担当。Claude は予約しない。受け渡し票は、承認済みの非公開 Drive の MP4 を
**共有範囲を変えずに**渡すための1セット。欠けている・食い違う票は渡さない（Work は予約しない）。
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

REQUIRED = ("work", "episode", "account", "drive_file_id", "sha256", "size_bytes", "cover_sec",
            "caption", "hashtags", "ai_label", "youtube_video_id", "youtube_publish_at", "instagram_at",
            "drive_sharing", "approved_sha256")


def validate(t: dict[str, Any]) -> list[str]:
    """問題の一覧（空なら渡してよい）。"""
    errs = [f"{k} がない" for k in REQUIRED if t.get(k) in (None, "", [])]
    if errs:
        return errs
    if not re.fullmatch(r"[0-9a-f]{64}", str(t["sha256"])):
        errs.append("sha256 は64文字の16進")
    if t["sha256"] != t["approved_sha256"]:
        errs.append("sha256 が承認済みの版と一致しない")
    if not isinstance(t["size_bytes"], int) or t["size_bytes"] <= 0:
        errs.append("size_bytes が正の整数でない")
    tags = t["hashtags"]
    if not isinstance(tags, list) or len(tags) > 5 or any(not str(x).startswith("#") for x in tags):
        errs.append("hashtags は # で始まる5個以内")
    if sum(1 for w in str(t["caption"]).split() if w.startswith("#")) > 0:
        errs.append("caption にハッシュタグを混ぜない（hashtags に分ける）")
    if t["ai_label"] is not True:
        errs.append("ai_label（AI 生成の表示）が ON でない")
    if t["drive_sharing"] != "private":
        errs.append("Drive の共有範囲は private のまま（公開共有にしない）")
    if not (isinstance(t["cover_sec"], (int, float)) and t["cover_sec"] >= 0):
        errs.append("cover_sec が0以上の秒でない")
    try:
        yt = _dt.datetime.fromisoformat(str(t["youtube_publish_at"]).replace("Z", "+00:00"))
        ig = _dt.datetime.fromisoformat(str(t["instagram_at"]).replace("Z", "+00:00"))
        if ig < yt:
            errs.append("Instagram の予定が YouTube の公開より前")
    except ValueError:
        errs.append("youtube_publish_at・instagram_at が日時でない")
    return errs
