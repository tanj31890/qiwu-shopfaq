"""Publicly authored matched checks for evidence scope in authorized order chat."""

from pathlib import Path
import unittest

import verify_v23_signed_routing as fixture


class SignedAuthority(unittest.TestCase):
    model = None
    setUp = fixture.SignedRouting.setUp
    send = fixture.SignedRouting.send
    seed_claim = fixture.SignedRouting.seed_claim
    db_fingerprints = fixture.SignedRouting.db_fingerprints

    def check(self, order_id, question, expected):
        owner, other = (self.fixture.a, self.fixture.b) if order_id == "CO-1007" else (self.fixture.b, self.fixture.a)
        status, reply = self.send(question, order_id, owner)
        denied = self.send(question, order_id, other)
        self.assertEqual(denied[0], 404)
        self.assertEqual(denied, self.send(question, "CO-9999", other))
        self.assertEqual(self.send(question, order_id, None)[0], 401)
        self.assertEqual(status, 200, reply)
        parts = reply.get("parts", [reply])
        self.assertCountEqual(
            [(part["topic"], part["action"]) for part in parts],
            [(topic, action) for topic, action, _, _, _ in expected], reply,
        )
        for topic, action, facts, include, exclude in expected:
            matching = [part for part in parts if part["topic"] == topic and part["action"] == action
                        and all(part.get("facts", {}).get(key) == value for key, value in facts.items())
                        and all(word in part["text"] for word in include)
                        and all(word not in part["text"] for word in exclude)]
            self.assertEqual(len(matching), 1, reply)

    def test_invoice_public_eligibility_and_historical_issuance(self):
        before = self.db_fingerprints()
        for question, expected in (
            ("请核实这单现在是否还能申请电子发票？", [("invoice", "answer", {"invoice_eligible": True}, [], [])]),
            ("电子发票我前些天申请过了，帮我看这张已经开具了吗？",
             [("invoice", "uncovered", {}, ["开具"], ["可按店铺政策申请"])]),
        ):
            with self.subTest(question=question):
                self.check("CO-1010", question, expected)
        self.assertEqual(self.db_fingerprints(), before)

    def test_actual_invoice_progress_and_purchase_total_are_independent(self):
        before = self.db_fingerprints()
        paid = ("payment", "answer", {"paid_cents": 16600, "amount_scope": "order"}, [], [])
        for question, expected in (
            ("以前请客服问过开票状态。今天只核对整笔订单的实付总额是多少元？", [paid]),
            ("整笔订单的实付总额是多少元？此外请核实电子发票的开具进度。",
             [paid, ("invoice", "uncovered", {}, ["开具"], ["可按店铺政策申请"])]),
        ):
            with self.subTest(question=question):
                self.check("CO-1010", question, expected)
        self.assertEqual(self.db_fingerprints(), before)

    def test_full_and_line_payment_do_not_share_amount_scope(self):
        before = self.db_fingerprints()
        for question, expected in (
            ("明细只取 L1 这一行，两件购入时实付合计多少钱？",
             [("payment", "answer", {"line_id": "L1", "line_paid_cents": 13000, "amount_scope": "line"}, [], [])]),
            ("明细里虽然有 L1 两件，我现在要的是整张订单的实付总额是多少元？",
             [("payment", "answer", {"paid_cents": 16600, "amount_scope": "order"}, [], [])]),
        ):
            with self.subTest(question=question):
                self.check("CO-1010", question, expected)
        self.assertEqual(self.db_fingerprints(), before)

    def test_customer_read_and_reported_training_script(self):
        before = self.db_fingerprints()
        script = "带教稿上有个例句：“这单实际付了多少钱？”"
        returned = ("return_shipping", "answer", {"direction": "return"}, ["仓库实收"], [])
        for question, expected in (
            (script + "我这里要核对退件的承运轨迹，到哪了？", [returned]),
            ("整笔订单当时实付多少元？请同时核对退件的承运轨迹，到哪了？",
             [("payment", "answer", {"paid_cents": 16600}, [], []), returned]),
        ):
            with self.subTest(question=question):
                self.check("CO-1010", question, expected)
        self.assertEqual(self.db_fingerprints(), before)

    def test_expected_arrival_applies_only_to_the_asked_direction(self):
        before = self.db_fingerprints()
        for question, expected in (
            ("寄回的退件运单显示仓库是什么时候签收的？另外补发的新件什么时候送到？", [
                ("return_shipping", "answer", {"direction": "return"}, ["2026-11-18", "仓库实收"], ["预计送达"]),
                ("replacement_shipping", "answer", {"direction": "replacement"}, ["没有预计送达"], []),
            ]),
            ("补发的新件运单现在查到什么状态？另外原购第一箱多久能送到？", [
                ("replacement_shipping", "answer", {"direction": "replacement"}, [], ["预计送达"]),
                ("shipping", "answer", {"direction": "outbound", "parcel_count": 1},
                 ["DEMO-O1010A", "没有预计送达"], ["DEMO-O1010B"]),
            ]),
        ):
            with self.subTest(question=question):
                self.check("CO-1010", question, expected)
        self.assertEqual(self.db_fingerprints(), before)

    def test_returned_package_and_shipment_to_customer(self):
        before = self.db_fingerprints()
        for question, expected in (
            ("我给你们退的那个包裹是否已经有仓库签收的记录？",
             [("return_shipping", "answer", {"direction": "return"}, ["仓库实收"], [])]),
            ("你们后来补寄给我的包裹现在有没有揽收记录？",
             [("replacement_shipping", "answer", {"direction": "replacement"}, ["运输中"], [])]),
        ):
            with self.subTest(question=question):
                self.check("CO-1010", question, expected)
        self.assertEqual(self.db_fingerprints(), before)

    def test_existing_review_and_new_application(self):
        self.seed_claim()
        before = self.db_fingerprints()
        for question, expected in (
            ("我暂不办新退货，旧的退货申请审核现在到了哪一步？",
             [("after_sales", "answer", {}, ["待审核"], ["资格"])]),
            ("旧申请只是交代来历。对同一笔订单，能否另行递交新的退货申请？",
             [("after_sales", "answer", {}, ["资格"], ["待审核"])]),
        ):
            with self.subTest(question=question):
                self.check("CO-1007", question, expected)
        self.assertEqual(self.db_fingerprints(), before)

    def test_refund_settlement_and_original_purchase_are_distinct(self):
        self.seed_claim()
        before = self.db_fingerprints()
        for question, expected in (
            ("购买的扣款别查了，请问当时退款的那张卡上能查到入账没？",
             [("after_sales", "answer", {"bank_receipt_status": "unverified"}, ["银行账单"], [])]),
            ("刚才说退款到账，我先不追问那个；翻回购买时整单实付是多少元？",
             [("payment", "answer", {"paid_cents": 9300, "amount_scope": "order"}, [], [])]),
        ):
            with self.subTest(question=question):
                self.check("CO-1007", question, expected)
        self.assertEqual(self.db_fingerprints(), before)


class OriginalModelSignedAuthority(SignedAuthority):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
