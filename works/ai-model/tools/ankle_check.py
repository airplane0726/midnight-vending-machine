"""AIモデル: 静止画の足首・すねの露出を無料で確かめる（試作。QA の前の目安。最終判定は目視）。
姿勢推定（mediapipe Pose Landmarker、ローカル実行）で腰・膝・足首の位置を取り、太もも中央の布の色と、
膝のすぐ下・足首の直上の色の差（RGB 距離）を比べる。足首の直上だけ大きく離れていれば、布が届いていない（肌か靴下）。
使い方: python3 ankle_check.py <mediapipe のパス> <pose_landmarker.task> <画像...>
依存: mediapipe（約520MB）と libEGL（apt の libegl1）。モデルは storage.googleapis.com の公式配布。リポジトリには入れない。
"""
import sys, numpy as np
sys.path.insert(0, sys.argv[1])
import mediapipe as mp
from mediapipe.tasks import python as mpp
from mediapipe.tasks.python import vision
from PIL import Image
opt = vision.PoseLandmarkerOptions(base_options=mpp.BaseOptions(model_asset_path=sys.argv[2]), output_segmentation_masks=True)
det = vision.PoseLandmarker.create_from_options(opt)
for f in sys.argv[3:]:
    im = Image.open(f).convert("RGB"); a = np.asarray(im)
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=a))
    if not r.pose_landmarks:
        print(f, "no pose"); continue
    L = r.pose_landmarks[0]; h, w = a.shape[:2]
    P = lambda i: (int(L[i].x * w), int(L[i].y * h))
    def seg(p, q, n=40):
        return np.array([a[min(h-1,int(p[1]+(q[1]-p[1])*t)), min(w-1,int(p[0]+(q[0]-p[0])*t))] for t in np.linspace(0,1,n)]).astype(float)
    # 太もも中央（布の色の見本）とすね下半分（膝→足首の後半）を比べる。顔の肌色は鼻の周り（隠れていれば首）
    res = []
    for hip, knee, ank in ((23, 25, 27), (24, 26, 28)):
        thigh = seg(P(hip), P(knee))[10:30].mean(0)
        kn = seg(P(knee), P(ank))
        d_upper = np.linalg.norm(kn[2:10] - thigh, axis=1).mean()     # 膝のすぐ下（general02 ではまだ布）
        d_low = np.linalg.norm(kn[30:38] - thigh, axis=1).mean()      # 足首の直上
        res.append((round(float(d_upper),1), round(float(d_low),1)))
    vis = [round(L[i].visibility, 2) for i in (27, 28)]
    print(f.split('/')[-1], "shin-vs-thigh color distance L/R", res, "ankle vis", vis)
