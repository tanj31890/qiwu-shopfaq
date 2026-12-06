"""Signed HTTP control set for current actions and saved-case identifiers."""

from pathlib import Path
import unittest

from verify_backend import BASE, SALES
import verify_v20_order as fixture
import verify_v33_signed_snapshots as snapshots


class SignedProjection(unittest.TestCase):
    model = None
    setUp = fixture.OrderScope.setUp
    db_fingerprints = fixture.OrderScope.db_fingerprints
    request = snapshots.SignedSnapshots.request
    ask = snapshots.SignedSnapshots.ask

    def create(self, key, owner=None):
        order_id = "CO-1010" if owner == self.fixture.b else "CO-1007"
        status, result = self.fixture.request(self.base, SALES, {
            "order_id": order_id, "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "公开模拟编号核对", "request_id": key,
        }, token=owner or self.fixture.a)
        self.assertEqual(status, 201, result)
        return result["claim"]["id"]

    def test_requested_operations_are_confirmations_and_never_writes(self):
        before = self.db_fingerprints()
        for question, topic in (
            ("我需要更新一下收件手机号。", "order_change"),
            ("我希望撤销这笔订单。", "order_change"),
            ("麻烦优先给这单出库。", "order_change"),
            ("能让值班同事接一下吗？", "order_handoff"),
            ("请把这件事交给店铺客服。", "order_handoff"),
        ):
            with self.subTest(question=question):
                reply = self.ask(question, "CO-1007")
                self.assertEqual(reply.get("topic"), topic, reply)
                self.assertEqual(reply["action"], "uncovered", reply)
                self.assertEqual(reply["next_action"], {"kind": "order_handoff", "order_id": "CO-1007"}, reply)
                self.assertFalse(reply.get("facts"), reply)
                self.assertIn("确认后", reply["text"], reply)
        both = self.ask("我想更改收件人，另请把这件事交给值班同事。", "CO-1007")
        self.assertEqual([part["topic"] for part in both["parts"]], ["order_change", "order_handoff"], both)
        history = self.ask("核对收件手机号变更成功没有？", "CO-1007")
        self.assertFalse(history.get("next_action") or history.get("next_actions"), history)
        self.assertEqual(before, self.db_fingerprints())

    def test_a_retired_or_background_operation_never_opens_another_case(self):
        before = self.db_fingerprints()
        payment = "我现在只查整笔订单的实付总额是多少元？"
        for lead in ("上次提过催发货。", "不要催发货，也不用找值班人员。", "我希望撤销这笔订单。这个先不用查。"):
            with self.subTest(lead=lead):
                reply = self.ask(lead + payment, "CO-1007")
                self.assertEqual(reply.get("topic"), "payment", reply)
                self.assertEqual(reply["facts"]["paid_cents"], 9300, reply)
                self.assertNotIn("next_action", reply, reply)
        self.assertEqual(before, self.db_fingerprints())

    def test_carrier_status_and_an_operator_request_do_not_share_authority(self):
        before = self.db_fingerprints()
        reply = self.ask("我想核对 DEMO-R1010A 最新是什么记录？顺便请值班人员接手。")
        self.assertEqual([part["topic"] for part in reply["parts"]], ["return_shipping", "order_handoff"], reply)
        status, actual = self.fixture.request(self.base, BASE + "/orders/CO-1010", token=self.fixture.b)
        self.assertEqual(status, 200, actual)
        self.assertEqual(reply["parts"][0]["facts"]["parcels"], [row for row in actual["order"]["parcels"]
                                                                  if row["tracking"] == "DEMO-R1010A"])
        self.assertFalse(reply["parts"][1].get("facts"), reply)
        self.assertEqual(before, self.db_fingerprints())

    def test_saved_case_id_reads_exactly_its_owned_claim(self):
        mine = self.create("projected-mine")
        self.create("projected-other-case")
        unknown = self.create("projected-other-owner", self.fixture.b)
        before = self.db_fingerprints()
        code, direct = self.fixture.request(self.base, f"{SALES}/{mine}", token=self.fixture.a)
        self.assertEqual(code, 200, direct)
        answer = self.ask(f"帮我核对 {mine} 在系统里最新是什么记录？", "CO-1007")
        self.assertEqual(answer.get("topic"), "after_sales", answer)
        self.assertEqual(answer["facts"], {"claims": [direct["claim"]]}, answer)
        missing = self.ask(f"帮我核对 {'ab' * 16} 在系统里最新是什么记录？", "CO-1007")
        unrelated = self.ask(f"帮我核对 {unknown} 在系统里最新是什么记录？", "CO-1007")
        self.assertEqual(unrelated, missing)
        self.assertEqual(missing["facts"], {"claims": []}, missing)
        self.assertEqual(before, self.db_fingerprints())


class OriginalModelSignedProjection(SignedProjection):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
