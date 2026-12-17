"""UNSCRIPTED AI 第3回「Sugar that un-melts」の編集（追加の有料生成なし。素材は episodes/ep003/src の Runway 生成物だけ）。

第1回の道具（make_ep001_v2.py）の文字・音量・書き出しの関数をそのまま使う。
構成（改善の試み: 生成した動画を6秒以内に見せる・全体25秒以内）:
      1 お題（始まりの静止画）/ 2 動画1回目（そのまま・通常速度）/ 3 動画2回目（作り直し、そのまま）/
      4 人間が決めたこと（予算だけ）と AI の選択 / 5 静止画2枚の採否 / 6 実費と作り直しの上限
画面の文字は episodes/ep002/log.json・records.json の記録に対応するものだけ（架空の失敗・内部の思考は書かない）。
使い方: python3 works/unscripted-ai/episodes/ep003/make_ep003.py <episodes/ep003> <出力 mp4>
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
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
    v1, v2 = E / "src" / "unmelt.mp4", E / "src" / "unmelt2.mp4"
    dur = lambda v: float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)],
                                         capture_output=True, text=True).stdout)
    d1, d2 = dur(v1), dur(v2)
    segs = []
    # 1 お題: 始まりの静止画（start2）＋ 依頼の文
    segs.append(("ask", lambda: h.still(E / "src/start2.png", 2.4, zoom=0.03), ambience(2.4, 7),
                 lambda i, n: [h.big("I asked an AI to make\nsugar UN-melt.", 330, 88)], True))
    # 2 動画1回目（生成したまま・通常速度）。文字は後半だけ
    segs.append(("try1", lambda: h.clip(v1, 0.0, d1), ambience(d1, 8),
                 lambda i, n: [h.big("Try 1", 200, 84)] + ([h.label("fail", "A gloved hand\ndrops a cube in.", 1560, 74)] if i >= n * 0.4 else []), True))
    # 3 動画2回目（作り直し・最後）
    segs.append(("try2", lambda: h.clip(v2, 0.0, d2), ambience(d2, 9),
                 lambda i, n: [h.big("Try 2: \"nothing enters\nthe frame\"", 230, 76)] + ([h.label("fail", "Tongs drop\na cube in.", 1560, 74)] if i >= n * 0.4 else []), True))
    # 4 人間が決めたこと・AI の選択
    segs.append(("set", lambda: h.still(E / "src/start2.png", 4.0, zoom=0.03), ambience(4.0, 10),
                 lambda i, n: [h.banner, h.label("human", "Budget only: $1.50", 640, 76)]
                 + ([h.label("ai", "Topic + method:\n1 image -> 5s video,\nending told in words only", 980, 66)] if i >= n * 0.3 else []), True))
    # 5 静止画2枚の採否
    for name, kind, msg in [("start.png", "fail", "Image 1: sugar sat on\ntop like foam"),
                            ("start2.png", "ok", "Image 2: grains inside.\nBrownish, not white.")]:
        segs.append((name, lambda name=name: h.still(E / "src" / name, 2.2), h.tick(2.2),
                     lambda i, n, kind=kind, msg=msg: [h.banner, h.label(kind, msg, 1120, 70)], True))
    # 6 実費と上限
    last = h.clip(v2, d2 - 0.2, 0.2)[-1]
    last = Image.fromarray(last).filter(ImageFilter.GaussianBlur(18))
    last = (np.asarray(last).astype(np.float32) * 0.35).astype(np.uint8)
    card = [last] * int(4.0 * FPS)
    segs.append(("end", lambda: card, np.zeros(int(4.0 * SR)),
                 lambda i, n: [h.big(f"Actual cost: ${credits / 100:.2f}", 700, 100, (255, 225, 120))]
                 + ([h.big(f"{credits} Runway credits\n2 images + 2 videos\nRetry limit reached", 1120, 66)] if i >= n * 0.3 else []), True))

    aud, timeline, t = [], [], 0.0
    cache = {}
    for name, src, a, draw, fade in segs:
        n = len(src())
        cache[name] = n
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
