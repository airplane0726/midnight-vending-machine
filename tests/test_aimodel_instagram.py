import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from storyengine import aimodel_instagram as amig


class FakeClient:
    def __init__(self, username="moyur.looks", uid="111"):
        self.username, self.uid = username, uid
        self.posted = False

    def me(self):
        return {"id": self.uid, "username": self.username}

    def publishing_limit(self):
        return {"quota_usage": 0, "config": {"quota_total": 50}}

    def recent_media(self, limit=25):
        return [{"id": "9", "permalink": "https://www.instagram.com/reel/X/", "caption": "first\nsecond", "timestamp": "t"}]

    def create_reel(self, *a, **k):   # 呼ばれてはいけない
        self.posted = True


class TestAimodelInstagram(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.write(username=None)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, **ig):
        c = {"username_candidates": ["moyur.looks", "moyur.lookbook"], "verified_user_id": None}
        c.update(ig)
        (self.root / "config.json").write_text(json.dumps({"instagram": c}), encoding="utf-8")

    def run_(self, mode, client):
        out = []
        r = amig.remote_run(mode, client, request_id="r", root=self.root, log=out.append)
        self.assertTrue(out[0].startswith(f"{amig.RESULT_PREFIX} r "))
        return r

    def test_candidate_matches_before_username_is_fixed(self):
        r = self.run_("inspect", FakeClient("moyur.lookbook", "222"))
        self.assertEqual((r["status"], r["username"], r["user_id"], r["matched"]), ("inspected", "moyur.lookbook", "222", "candidate"))

    def test_other_account_is_refused(self):
        for name in ("moyrr_s", "moyrr_ailab"):
            r = self.run_("inspect", FakeClient(name))
            self.assertEqual(r["status"], "error")
            self.assertNotIn("user_id", r)

    def test_fixed_username_and_id_must_match(self):
        self.write(username="moyur.looks", verified_user_id="111")
        self.assertEqual(self.run_("inspect", FakeClient())["matched"], "username")
        self.assertEqual(self.run_("inspect", FakeClient("moyur.lookbook"))["status"], "error")
        self.assertEqual(self.run_("inspect", FakeClient(uid="999"))["status"], "error")

    def test_list_is_read_only(self):
        c = FakeClient()
        r = self.run_("list", c)
        self.assertEqual((r["status"], r["count"], r["media"][0]["first_line"]), ("listed", 1, "first"))
        self.assertFalse(c.posted)
        self.assertEqual(self.run_("publish", c)["status"], "error")   # 投稿のモードはない

    def test_missing_secrets_does_not_fall_back_to_other_works(self):
        env = {"INSTAGRAM_ACCESS_TOKEN": "x", "INSTAGRAM_USER_ID": "1",
               "INSTAGRAM_AILAB_ACCESS_TOKEN": "y", "INSTAGRAM_AILAB_USER_ID": "2"}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(amig.AimodelInstagramError):
                amig.client_from_env()


if __name__ == "__main__":
    unittest.main()
