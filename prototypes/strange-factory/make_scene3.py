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
    behind = f[np.clip((Y + v * ry * 0.25).astype(int), 0, H - 1), np.clip((X - u * rx * 0.25).astype(int), 0, W - 1)]
    col = behind * 0.55 + f[sy, sx] * 0.5 + 6                     # 向こうが透けて見える＋逆さの映り込み
    rim = np.clip((d - 0.8) / 0.2, 0, 1)[..., None] ** 1.5
    warm = np.clip(u, 0, 1)[..., None]                            # 画面右上の暖色ランプ側
    rimcol = warm * np.array([255, 190, 115]) + (1 - warm) * np.array([150, 200, 255])
    col = col * (1 - 0.3 * rim) + rimcol * 0.22 * rim + col * 0.0
    hl = np.exp(-(((u - 0.3) / 0.13) ** 2 + ((v + 0.48) / 0.09) ** 2))[..., None] * 200 + np.exp(-(((u + 0.35) / 0.25) ** 2 + ((v - 0.55) / 0.12) ** 2))[..., None] * 35
    col = np.clip(col + hl, 0, 255)
    a = (np.clip((1 - d) * rx / 3.5, 0, 1) * inside)[..., None] * alpha * 0.92
    f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - a) + col * a
    if glow > 0:
        halo = (np.exp(-((d - 1) / 0.5) ** 2 * 2.5) * np.clip((3 - d), 0, 1))[..., None] * (~inside)[..., None]
        f[y0:y1, x0:x1] += halo * np.array([60, 80, 110]) * glow * 0.12 * alpha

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
FINE = []   # 主幹・枝から出る細い枝（毎コマ一部だけ光る）
for _i in range(1, len(TRUNK) - 1):
    for _ in range(3):
        a0 = R0.uniform(-1.4, 1.4); L = R0.uniform(0.08, 0.2); pts = [np.zeros(2)]
        for _s in range(4): a0 += R0.normal(0, 0.5); pts.append(pts[-1] + L / 4 * np.array([np.sin(a0), np.cos(a0) * 0.8]))
        FINE.append((_i, np.array(pts)))
def flicker(i):
    r = np.random.default_rng(1000 + i); x = r.random()
    return 0.35 if x < 0.12 else (1.45 if x > 0.9 else r.uniform(0.75, 1.1))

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
    if k_shape > 0.5:
        for i, br in FINE:
            if r.random() < 0.6 * min((k_shape - 0.5) * 2, 1):
                nb = br * half + pts[i]; d.line([tuple(p + r.normal(0, 0.8, 2)) for p in nb], fill=210, width=1)
        m = m.filter(ImageFilter.GaussianBlur(0.6))
    core = np.asarray(m, np.float32)[..., None] / 255
    g1 = np.asarray(m.filter(ImageFilter.GaussianBlur(5)), np.float32)[..., None] / 255
    g2 = np.asarray(m.filter(ImageFilter.GaussianBlur(20)), np.float32)[..., None] / 255
    f += (core * np.array([255, 255, 255]) * 1.2 + g1 * np.array([140, 190, 255]) * 2.0 + g2 * np.array([70, 120, 255]) * 1.6) * inten

def light(f, cx, cy, amount, radius=380):
    """近くの濡れた金属・ガラスの明るい部分だけが光を受ける（画面全体は飛ばさない）。"""
    lum = f.mean(axis=2, keepdims=True) / 255
    fall = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * radius ** 2)))[..., None]
    f += amount * fall * (180 * lum ** 1.5 + 18) * np.array([0.65, 0.82, 1.0])

def jar(f, base, bpos, bint):
    """透明なガラス瓶。縁は背景程度に控えめ、反射光は雷に近い部分だけ。戻り値は瓶の範囲（ぼかし用）。"""
    x0, x1 = JX - JR - 12, JX + JR + 13; ery = JR * 0.2; TH = 11 / JR
    ys0, ys1 = JTOP - 40, JBOT + 50
    Y, X = np.mgrid[ys0:ys1, x0:x1].astype(np.float32); u = (X - JX) / JR
    au = np.clip(abs(u), 0, 1)
    body = (abs(u) < 1) & (Y > JTOP) & (Y < JBOT + ery * np.sqrt(np.clip(1 - u * u, 0, 1)))
    bend = u * (0.86 - 0.5 * au ** 3)
    sx = np.clip(JX + bend * JR, 0, W - 1).astype(int); sy = np.clip(Y + 6 + 14 * au ** 2, 0, H - 1).astype(int)
    refr = base[sy, sx] * np.array([0.9, 0.96, 1.0]) + 2
    wall = np.clip((au - (1 - TH)) / TH, 0, 1); fres = au ** 5
    # 雷に近いほど強い反射（ガラスの壁・縁・底）
    if bpos is not None and bint > 0:
        near = bint * np.exp(-((Y - bpos[1]) / 115) ** 2) * np.exp(-((X - bpos[0]) / 320) ** 2)
    else:
        near = np.zeros_like(X)
    nb = near[..., None]
    col = refr * (1 - 0.3 * wall[..., None]) + (wall * 0.3 + fres * 0.35)[..., None] * np.array([70, 85, 100])
    col += (wall * 1.0 + fres * 0.8)[..., None] * nb * np.array([90, 140, 255])
    col += nb * 0.25 * np.array([25, 45, 110])                       # 中の空気がうっすら照らされる
    yrel = (Y - JTOP) / (JBOT - JTOP)
    st1 = (np.exp(-((u + 0.6) / 0.07) ** 2) * (0.6 - 0.45 * yrel))[..., None] * np.array([70, 80, 90])
    lamp = np.exp(-(((u - 0.62) / 0.09) ** 2 + ((yrel - 0.18) / 0.13) ** 2))[..., None] * np.array([200, 150, 90])
    col = col + st1 + lamp * 0.6
    bot = np.clip(1 - abs(Y - (JBOT - 6)) / 16, 0, 1) * (abs(u) < 0.98)
    col += bot[..., None] * (np.array([30, 40, 50]) + nb * np.array([60, 110, 230]) * 1.2)
    a = body[..., None].astype(np.float32)
    f[ys0:ys1, x0:x1] = f[ys0:ys1, x0:x1] * (1 - a) + col * a
    # 縁: 均一な白線ではなく、ランプ側と雷の近くだけ見える
    m = Image.new("L", (W, H)); d = ImageDraw.Draw(m)
    d.arc([JX - JR, JTOP - ery, JX + JR, JTOP + ery], 0, 180, fill=255, width=3)
    d.arc([JX - JR, JTOP - ery, JX + JR, JTOP + ery], 180, 360, fill=170, width=2)
    d.ellipse([JX - JR + 10, JTOP - ery + 3, JX + JR - 10, JTOP + ery - 3], outline=110, width=2)
    d.arc([JX - JR, JBOT - ery, JX + JR, JBOT + ery], 0, 180, fill=200, width=3)
    rim = np.asarray(m.filter(ImageFilter.GaussianBlur(1.6)), np.float32)[ys0:ys1, x0:x1, None] / 255
    side = 0.18 + 0.25 * np.clip(u, 0, 1)[..., None]                 # 右上の暖色ランプ側だけ少し明るい
    f[ys0:ys1, x0:x1] += rim * (side * np.array([170, 175, 175]) + nb * np.array([110, 160, 255]) * 0.9)
    # 接地影: 底のすぐ下の濃い線＋広い柔らかい影
    c1 = np.exp(-(((xx - JX) / (JR * 1.02)) ** 8 + ((yy - JBOT - ery * 0.6) / 7) ** 2))[..., None]
    c2 = np.exp(-(((xx - JX - 25) / (JR * 1.7)) ** 2 + ((yy - JBOT - 18) / 34) ** 2))[..., None]
    f *= (1 - 0.75 * c1) * (1 - 0.5 * c2)
    if bpos is not None and bint > 0:  # 置かれた面への照り返し（雷が中にあるとき）
        inside = np.clip((bpos[1] - JTOP) / 150, 0, 1)
        f += np.exp(-(((xx - JX) / (JR * 1.5)) ** 2 + ((yy - JBOT - 28) / 30) ** 2))[..., None] * bint * inside * np.array([8, 20, 60])
    mask = np.zeros((H, W), np.float32); mask[ys0:ys1, x0:x1] = np.maximum(body, rim[..., 0] > 0.05)
    return mask

def soften(f, mask, radius=1.5):
    """瓶の部分を背景のぼけに合わせる。"""
    y0, y1 = JTOP - 60, JBOT + 70; x0, x1 = JX - JR - 30, JX + JR + 31
    sub = np.clip(f[y0:y1, x0:x1], 0, 255).astype(np.uint8)
    bl = np.asarray(Image.fromarray(sub).filter(ImageFilter.GaussianBlur(radius)), np.float32)
    mk = np.asarray(Image.fromarray((mask[y0:y1, x0:x1] * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3)), np.float32)[..., None] / 255
    f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - mk) + bl * mk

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
        fl = flicker(i)
        bpos, bint = None, 0.0
        if t >= T_TR:
            k = ease((t - T_TR) / (T_TR_END - T_TR))
            if t < T_TR_END:
                bpos, bint = (CX, HY), (0.3 + 0.5 * k) * fl
            else:
                q = ease((t - T_TR_END) / (T_IN - T_TR_END))
                bpos, bint = (CX, HY + (1530 - HY) * q), 1.0 * fl
        elif t >= T_DET:
            bpos, bint = (CX, HY), 0.15
        jmask = jar(f, base, bpos, bint)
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
            draw_bolt(f, CX, HY, 30 + 120 * k, k, ease((k - 0.45) / 0.5), (0.6 + 0.6 * k) * (1 + (fl - 1) * k), i, width=3)
            light(f, CX, HY, 0.4 + 0.5 * k)
            sparks(f, T_TR + 0.55, t, CX, HY, 16, 7, 220, 0.6)   # 殻がはじけて水の粒が散る
        else:           # 容器へ降りて収まる
            q = ease((t - T_TR_END) / (T_IN - T_TR_END)); by = HY + (1530 - HY) * q; half = 150 - 55 * q
            draw_bolt(f, CX, by, half, 1, 1, 1.0 * fl, i, width=3)
            light(f, CX, by, 0.8 * fl, 420)
            sparks(f, T_TR_END + 0.38, t, CX, JTOP, 10, 8, 120, 0.5)  # 口を通るときの火花
        soften(f, jmask)
        # 粒状感: 背景と合わせて全体に（輝度＋わずかな色の粒）
        f += rng.normal(0, 3.5, (H, W, 1)) + rng.normal(0, 1.2, (H, W, 3))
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
