"""Keep existing claim lookups, new actions, and invoice eligibility separate."""

from pathlib import Path
import unittest

import verify_v22_signed_intent as previous
from verify_backend import SALES


class SignedRouting(unittest.TestCase):
    model = None
    setUp = previous.SignedIntent.setUp
    send = previous.SignedIntent.send
    topics = staticmethod(previous.SignedIntent.topics)
    db_fingerprints = previous.SignedIntent.db_fingerprints

    def seed_claim(self):
        status, result = self.fixture.request(self.base, SALES, {
            "order_id": "CO-1007", "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "已签范围公开复验", "request_id": "v23-signed-scope",
        }, token=self.fixture.a)
        self.assertEqual(status, 201, result)
        return result["claim"]["id"]

    def order_reply(self, question):
        status, reply = self.send(question, "CO-1007", self.fixture.a)
        self.assertEqual(status, 200, reply)
        return reply

    def test_completed_invoice_mentions_and_active_issue_request(self):
        before = self.db_fingerprints()
        question = "以前已经把发票归档了。核对L2当初这一行实际花了多少钱？"
        for tail, topics in (("", ["payment"]), ("另问，这笔现在可补开发票吗？", ["payment", "invoice"]),
                             ("另外我想查下发票，不过这项先收回。", ["payment"])):
            with self.subTest(tail=tail):
                status, reply = self.send(question + tail, "CO-1010", self.fixture.b)
                self.assertEqual(status, 200, reply)
                self.assertCountEqual(self.topics(reply), topics, reply)
                self.assertEqual(reply["facts"]["line_paid_cents"], 3600, reply)
                if "invoice" in topics:
                    self.assertTrue(reply["facts"]["invoice_eligible"], reply)
                    self.assertIn({"kind": "invoice_policy"}, reply["next_actions"], reply)
        self.assertEqual(self.db_fingerprints(), before)

    def test_new_claim_request_after_an_existing_claim(self):
        claim = self.seed_claim()
        before = self.db_fingerprints()
        for start in ("怎么重新发起退货申请？", "我现在想另外再提交一份退货申请。"):
            with self.subTest(start=start):
                reply = self.order_reply("以前交过一张退货申请。" + start)
                self.assertEqual(self.topics(reply), ["after_sales"], reply)
                self.assertEqual(reply["next_action"]["kind"], "after_sales_quote", reply)
                self.assertFalse(reply.get("facts", {}).get("claims"), reply)
        both = self.order_reply("之前递的退货申请已经批妥了吗？另问，应该怎么重新发起退货申请？")
        self.assertEqual(self.topics(both), ["after_sales", "after_sales"], both)
        lookup, action = both["parts"]
        self.assertEqual(lookup["facts"]["claims"][0]["id"], claim, both)
        self.assertNotIn("next_action", lookup, both)
        self.assertEqual(action["next_action"]["kind"], "after_sales_quote", both)
        for premise in ("以前我想申请退货。", "前一份退货申请我以前交过。", "我不打算重新发起退货申请。"):
            with self.subTest(premise=premise):
                reply = self.order_reply(premise + "核对全单当时实付多少元？")
                self.assertEqual(self.topics(reply), ["payment"], reply)
                self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
        self.assertEqual(self.db_fingerprints(), before)

    def test_claim_approval_is_not_a_parcel_ask_and_respects_withdrawal(self):
        claim = self.seed_claim()
        before = self.db_fingerprints()
        lead = "退回去的东西已经入仓，那个情况不需要查。"
        reply = self.order_reply(lead + "之前递的退货申请已经批妥了吗？")
        self.assertEqual(self.topics(reply), ["after_sales"], reply)
        self.assertEqual(reply["facts"]["claims"][0]["id"], claim, reply)
        self.assertNotIn("next_action", reply, reply)
        for start in ("本来想查售后退款进度，这个先收回。", "退货申请的进度不用查了。",
                      "我现在不想查售后退款进度。"):
            with self.subTest(start=start):
                question = start + "麻烦查原购运单到哪一步了？"
                reply = self.order_reply(question)
                self.assertEqual(self.topics(reply), ["shipping"], reply)
                self.assertNotIn("claims", reply.get("facts", {}), reply)
                self.assertEqual(self.send(question, "CO-1007", None)[0], 401)
                denied = self.send(question, "CO-1007", self.fixture.b)
                self.assertEqual(denied[0], 404, denied)
                self.assertEqual(denied, self.send(question, "CO-9999", self.fixture.b))
        self.assertEqual(self.db_fingerprints(), before)


class ModelSignedRouting(SignedRouting):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
