"""Signed HTTP contrasts for checkout eligibility, saved cases and order state."""

from pathlib import Path
import unittest

from verify_backend import BASE, QUOTE, SALES
import verify_v20_order as fixture
import verify_v33_signed_snapshots as snapshots


class SignedIntent(unittest.TestCase):
    model = None
    setUp = fixture.OrderScope.setUp
    db_fingerprints = fixture.OrderScope.db_fingerprints
    request = snapshots.SignedSnapshots.request
    ask = snapshots.SignedSnapshots.ask

    def create(self):
        code, payload = self.fixture.request(self.base, SALES, {
            "order_id": "CO-1007", "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "模拟现有申请核验", "request_id": "v38-saved-case",
        }, token=self.fixture.a)
        self.assertEqual(code, 201, payload)
        return payload["claim"]["id"]

    def check_quote(self, part, *, opened, kind="return"):
        scope = {"order_id": "CO-1007", "line_id": "L1", "quantity": 1, "kind": kind, "opened": opened}
        code, direct = self.fixture.request(self.base, QUOTE, scope, token=self.fixture.a)
        self.assertEqual(code, 200, direct)
        self.assertEqual([part.get("action"), part.get("topic")], ["answer", "after_sales"], part)
        evidence = part["facts"]["eligibility"]
        compare = ("eligible", "line_id", "quantity", "kind", "opened", "available_quantity", "deadline", "policy",
                   "as_of", "reason_codes", "requires_quality_verification")
        self.assertEqual(evidence, {key: direct["quote"][key] for key in compare}, part)
        self.assertNotIn("claims", part["facts"], part)

    def test_explicit_eligibility_reads_quoted_policy_and_stock(self):
        before = self.db_fingerprints()
        cases = (("L1这一件未拆封，现在是否符合退货资格？", False, "return"),
                 ("L1这一件已拆封，现在是否符合退货资格？", True, "return"),
                 ("L1一件未拆封，当前还能换货吗？", False, "exchange"))
        for question, opened, kind in cases:
            with self.subTest(question=question):
                self.check_quote(self.ask(question, "CO-1007"), opened=opened, kind=kind)
        self.assertEqual(before, self.db_fingerprints())

    def test_previous_application_and_new_eligibility_have_separate_evidence(self):
        claim_id = self.create()
        code, persisted = self.fixture.request(self.base, f"{SALES}/{claim_id}", token=self.fixture.a)
        self.assertEqual(code, 200, persisted)
        before = self.db_fingerprints()
        asks = ("前面交过的退货单，系统现在停在哪个节点了", "L1这行一件没拆封，本次是否符合退货条件")
        for order in (asks, asks[::-1]):
            with self.subTest(order=order):
                result = self.ask("？另问，".join(order) + "？", "CO-1007")
                parts = result["parts"]
                self.assertEqual(len(parts), 2, result)
                progress, quote = parts if order == asks else parts[::-1]
                self.assertEqual(progress["facts"], {"claims": [persisted["claim"]]}, progress)
                self.assertNotIn("next_action", progress, progress)
                self.check_quote(quote, opened=False)
        refund = self.ask("这笔订单的退款现在处理到了哪个节点？", "CO-1007")
        self.assertEqual(refund["topic"], "after_sales", refund)
        self.assertEqual(refund["facts"], {"claims": [persisted["claim"]]}, refund)
        self.assertEqual(before, self.db_fingerprints())

    def test_unknown_inputs_and_historical_claim_state_stay_unbound(self):
        self.create()
        before = self.db_fingerprints()
        cases = (
            ("L1这行一件，拆封状态待确认，本次符合退货条件吗？", "opened"),
            ("L99这行一件还没拆封，本次符合退货条件吗？", "line_id"),
            ("L1这行一件还是两件不确定，没拆封，本次符合退货条件吗？", "quantity"),
        )
        for question, missing in cases:
            with self.subTest(question=question):
                result = self.ask(question, "CO-1007")
                self.assertEqual(result.get("action"), "clarify", result)
                self.assertIn(missing, result.get("missing", ()), result)
                self.assertFalse(result.get("facts"), result)
        historical = self.ask("L1这一件未拆封，那时是否符合退货资格？", "CO-1007", as_of="2026-11-12")
        self.assertEqual(historical["action"], "uncovered", historical)
        self.assertFalse(historical.get("facts"), historical)
        self.assertEqual(before, self.db_fingerprints())

    def test_order_flow_and_return_transport_are_independent(self):
        before = self.db_fingerprints()
        request = "这笔订单在系统里办理到哪个阶段了？另问 DEMO-R1010A 最近一条记录是什么？"
        answer = self.ask(request)
        self.assertEqual([part["topic"] for part in answer["parts"]], ["shipping", "return_shipping"], answer)
        order, transport = answer["parts"]
        code, actual = self.fixture.request(self.base, BASE + "/orders/CO-1010", token=self.fixture.b)
        self.assertEqual(code, 200, actual)
        self.assertEqual(order["facts"], {"status": actual["order"]["status"], "events": actual["order"]["events"],
                                          "shipment_scope": "original_order"}, order)
        self.assertEqual(transport["facts"]["parcels"], [item for item in actual["order"]["parcels"]
                                                        if item["tracking"] == "DEMO-R1010A"], transport)
        self.assertEqual(before, self.db_fingerprints())

    def test_old_eligibility_background_does_not_materialize_claims(self):
        self.create()
        before = self.db_fingerprints()
        answer = self.ask("上次我只是了解过退货资格。这笔订单在系统里办理到哪个阶段了？", "CO-1007")
        self.assertEqual(answer.get("topic"), "shipping", answer)
        self.assertIn("status", answer["facts"], answer)
        self.assertNotIn("claims", answer["facts"], answer)
        self.assertNotIn("eligibility", answer["facts"], answer)
        self.assertEqual(before, self.db_fingerprints())


class OriginalModelSignedIntent(SignedIntent):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
