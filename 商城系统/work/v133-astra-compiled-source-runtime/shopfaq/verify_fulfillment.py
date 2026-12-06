"""Offline red-team regression for imported parcel manifests and their after-sales occupancy."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from after_sales import AfterSales
from commerce_catalog import CommerceCatalog, DEMO_PATH
from commerce_errors import CommerceError
from commerce_fulfillment import external_service_units, parcel_answer
from engine import Shop


class FulfillmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shop = Shop()
        cls.raw = json.loads(DEMO_PATH.read_text(encoding="utf-8-sig"))
        cls.catalog = CommerceCatalog(cls.shop)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def modified(self, fn):
        raw = deepcopy(self.raw)
        order = next(o for o in raw["orders"] if o["id"] == "CO-1010")
        fn(order)
        path = self.tmp / "catalog.json"
        path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        return CommerceCatalog(self.shop, path)

    def order(self, day=None, catalog=None):
        return (catalog or self.catalog).get_order("CUST002", "CO-1010", day)

    def answer(self, question, topic="shipping", day=None, catalog=None):
        return parcel_answer(self.shop, self.order(day, catalog), question, topic)

    def test_cross_owner_indistinguishable(self):
        for day in (None, "2026-11-09", "2026-11-16"):
            errors = []
            for key in ("CO-1010", "CO-9999"):
                with self.assertRaises(CommerceError) as exc:
                    self.catalog.get_order("CUST001", key, day)
                errors.append((exc.exception.status, exc.exception.code, str(exc.exception)))
            self.assertEqual(errors[0], errors[1])
            self.assertEqual(errors[0][0], 404)

    def test_historical_snapshots_and_all_event_cutoffs(self):
        counts = [0, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4]
        for d, count in enumerate(counts, 10):
            day = f"2026-11-{d}"
            p = self.order(day)["parcels"]
            with self.subTest(day=day):
                self.assertEqual(len(p), count)
                self.assertTrue(all(e["date"] <= day for box in p for e in box["events"]))
                self.assertTrue(all(box["status"] == box["events"][-1]["status"] for box in p))
        for day, forbidden in (("2026-11-10", "DEMO-"), ("2026-11-11", "DEMO-O1010B"),
                               ("2026-11-15", "DEMO-R1010A"), ("2026-11-18", "DEMO-X1010A")):
            self.assertNotIn(forbidden, json.dumps(self.order(day)))
        self.assertEqual(self.order("2026-11-14")["status"], "部分签收")
        with self.assertRaises(CommerceError):
            self.order("2026-11-22")

    def test_return_receipt_is_distinct_from_carrier_delivery(self):
        for day, state in ((16, "已揽收"), (17, "承运商记录妥投"), (18, "仓库实收")):
            text, facts, _ = self.answer("我寄回去的退件物流到哪了？", "return_shipping", f"2026-11-{day}")
            self.assertEqual(facts["parcels"][0]["status"], state)
            self.assertIn("DEMO-R1010A", text)
            self.assertNotIn("DEMO-O1010", text)
            if day < 18:
                self.assertNotIn("仓库实收", json.dumps(facts, ensure_ascii=False))

    def test_replacement_does_not_reuse_original_or_return(self):
        for day, status in ((18, None), (19, "已制单"), (20, "已揽收"), (21, "运输中")):
            text, facts, _ = self.answer("换货后的新耳机发货了吗？", "replacement_shipping", f"2026-11-{day}")
            self.assertNotIn("DEMO-R", text)
            self.assertNotIn("DEMO-O", text)
            if status:
                self.assertEqual(facts["parcels"][0]["status"], status)
                self.assertIn("DEMO-X1010A", text)
            else:
                self.assertIsNone(facts)
                self.assertNotIn("DEMO-X1010A", text)

    def test_manifest_line_projection_and_ordinals(self):
        for selector in ("L1", "青柠耳机", "耳机", "SKU003", "ＳＫＵ００３"):
            _, facts, _ = self.answer(selector + "到哪了？", day="2026-11-14")
            self.assertEqual([p["status"] for p in facts["parcels"]], ["承运商记录妥投", "派送中"])
            self.assertEqual([p["items"] for p in facts["parcels"]],
                             [[dict(line_id="L1", product_id="SKU003", quantity=1)]] * 2)
        for text in ("第二个包裹", "第２包", "DEMO-O1010B"):
            self.assertEqual(self.answer(text)[1]["parcels"][0]["ordinal"], 2)
        for text in ("L2第二包", "原单 DEMO-R1010A", "顺丰 SF123456789000", "第27包"):
            self.assertIsNone(self.answer(text)[1])
        for tracking, direction in (("DEMO-R1010A", "return"), ("PK-1010X1", "replacement")):
            self.assertEqual(self.answer("查运单 " + tracking)[1]["direction"], direction)
        self.assertIsNone(self.answer("查运单 DEMO-X1010A", day="2026-11-18")[1])
        self.assertEqual(self.answer("充电线快递")[1]["parcel_count"], 1)

    def test_ambiguous_and_unpurchased_do_not_inherit_order_status(self):
        for text in ("这件到哪了", "SKU999包裹", "L9物流", "L2 SKU003", "水杯到哪了", "假牌耳机的快递号",
                     "L1和L2包裹", "充电器有物流吗", "另一个快递单号", "第二副耳机发货了吗"):
            with self.subTest(text=text):
                message, facts, missing = self.answer(text)
                self.assertIsNone(facts)
                self.assertTrue(missing)
                self.assertNotIn("DEMO-", message)

    def test_projection_is_immutable_and_hides_unmodeled_future_fields(self):
        def future(o):
            box = o["parcels"][0]
            box["future_carrier_note"] = "future"
            box["items"][0]["future_case"] = "future"
            box["events"][0]["later_signature"] = "future"
        catalog = self.modified(future)
        first = self.order("2026-11-11", catalog)["parcels"]
        self.assertNotIn("future", json.dumps(first))
        first[0]["items"].clear()
        self.assertEqual(len(self.order("2026-11-11", catalog)["parcels"][0]["items"]), 2)

    def test_legacy_data_keeps_order_wide_and_directional_fallback(self):
        order = self.catalog.get_order("CUST002", "CO-1002")
        self.assertNotIn("parcels", order)
        self.assertIsNone(parcel_answer(self.shop, order, "原订单的快递签收了没有？", "shipping"))
        self.assertIsNone(parcel_answer(self.shop, order, "退件运单", "return_shipping"))
        text, facts, _ = parcel_answer(self.shop, order, "L1的快递签收了吗？", "shipping")
        self.assertIsNone(facts)
        self.assertNotIn(order["tracking"], text)

    def test_refuse_inconsistent_or_cross_order_manifests(self):
        for label, fn in (
            ("quantity", lambda p: p[0]["items"][0].update(quantity=True)),
            ("over ship", lambda p: p[0]["items"][0].update(quantity=2)),
            ("cross line", lambda p: p[0]["items"][0].update(product_id="SKU002")),
            ("alien line", lambda p: p[0]["items"][0].update(line_id="L88")),
            ("wrong direction", lambda p: p[2].update(direction="replacement")),
            ("wrong source", lambda p: p[2].update(source_parcel_id="PK-OTHER")),
            ("over return", lambda p: p[2]["items"][0].update(quantity=2)),
            ("over replace", lambda p: p[3]["items"][0].update(quantity=2)),
            ("future scan", lambda p: p[3]["events"][-1].update(date="2026-11-22")),
            ("before receipt", lambda p: p[3]["events"][0].update(date="2026-11-16")),
            ("missing signature", lambda p: p[1]["events"][-1].update(status="运输中")),
            ("duplicate id", lambda p: p[1].update(id=p[0]["id"])),
            ("duplicate tracking", lambda p: p[1].update(tracking=p[0]["tracking"])),
            ("duplicate ordinal", lambda p: p[1].update(ordinal=1)),
            ("events reversed", lambda p: p[2]["events"].reverse()),
        ):
            with self.subTest(label=label), self.assertRaises(ValueError):
                self.modified(lambda order: fn(order["parcels"]))

    def test_counterfactual_manifest_changes_qty_and_tracking(self):
        def change(order):
            order["lines"][0]["quantity"] = 3
            order["parcels"][1]["items"][0]["quantity"] = 2
            order["parcels"][1]["tracking"] = "DEMO-ALT999"
        msg, facts, _ = self.answer("L1第2包", catalog=self.modified(change))
        self.assertIn("DEMO-ALT999", msg)
        self.assertNotIn("DEMO-O1010B", msg)
        self.assertEqual(facts["parcels"][0]["items"][0]["quantity"], 2)
        self.assertIn("DEMO-O1010B", self.answer("L1第2包")[0])

    def test_imported_occupancy_and_concurrent_different_requests(self):
        path = self.tmp / "claims.sqlite3"
        store = AfterSales(path, self.catalog)
        payload = dict(order_id="CO-1010", line_id="L1", quantity=1, kind="return", opened=False, reason="模拟未拆")
        quote = store.quote("CUST002", payload)
        self.assertEqual((quote["available_quantity"], quote["available_refund_cents"], quote["refund_cents"]), (1, 10100, 6500))
        self.assertEqual(external_service_units(self.order(), "L1"), 1)
        def submit(n):
            try:
                return store.create("CUST002", dict(payload, request_id=f"new-{n}"))[0]["id"]
            except CommerceError as exc:
                self.assertEqual(exc.status, 409)
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(submit, range(4)))
        self.assertEqual(sum(bool(i) for i in ids), 1)
        reopened = AfterSales(path, self.catalog)
        post = reopened.quote("CUST002", payload)
        self.assertEqual((post["eligible"], post["available_quantity"], post["available_refund_cents"]), (False, 0, 3600))
        survivor = next(i for i in ids if i)
        reopened.cancel("CUST002", survivor, {"expected_revision": 1})
        self.assertEqual(reopened.quote("CUST002", payload)["available_quantity"], 1)
        with self.assertRaises(CommerceError):
            reopened.quote("CUST001", payload)

    def test_expiry_uses_matching_original_line_date(self):
        def earlier(order):
            box = order["parcels"][0]
            box["events"] = [{"date": "2026-11-10", "status": "承运商记录妥投"}]
        store = AfterSales(self.tmp / "claims.sqlite3", self.modified(earlier))
        payload = dict(order_id="CO-1010", line_id="L2", quantity=1, kind="return", opened=False)
        quote = store.quote("CUST002", payload)
        self.assertFalse(quote["eligible"])
        self.assertIn("outside_window", quote["reason_codes"])
        self.assertEqual((quote["deadline"], quote["signed_on"]), ("2026-11-20", "2026-11-10"))
        fresh = store.quote("CUST002", dict(payload, line_id="L1"))
        self.assertTrue(fresh["eligible"])
        self.assertEqual((fresh["available_quantity"], fresh["signed_on"]), (1, "2026-11-15"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

