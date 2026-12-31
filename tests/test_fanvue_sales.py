import copy
import unittest

from storyengine import fanvue_sales as fv

A = lambda i, kind="image": {"path": f"media/fv/{i}", "type": kind, "sha256": format(i, "x").rjust(64, "a"),
                            "drive_uri": f"gdrive://id{i}", "drive_verified": True, "drive_sharing": "private", "qa": {"result": "pass"}}
ASSETS = [A(1), A(2), A(3), A(4), A(5, "video")]
P = {"product_id": "fv-chiharu-general02-001", "work": "ai-model", "audience": "general", "nonsexual": True,
     "adult_appearance_checked": True, "assets": ASSETS, "ai_label": True,
     "rights": {"original_ai": True, "real_person_likeness": False, "references_owned": True},
     "price": {"usd": 3, "approved": True, "approval_id": "fv-price-x"},
     "approval": {"status": "approved", "sha256s": [a["sha256"] for a in ASSETS]}}
CFG_SEND = {"enabled": True, "mode": "send", "docs_verified": True, "account_verified": True, "kyc_confirmed": True,
            "payout_jp_confirmed": True}


class Mock:
    def __init__(self, upload="ready", post="scheduled"):
        self.upload, self.post, self.calls = upload, post, []

    def upload_media(self, a):
        self.calls.append(a["path"])
        return {"id": "m" + a["path"][-1], "status": self.upload} if self.upload else {}

    def create_post(self, p, ids):
        return {"id": "post1", "status": self.post} if self.post else {}


class T(unittest.TestCase):
    def p(self, **kw):
        q = copy.deepcopy(P); q.update(kw); return q

    def test_repo_default_is_disabled_and_dry_run(self):
        cfg, cat, led = fv.load()
        self.assertFalse(cfg["enabled"]); self.assertEqual(cfg["mode"], "dry_run")
        self.assertFalse(cfg["initial_candidate"]["approved"])
        self.assertEqual(cat["products"], []); self.assertFalse(fv.link_allowed(cfg))
        plan = fv.plan(cfg, self.p(), cat, led)                    # ドライランは通る
        self.assertEqual(len(plan["steps"]), 6)
        with self.assertRaises(fv.FanvueStop) as c:
            fv.run(cfg, self.p(), cat, led, Mock())                 # 送信は止まる
        for w in ("無効", "未確認", "KYC", "日本での受取"):
            self.assertIn(w, str(c.exception))

    def test_product_rejections(self):
        cases = [({"price": {"usd": None, "approved": True, "approval_id": "x"}}, "価格が不明"),
                 ({"price": {"usd": 3, "approved": False}}, "承認されていない"),
                 ({"ai_label": False}, "AI 生成"), ({"audience": "adult"}, "一般向け"),
                 ({"rights": {"original_ai": True, "real_person_likeness": True, "references_owned": True}}, "権利"),
                 ({"approval": {"status": "approved", "sha256s": ["b" * 64]}}, "一致しない")]
        for kw, w in cases:
            self.assertTrue(any(w in e for e in fv.validate_product(self.p(**kw), {"products": []})), kw)
        bad = self.p(); bad["assets"][0]["qa"] = {"result": "fail"}; bad["assets"][1]["drive_sharing"] = "anyone"
        errs = fv.validate_product(bad, {"products": []})
        self.assertTrue(any("QA" in e for e in errs) and any("非公開" in e for e in errs))

    def test_duplicates(self):
        other = self.p(product_id="fv-chiharu-general02-002")
        errs = fv.validate_product(self.p(), {"products": [other]})
        self.assertTrue(any("同じ素材" in e for e in errs))
        same_id = self.p(assets=[A(9)], approval={"status": "approved", "sha256s": [A(9)["sha256"]]})
        self.assertTrue(any("product_id" in e for e in fv.validate_product(self.p(), {"products": [same_id]})))

    def test_send_success_and_no_resend(self):
        led = {"entries": []}
        r = fv.run(CFG_SEND, self.p(), {"products": []}, led, Mock())
        self.assertEqual(r["status"], "sent"); self.assertEqual(len(r["media_ids"]), 5)
        with self.assertRaises(fv.FanvueStop):
            fv.run(CFG_SEND, self.p(), {"products": []}, led, Mock())

    def test_unknown_results_stop_without_retry(self):
        for m in (Mock(upload=None), Mock(upload="processing"), Mock(post=None)):
            led = {"entries": []}
            with self.assertRaises(fv.FanvueStop):
                fv.run(CFG_SEND, self.p(), {"products": []}, led, m)
            self.assertEqual(led["entries"][0]["status"], "unknown")
            self.assertLessEqual(len(m.calls), 5)
            with self.assertRaises(fv.FanvueStop):                 # 結果不明は再送しない
                fv.plan(CFG_SEND, self.p(), {"products": []}, led)

    def test_review_rejected(self):
        with self.assertRaises(fv.FanvueStop):
            fv.plan(CFG_SEND, self.p(review_status="rejected"), {"products": []}, {"entries": []})

    def test_earnings(self):
        cfg = fv.load()[0]
        s = fv.earnings_summary([{"product_id": f"p{i}", "gross_usd": 3} for i in range(5)], cfg)
        self.assertEqual((s["gross_usd"], s["fee_usd"], s["net_usd"]), (15, 3.0, 12.0))
        self.assertFalse(s["payout_threshold_met"])                 # $12 < $20
        s = fv.earnings_summary([{"product_id": f"p{i}", "gross_usd": 5} for i in range(5)], cfg)
        self.assertTrue(s["payout_threshold_met"])                  # $20・5件


if __name__ == "__main__":
    unittest.main()
