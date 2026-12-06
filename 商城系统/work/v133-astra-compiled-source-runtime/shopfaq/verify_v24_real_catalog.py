"""Real source catalogue parity across HTTP and signed order boundaries."""

from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from v9_merchant.shadow_replay import isolated_server
from verify_backend import BASE, Fixture


ROOT = Path(__file__).resolve().parent
CHAT = "/api/chat"
KNOWLEDGE = BASE + "/knowledge"
PUBLIC = BASE + "/public-specs"
TOPEAK = "TRDA-1 气筒标称最高压力是多少？"
IKEA = "宜家毕利白色书架 005.220.47 每块搁板承重是多少公斤？"
ROADIE = "PUBLIC/v7-topeak-trda-1-pump_pressure"
MOUNTAIN = "PUBLIC/v7-topeak-tmda-1-pump_pressure"
TOPEAK_WEIGHT = "PUBLIC/v7-topeak-trda-1-pump_weight"
SHELF = "PUBLIC/v7-ikea-00522047-shelf_load"


class RealCatalogue(unittest.TestCase):
    model = None

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-v24-public-catalogue-", dir=ROOT.parent)
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Fixture(scratch.name)
        server = cls.fixture.running(operator=False, semantic_model=cls.model)
        cls.base_url = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def ask(self, route, question, *, token=None, **options):
        body = {"messages": [{"role": "user", "content": question}]} if route == CHAT else {"question": question}
        code, reply = self.fixture.request(self.base_url, route, {**body, **options}, token=token)
        self.assertEqual(code, 200, reply)
        return reply

    def assert_sources(self, reply, expected):
        self.assertEqual([source["id"] for source in reply["citations"]], expected, reply)
        for source in reply["citations"]:
            url = "/api/evidence?" + urlencode({"id": source["id"], "version": source["version"]})
            code, original = self.fixture.request(self.base_url, url)
            self.assertEqual(code, 200, original)
            self.assertEqual(source, {key: original.get(key) for key in source}, reply)
            if source["id"].startswith("PUBLIC/"):
                self.assertTrue(original["source_url"].startswith("https://"), source)
                self.assertEqual(original["source_scope"], "public_specification", source)

    def test_identified_product_through_all_public_entries(self):
        for route in (CHAT, KNOWLEDGE, PUBLIC):
            for question, source, field, expected_value in (
                (IKEA, SHELF, "shelf_load", {"value": "30", "unit": "公斤"}),
                (TOPEAK, ROADIE, "pump_pressure", {"value": "8", "unit": "bar"}),
            ):
                with self.subTest(route=route, id=source):
                    reply = self.ask(route, question)
                    self.assertEqual(reply["action"], "answer", reply)
                    self.assertEqual(reply["facts"]["public_fields"], {field: expected_value}, reply)
                    self.assert_sources(reply, [source])

    def test_public_and_retail_policy_have_independent_evidence(self):
        queries = (
            (IKEA + "另外店铺付款后多久发货？", ["public_specification", "shipping"], [SHELF, "POL-SHIPPING"]),
            ("TRDA-1，店铺付款后通常多久发货？这款气筒标称最高压力是多少？",
             ["shipping", "public_specification"], ["POL-SHIPPING", ROADIE]),
        )
        for route in (CHAT, KNOWLEDGE):
            for query, topics, ids in queries:
                with self.subTest(route=route, topics=topics):
                    reply = self.ask(route, query)
                    self.assertEqual([part["topic"] for part in reply["parts"]], topics, reply)
                    self.assertEqual([part["action"] for part in reply["parts"]], ["answer", "answer"], reply)
                    self.assert_sources(reply, ids)
            card = self.ask(route, "TRDA-1 的气筒标称最高压力是多少？这款现在有库存吗？")
            self.assertEqual([part["action"] for part in card["parts"]], ["answer", "uncovered"], card)
            self.assert_sources(card, [ROADIE])

    def test_real_product_followup_keeps_a_single_confirmed_sku(self):
        followup = "这款气筒多重？"
        previous = [{"role": "user", "content": TOPEAK}]
        for options, expected in (
            ({"product_id": "v7-topeak-trda-1"}, [TOPEAK_WEIGHT]),
            ({"history": previous}, [TOPEAK_WEIGHT]),
            ({"history": [{"role": "assistant", "content": TOPEAK}]}, []),
            ({"history": [*previous, {"role": "user", "content": "请查订单CO-1007的实付"}]}, []),
            ({"history": [{"role": "user", "content": TOPEAK + "TMDA-1 的气压上限是多少？"}]}, []),
            ({"product_id": "v7-topeak-trda-1", "variant": "未登记版"}, []),
        ):
            with self.subTest(options=options):
                reply = self.ask(KNOWLEDGE, followup, **options)
                self.assert_sources(reply, expected)
        switched = self.ask(KNOWLEDGE, "改问 TMDA-1 的气压上限是多少？", history=previous)
        self.assert_sources(switched, [MOUNTAIN])
        selected_only = self.ask(KNOWLEDGE, "气压上限是多少？", product_id="v7-topeak-trda-1")
        self.assert_sources(selected_only, [ROADIE])
        for route in (CHAT, KNOWLEDGE, PUBLIC):
            self.assert_sources(self.ask(route, "TRDA-1 海外新版气筒标称最高压力是多少？"), [])

    def test_mixed_private_query_preserves_only_public_evidence_for_any_token(self):
        order = BASE + "/orders/CO-1007"
        self.assertEqual(self.fixture.request(self.base_url, order, token=self.fixture.a)[0], 200)
        self.assertEqual(self.fixture.request(self.base_url, order, token=self.fixture.b)[0], 404)
        self.assertEqual(self.fixture.request(self.base_url, order)[0], 401)
        before = self.stores()
        for query, routes in (
            (TOPEAK + "另外查订单CO-1007实付了多少钱？", (CHAT, KNOWLEDGE, PUBLIC)),
            ("TRDA-1 的气压上限是多少以及订单CO-1007当时实付多少钱？", (CHAT, KNOWLEDGE)),
        ):
            for route in routes:
                for token in (None, self.fixture.a, self.fixture.b):
                    with self.subTest(route=route, query=query):
                        reply = self.ask(route, query, token=token)
                        self.assert_sources(reply, [ROADIE])
                        self.assertNotIn("order", reply)
                        self.assertNotIn("paid_cents", reply["facts"])
                        self.assertNotIn("CO-1007", reply["text"])
                        if route in (CHAT, KNOWLEDGE):
                            self.assertEqual([part["topic"] for part in reply["parts"]],
                                             ["public_specification", "payment"], reply)
        self.assertEqual(self.stores(), before)

    @classmethod
    def stores(cls):
        return {path.name: sha256(path.read_bytes()).hexdigest() for path in cls.fixture.root.glob("*.sqlite3*")}


class OriginalModelRealCatalogue(RealCatalogue):
    model = ROOT / "v5_models" / "field-router.json"


class AdditiveCatalogue(unittest.TestCase):
    def test_registered_manufacturer_bom_uses_the_same_chain(self):
        catalogue = (ROOT / "v8_merchant/public_reference/arduino-r4.jsonl").read_bytes()
        with tempfile.TemporaryDirectory(prefix="shopfaq-v24-additive-catalogue-", dir=ROOT.parent) as scratch:
            fixture = Fixture(scratch)
            with isolated_server(Path(scratch), catalogue) as port:
                url = f"http://127.0.0.1:{port}"
                question = "Arduino Starter Kit R4 的按钮有几个？"
                for route in (CHAT, KNOWLEDGE, PUBLIC):
                    payload = ({"messages": [{"role": "user", "content": question}]} if route == CHAT
                               else {"question": question})
                    status, reply = fixture.request(url, route, payload)
                    self.assertEqual(status, 200, reply)
                    self.assertEqual(reply["facts"]["public_fields"], {"bom_quantity": {"value": "6", "unit": "个"}}, reply)
                    source, = reply["citations"]
                    self.assertEqual(source["id"], "PUBLIC/arduino-r4-bom-pushbutton")
                    read_url = "/api/evidence?" + urlencode({"id": source["id"], "version": source["version"]})
                    self.assertEqual(fixture.request(url, read_url), (200, source))


if __name__ == "__main__":
    unittest.main(verbosity=2)
