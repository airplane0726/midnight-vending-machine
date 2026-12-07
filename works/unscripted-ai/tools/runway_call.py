"""UNSCRIPTED AI: Runway への1回分の依頼（静止画 or 動画）。自動再試行なし。実費は残高の前後差で記録する。
キーは環境の通信経路で付与される（ここには書かない）。PR #29 の prototypes/strange-factory/runway_call.py を回ごとに使えるようにしたもの。
使い方: python3 works/unscripted-ai/tools/runway_call.py <回の dir> <image|video> <名前> <spec.json> [上限クレジット]
  記録は <回の dir>/records.json。前回の結果が不明なら送らない。累計が上限を超える見込みなら送らない。"""
import base64
import datetime
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

API = "https://api.dev.runwayml.com/v1"
H = {"X-Runway-Version": "2024-11-06", "Content-Type": "application/json"}


def req(method, path, body=None):
    r = urllib.request.Request(API + path, method=method, headers=H, data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(r, timeout=120) as f:
        return json.load(f)


def balance():
    return req("GET", "/organization")["creditBalance"]


def main():
    d, kind, name, spec_path = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4])
    cap = int(sys.argv[5]) if len(sys.argv) > 5 else 122
    rec_path = d / "records.json"
    spec = json.loads(spec_path.read_text())
    recs = json.loads(rec_path.read_text()) if rec_path.exists() else []
    if any(r.get("status") not in ("succeeded", "failed_no_charge", "failed_charged") for r in recs):
        sys.exit("前回の結果が不明な記録あり。停止（再試行しない）")
    est = spec.pop("_est")
    if sum(r.get("credits", 0) for r in recs) + est > cap:
        sys.exit(f"上限 {cap} クレジットを超える見込み。送らない")
    for k in ("promptImage", "referenceImages"):
        for it in spec.get(k, []):
            p = d / it["uri"]
            mime = "image/png" if p.suffix == ".png" else "image/jpeg"
            it["uri"] = f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()
    b0 = balance()
    rec = {"kind": kind, "name": name, "model": spec["model"], "spec": spec_path.name,
           "at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "balance_before": b0, "estimate": est, "status": "sent"}
    recs.append(rec)
    rec_path.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    try:
        t = req("POST", "/text_to_image" if kind == "image" else "/image_to_video", spec)
    except urllib.error.HTTPError as e:
        rec["error"] = e.read().decode()[:500]
        time.sleep(3)
        rec["balance_after"] = balance()
        rec["credits"] = b0 - rec["balance_after"]
        rec["status"] = "failed_no_charge" if rec["credits"] == 0 else "failed_charged"
        rec_path.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
        sys.exit(rec["status"] + " " + rec["error"])
    rec["task"] = t["id"]
    rec_path.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    s = {}
    for _ in range(180):
        time.sleep(5)
        s = req("GET", f"/tasks/{t['id']}")
        if s["status"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
    rec["task_status"] = s.get("status")
    time.sleep(3)
    rec["balance_after"] = balance()
    rec["credits"] = b0 - rec["balance_after"]
    if s.get("status") == "SUCCEEDED":
        ext = ".png" if kind == "image" else ".mp4"
        out = d / "src" / (name + ext)
        out.parent.mkdir(exist_ok=True)
        urllib.request.urlretrieve(s["output"][0], out)
        rec["file"] = str(out.relative_to(d))
        rec["status"] = "succeeded"
    else:
        rec["failure"] = s.get("failure")
        rec["status"] = "failed_no_charge" if rec["credits"] == 0 else ("failed_charged" if s.get("status") else "unknown")
    rec_path.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    print(json.dumps(rec, ensure_ascii=False))


main()
