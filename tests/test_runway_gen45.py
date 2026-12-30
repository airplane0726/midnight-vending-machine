import unittest
from pathlib import Path
from unittest import mock

from storyengine.runway_video import RunwayError, RunwayVideoGenerator, estimate_usd


class TestRunwayGen45(unittest.TestCase):
    """gen4.5 の見積もりと依頼の形（送信はしない）。"""

    def test_estimate(self):
        self.assertAlmostEqual(estimate_usd("gen4.5", 5), 0.60)
        self.assertAlmostEqual(estimate_usd("gen4.5", 10), 1.20)
        self.assertAlmostEqual(estimate_usd("gen4.5", 2), 0.24)
        self.assertAlmostEqual(estimate_usd("gen4_turbo", 5), 0.25)  # 既存の値は変わらない
        with self.assertRaises(RunwayError):
            estimate_usd("veo3.1", 5)  # 料金表にないモデルは見積もらない

    def _gen(self, cap):
        return RunwayVideoGenerator({"model": "gen4.5", "params": {"max_cost_usd": cap}},
                                    opener=mock.Mock(side_effect=AssertionError("network must not be used")))

    def test_existing_cap_blocks_gen45(self):
        # 既定の1回の上限 $0.25 のままでは gen4.5 の5秒（$0.60）は送らない
        with self.assertRaises(RunwayError):
            self._gen(0.25).build_request({"prompt": "p", "duration_sec": 5}, Path("x.png"))

    def test_request_shape(self):
        g = self._gen(0.69)
        with mock.patch.object(RunwayVideoGenerator, "_image_data_uri", return_value="data:image/jpeg;base64,AA=="):
            body = g.build_request({"prompt": "p" * 1200, "duration_sec": 5}, Path("x.png"))
        self.assertEqual(body["model"], "gen4.5")
        self.assertEqual(body["ratio"], "720:1280")   # 公式 API で gen4.5 の image_to_video が受け付ける比率
        self.assertEqual(body["duration"], 5)
        self.assertEqual(len(body["promptText"]), 1000)
        with self.assertRaises(RunwayError):
            g.build_request({"prompt": "p", "duration_sec": 11}, Path("x.png"))


if __name__ == "__main__":
    unittest.main()
