"""第5回: 動画の最後のコマを無料の編集で作る（追加の生成なし）。
start2.png（消えたろうそく）の煙を背景の色で埋め、不採用にした start.png の炎を同じ位置へ移す。出力 src/last.png・last.jpg"""
import pathlib
import numpy as np
from PIL import Image, ImageFilter

S = pathlib.Path(__file__).resolve().parent / "src"
b = Image.open(S / "start2.png").convert("RGB"); W, H = b.size
base = np.asarray(b).astype(np.float32)
a0 = Image.open(S / "start.png").convert("RGB")
print("size", a0.size, b.size)


def smooth(x):  # 1〜0 のなめらかな境目
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
# 煙の左右の外側の色から、行ごとに背景を補間（細かい粒は左端の背景から足す）
wide = np.asarray(b.filter(ImageFilter.GaussianBlur(14))).astype(np.float32)
L = np.interp(np.arange(H), [0, 450, 560, 1000], [330, 340, 430, 430])
R = np.interp(np.arange(H), [0, 300, 520, 700, 1000], [985, 985, 700, 640, 640])
fill = base.copy()
for y in range(0, 1000):
    l, r = int(L[y]), int(R[y]); t = np.linspace(0, 1, r - l)[:, None]
    fill[y, l:r] = wide[y, l] * (1 - t) + wide[y, r] * t
soft = np.asarray(Image.fromarray(fill.astype(np.uint8)).filter(ImageFilter.GaussianBlur(10))).astype(np.float32)
soft += np.random.default_rng(5).normal(0, 1.2, (H, W, 1))
m = smooth((xx - L[np.clip(yy.astype(int), 0, H - 1)]) / 30) * smooth((R[np.clip(yy.astype(int), 0, H - 1)] - xx) / 30)
m *= smooth((985 - yy) / 14)
out = base * (1 - m[..., None]) + soft * m[..., None]
# 炎: start の (512,1068) を start2 の (517,993) に合わせ、1.055 倍
k = 1.055; ax, ay, bx, by = 512, 1068, 517, 993
fl = np.asarray(a0.transform((W, H), Image.AFFINE, (1 / k, 0, ax - bx / k, 0, 1 / k, ay - by / k), Image.BICUBIC)).astype(np.float32)
rx = np.abs(xx - 519) / 62; ry = np.where(yy < 900, (900 - yy) / 125, (yy - 900) / 150)
fm = smooth((1.0 - np.sqrt(rx ** 2 + ry ** 2)) / 0.35)
# 炎のまわりの背景の明るさの差を合わせる
d = (soft - fl)[800:960, 455:475].mean((0, 1)) * 0.5 + (soft - fl)[800:960, 565:585].mean((0, 1)) * 0.5
print("offset", d)
out = out * (1 - fm[..., None]) + np.where(fl.max(-1, keepdims=True) > 200, fl, fl + d) * fm[..., None]
# 炎のあかり（弱い暖色）
g = np.exp(-(((xx - 519) / 230) ** 2 + ((yy - 900) / 260) ** 2))[..., None]
out += g * np.array([26, 13, 2], np.float32)
im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)); im.save(S / "last.png"); im.save(S / "last.jpg", quality=93)
im.resize((540, 960)).save("/tmp/claude-0/last_s.jpg"); im.crop((320, 700, 720, 1200)).resize((720, 900)).save("/tmp/claude-0/last_c.jpg")
