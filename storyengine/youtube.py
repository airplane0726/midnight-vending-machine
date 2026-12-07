"""YouTube（ショート）への送信。承認済みの投稿版だけを、関門を通してから「非公開」で送る。標準ライブラリのみ。

公式資料（検索で確認。接続時に再確認すること）:
- YouTube Data API v3 の videos.insert（再開可能アップロード）。OAuth のスコープは youtube.upload。
  チャンネルの確認（channels.list mine=true）には youtube.readonly を使う。
- 未審査の API プロジェクトからの投稿が「非公開」に制限されるかは、資料により記述が食い違う。
  ここでは常に privacyStatus=private で送り、利用者が YouTube の画面で確認してから公開する。
- 1日の投稿回数には割り当て（quota）がある（数値は接続時に確認）。

認証（スマホで行う。docs/youtube_setup.md）:
- OAuth Playground（リダイレクト URI https://developers.google.com/oauthplayground）に自分のクライアントを設定して承認し、
  リフレッシュトークンを GitHub の Actions シークレット YOUTUBE_REFRESH_TOKEN に登録する。
- クライアント ID・シークレットも YOUTUBE_CLIENT_ID・YOUTUBE_CLIENT_SECRET に登録する（Drive 用とは別の名前）。

方針:
- 承認台帳で「承認済み・sha256 一致・未投稿」を確かめ、保存先の投稿版を中身で照合してから送る。
- 段階（mode）: check＝トークンとチャンネルの確認だけ（送信なし）／upload＝非公開でアップロード（公開しない）。
- 失敗しても自動で作り直さない。結果は "YOUTUBE_RESULT <依頼ID> <JSON>" の1行（トークンは出さない）。
- 公開済みの記録（publish record）は、利用者が画面で公開した後に行う（非公開のアップロードは「公開」ではない）。
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import time
from pathlib import Path
from typing import Any, Callable

from . import publish
from .instagram import fetch_verified_post
from .series import Series

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
ANALYTICS_LAG_DAYS = 3        # 運用上の目安（行なしの原因は決めない）
SMALL_SAMPLE_VIEWS = 100      # 運用上の目安。これ未満は判断を保留（実測値は残す）
ANALYTICS_METRICS = "views,averageViewPercentage,averageViewDuration,shares,subscribersGained,likes,comments"
SCOPES = ("https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly")
# 公開範囲の変更（videos.update）に必要。公式資料では youtube.force-ssl・youtube・youtubepartner のどれか
SCOPE_PUBLISH = "https://www.googleapis.com/auth/youtube.force-ssl"
# videos.update で status を送るとき、送らなかった値は消える。既存の値を写して送る項目（publishAt は送らない）
STATUS_KEEP = ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")
REDIRECT_URI = "https://developers.google.com/oauthplayground"
TITLE_MAX, DESCRIPTION_MAX, TAGS_TOTAL_MAX = 100, 5000, 500
CATEGORY_FILM_ANIMATION = "1"
MODES = ("check", "upload", "publish", "inspect", "playlist", "auto", "find", "whoami", "hide-legacy", "stats",
         "schedule", "status")
# 予約公開（status.publishAt）: 公開日時がこれより近いときは設定しない（過去・直前の日時で即時公開になるのを防ぐ）
SCHEDULE_MIN_LEAD = 15 * 60
SCHEDULE_MAX_AHEAD_DAYS = 14
RESULT_PREFIX = "YOUTUBE_RESULT"
# 書き込みの直後は、読み直しても古い値が返ることがある（2026-12-06 第1話: 旧動画を private にした直後の読み直しが public、
# 作ったばかりの再生リストへの追加が HTTP 409 The operation was aborted）。読み直しは間を空けて数回だけ（再送はしない）。
SETTLE_TRIES, SETTLE_WAIT = 6, 10
_sleep = time.sleep


class YouTubeError(RuntimeError):
    pass


class YouTubeClient:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, *, opener=None) -> None:
        if not (client_id and client_secret and refresh_token):
            raise YouTubeError("YouTube の認証情報（クライアント ID・シークレット・リフレッシュトークン）がそろっていません")
        self._cid, self._csec, self._refresh = client_id, client_secret, refresh_token
        self._opener = opener or urllib.request.urlopen
        self._token: str | None = None
        self.calls: list[tuple[str, str]] = []

    def _send(self, req: urllib.request.Request, timeout: int = 120):
        self.calls.append((req.get_method(), req.full_url.split("?")[0]))
        try:
            return self._opener(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                body = json.loads(e.read().decode())
                err = body.get("error")
                detail = f" {err.get('message', '')}" if isinstance(err, dict) else f" {err}: {body.get('error_description', '')}"
            except Exception:  # noqa: BLE001
                pass
            hint = {400: "（リフレッシュトークンが無効・期限切れの可能性）", 401: "（認証の期限切れ）",
                    403: "（権限・割り当て・API の有効化を確認）"}.get(e.code, "")
            raise YouTubeError(f"YouTube API エラー HTTP {e.code}{hint}{detail}"[:500]) from None
        except urllib.error.URLError as e:
            raise YouTubeError(f"YouTube API に接続できません: {e.reason}") from None

    def token(self) -> str:
        if self._token:
            return self._token
        form = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": self._refresh,
                                       "client_id": self._cid, "client_secret": self._csec}).encode()
        with self._send(urllib.request.Request(TOKEN_URL, data=form, method="POST",
                                               headers={"Content-Type": "application/x-www-form-urlencoded"})) as r:
            tok = json.loads(r.read().decode())
        if not tok.get("access_token"):
            raise YouTubeError("アクセストークンを取得できませんでした")
        self._token = tok["access_token"]
        return self._token

    def _auth(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token()}", **(extra or {})}

    def my_channel(self) -> dict[str, Any]:
        url = f"{API}/channels?" + urllib.parse.urlencode({"part": "snippet", "mine": "true"})
        with self._send(urllib.request.Request(url, headers=self._auth())) as r:
            items = json.loads(r.read().decode()).get("items") or []
        if not items:
            raise YouTubeError("この認証に紐づく YouTube チャンネルが見つかりません")
        sn = items[0].get("snippet") or {}
        return {"id": items[0].get("id"), "title": sn.get("title"), "handle": sn.get("customUrl")}

    def video(self, video_id: str) -> dict[str, Any] | None:
        url = f"{API}/videos?" + urllib.parse.urlencode({"part": "status,snippet", "id": video_id})
        with self._send(urllib.request.Request(url, headers=self._auth())) as r:
            items = json.loads(r.read().decode()).get("items") or []
        return items[0] if items else None

    def make_public(self, video: dict[str, Any]) -> dict[str, Any]:
        """既存の動画の公開範囲だけを public にする（再アップロードしない）。他の status の値は写して保つ。"""
        cur = video.get("status") or {}
        status = {k: cur[k] for k in STATUS_KEEP if k in cur}
        status["privacyStatus"] = "public"
        body = json.dumps({"id": video["id"], "status": status}).encode()
        url = f"{API}/videos?" + urllib.parse.urlencode({"part": "status"})
        req = urllib.request.Request(url, data=body, method="PUT",
                                     headers=self._auth({"Content-Type": "application/json; charset=UTF-8"}))
        try:
            with self._send(req) as r:
                return json.loads(r.read().decode() or "{}")
        except YouTubeError as e:
            if "HTTP 403" in str(e):
                raise YouTubeError(f"{e} — 公開範囲の変更には追加の権限 youtube.force-ssl が必要です"
                                   "（docs/youtube_setup.md の手順でリフレッシュトークンを発行し直す）") from None
            raise

    def set_publish_at(self, video: dict[str, Any], publish_at: str) -> dict[str, Any]:
        """非公開の動画に予約公開の日時（status.publishAt、RFC3339）を設定する。公開範囲は private のまま。
        他の status の値は写して保つ。再アップロードしない。"""
        cur = video.get("status") or {}
        status = {k: cur[k] for k in STATUS_KEEP if k in cur}
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at
        body = json.dumps({"id": video["id"], "status": status}).encode()
        url = f"{API}/videos?" + urllib.parse.urlencode({"part": "status"})
        req = urllib.request.Request(url, data=body, method="PUT",
                                     headers=self._auth({"Content-Type": "application/json; charset=UTF-8"}))
        with self._send(req) as r:
            return json.loads(r.read().decode() or "{}")

    def make_private(self, video: dict[str, Any]) -> dict[str, Any]:
        """既存の動画の公開範囲だけを private にする（削除しない）。他の status の値は写して保つ。"""
        cur = video.get("status") or {}
        status = {k: cur[k] for k in STATUS_KEEP if k in cur}
        status["privacyStatus"] = "private"
        body = json.dumps({"id": video["id"], "status": status}).encode()
        url = f"{API}/videos?" + urllib.parse.urlencode({"part": "status"})
        req = urllib.request.Request(url, data=body, method="PUT",
                                     headers=self._auth({"Content-Type": "application/json; charset=UTF-8"}))
        with self._send(req) as r:
            return json.loads(r.read().decode() or "{}")

    def statistics(self, video_id: str) -> dict[str, Any]:
        items = self._get("videos", {"part": "statistics,contentDetails,snippet", "id": video_id}).get("items") or []
        return items[0] if items else {}

    def analytics(self, video_id: str, start: str, end: str, metrics: str) -> dict[str, Any]:
        """YouTube Analytics API（読み取り）。権限が足りなければ YouTubeError（HTTP 403）。"""
        url = ANALYTICS + "?" + urllib.parse.urlencode({"ids": "channel==MINE", "startDate": start, "endDate": end,
                                                        "metrics": metrics, "filters": f"video=={video_id}"})
        with self._send(urllib.request.Request(url, headers=self._auth())) as r:
            return json.loads(r.read().decode() or "{}")

    # ---- 読み取り（inspect）と再生リスト（playlist）
    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{API}/{path}?" + urllib.parse.urlencode(params)
        with self._send(urllib.request.Request(url, headers=self._auth())) as r:
            return json.loads(r.read().decode() or "{}")

    def _post(self, path: str, params: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
        url = f"{API}/{path}?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers=self._auth({"Content-Type": "application/json; charset=UTF-8"}))
        with self._send(req) as r:
            return json.loads(r.read().decode() or "{}")

    def video_full(self, video_id: str) -> dict[str, Any] | None:
        items = self._get("videos", {"part": "snippet,status,contentDetails,fileDetails", "id": video_id}).get("items") or []
        return items[0] if items else None

    def category_title(self, category_id: str, hl: str = "ja") -> str | None:
        items = self._get("videoCategories", {"part": "snippet", "id": category_id, "hl": hl}).get("items") or []
        return (items[0].get("snippet") or {}).get("title") if items else None

    def channel_full(self) -> dict[str, Any]:
        items = self._get("channels", {"part": "snippet,brandingSettings,status", "mine": "true"}).get("items") or []
        if not items:
            raise YouTubeError("この認証に紐づく YouTube チャンネルが見つかりません")
        return items[0]

    def my_playlists(self) -> list[dict[str, Any]]:
        return self._get("playlists", {"part": "snippet,status,contentDetails", "mine": "true", "maxResults": 50}
                         ).get("items") or []

    def playlist_video_ids(self, playlist_id: str) -> list[str]:
        out: list[str] = []
        token = None
        for _ in range(40):    # 50件ずつ（連載の話数が増えても全件を見る）
            params = {"part": "contentDetails", "playlistId": playlist_id, "maxResults": 50}
            if token:
                params["pageToken"] = token
            d = self._get("playlistItems", params)
            out += [(i.get("contentDetails") or {}).get("videoId") for i in d.get("items") or []]
            token = d.get("nextPageToken")
            if not token:
                break
        return out

    def uploads_playlist_id(self) -> str:
        items = self._get("channels", {"part": "contentDetails", "mine": "true"}).get("items") or []
        if not items:
            raise YouTubeError("この認証に紐づく YouTube チャンネルが見つかりません")
        return ((items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")

    def create_playlist(self, title: str, description: str, privacy: str = "public") -> str:
        d = self._post("playlists", {"part": "snippet,status"},
                       {"snippet": {"title": title, "description": description}, "status": {"privacyStatus": privacy}})
        if not d.get("id"):
            raise YouTubeError("再生リストを作れませんでした")
        return d["id"]

    def add_to_playlist(self, playlist_id: str, video_id: str, position: int | None = None) -> str:
        sn: dict[str, Any] = {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}
        if position is not None:
            sn["position"] = position
        d = self._post("playlistItems", {"part": "snippet"}, {"snippet": sn})
        return d.get("id", "")

    def upload_private(self, path: Path, meta: dict[str, Any]) -> str:
        """再開可能アップロードで、非公開の動画を1本作る。動画 ID を返す。"""
        size = Path(path).stat().st_size
        body = json.dumps(meta).encode()
        url = UPLOAD + "?" + urllib.parse.urlencode({"uploadType": "resumable", "part": "snippet,status"})
        req = urllib.request.Request(url, data=body, method="POST", headers=self._auth({
            "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
            "X-Upload-Content-Length": str(size)}))
        with self._send(req) as r:
            session = r.headers.get("Location")
        if not session or not session.startswith(UPLOAD):
            raise YouTubeError("アップロード先が返りませんでした")
        with open(path, "rb") as f:
            data = f.read()
        put = urllib.request.Request(session, data=data, method="PUT",
                                     headers=self._auth({"Content-Type": "video/mp4", "Content-Length": str(size)}))
        with self._send(put, timeout=900) as r:
            video = json.loads(r.read().decode() or "{}")
        if not video.get("id"):
            raise YouTubeError("動画 ID が返りませんでした（アップロードは作り直していません）")
        return video["id"]


def metadata_for(series: Series, n: int, channel: str = "legacy") -> dict[str, Any]:
    """publish/epNNN/youtube.md（# タイトル / # 説明 / # タグ）から、送る内容を作る。常に非公開。
    送信先チャンネルの description_replace（[[元, 新], ...]）があれば、説明の文字列をそのとおりに置き換える
    （承認済みの投稿パッケージは変えずに、移行先のチャンネルだけ作者リンクを直すため。動画は同じ）。"""
    text = (publish.package_dir(series, n) / "youtube.md").read_text(encoding="utf-8")
    parts = {m.group(1).strip(): m.group(2).strip() for m in re.finditer(r"(?m)^# (.+)\n([\s\S]*?)(?=^# |\Z)", text)}
    title, desc = parts.get("タイトル", ""), parts.get("説明", "")
    for pair in (channel_cfg(series, channel).get("description_replace") or []):
        if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(x, str) and x for x in pair)):
            raise YouTubeError("description_replace は [[元の文字列, 新しい文字列], ...] の形で書く")
        desc = desc.replace(pair[0], pair[1])
    tags = [t.strip() for t in parts.get("タグ", "").split(",") if t.strip()]
    if not title or len(title) > TITLE_MAX:
        raise YouTubeError(f"タイトルが空か、{TITLE_MAX} 文字を超えています（{len(title)}）")
    if len(desc) > DESCRIPTION_MAX or "<" in desc or ">" in desc:
        raise YouTubeError("説明が長すぎるか、使えない文字（< >）を含みます")
    if sum(len(t) for t in tags) + len(tags) > TAGS_TOTAL_MAX:
        raise YouTubeError("タグが長すぎます")
    yt = (publish.publish_config(series).get("youtube") or {})
    return {"snippet": {"title": title, "description": desc, "tags": tags,
                        "categoryId": str(yt.get("category_id") or CATEGORY_FILM_ANIMATION)},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "embeddable": True}}


CHANNEL_KEYS = ("legacy", "midnight", "ailab")
TOKEN_ENV = {"legacy": "YOUTUBE_REFRESH_TOKEN", "midnight": "YOUTUBE_MIDNIGHT_REFRESH_TOKEN", "ailab": "YOUTUBE_AILAB_REFRESH_TOKEN"}


def channel_cfg(series: Series, channel: str = "legacy") -> dict[str, Any]:
    """送信先チャンネルの設定（publish/config.json の youtube.channels）。
    legacy は旧チャンネル（第1・2話の投稿履歴。台帳の投稿先名 youtube）。ほかは台帳の投稿先名を分けて記録する。"""
    if channel not in CHANNEL_KEYS:
        raise YouTubeError(f"channel は {', '.join(CHANNEL_KEYS)} のどれか")
    yt = publish.publish_config(series).get("youtube") or {}
    c = dict((yt.get("channels") or {}).get(channel) or {})
    if channel == "legacy":
        c.setdefault("ledger_platform", "youtube")
        c.setdefault("token_env", "YOUTUBE_REFRESH_TOKEN")
        c.setdefault("playlist", yt.get("playlist") or {})
    c.setdefault("token_env", TOKEN_ENV[channel])   # 未登録でも whoami（どのチャンネルか確かめるだけ）はできる
    c.setdefault("playlist", {})
    return c


class _ChannelGuard:
    """送信先チャンネルの照合をする包み。最初にチャンネルを読むとき、または書き込みの直前に ID を確かめる
    （承認・sha256 などの手元の関門は、通信より先にそのまま働く）。"""
    WRITES = ("upload_private", "make_public", "add_to_playlist", "create_playlist")

    def __init__(self, client: "YouTubeClient", want: str, channel: str) -> None:
        self._c, self._want, self._channel, self._ok = client, want, channel, False

    def _check(self) -> dict[str, Any]:
        ch = self._c.my_channel()
        if ch.get("id") != self._want:
            raise YouTubeError(f"認証したチャンネル（{ch.get('id')}）が送信先 {self._channel} の登録（{self._want}）と違います。何もしません")
        self._ok = True
        return ch

    def my_channel(self) -> dict[str, Any]:
        return self._check()

    def __getattr__(self, name: str):
        attr = getattr(self._c, name)
        if name in self.WRITES:
            def guarded(*a, **k):
                if not self._ok:
                    self._check()
                return attr(*a, **k)
            return guarded
        return attr


def verify_channel(client: "YouTubeClient", c: dict[str, Any], channel: str, mode: str):
    """送信先の登録を確かめ、照合つきの client を返す（違うチャンネルなら書き込み前に止まる）。
    新しいチャンネルは、ID の登録（expected_channel_id）が無い間は whoami だけ許す。この段階では通信しない。"""
    want = c.get("expected_channel_id")
    if mode == "whoami":
        return client
    if not c.get("ledger_platform"):
        raise YouTubeError(f"送信先 {channel} はこの作品の投稿先として登録されていません（publish/config.json の youtube.channels）")
    if not want:
        if channel != "legacy":
            raise YouTubeError(f"送信先 {channel} のチャンネル ID が未登録です（whoami で確認し、利用者の承認後に登録）")
        return client
    return _ChannelGuard(client, want, channel)


def whoami(client: "YouTubeClient", channel: str, *, request_id: str = "", log: Callable[[str], None] = print) -> dict[str, Any]:
    """読み取りだけ。このトークンがどのチャンネルのものかを報告する（投稿・変更はしない）。"""
    ch = client.my_channel()
    result = {"mode": "whoami", "status": "identified", "channel_key": channel, "channel_id": ch.get("id"),
              "title": ch.get("title"), "handle": ch.get("handle")}
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def plan(series: Series, n: int, expected_sha: str, channel: str = "legacy") -> dict[str, Any]:
    man = publish.assert_can_post(series, n, channel_cfg(series, channel)["ledger_platform"])
    post = man["video"]["post"]
    if len(expected_sha) < 16 or not post["sha256"].startswith(expected_sha):
        raise YouTubeError("指定された sha256（先頭16文字以上）が承認済みの投稿版と一致しません")
    return {"episode": n, "video_file": post["file"], "video_sha256": post["sha256"], "meta": metadata_for(series, n, channel)}


def publish_uploaded(series: Series, n: int, *, expected_sha: str, client: YouTubeClient,
                     request_id: str = "", log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    """非公開でアップロード済み（承認台帳に記録済み）の動画を、再アップロードせずに公開にする。
    動画 ID は承認台帳から読む（入力では受け取らない）。公開後に実際の状態を取り直して確かめる。"""
    try:
        up = publish.assert_can_publish_upload(series, n, channel_cfg(series, channel)["ledger_platform"])
    except publish.PublishError as e:
        raise YouTubeError(str(e)) from None
    if len(expected_sha) < 16 or not up["post_sha256"].startswith(expected_sha):
        raise YouTubeError("指定された sha256（先頭16文字以上）が、アップロード済みの承認版と一致しません")
    ch = client.my_channel()
    v = client.video(up["video_id"])
    if not v:
        raise YouTubeError(f"動画 {up['video_id']} が見つかりません（削除された可能性。新しいアップロードはしません）")
    if (v.get("snippet") or {}).get("channelId") != ch.get("id"):
        raise YouTubeError("動画が接続先チャンネルのものではありません（公開しません）")
    before = (v.get("status") or {}).get("privacyStatus")
    log(f"確認: 第{n}話 動画 {up['video_id']} / チャンネル {ch.get('title')}（{ch.get('handle')}） / 現在の公開範囲 {before}")
    if before != "public":
        if (v.get("status") or {}).get("publishAt"):
            raise YouTubeError("予約公開が設定されています。予約を外してから公開してください（変更していません）")
        client.make_public(v)
    after = (client.video(up["video_id"]) or {}).get("status") or {}
    if after.get("privacyStatus") != "public":
        raise YouTubeError(f"公開範囲が public になっていません（現在: {after.get('privacyStatus')}）。作り直しはしていません")
    result = {"episode": n, "mode": "publish", "status": "published", "video_id": up["video_id"],
              "url": f"https://youtube.com/shorts/{up['video_id']}", "video_sha256": up["post_sha256"],
              "channel": ch.get("handle") or ch.get("title"), "channel_key": channel, "channel_id": ch.get("id"),
              "privacy_before": before, "privacy_after": "public",
              "upload_status": after.get("uploadStatus")}
    log(f"公開しました（再アップロードなし）: {result['url']}")
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def _parse_time(v: str | None) -> _dt.datetime | None:
    if not v:
        return None
    return _dt.datetime.fromisoformat(v.replace("Z", "+00:00"))


def schedule_publish(series: Series, n: int, *, expected_sha: str, client: YouTubeClient, request_id: str = "",
                     log: Callable[[str], None] = print, channel: str = "legacy",
                     now: _dt.datetime | None = None) -> dict[str, Any]:
    """アップロード済み（非公開・台帳に記録済み）の動画に、暦の公開日時で予約公開を設定する。再アップロードしない。
    条件: 承認済み・事前承認か暦の個別承認・sha256 一致・未公開の記録・チャンネル一致・動画が private・
    公開日時が SCHEDULE_MIN_LEAD 秒以上先かつ SCHEDULE_MAX_AHEAD_DAYS 日以内。設定後に読み直して確かめる。"""
    from . import auto
    pf = channel_cfg(series, channel)["ledger_platform"]
    try:
        up = publish.assert_can_publish_upload(series, n, pf)
    except publish.PublishError as e:
        raise YouTubeError(str(e)) from None
    if len(expected_sha) < 16 or not up["post_sha256"].startswith(expected_sha):
        raise YouTubeError("指定された sha256（先頭16文字以上）が、アップロード済みの承認版と一致しません")
    ok, why = auto.publish_allowed(series, n)
    if not ok:
        raise YouTubeError(f"第{n}話は公開の承認がありません（予約しない）: {why}")
    slot = auto.slot_at(series, n)
    if slot is None:
        raise YouTubeError(f"第{n}話の公開日時が暦にありません（予約しない）")
    now = now or _dt.datetime.now(_dt.timezone.utc)
    lead = (slot - now).total_seconds()
    if lead < SCHEDULE_MIN_LEAD:
        raise YouTubeError(f"公開日時 {slot.isoformat()} まで {int(lead)} 秒しかない（過去・直前の予約は即時公開になり得るので設定しない）")
    if lead > SCHEDULE_MAX_AHEAD_DAYS * 86400:
        raise YouTubeError(f"公開日時 {slot.isoformat()} が先すぎる（{SCHEDULE_MAX_AHEAD_DAYS} 日以内だけ予約する）")
    want = slot.astimezone(_dt.timezone.utc).replace(microsecond=0)
    want_s = want.strftime("%Y-%m-%dT%H:%M:%SZ")
    ch = client.my_channel()
    v = client.video(up["video_id"])
    if not v:
        raise YouTubeError(f"動画 {up['video_id']} が見つかりません（新しいアップロードはしません）")
    if (v.get("snippet") or {}).get("channelId") != ch.get("id"):
        raise YouTubeError("動画が接続先チャンネルのものではありません（予約しません）")
    st = v.get("status") or {}
    if st.get("privacyStatus") != "private":
        raise YouTubeError(f"動画が private ではありません（現在: {st.get('privacyStatus')}）。予約しません")
    have = _parse_time(st.get("publishAt"))
    if have and have != want:
        raise YouTubeError(f"別の予約日時 {st.get('publishAt')} が設定済みです（変更しません）")
    if not have:
        log(f"予約: 第{n}話 動画 {up['video_id']} / チャンネル {ch.get('title')} / 公開日時 {want_s}（{slot.isoformat()}）")
        client.set_publish_at(v, want_s)
    ok2, after = _settled(lambda: (client.video(up["video_id"]) or {}).get("status") or {},
                          lambda s2: s2.get("privacyStatus") == "private" and _parse_time(s2.get("publishAt")) == want)
    if not ok2:
        raise YouTubeError(f"予約の読み直しが一致しません（公開範囲 {after.get('privacyStatus')}, publishAt {after.get('publishAt')}）")
    result = {"episode": n, "mode": "schedule", "status": "scheduled", "video_id": up["video_id"],
              "url": f"https://youtube.com/shorts/{up['video_id']}", "publish_at": want_s,
              "already": bool(have), "channel_key": channel, "channel_id": ch.get("id"), "video_sha256": up["post_sha256"]}
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def video_status(series: Series, n: int, *, client: YouTubeClient, request_id: str = "",
                 log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    """読み取りだけ。台帳に記録した第n話の動画の公開範囲・予約日時・処理状態（変更しない）。"""
    pf = channel_cfg(series, channel)["ledger_platform"]
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    up = (e.get("uploads") or {}).get(pf) or (e.get("posts") or {}).get(pf)
    vid = (up or {}).get("video_id") or (up or {}).get("post_id")
    if not vid:
        raise YouTubeError(f"第{n}話の {pf} の動画記録がありません")
    ch = client.my_channel()
    v = client.video(vid)
    if not v:
        result = {"episode": n, "mode": "status", "status": "missing", "video_id": vid, "channel_id": ch.get("id")}
    else:
        st = v.get("status") or {}
        if (v.get("snippet") or {}).get("channelId") != ch.get("id"):
            raise YouTubeError("動画が接続先チャンネルのものではありません")
        result = {"episode": n, "mode": "status", "status": "read", "video_id": vid, "channel_id": ch.get("id"),
                  "privacy": st.get("privacyStatus"), "publish_at": st.get("publishAt"),
                  "upload_status": st.get("uploadStatus"), "url": f"https://youtube.com/shorts/{vid}"}
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def inspect(series: Series, n: int, *, client: YouTubeClient, request_id: str = "",
            log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    """読み取りだけ。アップロード済みの動画の実際の設定・チャンネルの未設定項目・再生リストを、
    この話の投稿文（publish/epNNN/youtube.md）と設定（publish/config.json の youtube）と比べて報告する。何も変更しない。"""
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    cc = channel_cfg(series, channel)
    up = (e.get("uploads") or {}).get(cc["ledger_platform"])
    if not up:
        raise YouTubeError(f"第{n}話の YouTube アップロード記録がありません（{channel}）")
    v = client.video_full(up["video_id"])
    if not v:
        raise YouTubeError(f"動画 {up['video_id']} が見つかりません")
    sn, st, cd = v.get("snippet") or {}, v.get("status") or {}, v.get("contentDetails") or {}
    want = metadata_for(series, n, channel)
    ch = client.channel_full()
    csn, cbr = ch.get("snippet") or {}, (ch.get("brandingSettings") or {})
    pl_title = (cc.get("playlist") or {}).get("title")
    pls = client.my_playlists()
    series_pl = next((p for p in pls if (p.get("snippet") or {}).get("title") == pl_title), None)
    in_pl = bool(series_pl) and up["video_id"] in client.playlist_video_ids(series_pl["id"])
    video = {
        "id": up["video_id"], "title": sn.get("title"), "title_matches": sn.get("title") == want["snippet"]["title"],
        "description": sn.get("description"), "description_matches": (sn.get("description") or "").strip()
        == want["snippet"]["description"].strip(),
        "tags": sn.get("tags") or [], "tags_match": sorted(sn.get("tags") or []) == sorted(want["snippet"]["tags"]),  # 順序は YouTube 側で変わる
        "category_id": sn.get("categoryId"), "category_title": client.category_title(sn.get("categoryId") or ""),
        "privacy": st.get("privacyStatus"), "upload_status": st.get("uploadStatus"),
        "made_for_kids": st.get("madeForKids"), "self_declared_made_for_kids": st.get("selfDeclaredMadeForKids"),
        "contains_synthetic_media": st.get("containsSyntheticMedia"), "license": st.get("license"),
        "embeddable": st.get("embeddable"), "default_language": sn.get("defaultLanguage"),
        "default_audio_language": sn.get("defaultAudioLanguage"), "duration": cd.get("duration"),
        "definition": cd.get("definition"), "in_series_playlist": in_pl,
        # 持ち主だけが読める、YouTube が受け取ったファイルの実測（ミリ秒）。contentDetails.duration は秒単位の表記
        "file_duration_ms": (v.get("fileDetails") or {}).get("durationMs"),
        "file_size": (v.get("fileDetails") or {}).get("fileSize"),
        "file_streams": [{k: x.get(k) for k in ("widthPixels", "heightPixels", "frameRateFps", "codec")}
                         for x in (v.get("fileDetails") or {}).get("videoStreams") or []]}
    channel = {
        "id": ch.get("id"), "title": csn.get("title"), "handle": csn.get("customUrl"),
        "description_set": bool((csn.get("description") or "").strip()),
        "description": csn.get("description") or "",
        "banner_set": bool((cbr.get("image") or {}).get("bannerExternalUrl")),
        "keywords": (cbr.get("channel") or {}).get("keywords"), "country": csn.get("country"),
        "default_language": (cbr.get("channel") or {}).get("defaultLanguage"),
        "made_for_kids": (ch.get("status") or {}).get("madeForKids"),
        "playlists": [{"title": (p.get("snippet") or {}).get("title"), "items": (p.get("contentDetails") or {}).get("itemCount"),
                       "privacy": (p.get("status") or {}).get("privacyStatus")} for p in pls],
        "series_playlist": pl_title, "series_playlist_exists": bool(series_pl)}
    result = {"episode": n, "mode": "inspect", "status": "inspected", "video": video, "channel": channel}
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def _settled(read: Callable[[], Any], ok: Callable[[Any], bool], tries: int | None = None) -> tuple[bool, Any]:
    """書き込みの後の状態を、間を空けて読み直す（最大 tries 回）。読めないとき・違うときは待ってもう一度。"""
    last: Any = None
    for i in range(tries or SETTLE_TRIES):
        if i:
            _sleep(SETTLE_WAIT)
        try:
            last = read()
        except YouTubeError:
            continue
        if ok(last):
            return True, last
    return False, last


def _add_to_series_playlist(client: YouTubeClient, cfg: dict[str, Any], vid: str) -> tuple[str, bool, bool]:
    """連載の再生リストへ入れる（無ければ作る。入っていれば何もしない）。
    追加は1回だけ送る。送信がエラー（HTTP 409 など）でも、読み直して入っていれば追加済みとする。
    読み直しても確かめられなければ、重ねて追加せずに止める（結果不明）。"""
    title = cfg.get("title")
    pls = client.my_playlists()
    pl = next((p for p in pls if (p.get("snippet") or {}).get("title") == title), None)
    created = False
    if pl is None:
        pid = client.create_playlist(title, cfg.get("description", ""), cfg.get("privacy", "public"))
        created = True
        # 作ったばかりの再生リストは、中身の一覧が読めない（404）・追加が 409 になることがある。読めるまで待ってから入れる
        _settled(lambda: client.playlist_video_ids(pid), lambda _: True)
        current: list[str] = []
    else:
        pid = pl["id"]
        current = client.playlist_video_ids(pid)
    if vid in current:
        return pid, created, False
    try:
        client.add_to_playlist(pid, vid)
    except YouTubeError as e:
        ok, _ = _settled(lambda: client.playlist_video_ids(pid), lambda ids: vid in ids)
        if ok:
            return pid, created, True
        raise YouTubeError(f"再生リストへの追加を確かめられません（{e}）。重ねて追加はしていません") from None
    return pid, created, True


def find(series: Series, n: int, *, client: YouTubeClient, request_id: str = "",
         log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    """読み取りだけ。結果が分からなかった送信のあと、チャンネルの最近のアップロードからこの話の動画を題名で探す。"""
    want = metadata_for(series, n, channel)["snippet"]["title"]
    match = None
    for vid in client.playlist_video_ids(client.uploads_playlist_id()):
        v = client.video(vid) or {}
        if (v.get("snippet") or {}).get("title") == want:
            match = {"id": vid, "video_id": vid, "url": f"https://youtube.com/shorts/{vid}",
                     "privacy": (v.get("status") or {}).get("privacyStatus")}
            break
    result = {"episode": n, "mode": "find", "status": "found" if match else "not_found", "match": match}
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def auto_publish(series: Series, n: int, *, expected_sha: str, client: YouTubeClient, store, request_id: str = "",
                 log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    """事前承認（production/standing_approval.json が有効）の話だけ: 非公開でアップロード → 公開に変更 → 再生リスト。
    記録済みなら送らない。公開の確認に失敗しても作り直さない（結果行に途中の状態を残す）。"""
    from . import auto
    ok, why = auto.standing_active(series, n)
    if not ok:
        raise YouTubeError(f"自動公開できません: {why}")
    cc = channel_cfg(series, channel)
    publish.assert_not_uploaded(series, n, cc["ledger_platform"])
    try:
        local = fetch_verified_post(series, n, store)
    except publish.PublishError as e:
        raise YouTubeError(str(e)) from None
    pl = plan(series, n, expected_sha, channel)
    ch = client.my_channel()
    vid = client.upload_private(local, pl["meta"])
    result: dict[str, Any] = {"episode": n, "mode": "auto", "status": "uploaded_private", "video_id": vid,
                              "url": f"https://youtube.com/shorts/{vid}", "video_sha256": pl["video_sha256"],
                              "channel": ch.get("handle") or ch.get("title"), "channel_key": channel,
                              "channel_id": ch.get("id")}
    try:
        v = client.video(vid)
        if not v:
            raise YouTubeError("アップロードした動画を読み取れません")
        client.make_public(v)
        after = (client.video(vid) or {}).get("status") or {}
        if after.get("privacyStatus") != "public":
            raise YouTubeError(f"公開範囲が public になっていません（{after.get('privacyStatus')}）")
        result["status"] = "auto_published"
        cfg = cc.get("playlist") or {}
        if cfg.get("title"):
            pid, _, _ = _add_to_series_playlist(client, cfg, vid)
            result["playlist_id"] = pid
    except Exception as e:  # noqa: BLE001 - 途中の状態を結果行に残して止める（再送しない）
        result["error"] = str(e)[:300]
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def ensure_in_playlist(series: Series, n: int, *, client: YouTubeClient, request_id: str = "",
                       log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    """公開済みとして記録した動画を、連載の再生リスト（publish/config.json の youtube.playlist）へ入れる。
    再生リストが無ければ作る。すでに入っていれば何もしない（何度実行しても同じ結果）。"""
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    cc = channel_cfg(series, channel)
    post = (e.get("posts") or {}).get(cc["ledger_platform"])
    if not post:
        raise YouTubeError(f"第{n}話は YouTube（{channel}）で公開済みとして記録されていません（再生リストに入れません）")
    cfg = cc.get("playlist") or {}
    title = cfg.get("title")
    if not title:
        raise YouTubeError("publish/config.json の youtube.playlist.title がありません")
    pid, created, added = _add_to_series_playlist(client, cfg, post["post_id"])
    vid = post["post_id"]
    result = {"episode": n, "mode": "playlist", "status": "in_playlist", "playlist_id": pid,
              "playlist_url": f"https://www.youtube.com/playlist?list={pid}", "playlist_created": created,
              "video_id": vid, "added": added}
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def hide_legacy(series: Series, n: int, *, client: YouTubeClient, request_id: str = "",
                log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    """旧チャンネルの第n話を非公開にする（削除しない）。新チャンネルで同じ話が公開済み（台帳の記録があり、
    実際に public）であることを確かめてからだけ行う。旧チャンネルの認証で動かす。"""
    if channel != "legacy":
        raise YouTubeError("hide-legacy は旧チャンネル（legacy）の認証でだけ動かす")
    e = publish.load_ledger(series)["episodes"].get(str(n)) or {}
    old = (e.get("posts") or {}).get("youtube")
    active = (publish.publish_config(series).get("youtube") or {}).get("active_channel", "legacy")
    if active == "legacy":
        raise YouTubeError("送信先が旧チャンネルのまま（非公開にしない）")
    new = (e.get("posts") or {}).get(channel_cfg(series, active)["ledger_platform"])
    if not old or not old.get("post_id"):
        raise YouTubeError(f"第{n}話の旧チャンネルの公開記録がありません（何もしない）")
    if not new or not new.get("post_id"):
        raise YouTubeError(f"第{n}話は新チャンネルで公開済みとして記録されていません（旧動画は変更しない）")
    nv = client.video(new["post_id"])
    if not nv or (nv.get("status") or {}).get("privacyStatus") != "public":
        raise YouTubeError(f"新チャンネルの第{n}話 {new['post_id']} が public であることを確認できません（旧動画は変更しない）")
    ch = client.my_channel()
    v = client.video(old["post_id"])
    if not v:
        raise YouTubeError(f"旧チャンネルの動画 {old['post_id']} が見つかりません（何もしない）")
    if (v.get("snippet") or {}).get("channelId") != ch.get("id"):
        raise YouTubeError("旧動画が接続先チャンネルのものではありません（変更しない）")
    before = (v.get("status") or {}).get("privacyStatus")
    if before != "private":
        client.make_private(v)   # 1回だけ送る（読み直しが古くても送り直さない）
    ok, latest = _settled(lambda: client.video(old["post_id"]),
                          lambda x: ((x or {}).get("status") or {}).get("privacyStatus") == "private")
    after = ((latest or {}).get("status") or {}).get("privacyStatus")
    if not ok:
        raise YouTubeError(f"旧動画の公開範囲が private になったことを確かめられません（現在の読み取り: {after}。"
                           "反映待ちの可能性。送り直しはしていません）")
    result = {"episode": n, "mode": "hide-legacy", "status": "hidden", "video_id": old["post_id"],
              "privacy_before": before, "privacy_after": after, "new_video_id": new["post_id"], "channel_key": channel}
    log(f"旧チャンネルの第{n}話を非公開にしました（削除なし）: {old['post_id']}")
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def stats(series: Series, n: int, *, client: YouTubeClient, request_id: str = "",
          log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    """公開済みの第n話の指標を読むだけ（書き込みなし）。取れない項目は unavailable に理由を残す（推測で埋めない）。"""
    import datetime as _d
    post = ((publish.load_ledger(series)["episodes"].get(str(n)) or {}).get("posts") or {}).get(
        channel_cfg(series, channel)["ledger_platform"])
    if not post or not post.get("post_id"):
        raise YouTubeError(f"第{n}話は {channel} で公開済みとして記録されていません")
    vid = post["post_id"]
    at = _d.datetime.fromisoformat(post["at"])
    now = _d.datetime.now(_d.timezone.utc)
    out: dict[str, Any] = {"episode": n, "mode": "stats", "status": "ok", "video_id": vid, "channel_key": channel,
                           "published_at": post["at"], "days_since_publish": round((now - at).total_seconds() / 86400, 2),
                           "metrics": {}, "unavailable": {}}
    try:
        st = client.statistics(vid)
        s2 = st.get("statistics") or {}
        out["metrics"].update({k: int(s2[k]) for k in ("viewCount", "likeCount", "commentCount") if k in s2})
        out["duration"] = (st.get("contentDetails") or {}).get("duration")
    except YouTubeError as e:
        out["unavailable"]["data_api"] = str(e)[:200]
    try:
        r = client.analytics(vid, at.date().isoformat(), now.date().isoformat(), ANALYTICS_METRICS)
        cols = [h["name"] for h in r.get("columnHeaders") or []]
        rows = r.get("rows") or []
        if rows:
            out["metrics"].update(dict(zip(cols, rows[0])))
            out["analytics_state"] = "ok"
        else:
            # 行がない理由は分からない（反映の遅れ・視聴が少ない・集計対象外など）。経過日数だけで原因を決めない
            out["analytics_state"] = "no_rows"
            out["unavailable"]["analytics"] = (f"行なし・原因未確定（公開から {out['days_since_publish']} 日。"
                                               f"目安 {ANALYTICS_LAG_DAYS} 日は判断の参考だけ）。0 とは扱わない")
    except YouTubeError as e:
        out["analytics_state"] = "unavailable"      # 取得できなかった（エラーの内容を残す）
        out["unavailable"]["analytics"] = str(e)[:200]
    views = out["metrics"].get("viewCount", out["metrics"].get("views"))
    # 目安（運用上の値）: 再生が少ないうちは実測値を残したまま判断を保留する（断定しない）
    out["judgement"] = ("hold" if views is None or views < SMALL_SAMPLE_VIEWS or out["analytics_state"] != "ok" else "ok")
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(out, ensure_ascii=False, sort_keys=True)}")
    return out


def run(series: Series, n: int, *, mode: str, expected_sha: str, client: YouTubeClient, store,
        request_id: str = "", log: Callable[[str], None] = print, channel: str = "legacy") -> dict[str, Any]:
    if mode not in MODES:
        raise YouTubeError(f"mode は {', '.join(MODES)} のどれか")
    cc = channel_cfg(series, channel)
    client = verify_channel(client, cc, channel, mode)   # 送信先の取り違えを、書き込みより先に止める
    kw = dict(client=client, request_id=request_id, log=log, channel=channel)
    if mode == "whoami":
        return whoami(client, channel, request_id=request_id, log=log)
    if mode == "hide-legacy":
        return hide_legacy(series, n, **kw)
    if mode == "stats":
        return stats(series, n, **kw)
    if mode == "publish":
        return publish_uploaded(series, n, expected_sha=expected_sha, **kw)
    if mode == "inspect":
        return inspect(series, n, **kw)
    if mode == "schedule":
        return schedule_publish(series, n, expected_sha=expected_sha, **kw)
    if mode == "status":
        return video_status(series, n, **kw)
    if mode == "playlist":
        return ensure_in_playlist(series, n, **kw)
    if mode == "find":
        return find(series, n, **kw)
    if mode == "auto":
        return auto_publish(series, n, expected_sha=expected_sha, store=store, **kw)
    if mode == "upload":
        publish.assert_not_uploaded(series, n, cc["ledger_platform"])   # 記録済みなら二度と送らない
    try:
        local = fetch_verified_post(series, n, store)
    except publish.PublishError as e:
        raise YouTubeError(str(e)) from None
    pl = plan(series, n, expected_sha, channel)
    ch = client.my_channel()
    log(f"確認: 第{n}話 投稿版 {pl['video_sha256'][:12]} / チャンネル {ch.get('title')}（{ch.get('handle')}） / "
        f"タイトル {len(pl['meta']['snippet']['title'])} 文字 / 公開範囲 private")
    result: dict[str, Any] = {"episode": n, "mode": mode, "video_sha256": pl["video_sha256"],
                              "channel": ch.get("handle") or ch.get("title"), "channel_key": channel,
                              "channel_id": ch.get("id")}
    if mode == "check":
        result["status"] = "checked"
    else:
        vid = client.upload_private(local, pl["meta"])
        result.update(status="uploaded_private", video_id=vid, url=f"https://youtube.com/shorts/{vid}")
        log(f"非公開でアップロードしました: {result['url']}（公開は YouTube の画面で利用者が行う）")
    log(f"{RESULT_PREFIX} {request_id or '-'} {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return result


def parse_result(log_text: str, request_id: str) -> dict[str, Any]:
    for line in log_text.splitlines():
        i = line.find(RESULT_PREFIX + " ")
        if i == -1:
            continue
        _, rid, payload = line[i:].split(" ", 2)
        if rid == request_id:
            return json.loads(payload)
    raise YouTubeError(f"依頼 {request_id} の結果がログにありません")


def record_from_log(series: Series, n: int, log_path: Path, request_id: str, channel: str = "legacy") -> dict[str, Any]:
    """Actions の結果行から、非公開アップロードを承認台帳に記録する（公開済みにはしない）。
    結果行の channel_key が指定と違えば記録しない（新旧チャンネルの記録を混ぜない）。"""
    res = parse_result(Path(log_path).read_text(encoding="utf-8", errors="replace"), request_id)
    if res.get("channel_key", "legacy") != channel:
        raise YouTubeError(f"結果は {res.get('channel_key', 'legacy')} のものです（指定 {channel}）。記録しません")
    pf = channel_cfg(series, channel)["ledger_platform"]
    if res.get("episode") == n and res.get("mode") == "auto" and res.get("status") in ("auto_published", "uploaded_private"):
        publish.record_upload(series, n, pf, video_id=res["video_id"], url=res["url"], privacy="private",
                              post_sha256=res["video_sha256"], request_id=request_id)
        if res["status"] != "auto_published":
            raise YouTubeError(f"非公開のアップロードまでを記録（公開は未完了: {res.get('error')}）")
        return publish.record_post(series, n, pf, url=res["url"], post_id=res["video_id"],
                                   verified_sha=res["video_sha256"], verification=f"actions_result:{request_id}")
    if res.get("episode") == n and res.get("status") == "published":
        up = publish.assert_can_publish_upload(series, n, pf)
        if res.get("video_id") != up["video_id"] or res.get("video_sha256") != up["post_sha256"]:
            raise YouTubeError("公開した動画が、承認台帳のアップロード記録と一致しません")
        return publish.record_post(series, n, pf, url=res["url"], post_id=res["video_id"],
                                   verified_sha=res["video_sha256"], verification=f"actions_result:{request_id}")
    if res.get("episode") != n or res.get("status") != "uploaded_private":
        raise YouTubeError(f"記録できるアップロード結果ではありません: {res.get('status')}")
    return publish.record_upload(series, n, pf, video_id=res["video_id"], url=res["url"], privacy="private",
                                 post_sha256=res["video_sha256"], request_id=request_id)


def from_env(opener=None, token_env: str = "YOUTUBE_REFRESH_TOKEN") -> YouTubeClient:
    """token_env はチャンネルごとのリフレッシュトークンの環境変数名（旧チャンネルの値を代わりに使わない）。"""
    tok = os.environ.get(token_env, "")
    if not tok:
        raise YouTubeError(f"{token_env} が設定されていません（ほかのチャンネルのトークンで代用しません）")
    return YouTubeClient(os.environ.get("YOUTUBE_CLIENT_ID", ""), os.environ.get("YOUTUBE_CLIENT_SECRET", ""),
                         tok, opener=opener)
