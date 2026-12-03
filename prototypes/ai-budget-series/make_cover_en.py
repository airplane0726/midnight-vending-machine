"""UNSCRIPTED AI #1 の英語表紙（無料。完成動画の1コマ＋文字）。"""
import pathlib, subprocess
from PIL import Image, ImageDraw, ImageFont
HERE = pathlib.Path(__file__).parent; SRC = HERE.parent / "strange-factory/out/scene3.mp4"; OUT = HERE / "out/ep001_cover_en.png"
IN = "/usr/share/fonts/opentype/inter/"
tmp = HERE / "out/_frame.png"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "3.6", "-i", str(SRC), "-frames:v", "1", str(tmp)], check=True)
im = Image.open(tmp).convert("RGBA"); tmp.unlink()
sh = Image.new("RGBA", im.size); ds = ImageDraw.Draw(sh)
for y in range(0, 860): ds.line([(0, y), (1080, y)], fill=(0, 0, 0, int(200 * (1 - y / 860))))
im = Image.alpha_composite(im, sh); d = ImageDraw.Draw(im)
def c(y, s, f, size, fill=(255, 255, 255)):
    d.text((540, y), s, font=ImageFont.truetype(IN + f, size), fill=fill, anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0))
c(230, "UNSCRIPTED AI  #1", "Inter-Medium.otf", 46, (150, 200, 255))
c(340, "I gave an AI ¥240.", "InterDisplay-Bold.otf", 92)
c(460, "It spent ¥123.", "InterDisplay-Bold.otf", 110, (255, 225, 120))
c(570, "Lightning in a jar — from a failed shot", "Inter-Medium.otf", 44)
im.convert("RGB").save(OUT)
