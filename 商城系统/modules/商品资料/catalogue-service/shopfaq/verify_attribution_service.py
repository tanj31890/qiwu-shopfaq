"""Loopback checks for copied context, signed settlement, and requested claim scope."""

from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, Fixture, SALES


ORDER = "CO-1007"
PRIVATE = BASE + "/chat"
PUBLIC = ("/api/chat", BASE + "/knowledge")
ROOT = Path(__file__).resolve().parent


class LiveRequestScope(unittest.TestCase):
    model = None

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v18-service-")
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Fixture(Path(scratch.name))
        server = cls.fixture.running(semantic_model=cls.model)
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    @staticmethod
    def topics(reply):
        return [part["topic"] for part in reply.get("parts", [reply]) if "topic" in part]

    def public(self, endpoint, question):
        payload = ({"messages": [{"role": "user", "content": question}], "context": {}}
                   if endpoint == PUBLIC[0] else {"question": question})
        status, reply = self.fixture.request(self.base, endpoint, payload)
        self.assertEqual(status, 200, reply)
        return reply

    def signed(self, question, **payload):
        status, reply = self.fixture.request(self.base, PRIVATE, {"question": question, **payload}, token=self.fixture.a)
        self.assertEqual(status, 200, reply)
        return reply

    def require_order_isolation(self, question):
        self.assertEqual(self.fixture.request(self.base, PRIVATE, {"question": question})[0], 401)
        other = self.fixture.request(self.base, PRIVATE, {"question": question}, token=self.fixture.b)
        unknown = self.fixture.request(
            self.base, PRIVATE, {"question": question.replace(ORDER, "CO-9999")}, token=self.fixture.b)
        self.assertEqual(404, other[0], other)
        self.assertEqual(other, unknown)

    def test_copied_background_and_explicit_readoption(self):
        for endpoint in PUBLIC:
            for intro, quote, background, adoption in (
                ("邻居把聊天记录复制给我：", "「在这里买单后门店多久发出？」", "这句只是说明背景", "这个问题我也想请你回答"),
                ("室友把原帖截图发给我：", "付款后通常几天发货？", "这段仅是用来交代背景", "这件事我也想确认"),
                ("同桌把原话粘贴给我：", "“付款后多久发货？”", "这句话只是给你作参考", "我也想确认这个问题"),
            ):
                for phrase in (background, adoption):
                    request = f"{intro}{quote}{phrase}。我想查拾光素描夹拉链款自己有多少克。"
                    with self.subTest(endpoint=endpoint, request=request):
                        reply = self.public(endpoint, request)
                        expected = ["specification"] if phrase == background else ["shipping", "specification"]
                        self.assertCountEqual(self.topics(reply), expected, reply)
                        self.assertEqual(reply["facts"]["answer_value"], 320, reply)
                        self.assertEqual(len(reply["citations"]), len(expected), reply)
                        for ref in reply["citations"]:
                            endpoint_query = "/api/evidence?" + urlencode({key: ref[key] for key in ("id", "version")})
                            status, source = self.fixture.request(self.base, endpoint_query)
                            self.assertEqual(status, 200, source)
                            self.assertTrue(source.get("body"), source)

    def test_copied_foreign_order_reference_only_active_on_readoption(self):
        context = '邻居把聊天记录复制给我：「CO-1002 这笔订单实际付了多少？」'
        question = f"{context}这句只作背景。请查{ORDER}整笔订单实付多少。"
        reply = self.signed(question)
        self.assertEqual(self.topics(reply), ["payment"], reply)
        self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
        adopted = f"{context}这个问题我也想请你回答。请查{ORDER}整笔订单实付多少。"
        self.assertEqual(self.fixture.request(self.base, PRIVATE, {"question": adopted}, token=self.fixture.a)[0], 404)

    def test_completed_charge_resolves_whole_order_without_repricing(self):
        for question in (
            f"{ORDER} 原来结这笔账的时候我银行卡一共少了多少余额？",
            f"{ORDER} 那单买完了，我做对账，想知道这一整笔从卡里走了多少钱。",
            f"{ORDER} 回头翻账本才想起来，问的是当时这一整单从我卡上一共刷走多少钱？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question)
                self.assertEqual(self.topics(reply), ["payment"], reply)
                self.assertEqual(reply["facts"]["amount_scope"], "order", reply)
                self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
                self.assertIn("以银行账单为准", reply["text"], reply)
                self.require_order_isolation(question)
        selected = self.signed(f"{ORDER} L1 这个商品当初每个从卡里扣了多少钱？")
        self.assertEqual(selected["facts"]["paid_unit_cents"], 4650, selected)
        self.assertNotIn("paid_cents", selected["facts"])
        for question in (
            f"{ORDER} 明天如果再买一份，卡会扣走多少钱？",
            f"{ORDER} 下次重新结账，我银行卡一共会少多少余额？",
            f"{ORDER} 帮查一下我卡里现在还剩多少钱？",
            f"{ORDER} 付款的时候我银行卡里还剩多少钱？",
            f"{ORDER} 当时这一单邮费从我卡里刷走多少钱？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question)
                self.assertNotIn("paid_cents", reply.get("facts", {}), reply)
                self.assertNotIn("paid_unit_cents", reply.get("facts", {}), reply)

    def test_only_asked_claim_progress_and_requested_shipment(self):
        status, claim = self.fixture.request(self.base, SALES, {
            "order_id": ORDER, "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "公开回放", "request_id": "v18-claim-stage",
        }, token=self.fixture.a)
        self.assertEqual(status, 201, claim)
        claim_id = claim["claim"]["id"]
        before = self.db_fingerprints()
        for question in (
            f"{ORDER} 我发起退回去了，现在那张申请到什么环节？",
            f"{ORDER} 查一下当时我把货寄回的那张申请审核了吗？",
            f"{ORDER} 我寄回的商品，之前提的那宗售后有受理了没有？",
        ):
            with self.subTest(question=question):
                reply = self.signed(question)
                self.assertEqual(self.topics(reply), ["after_sales"], reply)
                self.assertEqual([(app["id"], app["status"]) for app in reply["facts"]["claims"]],
                                 [(claim_id, "submitted")], reply)
                self.assertNotIn("先核对资格", reply["text"], reply)
                self.assertNotIn("next_action", reply, reply)
                self.require_order_isolation(question)
        both = self.signed(f"{ORDER} 那份退货申请受理了吗？另外问我寄回去的退件物流到哪了？")
        self.assertIn("return_shipping", self.topics(both), both)
        self.assertIn("after_sales", self.topics(both), both)
        original = self.signed(f"{ORDER} 那份退回申请处理到哪步了？也查一下原购包裹物流签收了没。")
        self.assertCountEqual(self.topics(original), ["shipping", "after_sales"], original)
        self.assertEqual(before, self.db_fingerprints())

    def test_missing_order_for_personal_return_progress_prompts(self):
        reply = self.signed("我提交的退回申请那张单子受理了吗？")
        self.assertEqual(reply.get("missing"), ["order_id"], reply)
        chosen = self.signed("我提交的退回申请那张单子受理了吗？", order_id="CO-1001")
        self.assertEqual(self.topics(chosen), ["after_sales"], chosen)
        self.assertEqual(chosen["facts"]["claims"], [], chosen)

    def db_fingerprints(self):
        return {file.name: sha256(file.read_bytes()).hexdigest()
                for file in self.fixture.root.glob("*.sqlite3*")}


class LiveRequestScopeOriginalModel(LiveRequestScope):
    model = ROOT / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
