"""Read-only Buffer preflight. No publish/upload capability.

Set BUFFER_API_KEY in a secure environment (never CLI/chat). Pin --account,
--organization and each --channel HANDLE=ID from the owner's Buffer dashboard.
Use --caption-file with an approved caption to look for a possible duplicate.
A clean result is NOT authorization or proof that a native/manual post is absent.
Docs: https://developers.buffer.com/guides/posts-and-scheduling.html
"""
import argparse
import json
import os
from pathlib import Path
import urllib.request
import unicodedata

HANDLES = {"poco.midnight", "moyrr_ailab", "chiha_rur"}
ACCOUNT = "query Account { account { id organizations { id } } }"
CHANNELS = """query Channels($org: OrganizationId!) {
 channels(input:{organizationId:$org}) {
   id name service type isDisconnected metadata {
    ... on InstagramMetadata { defaultToReminders }
   }
 }
}"""
POSTS = """query Posts($org: OrganizationId!, $channel: ChannelId!, $after: String) {
 posts(first:50,after:$after,input:{organizationId:$org,filter:{
  channelIds:[$channel],status:[scheduled,sent]}}) {
   edges { node { id channelId status dueAt text notificationStatus } }
   pageInfo { hasNextPage endCursor }
 }
}"""


class Stop(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(token, query, variables):
    if query not in (ACCOUNT, CHANNELS, POSTS):
        raise Stop("Unexpected query")
    req = urllib.request.Request(
        "https://api.buffer.com", method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        data=json.dumps({"query": query, "variables": variables}).encode(),
    )
    try:
        opener = urllib.request.build_opener(NoRedirect())
        with opener.open(req, timeout=20) as resp:
            body = json.loads(resp.read(8 * 1024 * 1024))
    except (ValueError, OSError):
        raise Stop("Buffer response unavailable; no result") from None
    if not isinstance(body, dict) or body.get("errors") or not isinstance(body.get("data"), dict):
        raise Stop("Buffer rejected the read or returned incomplete data")
    return body["data"]


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def preflight(read, account_id, org, pins, caption=None):
    account = read(ACCOUNT, {})["account"]
    if account["id"] != account_id or sum(o["id"] == org for o in account["organizations"]) != 1:
        raise Stop("Buffer account or organization does not match pin")
    rows = read(CHANNELS, {"org": org})["channels"]
    result = {}
    for handle, cid in pins.items():
        matches = [i for i in rows if i["service"] == "instagram" and
                   i["name"].casefold().lstrip("@") == handle]
        if len(matches) != 1 or matches[0]["id"] != cid or matches[0]["isDisconnected"] is not False:
            raise Stop("Target channel mismatch, ambiguous, or disconnected: @" + handle)
        channel = matches[0]
        after, cursors, seen, posts = None, set(), set(), []
        for _ in range(30):
            page = read(POSTS, {"org": org, "channel": cid, "after": after})["posts"]
            for edge in page["edges"]:
                p = edge["node"]
                if p["channelId"] != cid or not p["id"] or p["id"] in seen or p["status"] not in {"scheduled", "sent"}:
                    raise Stop("Unexpected channel, status, or inconsistent pagination")
                seen.add(p["id"])
                match = caption is not None and normalize(p["text"] or "") == caption
                posts.append({k: p[k] for k in ("id", "status", "dueAt", "notificationStatus")})
                if match:
                    posts[-1]["possible_duplicate"] = True
            info = page["pageInfo"]
            if info["hasNextPage"] is False:
                break
            after = info["endCursor"]
            if info["hasNextPage"] is not True or not after or after in cursors:
                raise Stop("Incomplete or looping Buffer pagination")
            cursors.add(after)
        else:
            raise Stop("Buffer page cap reached; no result")
        result[handle] = {
            "channel_id": cid,
            "notification_only": channel["type"] == "profile",
            "defaults_to_reminders": (channel["metadata"] or {}).get("defaultToReminders"),
            "posts": posts,
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--organization", required=True)
    parser.add_argument("--channel", required=True, action="append", metavar="HANDLE=ID")
    parser.add_argument("--caption-file", type=Path)
    args = parser.parse_args()
    try:
        pins = {}
        for item in args.channel:
            handle, sep, cid = item.partition("=")
            handle = handle.lower().lstrip("@")
            if not sep or handle not in HANDLES or handle in pins or not cid or cid in pins.values():
                raise Stop("Supply unique allowlisted HANDLE=ID pins")
            pins[handle] = cid
        token = os.getenv("BUFFER_API_KEY")
        if not token:
            raise Stop("BUFFER_API_KEY is not present; no request made")
        caption = normalize(args.caption_file.read_text(encoding="utf-8")) if args.caption_file else None
        if caption == "":
            raise Stop("Caption file is empty")
        data = preflight(lambda q, v: request(token, q, v), args.account, args.organization, pins, caption)
        print(json.dumps({"buffer_only": True, "channels": data}, ensure_ascii=False, indent=2))
        return 3 if any(p.get("possible_duplicate") for x in data.values() for p in x["posts"]) else 0
    except Stop as exc:
        parser.exit(2, f"Preflight stopped: {exc}\n")
    except (TypeError, KeyError, AttributeError, OSError, ValueError):
        parser.exit(2, "Preflight stopped: unexpected, inaccessible, or incomplete data\n")


if __name__ == "__main__":
    raise SystemExit(main())
