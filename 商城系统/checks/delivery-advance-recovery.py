"""Verify recovery when the delivery progress or delivery destination response is lost."""

import argparse
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright

from order_fixtures import operator_shipment


def post(url, data, headers=None):
    response = requests.post(url, json=data, headers=headers, timeout=15)
    response.raise_for_status()
    return response.json()


def verify(origin, engine, width):
    base = origin + "/api/store/"
    token = post(base + "demo-login", {"account": "demo-01"})["token"]
    headers = {"Authorization": "Bearer " + token}
    order = post(base + "demo-orders", {
        "request": str(uuid4()), "destination_id": "north-home",
        "lines": [{"sku": "RETAIL-kikkerland-44878903476281", "quantity": 1}],
    }, headers)["order"]
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        submissions = []

        def intercept(route):
            submissions.append(route.request.post_data_json)
            if len(submissions) == 2:
                response = route.fetch()
                assert response.ok and response.json()["order"]["stage"] == "received"
            route.abort()

        page.goto(origin + "/after-sales")
        page.get_by_role("button", name="登录顾客一").click()
        page.locator("#order-query").fill(order["id"])
        open_detail = page.locator(f'[data-order-id="{order["id"]}"]').get_by_role("button", name="查看详情")
        open_detail.click()
        detail = page.locator("#demo-order-detail")
        status = detail.locator("#demo-detail-status")
        destination_updates = []

        def intercept_delivery(route):
            destination_updates.append(route.request.post_data_json)
            if len(destination_updates) == 1:
                route.abort()
            elif len(destination_updates) == 2:
                response = route.fetch()
                assert response.ok and response.json()["order"]["delivery"]["id"] == "north-office"
                route.abort()
            else:
                response = route.fetch()
                assert response.status == 409
                route.fulfill(response=response)

        page.route("**/demo-orders/delivery", intercept_delivery)
        edit = detail.locator(".edit-delivery")
        destination = edit.get_by_label("选择新的收货点")
        save = edit.get_by_role("button", name="保存收货点")
        edit.locator("summary").click()
        destination.select_option("north-office")
        save.click()
        expect(edit.locator(".detail-inline-status")).to_have_text("暂时无法确认操作结果，可在这里重试。")
        expect(destination).to_have_value("north-office")
        expect(detail.locator(".order-delivery > p").first).to_contain_text("楼下前台")
        save.click()
        expect(status).to_have_text("收货点已更新。")
        expect(detail.locator(".order-delivery > p").first).to_contain_text("办公楼服务台")
        expect(detail.locator("#demo-delivery-heading")).to_be_focused()

        edit.locator("summary").click()
        destination.select_option("north-home")
        operator_shipment(origin, order["id"], "ship")
        save.click()
        expect(status).to_have_text("收货点只能在待发货时修改。")
        expect(edit).to_have_count(0)
        expect(detail.locator(".order-delivery > p").first).to_contain_text("办公楼服务台")
        expect(detail.locator("#demo-delivery-heading")).to_be_focused()
        assert destination_updates == [
            {"order_id": order["id"], "destination_id": "north-office", "previous_destination_id": "north-home"},
            {"order_id": order["id"], "destination_id": "north-office", "previous_destination_id": "north-home"},
            {"order_id": order["id"], "destination_id": "north-home", "previous_destination_id": "north-office"},
        ]

        detail.locator("#close-demo-detail").click()
        operator_shipment(origin, order["id"], "out_for_delivery")
        page.route("**/demo-orders/advance", intercept)
        open_detail.click()
        receive = detail.get_by_role("button", name="确认收货", exact=True)
        receive.click()
        expect(status).to_have_text("暂时无法确认操作结果，可在这里重试。")
        expect(receive).to_be_enabled()
        expect(detail.locator(".order-timeline")).not_to_contain_text("确认收货")

        receive.click()
        expect(status).to_have_text("已确认收货。")
        expect(detail.locator("#demo-consult-heading")).to_be_focused()
        detail.get_by_role("tab", name="订单与物流").click()
        expect(receive).to_have_count(0)
        expect(detail.locator(".order-timeline")).to_contain_text("确认收货")
        assert submissions == [{"order_id": order["id"], "action": "receive"}] * 2
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    print(f"{engine} {width}: delivery and progress recovery, plus delivery conflict refresh, passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    url = urlsplit(args.origin)
    if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1") or not url.port or url.port in (8768, 8761):
        parser.error("Use an isolated local shop.")
    for engine, width in [("webkit", 320), ("firefox", 1440)]:
        verify(args.origin.rstrip("/"), engine, width)
