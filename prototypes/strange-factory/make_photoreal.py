"""実写風試作の仕上げ（無料）: 生成動画5秒 → 最後の一滴 → 小さな雷 → 余韻。計8秒。
入力 photoreal/squeeze.mp4（Runway kling3.0_standard 生成）→ 出力 out/photoreal_trial.mp4"""
import subprocess, pathlib, numpy as np, wave
from PIL import Image, ImageDraw, ImageFilter
HERE = pathlib.Path(__file__).parent; SRC = HERE / "photoreal/squeeze.mp4"; OUT = HERE / "out/photoreal_trial.mp4"
W, H, FPS, DUR = 1080, 1920, 24, 8.0; N = int(DUR * FPS); SR = 48000
rng = np.random.default_rng(3)
DX, DY = 603, 1352          # しずくの付け根（ローラー下の水の糸の位置）
FALL_Y = 1640               # 雷に変わる高さ
T_GROW, T_DROP, T_BOLT = 5.0, 6.15, 6.55

def src_frames():
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(SRC), "-vf", f"scale={W}:{H}:flags=lanczos",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(p, np.uint8).reshape(-1, H, W, 3)

def zoom(img, s, cx, cy):
    if s == 1: return img
    im = Image.fromarray(img); w, h = W / s, H / s
    x0 = min(max(cx - w / 2, 0), W - w); y0 = min(max(cy - h / 2, 0), H - h)
    return np.asarray(im.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + w, y0 + h)))

def droplet(fr, cx, cy, rx, ry, neck):
    """背景を上下反転・縮小して映し込む、屈折するしずく。"""
    f = fr.astype(np.float32); x0, x1 = int(cx - rx - 4), int(cx + rx + 5); y0, y1 = int(cy - ry - 4), int(cy + ry + 5)
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32); u = (xx - cx) / rx; v = (yy - cy) / ry
    v = np.where(v < 0, v * (1 + 0.35 * neck), v)          # 上側を細くして涙形
    d = np.sqrt(u * u + v * v); inside = d < 1
    # 屈折: 広い範囲を反転して縮小
    sx = np.clip(cx - u * rx * 6, 0, W - 1).astype(int); sy = np.clip(cy - v * ry * 5 - 80, 0, H - 1).astype(int)
    refr = f[sy, sx] * 0.85 + 12
    rim = np.clip((d - 0.75) / 0.25, 0, 1)[..., None]
    col = refr * (1 - 0.55 * rim) + np.array([10, 14, 20]) * 0.55 * rim
    hl = np.exp(-(((u + 0.35) / 0.18) ** 2 + ((v + 0.45) / 0.14) ** 2))[..., None] * 255
    col = np.clip(col + hl, 0, 255)
    a = np.clip((1 - d) * rx / 1.5, 0, 1)[..., None] * inside[..., None]
    f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - a) + col * a
    return f

def bolt_mask(seed):
    r = np.random.default_rng(seed); m = Image.new("L", (W, H)); d = ImageDraw.Draw(m)
    def branch(x, y, ang, length, width, depth):
        pts = [(x, y)]
        for _ in range(int(length / 9)):
            ang += r.normal(0, 0.45); x += np.sin(ang) * 9; y += np.cos(ang) * 9; pts.append((x, y))
            if depth < 2 and r.random() < 0.08: branch(x, y, ang + r.choice([-1, 1]) * r.uniform(0.5, 1.1), length * 0.45, max(1, width - 1), depth + 1)
        d.line(pts, fill=255, width=width)
    for a in (-0.45, 0.2, 0.65): branch(DX, FALL_Y, a, 120, 2, 0)
    branch(DX, FALL_Y, np.pi + 0.2, 60, 2, 1)
    return m

def main():
    fr = src_frames(); last = fr[-1]; nsrc = len(fr)
    masks = [bolt_mask(s) for s in (11, 12, 13)]
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-i", str(HERE / "photoreal/sound.wav"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23",
                          "-preset", "slow", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(OUT)], stdin=subprocess.PIPE)
    for i in range(N):
        t = i / FPS
        base = fr[min(i, nsrc - 1)]
        if t >= T_GROW:  # 止め絵に、しずくへ向かうゆっくりした寄り
            k = min((t - T_GROW) / (DUR - T_GROW), 1); s = 1 + 0.10 * (1 - (1 - k) ** 2)
            base = zoom(last, s, DX, (DY + FALL_Y) / 2)
            s_ = s; tx = lambda x, y: ((x - (DX - W / 2 / s_ if False else 0)), y)
        f = base.astype(np.float32)
        # ズーム後の座標
        if t >= T_GROW:
            w, h = W / s, H / s; x0 = min(max(DX - w / 2, 0), W - w); y0 = min(max((DY + FALL_Y) / 2 - h / 2, 0), H - h)
            P = lambda x, y: ((x - x0) * s, (y - y0) * s)
        else:
            s = 1; P = lambda x, y: (x, y)
        if T_GROW <= t < T_BOLT:
            if t < T_DROP:
                g = (t - T_GROW) / (T_DROP - T_GROW); r = 7 + 21 * g ** 0.8
                wob = 1 + 0.05 * np.sin(t * 38) * g
                cx, cy = P(DX, DY + r * 1.1 * g + 4); f = droplet(f, cx, cy, r * s / wob, r * s * 1.15 * wob, 1 - g * 0.5)
            else:
                g = (t - T_DROP) / (T_BOLT - T_DROP); y = DY + 22 + (FALL_Y - DY - 22) * g ** 2
                cx, cy = P(DX, y); r = 27 * s; f = droplet(f, cx, cy, r * 0.95, r * (1.05 + 0.5 * g), 0)
        if t >= T_BOLT:
            e = t - T_BOLT
            flash = np.exp(-e * 9) * (1 + 0.5 * np.sin(e * 90)) if e < 0.5 else 0
            if e < 0.45:
                m = masks[int(e * 24) % 3]
                if s != 1:
                    w, h = W / s, H / s
                    m = m.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h))
                core = np.asarray(m, np.float32) / 255
                glow = np.asarray(m.filter(ImageFilter.GaussianBlur(14)), np.float32) / 255 * 3
                inten = flash * 1.2 + 0.3
                f += (core[..., None] * np.array([255, 255, 255]) + glow[..., None] * np.array([120, 170, 255])) * inten
            # 濡れた金属の明るい部分だけ光を受ける
            lum = f.mean(axis=2, keepdims=True) / 255
            cx, cy = P(DX, FALL_Y); yy, xx = np.mgrid[0:H, 0:W]
            fall = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * 520 ** 2)))[..., None]
            f += flash * 260 * lum ** 2 * fall * np.array([0.7, 0.85, 1.0])
            # 火花の名残（小さな光の粒）
            if 0.1 < e < 1.4:
                rr = np.random.default_rng(int(e * 1000) // 40)
                for _ in range(10):
                    px, py = P(DX + rr.normal(0, 40), FALL_Y + rr.normal(20, 45) + e * 25)
                    a = max(0, 1 - e / 1.4) * rr.uniform(0.3, 1)
                    xi, yi = int(px), int(py)
                    if 3 < xi < W - 4 and 3 < yi < H - 4: f[yi - 2:yi + 3, xi - 2:xi + 3] += a * np.array([200, 220, 255])
        # 仕上げ: 粒子・周辺減光
        f += rng.normal(0, 2.5, (H, W, 1))
        p.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close(); p.wait()

def sound():
    n = int(DUR * SR); t = np.arange(n) / SR; out = np.zeros(n)
    def noise(m): return np.random.default_rng(int(m * 1000)).normal(0, 1, n)
    def lp(x, a): y = np.zeros_like(x); acc = 0.0
    hum_env = np.clip(t / 0.4, 0, 1) * np.clip((T_BOLT + 0.3 - t) / 1.0, 0.15, 1)
    out += hum_env * 0.06 * (np.sin(2 * np.pi * 50 * t) + 0.5 * np.sin(2 * np.pi * 100 * t) + 0.25 * np.sin(2 * np.pi * 150 * t))
    # ローラーのきしみ（ゆっくりした周期のざらつき）
    nz = noise(1); creak = np.convolve(nz, np.ones(30) / 30, "same")
    am = (0.5 + 0.5 * np.sin(2 * np.pi * 1.3 * t)) ** 4 * (t < T_GROW + 0.3)
    out += 0.5 * creak * am * np.sin(2 * np.pi * 420 * t + 3 * np.sin(2 * np.pi * 7 * t))
    # 水の音（小さな粒の連続）
    rr = np.random.default_rng(5)
    for tt in np.sort(rr.uniform(2.8, 5.6, 40)):
        i = int(tt * SR); L = int(0.03 * SR); f0 = rr.uniform(900, 2200); k = np.arange(L) / SR
        out[i:i + L] += 0.05 * np.sin(2 * np.pi * (f0 + 8000 * k) * k) * np.exp(-k * 120)
    def plip(tt, f0, amp):
        i = int(tt * SR); L = int(0.12 * SR); k = np.arange(L) / SR
        out[i:i + L] += amp * np.sin(2 * np.pi * (f0 + 2500 * k) * k) * np.exp(-k * 40)
    plip(T_DROP, 700, 0.35)
    # 雷: 鋭いぱりっ + 低い鳴り + じりじり
    i = int(T_BOLT * SR); L = int(0.9 * SR); k = np.arange(L) / SR; nz = noise(2)[:L]
    crack = nz * np.exp(-k * 25) * 0.9 + np.sign(nz) * (np.abs(nz) > 2.2) * np.exp(-k * 6) * 0.25
    thump = np.sin(2 * np.pi * (70 - 30 * k) * k) * np.exp(-k * 7) * 0.6
    out[i:i + L] += crack + thump
    j = i + int(0.1 * SR); L2 = int(1.3 * SR); k2 = np.arange(L2) / SR
    out[j:j + L2] += 0.12 * noise(3)[:L2] * (np.random.default_rng(9).random(L2) > 0.985) * np.exp(-k2 * 2.5) * 4
    out *= np.clip((DUR - t) / 0.4, 0, 1)
    out = out / np.max(np.abs(out)); out = np.tanh(out * 3) / np.tanh(3) * 0.75
    st = np.stack([out, out * 0.97], 1)
    with wave.open(str(HERE / "photoreal/sound.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype("<i2").tobytes())

if __name__ == "__main__":
    sound(); main()
