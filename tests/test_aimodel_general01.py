import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "works/ai-model/spec_general01_still.json"


class TestGeneral01Spec(unittest.TestCase):
    """1/7 用の一般向け静止画の依頼文（送信しない）。"""

    def setUp(self):
        self.spec = json.loads(SPEC.read_text(encoding="utf-8"))
        self.p = self.spec["promptText"].lower()

    def test_runway_limits(self):
        self.assertLessEqual(len(self.spec["promptText"]), 1000)
        self.assertEqual(self.spec["ratio"], "1080:1920")
        self.assertTrue(1 <= len(self.spec["references"]) <= 3)
        for r in self.spec["references"]:
            x0, y0, x1, y1 = r["crop"]
            w, h = x1 - x0, y1 - y0
            self.assertLessEqual(max(w, h) / min(w, h), 2.355)   # Runway の参照画像の比率の上限

    def test_general_audience_and_coverage(self):
        self.assertEqual(self.spec["_audience"], "general")
        for need in ("adult", "opaque", "long-sleeve", "ankle-length", "both hands", "no bag", "two hands"):
            self.assertIn(need, self.p)
        for ng in ("sequin", "mini", "v neckline", "lingerie", "underwear", "cleavage", "nude", "swimsuit", "red "):
            self.assertNotIn(ng, self.p)

    def test_cost_fits_existing_frame(self):
        credits = 8 + 25                      # 静止画 gen4_image 1080p ＋ 動画 gen4_turbo 5秒
        self.assertLessEqual(credits * 0.01 * 160 * 1.15, 70)


if __name__ == "__main__":
    unittest.main()
