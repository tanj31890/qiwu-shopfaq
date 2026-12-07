"""Read authorized order facts only for the requested private business purpose."""

from pathlib import Path
import unittest

import verify_v20_order as fixture
from verify_backend import BASE, SALES


class SignedIntent(unittest.TestCase):
    model = None
    setUp = fixture.OrderScope.setUp
    topics = staticmethod(fixture.OrderScope.topics)
    db_fingerprints = fixture.OrderScope.db_fingerprints

    def send(self, question, order_id, token):
        return self.fixture.request(self.base, BASE + "/chat", {"question": question, "order_id": order_id},
                                    token=token)

    def test_invoice_background_does_not_add_an_invoice_answer(self):
        order_id = "CO-1010"
        before = self.db_fingerprints()
        known = "L2 这一行我以前在发票上做过记录。现在核对这件，当时实际从我这里划走了多少元？"
        status, reply = self.send(known, order_id, self.fixture.b)
        self.assertEqual(status, 200, reply)
        self.assertEqual(self.topics(reply), ["payment"], reply)
        self.assertEqual(reply["facts"]["line_id"], "L2", reply)
        self.assertEqual(reply["facts"]["line_paid_cents"], 3600, reply)
        for suffix in ("另外这笔还能开发票吗？", "另外请核对电子发票是否可以补开。"):
            status, reply = self.send(known + suffix, order_id, self.fixture.b)
            self.assertEqual(status, 200, reply)
            self.assertCountEqual(self.topics(reply), ["invoice", "payment"], reply)
            self.assertTrue(reply["facts"]["invoice_eligible"], reply)
            self.assertEqual(reply["facts"]["line_paid_cents"], 3600, reply)
        self.assertEqual(self.send(known, order_id, self.fixture.a)[0], 404)
        self.assertEqual(self.send(known, order_id, None)[0], 401)
        self.assertEqual(self.db_fingerprints(), before)

    def test_completed_delivery_fee_and_whole_order_ask_use_separate_scopes(self):
        known = "旧账上的送货费用，对账时我只想查这一项，之前在我这边扣出去多少元？"
        status, reply = self.send(known, "CO-1010", self.fixture.b)
        self.assertEqual(status, 200, reply)
        self.assertEqual(self.topics(reply), ["freight_charge"], reply)
        self.assertFalse(reply.get("facts"), reply)
        status, reply = self.send(known + "另外再告诉我整笔订单实际付了多少元？", "CO-1010", self.fixture.b)
        self.assertEqual(status, 200, reply)
        self.assertCountEqual(self.topics(reply), ["freight_charge", "payment"], reply)
        self.assertEqual(reply["facts"]["paid_cents"], 16600, reply)

    def test_existing_return_record_without_request_to_start_again_has_no_quote(self):
        order_id = "CO-1007"
        before = self.db_fingerprints()
        status, requested = self.send("这单我想办理退货，请问怎么发起？", order_id, self.fixture.a)
        self.assertEqual(status, 200, requested)
        self.assertEqual(requested["next_action"]["kind"], "after_sales_quote", requested)
        self.assertEqual(self.db_fingerprints(), before)
        code, data = self.fixture.request(self.base, SALES, {
            "order_id": order_id, "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "本地复验", "request_id": "v22-intent-scope",
        }, token=self.fixture.a)
        self.assertEqual(code, 201, data)
        before = self.db_fingerprints()
        for query in (
            "那张退货的单我前些时候递上去了，后面这份有什么动静吗？",
            "申请已经上传了，我想看看这次退货在你们那头有回音没有？",
        ):
            status, reply = self.send(query, order_id, self.fixture.a)
            self.assertEqual(status, 200, reply)
            self.assertEqual(self.topics(reply), ["after_sales"], reply)
            self.assertEqual(reply["facts"]["claims"][0]["status"], "submitted", reply)
            self.assertNotIn("next_action", reply, reply)
        self.assertEqual(self.db_fingerprints(), before)


class ModelSignedIntent(SignedIntent):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
