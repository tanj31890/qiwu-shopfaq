"""Loopback checks for oral settlement, freight, and approval scope."""

from pathlib import Path
import unittest

import verify_v20_order as previous


class ServiceScope(unittest.TestCase):
    model = None
    setUp = previous.OrderScope.setUp
    topics = staticmethod(previous.OrderScope.topics)
    signed = previous.OrderScope.signed
    make_claim = previous.OrderScope.make_claim
    db_fingerprints = previous.OrderScope.db_fingerprints

    def test_completed_purchase_total_has_own_scope(self):
        before = self.db_fingerprints()
        for question in (
            "那一单当初结清了。那天凑在一笔里，一共从我钱包出去多少？",
            "我在核那张已结账的单子，这笔买卖到底总共出了我几多钱？",
            "那回的账已经清掉了。全部算在一起，我那会儿实打实出了多少钱？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=previous.ORDER)
                self.assertEqual(self.topics(reply), ["payment"], reply)
                self.assertEqual(reply.get("facts", {}).get("amount_scope"), "order", reply)
                self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
        for question in (
            "假如把这些再加购一回，我下次一共要出多少钱？",
            "那一单已经结清了。下次从我的钱包里出去多少？",
            "我问的是钱包现在还剩多少？",
            "这一单如果还能退掉，会返还多少钱？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=previous.ORDER)
                self.assertNotIn("paid_cents", reply.get("facts", {}), reply)
                self.assertNotIn("paid_unit_cents", reply.get("facts", {}), reply)
        self.assertEqual(self.db_fingerprints(), before)

    def test_approval_after_parcel_event_does_not_infer_tracking(self):
        claim = self.make_claim("v21-approval-bound")
        before = self.db_fingerprints()
        for question in (
            "退件物流上写已经签收之后我交的售后申请到底批下来了没？",
            "退件物流那头显示已经签收以后我提交的售后申请审批走到哪里了？",
            "东西退回仓库那边了。我先前交了申请，就问审核那头已经给结论了么？",
            "回寄的东西已经入库，我把申请发过去了。想确认单子是否已经审结？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=previous.ORDER)
                self.assertEqual(self.topics(reply), ["after_sales"], reply)
                self.assertEqual({row["id"] for row in reply["facts"]["claims"]}, {claim["id"]}, reply)
                self.assertEqual(reply["facts"]["claims"][0]["status"], "submitted", reply)
                self.assertNotIn("next_action", reply, reply)
                self.assertNotIn("预计", reply["text"], reply)
        question = "售后申请审核那边给结论了么？另外帮我查退件的运单现在走到哪里了。"
        both = self.signed(question, order_id=previous.ORDER)
        self.assertIn("return_shipping", self.topics(both), both)
        self.assertIn("after_sales", self.topics(both), both)
        self.assertEqual(self.db_fingerprints(), before)

    def test_freight_service_fee_and_paid_order_are_independent(self):
        before = self.db_fingerprints()
        for question in (
            "这单邮寄服务那部分费用当时单扣我几元？",
            "查这笔单之前付的寄送服务费是多少钱？",
            "邮递的费用我在对账。那会儿从我卡上收取了多少元？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=previous.ORDER)
                self.assertEqual(self.topics(reply), ["freight_charge"], reply)
                self.assertEqual(reply["action"], "uncovered", reply)
                self.assertFalse(reply.get("facts"), reply)
        question = "邮寄服务费实际单收多少？另外请核对这个订单总的实付有多少元？"
        mixed = self.signed(question, order_id=previous.ORDER)
        self.assertCountEqual(self.topics(mixed), ["payment", "freight_charge"], mixed)
        self.assertEqual(mixed["facts"]["paid_cents"], 9300, mixed)
        self.assertEqual(mixed["facts"]["amount_scope"], "order", mixed)
        body = {"question": question, "order_id": previous.ORDER}
        self.assertEqual(self.fixture.request(self.base, previous.PRIVATE, body)[0], 401)
        denied = self.fixture.request(self.base, previous.PRIVATE, body, token=self.fixture.b)
        unknown = self.fixture.request(
            self.base, previous.PRIVATE, {**body, "order_id": "CO-9999"}, token=self.fixture.b)
        self.assertEqual(denied, unknown)
        self.assertEqual(denied[0], 404)
        self.assertEqual(self.db_fingerprints(), before)


class ModelServiceScope(ServiceScope):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
