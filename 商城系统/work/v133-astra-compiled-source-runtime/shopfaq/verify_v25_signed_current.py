"""Read only the current, requested private order topics in natural language."""

from pathlib import Path
import unittest

import verify_v23_signed_routing as previous


PAID = "这单当时的实付总额是多少元？"
APPROVAL = "我提交的退货申请到审批那关，有没有给出决定？"
RETURN = "帮我核对退件的运单目前到哪了？"


class SignedCurrentRequests(unittest.TestCase):
    model = None
    setUp = previous.SignedRouting.setUp
    send = previous.SignedRouting.send
    order_reply = previous.SignedRouting.order_reply
    topics = staticmethod(previous.SignedRouting.topics)
    seed_claim = previous.SignedRouting.seed_claim
    db_fingerprints = previous.SignedRouting.db_fingerprints

    def assert_topics(self, reply, expected):
        self.assertCountEqual(self.topics(reply), expected, reply)

    def test_named_withdrawal_preserves_unrelated_payment_or_tracking(self):
        self.seed_claim()
        before = self.db_fingerprints()
        for question, expected in (
            ("原想核对退货申请审批结果，那块先搁置。" + PAID, ["payment"]),
            ("退款到账我就先不追了，帮我核对全单买的时候付掉了多少钱？", ["payment"]),
            ("退款进度我有单独渠道，今天不劳查了；请报一下买下全单时的实付金额。", ["payment"]),
            ("实付金额一项先不用报，帮我查一下原购包裹物流到哪了？", ["shipping"]),
            (PAID + "实付那个问题我先作废。请核对我寄回去这包的承运轨迹。", ["return_shipping"]),
            ("我不需要知道退款到了没，只想核对全单实付款是多少元？", ["payment"]),
            ("退款到账先不追了我只想查全单实付多少钱？", ["payment"]),
            ("我不想知道退款到了没但是现在只核对全单实付多少元？", ["payment"]),
            ("先不看退件的运单，我要知道那份退货申请是不是已经审结。", ["after_sales"]),
        ):
            with self.subTest(question=question):
                reply = self.order_reply(question)
                self.assert_topics(reply, expected)
                if expected == ["payment"]:
                    self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
                    self.assertNotIn("claims", reply["facts"], reply)
                else:
                    self.assertNotIn("paid_cents", reply.get("facts", {}), reply)
        self.assertEqual(self.db_fingerprints(), before)

    def test_withdrawal_only_neither_reads_a_private_topic_nor_reopens_generic_policy(self):
        self.seed_claim()
        before = self.db_fingerprints()
        for question in (
            "我已决定不再查询这单的实付金额。",
            "不用回复那笔退款到没到账的事。",
            "原购包裹的物流这次请别回答。",
        ):
            with self.subTest(question=question):
                reply = self.order_reply(question)
                self.assertFalse(reply.get("facts"), reply)
                self.assertFalse(reply.get("next_actions"), reply)
                self.assertNotIn("next_action", reply, reply)
                self.assertEqual(reply["action"], "uncovered", reply)
        self.assertEqual(self.db_fingerprints(), before)

    def test_live_approval_and_new_request_do_not_read_as_each_other(self):
        claim = self.seed_claim()
        before = self.db_fingerprints()
        lookup = self.order_reply("退件那边已经进仓，那个情况只作背景。" + APPROVAL)
        self.assert_topics(lookup, ["after_sales"])
        self.assertEqual([item["id"] for item in lookup["facts"]["claims"]], [claim], lookup)
        self.assertNotIn("next_action", lookup, lookup)
        restart = "我现在还打算另起一份新的退货申请，麻烦告诉我怎么提交。"
        both = self.order_reply(APPROVAL + restart)
        self.assert_topics(both, ["after_sales", "after_sales"])
        self.assertEqual([item["id"] for item in both["parts"][0]["facts"]["claims"]], [claim], both)
        self.assertEqual(both["parts"][1]["next_action"]["kind"], "after_sales_quote", both)
        self.assertFalse(both["parts"][1]["facts"].get("claims"), both)
        first_is_deferred = self.order_reply(APPROVAL + "审批这块先搁一搁。" + restart)
        self.assert_topics(first_is_deferred, ["after_sales"])
        self.assertEqual(first_is_deferred["next_action"]["kind"], "after_sales_quote", first_is_deferred)
        self.assertFalse(first_is_deferred["facts"].get("claims"), first_is_deferred)
        after_background = self.order_reply("前一张售后申请仅是前情；我确实准备从头再发一份退货申请，"
                                            "这回先帮我核对能不能提交。")
        self.assert_topics(after_background, ["after_sales"])
        self.assertEqual(after_background["next_action"]["kind"], "after_sales_quote", after_background)
        self.assertNotIn("claims", after_background["facts"], after_background)
        self.assertEqual(self.db_fingerprints(), before)

    def test_selected_return_tracking_does_not_add_an_unrequested_claim(self):
        claim = self.seed_claim()
        before = self.db_fingerprints()
        for question in (RETURN, "退货申请上回交过了，只问我退回去的包裹现在送到哪儿。"):
            with self.subTest(question=question):
                reply = self.order_reply(question)
                self.assert_topics(reply, ["return_shipping"])
                self.assertNotIn("claims", reply.get("facts", {}), reply)
                self.assertEqual(self.send(question, "CO-1007", None)[0], 401)
                denied = self.send(question, "CO-1007", self.fixture.b)
                missing = self.send(question, "CO-9999", self.fixture.b)
                self.assertEqual(denied[0], 404, denied)
                self.assertEqual(denied, missing)
        actual = self.order_reply(RETURN + APPROVAL)
        self.assert_topics(actual, ["return_shipping", "after_sales"])
        self.assertEqual([item["id"] for item in actual["facts"]["claims"]], [claim], actual)
        for question in (
            "之前那份申请先别查。请查退件物流到哪了？",
            "当初的实付这次先留空。返给商家的退件物流最后到哪里了？",
        ):
            with self.subTest(question=question):
                status, tracked = self.send(question, "CO-1010", self.fixture.b)
                self.assertEqual(status, 200, tracked)
                self.assert_topics(tracked, ["return_shipping"])
                self.assertEqual(tracked["facts"]["direction"], "return", tracked)
                self.assertEqual(tracked["facts"]["parcels"][0]["status"], "仓库实收", tracked)
                self.assertNotIn("paid_cents", tracked["facts"], tracked)
                self.assertNotIn("claims", tracked["facts"], tracked)
        self.assertEqual(self.db_fingerprints(), before)

    def test_reopening_explicit_query_preserves_purchase_amount(self):
        before = self.db_fingerprints()
        reply = self.order_reply("原本打算查实付总额，那项先略过。现在改主意，" + PAID)
        self.assert_topics(reply, ["payment"])
        self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
        self.assertEqual(self.db_fingerprints(), before)


class OriginalModelSignedCurrentRequests(SignedCurrentRequests):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
