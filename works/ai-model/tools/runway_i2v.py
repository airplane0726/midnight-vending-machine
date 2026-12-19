"""AIモデル: Runway への画像→動画の依頼を1回だけ送る（自動再試行なし）。残高の前後差で実費を記録。
キーは環境の通信経路で付与される（ここには書かない）。画像・動画は公開リポジトリに入れない（media/ は .gitignore）。"""
import base64, datetime, io, json, pathlib, sys, time, urllib.error, urllib.request
from PIL import Image
API = "https://api.dev.runwayml.com/v1"; H = {"X-Runway-Version": "2024-11-06", "Content-Type": "application/json"}
WORK = pathlib.Path(__file__).resolve().parents[1]; REC = WORK / "records.json"
MAX_GENERATIONS = 1          # 利用者の条件: 生成1回
CAP_JPY, RATE, MARGIN = 100, 160, 1.15   # 上限100円、1ドル160円、見積もり1.15倍

def req(method, path, body=None):
    r = urllib.request.Request(API + path, method=method, headers=H, data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(r, timeout=120) as f: return json.load(f)

def balance(): return req("GET", "/organization")["creditBalance"]

def start_image(path):
    im = Image.open(path).convert("RGB"); w, h = im.size
    tw = min(w, round(h * 9 / 16)); th = round(tw * 16 / 9)   # 9:16 に中央で切り詰める（拡大しない）
    im = im.crop(((w - tw) // 2, (h - th) // 2, (w - tw) // 2 + tw, (h - th) // 2 + th))
    b = io.BytesIO(); im.save(b, "JPEG", quality=95); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode(), im.size

def main():
    name, spec = sys.argv[1], json.loads(pathlib.Path(sys.argv[2]).read_text())
    recs = json.loads(REC.read_text()) if REC.exists() else []
    if any(r["status"] not in ("succeeded", "failed_no_charge") for r in recs): sys.exit("結果が不明な記録あり。停止")
    # spec の _group があれば、その回の動画だけを数える（_max 回まで・_cap_jpy 円まで。承認ごとに spec に書く）
    group = spec.pop("_group", None); max_gen = spec.pop("_max", MAX_GENERATIONS); cap = spec.pop("_cap_jpy", CAP_JPY)
    if any(r["name"] == name for r in recs): sys.exit(f"{name} は送信済み。再送しない")
    mine = [r for r in recs if r.get("group") == group and r.get("model") != "gen4_image"] if group else recs
    if sum(r["status"] == "succeeded" or r.get("credits", 0) > 0 for r in mine) >= max_gen: sys.exit(f"生成回数の上限（{max_gen}回）に達した")
    est = spec.pop("_est"); jpy = est / 100 * RATE * MARGIN
    if jpy > cap: sys.exit(f"見積もり {jpy:.0f}円が上限 {cap}円を超える")
    src = WORK / spec["promptImage"][0]["uri"]; spec["promptImage"][0]["uri"], size = start_image(src)
    b0 = balance()
    if b0 < est: sys.exit("残高不足")
    rec = {"name": name, "model": spec["model"], "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "start_image": str(src.relative_to(WORK)), "start_image_sent": f"{size[0]}x{size[1]} JPEG", "estimate_credits": est,
           "balance_before": b0, "status": "sent", "prompt": spec["promptText"], **({"group": group} if group else {})}
    recs.append(rec); REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    try:
        t = req("POST", "/image_to_video", spec)
    except urllib.error.HTTPError as e:
        rec["error"] = e.read().decode()[:500]; rec["balance_after"] = balance(); rec["credits"] = b0 - rec["balance_after"]
        rec["status"] = "failed_no_charge" if rec["credits"] == 0 else "unknown"
        REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1)); sys.exit(rec["status"] + " " + rec["error"])
    rec["task"] = t["id"]; REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    for _ in range(240):
        time.sleep(5); s = req("GET", f"/tasks/{t['id']}")
        if s["status"] in ("SUCCEEDED", "FAILED", "CANCELLED"): break
    rec["task_status"] = s["status"]; time.sleep(3)
    rec["balance_after"] = balance(); rec["credits"] = b0 - rec["balance_after"]
    if s["status"] == "SUCCEEDED":
        out = WORK / "media" / (group or "ep001") / f"{name}.mp4"; out.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(s["output"][0], out); rec["file"] = str(out.relative_to(WORK)); rec["status"] = "succeeded"
        import hashlib; rec["sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
    else:
        rec["failure"] = s.get("failure"); rec["status"] = "failed_no_charge" if rec["credits"] == 0 else "unknown"
    REC.write_text(json.dumps(recs, ensure_ascii=False, indent=1)); print(json.dumps({k: v for k, v in rec.items() if k != "prompt"}, ensure_ascii=False))

main()
