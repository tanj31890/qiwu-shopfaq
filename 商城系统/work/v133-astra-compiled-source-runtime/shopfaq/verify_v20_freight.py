"""Keep historical parcel charges separate from a completed order's paid amount."""

from pathlib import Path
import unittest

import verify_v18_service as service


class HistoricalFreight(unittest.TestCase):
    model = None
    setUpClass = classmethod(service.LiveRequestScope.setUpClass.__func__)
    signed = service.LiveRequestScope.signed
    topics = staticmethod(service.LiveRequestScope.topics)
    db_fingerprints = service.LiveRequestScope.db_fingerprints

    def test_historical_freight_is_bound_to_the_charge_premise(self):
        before = self.db_fingerprints()
        for question in (
            "账单上寄件费那一项，我付好钱后那时合计出了几元？",
            "当时下单的配送费我在核账，完成结账那会儿实际从我这边扣了多少钱？",
            "这笔已经买完了，我想查收件那一次的快递费用合计扣了多少元？",
            "看一下那笔订单的物流费用。那会儿结账完成，实际走了几块钱？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=service.ORDER)
                self.assertEqual(self.topics(reply), ["freight_charge"], reply)
                part = reply.get("parts", [reply])[0]
                self.assertEqual(part["action"], "uncovered", reply)
                self.assertNotIn("paid_cents", part.get("facts", {}), reply)
                self.assertNotIn("93.00", reply["text"], reply)
                self.assertIn("运费明细", part["text"], reply)
                self.assertIn("订单结算", part["text"], reply)
        self.assertEqual(before, self.db_fingerprints())

    def test_independent_total_survives_freight_request_and_access_control(self):
        question = "那笔寄送费单独扣了多少钱？另外请查全单实付总额是多少元？"
        reply = self.signed(question, order_id=service.ORDER)
        self.assertCountEqual(self.topics(reply), ["payment", "freight_charge"], reply)
        self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
        payload = {"question": question, "order_id": service.ORDER}
        self.assertEqual(self.fixture.request(self.base, service.PRIVATE, payload)[0], 401)
        self.assertEqual(self.fixture.request(self.base, service.PRIVATE, payload, token=self.fixture.b)[0], 404)


class ModelHistoricalFreight(HistoricalFreight):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
