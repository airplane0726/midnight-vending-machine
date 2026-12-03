"""第1回の確認用動画（無料・既存素材のみ）。素材は prototypes/strange-factory/ から読むだけで、加工は字幕・札・費用表示・音の継ぎ合わせ。
出力 out/ep001_review.mp4（公開用ではない）"""
import subprocess, pathlib, wave, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE = pathlib.Path(__file__).parent; SF = HERE.parent / "strange-factory"; OUT = HERE / "out/ep001_review.mp4"
W, H, FPS, SR = 1080, 1920, 24, 48000
FONT_JA = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
import json as _json, os as _os
LANG = _os.environ.get("LANG_OUT", "en")   # 英語が基本（日本語は字幕・説明で補う）。LANG_OUT=ja で旧版
EN = _json.loads(open(pathlib.Path(__file__).with_name("ep001_text_en.json"), encoding="utf-8").read())
def T(s): return EN.get(s, s) if LANG == "en" else s
FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf" if LANG == "en" else FONT_JA
OUT = HERE / ("out/ep001_review_en.mp4" if LANG == "en" else "out/ep001_review.mp4")
def font(s): return ImageFont.truetype(FONT, s)
TAG = {"human": ((214, 120, 40), T("人間の指示")), "ai": ((40, 110, 210), T("AIの選択")),
       "fail": ((190, 50, 50), T("失敗")), "ok": ((60, 140, 80), T("採用")), "result": ((90, 90, 90), T("結果"))}

def clip(path, start, dur, src_fps):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", str(path),
                          "-vf", f"scale={W}:{H}:flags=lanczos,fps={FPS}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return list(np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3))

def audio(path, start, dur):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", str(path), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.float32).copy(); n = int(dur * SR)
    return np.pad(a, (0, max(0, n - len(a))))[:n]

def still(path, dur, zoom=0.04):
    im = Image.open(path).convert("RGB").resize((W, H), Image.LANCZOS); n = int(dur * FPS); out = []
    for i in range(n):
        s = 1 + zoom * i / n; w, h = W / s, H / s; x0, y0 = (W - w) / 2, (H - h) / 2
        out.append(np.asarray(im.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))))
    return out

def label(d, x, y, kind, text, size=88):
    """札＋1つのメッセージ（大きく）。"""
    col, name = TAG[kind]; f1, f2 = font(56), font(size)
    tw = d.textlength(name, font=f1)
    d.rounded_rectangle([x, y, x + tw + 40, y + 84], 14, fill=col + (240,))
    d.text((x + 20, y + 13), name, font=f1, fill=(255, 255, 255))
    yy = y + 110
    for ln in text.split("\n"):
        tw2 = d.textlength(ln, font=f2)
        d.rounded_rectangle([x - 8, yy - 12, x + tw2 + 24, yy + size + 16], 14, fill=(0, 0, 0, 170))
        d.text((x + 8, yy), ln, font=f2, fill=(255, 255, 255)); yy += size + 34

def big(d, y, s, size=104, fill=(255, 255, 255)):
    f = font(size); b = d.textbbox((W // 2, y), s, font=f, anchor="mm")
    d.rounded_rectangle([b[0] - 24, b[1] - 20, b[2] + 24, b[3] + 22], 16, fill=(0, 0, 0, 170))
    d.text((W // 2, y), s, font=f, fill=fill, anchor="mm")

def compose(frame, draws):
    im = Image.fromarray(frame).convert("RGBA"); ov = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(ov)
    for fn in draws: fn(d)
    return np.asarray(Image.alpha_composite(im, ov).convert("RGB"))

def FOOT(d):  # 常に小さく表示（上端）
    f = font(36); s = T("#1　記録を再構成（Git と生成記録から）")
    b = d.textbbox((60, 80), s, font=f); d.rounded_rectangle([b[0] - 12, b[1] - 8, b[2] + 12, b[3] + 10], 8, fill=(0, 0, 0, 140))
    d.text((60, 80), s, font=f, fill=(225, 225, 225))

segments = []   # (frames, audio, draw_fn(i, n) -> list)
def seg(frames, aud, draw):
    segments.append((frames, aud, draw))

def main():
    half = lambda i, n: i < n / 2
    # 1 つかみ: 完成した結末。1画面1メッセージ
    f = clip(SF / "out/scene3.mp4", 2.4, 2.2, 24)
    seg(f, audio(SF / "out/scene3.mp4", 2.4, 2.2), lambda i, n: [
        (lambda d: big(d, 520, T("AIに約240円渡した。"), 92)) if half(i, n) else (lambda d: big(d, 520, T("使ったのは123円"), 120, (255, 225, 120)))])
    # 2 開示: お題は人間（図形版の試作の上に）
    f = clip(SF / "out/teaser.mp4", 6.0, 3.0, 30)
    seg(f, audio(SF / "out/teaser.mp4", 6.0, 3.0) * 0.6, lambda i, n: [FOOT,
        (lambda d: label(d, 70, 300, "human", T("お題は人間が出した"))) if half(i, n) else (lambda d: label(d, 70, 300, "human", T("実写に見える\n質感で")))])
    # 3 静止画4枚（有料）
    shots = [("start.png", "fail", T("蒸気に見える")), ("start2.png", "ok", T("これを使う")),
             ("end.png", "fail", T("構図が変わる")), ("end2.png", "fail", T("別の場面になる"))]
    for name, kind, msg in shots:
        f = still(SF / "photoreal" / name, 1.3)
        tick = np.zeros(int(1.3 * SR)); L = 2400; tick[:L] = np.random.default_rng(1).normal(0, 0.3, L) * np.exp(-np.arange(L) / 300)
        seg(f, tick + 0.02 * np.sin(2 * np.pi * 50 * np.arange(len(tick)) / SR),
            lambda i, n, kind=kind, msg=msg: [FOOT, lambda d: label(d, 70, 1060, kind, msg)])
    # 4 AI の判断 → 生成動画
    f = clip(SF / "photoreal/squeeze.mp4", 0.6, 4.4, 24)
    seg(f, audio(SF / "photoreal/sound.wav", 0.6, 4.4), lambda i, n: [FOOT,
        (lambda d: label(d, 70, 300, "ai", T("始まりの1枚だけで\n動画にする"))) if half(i, n) else (lambda d: label(d, 70, 1080, "result", T("雲が隙間に\n引き込まれた")))])
    # 5 転機: 不採用の end2 を結末の背景に
    a = still(SF / "photoreal/end2.png", 1.4, zoom=0.0); b = clip(SF / "out/scene3.mp4", 0.0, 1.0, 24)
    mix = [((1 - k) * a[-1] + k * b[min(j, len(b) - 1)]).astype(np.uint8) for j, k in enumerate(np.linspace(0, 1, 10))]
    f = a + mix
    seg(f, np.concatenate([np.zeros(int(1.4 * SR)), audio(SF / "out/scene3.mp4", 0.0, len(mix) / FPS)])[: int(len(f) / FPS * SR)],
        lambda i, n: [FOOT, lambda d: label(d, 70, 1080, "ai", T("失敗作を\n結末の背景に"))])
    # 6 結末（人間の方針 → 無料の合成）
    f = clip(SF / "out/scene3.mp4", 0.4, 4.2, 24)
    seg(f, audio(SF / "out/scene3.mp4", 0.4, 4.2), lambda i, n: [FOOT,
        (lambda d: label(d, 70, 300, "human", T("雷に変えて\n容器に入れる"))) if i < n * 0.45 else (lambda d: label(d, 70, 300, "ai", T("しずく・雷・瓶は\n無料で合成")))])
    # 7 終わり: 実費と次回だけ
    last = Image.fromarray(f[-1]).filter(ImageFilter.GaussianBlur(18)); last = (np.asarray(last).astype(np.float32) * 0.35).astype(np.uint8)
    card = [last] * int(3.2 * FPS)
    seg(card, np.zeros(int(3.2 * SR)), lambda i, n: [FOOT,
        (lambda d: big(d, 900, T("実費123円"), 130, (255, 225, 120))) if i < n * 0.45 else (lambda d: big(d, 900, T("次回は、お題もAIが決める"), 80))])

    # 書き出し
    frames, aud = [], []
    for fr, a, draw in segments:
        n = len(fr)
        for i, x in enumerate(fr): frames.append(compose(x, draw(i, n)))
        k = int(n / FPS * SR); a = np.pad(a, (0, max(0, k - len(a))))[:k]
        fade = np.ones(k); m = min(1200, k // 4); fade[:m] = np.linspace(0, 1, m); fade[-m:] = np.linspace(1, 0, m)
        aud.append(a * fade)
    a = np.concatenate(aud); a = a / max(1e-6, np.abs(a).max()) * 0.7
    wav = HERE / "out/ep001_audio.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((a * 32767).astype("<i2").tobytes())
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-i", str(wav), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "21", "-preset", "medium",
                          "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-shortest", "-movflags", "+faststart", str(OUT)], stdin=subprocess.PIPE)
    for fr in frames: p.stdin.write(fr.tobytes())
    p.stdin.close(); p.wait(); wav.unlink()

if __name__ == "__main__":
    main()
