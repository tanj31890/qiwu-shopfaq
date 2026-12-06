"""HTTP checks for coordinated requests and authenticated transaction intent."""

from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, Fixture, OPERATIONS, SALES


PRIVATE = BASE + "/chat"
ENDPOINTS = ("/api/chat", BASE + "/knowledge")
ORDER = "CO-1007"
SPEC = "拾光素描夹拉链款的单件净重是多少"


class TransactionAndRequestScope(unittest.TestCase):
    model = None

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v17-service-")
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Fixture(Path(scratch.name))
        server = cls.fixture.running(semantic_model=cls.model)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def public(self, path, question):
        payload = {"messages": [{"role": "user", "content": question}], "context": {}} if path == ENDPOINTS[0] else {
            "question": question}
        status, reply = self.fixture.request(self.base, path, payload)
        self.assertEqual(status, 200, reply)
        return reply

    def signed(self, question):
        status, reply = self.fixture.request(self.base, PRIVATE, {"question": question}, token=self.fixture.a)
        self.assertEqual(status, 200, reply)
        return reply

    @staticmethod
    def topics(reply):
        return [part.get("topic") for part in reply.get("parts", [reply])]

    def assert_access_boundary(self, question):
        payload = {"question": question}
        self.assertEqual(self.fixture.request(self.base, PRIVATE, payload)[0], 401)
        other = self.fixture.request(self.base, PRIVATE, payload, token=self.fixture.b)
        self.assertEqual(404, other[0])
        self.assertEqual(other, self.fixture.request(
            self.base, PRIVATE, {"question": question.replace(ORDER, "CO-9999")}, token=self.fixture.b))

    def test_public_coordinated_questions_have_independent_evidence(self):
        for route in ENDPOINTS:
            for question in (
                f"我想同时问付款后多久发货和{SPEC}。",
                f"请告诉我{SPEC}，以及付款以后通常几天发货。",
            ):
                with self.subTest(route=route, question=question):
                    reply = self.public(route, question)
                    self.assertCountEqual(self.topics(reply), ["shipping", "specification"], reply)
                    self.assertEqual(reply["facts"]["dispatch_hours"], 24, reply)
                    self.assertIn("answer_value", reply["facts"], reply)
                    self.assertEqual(len(reply["citations"]), 2, reply)
                    for ref in reply["citations"]:
                        status, source = self.fixture.request(self.base, "/api/evidence?" +
                                                              urlencode({key: ref[key] for key in ("id", "version")}))
                        self.assertEqual(status, 200, source)
                        self.assertTrue(source["body"], source)

    def test_reported_public_question_only_routes_if_readopted(self):
        for route in ENDPOINTS:
            for introduction, adoption in (
                ("有人在群消息里问了一句", "这句也是我这回要核实的"),
                ("前面有人转给我的聊天原文是", "我也正想问这件事"),
            ):
                for current in ("这里只拿来举例", adoption):
                    with self.subTest(route=route, intro=introduction, current=current):
                        question = f"{introduction}《付款后通常几天发货？》{current}。顺便问一下{SPEC}？"
                        reply = self.public(route, question)
                        expected = ["shipping", "specification"] if current == adoption else ["specification"]
                        self.assertCountEqual(self.topics(reply), expected, reply)
                        self.assertIn("answer_value", reply["facts"], reply)

    def test_explicit_order_total_from_past_settlement_language(self):
        for question in (
            f"{ORDER} 那天从我这里过账的总额要对账，你们最终收进来多少钱来着？",
            f"{ORDER} 这笔是已买的，我对账要看这次实际划走的总数是多少。",
            f"想核对{ORDER}这一笔交易，当初你们到底实际收了我多少元？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question)
                self.assertEqual(self.topics(reply), ["payment"], reply)
                self.assertEqual(reply["facts"]["amount_scope"], "order", reply)
                self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
                self.assertEqual(reply["source"]["id"], ORDER, reply)
                self.assert_access_boundary(question)

    def test_order_amount_intent_respects_line_freight_and_future_price(self):
        line = self.signed(f"{ORDER} 的 L1 那一件，当初你们到底实际收了我多少元？")
        self.assertEqual(line["facts"]["amount_scope"], "line", line)
        self.assertNotIn("paid_cents", line["facts"], line)
        for question in (
            f"{ORDER} 现在重买的话，按这次折扣结算你们会收进来多少钱？",
            f"{ORDER} 现在需要补寄的话，运费还要划走我多少元？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question)
                self.assertFalse({"paid_cents", "paid_unit_cents"} & reply.get("facts", {}).keys(), reply)

    def test_refund_question_suppresses_incidental_shipment_but_preserves_real_request(self):
        code, created = self.fixture.request(self.base, SALES, {
            "order_id": ORDER, "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "复核原路退款记录", "request_id": "v17-refund-read",
        }, token=self.fixture.a)
        self.assertEqual(code, 201, created)
        claim_id = created["claim"]["id"]
        for question in (
            f"我退货那一笔的款还没见，{ORDER} 原卡返了不？我就想核对钱那头走到哪。",
            f"{ORDER} 原来的包裹早就签收了。售后退的款回原付款渠道了吗？",
            f"{ORDER} 退回的钱我卡里没看到，这笔返款处理到哪一步了？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question)
                self.assertEqual(self.topics(reply), ["after_sales"], reply)
                self.assertEqual([(c["id"], c["status"]) for c in reply["facts"]["claims"]], [(claim_id, "submitted")], reply)
                self.assertNotIn("已签收", reply["text"], reply)
                self.assertNotIn("已到账", reply["text"], reply)
                self.assert_access_boundary(question)
        mixed = self.signed(f"{ORDER} 原卡有没有返款？顺便查一下原购包裹物流签收了没。")
        self.assertCountEqual(self.topics(mixed), ["shipping", "after_sales"], mixed)
        pending = self.signed(f"{ORDER} 已退了多少钱？")
        self.assertEqual(pending["facts"]["mock_refunded_cents"], 0, pending)
        final = created["claim"]
        for action in ("approve", "receive", "complete"):
            status, transition = self.fixture.request(self.base, f"{OPERATIONS}/{claim_id}/transition", {
                "action": action, "expected_revision": final["revision"], "request_id": f"v17-read-{action}",
                "note": "模拟退款验收记录",
            }, operator=True)
            self.assertEqual(200, status, transition)
            final = transition["claim"]
        amount = self.signed(f"{ORDER} 实际退了多少钱？")
        self.assertEqual(amount["facts"]["mock_refunded_cents"], 4650, amount)
        self.assertIn("实际到账以支付渠道或银行账单为准", amount["text"], amount)

    def test_refund_without_a_claim_does_not_create_one(self):
        def db_state():
            return {file.name: sha256(file.read_bytes()).hexdigest()
                    for file in self.fixture.root.glob("*.sqlite3*")}

        before = db_state()
        for _ in range(2):
            reply = self.signed("CO-1001 上次退货那一笔的款，原卡返了不？")
            self.assertEqual(self.topics(reply), ["after_sales"], reply)
            self.assertEqual(reply["facts"]["claims"], [], reply)
        self.assertEqual(db_state(), before)


class OriginalModelService(TransactionAndRequestScope):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
