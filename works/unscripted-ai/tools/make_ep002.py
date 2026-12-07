"""UNSCRIPTED AI 第2回「Ice that climbs」の編集（追加の有料生成なし。素材は episodes/ep002/src の Runway 生成物だけ）。

第1回の道具（make_ep001_v2.py）の文字・音量・書き出しの関数をそのまま使う。
構成: 1 見せ場（氷の階段）＋お題を AI が選んだこと / 2 お題と人間が決めたこと（予算だけ）/
      3 有料の静止画3枚（不採用1・採用2）/ 4 動画化の選択と結果 / 5 完成映像（文字なし・通常速度）/ 6 実費
画面の文字は episodes/ep002/log.json・records.json の記録に対応するものだけ（架空の失敗・内部の思考は書かない）。
使い方: python3 works/unscripted-ai/tools/make_ep002.py <episodes/ep002> <出力 mp4>
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import make_ep001_v2 as h  # noqa: E402

W, H, FPS, SR = h.W, h.H, h.FPS, h.SR
h.BANNER = "Logged live during production\n(log.json & generation records)"


def ambience(dur, seed=2):
    """冷たい風のような柔らかい雑音（無料の合成）。"""
    n = int(round(dur * SR)); rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, n)
    k = 2400; x = np.convolve(x, np.ones(k) / k, mode="same")          # 低域だけ残す
    x = x / max(1e-9, np.abs(x).max()) * 0.25
    t = np.arange(n) / SR
    return x * (0.7 + 0.3 * np.sin(2 * np.pi * 0.13 * t))


def chimes(dur, times, seed=3):
    """凍る瞬間の小さな結晶音（高い正弦波の減衰。無料の合成）。"""
    n = int(round(dur * SR)); out = np.zeros(n); rng = np.random.default_rng(seed)
    for t0 in times:
        i0 = int(t0 * SR); L = min(n - i0, int(0.9 * SR))
        if L <= 0:
            continue
        tt = np.arange(L) / SR; f = rng.uniform(2200, 3600)
        out[i0:i0 + L] += 0.18 * np.sin(2 * np.pi * f * tt) * np.exp(-tt * 6)
    return out


def main(ep: str, out: str):
    E = pathlib.Path(ep)
    recs = json.loads((E / "records.json").read_text())
    credits = sum(r.get("credits", 0) for r in recs)
    video = E / "src" / "climb.mp4"
    vdur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                capture_output=True, text=True).stdout)
    segs = []
    # 1 見せ場: 完成した氷の階段（動画の最後）＋ 今回は AI がお題を選んだ
    f = lambda: h.clip(video, max(0.0, vdur - 2.6), 2.6)
    segs.append(("hook", f, ambience(2.6) + chimes(2.6, [0.3, 1.1]),
                 lambda i, n: [h.big("The AI picked\nthe topic this time.", 330, 92)], True))
    # 2 お題 → 人間が決めたこと（予算だけ）
    f = lambda: h.still(E / "src/start2.png", 6.0, zoom=0.05)
    segs.append(("challenge", f, ambience(6.0, 4),
                 lambda i, n: [h.banner, h.label("ai", "Topic: a water drop that\nclimbs ice and freezes\ninto stairs", 700, 70)]
                 if i < n / 2 else [h.banner, h.label("human", "Budget only: $1.50", 760, 84)], True))
    # 3 有料の静止画3枚（start は不採用、end は大きさが指示と違うが採用、start2 は end に合わせて作り直し）
    for name, kind, msg in [("start.png", "fail", "Drop hangs in the air,\nnot on the wall"),
                            ("end.png", "ok", "Asked for tiny stairs.\nGot big ones. Kept it."),
                            ("start2.png", "ok", "Remade the start\nto match the wall")]:
        f = lambda name=name: h.still(E / "src" / name, 2.6)
        segs.append((name, f, h.tick(2.6), lambda i, n, kind=kind, msg=msg: [h.banner, h.label(kind, msg, 1120, 74)], True))
    # 4 動画化の選択（最初と最後の2枚を指定して5秒）
    f = lambda: h.clip(video, 0.0, min(2.4, vdur))
    segs.append(("method", f, ambience(2.4, 5),
                 lambda i, n: [h.banner, h.label("ai", "First + last frame\n-> one 5s video", 300, 80)], True))
    # 5 完成映像: 生成した5秒をそのまま（文字なし・通常速度）
    fin = h.clip(video, 0.0, vdur); nfin = len(fin); lastf = fin[-1]; del fin
    f = lambda: h.clip(video, 0.0, vdur)
    segs.append(("final", f, ambience(nfin / FPS, 6) + chimes(nfin / FPS, np.linspace(0.6, nfin / FPS - 0.6, 7)),
                 lambda i, n: [], False))
    # 6 実費
    last = Image.fromarray(lastf).filter(ImageFilter.GaussianBlur(18))
    last = (np.asarray(last).astype(np.float32) * 0.35).astype(np.uint8)
    card = [last] * int(4.2 * FPS)
    cost = f"Actual cost: ${credits / 100:.2f}"
    segs.append(("end", lambda: card, np.zeros(int(4.2 * SR)),
                 lambda i, n: [h.big(cost, 760, 100, (255, 225, 120))]
                 + ([h.big(f"{credits} Runway credits\n3 images + 1 video", 1120, 70)] if i >= n * 0.35 else []), True))

    aud, timeline, t = [], [], 0.0
    for name, src, a, draw, fade in segs:
        n = len(src()) if name != "final" else nfin
        k = int(round(n / FPS * SR)); a = np.pad(a, (0, max(0, k - len(a))))[:k].astype(np.float64)
        if fade:
            m = min(1200, k // 4); a[:m] *= np.linspace(0, 1, m); a[-m:] *= np.linspace(1, 0, m)
        aud.append(a); timeline.append({"segment": name, "start": round(t, 3), "dur": round(n / FPS, 3), "frames": n}); t += n / FPS
    a = np.concatenate(aud)
    with tempfile.TemporaryDirectory() as td:
        wav = pathlib.Path(td) / "a.wav"

        def write(x):
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
                w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        a = a / max(1e-6, np.abs(a).max()) * 0.5; write(a)
        i0, _ = h.lufs(wav); g = 10 ** ((h.TARGET_LUFS - i0) / 20); a2 = a * g
        pk = np.abs(a2).max(); lim = 10 ** (-2.0 / 20)
        if pk > lim:
            a2 = np.where(np.abs(a2) > lim * 0.8, np.sign(a2) * (lim * 0.8 + (lim * 0.2) * np.tanh((np.abs(a2) - lim * 0.8) / (lim * 0.2))), a2)
        write(a2)
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                              "-i", "-", "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
                              "-g", "48", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-shortest", "-movflags", "+faststart", out],
                             stdin=subprocess.PIPE)
        for name, src, a_, draw, fade in segs:
            fr = src(); n = len(fr)
            for i, x in enumerate(fr):
                p.stdin.write(h.compose(x, draw(i, n)).tobytes())
            del fr
        p.stdin.close(); p.wait()
    print(json.dumps({"timeline": timeline, "total_sec": round(t, 3), "credits": credits,
                      "texts": sorted({c["text"] for c in h.CHECK})}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
