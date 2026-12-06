"""Verify that logistics history preserves the waybill in effect at each step."""

import argparse
from contextlib import closing
from datetime import datetime
from importlib import import_module
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
LOGISTICS = "/api/operator/store-logistics"
DETAIL = "/api/store/orders/detail?id="


def verify(origin, operator_key, orders_db, baseline):
    customer = store.customer(origin, 1)
    merchant = {"X-ShopFAQ-Operator": operator_key}
    order_id = store.order(origin, customer, [(store.KIT, 1)])["id"]
    numbers = ["WAY-" + uuid4().hex[:12].upper() for _ in range(3)]

    def update(action, stage, revision, **fields):
        return store.call(origin, LOGISTICS, {
            "order_id": order_id, "action": action, "expected_stage": stage,
            "expected_revision": revision, "request_id": str(uuid4()), **fields,
        }, merchant)["order"]

    update("ship", "pending", 0, carrier="顺丰速运", tracking=numbers[0])
    update("tracking", "shipped", 1, carrier="顺丰速运", tracking=numbers[1])
    update("out_for_delivery", "shipped", 2)
    update("tracking", "out_for_delivery", 3, carrier="京东物流", tracking=numbers[2])
    store.call(origin, store.ORDERS + "/advance", {"order_id": order_id, "action": "receive"}, customer)

    # Reproduce second-precision time stamps from legacy orders using this order only.
    with closing(sqlite3.connect(orders_db)) as db, db:
        original = db.execute("SELECT shipped_at FROM demo_orders WHERE order_id=?", (order_id,)).fetchone()
        assert original, "The HTTP server and disposable database must match"
        at = datetime.fromisoformat(original[0]).isoformat(timespec="seconds")
        db.execute("""UPDATE demo_orders SET created=?,shipped_at=?,out_for_delivery_at=?,received_at=?
                      WHERE order_id=?""", (at, at, at, at, order_id))
        db.execute("UPDATE demo_shipment_events SET at=? WHERE order_id=?", (at, order_id))

    purchased = store.call(origin, DETAIL + order_id, headers=customer)["order"]
    merchant_order = store.call(origin, LOGISTICS + "?id=" + order_id, headers=merchant)["order"]
    assert merchant_order["timeline"] == purchased["timeline"]
    historical = [(event["label"], event.get("tracking")) for event in purchased["timeline"]]
    if baseline:
        assert ("提交订单", numbers[1]) in historical and historical[-1] == ("更新运单", numbers[2]), historical
        print("Legacy same-second projection placed a waybill on order placement and updates after receipt.")
        return

    assert historical == [
        ("提交订单", None), ("发货", numbers[0]), ("更新运单", numbers[1]),
        ("派送", numbers[1]), ("更新运单", numbers[2]), ("确认收货", None),
    ], historical
    assert purchased["shipment"]["tracking"] == numbers[2]
    events = [row for row in store.call(origin, "/api/store/orders/notifications", headers=customer)["notifications"]
              if row["order_id"] == order_id]
    assert len({row["id"] for row in events}) == len(events)
    assert numbers[0] in next(row["message"] for row in events if row["title"] == "订单已发货")
    assert all(number not in next(row["message"] for row in events if row["title"] == "订单已提交")
               for number in numbers)

    with sync_playwright() as pw:
        for engine, width, height in ((pw.webkit, 320, 420), (pw.chromium, 390, 850), (pw.firefox, 1440, 850)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
                page.goto(origin + "/after-sales")
                page.get_by_role("button", name="登录顾客一", exact=True).click()
                page.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name="查看详情").click()
                page.get_by_role("tab", name="订单与物流").click()
                timeline = page.locator(".order-timeline")
                expect(timeline.locator("li > strong")).to_have_text([label for label, _ in historical])
                for row, number in zip(timeline.locator("li").all(), [tracking for _, tracking in historical]):
                    if number:
                        expect(row).to_contain_text(number)
                    else:
                        expect(row).not_to_contain_text("运单")
                expect(page.locator(".order-shipping-status")).to_contain_text(numbers[2])
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            print(f"{engine.name} {width}×{height}: dispatch, correction, delivery and receipt history passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    target = urlsplit(args.origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("The test creates orders and requires a disposable loopback store.")
    storage = args.state_dir.resolve() / "public-demo-store" / "store-orders.sqlite3"
    if not storage.is_file():
        parser.error("Start the disposable HTTP server with this state directory first.")
    verify(args.origin, args.key_file.read_text("ascii").strip(), storage, args.baseline)
