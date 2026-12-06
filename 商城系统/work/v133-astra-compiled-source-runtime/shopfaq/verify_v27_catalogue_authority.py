"""Exercise cross-catalogue subject choices through both public HTTP entry points."""

from pathlib import Path
import tempfile
import unittest

import verify_v26_identity_scope as identity


class CatalogueAuthority(unittest.TestCase):
    def test_cross_catalogue_subjects(self):
        cases = [
            ("朋友的 Pico WH 只是一个例子。我已核实自己的是澄野随行壶按扣款，标称容量是多少？",
             ("answer",), (identity.WATER,)),
            ("店铺样例使用了澄野随行壶按扣款。我自己查到板子是 Pico W。出厂预装排针了吗？",
             ("answer",), (identity.PICO_W,)),
            ("朋友用 Pico WH。我自己这只是澄野随行壶按扣款。我的壶标称容量是多少？",
             ("answer",), (identity.WATER,)),
            ("讲解页用的是 Pico WH。我已确认手中的壶是澄野随行壶按扣款，我可以盛480毫升水吗？",
             ("answer",), (identity.WATER,)),
            ("朋友的 Pico WH 是示例。网店里是澄野随行壶按扣款。我的设备型号还没核实，我要问我这件的容量。",
             ("clarify",), ()),
            ("朋友的 Pico WH 排针预焊了吗？我自己的澄野随行壶按扣款标称容量是多少？",
             ("answer", "answer"), (identity.PICO_WH, identity.WATER)),
            ("朋友的 Pico WH 排针预焊了吗？我自己的澄野随行壶按扣款的壶盖内径是多少？",
             ("answer", "uncovered"), (identity.PICO_WH,)),
            ("澄野随行壶按扣款。壶盖内径？标称容量？",
             ("uncovered", "answer"), (identity.WATER,)),
            ("澄野随行壶按扣款。壶盖内孔直径？它的标称容量是多少？",
             ("uncovered", "answer"), (identity.WATER,)),
        ]
        for model in (False, True):
            with tempfile.TemporaryDirectory(prefix="v27-catalogue-") as scratch:
                directory = Path(scratch)
                fixture = identity.Fixture(directory)
                with identity.local_server(directory, model) as server:
                    before = identity.database_snapshot(directory)
                    for route in (identity.CHAT, identity.KNOWLEDGE):
                        for question, actions, ids in cases:
                            with self.subTest(model=model, route=route, question=question):
                                payload = ({"messages": [{"role": "user", "content": question}]} if route == identity.CHAT
                                           else {"question": question})
                                status, result = fixture.request(server, route, payload)
                                self.assertEqual(status, 200, result)
                                self.assertEqual(tuple(part["action"] for part in result.get("parts", [result])),
                                                 actions, result)
                                citations = result["citations"]
                                self.assertEqual(tuple(cite["id"] for cite in citations), ids, result)
                                if actions == ("clarify",):
                                    self.assertIn("product_id", result["missing"], result)
                                for cite in citations:
                                    url = "/api/evidence?" + identity.urlencode({"id": cite["id"], "version": cite["version"]})
                                    code, source = fixture.request(server, url)
                                    self.assertEqual(code, 200, source)
                                    self.assertEqual(cite, {key: source.get(key) for key in cite})
                    self.assertEqual(identity.database_snapshot(directory), before)


if __name__ == "__main__":
    unittest.main()
