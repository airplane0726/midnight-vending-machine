import json
import shutil
import tempfile
import unittest
from pathlib import Path

from storyengine import auto
from storyengine.series import load_series

ROOT = Path(__file__).resolve().parents[1]
BASE = {"provider": "runway", "model": "gen4_turbo", "params": {"max_cost_usd": 0.25}}


class TestVideoEpisodeApproval(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        dst = self.tmp / "series"
        shutil.copytree(ROOT / "series/midnight-vending-machine", dst,
                        ignore=shutil.ignore_patterns("media", "drafts"))
        self.series = load_series(dst)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_only_episode_9_uses_gen45(self):
        c9 = auto.video_config_for(self.series, 9, BASE)
        self.assertEqual(c9["model"], "gen4.5")
        self.assertAlmostEqual(c9["params"]["max_cost_usd"], 0.69)   # 110円（$0.69）
        self.assertEqual(auto.video_config_for(self.series, 10, BASE), BASE)  # 第10話以降は含まない
        self.assertEqual(auto.video_config_for(self.series, 8, BASE), BASE)

    def test_estimate_fits_cap_but_margin_does_not_matter(self):
        from storyengine.runway_video import estimate_usd
        self.assertLessEqual(estimate_usd("gen4.5", 5), 0.69)
        self.assertGreater(estimate_usd("gen4.5", 6), 0.69)  # 6秒以上は上限超え

    def test_single_attempt_and_duration(self):
        empty = {"slots": {}}
        self.assertIsNone(auto.video_approval_block(self.series, 9, 5, empty, False))
        self.assertIn("作り直し", auto.video_approval_block(self.series, 9, 5, empty, True))
        self.assertIn("5 秒", auto.video_approval_block(self.series, 9, 8, empty, False))
        used = {"slots": {"cut03_video_trial": {"versions": [{"status": "failed"}]}}}
        self.assertIn("使い切って", auto.video_approval_block(self.series, 9, 5, used, False))
        other = {"slots": {"cut03_start": {"versions": [{"status": "complete"}]}}}
        self.assertIsNone(auto.video_approval_block(self.series, 9, 5, other, False))
        self.assertIsNone(auto.video_approval_block(self.series, 10, 5, used, False))  # 承認のない話は従来どおり

    def test_needs_user_timestamp(self):
        p = self.series.root / "production/standing_approval.json"
        d = json.loads(p.read_text())
        d["video_episode_approvals"]["9"].pop("approved_by_user_at")
        p.write_text(json.dumps(d))
        self.assertIsNone(auto.video_approval(self.series, 9))


if __name__ == "__main__":
    unittest.main()
