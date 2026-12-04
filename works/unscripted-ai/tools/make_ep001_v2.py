"""UNSCRIPTED AI 第1回 再編集版（v2）。既存素材だけ（追加の有料生成なし）。

素材は PR #29（claude/strange-factory-prototype）の prototypes/strange-factory/ を読むだけ:
  photoreal/start.png start2.png end.png end2.png（Runway gen4_image）、photoreal/squeeze.mp4（Runway kling3.0_standard）、
  photoreal/sound.wav、out/scene3.mp4（end2 を背景に、しずく・雷・瓶・音を無料で合成した完成映像）。
構成（利用者の指定 2026-12-05、B案「AIの挑戦を見せる」）:
  1 雷が瓶に収まる見せ場＋予算 $1.50 / 2 挑戦の問い＋人間が指定したこと / 3 使えなかった画像 / 4 不採用画像を結末に再利用 /
  5 完成映像（scene3 を全編、音付き・通常速度・文字なし）/ 6 実費 $0.77 と次回
使い方: python3 works/unscripted-ai/tools/make_ep001_v2.py <prototypes/strange-factory のパス> <出力 mp4>
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS, SR = 1080, 1920, 24, 48000
FONT = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"
MARGIN = 60                       # 左右の余白（文字はこの内側に収める。超えたら止める）
TARGET_LUFS = -16.0
TAG = {"human": ((214, 120, 40), "HUMAN SET"), "ai": ((40, 110, 210), "AI CHOSE"),
       "fail": ((190, 50, 50), "FAILED"), "ok": ((60, 140, 80), "USED"), "result": ((90, 90, 90), "RESULT")}
BANNER = "Log reconstructed afterward\nfrom Git & generation records"
SF: pathlib.Path
CHECK: list[dict] = []            # 文字の配置の記録（はみ出し確認用）


def font(s):
    return ImageFont.truetype(FONT, s)


def _fit(d, text, size):
    for ln in text.split("\n"):
        b = d.textbbox((0, 0), ln, font=font(size))
        if b[2] - b[0] > W - 2 * MARGIN - 48:
            raise SystemExit(f"文字が画面に収まらない: {ln!r}（{size}px）")
    CHECK.append({"text": text, "size": size})


def clip(path, start, dur):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", str(path),
                          "-vf", f"scale={W}:{H}:flags=lanczos,fps={FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return list(np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3))


def audio(path, start, dur):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", str(path), "-ac", "1",
                          "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.float32).copy(); n = int(round(dur * SR))
    return np.pad(a, (0, max(0, n - len(a))))[:n]


def still(path, dur, zoom=0.04):
    im = Image.open(path).convert("RGB").resize((W, H), Image.LANCZOS); n = int(round(dur * FPS)); out = []
    for i in range(n):
        s = 1 + zoom * i / max(1, n); w, h = W / s, H / s; x0, y0 = (W - w) / 2, (H - h) / 2
        out.append(np.asarray(im.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))))
    return out


def label(kind, text, y, size=84):
    def f(d):
        col, name = TAG[kind]; f1, f2 = font(58), font(size)
        _fit(d, name, 58); _fit(d, text, size)
        x = MARGIN + 10; tw = d.textlength(name, font=f1)
        d.rounded_rectangle([x, y, x + tw + 44, y + 88], 14, fill=col + (245,))
        d.text((x + 22, y + 14), name, font=f1, fill=(255, 255, 255))
        yy = y + 116
        for ln in text.split("\n"):
            tw2 = d.textlength(ln, font=f2)
            d.rounded_rectangle([x - 10, yy - 14, x + tw2 + 26, yy + size + 18], 14, fill=(0, 0, 0, 185))
            d.text((x + 8, yy), ln, font=f2, fill=(255, 255, 255)); yy += size + 36
    return f


def big(text, y, size=96, fill=(255, 255, 255)):
    def f(d):
        _fit(d, text, size); fo = font(size)
        lines = text.split("\n"); lh = size + 30; y0 = y - (len(lines) - 1) * lh / 2
        for k, ln in enumerate(lines):
            b = d.textbbox((W // 2, y0 + k * lh), ln, font=fo, anchor="mm")
            d.rounded_rectangle([b[0] - 26, b[1] - 20, b[2] + 26, b[3] + 22], 16, fill=(0, 0, 0, 185))
            d.text((W // 2, y0 + k * lh), ln, font=fo, fill=fill, anchor="mm")
    return f


def banner(d):
    size = 50; _fit(d, BANNER, size); fo = font(size)
    for k, ln in enumerate(BANNER.split("\n")):
        y = 130 + k * 70
        b = d.textbbox((W // 2, y), ln, font=fo, anchor="mm")
        d.rounded_rectangle([b[0] - 18, b[1] - 12, b[2] + 18, b[3] + 14], 10, fill=(0, 0, 0, 175))
        d.text((W // 2, y), ln, font=fo, fill=(235, 235, 235), anchor="mm")


def compose(frame, draws):
    if not draws:
        return frame
    im = Image.fromarray(frame).convert("RGBA"); ov = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(ov)
    for fn in draws:
        fn(d)
    return np.asarray(Image.alpha_composite(im, ov).convert("RGB"))


def tick(dur):
    n = int(round(dur * SR)); t = np.zeros(n); L = 2400
    t[:L] = np.random.default_rng(1).normal(0, 0.3, L) * np.exp(-np.arange(L) / 300)
    return t + 0.02 * np.sin(2 * np.pi * 50 * np.arange(n) / SR)


def lufs(wav: pathlib.Path) -> tuple[float, float]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    tail = r[r.rfind("Summary:"):]
    i = float(tail.split("I:")[1].split("LUFS")[0]); tp = float(tail.split("Peak:")[1].split("dBFS")[0])
    return i, tp


def main(src: str, out: str):
    global SF
    SF = pathlib.Path(src)
    segs = []   # (name, frames, audio, draw(i, n) -> list, fade)

    # 1 見せ場: 雷が瓶に収まる（scene3 の後半）＋予算
    f = lambda: clip(SF / "out/scene3.mp4", 1.6, 2.98)
    segs.append(("hook", f, audio(SF / "out/scene3.mp4", 1.6, 2.98),
                 lambda i, n: [big("An AI got\na $1.50 budget.", 330, 104)], True))
    # 2 挑戦の問い → 人間が指定したこと（選ばれた始まりの1枚の上に）
    f = lambda: still(SF / "photoreal/start2.png", 6.0, zoom=0.05)
    segs.append(("challenge", f, audio(SF / "photoreal/sound.wav", 0.0, 6.0) * 0.35,
                 lambda i, n: [banner, big("Can it squeeze a cloud\nand pull out lightning?", 980, 80)] if i < n / 2
                 else [banner, label("human", "Topic & photoreal look\n(#1 only)", 760, 76)], True))
    # 3 使えなかった画像（有料の静止画4枚。3枚は不採用）
    for name, kind, msg in [("start.png", "fail", "Looks like steam"), ("start2.png", "ok", "Kept this one"),
                            ("end.png", "fail", "Framing changed"), ("end2.png", "fail", "Became a\ndifferent scene")]:
        f = lambda name=name: still(SF / "photoreal" / name, 2.2)
        segs.append((name, f, tick(2.2), lambda i, n, kind=kind, msg=msg: [banner, label(kind, msg, 1120)], True))
    # 動画化（有料の5秒動画1回）
    f = lambda: clip(SF / "photoreal/squeeze.mp4", 0.6, 4.4)
    segs.append(("squeeze", f, audio(SF / "photoreal/sound.wav", 0.6, 4.4),
                 lambda i, n: [banner, label("ai", "Animate from the\nstart frame only", 300)] if i < n / 2
                 else [banner, label("result", "The cloud got\npulled into the gap", 1120)], True))
    # 4 不採用画像を結末に再利用（end2 → 完成映像の最初のコマへ）
    a = still(SF / "photoreal/end2.png", 2.0, zoom=0.0); b0 = clip(SF / "out/scene3.mp4", 0.0, 0.05)[0]
    mix = [((1 - k) * a[-1].astype(np.float32) + k * b0.astype(np.float32)).astype(np.uint8)
           for k in np.linspace(0, 1, int(0.6 * FPS))]
    reuse = a + mix; f = lambda: reuse
    segs.append(("reuse", f, np.zeros(int(round(len(reuse) / FPS * SR))),
                 lambda i, n: [banner, label("ai", "Reuse a rejected shot\nas the ending", 1120)], True))
    # 5 完成映像: scene3 を全編、音付き・通常速度・文字なし（途切れさせない）
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(SF / "out/scene3.mp4")], capture_output=True, text=True).stdout)
    fin = clip(SF / "out/scene3.mp4", 0.0, dur); nfin = len(fin); lastf = fin[-1]; del fin
    f = lambda: clip(SF / "out/scene3.mp4", 0.0, dur)
    segs.append(("final", f, audio(SF / "out/scene3.mp4", 0.0, nfin / FPS), lambda i, n: [], False))
    # 6 実費と次回
    last = Image.fromarray(lastf).filter(ImageFilter.GaussianBlur(18))
    last = (np.asarray(last).astype(np.float32) * 0.35).astype(np.uint8)
    card = [last] * int(4.4 * FPS)
    segs.append(("end", lambda: card, np.zeros(int(4.4 * SR)), lambda i, n: [big("Actual cost: $0.77", 760, 100, (255, 225, 120))]
                 + ([big("Next time,\nthe AI picks the topic.", 1120, 84)] if i >= n * 0.4 else []), True))

    aud, timeline, t = [], [], 0.0
    for name, src, a, draw, fade in segs:
        n = len(src()) if name not in ("final",) else nfin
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
        i0, _ = lufs(wav); g = 10 ** ((TARGET_LUFS - i0) / 20); a2 = a * g
        pk = np.abs(a2).max(); lim = 10 ** (-6.0 / 20)
        if pk > lim:   # 山だけ柔らかく抑える（全体の音量は変えない）
            a2 = np.where(np.abs(a2) > lim * 0.8, np.sign(a2) * (lim * 0.8 + (lim * 0.2) * np.tanh((np.abs(a2) - lim * 0.8) / (lim * 0.2))), a2)
        write(a2)
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                              "-i", "-", "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
                              "-g", "48", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-shortest", "-movflags", "+faststart", out],
                             stdin=subprocess.PIPE)
        for name, src, a_, draw, fade in segs:
            fr = src(); n = len(fr)
            for i, x in enumerate(fr):
                p.stdin.write(compose(x, draw(i, n)).tobytes())
            del fr
        p.stdin.close(); p.wait()
    print(json.dumps({"timeline": timeline, "total_sec": round(t, 3), "texts": CHECK[: 0] or sorted({c["text"] for c in CHECK})},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
