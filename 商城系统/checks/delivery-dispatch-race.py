"""Verify merchant dispatch uses the buyer's latest confirmed collection point."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


service = import_module("store-order-service")
LOGISTICS = "/api/operator/store-logistics"
NOTICES = "/api/store/orders/notifications"


def exercise(origin, key, merchant_engine, buyer_engine, width, *, baseline):
    buyer = service.customer(origin, 1)
    other = service.customer(origin, 2)
    order = service.call(origin, service.ORDERS, {
        "request": str(uuid4()), "destination_id": "north-home", "lines": [{"sku": service.KIT, "quantity": 1}],
    }, buyer)["order"]
    order_path = "/api/store/orders/detail?id=" + order["id"]
    discarded_tracking = "OLD-" + uuid4().hex[:12]
    confirmed_tracking = "NEW-" + uuid4().hex[:12]

    def purchased():
        return service.call(origin, order_path, headers=buyer)["order"]

    def shipping_notices():
        return [entry for entry in service.call(origin, NOTICES, headers=buyer)["notifications"]
                if entry["order_id"] == order["id"] and entry["title"] == "订单已发货"]

    with merchant_engine.launch() as merchants, buyer_engine.launch() as buyers:
        shop = merchants.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        customer = buyers.new_page(viewport={"width": 1440 if width == 320 else 320, "height": 900},
                                   reduced_motion="reduce")
        shop.goto(origin + "/operator", wait_until="networkidle")
        shop.locator("#operator-key").fill(key)
        shop.locator("#operator-unlock").click()
        shop.get_by_role("tab", name="物流管理", exact=True).click()
        shop.locator(f'#logistics-list [data-order-id="{order["id"]}"]').get_by_role("button", name="管理物流").click()
        panel = shop.locator("#logistics-editor")
        destination = panel.locator("#logistics-detail")
        panel.locator("#logistics-action").select_option("ship")
        if baseline:
            expect(destination).not_to_contain_text("楼下前台")
        else:
            expect(destination).to_contain_text("收货点")
            expect(destination).to_contain_text("楼下前台")
        carrier = panel.locator("#logistics-carrier")
        tracking = panel.locator("#logistics-tracking")
        save = panel.locator("#logistics-save")
        status = panel.locator("#logistics-editor-status")
        carrier.fill("中通快递")
        tracking.fill(discarded_tracking)

        customer.goto(origin + "/after-sales", wait_until="networkidle")
        customer.get_by_role("button", name="登录顾客一", exact=True).click()
        open_order = customer.locator(f'[data-order-id="{order["id"]}"]').get_by_role("button", name="查看详情")
        open_order.click()
        delivery = customer.locator("#demo-order-detail .edit-delivery")
        delivery.locator("summary").click()
        delivery.get_by_label("选择新的收货点").select_option("north-office")
        delivery.get_by_role("button", name="保存收货点").click()
        expect(customer.locator(".order-delivery > p").first).to_contain_text("办公楼服务台")
        changed = purchased()
        assert changed["delivery"]["id"] == "north-office" and changed["delivery_updated_at"]

        attempts = []

        def handle_write(route):
            if route.request.method != "POST":
                route.continue_()
                return
            response = route.fetch()
            attempts.append((route.request.post_data_json, response.status))
            if not baseline and len(attempts) == 2:
                assert response.ok
                route.abort()
            else:
                route.fulfill(response=response)

        shop.route(origin + LOGISTICS, handle_write)
        save.click()
        if baseline:
            expect(status).to_contain_text("已保存")
            committed = purchased()
            assert committed["stage"] == "shipped" and committed["shipment"]["tracking"] == discarded_tracking
            assert committed["delivery"]["id"] == "north-office"
            assert attempts[0][1] == 200
            print(f"{merchant_engine.name} {width}: stale dispatch committed after buyer moved the collection point",
                  flush=True)
            return

        expect(status).to_contain_text("收货点已更新，本次发货未登记")
        expect(destination).to_contain_text("办公楼服务台")
        expect(destination).not_to_contain_text("楼下前台")
        expect(tracking).to_have_value("")
        assert purchased()["stage"] == "pending" and not shipping_notices()
        assert attempts[0][1] == 409 and attempts[0][0]["expected_delivery_updated_at"] is None

        carrier.fill("中通快递")
        tracking.fill(confirmed_tracking)
        save.click()
        expect(save).to_have_text("按原操作重试")
        expect(tracking).to_be_disabled()
        save.click()
        expect(status).to_contain_text("已保存")
        sent = purchased()
        assert [response_code for _, response_code in attempts] == [409, 200, 200]
        assert attempts[1][0] == attempts[2][0] and attempts[1][0]["request_id"] != attempts[0][0]["request_id"]
        assert attempts[1][0]["expected_delivery_updated_at"] == changed["delivery_updated_at"]
        assert sent["stage"] == "shipped" and sent["shipment"]["revision"] == 1
        assert sent["delivery"]["id"] == "north-office" and sent["shipment"]["tracking"] == confirmed_tracking
        notices = shipping_notices()
        assert len(notices) == 1 and confirmed_tracking in notices[0]["message"]
        service.call(origin, order_path, headers=other, expected=404)

        customer.locator("#close-demo-detail").click()
        open_order.click()
        expect(customer.locator(".order-delivery > p").first).to_contain_text("办公楼服务台")
        expect(customer.locator(".order-shipping-status")).to_contain_text(confirmed_tracking)
        expect(customer.locator(".order-shipping-status")).not_to_contain_text(discarded_tracking)
        for page in (shop, customer):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(f"{merchant_engine.name} {width}: blocked stale dispatch, retried actual waybill once, matched buyer record",
          flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    target = urlsplit(args.origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("This test writes orders. Use a disposable loopback store.")
    key = args.key_file.read_text(encoding="ascii").strip()
    with sync_playwright() as pw:
        for merchant, buyer, width in ((pw.webkit, pw.firefox, 320), (pw.firefox, pw.webkit, 1440)):
            exercise(args.origin, key, merchant, buyer, width, baseline=args.baseline)
