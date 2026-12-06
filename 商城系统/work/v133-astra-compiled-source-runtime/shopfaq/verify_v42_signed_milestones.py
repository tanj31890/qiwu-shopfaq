"""Signed HTTP comparisons of observable carrier milestones and warehouse receipt."""

from pathlib import Path
import unittest
from urllib.parse import urlencode

from verify_backend import BASE, SALES
import verify_v20_order as fixture
import verify_v33_signed_snapshots as snapshots


class SignedMilestones(unittest.TestCase):
    model = None
    setUp = fixture.OrderScope.setUp
    db_fingerprints = fixture.OrderScope.db_fingerprints
    request = snapshots.SignedSnapshots.request
    ask = snapshots.SignedSnapshots.ask

    def check_event(self, part, *, actor, stage, day, direction, line_id):
        code, body = self.fixture.request(self.base, BASE + "/orders/CO-1010?" + urlencode({"as_of": day}),
                                          token=self.fixture.b)
        self.assertEqual(code, 200, body)
        matching = [{"parcel_id": parcel["id"], "tracking": parcel["tracking"], **event}
                    for parcel in body["order"]["parcels"]
                    if parcel["direction"] == direction and any(item["line_id"] == line_id for item in parcel["items"])
                    for event in parcel["events"] if event["status"] == stage]
        evidence = {"actor": actor, "stage": stage, "recorded": bool(matching), "records": matching}
        self.assertEqual(part.get("source", {}).get("as_of"), day, part)
        self.assertEqual(part.get("facts", {}).get("direction"), direction, part)
        self.assertEqual(part["facts"].get("line_id"), line_id, part)
        self.assertEqual(part["facts"].get("requested_event"), evidence, part)
        for row in matching:
            self.assertIn(row["date"], part["text"], part)
        if not matching:
            self.assertIn("暂未登记", part["text"], part)

    def test_carrier_delivery_and_warehouse_receipt_have_different_dates(self):
        before = self.db_fingerprints()
        asks = (("L1这件退回的包裹，快递那边是哪天标记妥投的？", "carrier", "承运商记录妥投"),
                ("L1这个退件，仓库是哪日收到登记的？", "warehouse", "仓库实收"),
                ("青柠有线耳机退回的包裹，仓库实收是哪天？", "warehouse", "仓库实收"))
        for question, actor, stage in asks:
            with self.subTest(stage=stage):
                reply = self.ask(question)
                self.assertEqual(reply.get("topic"), "return_shipping", reply)
                self.check_event(reply, actor=actor, stage=stage, day="2026-11-21", direction="return", line_id="L1")
        self.assertEqual(before, self.db_fingerprints())

    def test_historical_carrier_delivery_does_not_imply_warehouse_receipt(self):
        before = self.db_fingerprints()
        question = "截至11月17日，L1退件仓库有没有收到登记？"
        historical = self.ask(question)
        self.check_event(historical, actor="warehouse", stage="仓库实收", day="2026-11-17",
                         direction="return", line_id="L1")
        self.assertNotIn("2026-11-18", historical["text"], historical)
        self.assertIn("承运商记录妥投", historical["text"], historical)
        unconfirmed = self.ask("我打算下周把这件寄回，仓库有实收登记吗？")
        self.assertEqual(unconfirmed["action"], "uncovered", unconfirmed)
        self.assertFalse(unconfirmed.get("facts"), unconfirmed)
        self.assertEqual(before, self.db_fingerprints())

    def test_milestone_on_each_direction_uses_only_the_requested_line(self):
        before = self.db_fingerprints()
        request = "L2原购包裹的快递哪天交付的？另问，L1的补寄新件哪天有揽收记录？"
        reply = self.ask(request)
        self.assertEqual([part["topic"] for part in reply["parts"]], ["shipping", "replacement_shipping"], reply)
        outbound, replacement = reply["parts"]
        self.check_event(outbound, actor="carrier", stage="承运商记录妥投", day="2026-11-21",
                         direction="outbound", line_id="L2")
        self.check_event(replacement, actor="carrier", stage="已揽收", day="2026-11-21",
                         direction="replacement", line_id="L1")
        self.assertEqual(before, self.db_fingerprints())

    def test_parcel_manifest_is_not_physical_receipt_or_quality_review(self):
        before = self.db_fingerprints()
        physical = self.ask("L1退件在仓库实际收到几件吗？")
        self.assertNotIn("manifest_quantity", physical["facts"], physical)
        self.assertIn("无法核对", physical["text"], physical)
        self.assertEqual(physical["facts"]["requested_event"]["actor"], "warehouse", physical)
        manifest = self.ask("L1原购包裹的装箱清单一共多少件？")
        self.assertEqual(manifest["facts"].get("manifest_quantity"), {"basis": "parcel_manifest", "units": 2}, manifest)
        self.assertEqual(before, self.db_fingerprints())

    def test_transport_scan_and_paid_application_remain_independent(self):
        status, created = self.fixture.request(self.base, SALES, {
            "order_id": "CO-1010", "line_id": "L1", "quantity": 1, "kind": "return", "opened": False,
            "reason": "模拟承运和申请层级", "request_id": "v42-milestone",
        }, token=self.fixture.b)
        self.assertEqual(status, 201, created)
        code, app = self.fixture.request(self.base, f'{SALES}/{created["claim"]["id"]}', token=self.fixture.b)
        self.assertEqual(code, 200, app)
        before = self.db_fingerprints()
        reply = self.ask("L1退回的包裹，仓库有实收登记吗？另外我的退货申请目前审核到了哪一步？")
        self.assertEqual([part["topic"] for part in reply["parts"]], ["return_shipping", "after_sales"], reply)
        self.check_event(reply["parts"][0], actor="warehouse", stage="仓库实收", day="2026-11-21",
                         direction="return", line_id="L1")
        self.assertEqual(reply["parts"][1]["facts"].get("claims"), [app["claim"]], reply)
        self.assertNotIn("eligible", reply["parts"][1]["facts"], reply)
        self.assertEqual(before, self.db_fingerprints())

    def test_legacy_outbound_order_status_is_available_at_its_own_scope(self):
        before = self.db_fingerprints()
        order_id = "CO-1007"
        code, body = self.fixture.request(self.base, BASE + "/orders/" + order_id, token=self.fixture.a)
        self.assertEqual(code, 200, body)
        self.assertNotIn("parcels", body["order"])
        answer = self.ask("原订单的快递签收了没有？", order_id)
        self.assertEqual(answer.get("facts"), {"shipment_scope": "original_order", "status": body["order"]["status"],
                                               "events": body["order"]["events"]}, answer)
        for query in ("L1原购包裹哪天承运妥投的？", "原购包裹的装箱清单一共多少件？", "原购包裹的仓库实收是哪天？"):
            with self.subTest(query=query):
                missing = self.ask(query, order_id)
                self.assertFalse(missing.get("facts"), missing)
        self.assertEqual(before, self.db_fingerprints())


class OriginalModelSignedMilestones(SignedMilestones):
    model = Path(__file__).resolve().parent / "v5_models" / "field-router.json"


if __name__ == "__main__":
    unittest.main(verbosity=2)
