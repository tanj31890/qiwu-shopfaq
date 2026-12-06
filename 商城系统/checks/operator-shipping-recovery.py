"""Check committed-but-unconfirmed shipping writes and concurrent edits in a disposable shop."""

import argparse
from importlib import import_module
import os
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
LOGISTICS = "/api/operator/store-logistics"
NOTICES = "/api/store/orders/notifications"
SKU = "RETAIL-pablo-52169678946584"


def exercise(origin, key, engine, width):
    buyer = store.customer(origin, 1)
    operator = {"X-ShopFAQ-Operator": key}
    order_id = store.order(origin, buyer, [(SKU, 1)])["id"]
    detail = f"/api/store/orders/detail?id={order_id}"
    first_tracking = "QW-" + uuid4().hex[:12]
    corrected_tracking = "QW-" + uuid4().hex[:12]

    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850})
        page.goto(origin + "/operator", wait_until="networkidle")
        page.locator("#operator-key").fill(key)
        page.locator("#operator-unlock").click()
        page.get_by_role("tab", name="物流管理", exact=True).click()
        row = page.locator(f'#logistics-list [data-order-id="{order_id}"]')
        row.get_by_role("button", name="管理物流", exact=True).click()
        editor = page.locator("#logistics-editor")
        action = editor.locator("#logistics-action")
        carrier = editor.locator("#logistics-carrier")
        tracking = editor.locator("#logistics-tracking")
        save = editor.locator("#logistics-save")
        status = editor.locator("#logistics-editor-status")
        action.select_option("ship")
        carrier.fill("中通快递")
        tracking.fill(first_tracking)
        writes = []

        def drop_first_response(route):
            if route.request.method != "POST":
                route.continue_()
                return
            writes.append(route.request.post_data_json)
            if len(writes) == 1:
                assert route.fetch().ok
                route.abort()
            else:
                route.continue_()

        page.route(origin + LOGISTICS, drop_first_response)
        save.click()
        expect(status).to_have_text("暂时无法确认保存结果。可按原操作重试，或关闭后查看最新记录。")
        dispatched = store.call(origin, detail, headers=buyer)["order"]
        assert dispatched["stage"] == "shipped" and dispatched["shipment"]["revision"] == 1
        expect(save).to_have_text("按原操作重试")
        for field in (action, carrier, tracking):
            expect(field).to_be_disabled()
        expect(tracking).to_have_value(first_tracking)
        save.click()
        expect(status).to_contain_text("已保存")
        assert len(writes) == 2 and writes[0] == writes[1]
        assert store.call(origin, detail, headers=buyer)["order"]["shipment"]["revision"] == 1
        notices = store.call(origin, NOTICES, headers=buyer)["notifications"]
        shipping = [item for item in notices if item["order_id"] == order_id and item["title"] == "订单已发货"]
        assert len(shipping) == 1 and first_tracking in shipping[0]["message"]

        action.select_option("tracking")
        tracking.fill("STALE-" + uuid4().hex[:12])
        store.call(origin, LOGISTICS, {"order_id": order_id, "action": "tracking", "expected_stage": "shipped",
                   "expected_revision": 1, "request_id": str(uuid4()), "carrier": "中通快递",
                   "tracking": corrected_tracking}, operator)
        save.click()
        expect(status).to_contain_text("请核对最新记录")
        expect(editor.locator("#logistics-detail")).to_contain_text(corrected_tracking)
        expect(tracking).to_have_value(corrected_tracking)
        current = store.call(origin, detail, headers=buyer)["order"]["shipment"]
        assert current["revision"] == 2 and current["tracking"] == corrected_tracking
    print(f"{engine} {width}: committed response loss, one identical retry, one buyer notice, stale edit recovery", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    endpoint = urlsplit(args.origin)
    if endpoint.hostname != "127.0.0.1" or endpoint.scheme != "http" or not endpoint.port or endpoint.port in (8761, 8768):
        parser.error("Use a disposable local shop.")
    for engine, width in (("firefox", 1440), ("webkit", 390)):
        exercise(args.origin, os.environ["SHOPFAQ_OPERATOR_KEY"], engine, width)
