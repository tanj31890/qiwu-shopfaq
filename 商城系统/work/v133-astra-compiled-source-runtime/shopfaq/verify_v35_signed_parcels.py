"""Verify signed transport targets over real HTTP and authorized order snapshots."""

from pathlib import Path
import unittest
from urllib.parse import urlencode

from verify_backend import BASE
import verify_v33_signed_snapshots as snapshots
import verify_v20_order as fixture


class SignedParcelReads(unittest.TestCase):
    model = None
    setUp = fixture.OrderScope.setUp
    db_fingerprints = fixture.OrderScope.db_fingerprints
    request = snapshots.SignedSnapshots.request
    ask = snapshots.SignedSnapshots.ask

    def verify_target(self, result, day, tracking, topic, direction):
        status, body = self.fixture.request(self.base, BASE + "/orders/CO-1010?" + urlencode({"as_of": day}),
                                            token=self.fixture.b)
        self.assertEqual(status, 200, body)
        expected = [item for item in body["order"]["parcels"] if item["tracking"] == tracking]
        self.assertEqual(len(expected), 1, body)
        self.assertEqual(result["topic"], topic, result)
        self.assertEqual(result["action"], "answer", result)
        self.assertEqual(result["source"]["as_of"], day, result)
        self.assertEqual(result["facts"]["direction"], direction, result)
        self.assertEqual(result["facts"]["parcels"], expected, result)
        self.assertIn(tracking, result["text"])

    def test_read_a_known_transport_identifier_without_assuming_outbound(self):
        before = self.db_fingerprints()
        for query, day, tracking, topic, direction in (
            ("截至11月17日，DEMO-R1010A 最近一条记录是什么？", "2026-11-17", "DEMO-R1010A", "return_shipping", "return"),
            ("请核对 PK-1010X1 这段目前有什么扫描动态？", "2026-11-21", "DEMO-X1010A", "replacement_shipping", "replacement"),
            ("订单里当初寄给我的第二箱，承运编号是多少？", "2026-11-21", "DEMO-O1010B", "split_shipping", "outbound"),
        ):
            with self.subTest(query=query):
                self.verify_target(self.ask(query), day, tracking, topic, direction)
        self.assertEqual(self.db_fingerprints(), before)

    def test_two_independent_transport_identifiers_are_not_one_ambiguous_target(self):
        before = self.db_fingerprints()
        for left, right in (("DEMO-R1010A", "DEMO-X1010A"), ("DEMO-X1010A", "DEMO-R1010A"),
                            ("DEMO-O1010A", "DEMO-O1010B")):
            with self.subTest(left=left):
                query = f"请核对 {left} 的最后一条动态，以及 {right} 的最新一条是什么？"
                result = self.ask(query)
                parts = result["parts"]
                self.assertEqual(len(parts), 2, parts)
                for part, tracking in zip(parts, (left, right)):
                    direction = {"R": "return", "X": "replacement", "O": "outbound"}[tracking[5]]
                    topic = "shipping" if direction == "outbound" else f"{direction}_shipping"
                    self.verify_target(part, "2026-11-21", tracking, topic, direction)
                self.assertNotIn("parcels", result["facts"], result)
        self.assertEqual(self.db_fingerprints(), before)

    def test_transfer_party_is_bound_to_the_transport_segment(self):
        before = self.db_fingerprints()
        requests = (
            ("我从收货地把东西发往你们收货仓了，这段运输现在到哪一步？", "DEMO-R1010A", "return"),
            ("仓库把另发的货送给我，这一程运输最新一条是什么？", "DEMO-X1010A", "replacement"),
        )
        for text, tracking, direction in requests:
            with self.subTest(direction=direction):
                self.verify_target(self.ask(text), "2026-11-21", tracking, f"{direction}_shipping", direction)
        self.assertEqual(self.db_fingerprints(), before)

    def test_missing_or_inconsistent_transport_reference_does_not_show_unasked_facts(self):
        before = self.db_fingerprints()
        cases = (
            "截至11月18日，查 DEMO-X1010A 的最近一条记录。",
            "查 DEMO-ABSENT501 的最近一条记录。",
            "原购承运的 DEMO-R1010A 是什么状态？",
            "查 DEMO-R1010A 和 DEMO-X1010A 的最近一条记录。",
            "如果我把未寄出的东西发往你们收货仓，这段运输现在有记录吗？",
            "我准备把旧件发往你们收货仓，这段运输有没有扫描记录？",
        )
        for question in cases:
            with self.subTest(question=question):
                result = self.ask(question)
                self.assertIn(result["action"], {"uncovered", "clarify"}, result)
                self.assertFalse(result.get("facts"), result)
                self.assertNotIn("DEMO-", result["text"], result)
        self.assertEqual(self.db_fingerprints(), before)

    def test_transport_and_service_procedure_have_independent_targets(self):
        before = self.db_fingerprints()
        result = self.ask("请查 DEMO-R1010A 的最近一条记录。另问，我现在怎么发起新的退货申请？")
        parcel, procedure = result["parts"]
        self.verify_target(parcel, "2026-11-21", "DEMO-R1010A", "return_shipping", "return")
        self.assertEqual(procedure["topic"], "after_sales", result)
        self.assertEqual(procedure["next_action"]["kind"], "after_sales_quote", result)
        self.assertNotIn("claims", procedure["facts"], result)
        self.assertEqual(self.db_fingerprints(), before)

    def test_reported_carrier_number_is_not_active_when_only_payment_is_requested(self):
        before = self.db_fingerprints()
        payment = "现在只查整笔订单的实付总额是多少元？"
        for background in ("以前记录过单号 DEMO-R1010A。", "查 DEMO-R1010A 最近一条记录。这个先不用查。"):
            with self.subTest(background=background):
                result = self.ask(background + payment)
                self.assertEqual(result.get("topic"), "payment", result)
                self.assertEqual(result["facts"]["paid_cents"], 16600, result)
                self.assertNotIn("DEMO-", result["text"], result)
        self.assertEqual(self.db_fingerprints(), before)


class OriginalModelSignedParcelReads(SignedParcelReads):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
