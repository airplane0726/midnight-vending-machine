"""UNSCRIPTED AI 第5回「A candle that un-blows itself」の編集（追加の有料生成なし。素材は episodes/ep005/src の Runway 生成物と、それを無料で合成した last.png）。

構成（改善の試み: 全体を20秒未満にする）:
      1 動画（そのまま・通常速度）/ 2 人間が決めたこと（予算だけ）と AI の選択 / 3 頼んだとおりにならなかった静止画2枚 /
      4 無料の編集で作った最後のコマ / 5 火がつくところを半分の速さで / 6 実費
画面の文字は log.json・records.json の記録に対応するものだけ（架空の失敗・内部の思考は書かない）。
使い方: python3 works/unscripted-ai/episodes/ep005/make_ep005.py <episodes/ep005> <出力 mp4>
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))
import make_ep001_v2 as h  # noqa: E402

W, H, FPS, SR = h.W, h.H, h.FPS, h.SR
IGNITE = 74 / 24                  # 動画で火がつき始めるコマ（黄色の画素が現れる 74 コマ目）
h.BANNER = "From the production log\n& generation records"


def room(dur, seed):
    """静かな部屋の低い雑音（無料の合成）。"""
    n = int(round(dur * SR)); k = 2400
    x = np.convolve(np.random.default_rng(seed).normal(0, 1, n), np.ones(k) / k, mode="same")
    return x / max(1e-9, np.abs(x).max()) * 0.12


def ignite(dur, at, seed, stretch=1.0):
    """火がつく「ふっ」という音と、そのあとの小さなゆらぎ（雑音から無料で合成）。"""
    n = int(round(dur * SR)); rng = np.random.default_rng(seed); t = np.arange(n) / SR - at
    x = np.convolve(rng.normal(0, 1, n), np.ones(40) / 40, mode="same"); x /= np.abs(x).max()
    env = np.where(t < 0, np.exp(t / (0.05 * stretch)), np.exp(-t / (0.22 * stretch)))
    flick = np.where(t > 0, 0.10 * (1 + np.sin(2 * np.pi * 7 * t) * np.sin(2 * np.pi * 1.3 * t)), 0)
    return x * (env + flick) * 0.9


def overlay(draws):
    ov = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(ov)
    for fn in draws:
        fn(d)
    a = np.asarray(ov).astype(np.float32); al = a[..., 3:] / 255
    return a[..., :3] * al, 1 - al


def main(ep: str, out: str):
    E = pathlib.Path(ep); v = E / "src/relight.mp4"
    credits = sum(r.get("credits", 0) for r in json.loads((E / "records.json").read_text()))
    full = h.clip(v, 0.0, 6.0)
    part = full[int(2.6 * FPS):int(4.0 * FPS)]
    slow = [x for x in part for _ in (0, 1)]
    df, ds = len(full) / FPS, len(slow) / FPS
    end_bg = Image.fromarray(full[-1]).filter(ImageFilter.GaussianBlur(18))
    end_bg = (np.asarray(end_bg).astype(np.float32) * 0.35).astype(np.uint8)
    segs = [
        ("video", full, room(df, 1) + ignite(df, IGNITE, 2),
         lambda i, n: [h.big("I asked an AI to put\nthe smoke back\ninto the candle.", 1400, 84)] if i < n * 0.5 else []),
        ("set", h.still(E / "src/start2.png", 3.4, zoom=0.03), room(3.4, 3) + h.tick(3.4) * 0.5,
         lambda i, n: [h.banner, h.label("human", "Budget only: $1.50", 1210, 72)] if i < n * 0.4
         else [h.banner, h.label("ai", "Topic + method:\nfirst image + last image\n-> one 5s video", 1190, 66)]),
        ("start", h.still(E / "src/start.png", 2.0), room(2.0, 4) + h.tick(2.0),
         lambda i, n: [h.banner, h.label("fail", "Asked for no flame.\nGot a flame.", 1210, 72)]),
        ("end", h.still(E / "src/end.png", 2.0), room(2.0, 5) + h.tick(2.0),
         lambda i, n: [h.banner, h.label("fail", "Asked for no smoke.\nGot smoke.", 1210, 72)]),
        ("last", h.still(E / "src/last.png", 2.2), room(2.2, 9) + h.tick(2.2),
         lambda i, n: [h.banner, h.label("ai", "Free edit: moved the\nfirst flame here", 1210, 72)]),
        ("slow", slow, room(ds, 6) + ignite(ds, (IGNITE - 2.6) * 2, 7, 1.6),
         lambda i, n: [h.big("Half speed: the flame\ncame back. The smoke\njust floated away.", 1400, 76)]),
        ("cost", [end_bg] * int(2.4 * FPS), room(2.4, 8),
         lambda i, n: [h.big(f"Actual cost: ${credits / 100:.2f}", 760, 100, (255, 225, 120)),
                       h.big(f"{credits} Runway credits\n3 images + 1 video", 1080, 70)]),
    ]
    aud, timeline, t = [], [], 0.0
    for name, fr, a, _ in segs:
        k = int(round(len(fr) / FPS * SR)); a = np.pad(a, (0, max(0, k - len(a))))[:k]
        m = 1200; a[:m] *= np.linspace(0, 1, m); a[-m:] *= np.linspace(1, 0, m)
        aud.append(a); timeline.append({"segment": name, "start": round(t, 3), "dur": round(len(fr) / FPS, 3)}); t += len(fr) / FPS
    a = np.concatenate(aud)
    with tempfile.TemporaryDirectory() as td:
        wav = pathlib.Path(td) / "a.wav"

        def write(x):
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
                w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        a = a / np.abs(a).max() * 0.5; write(a)
        a = a * 10 ** ((h.TARGET_LUFS - h.lufs(wav)[0]) / 20); lim = 10 ** (-3.0 / 20); s = lim * 0.6
        a = np.where(np.abs(a) > s, np.sign(a) * (s + (lim - s) * np.tanh((np.abs(a) - s) / (lim - s))), a); write(a)
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                              "-i", "-", "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
                              "-g", "48", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-shortest", "-movflags", "+faststart", out],
                             stdin=subprocess.PIPE)
        for name, fr, _, draw in segs:
            key = ov = None
            for i, x in enumerate(fr):
                ds_ = draw(i, len(fr)); state = (len(ds_), i < len(fr) * 0.4)
                if state != key:
                    key, ov = state, overlay(ds_) if ds_ else None
                p.stdin.write((x if ov is None else (ov[0] + x * ov[1]).astype(np.uint8)).tobytes())
        p.stdin.close()
        if p.wait():
            raise SystemExit("書き出し失敗")
    print(json.dumps({"timeline": timeline, "total_sec": round(t, 3), "credits": credits}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
