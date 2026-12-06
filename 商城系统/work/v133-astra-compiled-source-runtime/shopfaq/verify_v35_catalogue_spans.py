"""Buyer-written catalogue checklists and evidence boundaries across public HTTP routes."""
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

import verify_v26_identity_scope as identity

PUMP = "PUBLIC/v7-topeak-trda-1-"
BIKE = "PUBLIC/v7-topeak-tmda-1-"
SHELF = "PUBLIC/v7-ikea-00522047-"
KEY = "v7-topeak-trda-1"
CASES = (
    ("手上这支确认是 TRDA-1。气嘴类型、气压上限、随附固定件。", None,
     [PUMP+"valve_fit", PUMP+"pump_pressure", PUMP+"mount_bracket"]),
    ("我带的是 TRDA-1，气嘴类型呢？还有气压上限？", None,
     [PUMP+"valve_fit", PUMP+"pump_pressure"]),
    ("货号 005.220.47。背板怎么固定？柜体尺寸呢？", None,
     [SHELF+"back_fastening", SHELF+"assembled_dimensions"]),
    ("TRDA-1：气嘴类型；活塞镀层的厚度呢？", None, [PUMP+"valve_fit", None]),
    ("TRDA-1。随附固定件；换了活塞后我手上这只实际气压上限呢？", None,
     [PUMP+"mount_bracket", None]),
    ("TRDA-1。我换过气嘴了。气压上限、泵体重量；再看官方规格记录的随附固定件。", None,
     [None, None, PUMP+"mount_bracket"]),
    ("TRDA-1。气嘴类型；活塞内部密封圈重量。", None, [PUMP+"valve_fit", None]),
    ("TRDA-1。换了活塞以后这件实际的气压上限和泵体重量还能保证吗？", None, [None, None]),
    ("货号是005.220.47。户外暴晒时，每块搁板承重上限多少？另问官方规格记录的随附层板配置。", None,
     [None, SHELF+"shelf_count"]),
    ("气压上限\n气嘴类型\n有固定架吗", KEY, [PUMP+"pump_pressure", PUMP+"valve_fit", PUMP+"mount_bracket"]),
    ("朋友发来：“TRDA-1能打几巴？”我查的是 TMDA-1。气嘴类型；随附固定件。", None,
     [BIKE+"valve_fit", BIKE+"mount_bracket"]),
)
NEGATIVE = (
    "同学的型号是005.220.47，我收到的柜体尺寸是多少？随附层板配置是什么？",
    "对照图上说的是005.220.47，我收到的柜体尺寸是多少？随附层板配置是什么？",
    "005.220.47，横放使用时，每块搁板承重上限是多少？防倾倒安装要求是什么？",
    "型号还没确认，可能是 TRDA-1 或者 TMDA-1。气嘴类型和气压上限？",
    "TRDA-1 和 TMDA-1 里我还没选好。气压上限、气嘴类型。",
)


class WholeTurn(unittest.TestCase):
    def test_live_turns(self):
        for model in (False, True):
            with tempfile.TemporaryDirectory(prefix="planner-http-") as scratch:
                folder = Path(scratch)
                fixture = identity.Fixture(folder)
                with identity.local_server(folder, model) as server:
                    before = identity.database_snapshot(folder)
                    for route in (identity.CHAT, identity.KNOWLEDGE, identity.PUBLIC):
                        def ask(question, key=None):
                            if route == identity.CHAT:
                                payload = {"messages":[{"role":"user","content":question}]}
                                if key: payload["context"] = {"public_product_id":key}
                            else:
                                payload = {"question":question}
                                if key: payload["product_id"] = key
                            status, reply = fixture.request(server, route, payload)
                            self.assertEqual(status, 200)
                            return reply

                        for question, key, expected in CASES:
                            with self.subTest(route=route, question=question, model=model):
                                reply = ask(question, key)
                                parts = reply.get("parts", [reply])
                                ids = [[ref["id"] for ref in part["citations"]] for part in parts]
                                self.assertEqual(ids, [[ref] if ref else [] for ref in expected])
                                self.assertEqual([part["action"] for part in parts],
                                                 ["answer" if ref else "uncovered" for ref in expected])
                                for ref in reply["citations"]:
                                    status, evidence = fixture.request(server, "/api/evidence?" + urlencode({
                                        "id":ref["id"],"version":ref["version"]}))
                                    self.assertEqual(status, 200)
                                    self.assertEqual(ref, {k:evidence[k] for k in ref})
                        for question in NEGATIVE:
                            with self.subTest(guard=question, route=route, model=model):
                                self.assertEqual(ask(question)["citations"], [])
                        transaction = ask("TRDA-1 能打几巴？另问订单 CO-1010 实付了多少钱？")
                        parts = transaction.get("parts", [transaction])
                        self.assertFalse(any("payment" in part["facts"] or "amount" in part["facts"] for part in parts))
                        if route != identity.PUBLIC:
                            private = [part for part in parts if part["topic"] in ("order","payment")]
                            self.assertTrue(private)
                            self.assertTrue(all(not part["facts"] and not part["citations"] for part in private))
                    self.assertEqual(before, identity.database_snapshot(folder))


if __name__ == "__main__":
    unittest.main(verbosity=2)
