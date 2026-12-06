"""Exercise bound lookup nouns and preserve the existing authority boundaries."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from commerce_knowledge import Knowledge
from inquiry_parts import shared_lookup_objects
from public_catalog import PublicCatalog
from verify_backend import BASE, Fixture


ROOT = Path(__file__).resolve().parent
SHELF = "宜家毕利白色书架 005.220.47的每块搁板承重上限"
RAIL = "宜家菲耶白色自动浇水花盆 501.788.35的花盆外径"
SIM = "溪门储物架网层款的承重上限"
GROSS = "宜家菲耶白色自动浇水花盆 501.788.35的外包装完整毛重"
PAYMENT = "订单 CO-1007 当时的实付金额"
MANUFACTURED = "PUBLIC/v7-ikea-50178835-pot_outside"
SIMULATED = "p6d6b190aa293a2b3/dca18dbb7a519266c"
SHELF_CITATION = "PUBLIC/v7-ikea-00522047-shelf_load"


class PublicLookup(unittest.TestCase):
    model = None

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shopfaq-shared-lookup-")
        cls.addClassCleanup(scratch.cleanup)
        cls.fixture = Fixture(scratch.name)
        server = cls.fixture.running(operator=False, semantic_model=cls.model)
        cls.url = server.__enter__()
        cls.addClassCleanup(server.__exit__, None, None, None)

    def ask(self, route, query, *, token=None, **options):
        body = {"messages": [{"role": "user", "content": query}]} if route == "/api/chat" else {"question": query}
        code, reply = self.fixture.request(self.url, route, {**body, **options}, token=token)
        self.assertEqual(code, 200, reply)
        for ref in reply["citations"]:
            target = "/api/evidence?" + urlencode({"id": ref["id"], "version": ref["version"]})
            code, official = self.fixture.request(self.url, target)
            self.assertEqual(code, 200, official)
            self.assertEqual(ref, {key: official.get(key) for key in ref})
        return reply

    @staticmethod
    def source_ids(reply):
        return [[ref["id"] for ref in part["citations"]] for part in reply.get("parts", [reply])]

    def test_explicit_subjects_keep_canonical_facts(self):
        spec_paths = ("/api/chat", BASE + "/knowledge")
        for route in spec_paths:
            for order, expected in (((RAIL, SIM, GROSS), [[MANUFACTURED], [SIMULATED], []]),
                                    ((GROSS, SIM, RAIL), [[], [SIMULATED], [MANUFACTURED]])):
                with self.subTest(route=route, order=order):
                    reply = self.ask(route, f"想查{order[0]}、{order[1]}，以及{order[2]}。")
                    self.assertEqual(self.source_ids(reply), expected, reply)
                    self.assertEqual(len(reply["parts"]), 3, reply)
        reply = self.ask(BASE + "/public-specs", f"请帮我核对{RAIL}以及{SHELF}。", product_id="v7-topeak-trda-1")
        self.assertEqual(self.source_ids(reply), [[MANUFACTURED], [SHELF_CITATION]], reply)

    def test_named_private_object_remains_read_denied(self):
        before = self.store_hashes()
        for route in ("/api/chat", BASE + "/knowledge"):
            query = f"想查{RAIL}、{PAYMENT}，以及{SIM}。"
            for token in (None, self.fixture.a, self.fixture.b):
                with self.subTest(route=route, signed=bool(token)):
                    reply = self.ask(route, query, token=token)
                    self.assertEqual(self.source_ids(reply), [[MANUFACTURED], [], [SIMULATED]], reply)
                    private = reply["parts"][1]
                    self.assertEqual(private["topic"], "payment")
                    self.assertIn(private["action"], {"uncovered", "clarify"})
                    self.assertEqual(private["facts"], {})
        self.assertEqual(self.store_hashes(), before)

    def test_model_uncertainty_comparisons_and_application_do_not_expand(self):
        public, simulated = PublicCatalog(), Knowledge()

        def known(subject, field):
            return public.exact_lookup_field(subject, field) or simulated.exact_lookup_field(subject, field)

        controls = [
            f"想查可能是{RAIL}、{SIM}。",
            f"想查宜家菲耶白色自动浇水花盆的花盆外径、{SIM}。",
            f"想查{RAIL}比{SIM}更合适吗、{SHELF}。",
            f"想查{SHELF}拆了托钉后是否适用、{RAIL}。",
            f"想查{RAIL}、其净重。",
            f"想查{RAIL}、溪门储物架的承重上限。",
        ]
        for control in controls:
            with self.subTest(control=control):
                self.assertEqual(shared_lookup_objects(control, known), [])
        for route in ("/api/chat", BASE + "/knowledge", BASE + "/public-specs"):
            invalid = "宜家毕利白色书架 005.220.47。我把一枚搁板托钉拆掉了，这块搁板现在还能承重多少公斤？"
            self.assertNotIn([SHELF_CITATION], self.source_ids(self.ask(route, invalid)))

    @classmethod
    def store_hashes(cls):
        return {path.name: sha256(path.read_bytes()).hexdigest() for path in cls.fixture.root.glob("*.sqlite3*")}


class OriginalFieldModel(PublicLookup):
    model = ROOT / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
