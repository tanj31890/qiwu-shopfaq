"""Offline component tests for disputed incoming parcels. All databases are temporary."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from after_sales import AfterSales, SCHEMA
from commerce_catalog import CommerceCatalog
from commerce_errors import CommerceError
from engine import Shop


class InspectionFlow(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "claims.sqlite3"
        self.catalog = CommerceCatalog(Shop())
        self.store = AfterSales(self.path, self.catalog)
        self.body = dict(order_id="CO-1007", line_id="L1", quantity=2, kind="return", opened=False,
                         request_id="first", reason="未拆封退货")
        self.submitted, _ = self.store.create("CUST001", self.body)
        self.approved = self.act(self.submitted, "approve", "审核退货条件")
        self.received = self.act(self.approved, "receive", "已签收退回包裹", quantity_received=2)

    def act(self, row, action, note, key=None, **fields):
        body = dict(action=action, expected_revision=row["revision"], note=note, **fields)
        if key:
            body["request_id"] = key
        return self.store.transition(row["id"], body)

    def denied(self, status, fn, *args):
        with self.assertRaises(CommerceError) as exc:
            fn(*args)
        self.assertEqual(exc.exception.status, status)

    def test_hold_restart_holds_both_balances_then_reject(self):
        self.denied(400, self.act, self.received, "flag_dispute", " ")
        hold = self.act(self.received, "flag_dispute", "件数与回寄清单不符", "inspect-1")
        self.assertEqual((hold["status"], hold["revision"]), ("inspection_hold", 4))
        self.assertEqual(hold["ledger"], [])
        self.store = AfterSales(self.path, self.catalog)
        self.assertEqual(self.act(self.received, "flag_dispute", "件数与回寄清单不符", "inspect-1"), hold)
        self.assertEqual(self.store.operator_list("inspection_hold")[0]["id"], hold["id"])
        self.assertEqual(self.store.operator_list("received"), [])
        quote = self.store.quote("CUST001", self.body)
        self.assertEqual((quote["available_quantity"], quote["available_refund_cents"]), (0, 0))
        self.denied(409, self.store.create, "CUST001", dict(self.body, request_id="overlap"))
        self.denied(409, self.act, hold, "complete", "不能跳过异议")
        self.denied(409, self.store.cancel, "CUST001", hold["id"], dict(expected_revision=4))
        self.denied(400, self.act, hold, "reject", "")
        rejected = self.act(hold, "reject", "二次核对退回的是其他型号", "reject-1")
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rejected["ledger"], [])
        self.assertEqual(rejected["timeline"][-1]["from_status"], "inspection_hold")
        self.assertEqual(self.act(hold, "reject", "二次核对退回的是其他型号", "reject-1"), rejected)
        self.denied(409, self.store.create, "CUST001", dict(self.body, request_id="before-reconciliation"))
        reconciled = self.act(rejected, "reconcile_custody", "逐件核对，两件均非订单原件", "wrong-model",
                              custody_outcome="not_ordered_item", quantity_reconciled=2)
        self.assertEqual((reconciled["held_quantity"], reconciled["ledger"]), (0, []))
        next_claim, created = self.store.create("CUST001", dict(self.body, request_id="resubmitted"))
        self.assertTrue(created)
        self.assertNotEqual(next_claim["id"], rejected["id"])

    def test_resolution_then_complete_once(self):
        hold = self.act(self.received, "flag_dispute", "包装条码需复核")
        self.denied(400, self.act, hold, "clear_dispute", " ")
        clear = self.act(hold, "clear_dispute", "按实物序列号核对，型号与件数相符", "clear-1")
        self.assertEqual(clear["status"], "received")
        self.assertEqual(clear["ledger"], [])
        done = self.act(clear, "complete", "模拟退回实付金额", "finish-1")
        self.assertEqual(len(done["ledger"]), 1)
        self.assertEqual(done["ledger"][0]["amount_cents"], 9300)
        self.store = AfterSales(self.path, self.catalog)
        self.assertEqual(self.act(clear, "complete", "模拟退回实付金额", "finish-1"), done)
        self.denied(409, self.store.create, "CUST001", dict(self.body, request_id="duplicate"))

    def test_concurrent_resolutions_have_one_winner(self):
        hold = self.act(self.received, "flag_dispute", "实物型号待复核")
        def attempt(action):
            try:
                return self.act(hold, action, "二次核查情况已记录")["status"]
            except CommerceError as exc:
                self.assertEqual(exc.status, 409)
                return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(attempt, ("reject", "clear_dispute")))
        self.assertEqual(result.count("conflict"), 1)
        final = self.store.detail("CUST001", hold["id"])
        self.assertEqual((final["revision"], len(final["timeline"]), len(final["ledger"])), (5, 5, 0))
        quote = self.store.quote("CUST001", self.body)
        self.assertFalse(quote["eligible"])
        self.assertEqual(final["held_quantity"], 2 if final["status"] == "rejected" else 0)

    def test_upgrade_legacy_rows_and_history(self):
        old = self.path.with_name("prior.sqlite3")
        with closing(sqlite3.connect(old)) as dst, closing(sqlite3.connect(self.path)) as src, dst:
            for ddl in SCHEMA:
                dst.execute(ddl)
            for table in ("as_claims", "as_events", "as_ledger"):
                columns = [r[1] for r in dst.execute(f"PRAGMA table_info({table})")]
                self.assertNotIn("inspection_hold", columns)
                names = ",".join(columns)
                marks = ",".join("?" for _ in columns)
                dst.executemany(f"INSERT INTO {table} ({names}) VALUES ({marks})",
                                src.execute(f"SELECT {names} FROM {table}"))
        self.store = AfterSales(old, self.catalog)
        self.assertEqual(self.store.detail("CUST001", self.received["id"]), self.received)
        self.assertEqual(self.act(self.received, "flag_dispute", "升级后原件核对")["status"], "inspection_hold")


if __name__ == "__main__":
    unittest.main(verbosity=2)
