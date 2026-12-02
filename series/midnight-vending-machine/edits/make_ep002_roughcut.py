"""第2話の編集指示（edits/ep002_roughcut.json）を作る。座標は採用画像（1152x2048）の画素。
画像に写っていない「正立の立方体」は合成で置く（glassbox ＋ 中で降る雨）。動きは寄り・移動・揺れ・切り替えで見せる。
python3 edits/make_ep002_roughcut.py で書き出す。"""
import json
from pathlib import Path

IMG = "media/ep002/images/"
K1, K2, K3, K4, K5 = (IMG + f for f in (
    "cut01_start-27ee01fe08193244.png", "cut02_start-255774c66884f85f.png", "cut03_start-c95ed9aaa4fb9f90.png",
    "cut04_start-5d6d4654e596339c.png", "cut05_start-b7f13ba533f9b88d.png"))

CUBE = 136                    # かがんだ絵（K2〜K4）の立方体の大きさ。虹の画面左、ポコの足の手前の石畳
CUBE_K24 = (366, 1786 - CUBE)
CUBE_K5 = (372, 1800 - 120)   # 立った絵（K5）
BUTTON = (812, 863)           # K5 の中段・画面左端のボタン
CONTACT = (614, 1365)         # K5 のポコの腕先とモチの額

assets = {
    "cube": {"op": "glassbox", "size": [CUBE, CUBE], "depth": [28, 22], "border": 4},
    "cube_s": {"op": "glassbox", "size": [120, 120], "depth": [24, 19], "border": 4},
    "rain_c": {"op": "rain", "size": [CUBE - 16, CUBE - 16], "density": 1.4, "seed": 21},
    "rain_s": {"op": "rain", "size": [104, 104], "density": 1.4, "seed": 22},
    "rain_box": {"op": "blank", "size": [CUBE, CUBE]},
    "rain_box_s": {"op": "blank", "size": [120, 120]},
    "cube_shadow": {"op": "glow", "radius": 90, "ry": 16, "color": [16, 10, 6], "alpha": 0.55},
    "btn_glow": {"op": "glow", "radius": 64, "color": [255, 186, 90]},
    "touch_glow": {"op": "glow", "radius": 70, "color": [255, 228, 180], "alpha": 0.45},
}
rain_c = {"asset": "rain_c", "speed": 300, "dir": "down", "opacity": 0.8, "inset": 8}
rain_s = {"asset": "rain_s", "speed": 300, "dir": "down", "opacity": 0.8, "inset": 8}


def cube24(fade_in=None):
    x, y = CUBE_K24
    out = [{"asset": "cube_shadow", "x": x + CUBE // 2 - 90, "y": y + CUBE - 14},
           {"asset": "cube", "x": x, "y": y - 22},
           {"asset": "rain_box", "x": x, "y": y, "rain": rain_c}]
    if fade_in:
        for o in out:
            o["fade_in"] = fade_in
    return out


def cube5():
    x, y = CUBE_K5
    return [{"asset": "cube_shadow", "x": x + 60 - 90, "y": y + 120 - 14},
            {"asset": "cube_s", "x": x, "y": y - 19},
            {"asset": "rain_box_s", "x": x, "y": y, "rain": rain_s}]


shots = [
    {"name": "立方体を置く", "duration": 1.6, "base": K1,
     "camera": [[0, 1.0, 0.5, 0.6], [1.6, 1.1, 0.4, 0.75]],
     "transition": {"type": "fade", "duration": 0.3}},
    {"name": "虹へ手を伸ばす", "duration": 1.4, "base": K2,
     "camera": [[0, 1.2, 0.42, 0.78], [1.4, 1.25, 0.45, 0.79]],
     "layers": cube24(), "transition": {"type": "fade", "duration": 0.35}},
    {"name": "向こうの気配", "duration": 4.0, "base": K3,
     "camera": [[0, 1.25, 0.47, 0.79], [2.2, 1.35, 0.63, 0.70], [2.6, 1.35, 0.63, 0.70], [4.0, 1.18, 0.52, 0.72]],
     "layers": cube24(), "transition": {"type": "fade", "duration": 0.3}},
    {"name": "目が合った", "duration": 4.0, "base": K4,
     "camera": [[0, 1.32, 0.52, 0.71], [0.8, 1.34, 0.52, 0.71], [1.6, 1.2, 0.50, 0.72], [4.0, 1.22, 0.50, 0.72]],
     "shake": [{"at": 0.8, "dur": 0.25, "amp": 3}],
     "layers": cube24(), "transition": {"type": "fade", "duration": 0.35}},
    {"name": "そっと、こんにちは", "duration": 5.0, "base": K5,
     "camera": [[0, 1.05, 0.48, 0.66], [3.6, 1.45, 0.53, 0.67], [5.0, 1.45, 0.53, 0.67]],
     "layers": cube5() + [{"asset": "touch_glow", "anchor": "center", "x": CONTACT[0], "y": CONTACT[1],
                           "fade_in": [3.6, 0.6]}],
     "transition": {"type": "cut"}},
    {"name": "ふたりと、ひとつの光", "duration": 4.0, "base": K5,
     "camera": [[0, 1.45, 0.53, 0.67], [1.4, 1.0, 0.5, 0.5], [4.0, 1.0, 0.5, 0.5]],
     "layers": cube5() + [{"asset": "touch_glow", "anchor": "center", "x": CONTACT[0], "y": CONTACT[1],
                           "fade_out": [0.3, 0.8]},
                          {"asset": "btn_glow", "anchor": "center", "x": BUTTON[0], "y": BUTTON[1],
                           "fade_in": [1.5, 1.0]}]},
]

sound = {
    "seed": 11,
    "ambience": [
        {"type": "hum", "freq": 50, "gain_db": -34, "start": 0, "end": 20, "fade": 0.6},
        {"type": "wind", "gain_db": -38, "start": 0, "end": 20, "fade": 1.0},
        {"type": "rain", "gain_db": -36, "start": 0, "end": 20, "fade": 1.0},   # 立方体の中の小さな雨音
    ],
    "events": [
        {"t": 1.6, "type": "knock", "freq": 330, "dur": 0.1, "gain_db": -18},          # コト（立方体を置く）
        {"t": 3.7, "type": "squeak", "freq": 800, "to": 1050, "dur": 0.4, "gain_db": -26, "pan": 0.4},  # キィ
        {"t": 7.8, "type": "knock", "freq": 240, "dur": 0.12, "gain_db": -20},         # コッ（身を引く）
        {"t": 9.8, "type": "pop", "freq": 1100, "gain_db": -26},                        # ぱち（まばたき）
        {"t": 14.6, "type": "knock", "freq": 520, "dur": 0.08, "gain_db": -24, "pan": 0.2},  # とん（触れる）
        {"t": 17.7, "type": "bell", "note": "E6", "gain_db": -16, "pan": 0.2},          # チン（次の気配）
    ],
    "music": {"gain_db": -16, "notes": [
        [0.4, "musicbox", "F5", 1.4], [1.2, "musicbox", "C6", 1.6],
        [3.2, "musicbox", "F5", 1.4], [4.0, "musicbox", "C6", 1.6], [5.6, "musicbox", "A5", 1.4],
        [7.8, "celesta", "G6", 0.6, {"gain_db": -2}],                       # 驚きの短い音の後に間
        [11.4, "musicbox", "C6", 1.2], [12.2, "musicbox", "A5", 1.2], [13.0, "celesta", "F6", 0.8],
        [14.6, "musicbox", "F5", 1.6], [15.0, "musicbox", "C6", 1.6],
        [16.2, "glass", "F4", 2.6, {"gain_db": -6}], [16.2, "glass", "C5", 2.6, {"gain_db": -8}],
        [16.3, "musicbox", "A5", 2.0], [19.2, "musicbox", "F5", 0.8],
    ]},
}

spec = {"episode": 2, "purpose": "第2話の完成版の編集（追加の有料生成なし。利用者の選択1: 生成画像をそのまま使い、合成・編集で補う）",
        "notes": ["画像に写っていない正立の立方体を、虹の画面左の石畳へ合成（透明な箱と中で降る雨）",
                  "カット3〜5の違いは寄り・移動・揺れで見せる（目が合う・身を引く・額を寄せる）",
                  "ボタンの点灯（中段・画面左端）は光の合成。押下・品物の排出は描かない"],
        "output": {"width": 1080, "height": 1920, "fps": 30}, "assets": assets, "shots": shots, "sound": sound}
Path(__file__).with_name("ep002_roughcut.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
print(sum(s["duration"] for s in shots), "秒")
