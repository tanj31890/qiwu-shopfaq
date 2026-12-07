"""Model-level data cannot establish the condition of a modified individual product."""

from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

import verify_v26_identity_scope as identity


PUMP = "PUBLIC/v7-topeak-trda-1-pump_pressure"
SHELF = "PUBLIC/v7-ikea-00522047-assembled_dimensions"
CASES = (
    ("TRDA-1 更换了密封垫后这只现在实际最高压力是多少？", [()]),
    ("TRDA-1 拆装改过以后这支气筒目前最高压力是多少？", [()]),
    ("TRDA-1 装过另一个活塞。更换活塞后，仍查官方气筒标称最高压力是多少？", [(PUMP,)]),
    ("TRDA-1 没有更换过握把，气筒标称最高压力是多少？", [(PUMP,)]),
    ("TRDA-1 原装气筒标称最高压力是多少？TRDA-1 换了活塞以后这支气筒实际最高压力是多少？", [(PUMP,), ()]),
    ("TRDA-1 换了活塞以后这支气筒实际最高压力是多少？TRDA-1 原装气筒标称最高压力是多少？", [(), (PUMP,)]),
    ("宜家毕利白色书架 005.220.47 换掉背板之后这件实物现在的组装尺寸是多少？", [()]),
    ("宜家毕利白色书架 005.220.47 的组装尺寸是多少？", [(SHELF,)]),
)


class InstanceEvidence(unittest.TestCase):
    def test_catalogue_scope_across_routes(self):
        for model in (False, True):
            with tempfile.TemporaryDirectory(prefix="instance-scope-") as scratch:
                folder = Path(scratch)
                fixture = identity.Fixture(folder)
                with identity.local_server(folder, model) as server:
                    before = identity.database_snapshot(folder)
                    for question, expected in CASES:
                        for route in (identity.CHAT, identity.KNOWLEDGE, identity.PUBLIC):
                            with self.subTest(question=question, route=route, model=model):
                                payload = ({"messages": [{"role": "user", "content": question}]}
                                           if route == identity.CHAT else {"question": question})
                                status, answer = fixture.request(server, route, payload)
                                self.assertEqual(status, 200)
                                parts = answer.get("parts", [answer])
                                self.assertEqual([tuple(ref["id"] for ref in part["citations"]) for part in parts], expected)
                                self.assertEqual([part["action"] for part in parts],
                                                 ["answer" if refs else "uncovered" for refs in expected])
                                for ref in answer["citations"]:
                                    path = "/api/evidence?" + urlencode({"id": ref["id"], "version": ref["version"]})
                                    read, doc = fixture.request(server, path)
                                    self.assertEqual(read, 200)
                                    self.assertTrue(all(doc.get(key) == value for key, value in ref.items()))
                    self.assertEqual(before, identity.database_snapshot(folder))


if __name__ == "__main__":
    unittest.main(verbosity=2)
