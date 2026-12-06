"""Real HTTP checks for conversational statements of signed purchase and refund queries."""

import unittest

from verify_backend import OPERATIONS, SALES
import verify_v18_service as service


ORDER, PRIVATE, ROOT = service.ORDER, service.PRIVATE, service.ROOT


class PrivateLanguage(unittest.TestCase):
    model = None
    setUpClass = classmethod(service.LiveRequestScope.setUpClass.__func__)
    topics = staticmethod(service.LiveRequestScope.topics)
    db_fingerprints = service.LiveRequestScope.db_fingerprints
    signed = service.LiveRequestScope.signed

    def test_selected_order_charged_total_and_scope(self):
        before = self.db_fingerprints()
        for question in (
            "一次买下来的款到底总共走了我多少元？",
            "这一单买下来的时候，钱包里一共出去了几多钱？",
            "这次下单加起来掏掉我几个钱？",
            "当时从我这边总共实际划掉多少？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=ORDER)
                self.assertEqual(self.topics(reply), ["payment"], reply)
                self.assertEqual(reply["action"], "answer", reply)
                self.assertEqual(reply["source"]["id"], ORDER, reply)
                self.assertEqual(reply["facts"]["amount_scope"], "order", reply)
                self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
                denied = self.fixture.request(
                    self.base, PRIVATE, {"question": question, "order_id": ORDER}, token=self.fixture.b)
                unknown = self.fixture.request(
                    self.base, PRIVATE, {"question": question, "order_id": "CO-9999"}, token=self.fixture.b)
                self.assertEqual(denied, unknown)
                self.assertEqual(denied[0], 404)
                self.assertEqual(401, self.fixture.request(
                    self.base, PRIVATE, {"question": question, "order_id": ORDER})[0])
        self.assertEqual(self.db_fingerprints(), before)

    def test_distinguish_line_from_order_and_keep_independent_shipment(self):
        reply = self.signed("L1 摊下来一只掏了几多钱？顺手也查原购包裹签收了没有。", order_id=ORDER)
        self.assertCountEqual(self.topics(reply), ["payment", "shipping"], reply)
        self.assertEqual(reply["facts"]["amount_scope"], "line", reply)
        self.assertEqual(reply["facts"]["paid_unit_cents"], 4650, reply)
        self.assertNotIn("paid_cents", reply["facts"], reply)
        mixed = self.signed(f"{ORDER} 那回买下来合起来划走几元，另外 L1 每个实际掏了多少钱？")
        self.assertCountEqual(self.topics(mixed), ["payment", "payment"], mixed)
        self.assertCountEqual([part["facts"]["amount_scope"] for part in mixed["parts"]], ["order", "line"], mixed)
        not_selected = self.signed(f"{ORDER} L9 摊下来每个掏了几多钱？")
        self.assertEqual(not_selected.get("missing"), ["line_id"], not_selected)
        self.assertNotIn("paid_cents", not_selected["facts"], not_selected)

    def test_do_not_confuse_charge_due_asking_price_or_freight(self):
        for question in (
            "这次下单总共还得掏出去几多钱？",
            "回头重买照这个促销预计再从我这儿划掉多少？",
            "这次买下来标价原本是多少？",
            "L1 这个货现在卖多少钱？",
            "那回单独运费从我账户走了几多钱？",
            "我钱包里头剩余多少钱？",
            "那会儿售后审批已经走了多少次？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=ORDER)
                self.assertFalse({"paid_cents", "paid_unit_cents", "line_paid_cents"} & reply.get("facts", {}).keys(), reply)
        pending = self.signed("这次买下来总共有没有给出去多少钱？",
                              order_id="CO-1001", as_of="2026-09-16")
        self.assertEqual(self.topics(pending), ["payment"], pending)
        self.assertIn("暂无付款记录", pending["text"], pending)
        self.assertEqual(pending["facts"]["paid"], False, pending)
        self.assertEqual(pending["facts"]["paid_cents"], 0, pending)
        self.assertEqual(pending["source"]["as_of"], "2026-09-16", pending)

    def test_claim_stage_and_payment_receipt_are_read_only(self):
        status, reply = self.fixture.request(self.base, SALES, {
            "order_id": ORDER, "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "回放口语售后阶段", "request_id": "v19-private-sample",
        }, token=self.fixture.a)
        self.assertEqual(status, 201, reply)
        claim = reply["claim"]
        before = self.db_fingerprints()
        for question in (
            "货我寄回去了，之前交的退单现在轮到哪一步？",
            "我前面递的售后单你们批没批？",
            "退东西那张单现在办到哪儿了？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=ORDER)
                self.assertEqual(self.topics(reply), ["after_sales"], reply)
                self.assertEqual([(item["id"], item["status"]) for item in reply["facts"]["claims"]],
                                 [(claim["id"], "submitted")], reply)
                self.assertNotIn("next_action", reply, reply)
        amount_query = "退回来的钱原来付的那个账户进没进？"
        pending = self.signed(amount_query, order_id=ORDER)
        self.assertEqual(self.topics(pending), ["after_sales"], pending)
        self.assertIn("实际到账以支付渠道或银行账单为准", pending["text"], pending)
        self.assertEqual(pending["facts"]["bank_receipt_status"], "unverified", pending)
        self.assertNotIn("已到账", pending["text"], pending)
        self.assertEqual(self.db_fingerprints(), before)
        for action in ("approve", "receive", "complete"):
            status, reply = self.fixture.request(self.base, f"{OPERATIONS}/{claim['id']}/transition", {
                "action": action, "expected_revision": claim["revision"], "request_id": f"v19-private-{action}",
                "note": "回放口语售后阶段",
            }, operator=True)
            self.assertEqual(status, 200, reply)
            claim = reply["claim"]
        settled = self.signed("商城这次返给我几多钱了？", order_id=ORDER)
        self.assertEqual(self.topics(settled), ["after_sales"], settled)
        self.assertEqual(settled["facts"]["mock_refunded_cents"], 4650, settled)
        received = self.signed(amount_query, order_id=ORDER)
        self.assertIn("实际到账以支付渠道或银行账单为准", received["text"], received)
        self.assertEqual(received["facts"]["bank_receipt_status"], "unverified", received)
        self.assertNotIn("已到账", received["text"], received)

    def test_claim_reads_are_bound_to_the_requested_line(self):
        order = "CO-1010"
        token = self.fixture.b
        claims = {}
        for line_id in ("L1", "L2"):
            status, reply = self.fixture.request(self.base, SALES, {
                "order_id": order, "line_id": line_id, "quantity": 1, "kind": "return", "opened": False,
                "reason": "分行售后查询对照", "request_id": f"v19-private-scope-{line_id}",
            }, token=token)
            self.assertEqual(201, status, reply)
            claims[line_id] = reply["claim"]["id"]
        before = self.db_fingerprints()
        status, reply = self.fixture.request(self.base, PRIVATE, {
            "question": "L1 摊下来一件掏了几多钱？再问 L2 那份退单批没批？", "order_id": order,
        }, token=token)
        self.assertEqual(200, status, reply)
        self.assertCountEqual(self.topics(reply), ["payment", "after_sales"], reply)
        parts = {part["topic"]: part for part in reply["parts"]}
        self.assertEqual(parts["payment"]["facts"]["paid_unit_cents"], 6500, reply)
        self.assertEqual([item["id"] for item in parts["after_sales"]["facts"]["claims"]], [claims["L2"]], reply)
        status, reply = self.fixture.request(self.base, PRIVATE, {
            "question": "L9 那份退单批没批？", "order_id": order,
        }, token=token)
        self.assertEqual(200, status, reply)
        self.assertEqual(reply.get("missing"), ["line_id"], reply)
        self.assertNotIn("claims", reply.get("facts", {}), reply)
        self.assertEqual(before, self.db_fingerprints())

    def test_unrelated_transaction_and_foreign_copied_order(self):
        context = '邻居把聊天记录复制给我：「CO-1002 这笔订单实际付了多少？」'
        own = self.signed(f"{context}这句只作背景。这次下单加起来掏掉我几个钱？", order_id=ORDER)
        self.assertEqual(own["facts"]["paid_cents"], 9300, own)
        adopted = f"{context}这个问题我也想请你回答。这次下单加起来掏掉我几个钱？"
        response = self.fixture.request(self.base, PRIVATE, {"question": adopted, "order_id": ORDER}, token=self.fixture.a)
        self.assertEqual(response[0], 404, response)
        no_selection = self.signed("这单买下来到底总共走了我多少元？")
        self.assertEqual(no_selection.get("missing"), ["order_id"], no_selection)


class PrivateLanguageOriginalModel(PrivateLanguage):
    model = ROOT / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
