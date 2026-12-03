"""実写風試作の修正版（無料・既存素材のみ）。
- 雲とローラーの接点に寄った画角から、水の流れに沿って下へ追う（止め絵の引き伸ばしなし）
- 最後の一滴は縁の光と内側の光の筋で背景から分ける
- 落下 → 一瞬の無音 → 閃光・雷・揺れ・ぱりっ
入力 photoreal/squeeze.mp4 → 出力 out/photoreal_trial_v2.mp4"""
import subprocess, pathlib, wave, numpy as np
from PIL import Image, ImageDraw, ImageFilter
HERE = pathlib.Path(__file__).parent; SRC = HERE / "photoreal/squeeze.mp4"; OUT = HERE / "out/photoreal_trial_v2.mp4"
SW, SH = 720, 1280; W, H, FPS, SR = 1080, 1920, 24, 48000
SKIP = 0.8                       # 変化の少ない冒頭を削る
DUR = 5.3
DX, DY, FALL_Y = 402, 901, 1060  # 元動画の座標（しずくの付け根・雷に変わる高さ）
T_GROW, T_DROP, T_BOLT = 3.0, 3.9, 4.2
CW = 420                          # 切り出し幅（9:16）
def ease(k): k = min(max(k, 0), 1); return k * k * (3 - 2 * k)

def view(t):
    """画角（元動画の中心と幅）: 接点 → 下の水の流れへ。"""
    k = ease((t - 2.55) / 0.75)
    cx = 392 + (402 - 392) * k; cy = 470 + (930 - 470) * k
    cw = CW * (1 - 0.06 * ease((t - T_BOLT + 1.2) / 2.0))   # 終盤だけわずかに寄る
    ch = cw * 16 / 9
    x0 = min(max(cx - cw / 2, 0), SW - cw); y0 = min(max(cy - ch / 2, 0), SH - ch)
    return x0, y0, cw, ch

def frames():
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(SRC), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, SH, SW, 3)

def droplet(f, cx, cy, rx, ry, neck, glow):
    x0, x1 = int(cx - 3 * rx), int(cx + 3 * rx); y0, y1 = int(cy - 3 * ry), int(cy + 3 * ry)
    x0, y0 = max(x0, 0), max(y0, 0)
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32); u = (xx - cx) / rx; v = (yy - cy) / ry
    v = np.where(v < 0, v * (1 + 0.4 * neck), v)
    d = np.sqrt(u * u + v * v); inside = d < 1
    sx = np.clip(cx - u * rx * 5, 0, W - 1).astype(int); sy = np.clip(cy - v * ry * 4 - 300, 0, H - 1).astype(int)
    col = f[sy, sx] * 1.15 + 18                                   # 上の明るい金属を逆さに映す
    rim = np.clip((d - 0.72) / 0.28, 0, 1)[..., None]
    warm = np.clip(-u, 0, 1)[..., None]                           # 画面左側の縁＝暖色の逆光
    rimcol = warm * np.array([255, 185, 105]) + (1 - warm) * np.array([150, 200, 255])
    col = col * (1 - 0.8 * rim) + rimcol * 0.8 * rim
    hl = np.exp(-(((u + 0.3) / 0.16) ** 2 + ((v + 0.45) / 0.12) ** 2))[..., None] * 255
    core = np.exp(-((u / 0.1) ** 2 + ((v - 0.1) / 0.5) ** 2))[..., None] * np.array([200, 225, 255]) * glow
    col = np.clip(col + hl + core, 0, 255)
    a = (np.clip((1 - d) * rx / 1.5, 0, 1) * inside)[..., None]
    f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - a) + col * a
    # まわりの薄い光（背景から浮かせる）
    if glow > 0:
        halo = (np.exp(-((d - 1) / 0.8) ** 2 * 2.5) * np.clip((3 - d) / 1.0, 0, 1))[..., None] * (~inside)[..., None] * np.array([90, 130, 200]) * glow * 0.6
        f[y0:y1, x0:x1] += halo

def bolt(cx, cy, seed):
    r = np.random.default_rng(seed); m = Image.new("L", (W, H)); d = ImageDraw.Draw(m)
    def br(x, y, ang, length, w, depth):
        pts = [(x, y)]
        for _ in range(int(length / 10)):
            ang += r.normal(0, 0.5); x += np.sin(ang) * 10; y += np.cos(ang) * 10; pts.append((x, y))
            if depth < 2 and r.random() < 0.1: br(x, y, ang + r.choice([-1, 1]) * r.uniform(0.5, 1.1), length * 0.45, max(1, w - 1), depth + 1)
        d.line(pts, fill=255, width=w)
    for a in (-0.6, 0.0, 0.55): br(cx, cy, a, 330, 4, 0)
    br(cx, cy, np.pi + 0.3, 120, 2, 1); br(cx, cy, np.pi - 0.5, 90, 2, 1)
    return m

def render():
    src = frames(); n = int(DUR * FPS); rng = np.random.default_rng(4)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-i", str(HERE / "photoreal/sound_v2.wav"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                          "-crf", "21", "-preset", "slow", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(OUT)],
                         stdin=subprocess.PIPE)
    yy, xx = np.mgrid[0:H, 0:W]
    for i in range(n):
        t = i / FPS; si = min(int((t + SKIP) * FPS), len(src) - 1)
        e = t - T_BOLT
        x0, y0, cw, ch = view(t)
        if e > 0:  # 揺れ
            amp = 9 * np.exp(-e * 6); x0 += rng.normal(0, amp) / (W / cw); y0 += rng.normal(0, amp) / (W / cw)
            x0 = min(max(x0, 0), SW - cw); y0 = min(max(y0, 0), SH - ch)
        S = W / cw; P = lambda x, y: ((x - x0) * S, (y - y0) * S)
        im = Image.fromarray(src[si]).resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))
        im = im.filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
        f = np.asarray(im, np.float32).copy()
        # しずくの周囲だけ背景を少し沈める（見分けやすく）
        if T_GROW <= t < T_BOLT + 0.05:
            ay = DY + (FALL_Y - DY) * 0.5; cx, cy = P(DX, ay)
            dim = np.exp(-(((xx - cx) / 260) ** 2 + ((yy - cy) / 420) ** 2))[..., None]
            f *= 1 - 0.35 * dim * min((t - T_GROW) / 0.4, 1)
        if T_GROW <= t < T_DROP:
            g = (t - T_GROW) / (T_DROP - T_GROW); r = 12 + 36 * g ** 0.8
            wob = 1 + 0.06 * np.sin(t * 40) * g
            cx, cy = P(DX, DY + 4 * g); cy += r * 1.05
            droplet(f, cx, cy, r / wob, r * 1.18 * wob, 1 - 0.5 * g, glow=0.25 + 0.75 * g ** 2)
        elif T_DROP <= t < T_BOLT:
            g = (t - T_DROP) / (T_BOLT - T_DROP); y = DY + (FALL_Y - DY) * g ** 2
            cx, cy = P(DX, y); cy += 48; r = 48
            droplet(f, cx, cy, r * 0.95, r * (1.1 + 0.45 * g), 0, glow=1.0 + 1.5 * g)
        if e >= 0:
            bx, by = P(DX, FALL_Y); by += 48
            flash = np.exp(-e * 7) * (1 + 0.6 * np.sin(e * 110)) if e < 0.7 else 0.0
            if e < 0.05:  # 最初の1〜2コマは露出が飛ぶ
                f = f * 1.6 + 90
            if e < 0.55:
                m = bolt(bx, by, 20 + int(e * 24) % 3)
                core = np.asarray(m, np.float32)[..., None] / 255
                glow = np.asarray(m.filter(ImageFilter.GaussianBlur(22)), np.float32)[..., None] / 255 * 3.5
                inten = flash * 1.3 + 0.35
                f += (core * 255 + glow * np.array([110, 165, 255])) * inten
            lum = f.mean(axis=2, keepdims=True) / 255
            fall = np.exp(-(((xx - bx) ** 2 + (yy - by) ** 2) / (2 * 700 ** 2)))[..., None]
            f += flash * 320 * lum ** 2 * fall * np.array([0.7, 0.85, 1.0]) + flash * 25 * fall * np.array([0.5, 0.7, 1.0])
            if 0.08 < e < 1.2:
                rr = np.random.default_rng(int(e * 1000) // 42)
                for _ in range(14):
                    px = bx + rr.normal(0, 110); py = by + rr.normal(40, 120) + e * 90
                    a = (1 - e / 1.2) * rr.uniform(0.3, 1); xi, yi = int(px), int(py)
                    if 4 < xi < W - 5 and 4 < yi < H - 5: f[yi - 3:yi + 4, xi - 3:xi + 4] += a * np.array([210, 230, 255])
        f += rng.normal(0, 3, (H, W, 1))
        p.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close(); p.wait()

def sound():
    n = int(DUR * SR); t = np.arange(n) / SR; out = np.zeros(n)
    def noise(s, L=n): return np.random.default_rng(s).normal(0, 1, L)
    hum = np.clip(t / 0.3, 0, 1) * np.where(t < T_BOLT, 1.0, np.exp(-(t - T_BOLT) * 3))
    out += hum * 0.07 * (np.sin(2 * np.pi * 50 * t) + 0.5 * np.sin(2 * np.pi * 100 * t) + 0.3 * np.sin(2 * np.pi * 150 * t))
    # ローラーのきしみ（雲が押しつぶされるところ）
    creak = np.convolve(noise(1), np.ones(25) / 25, "same")
    am = (0.5 + 0.5 * np.sin(2 * np.pi * 1.6 * t)) ** 4 * np.clip((3.3 - t) / 0.5, 0, 1)
    out += 0.7 * creak * am * np.sin(2 * np.pi * 380 * t + 3 * np.sin(2 * np.pi * 6 * t))
    # 雲がつぶれる柔らかい音（低いノイズのふくらみ）
    soft = np.convolve(noise(2), np.ones(400) / 400, "same") * 6
    out += soft * np.exp(-((t - 1.8) / 1.1) ** 2) * 0.5
    # 水の粒
    rr = np.random.default_rng(5)
    for tt in np.sort(rr.uniform(2.2, 3.9, 36)):
        i = int(tt * SR); L = int(0.03 * SR); f0 = rr.uniform(900, 2300); k = np.arange(L) / SR
        out[i:i + L] += 0.06 * np.sin(2 * np.pi * (f0 + 8000 * k) * k) * np.exp(-k * 120)
    # しずくに光がたまる（上がっていく細い音）
    k = np.clip((t - T_GROW) / (T_BOLT - T_GROW), 0, 1); on = (t >= T_GROW) & (t < T_BOLT - 0.12)
    out += on * 0.05 * k ** 2 * np.sin(2 * np.pi * (1800 + 2600 * k ** 2) * t)
    def plip(tt, f0, amp):
        i = int(tt * SR); L = int(0.14 * SR); k = np.arange(L) / SR
        out[i:i + L] += amp * np.sin(2 * np.pi * (f0 + 2500 * k) * k) * np.exp(-k * 35)
    plip(T_DROP, 650, 0.45)
    # 直前の一瞬の無音
    gap = (t > T_BOLT - 0.12) & (t < T_BOLT); out[gap] *= 0.05
    i = int(T_BOLT * SR); L = int(1.1 * SR); k = np.arange(L) / SR; nz = noise(7, L)
    crack = nz * np.exp(-k * 22) * 1.0 + np.sign(nz) * (np.abs(nz) > 2.2) * np.exp(-k * 5) * 0.3
    thump = np.sin(2 * np.pi * (75 - 35 * k) * k) * np.exp(-k * 6) * 0.8
    out[i:i + L] += crack + thump
    j = i + int(0.1 * SR); L2 = n - j; k2 = np.arange(L2) / SR
    out[j:] += 0.5 * noise(3, L2) * (np.random.default_rng(9).random(L2) > 0.985) * np.exp(-k2 * 2.5)
    out *= np.clip((DUR - t) / 0.3, 0, 1)
    out = out / np.max(np.abs(out)); out = np.tanh(out * 2.5) / np.tanh(2.5) * 0.75
    st = np.stack([out, out * 0.97], 1)
    with wave.open(str(HERE / "photoreal/sound_v2.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype("<i2").tobytes())

if __name__ == "__main__":
    sound(); render()
