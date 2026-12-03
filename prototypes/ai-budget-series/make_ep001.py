"""第1回の確認用動画（無料・既存素材のみ）。素材は prototypes/strange-factory/ から読むだけで、加工は字幕・札・費用表示・音の継ぎ合わせ。
出力 out/ep001_review.mp4（公開用ではない）"""
import subprocess, pathlib, wave, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HERE = pathlib.Path(__file__).parent; SF = HERE.parent / "strange-factory"; OUT = HERE / "out/ep001_review.mp4"
W, H, FPS, SR = 1080, 1920, 24, 48000
FONT = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
def font(s): return ImageFont.truetype(FONT, s)
TAG = {"human": ((214, 120, 40), "人間の指示"), "ai": ((40, 110, 210), "AIの選択"),
       "fail": ((190, 50, 50), "失敗"), "ok": ((60, 140, 80), "採用"), "result": ((90, 90, 90), "結果")}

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

def label(d, x, y, kind, text, size=50):
    col, name = TAG[kind]; f1, f2 = font(int(size * 0.72)), font(size)
    tw = d.textlength(name, font=f1)
    d.rounded_rectangle([x, y, x + tw + 32, y + size * 0.72 + 22], 12, fill=col + (235,))
    d.text((x + 16, y + 9), name, font=f1, fill=(255, 255, 255))
    lines = text.split("\n"); yy = y + size * 0.72 + 34
    for ln in lines:
        tw2 = d.textlength(ln, font=f2)
        d.rounded_rectangle([x - 6, yy - 8, x + tw2 + 18, yy + size + 10], 10, fill=(0, 0, 0, 150))
        d.text((x + 6, yy), ln, font=f2, fill=(255, 255, 255)); yy += size + 26

def text(d, x, y, s, size, fill=(255, 255, 255), bg=True, anchor="la"):
    f = font(size)
    if bg:
        b = d.textbbox((x, y), s, font=f, anchor=anchor); d.rounded_rectangle([b[0] - 14, b[1] - 10, b[2] + 14, b[3] + 12], 10, fill=(0, 0, 0, 160))
    d.text((x, y), s, font=f, fill=fill, anchor=anchor)

def compose(frame, draws):
    im = Image.fromarray(frame).convert("RGBA"); ov = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(ov)
    for fn in draws: fn(d)
    return np.asarray(Image.alpha_composite(im, ov).convert("RGB"))

def cost(c):
    return lambda d: text(d, 60, 150, f"費用 {c}クレジット（${c/100:.2f}）", 40)
FOOT = lambda d: text(d, W // 2, 1660, "記録は Git と生成記録から再構成", 34, fill=(220, 220, 220), anchor="mm")

segments = []   # (frames, audio, draw_fn(i, n) -> list)
def seg(frames, aud, draw):
    segments.append((frames, aud, draw))

def main():
    # 1 つかみ: 完成した結末（2.2秒）
    f = clip(SF / "out/scene3.mp4", 2.4, 2.2, 24)
    seg(f, audio(SF / "out/scene3.mp4", 2.4, 2.2), lambda i, n: [
        lambda d: text(d, W // 2, 300, "AIに予算 $1.50 を渡した", 64, anchor="mm"),
        lambda d: text(d, W // 2, 400, "使ったのは $0.77", 76, fill=(255, 225, 120), anchor="mm")])
    # 2 開示: お題は人間（図形版の試作の上に）
    f = clip(SF / "out/teaser.mp4", 6.0, 3.0, 30)
    seg(f, audio(SF / "out/teaser.mp4", 6.0, 3.0) * 0.6, lambda i, n: [
        lambda d: text(d, W // 2, 230, "#1　お題と見た目の方向は、人間が指定", 46, anchor="mm"),
        lambda d: label(d, 80, 380, "human", "雲を洗って絞ると、\n小さな雷になる工場"),
        *( [lambda d: label(d, 80, 700, "human", "図形の絵は違う。\n実写に見える質感で")] if i > n * 0.45 else []),
        FOOT])
    # 3 静止画4枚（有料）
    shots = [("start.png", "fail", "雲が蒸気に見える", 8), ("start2.png", "ok", "開始の1枚に", 16),
             ("end.png", "fail", "参照画像を渡しても\n構図が変わる", 24), ("end2.png", "fail", "同じ seed でも\n別の場面に", 32)]
    for name, kind, msg, c in shots:
        f = still(SF / "photoreal" / name, 1.4)
        tick = np.zeros(int(1.4 * SR)); L = 2400; tick[:L] = np.random.default_rng(1).normal(0, 0.3, L) * np.exp(-np.arange(L) / 300)
        seg(f, tick + 0.02 * np.sin(2 * np.pi * 50 * np.arange(len(tick)) / SR), lambda i, n, kind=kind, msg=msg, c=c: [
            lambda d: label(d, 80, 1180, kind, msg), cost(c),
            lambda d: text(d, W - 60, 150, "静止画 1枚 8クレジット", 34, anchor="ra")])
    # 4 AI の判断 → 生成動画
    f = clip(SF / "photoreal/squeeze.mp4", 0.6, 4.4, 24)
    seg(f, audio(SF / "photoreal/sound.wav", 0.6, 4.4), lambda i, n: [
        lambda d: label(d, 80, 300, "ai", "終わりの画像はあきらめ、\n始まりの1枚だけで動画に"),
        *( [lambda d: label(d, 80, 1250, "result", "5秒の動画。雲が隙間に\n引き込まれた")] if i > n * 0.5 else []),
        cost(32 if i < n * 0.5 else 77)])
    # 5 転機: 不採用の end2 を結末の背景に
    a = still(SF / "photoreal/end2.png", 1.4, zoom=0.0); b = clip(SF / "out/scene3.mp4", 0.0, 1.0, 24)
    mix = [((1 - k) * a[-1] + k * b[min(j, len(b) - 1)]).astype(np.uint8) for j, k in enumerate(np.linspace(0, 1, 10))]
    f = a + mix
    seg(f, np.concatenate([np.zeros(int(1.4 * SR)), audio(SF / "out/scene3.mp4", 0.0, len(mix) / FPS)])[: int(len(f) / FPS * SR)],
        lambda i, n: [lambda d: label(d, 80, 300, "ai", "不採用にした1枚を、\n結末の背景に再利用"), cost(77)])
    # 6 結末（人間の方針 → 無料の合成）
    f = clip(SF / "out/scene3.mp4", 0.4, 4.2, 24)
    seg(f, audio(SF / "out/scene3.mp4", 0.4, 4.2), lambda i, n: [
        *( [lambda d: label(d, 80, 250, "human", "中央で雷に変わり、\n透明な容器に収まる")] if i < n * 0.4 else []),
        *( [lambda d: label(d, 80, 250, "ai", "しずく・雷・瓶は\n無料の合成で")] if i >= n * 0.4 else []),
        cost(77)])
    # 7 費用表
    last = Image.fromarray(f[-1]).filter(ImageFilter.GaussianBlur(18)); last = np.asarray(last).astype(np.float32) * 0.35
    card = [last.astype(np.uint8)] * int(4.0 * FPS)
    def table(d):
        rows = [("有料の生成", "5回（静止画4・動画1）"), ("最終的に使った", "3（開始画像・動画・結末の背景）"),
                ("使わなかった", "2"), ("無料の合成・修正", "4版"), ("合計", "77クレジット＝$0.77（約123円）")]
        text(d, W // 2, 420, "#1 の費用", 64, bg=False, anchor="mm"); y = 560
        for k, v in rows:
            d.text((90, y), k, font=font(44), fill=(200, 200, 200)); d.text((90, y + 60), v, font=font(50), fill=(255, 255, 255)); y += 150
        text(d, W // 2, y + 70, "次回から、お題も AI が決める", 52, fill=(255, 225, 120), bg=False, anchor="mm")
    seg(card, np.zeros(int(4.0 * SR)), lambda i, n: [table, FOOT])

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
