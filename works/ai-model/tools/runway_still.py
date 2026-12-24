"""AIモデル: Runway gen4_image（静止画）を1回だけ送る（自動再試行なし）。残高の前後差で実費を記録。
キーは環境の通信経路で付与される（ここには書かない）。画像は公開リポジトリに入れない（media/ は .gitignore）。
使い方: runway_still.py <name> <spec.json>   spec: {"promptText", "ratio", "reference": 相対パス, "crop": [l,t,r,b] または null}"""
import base64, datetime, hashlib, io, json, pathlib, sys, time, urllib.error, urllib.request
from PIL import Image
API = "https://api.dev.runwayml.com/v1"; H = {"X-Runway-Version": "2024-11-06", "Content-Type": "application/json"}
WORK = pathlib.Path(__file__).resolve().parents[1]; REC = WORK / "records.json"
EST_CREDITS, CAP_JPY, RATE, MARGIN = 8, 15, 160, 1.15   # gen4_image 1080p 8クレジット、利用者の上限15円

def req(method, path, body=None):
    r = urllib.request.Request(API + path, method=method, headers=H, data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(r, timeout=120) as f: return json.load(f)

def balance(): return req("GET", "/organization")["creditBalance"]

def main():
    name, spec = sys.argv[1], json.loads(pathlib.Path(sys.argv[2]).read_text())
    recs = json.loads(REC.read_text()) if REC.exists() else []
    if any(r["status"] not in ("succeeded", "failed_no_charge") for r in recs): sys.exit("結果が不明な記録あり。停止")
    if any(r["name"] == name for r in recs): sys.exit(f"{name} は送信済み。再送しない")
    if len(spec["promptText"]) > 1000: sys.exit("依頼文が1000文字を超える。送らない")
    jpy = EST_CREDITS / 100 * RATE * MARGIN
    if jpy > CAP_JPY: sys.exit(f"見積もり {jpy:.2f}円が上限 {CAP_JPY}円を超える")
    # 基準画像: spec["references"]=[{path, crop, tag}]（3枚まで）。なければ従来の reference/crop を tag "model" で1枚
    refs = spec.get("references") or [{"path": spec["reference"], "crop": spec.get("crop"), "tag": "model"}]
    if not 1 <= len(refs) <= 3: sys.exit("基準画像は1〜3枚")
    images, sent = [], []
    for r in refs:
        im = Image.open(WORK / r["path"]).convert("RGB")
        if r.get("crop"): im = im.crop(tuple(r["crop"]))
        b = io.BytesIO(); im.save(b, "JPEG", quality=95)
        images.append({"uri": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode(), "tag": r["tag"]})
        sent.append(f'{r["tag"]}={im.size[0]}x{im.size[1]} JPEG')
    body = {"model": "gen4_image", "ratio": spec["ratio"], "promptText": spec["promptText"], "referenceImages": images}
    b0 = balance()
    if b0 < EST_CREDITS: sys.exit("残高不足")
    rec = {"name": name, "model": "gen4_image", "ratio": spec["ratio"], "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "reference": spec.get("reference") or [r["path"] for r in refs], "reference_crop": spec.get("crop") or [r.get("crop") for r in refs], "reference_sent": ", ".join(sent),
           "estimate_credits": EST_CREDITS, "balance_before": b0, "status": "sent", "prompt": spec["promptText"]}
    if spec.get("_group"): rec["group"] = spec["_group"]
    recs.append(rec); REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    def done():
        time.sleep(3); rec["balance_after"] = balance(); rec["credits"] = b0 - rec["balance_after"]
    try:
        t = req("POST", "/text_to_image", body)
    except Exception as e:
        rec["error"] = (e.read().decode() if isinstance(e, urllib.error.HTTPError) else repr(e))[:500]; done()
        rec["status"] = "failed_no_charge" if rec["credits"] == 0 else "unknown"
        REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1)); sys.exit(rec["status"] + " " + rec["error"])
    rec["task"] = t["id"]; REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    s = {"status": "UNKNOWN"}
    for _ in range(120):
        time.sleep(5)
        try: s = req("GET", f"/tasks/{t['id']}")
        except Exception: continue
        if s["status"] in ("SUCCEEDED", "FAILED", "CANCELLED"): break
    rec["task_status"] = s["status"]; done()
    if s["status"] == "SUCCEEDED":
        out = WORK / "media" / "stills" / f"{name}.png"; out.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(s["output"][0], out); rec["file"] = str(out.relative_to(WORK)); rec["status"] = "succeeded"
        rec["sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
    else:
        rec["failure"] = s.get("failure"); rec["failure_code"] = s.get("failureCode")
        rec["status"] = "failed_no_charge" if (s["status"] in ("FAILED", "CANCELLED") and rec["credits"] == 0) else "unknown"
    REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1)); print(json.dumps({k: v for k, v in rec.items() if k != "prompt"}, ensure_ascii=False))

main()
