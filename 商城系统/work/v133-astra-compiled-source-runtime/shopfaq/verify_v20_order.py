"""Loopback checks for independent private readings and a public dispatch question."""

from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from verify_backend import Fixture, OPERATIONS, SALES
import verify_v18_service as service


ORDER, PRIVATE, ROOT = service.ORDER, service.PRIVATE, service.ROOT


class OrderScope(unittest.TestCase):
    model = None
    topics = staticmethod(service.LiveRequestScope.topics)
    signed = service.LiveRequestScope.signed
    public = service.LiveRequestScope.public
    db_fingerprints = service.LiveRequestScope.db_fingerprints

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v20-order-")
        self.addCleanup(scratch.cleanup)
        self.fixture = Fixture(Path(scratch.name))
        server = self.fixture.running(semantic_model=self.model)
        self.base = server.__enter__()
        self.addCleanup(server.__exit__, None, None, None)

    def make_claim(self, request_id):
        status, reply = self.fixture.request(self.base, SALES, {
            "order_id": ORDER, "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "口语售后范围验证", "request_id": request_id,
        }, token=self.fixture.a)
        self.assertEqual(status, 201, reply)
        return reply["claim"]

    def test_review_progress_has_no_shipping_or_handoff_by_inference(self):
        claim = self.make_claim("v20-review-scope")
        before = self.db_fingerprints()
        for question in (
            "那回货寄回去之后我已经交上申请了，现在审核推进到哪一环了？",
            "退件已经送到了，我前面提交的那份申请，到你们那儿审到第几关了？",
            "退件快递上显示签收，我只关心之前发的申请如今审核走到哪儿了？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question, order_id=ORDER)
                self.assertEqual(self.topics(reply), ["after_sales"], reply)
                self.assertEqual([(item["id"], item["status"]) for item in reply["facts"]["claims"]],
                                 [(claim["id"], "submitted")], reply)
                self.assertNotIn("next_action", reply, reply)
                self.assertNotIn("预计", reply["text"], reply)
        both = self.signed(
            "我退回去的那张申请如今审核推进到哪一环？另外请核对退件快递轨迹到了哪里。",
            order_id=ORDER,
        )
        self.assertIn("return_shipping", self.topics(both), both)
        self.assertIn("after_sales", self.topics(both), both)
        outbound = self.signed(
            "我退货申请已经交了作为背景。原购包裹现在配送到哪一步了？", order_id=ORDER)
        self.assertEqual(self.topics(outbound), ["shipping"], outbound)
        self.assertEqual(self.db_fingerprints(), before)

    def test_bank_receipt_uses_refund_record_with_qualified_status(self):
        claim = self.make_claim("v20-bank-receipt")
        requests = (
            "之前返还的款项，银行那头有没有把这笔记入我的账户？",
            "退回那一笔钱，原先支付的那张卡上已经显示进账了吗？",
            "那笔退款已办完没有？原卡的账单上查得到这笔回款了吗？",
        )
        before = self.db_fingerprints()
        for question in requests:
            with self.subTest(question=question, state="submitted"):
                reply = self.signed(question, order_id=ORDER)
                self.assertEqual(self.topics(reply), ["after_sales"], reply)
                self.assertIn("实际到账以支付渠道或银行账单为准", reply["text"], reply)
                self.assertNotIn("已经到账", reply["text"], reply)
                self.assertEqual(reply["facts"]["bank_receipt_status"], "unverified", reply)
                self.assertNotIn("next_action", reply, reply)
        self.assertEqual(self.db_fingerprints(), before)
        for transition in ("approve", "receive", "complete"):
            status, updated = self.fixture.request(self.base, f"{OPERATIONS}/{claim['id']}/transition", {
                "action": transition, "expected_revision": claim["revision"], "request_id": f"v20-bank-{transition}",
                "note": "模拟商城退款状态对照",
            }, operator=True)
            self.assertEqual(status, 200, updated)
            claim = updated["claim"]
        completed = self.signed(requests[0], order_id=ORDER)
        self.assertEqual(completed["facts"]["claims"][0]["status"], "completed", completed)
        self.assertEqual(completed["facts"]["bank_receipt_status"], "unverified", completed)
        self.assertNotIn("mock_refunded_cents", completed["facts"], completed)
        amount = self.signed("商城这一回退给我的钱有多少？", order_id=ORDER)
        self.assertEqual(amount["facts"]["mock_refunded_cents"], 4650, amount)
        no_bank_claim = self.signed("银行卡有没有记入一笔钱？", order_id=ORDER)
        self.assertNotIn("bank_receipt_status", no_bank_claim.get("facts", {}), no_bank_claim)
        self.assertNotIn("claims", no_bank_claim.get("facts", {}), no_bank_claim)

    def test_paid_amount_needs_its_own_line_and_scope(self):
        before = self.db_fingerprints()
        for question in (
            "L2 这件当时买下了，平均摊到每只是多少钱？",
            "订单里 L2 那一行。翻旧结算记录，这件分摊下来花了几元？",
            "SKU002 那款是这次一起买的，拆开算它的实际到手每个几块？",
        ):
            with self.subTest(question=question):
                status, reply = self.fixture.request(
                    self.base, PRIVATE, {"question": question, "order_id": "CO-1010"}, token=self.fixture.b)
                self.assertEqual(status, 200, reply)
                self.assertEqual(self.topics(reply), ["payment"], reply)
                self.assertEqual(reply["facts"]["line_id"], "L2", reply)
                self.assertEqual(reply["facts"]["paid_unit_cents"], 3600, reply)
                self.assertNotIn("paid_cents", reply["facts"], reply)
        for question in (
            "L2 那件要是现在再买，平均每只是多少钱？",
            "L2 运费那项单独划走了几块钱？",
            "L9 那一行我当时买下了，分摊下来每件是多少钱？",
        ):
            with self.subTest(question=question):
                status, reply = self.fixture.request(
                    self.base, PRIVATE, {"question": question, "order_id": "CO-1010"}, token=self.fixture.b)
                self.assertEqual(status, 200, reply)
                self.assertFalse({"paid_cents", "paid_unit_cents"} & reply.get("facts", {}).keys(), reply)
        deictic = self.signed("这笔订单里每件当初实付了多少钱？", order_id=ORDER)
        self.assertEqual(deictic["facts"]["paid_unit_cents"], 4650, deictic)
        no_unique = self.fixture.request(
            self.base, PRIVATE, {"question": "这笔订单里每件当初实付了多少钱？", "order_id": "CO-1010"},
            token=self.fixture.b)[1]
        self.assertEqual(no_unique.get("missing"), ["line_id"], no_unique)
        self.assertEqual(self.db_fingerprints(), before)

    def test_public_dispatch_keeps_independent_specification(self):
        specification = "岚际运动壶提环款的容量是多少？"
        shipping = "我付款后最迟几小时能发货？"
        for endpoint in service.PUBLIC:
            for question in (specification + shipping, shipping + specification):
                with self.subTest(endpoint=endpoint, question=question):
                    reply = self.public(endpoint, question)
                    self.assertCountEqual(self.topics(reply), ["specification", "shipping"], reply)
                    leaves = {part["topic"]: part for part in reply["parts"]}
                    self.assertEqual(leaves["specification"]["facts"]["answer_value"], 550, reply)
                    self.assertEqual(leaves["shipping"]["facts"]["dispatch_hours"], 24, reply)
                    self.assertEqual(len(reply["citations"]), 2, reply)
                    for citation in reply["citations"]:
                        endpoint_query = "/api/evidence?" + urlencode(
                            {key: citation[key] for key in ("id", "version")})
                        code, document = self.fixture.request(self.base, endpoint_query)
                        self.assertEqual(code, 200, document)
                        self.assertTrue(document.get("body"), document)

    def test_public_policy_and_scope_keep_the_selected_variant(self):
        spec, shipping = "整件承重上限是多少？", "我付款后最迟几小时能发货？"
        product, variant = "pb0466eb976834ea0", "抽屉版"
        for endpoint in service.PUBLIC:
            for question, selected in ((spec + shipping, True), (shipping + spec, True),
                                       ("齐川显示器台抽屉版，" + shipping + spec, False)):
                with self.subTest(endpoint=endpoint, question=question, selected=selected):
                    if endpoint == service.PUBLIC[0]:
                        body = {"messages": [{"role": "user", "content": question}],
                                "context": {"knowledge_product_id": product, "knowledge_variant": variant}
                                if selected else {}}
                    else:
                        body = {"question": question}
                        if selected:
                            body.update(product_id=product, variant=variant)
                    status, reply = self.fixture.request(self.base, endpoint, body)
                    self.assertEqual(status, 200, reply)
                    self.assertCountEqual(self.topics(reply), ["specification", "shipping"], reply)
                    leaves = {part["topic"]: part for part in reply["parts"]}
                    self.assertEqual(leaves["specification"]["facts"]["knowledge_variant"], variant, reply)
                    self.assertEqual(leaves["specification"]["facts"]["answer_value"], 20, reply)
                    self.assertEqual(leaves["shipping"]["facts"]["dispatch_hours"], 24, reply)
        only_policies = self.public(service.PUBLIC[1], "付款后多久发货？你这儿要怎么开电子发票？")
        self.assertCountEqual(self.topics(only_policies), ["shipping", "invoice"], only_policies)

    def test_both_amount_and_claim_evidence_respect_owner_gate(self):
        before = self.db_fingerprints()
        for question in (
            "我退回去后提过的申请审核推进到哪一步了？",
            "退过的款项，银行有没有记入这笔钱？",
            "L1 这件成交时候每个摊下来花了多少钱？",
        ):
            with self.subTest(question=question):
                body = {"question": question, "order_id": ORDER}
                guest = self.fixture.request(self.base, PRIVATE, body)
                foreign = self.fixture.request(self.base, PRIVATE, body, token=self.fixture.b)
                unknown = self.fixture.request(
                    self.base, PRIVATE, dict(body, order_id="CO-9999"), token=self.fixture.b)
                self.assertEqual(guest[0], 401)
                self.assertEqual(foreign[0], 404)
                self.assertEqual(foreign, unknown)
        self.assertEqual(self.db_fingerprints(), before)


class ModelOrderScope(OrderScope):
    model = ROOT / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
