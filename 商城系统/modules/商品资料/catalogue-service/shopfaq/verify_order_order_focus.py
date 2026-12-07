"""Check which amount an authenticated buyer asks for across short clauses."""

from pathlib import Path
import unittest

import verify_v20_order as previous


class PaymentFocus(unittest.TestCase):
    model = None
    setUp = previous.OrderScope.setUp
    topics = staticmethod(previous.OrderScope.topics)
    db_fingerprints = previous.OrderScope.db_fingerprints

    def reply(self, question, token):
        return self.fixture.request(self.base, previous.PRIVATE, {"question": question, "order_id": "CO-1010"},
                                    token=token)

    def test_selected_order_line_survives_context_and_pays_its_own_total(self):
        before = self.db_fingerprints()
        for question, line, cents in (
            ("L1 那一行两件已经买下了。翻翻以前的账，合起来当时刷出去多少钱？", "L1", 13000),
            ("我要核对的是 L2 这行。先看旧的交易记录。那次从我这里扣走了多少元？", "L2", 3600),
            ("只看订单里的 L2。等我翻翻收据。就是当时从我这里划走几元？", "L2", 3600),
        ):
            with self.subTest(question=question):
                status, reply = self.reply(question, self.fixture.b)
                self.assertEqual(status, 200, reply)
                self.assertEqual(self.topics(reply), ["payment"], reply)
                self.assertEqual(reply["facts"]["line_id"], line, reply)
                self.assertEqual(reply["facts"]["line_paid_cents"], cents, reply)
                self.assertNotIn("paid_cents", reply["facts"], reply)
        self.assertEqual(self.db_fingerprints(), before)

    def test_explicit_whole_order_and_independent_fee_do_not_inherit_line(self):
        before = self.db_fingerprints()
        question = "我要核对的是 L2 这行，这件买下时从我卡里划走了多少元？另外全单实际一共付了多少元？"
        status, reply = self.reply(question, self.fixture.b)
        self.assertEqual(status, 200, reply)
        self.assertCountEqual(self.topics(reply), ["payment", "payment"], reply)
        facts = [part["facts"] for part in reply["parts"]]
        self.assertEqual(sorted([row.get("line_paid_cents", row.get("paid_cents")) for row in facts]), [3600, 16600],
                         reply)
        question = "我看到订单里有 L1 两件。等我翻到物流费用这栏，那次从我这里扣掉了几元？"
        status, reply = self.reply(question, self.fixture.b)
        self.assertEqual(status, 200, reply)
        self.assertEqual(self.topics(reply), ["freight_charge"], reply)
        self.assertTrue(all(not item.get("facts") for item in reply.get("parts", [reply])), reply)
        self.assertEqual(self.reply(question, self.fixture.a)[0], 404)
        self.assertEqual(self.reply(question, None)[0], 401)
        self.assertEqual(self.db_fingerprints(), before)


class ModelPaymentFocus(PaymentFocus):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
