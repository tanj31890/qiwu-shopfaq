"""Replay customer journeys on isolated HTTP/SQLite and verify guidance model provenance."""

import json
from pathlib import Path
import tempfile
import unittest

from commerce_api import CommerceAPI
from commerce_catalog import CommerceCatalog
from engine import Shop
from product_guidance import ProductGuidance
from verify_backend import BASE, Fixture, OPERATIONS, SALES


class CustomerJourneys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-journeys-")
        cls.addClassCleanup(scratch.cleanup)
        cls.demo = Fixture(Path(scratch.name))
        server = cls.demo.running()
        cls.url = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def call(self, path, payload=None, **kwargs):
        return self.demo.request(self.url, path, payload, **kwargs)

    def chat(self, question, order="CO-1002", **extra):
        customer = self.demo.a if order in ("CO-1001", "CO-1007") else self.demo.b
        code, reply = self.call(BASE + "/chat", {"question": question, "order_id": order, **extra}, token=customer)
        self.assertEqual(code, 200, reply)
        return reply

    @staticmethod
    def parts(reply):
        return {part["topic"]: part for part in reply.get("parts", [reply])}

    def test_incident_and_confirmed_handoff(self):
        for q, expected in (
            ("显示签收但我根本没拿到，转人工。", "delivery_issue"),
            ("买了两件，才收到一个，少发了一件。", "delivery_issue"),
            ("收到的是别人的货，能找人核实吗？", "delivery_issue"),
            ("两件分开发的吗？另一个运单号是多少？", "split_shipping"),
            ("帮我转人工", "order_handoff"),
        ):
            with self.subTest(q=q):
                reply = self.chat(q)
                parts = self.parts(reply)
                self.assertIn(expected, parts)
                self.assertEqual(parts["order_handoff"]["next_action"], {"kind":"order_handoff","order_id":"CO-1002"})
                self.assertNotIn("DEMO-P31002", json.dumps(reply))
        tickets = BASE + "/support/tickets"
        self.assertEqual(self.call(tickets, token=self.demo.b), (200, {"tickets":[]}))
        body = dict(request_id="short-shipment", order_id="CO-1002", summary="少发一件，申请核对", confirmed=False)
        self.assertEqual(self.call(tickets, body, token=self.demo.b)[0], 400)
        body["confirmed"] = True
        self.assertEqual(self.call(tickets, body, token=self.demo.b)[0], 201)
        self.assertEqual(self.call(tickets, body, token=self.demo.b)[0], 200)
        self.assertEqual(len(self.call(tickets, token=self.demo.b)[1]["tickets"]), 1)

    def test_shipping_direction(self):
        body = dict(request_id="exchange-demo", order_id="CO-1002", line_id="L1", quantity=1,
                    opened=True, kind="exchange", reason="耳机损坏，申请换货")
        status, response = self.call(SALES, body, token=self.demo.b)
        self.assertEqual(status, 201)
        claim = response["claim"]
        for action, fields in (("approve", dict(quality_verified=True)), ("receive", {}),
                               ("dispatch_replacement", dict(carrier="模拟物流", tracking="DEMO-EX2002")),
                               ("confirm_replacement_delivery", dict(delivery_confirmed=True))):
            intent = dict(action=action, expected_revision=claim["revision"], request_id=action, note="本地授权演示", **fields)
            status, response = self.call(OPERATIONS + "/" + claim["id"] + "/transition", intent, operator=True)
            self.assertEqual(status, 200)
            claim = response["claim"]
        self.assertEqual(claim["status"], "completed")
        self.assertEqual(claim["replacement_shipment"]["quantity"], 1)
        self.assertIsNotNone(claim["replacement_shipment"]["delivered_at"])
        for q, topic in (("换货后的新耳机发货了吗？运单号给我。", "replacement_shipping"),
                         ("我寄回去的退件物流到哪了？", "return_shipping")):
            with self.subTest(q=q):
                reply = self.chat(q)
                self.assertIn(topic, self.parts(reply))
                if topic == "replacement_shipping":
                    self.assertIn("DEMO-EX2002", self.parts(reply)[topic]["text"])
                else:
                    self.assertIn("没有", self.parts(reply)[topic]["text"])
                    self.assertNotIn("DEMO-EX2002", json.dumps(reply))
                self.assertNotIn("DEMO-P31002", json.dumps(reply))
                self.assertNotIn("after_sales_quote", json.dumps(reply))
        original = self.chat("原订单的快递签收了没有？")
        self.assertEqual(original["facts"]["shipment_scope"], "original_order")
        self.assertIn("DEMO-P31002", json.dumps(original["facts"]))

    def test_line_and_order_payment(self):
        for q, expected in (("我当时买的青柠耳机多少钱？", 6500), ("这单里青柠耳机这一件实付多少？", 6500),
                            ("那根星桥100W充电线我当时买成多少钱？", 3600), ("L2 实付多少？", 3600)):
            with self.subTest(q=q):
                reply = self.chat(q)
                self.assertEqual(reply["facts"]["paid_unit_cents"], expected)
                self.assertNotIn("演示售价", reply["text"])
        line = self.chat("两件远帆标准读卡器一共实付多少？", "CO-1007")["facts"]
        self.assertEqual((line["quantity"], line["paid_unit_cents"], line["line_paid_cents"]), (2, 4650, 9300))
        self.assertEqual(self.chat("整单实付多少？")["facts"]["paid_cents"], 10100)

    def test_ambiguous_absent_and_historical_lines(self):
        for q in ("这一件实付多少？", "SKU999 实付多少？", "青柠耳机和星桥线分别多少钱？", "轻舟充电头实付多少？",
                  "我当时买的陌生款耳机多少钱？", "我买的外套实付多少？"):
            with self.subTest(q=q):
                reply = self.chat(q)
                self.assertEqual(reply["action"], "clarify")
                self.assertFalse(reply["facts"])
        reply = self.chat("轻舟充电头当时买成多少钱？", "CO-1001", as_of="2026-09-16")
        self.assertFalse(reply["facts"]["paid"])
        self.assertEqual(reply["facts"]["paid_unit_cents"], 0)
        self.assertNotIn("119", reply["text"])

    def test_visitor_and_order_selection(self):
        q = "我当时买的青柠耳机多少钱？"
        for path, payload, auth in (
            ("/api/chat", {"messages":[{"role":"user","content":q}], "context":{}}, {}),
            (BASE+"/chat", {"question":q}, {"token":self.demo.b}),
        ):
            with self.subTest(path=path):
                status, reply = self.call(path, payload, **auth)
                self.assertEqual((status, reply["action"]), (200, "clarify"))
                self.assertIn("order_id", reply["missing"])
                self.assertNotIn("69", reply["text"])

    def test_no_model_called_for_guidance(self):
        calls = []
        def unexpected(*args):
            calls.append(True)
            raise AssertionError("Rule-only guidance invoked model")
        shop = Shop(rerank=unexpected, dense=unexpected, classify=unexpected)
        api = CommerceAPI(CommerceCatalog(shop), None, None, ProductGuidance())
        reply = api.public_chat("杉堤狗背带，胸围54厘米选哪个码？", {})
        self.assertIn("中号", reply["text"])
        self.assertEqual(reply["mode"], {"generator":"rules","reranker":"none"})
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
