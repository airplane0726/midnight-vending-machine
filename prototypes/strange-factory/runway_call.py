"""Runway への1回分の依頼（静止画 or 動画）。自動再試行なし。残高の前後差で実費を記録。
キーは環境の通信経路で付与される（ここには書かない）。"""
import json, sys, time, base64, urllib.request, urllib.error, pathlib, datetime
API = "https://api.dev.runwayml.com/v1"; H = {"X-Runway-Version": "2024-11-06", "Content-Type": "application/json"}
HERE = pathlib.Path(__file__).parent; REC = HERE / "photoreal" / "records.json"
LIMIT = {"image": 4, "video": 2}; CAP_CREDITS = 150  # $1.50

def req(method, path, body=None):
    r = urllib.request.Request(API + path, method=method, headers=H, data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(r, timeout=120) as f: return json.load(f)

def balance(): return req("GET", "/organization")["creditBalance"]

def load(): return json.loads(REC.read_text()) if REC.exists() else []

def main():
    kind, name, spec = sys.argv[1], sys.argv[2], json.loads(pathlib.Path(sys.argv[3]).read_text())
    recs = load()
    if any(r.get("status") not in ("succeeded",) and r.get("status") != "failed_no_charge" for r in recs):
        sys.exit("前回の結果が不明な記録あり。停止")
    if sum(r["kind"] == kind for r in recs) >= LIMIT[kind]: sys.exit(f"{kind} の上限回数に達した")
    if sum(r.get("credits", 0) for r in recs) + spec.pop("_est") > CAP_CREDITS: sys.exit("上限 $1.50 を超える")
    for k in ("promptImage", "referenceImages"):
        if k in spec:
            for it in spec[k]:
                p = HERE / it["uri"]; it["uri"] = "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()
    b0 = balance()
    rec = {"kind": kind, "name": name, "model": spec["model"], "at": datetime.datetime.utcnow().isoformat() + "Z",
           "balance_before": b0, "status": "sent"}
    recs.append(rec); REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    try:
        t = req("POST", "/text_to_image" if kind == "image" else "/image_to_video", spec)
    except urllib.error.HTTPError as e:
        rec["error"] = e.read().decode()[:500]; rec["balance_after"] = balance()
        rec["credits"] = b0 - rec["balance_after"]
        rec["status"] = "failed_no_charge" if rec["credits"] == 0 else "failed_charged"
        REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1)); sys.exit(rec["status"] + " " + rec["error"])
    rec["task"] = t["id"]; REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    for _ in range(180):
        time.sleep(5); s = req("GET", f"/tasks/{t['id']}")
        if s["status"] in ("SUCCEEDED", "FAILED", "CANCELLED"): break
    rec["task_status"] = s["status"]
    time.sleep(3); rec["balance_after"] = balance(); rec["credits"] = b0 - rec["balance_after"]
    if s["status"] == "SUCCEEDED":
        url = s["output"][0]; ext = ".png" if kind == "image" else ".mp4"
        out = HERE / "photoreal" / (name + ext); urllib.request.urlretrieve(url, out)
        rec["file"] = str(out.relative_to(HERE)); rec["status"] = "succeeded"
    else:
        rec["failure"] = s.get("failure"); rec["status"] = "failed_no_charge" if rec["credits"] == 0 else "unknown"
    REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1)); print(json.dumps(rec, ensure_ascii=False))

main()
