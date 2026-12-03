"""見せ場3（無料・既存素材のみ）: 別の接写で、画面中央の一滴が雷に変わり、透明な容器に収まる。
背景 photoreal/end2.png（Runway 生成済みの静止画、1080×1920 等倍で使用＝拡大なし）。
しずく・雷・ガラス容器・光・音は手続き的に合成。出力 out/scene3.mp4"""
import subprocess, pathlib, wave, numpy as np
from PIL import Image, ImageDraw, ImageFilter
HERE = pathlib.Path(__file__).parent; OUT = HERE / "out/scene3.mp4"
W, H, FPS, SR = 1080, 1920, 24, 48000
DUR = 4.6
SHIFT_X, SHIFT_Y = -48, -600          # 画像を上・左へずらし、管の先を中央上に
AX, AY = 588 + SHIFT_X, 1412 + SHIFT_Y  # しずくの付け根（ずらした後）= (540, 812)
CX, HY = 540, 975                      # 変化が起きる画面中央
JX, JTOP, JBOT, JR = 540, 1280, 1730, 150
T_DET, T_HOV, T_TR, T_TR_END, T_IN = 0.75, 1.1, 1.35, 2.45, 3.2
def ease(k): k = min(max(k, 0), 1); return k * k * (3 - 2 * k)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

def background():
    src = np.asarray(Image.open(HERE / "photoreal/end2.png").convert("RGB"), np.float32).copy()
    # 元のしずく（円盤状の部分）を、右隣の暗い背景で埋める
    m = np.zeros((H, W), np.float32); Y, X = np.mgrid[0:H, 0:W]
    m[((X - 595) / 80) ** 2 + ((Y - 1500) / 140) ** 2 < 1] = 1
    m[(abs(X - 590) < 20) & (Y > 1405) & (Y < 1640)] = 1
    m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(10)), np.float32)[..., None] / 255
    patch = np.roll(src, -170, axis=1)
    src = src * (1 - m) + patch * m
    # ずらして、下の空いた部分は下端を反転・ぼかして暗く延ばす
    out = np.zeros_like(src)
    sh = src[-SHIFT_Y:, :]
    out[: H + SHIFT_Y] = sh
    ext = sh[::-1][: -SHIFT_Y]
    ext = np.asarray(Image.fromarray(ext.astype(np.uint8)).filter(ImageFilter.GaussianBlur(28)), np.float32)
    g = np.linspace(0.75, 0.35, -SHIFT_Y)[:, None, None]
    out[H + SHIFT_Y:] = ext * g
    # 継ぎ目をなじませる
    seam = H + SHIFT_Y; b = 60
    blur = np.asarray(Image.fromarray(out.astype(np.uint8)).filter(ImageFilter.GaussianBlur(14)), np.float32)
    w_ = np.clip(1 - abs(np.arange(H) - seam) / b, 0, 1)[:, None, None]
    out = out * (1 - w_) + blur * w_
    out = np.roll(out, SHIFT_X, axis=1)
    out[:, SHIFT_X:] = out[:, SHIFT_X - 1:SHIFT_X][:, :1] * 0 + np.asarray(out[:, 2 * SHIFT_X:SHIFT_X][:, ::-1])
    return out

def droplet(f, cx, cy, rx, ry, neck, glow, alpha=1.0):
    x0, x1 = max(int(cx - 3 * rx), 0), min(int(cx + 3 * rx), W); y0, y1 = max(int(cy - 3 * ry), 0), min(int(cy + 3 * ry), H)
    Y, X = np.mgrid[y0:y1, x0:x1].astype(np.float32); u = (X - cx) / rx; v = (Y - cy) / ry
    v = np.where(v < 0, v * (1 + 0.45 * neck), v)
    d = np.sqrt(u * u + v * v); inside = d < 1
    sx = np.clip(cx - u * rx * 4, 0, W - 1).astype(int); sy = np.clip(cy - v * ry * 4 - 260, 0, H - 1).astype(int)
    col = f[sy, sx] * 1.1 + 16
    rim = np.clip((d - 0.72) / 0.28, 0, 1)[..., None]
    warm = np.clip(u, 0, 1)[..., None]                            # 画面右上の暖色ランプ側
    rimcol = warm * np.array([255, 190, 115]) + (1 - warm) * np.array([150, 200, 255])
    col = col * (1 - 0.75 * rim) + rimcol * 0.75 * rim
    hl = np.exp(-(((u - 0.3) / 0.16) ** 2 + ((v + 0.45) / 0.12) ** 2))[..., None] * 255
    col = np.clip(col + hl, 0, 255)
    a = (np.clip((1 - d) * rx / 1.5, 0, 1) * inside)[..., None] * alpha
    f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - a) + col * a
    if glow > 0:
        halo = (np.exp(-((d - 1) / 0.8) ** 2 * 2.5) * np.clip((3 - d), 0, 1))[..., None] * (~inside)[..., None]
        f[y0:y1, x0:x1] += halo * np.array([70, 110, 190]) * glow * 0.5 * alpha

# 雷の形（主幹＋小枝）を一度だけ決め、変化の途中も同じ形へ向かう
R0 = np.random.default_rng(42)
def make_bolt():
    n = 11; ys = np.linspace(-1, 1, n); xs = np.cumsum(R0.normal(0, 0.16, n)); xs -= np.linspace(xs[0], xs[-1], n) * 0 + xs.mean()
    xs[0] = xs[-1] = 0; xs[1:-1] += np.where(np.arange(1, n - 1) % 2, 0.18, -0.18)
    trunk = np.stack([xs * 0.5, ys], 1)
    branches = []
    for i, side in ((3, 1), (6, -1), (8, 1)):
        p = trunk[i]; pts = [p]
        for j in range(3): pts.append(pts[-1] + np.array([side * 0.13, 0.11]) + R0.normal(0, 0.03, 2))
        branches.append((i, np.array(pts)))
    return trunk, branches
TRUNK, BRANCHES = make_bolt()

def draw_bolt(f, cx, cy, half, k_shape, grow_br, inten, seed, width=3):
    """k_shape: 0=まっすぐな光の筋, 1=雷の形。half: 半分の長さ(px)。"""
    r = np.random.default_rng(seed)
    straight = np.stack([np.zeros(len(TRUNK)), TRUNK[:, 1]], 1)
    pts = (straight * (1 - k_shape) + TRUNK * k_shape) * half
    pts[1:-1] += r.normal(0, 2.2 * k_shape, (len(pts) - 2, 2))
    pts += [cx, cy]
    m = Image.new("L", (W, H)); d = ImageDraw.Draw(m)
    d.line([tuple(p) for p in pts], fill=255, width=width, joint="curve")
    if grow_br > 0:
        for i, br in BRANCHES:
            nb = br * half + [cx, cy]; nb[0] = pts[i]
            seg = max(2, int(round(len(nb) * grow_br)))
            d.line([tuple(p + r.normal(0, 1.5, 2)) for p in nb[:seg]], fill=200, width=max(1, width - 1))
    core = np.asarray(m, np.float32)[..., None] / 255
    g1 = np.asarray(m.filter(ImageFilter.GaussianBlur(5)), np.float32)[..., None] / 255
    g2 = np.asarray(m.filter(ImageFilter.GaussianBlur(20)), np.float32)[..., None] / 255
    f += (core * np.array([255, 255, 255]) * 1.2 + g1 * np.array([140, 190, 255]) * 2.0 + g2 * np.array([70, 120, 255]) * 2.2) * inten

def light(f, cx, cy, amount, radius=380):
    """近くの濡れた金属・ガラスの明るい部分だけが光を受ける（画面全体は飛ばさない）。"""
    lum = f.mean(axis=2, keepdims=True) / 255
    fall = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * radius ** 2)))[..., None]
    f += amount * fall * (180 * lum ** 1.5 + 18) * np.array([0.65, 0.82, 1.0])

def jar(f, base, glow_y, glow):
    """透明なガラス瓶（開いた口）。厚みのある壁・端ほど強い屈折・映り込み・厚い底。"""
    x0, x1 = JX - JR - 12, JX + JR + 13; ery = JR * 0.2; TH = 11 / JR
    Y, X = np.mgrid[JTOP - 40:JBOT + 50, x0:x1].astype(np.float32); u = (X - JX) / JR
    au = np.clip(abs(u), 0, 1)
    body = (abs(u) < 1) & (Y > JTOP) & (Y < JBOT + ery * np.sqrt(np.clip(1 - u * u, 0, 1)))
    # 屈折: 中央はわずかに拡大、端に近いほど内側へ大きく曲がる（円柱レンズ）
    bend = u * (0.86 - 0.5 * au ** 3)
    sx = np.clip(JX + bend * JR, 0, W - 1).astype(int); sy = np.clip(Y + 6 + 14 * au ** 2, 0, H - 1).astype(int)
    refr = base[sy, sx] * np.array([0.88, 0.96, 1.04]) + 4
    wall = np.clip((au - (1 - TH)) / TH, 0, 1)                  # 壁の厚みの部分
    fres = au ** 5
    g = np.clip(glow, 0, 3)
    inner = np.exp(-(((X - JX) / (JR * 0.8)) ** 2 + ((Y - glow_y) / 170) ** 2))[..., None]
    col = refr * (1 - 0.45 * wall[..., None]) + (wall * 0.55 + fres * 0.6)[..., None] * (np.array([105, 140, 170]) + g * np.array([90, 140, 255]))
    col += inner * g * np.array([22, 42, 105])
    yrel = (Y - JTOP) / (JBOT - JTOP)
    st1 = (np.exp(-((u + 0.6) / 0.06) ** 2) * (0.9 - 0.6 * yrel))[..., None] * np.array([90, 105, 120])
    st1b = (np.exp(-((u + 0.45) / 0.015) ** 2) * (1 - yrel))[..., None] * 60
    lamp = np.exp(-(((u - 0.62) / 0.08) ** 2 + ((yrel - 0.18) / 0.12) ** 2))[..., None] * np.array([230, 170, 100])  # 暖色ランプ
    st2 = np.exp(-((u - 0.82) / 0.02) ** 2)[..., None] * np.array([120, 110, 100]) * (1 - 0.5 * yrel)[..., None]
    col = col + st1 + st1b + lamp * 0.8 + st2
    # 厚い底（明るい屈折の帯）
    bot = np.clip(1 - abs(Y - (JBOT - 6)) / 16, 0, 1) * (abs(u) < 0.98)
    col += bot[..., None] * (np.array([70, 95, 120]) + g * np.array([60, 110, 230]))
    a = body[..., None].astype(np.float32)
    sub = f[JTOP - 40:JBOT + 50, x0:x1]
    f[JTOP - 40:JBOT + 50, x0:x1] = sub * (1 - a) + col * a
    # 口の縁（外と内の2重）・底の縁
    m = Image.new("L", (W, H)); d = ImageDraw.Draw(m)
    d.arc([JX - JR, JTOP - ery, JX + JR, JTOP + ery], 0, 180, fill=240, width=3)
    d.arc([JX - JR, JTOP - ery, JX + JR, JTOP + ery], 180, 360, fill=150, width=2)
    d.ellipse([JX - JR + 10, JTOP - ery + 3, JX + JR - 10, JTOP + ery - 3], outline=95, width=2)
    d.arc([JX - JR, JBOT - ery, JX + JR, JBOT + ery], 0, 180, fill=150, width=3)
    rim = np.asarray(m.filter(ImageFilter.GaussianBlur(1.0)), np.float32)[..., None] / 255
    f += rim * (np.array([175, 195, 210]) * 0.75 + g * np.array([60, 110, 255]))
    sh = np.exp(-(((xx - JX) / (JR * 1.4)) ** 2 + ((yy - JBOT - 22) / 22) ** 2))[..., None]
    f *= 1 - 0.45 * sh
    if g > 0:  # 置かれた面への青い照り返し
        f += np.exp(-(((xx - JX) / (JR * 1.6)) ** 2 + ((yy - JBOT - 30) / 40) ** 2))[..., None] * g * np.array([10, 25, 70])

def sparks(f, t0, t, cx, cy, n, seed, spread, life):
    e = t - t0
    if not (0 <= e < life): return
    r = np.random.default_rng(seed)
    for _ in range(n):
        ang = r.uniform(0, 2 * np.pi); sp = r.uniform(0.4, 1) * spread
        px = cx + np.cos(ang) * sp * e / life * 1.0; py = cy + np.sin(ang) * sp * e / life + 300 * e * e
        a = (1 - e / life) * r.uniform(0.4, 1); xi, yi = int(px), int(py)
        if 4 < xi < W - 5 and 4 < yi < H - 5:
            f[yi - 2:yi + 3, xi - 2:xi + 3] += a * np.array([170, 210, 255])

def render():
    base = background(); n = int(DUR * FPS); rng = np.random.default_rng(1)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-i", str(HERE / "photoreal/sound_s3.wav"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                          "-crf", "20", "-preset", "slow", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(OUT)],
                         stdin=subprocess.PIPE)
    for i in range(n):
        t = i / FPS; f = base.copy()
        jar_glow, glow_y = 0.0, (JTOP + JBOT) / 2
        # 雷の位置・形
        if t >= T_TR:
            k = ease((t - T_TR) / (T_TR_END - T_TR))
            if t < T_TR_END:
                bx, by, half, inten = CX, HY, 30 + 120 * k, 0.5 + 0.6 * k
            else:
                q = ease((t - T_TR_END) / (T_IN - T_TR_END))
                bx, by, half, inten = CX, HY + (1530 - HY) * q, 150 - 55 * q, 1.1
                glow_y = by
            if t >= T_TR_END + 0.35: jar_glow = min((t - T_TR_END - 0.35) / 0.3, 1) * (0.9 + 0.25 * np.sin(t * 47))
        jar(f, base, glow_y, jar_glow)
        if t < T_DET:   # 付け根でふくらむ
            g = t / T_DET; r = 14 + 30 * g ** 0.8
            droplet(f, AX, AY + r * 1.05, r, r * 1.15, 1 - 0.4 * g, glow=0.15 + 0.4 * g)
            draw_bolt(f, AX, AY + r * 1.05, r * 0.35, 0, 0, 0.12 + 0.25 * g, i, width=2)
        elif t < T_TR:  # 離れて、中央で止まる
            q = ease((t - T_DET) / (T_HOV - T_DET)); cy = AY + 46 + (HY - AY - 46) * q
            bob = 4 * np.sin((t - T_HOV) * 18) * np.exp(-max(t - T_HOV, 0) * 4) if t > T_HOV else 0
            r = 46; droplet(f, CX, cy + bob, r * (1 - 0.05 * q), r * (1.15 + 0.1 * np.sin(t * 30) * (1 - q)), 0, glow=0.6 + 0.6 * q)
            draw_bolt(f, CX, cy + bob, r * 0.42, 0, 0, 0.4 + 0.5 * q, i, width=2)
            light(f, CX, cy, 0.15 + 0.25 * q)
        elif t < T_TR_END:  # 形が変わる: 水の殻が縦に伸びて薄れ、中の光の筋が雷の形へ
            k = ease((t - T_TR) / (T_TR_END - T_TR))
            alpha = 1 - ease((k - 0.35) / 0.45)
            if alpha > 0.01:
                droplet(f, CX, HY, 46 * (1 - 0.45 * k), 46 * (1.2 + 1.6 * k), 0, glow=1.0, alpha=alpha)
            draw_bolt(f, CX, HY, 30 + 120 * k, k, ease((k - 0.45) / 0.5), 0.6 + 0.6 * k, i, width=3)
            light(f, CX, HY, 0.4 + 0.5 * k)
            sparks(f, T_TR + 0.55, t, CX, HY, 16, 7, 220, 0.6)   # 殻がはじけて水の粒が散る
        else:           # 容器へ降りて収まる
            q = ease((t - T_TR_END) / (T_IN - T_TR_END)); by = HY + (1530 - HY) * q; half = 150 - 55 * q
            fl = 1.0 + 0.15 * np.sin(t * 61)
            draw_bolt(f, CX, by, half, 1, 1, 1.0 * fl, i % 3 + 100 if t > T_IN else i, width=3)
            light(f, CX, by, 0.8 * fl, 420)
            sparks(f, T_TR_END + 0.38, t, CX, JTOP, 10, 8, 120, 0.5)  # 口を通るときの火花
        f += rng.normal(0, 3, (H, W, 1))
        p.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close(); p.wait()

def sound():
    n = int(DUR * SR); t = np.arange(n) / SR; out = np.zeros(n)
    def noise(s, L=n): return np.random.default_rng(s).normal(0, 1, L)
    out += 0.04 * (np.sin(2 * np.pi * 50 * t) + 0.5 * np.sin(2 * np.pi * 100 * t)) * np.clip(t / 0.3, 0, 1)
    def plip(tt, f0, amp, dec=35):
        i = int(tt * SR); L = int(0.2 * SR); k = np.arange(L) / SR
        out[i:i + L] += amp * np.sin(2 * np.pi * (f0 + 2500 * k) * k) * np.exp(-k * dec)
    plip(T_DET, 620, 0.5)
    # 中央で止まる間: 細く上がる音
    k = np.clip((t - T_DET) / (T_TR - T_DET), 0, 1); on = (t > T_DET) & (t < T_TR_END)
    out += on * 0.05 * np.sin(2 * np.pi * (1500 + 1500 * k) * t)
    # 形が変わる間: ぱちぱちが密になり、最後に「ぱりっ」
    rr = np.random.default_rng(3)
    for tt in np.sort(rr.uniform(T_TR, T_TR_END, 70) ** 1):
        dens = (tt - T_TR) / (T_TR_END - T_TR)
        if rr.random() > 0.3 + 0.7 * dens: continue
        i = int(tt * SR); L = int(0.012 * SR); out[i:i + L] += rr.normal(0, 0.35 + 0.4 * dens, L) * np.exp(-np.arange(L) / SR * 300)
    i = int((T_TR + 0.55) * SR); L = int(0.5 * SR); kk = np.arange(L) / SR
    out[i:i + L] += noise(5, L) * np.exp(-kk * 30) * 0.8 + np.sin(2 * np.pi * (90 - 40 * kk) * kk) * np.exp(-kk * 9) * 0.5
    # 瓶の口を通る「ちん」
    for f0, a in ((2650, 0.25), (4100, 0.12), (6200, 0.06)):
        i = int((T_TR_END + 0.38) * SR); L = int(1.2 * SR); kk = np.arange(L) / SR
        out[i:i + L] += a * np.sin(2 * np.pi * f0 * kk) * np.exp(-kk * 4)
    # 瓶の中のじーという持続音
    on = t > T_IN - 0.3
    buzz = np.sign(np.sin(2 * np.pi * 120 * t)) * 0.03 + noise(9) * (np.random.default_rng(4).random(n) > 0.995) * 0.3
    out += on * buzz * np.clip((t - T_IN + 0.3) / 0.3, 0, 1)
    out *= np.clip((DUR - t) / 0.35, 0, 1)
    out = out / np.max(np.abs(out)); out = np.tanh(out * 2.2) / np.tanh(2.2) * 0.68
    st = np.stack([out, out * 0.97], 1)
    with wave.open(str(HERE / "photoreal/sound_s3.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype("<i2").tobytes())

if __name__ == "__main__":
    sound(); render()
