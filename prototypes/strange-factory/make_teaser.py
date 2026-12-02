"""へんな工場（仮） 第1作の見せ場の試作（約13秒・縦 1080x1920）。図形の合成アニメと自作の合成音だけ（外部素材・課金なし）。

使い方: python3 prototypes/strange-factory/make_teaser.py [出力先.mp4]
必要: Pillow・numpy・ffmpeg（この試作だけ。storyengine 本体は標準ライブラリのみのまま）
"""
from __future__ import annotations

import math
import random
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H, FPS, DUR = 1080, 1920, 30, 13.0
S = 2                                   # 2倍で描いて縮める（ふちをなめらかに）
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "out" / "teaser.mp4"
RNG = random.Random(7)

WALL_TOP, WALL_BOT = (34, 66, 78), (16, 33, 40)
MACHINE, TRIM, STEEL, DARK = (232, 220, 192), (200, 120, 62), (154, 167, 174), (40, 52, 58)
GLASS, SPARK = (191, 227, 239), (255, 216, 74)
DIRTY, CLEAN = (143, 145, 139), (246, 247, 251)

WASH_C, WASH_R, PORT_R = (540, 470), 250, 150     # 洗濯機（ドラムの中心・外側・丸窓）
ROLL_L, ROLL_R, ROLL_Y, ROLL_RAD = 428, 652, 1070, 108
JAR_C = (540, 1620)
LAMP = (880, 1395)


# ---------------- 補助 ----------------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def seg(t, a, b):
    return clamp((t - a) / (b - a))


def ease(x):
    return x * x * (3 - 2 * x)


def ease_out_back(x, k=1.7):
    x -= 1
    return 1 + (k + 1) * x ** 3 + k * x ** 2


def lerp(a, b, x):
    return a + (b - a) * x


def mix(c1, c2, x):
    return tuple(int(lerp(a, b, x)) for a, b in zip(c1, c2))


def P(*v):
    return [int(round(x * S)) for x in v]


def ell(d, cx, cy, rx, ry, **kw):
    d.ellipse(P(cx - rx, cy - ry, cx + rx, cy + ry), **kw)


# ---------------- 背景（1回だけ描く） ----------------
def background() -> Image.Image:
    img = Image.new("RGB", (W * S, H * S))
    d = ImageDraw.Draw(img)
    for y in range(H * S):
        d.line([(0, y), (W * S, y)], fill=mix(WALL_TOP, WALL_BOT, y / (H * S)))
    # 壁のパネルと鋲
    for y in range(0, H, 240):
        d.line(P(0, y, W, y), fill=(28, 55, 64), width=2 * S)
        for x in range(30, W, 120):
            ell(d, x, y + 14, 4, 4, fill=(48, 80, 90))
    # 天井の管（雲の入口）
    d.rounded_rectangle(P(-20, 60, 300, 150), radius=40 * S, fill=STEEL)
    d.rounded_rectangle(P(240, 40, 330, 170), radius=20 * S, fill=(120, 132, 138))
    d.rectangle(P(-20, 96, 240, 110), fill=(176, 188, 194))
    # 床とコンベア
    d.rectangle(P(0, 1700, W, H), fill=(22, 30, 34))
    d.rounded_rectangle(P(40, 1690, W - 40, 1740), radius=25 * S, fill=(60, 68, 72))
    for x in (90, W - 90):
        ell(d, x, 1715, 30, 30, fill=STEEL)
    # バケツ（しずくの受け）
    for bx in (215, 865):
        d.polygon(P(bx - 70, 1260, bx + 70, 1260, bx + 55, 1390, bx - 55, 1390), fill=(84, 112, 128))
        d.rectangle(P(bx - 76, 1252, bx + 76, 1268), fill=(110, 140, 156))
    # ローラーの台
    d.rounded_rectangle(P(290, 990, 790, 1150), radius=30 * S, fill=(70, 84, 90))
    # 完成ランプの台
    d.rounded_rectangle(P(LAMP[0] - 50, LAMP[1] - 10, LAMP[0] + 50, LAMP[1] + 160), radius=12 * S, fill=(60, 68, 72))
    return img


# ---------------- 部品 ----------------
CLOUD_PUFFS = [(0, 0, 1.0), (-0.78, 0.18, 0.72), (0.78, 0.18, 0.72), (-0.38, -0.46, 0.78),
               (0.42, -0.4, 0.66), (-1.2, 0.38, 0.46), (1.2, 0.38, 0.46), (0, 0.42, 0.8)]


def cloud(r, color, sx=1.0, sy=1.0, spots=0.0, face=0.0, blink=False) -> Image.Image:
    """雲（丸の集まり）。sx・sy で押しつぶし・伸び。spots は汚れ、face は目（うれしさ）。"""
    w, h = int(3.2 * r * sx * S) + 8, int(2.6 * r * sy * S) + 8
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = w / 2 / S, h / 2 / S
    shade = mix(color, (90, 100, 120), 0.35)
    for ox, oy, k in CLOUD_PUFFS:   # 影（下側）
        ell(d, cx + ox * r * sx, cy + (oy + 0.12) * r * sy, k * r * sx, k * r * sy, fill=shade + (255,))
    for ox, oy, k in CLOUD_PUFFS:
        ell(d, cx + ox * r * sx, cy + oy * r * sy, k * r * sx * 0.94, k * r * sy * 0.9, fill=color + (255,))
    if spots > 0:
        rs = random.Random(3)
        for _ in range(9):
            a, rr = rs.uniform(0, 6.28), rs.uniform(0.1, 0.8)
            ell(d, cx + math.cos(a) * rr * r * sx, cy + math.sin(a) * rr * r * sy * 0.6,
                r * 0.13 * sx, r * 0.1 * sy, fill=mix(color, (70, 70, 62), spots) + (255,))
    if face > 0 and sx > 0.5:
        ey = cy + 0.05 * r * sy
        for ex in (-0.28, 0.28):
            if blink:
                d.line(P(cx + ex * r * sx - 6, ey, cx + ex * r * sx + 6, ey), fill=(50, 50, 60, int(255 * face)), width=3 * S)
            else:
                ell(d, cx + ex * r * sx, ey, 5, 7, fill=(50, 50, 60, int(255 * face)))
    return im.filter(ImageFilter.GaussianBlur(0.8 * S))


def paste(frame, im, cx, cy, mask=None):
    x, y = int(cx * S - im.width / 2), int(cy * S - im.height / 2)
    if mask is None:
        frame.alpha_composite(im, (max(x, 0), max(y, 0)), (max(-x, 0), max(-y, 0)))
    else:
        layer = Image.new("RGBA", frame.size, (0, 0, 0, 0))
        layer.alpha_composite(im, (max(x, 0), max(y, 0)), (max(-x, 0), max(-y, 0)))
        frame.paste(layer, (0, 0), Image.composite(layer, Image.new("RGBA", frame.size), mask).split()[3])


def bolt(d, x, y, size, color, width=6):
    pts = [(0, 0), (-0.35, 0.45), (0.05, 0.45), (-0.3, 1.0), (0.45, 0.32), (0.05, 0.32), (0.3, 0)]
    d.polygon([tuple(P(x + px * size, y + py * size)) for px, py in pts], fill=color)


def glow(frame, cx, cy, r, color, alpha):
    if alpha <= 0:
        return
    g = Image.new("RGBA", (int(r * 2 * S), int(r * 2 * S)), (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse((0, 0, g.width, g.height), fill=color + (int(255 * alpha),))
    paste(frame, g.filter(ImageFilter.GaussianBlur(r * S * 0.35)), cx, cy)


# ---------------- 1コマ ----------------
def frame_at(t: float, bg: Image.Image) -> Image.Image:
    f = bg.convert("RGBA")
    d = ImageDraw.Draw(f, "RGBA")
    rng = random.Random(int(t * FPS))

    washing = seg(t, 2.3, 5.0)
    shake = (math.sin(t * 60) * 4 if 2.4 < t < 5.0 else 0)
    wx, wy = WASH_C[0] + shake, WASH_C[1]

    # メーター（右上）。洗い・絞りで針が上がる
    gx, gy = 900, 170
    ell(d, gx, gy, 70, 70, fill=MACHINE, outline=TRIM, width=6 * S)
    level = 0.15 + 0.6 * ease(washing) - 0.4 * seg(t, 5.0, 5.6) + 0.55 * seg(t, 6.2, 8.8) - 0.6 * seg(t, 9.4, 10.0)
    ang = math.radians(220 - 260 * clamp(level) + (math.sin(t * 40) * 3 if 2.4 < t < 8.8 else 0))
    d.line(P(gx, gy, gx + math.cos(ang) * 52, gy - math.sin(ang) * 52), fill=(180, 40, 30), width=5 * S)
    ell(d, gx, gy, 8, 8, fill=DARK)

    # 洗濯機
    d.rounded_rectangle(P(wx - 300, wy - 280, wx + 300, wy + 300), radius=60 * S, fill=MACHINE)
    d.rounded_rectangle(P(wx - 300, wy - 280, wx + 300, wy - 210), radius=40 * S, fill=TRIM)
    for i, lx in enumerate((wx - 220, wx - 170)):
        on = 2.3 < t < 5.0 and (int(t * 4) + i) % 2 == 0
        ell(d, lx, wy - 245, 12, 12, fill=(120, 230, 120) if on else (70, 90, 70))
    ell(d, wx, wy + 20, WASH_R, WASH_R, fill=(205, 195, 170))
    ell(d, wx, wy + 20, PORT_R + 22, PORT_R + 22, fill=STEEL)
    ell(d, wx, wy + 20, PORT_R, PORT_R, fill=(28, 60, 80))
    # 丸窓の中: 水・雲・泡（丸窓で切り抜く）
    mask = Image.new("L", f.size, 0)
    ImageDraw.Draw(mask).ellipse(P(wx - PORT_R + 4, wy + 20 - PORT_R + 4, wx + PORT_R - 4, wy + 20 + PORT_R - 4), fill=255)
    inner = Image.new("RGBA", f.size, (0, 0, 0, 0))
    di = ImageDraw.Draw(inner)
    water = 0.55 * seg(t, 1.9, 2.4) * (1 - seg(t, 4.8, 5.1))
    if water > 0:
        base = wy + 20 + PORT_R - water * 2 * PORT_R
        pts = [(wx - PORT_R + i * 10, base + math.sin(i * 0.5 + t * (14 if washing > 0 else 3)) * 14 * (1 if washing else 0.4))
               for i in range(int(2 * PORT_R / 10) + 2)]
        di.polygon([tuple(P(x, y)) for x, y in pts] + [tuple(P(wx + PORT_R, wy + 20 + PORT_R)), tuple(P(wx - PORT_R, wy + 20 + PORT_R))],
                   fill=(70, 150, 200, 210))
    if 2.0 <= t < 5.0:   # 窓の中で回る雲（灰色→白）
        a = (t - 2.3) * 9 * ease(washing) if t > 2.3 else 0
        clean = ease(seg(t, 2.8, 4.7))
        cr = 62 * ease(seg(t, 1.9, 2.3)) + 0.1
        c = cloud(cr, mix(DIRTY, CLEAN, clean), spots=1 - clean, sx=1.0, sy=0.85)
        c = c.rotate(-math.degrees(a), resample=Image.BICUBIC, expand=True)
        paste(inner, c, wx + math.cos(a) * 55 * washing, wy + 20 + math.sin(a) * 55 * washing)
    if 2.3 < t < 5.1:   # 泡
        for i in range(int(4 + 26 * washing)):
            k = (t * 0.6 + i * 0.137) % 1
            bx = wx + math.sin(i * 12.9 + t * 3) * PORT_R * 0.8
            by = wy + 20 + PORT_R - k * 2 * PORT_R
            r = 6 + (i % 4) * 4
            ell(di, bx, by, r, r, outline=(235, 245, 255, 200), width=2 * S)
    f.paste(inner, (0, 0), Image.composite(inner, Image.new("RGBA", f.size), mask).split()[3])
    ell(d, wx - 60, wy - 60, 40, 22, fill=(255, 255, 255, 60))   # ガラスの照り
    # 下のふた（取り出し口）
    hatch = ease(seg(t, 4.9, 5.2)) * (1 - ease(seg(t, 6.0, 6.3)))
    d.rounded_rectangle(P(wx - 90, wy + 290, wx + 90, wy + 320), radius=10 * S, fill=TRIM)
    hx = wx - 90
    d.polygon([tuple(P(hx, wy + 300)), tuple(P(hx + 180 * math.cos(hatch * 1.3), wy + 300 + 180 * math.sin(hatch * 1.3))),
               tuple(P(hx + 180 * math.cos(hatch * 1.3), wy + 318 + 180 * math.sin(hatch * 1.3))), tuple(P(hx, wy + 318))],
              fill=(150, 90, 50))

    # 搬入: 管から汚れた雲が出て、丸窓へ吸い込まれる
    if t < 2.3:
        x0, y0 = 300, 110
        p = ease(seg(t, 0.2, 1.6))
        wob = math.sin(t * 9) * 0.06
        r = 70 * ease_out_back(seg(t, 0.0, 0.6)) if t < 0.6 else 70
        suck = ease(seg(t, 1.6, 2.2))
        cx, cy = lerp(lerp(x0 + 40, 420, p), wx, suck), lerp(lerp(y0 + 30, 190, p), wy + 20, suck)
        r *= 1 - 0.7 * suck
        if r > 3:
            paste(f, cloud(r, DIRTY, sx=1 + wob + 0.3 * suck, sy=1 - wob - 0.3 * suck, spots=1), cx, cy)

    # 取り出し → ローラーで絞る → 下から出る
    if 5.0 <= t < 9.4:
        drop = ease_out_back(seg(t, 5.05, 5.6), 2.2)
        land = seg(t, 5.6, 5.9)
        pull = ease(seg(t, 6.2, 8.8))
        r = 82
        cx = 540
        cy = lerp(wy + 330, 880, drop) + 260 * pull
        sx = 1 + 0.25 * math.sin(land * math.pi) - 0.78 * pull
        sy = 1 - 0.25 * math.sin(land * math.pi) + 1.2 * pull * (1 - pull) * 1.6
        dark = 0.5 * pull
        col = mix(CLEAN, (120, 128, 150), dark)
        if t >= 8.8:   # 下に出て、小さく平たい雲に
            k = ease(seg(t, 8.8, 9.3))
            cy = lerp(1180, 1240, k)
            sx, sy, r = lerp(0.22, 1.1, k), lerp(1.4, 0.55, k), lerp(82, 55, k)
            col = mix((120, 128, 150), (105, 112, 132), k)
        paste(f, cloud(r, col, sx=max(sx, 0.18), sy=max(sy, 0.3)), cx, cy)
    # ローラー（雲の手前に描く＝間を通って見える）
    rot = (t - 6.2) * 6 if 6.2 < t < 8.9 else (0 if t < 6.2 else 2.7 * 6)
    for i, rx in enumerate((ROLL_L, ROLL_R)):
        ell(d, rx, ROLL_Y, ROLL_RAD, ROLL_RAD, fill=STEEL, outline=(110, 122, 128), width=4 * S)
        for k in range(6):
            a = rot * (1 if i == 0 else -1) + k * math.pi / 3
            d.line(P(rx, ROLL_Y, rx + math.cos(a) * (ROLL_RAD - 14), ROLL_Y + math.sin(a) * (ROLL_RAD - 14)), fill=(122, 134, 140), width=5 * S)
        ell(d, rx, ROLL_Y, 22, 22, fill=TRIM)
    # しずく（左右のバケツへ）と火花
    if 6.3 < t < 9.0:
        for i in range(14):
            k = (t * 1.4 + i / 14) % 1
            side = -1 if i % 2 else 1
            x = 540 + side * (40 + 300 * k)
            y = 1060 + 220 * k * k - 80 * math.sin(k * math.pi)
            ell(d, x, y, 7, 10, fill=(120, 190, 230, 230))
    level_water = seg(t, 6.3, 9.0)
    for bx in (215, 865):
        if level_water > 0:
            d.rectangle(P(bx - 58, 1380 - 100 * level_water, bx + 58, 1386), fill=(90, 170, 215))
    if 7.2 < t < 9.6:
        n = int(2 + 10 * seg(t, 7.2, 9.3))
        for i in range(n):
            if rng.random() < 0.55:
                sx_, sy_ = 540 + rng.uniform(-110, 110), (1060 if t < 8.8 else 1240) + rng.uniform(-90, 60)
                d.line(P(sx_, sy_, sx_ + rng.uniform(-14, 14), sy_ + rng.uniform(8, 22)), fill=SPARK, width=3 * S)

    if t >= 9.4:   # 小さな雲: ふるえる → 雷 → 白に戻って上へ帰る
        back = ease(seg(t, 11.0, 12.6))
        shiver = math.sin(t * 70) * 3 * (1 - seg(t, 9.9, 10.0)) if t < 10.0 else 0
        hop = abs(math.sin((t - 11.0) * 7)) * 18 * (1 - back) if t > 11.0 else 0
        col = mix((105, 112, 132), CLEAN, ease(seg(t, 10.0, 10.6)))
        cx, cy = 540 + shiver + 360 * back, 1240 - hop - 1250 * back * back
        paste(f, cloud(55, col, sx=1.1 + 0.15 * math.sin(t * 6) * back, sy=0.6 + 0.3 * ease(seg(t, 10.0, 10.6)),
                       face=seg(t, 10.3, 10.6), blink=10.9 < t < 11.0), cx, cy)

    # びん（ふたは雷が入ると閉まる）
    jx, jy = JAR_C[0] + 520 * ease(seg(t, 12.0, 13.0)) ** 2, JAR_C[1]
    jar_glow = 0.0
    if t > 10.75:
        jar_glow = 0.55 + 0.35 * math.sin((t - 10.75) * 7)
        glow(f, jx, jy, 190, SPARK, jar_glow * 0.55)
    d.rounded_rectangle(P(jx - 85, jy - 95, jx + 85, jy + 75), radius=34 * S, fill=GLASS + (150,), outline=(230, 245, 250), width=4 * S)
    if t > 10.75:
        bolt(d, jx - 4, jy - 52, 92, SPARK + (255,))
    lid = ease(seg(t, 10.75, 10.95))          # ふた: びんの上に浮いていて、雷が入ると落ちて閉まる
    up = 70 * (1 - lid)
    tilt = 10 * (1 - lid)
    lp = [(-92, -18), (92, -18), (92, 0), (-92, 0)]
    ca, sa = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    d.polygon([tuple(P(jx + x * ca - y * sa, jy - 100 - up + x * sa + y * ca)) for x, y in lp], fill=TRIM)
    d.rounded_rectangle(P(jx - 20, jy - 100 - up - 32, jx + 20, jy - 100 - up - 16), radius=6 * S, fill=(150, 90, 50))

    # 落ちる雷
    if 9.95 < t < 10.8:
        k = seg(t, 10.0, 10.75)
        by = lerp(1265, jy - 70, ease(k) if t > 10.1 else 0)
        glow(f, 540, by + 40, 120, SPARK, 0.7)
        bolt(d, 540, by, 92, SPARK + (255,))

    # 完成ランプ
    on = t > 12.2
    ell(d, LAMP[0], LAMP[1] + 40, 34, 34, fill=(110, 240, 140) if on else (50, 80, 60), outline=STEEL, width=5 * S)
    if on:
        glow(f, LAMP[0], LAMP[1] + 40, 90, (110, 240, 140), 0.45)

    # 雷の一瞬の光
    flash = (1 - seg(t, 10.0, 10.35)) if t >= 10.0 else 0
    if flash > 0:
        f.alpha_composite(Image.new("RGBA", f.size, (255, 250, 220, int(170 * flash))))

    # 寄り（工程ごとに少し近づく）と縮小
    focus = [(0.0, 540, 360, 1.10), (2.2, 540, 520, 1.18), (5.0, 540, 820, 1.12), (6.2, 540, 1080, 1.22),
             (9.3, 540, 1300, 1.18), (11.0, 540, 1200, 1.02), (13.0, 560, 1100, 1.0)]
    for (t0, x0, y0, z0), (t1, x1, y1, z1) in zip(focus, focus[1:]):
        if t0 <= t <= t1:
            k = ease(seg(t, t0, t0 + min(1.0, t1 - t0)))
            fx, fy, z = lerp(x0, x1, k), lerp(y0, y1, k), lerp(z0, z1, k)
            break
    cw, ch = W * S / z, H * S / z
    x = clamp(fx * S - cw / 2, 0, W * S - cw)
    y = clamp(fy * S - ch / 2, 0, H * S - ch)
    return f.convert("RGB").resize((W, H), Image.LANCZOS, box=(x, y, x + cw, y + ch))


# ---------------- 音（合成） ----------------
SR = 48000


def tone(f0, dur, f1=None, kind="sine", amp=1.0):
    n = int(SR * dur)
    f = np.linspace(f0, f1 if f1 else f0, n)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) if kind == "sine" else np.sign(np.sin(ph)) * 0.6 + np.sin(ph) * 0.4
    return s * amp


def env(n, a=0.005, r=None):
    e = np.ones(n)
    na = max(int(SR * a), 1)
    e[:na] = np.linspace(0, 1, na)
    if r:
        e *= np.exp(-np.arange(n) / (SR * r))
    return e


def noise(dur, lp=None):
    x = np.random.default_rng(1).standard_normal(int(SR * dur))
    if lp:   # 1次の低域通過
        a = math.exp(-2 * math.pi * lp / SR)
        y = np.empty_like(x)
        acc = 0.0
        for i, v in enumerate(x):
            acc = a * acc + (1 - a) * v
            y[i] = acc
        x = y / (np.abs(y).max() + 1e-9)
    return x


def soundtrack() -> np.ndarray:
    n = int(SR * DUR)
    out = np.zeros(n)
    t = np.arange(n) / SR

    def add(sig, at, gain):
        i = int(at * SR)
        j = min(n, i + len(sig))
        out[i:j] += sig[: j - i] * gain

    out += 0.07 * np.sin(2 * np.pi * 55 * t) + 0.04 * np.sin(2 * np.pi * 110 * t)   # 工場のうなり
    hum = noise(DUR, lp=300)
    out += 0.03 * hum
    w = noise(1.6, lp=900)                                                         # 管から押し出される空気
    add(w * env(len(w), 0.3, 0.8), 0.15, 0.5)
    add(tone(520, 0.18, 180) * env(int(SR * 0.18), 0.002, 0.06), 2.05, 0.5)      # ちゃぷん（吸い込み）
    m = (t >= 2.3) & (t < 5.0)                                                     # モーター＋水のうねり
    mt = t[m] - 2.3
    out[m] += (0.12 * np.sin(2 * np.pi * (70 + 18 * mt) * mt) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * mt))
               + 0.10 * hum[m] * (0.5 + 0.5 * np.sin(2 * np.pi * 1.5 * mt))) * np.minimum(1, mt * 3) * np.minimum(1, (2.7 - mt) * 4)
    rs = random.Random(5)
    for _ in range(26):                                                            # 泡
        at = rs.uniform(2.5, 4.9)
        fr = rs.uniform(700, 1700)
        add(tone(fr, 0.05, fr * 1.6) * env(int(SR * 0.05), 0.002, 0.015), at, 0.18)
    clank = sum(np.sin(2 * np.pi * fr * np.arange(int(SR * 0.4)) / SR) * g for fr, g in ((523, 1), (1180, .6), (2210, .4)))
    add(clank * env(len(clank), 0.001, 0.08), 4.95, 0.22)                         # ふたが開く
    bo = int(SR * 0.6)                                                             # ぼよん
    bt = np.arange(bo) / SR
    add(np.sin(2 * np.pi * np.cumsum(260 + 180 * bt + 40 * np.sin(2 * np.pi * 9 * bt)) / SR) * env(bo, 0.004, 0.2), 5.55, 0.45)
    sq = (t >= 6.2) & (t < 8.8)                                                    # ゴムのきしみ
    st = t[sq] - 6.2
    out[sq] += (0.16 + 0.16 * st / 2.6) * np.sign(np.sin(2 * np.pi * (170 + 25 * np.sin(2 * np.pi * 1.7 * st)) * st)) * (0.5 + 0.5 * np.sin(2 * np.pi * 2.2 * st)) * np.minimum(1, (2.6 - st) * 3)
    for i in range(22):                                                            # しずく
        at = 6.4 + i * 0.115 + rs.uniform(0, 0.05)
        add(tone(1600, 0.03, 900) * env(int(SR * 0.03), 0.001, 0.01), at, 0.35)
    for i in range(70):                                                            # ぱちぱち（だんだん速く）
        at = 7.2 + 2.2 * math.sqrt(i / 70)
        tick = noise(0.008) * env(int(SR * 0.008), 0.0005, 0.002)
        add(tick, at, 1.0)
    ew = int(SR * 2.3)                                                             # 雷へ向けて高くなる電気音（直前で途切れる）
    et = np.arange(ew) / SR
    add(np.sin(2 * np.pi * np.cumsum(380 + 450 * (et / 2.3) ** 2) / SR) * (et / 2.3) ** 1.5 * (1 + 0.3 * np.sin(2 * np.pi * 31 * et)), 7.3, 0.35)
    crack = noise(0.06) * env(int(SR * 0.06), 0.0005, 0.012)                       # ぱりっ＋小さな雷鳴
    add(crack, 10.0, 0.7)
    rb = noise(1.4, lp=120) * env(int(SR * 1.4), 0.02, 0.4)
    add(rb, 10.02, 0.6)
    add(tone(120, 0.16, 80) * env(int(SR * 0.16), 0.001, 0.05), 10.9, 0.7)        # ふたが閉まる
    add(noise(0.01) * env(int(SR * 0.01), 0.0005, 0.002), 10.9, 0.4)
    for fr, at in ((1318.5, 11.0), (1760, 11.12), (2093, 11.24)):                  # きらきら
        add(tone(fr, 1.2) * env(int(SR * 1.2), 0.003, 0.35), at, 0.12)
    add(noise(0.25, lp=2000) * env(int(SR * 0.25), 0.02, 0.08), 11.05, 0.2)       # ぷっ（雲が帰る）
    for i in range(4):                                                             # 帰る雲の弾み
        add(tone(600, 0.08, 900) * env(int(SR * 0.08), 0.003, 0.03), 11.1 + i * 0.45, 0.12)
    add(tone(1046.5, 1.4) * env(int(SR * 1.4), 0.003, 0.5) + 0.5 * tone(1568, 1.4) * env(int(SR * 1.4), 0.003, 0.4), 12.2, 0.18)  # 完成のベル
    fade = np.minimum(1, (DUR - t) / 0.6)
    out *= fade
    return out / (np.abs(out).max() + 1e-9) * 0.7


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wav = OUT.with_suffix(".wav")
    a = soundtrack()
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((a * 32767).astype("<i2").tobytes())
    # 音量は2回で整える（1回目で測り、2回目は一定の倍率＝山場の強弱を保つ）
    import json as _json
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af", "loudnorm=I=-15:TP=-2:LRA=20:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True)
    m = _json.loads(r.stderr[r.stderr.rindex("{"):])
    # loudnorm の一定倍率は、雷の山で使えずに自動調整へ戻る（山場が下がる）。倍率で合わせ、山だけ短く抑える
    af = f"volume={-12.5 - float(m['input_i']):.2f}dB,alimiter=limit=0.7:attack=2:release=60:level=false"
    bg = background()
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-af", af,
                          "-movflags", "+faststart", "-shortest", str(OUT)], stdin=subprocess.PIPE)
    for i in range(int(DUR * FPS)):
        p.stdin.write(frame_at(i / FPS, bg).tobytes())
    p.stdin.close()
    p.wait()
    wav.unlink()
    print(OUT)


if __name__ == "__main__":
    main()
