import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from storyengine import fanvue_sales as fv

ROOT = Path(__file__).resolve().parents[1]
A = lambda i, kind="image": {"path": f"media/fv/{i}", "type": kind, "sha256": format(i, "x").rjust(64, "a"),
                            "drive_uri": f"gdrive://id{i}", "drive_verified": True, "drive_sharing": "private",
                            "qa": {"result": "pass"}}
ASSETS = [A(1), A(2), A(3), A(4), A(5, "video")]
P = {"product_id": "fv-chiharu-general02-001", "work": "ai-model", "audience": "general", "nonsexual": True,
     "adult_appearance_checked": True, "assets": ASSETS, "ai_label": True,
     "rights": {"original_ai": True, "real_person_likeness": False, "references_owned": True},
     "price": {"usd": 3, "approved": True, "approval_id": "fv-price-x"},
     "approval": {"status": "approved", "sha256s": [a["sha256"] for a in ASSETS]}}


class Mock:
    def __init__(self, upload="ready", post="scheduled", boom=False, found=None):
        self.upload, self.post, self.boom, self.found, self.calls = upload, post, boom, found, []

    def upload_media(self, a, *, idempotency_key):
        self.calls.append(("upload", a["path"]))
        if self.boom:
            raise TimeoutError("timeout")
        return {"id": "m" + a["path"][-1], "status": self.upload} if self.upload else {}

    def create_post(self, p, ids, *, idempotency_key):
        self.calls.append(("post", idempotency_key))
        return {"id": "post1", "status": self.post} if self.post else {}

    def find_post(self, key):
        self.calls.append(("find", key))
        return self.found


class T(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / fv.BASE, self.root / fv.BASE)
        self.cfg = fv.load(self.root)[0]
        self.send = copy.deepcopy(self.cfg)
        self.send.update(enabled=True, mode="send", docs_verified=True,
                         first_send_approval={P["product_id"]: "fv-send-x"})
        self.send["account_facts"].update(account_verified=True, kyc_confirmed=True, payout_method_confirmed=True)

    def tearDown(self):
        shutil.rmtree(self.root)

    def p(self, **kw):
        q = copy.deepcopy(P); q.update(kw); return q

    def items(self):
        return fv.attempts(self.root)["items"]

    def test_repo_default_disabled_dry_run(self):
        cfg, cat, _ = fv.load()
        self.assertFalse(cfg["enabled"]); self.assertEqual(cfg["mode"], "dry_run"); self.assertFalse(cfg["docs_verified"])
        self.assertFalse(cfg["initial_candidate"]["approved"]); self.assertEqual(cat["products"], [])
        self.assertFalse(fv.link_allowed(cfg))
        self.assertIsNone(cfg["account_facts"]["available_balance_usd"])
        self.assertEqual(len(fv.plan(self.cfg, self.p(), {"products": []}, root=self.root)["steps"]), 6)
        with self.assertRaises(fv.FanvueStop) as c:
            fv.run(self.cfg, self.p(), {"products": []}, Mock(), root=self.root)
        for w in ("無効", "未確認", "KYC", "日本での受取", "初回の実送信"):
            self.assertIn(w, str(c.exception))
        self.assertEqual(self.items(), [])                          # 止まったら試行記録も作らない

    def test_price_range_and_values(self):
        for usd, w in ((2.99, "範囲"), (500.01, "範囲"), (3.005, "小数"), (None, "不明"), ("3", "不明"),
                       (True, "不明"), (float("nan"), "不明"), (float("inf"), "不明")):
            errs = fv.validate_product(self.p(price={"usd": usd, "approved": True, "approval_id": "x"}), {"products": []}, self.cfg)
            self.assertTrue(any(w in e for e in errs), (usd, errs))
        for usd in (3, 3.5, 499.99, 500):
            self.assertEqual(fv.validate_product(self.p(price={"usd": usd, "approved": True, "approval_id": "x"}),
                                                 {"products": []}, self.cfg), [], usd)

    def test_product_rejections(self):
        cases = [({"price": {"usd": 3, "approved": False}}, "承認されていない"), ({"ai_label": False}, "AI 生成"),
                 ({"audience": "adult"}, "一般向け"), ({"nonsexual": False}, "非性的"),
                 ({"rights": {"original_ai": True, "real_person_likeness": True, "references_owned": True}}, "権利"),
                 ({"approval": {"status": "approved", "sha256s": ["b" * 64]}}, "一致しない")]
        for kw, w in cases:
            self.assertTrue(any(w in e for e in fv.validate_product(self.p(**kw), {"products": []}, self.cfg)), kw)
        bad = self.p(); bad["assets"][0]["qa"] = {"result": "fail"}; bad["assets"][1]["drive_sharing"] = "anyone"
        errs = fv.validate_product(bad, {"products": []}, self.cfg)
        self.assertTrue(any("QA" in e for e in errs) and any("非公開" in e for e in errs))

    def test_duplicates(self):
        errs = fv.validate_product(self.p(), {"products": [self.p(product_id="fv-chiharu-general02-002")]}, self.cfg)
        self.assertTrue(any("同じ素材" in e for e in errs))
        same_id = self.p(assets=[A(9)], approval={"status": "approved", "sha256s": [A(9)["sha256"]]})
        self.assertTrue(any("product_id" in e for e in fv.validate_product(self.p(), {"products": [same_id]}, self.cfg)))

    def test_success_is_persisted_and_never_resent(self):
        r = fv.run(self.send, self.p(), {"products": []}, Mock(), root=self.root)
        self.assertEqual(r["status"], "sent"); self.assertEqual(len(r["media_ids"]), 5)
        self.assertEqual([x["status"] for x in self.items()], ["sent"])
        m = Mock()
        with self.assertRaises(fv.FanvueStop):
            fv.run(self.send, self.p(), {"products": []}, m, root=self.root)
        self.assertEqual(m.calls, [])
        with self.assertRaises(fv.FanvueStop):                       # 同じ内容で ID だけ変えても送らない
            fv.run(self.send, self.p(product_id="fv-chiharu-general02-009"), {"products": []}, Mock(), root=self.root)

    def test_unknown_results_recorded_no_retry(self):
        for m in (Mock(upload=None), Mock(upload="processing"), Mock(post=None), Mock(boom=True)):
            shutil.rmtree(self.root / fv.BASE); shutil.copytree(ROOT / fv.BASE, self.root / fv.BASE)
            with self.assertRaises(fv.FanvueStop):
                fv.run(self.send, self.p(), {"products": []}, m, root=self.root)
            self.assertEqual([x["status"] for x in self.items()], ["unknown"])
            self.assertEqual(sum(1 for c in m.calls if c[0] == "upload"), len({c for c in m.calls if c[0] == "upload"}))
            m2 = Mock()
            with self.assertRaises(fv.FanvueStop) as c:
                fv.run(self.send, self.p(), {"products": []}, m2, root=self.root)
            self.assertIn("reconcile", str(c.exception)); self.assertEqual(m2.calls, [])

    def test_pending_record_written_before_any_call(self):
        seen = {}

        class Spy(Mock):
            def upload_media(s, a, *, idempotency_key):
                seen.setdefault("status", [x["status"] for x in fv.attempts(self.root)["items"]])
                return super().upload_media(a, idempotency_key=idempotency_key)
        fv.run(self.send, self.p(), {"products": []}, Spy(), root=self.root)
        self.assertEqual(seen["status"], ["pending"])

    def test_reconcile_only_reads(self):
        with self.assertRaises(fv.FanvueStop):
            fv.run(self.send, self.p(), {"products": []}, Mock(post=None), root=self.root)
        aid = self.items()[0]["attempt_id"]
        m = Mock(found=None)
        self.assertEqual(fv.reconcile(aid, m, root=self.root)["status"], "unknown")
        self.assertEqual([c[0] for c in m.calls], ["find"])          # 送信系は呼ばない
        self.assertEqual(fv.reconcile(aid, Mock(found={"id": "post1", "status": "scheduled"}), root=self.root)["status"], "sent")
        with self.assertRaises(fv.FanvueStop):
            fv.reconcile(aid, Mock(), root=self.root)

    def test_concurrent_run_blocked_and_lock_not_removed(self):
        lock = self.root / fv.BASE / ".attempts.lock"
        lock.write_text("other")
        m = Mock()
        with self.assertRaises(fv.FanvueStop) as c:
            fv.run(self.send, self.p(), {"products": []}, m, root=self.root)
        self.assertIn("使用中", str(c.exception)); self.assertEqual(m.calls, [])
        self.assertTrue(lock.exists()); self.assertEqual(self.items(), [])

    def test_review_rejected(self):
        with self.assertRaises(fv.FanvueStop):
            fv.plan(self.send, self.p(review_status="rejected"), {"products": []}, root=self.root)

    def test_earnings_separates_estimate_and_account(self):
        sales = [{"product_id": f"p{i}", "gross_usd": 5} for i in range(5)] + [{"product_id": "p0", "gross_usd": 5, "kind": "refund"}]
        s = fv.earnings_summary(sales, self.cfg)
        self.assertEqual(s["estimated"], {**s["estimated"], "gross_usd": 25, "refunds_usd": 5, "fee_usd": 5.0, "net_usd": 15.0})
        self.assertEqual(s["sold_products"], 5)
        self.assertEqual(s["payout_threshold_met"], "未確認")       # 売れた数・推定では判定しない
        self.assertEqual(s["account"]["available_balance_usd"], "未確認")
        ok = fv.earnings_summary([], self.cfg, account={"available_balance_usd": 20, "eligible_uploaded_contents": 5})
        self.assertIs(ok["payout_threshold_met"], True)
        ng = fv.earnings_summary([], self.cfg, account={"available_balance_usd": 50, "eligible_uploaded_contents": 4})
        self.assertIs(ng["payout_threshold_met"], False)


if __name__ == "__main__":
    unittest.main()
