"""Independent HTTP boundary tests for the version 5 service."""

from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, Fixture


ROOT = Path(__file__).resolve().parent


class NewJourneys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="shopfaq-live-v5-")
        cls.addClassCleanup(temp.cleanup)
        cls.fixture = Fixture(Path(temp.name))
        server = cls.fixture.running()
        cls.base = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def send(self, path, body=None, **kw):
        return self.fixture.request(self.base, path, body, **kw)

    def guest(self, question, context=None):
        code, reply = self.send("/api/chat", {"messages": [{"role": "user", "content": question}],
                                             "context": context or {}})
        self.assertEqual(code, 200)
        return reply

    def customer(self, question, order_id=None, **extra):
        query = {"question": question, **extra}
        if order_id:
            query["order_id"] = order_id
        code, reply = self.send(BASE + "/chat", query, token=self.fixture.a if order_id == "CO-1007" else self.fixture.b)
        self.assertEqual(code, 200, reply)
        return reply

    def test_current_inventory_and_separate_offer_price(self):
        real = self.guest("墨竹鼠标多少钱？现在有现货吗？")
        parts = {part["topic"]: part for part in real["parts"]}
        self.assertEqual(parts["inventory"]["facts"]["inventory_variants"][0]["available_units"], 0)
        self.assertEqual(parts["price"]["facts"]["price_cents"], 5900)
        inventory = parts["inventory"]["citations"][0]
        code, source = self.send("/api/evidence?" + urlencode({"id": inventory["id"], "version": inventory["version"]}))
        self.assertEqual(code, 200)
        self.assertIn("2026-11-21", source["body"])
        code, listing = self.send(BASE + "/inventory/SKU004")
        self.assertEqual(code, 200)
        self.assertEqual(listing["variants"][0]["available_units"], 0)

    def test_variant_stock_current_only(self):
        for size, stock in (("M", 0), ("L", 4)):
            reply = self.guest(f"岚湾通勤外套{size}码还在售吗，有货吗")
            rows = reply["facts"]["inventory_variants"]
            self.assertEqual([(item["variant"], item["available_units"]) for item in rows], [(size, stock)])
        self.assertEqual(self.guest("南砚圆形烤模还有现货吗")["facts"]["inventory_variants"][0]["on_sale"], False)
        for q in ("墨竹鼠标去年有现货吗？", "岚湾通勤外套啥时候能补货？"):
            reply = self.guest(q)
            self.assertEqual(reply["action"], "uncovered")
            self.assertFalse(reply["citations"])
        for q in ("墨竹鼠标 LX-900 有货吗？", "岚湾通勤外套XXL码有货吗？", "岚湾通勤外套红色款有货吗？"):
            reply = self.guest(q)
            self.assertEqual(reply["action"], "clarify")
            self.assertNotIn("inventory_variants", reply["facts"])

    def test_bought_spec_is_order_line_not_similar_model(self):
        selected = self.customer("我买的读卡器能插TF卡吗？", "CO-1007")
        self.assertEqual(selected["topic"], "purchased_product")
        self.assertEqual(selected["facts"]["product_id"], "SKU011")
        self.assertIn("未确认", selected["text"])
        self.assertNotIn("TF卡槽", selected["facts"]["registered_spec"]["features"])
        different = self.customer("远帆双槽读卡器能插TF卡吗？", "CO-1007")
        self.assertEqual(different["action"], "clarify")
        self.assertNotIn("registered_spec", different.get("facts", {}))
        unknown = self.customer("没有说哪件，这单货能用吗？", "CO-1002")
        self.assertIn("line_id", unknown["missing"])

    def test_ticket_readback_and_cross_account(self):
        path = BASE + "/support/tickets"
        payload = {"request_id": "v5-private-ticket", "order_id": "CO-1007", "summary": "模拟客户工单",
                   "confirmed": True}
        code, created = self.send(path, payload, token=self.fixture.a)
        self.assertEqual(code, 201, created)
        ticket = created["ticket"]
        code, resolved = self.send("/api/operator/resolve", {"id": ticket["id"], "message": "已核对客户订单"},
                                   operator=True)
        self.assertEqual(code, 200, resolved)
        query = {"question": f'工单 {ticket["id"]} 处理好了吗？'}
        code, owner = self.send(BASE + "/chat", query, token=self.fixture.a)
        self.assertEqual(code, 200, owner)
        self.assertEqual(owner["facts"]["tickets"][0]["resolution"], "已核对客户订单")
        code, other = self.send(BASE + "/chat", query, token=self.fixture.b)
        self.assertEqual(code, 404, other)
        self.assertEqual(self.customer("这笔订单的工单进度？", "CO-1007")["topic"], "ticket_status")

    def test_three_parcel_directions_and_distinct_item_selection(self):
        original = self.customer("原单的两个包裹分别哪些东西？", "CO-1010")
        facts = original["facts"]
        self.assertEqual(facts["direction"], "outbound")
        self.assertEqual({item["tracking"] for item in facts["parcels"]}, {"DEMO-O1010A", "DEMO-O1010B"})
        mixed = self.customer("退回的耳机到哪了，原单的充电线签收了吗？", "CO-1010")
        directions = mixed["facts"]["shipments_by_direction"]
        self.assertEqual([item["tracking"] for item in directions["return"]["parcels"]], ["DEMO-R1010A"])
        self.assertEqual([item["tracking"] for item in directions["outbound"]["parcels"]], ["DEMO-O1010A"])
        self.assertEqual(directions["outbound"]["parcels"][0]["items"][0]["line_id"], "L2")
        replacement = self.customer("换货补寄的耳机新件发货了吗？", "CO-1010")
        self.assertEqual(replacement["facts"]["parcels"][0]["tracking"], "DEMO-X1010A")
        before = self.customer("换货补寄的耳机新件发货了吗？", "CO-1010", as_of="2026-11-18")
        self.assertNotIn("DEMO-X1010A", before["text"])
        self.assertNotIn("parcels", before.get("facts", {}))
        initial = self.customer("这笔订单当日状态", "CO-1010", as_of="2026-11-10")
        self.assertEqual(initial["facts"]["status"], "待发货")
        eta = self.customer("那个补寄的新件，今天能到吗？", "CO-1010")
        self.assertIn("没有预计送达", eta["text"])
        other = self.send(BASE + "/orders/CO-1010", token=self.fixture.a)
        self.assertEqual(other[0], 404)

    def test_knowledge_readback_scope_and_exact_conversion(self):
        payload = {"question": "岸序会议钟支脚版，一轮需要4800秒，会超规格吗？"}
        code, record = self.send(BASE + "/knowledge", payload)
        self.assertEqual((code, record["decision"], record["facts"]["answer_value"]), (200, "check_limit", True))
        changed = self.send(BASE + "/knowledge", {"question": "岸序会议钟支脚版，一轮需要4801秒，会超规格吗？"})[1]
        self.assertIs(changed["facts"]["answer_value"], False)
        mixed = self.send(BASE + "/knowledge", {"question": "巷口穿鞋凳软垫款的材质和净重是多少？"})[1]
        self.assertEqual(mixed["decision"], "multi_fact")
        self.assertEqual({part["facts"]["field"] for part in mixed["parts"]}, {"material", "net_weight"})
        wrong = self.send(BASE + "/knowledge", {"question": "巷口穿鞋凳儿童版的材质是什么？"})[1]
        self.assertEqual(wrong["decision"], "clarify_variant")
        self.assertFalse(wrong["citations"])
        negated = self.send(BASE + "/knowledge", {"question": "不是巷口穿鞋凳，软垫款的材质是什么？"})[1]
        self.assertEqual(negated["decision"], "clarify_product")
        self.assertFalse(negated["citations"])
        person = self.send(BASE + "/knowledge", {"question": "巷口穿鞋凳软垫款，我哥89千克，我爸能坐吗？"})[1]
        self.assertNotEqual(person["decision"], "check_limit")
        home = self.guest("巷口穿鞋凳软垫款，材料是什么？")
        self.assertIn("橡胶木", home["text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
