"""例外の承認（番号・期限・対象の一致・二度押し）と停止・再開。通知・課金・投稿はしない。"""
from __future__ import annotations

import datetime as dt
import shutil
import tempfile
import unittest
from pathlib import Path

from storyengine import exceptions as ex

T0 = dt.datetime(2026, 12, 4, 6, 0, tzinfo=dt.timezone.utc)


class TestExceptions(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "budget").mkdir()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def req(self, **kw):
        a = dict(work="unscripted-ai", action="予備から60円を使う", max_cost_jpy=60, remaining_jpy=300,
                 effect="第2回の画像を1枚追加で作る", target={"episode": 2, "usd": 0.3}, root=self.root, now=T0)
        a.update(kw)
        return ex.create_request(**a)

    def test_strict_reply_and_double_press(self):
        r = self.req()
        self.assertRegex(r["id"], r"^[A-Z][0-9]{3}$")
        self.assertIn(r["id"], ex.message(r))
        for bad in ("許可", "ok", f"許可{r['id']}x", "はい", f"許可 {r['id']} と B123"):
            self.assertFalse(ex.apply_reply(bad, root=self.root, now=T0)["applied"])
        self.assertTrue(ex.apply_reply(f"許可 {r['id']}", root=self.root, now=T0)["applied"])
        self.assertFalse(ex.apply_reply(f"許可 {r['id']}", root=self.root, now=T0)["applied"])   # 二度押し
        self.assertFalse(ex.apply_reply(f"却下 {r['id']}", root=self.root, now=T0)["applied"])   # 決定は変えない
        ex.consume(r["id"], {"episode": 2, "usd": 0.3}, root=self.root, now=T0)
        with self.assertRaises(ex.ExceptionError):
            ex.consume(r["id"], {"episode": 2, "usd": 0.3}, root=self.root, now=T0)              # 1回だけ

    def test_expired_and_rejected_and_changed_target(self):
        r = self.req(ttl_hours=1)
        self.assertFalse(ex.apply_reply(f"許可 {r['id']}", root=self.root, now=T0 + dt.timedelta(hours=2))["applied"])
        with self.assertRaises(ex.ExceptionError):
            ex.consume(r["id"], {"episode": 2, "usd": 0.3}, root=self.root, now=T0)
        r2 = self.req(target={"episode": 3, "usd": 0.3})
        ex.apply_reply(f"却下 {r2['id']}", root=self.root, now=T0)
        with self.assertRaises(ex.ExceptionError):
            ex.consume(r2["id"], {"episode": 3, "usd": 0.3}, root=self.root, now=T0)
        r3 = self.req(target={"episode": 4, "usd": 0.3})
        ex.apply_reply(f"許可 {r3['id']}", root=self.root, now=T0)
        with self.assertRaises(ex.ExceptionError):                                              # 内容が変われば流用しない
            ex.consume(r3["id"], {"episode": 4, "usd": 0.5}, root=self.root, now=T0)

    def test_same_pending_request_is_not_duplicated(self):
        self.assertEqual(self.req()["id"], self.req()["id"])

    def test_pause_resume(self):
        self.assertFalse(ex.is_paused("unscripted-ai", root=self.root))
        self.assertTrue(ex.apply_reply("停止 unscripted-ai", root=self.root, now=T0)["applied"])
        self.assertTrue(ex.is_paused("unscripted-ai", root=self.root))
        self.assertFalse(ex.apply_reply("停止 unscripted-ai", root=self.root, now=T0)["applied"])
        self.assertTrue(ex.apply_reply("再開 unscripted-ai", root=self.root, now=T0)["applied"])
        self.assertFalse(ex.is_paused("unscripted-ai", root=self.root))


if __name__ == "__main__":
    unittest.main()
