"""Exercise exact retry and real recovery of item cancellation and parcel handoff."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")


def reopen(page, origin, order_id, *, login=False):
    if login:
        page.goto(origin + "/after-sales")
        page.get_by_role("button", name="登录顾客一", exact=True).click()
        page.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name="查看详情", exact=True).click()
    else:
        page.reload()
    dialog = page.get_by_role("dialog", name="订单详情")
    expect(dialog.get_by_role("tab", name="订单与物流")).to_be_visible()
    expect(dialog.locator(".order-detail-overview")).to_contain_text(order_id)
    return dialog


def interrupt(page, route_path, commit):
    writes = []

    def lose_reply(route):
        writes.append(route.request.post_data_json)
        if len(writes) > 1:
            route.continue_()
            return
        if commit:
            assert route.fetch().ok
        route.abort()

    def stop_confirmation(route):
        if "check" in route.request.url:
            route.fulfill(status=503, json={"error": "暂时读不到订单。"})
        else:
            route.continue_()

    page.route("**/demo-orders/detail?*", stop_confirmation)
    page.route(route_path, lose_reply)
    return writes, lose_reply


def cancel_line(browser, origin, width, baseline):
    customer = store.customer(origin, 1)
    order_id = store.order(origin, customer, [(store.SHIRT, 3), (store.KIT, 1)])["id"]
    page = browser.new_page(viewport={"width": width, "height": 720}, reduced_motion="reduce")
    dialog = reopen(page, origin, order_id, login=True)
    panel = dialog.locator("#demo-purchase-recovery")
    form = dialog.locator(f'[id="demo-cancel-line-{store.SHIRT}"]')

    def cancel():
        dialog.get_by_role("tab", name="订单与物流").click()
        if form.get_attribute("open") is None:
            form.locator("summary").click()
        form.get_by_role("button", name="确认取消所选数量").click()

    def recorded():
        order = store.call(origin, f"/api/store/orders/detail?id={order_id}", headers=customer)["order"]
        return [row["request"] for row in order["line_cancellations"]]

    endpoint = "**/demo-orders/cancel-line"
    for committed in (True, False):
        writes, handler = interrupt(page, endpoint, committed)
        cancel()
        expect(form.get_by_role("status")).to_contain_text("暂时无法确认操作结果")
        assert len(writes) == 1 and (writes[0]["request"] in recorded()) is committed
        reopen(page, origin, order_id)
        dialog.get_by_role("tab", name="订单与物流").click()
        if baseline:
            expect(panel).to_be_hidden()
            expect(dialog.locator("#demo-detail-status")).not_to_contain_text("已找回上次")
            page.unroute(endpoint, handler)
            continue
        if committed:
            expect(dialog.locator("#demo-detail-status")).to_contain_text("已找回上次提交的结果。所选数量已取消。")
            expect(panel).to_be_hidden()
            assert len(writes) == 1
        else:
            expect(panel).to_contain_text("取消商品的提交结果待确认")
            cancel()
            expect(dialog.locator("#demo-detail-status")).to_contain_text("请先确认上一次提交的结果")
            assert len(writes) == 1
            panel.get_by_role("button", name="按原内容重试取消商品", exact=True).click()
            expect(dialog.locator("#demo-detail-status")).to_contain_text("所选数量已取消。")
            assert len(writes) == 2 and writes[0] == writes[1]
        assert recorded().count(writes[0]["request"]) == 1
        page.unroute(endpoint, handler)
    page.close()


def handoff(browser, origin, width, operator_key, baseline, archived):
    customer = store.customer(origin, 1)
    merchant = {"X-ShopFAQ-Operator": operator_key}
    if archived:
        orders = store.call(origin, "/api/store/orders", headers=customer)["orders"]
        initial = sorted((row for row in orders if row.get("initial_purchase")), key=lambda row: row["id"] != "CO-1105")
        eligible = []
        for item in initial:
            detail = store.call(origin, f"/api/store/orders/detail?id={item['id']}", headers=customer)["order"]
            eligible.extend((detail["id"], line["sku"]) for line in detail["lines"]
                            if line.get("service", {}).get("return", {}).get("eligible"))
        assert eligible, "Use a fresh isolated store with a returnable initial purchase."
        order_id, sku = eligible[0]
        extra = {"opened": False}
    else:
        sku = store.KIT
        order_id = store.order(origin, customer, [(sku, 1)], received=True, key=operator_key)["id"]
        extra = {}
    nonce = str(uuid4())
    claims = store.call(origin, store.ORDERS + "/return", {
        "order_id": order_id, "sku": sku, "quantity": 1, "reason": "核对退件交接记录", "request": nonce, **extra,
    }, customer)["order"]["returns"]
    claim = next(row for row in claims if row["request"] == nonce)
    root = "/api/commerce/operator/claims/" if archived else "/api/operator/store-returns/"
    store.call(origin, root + claim["id"] + "/transition", {
        "action": "approve", "expected_revision": claim["revision"], "request_id": str(uuid4()), "note": "已核对。",
    }, merchant)
    page = browser.new_page(viewport={"width": width, "height": 720}, reduced_motion="reduce")
    dialog = reopen(page, origin, order_id, login=True)
    dialog.get_by_role("tab", name="售后办理").click()
    record = dialog.locator("#demo-store-service-" + claim["id"])
    record.get_by_text("登记退件交接", exact=True).click()
    record.get_by_label("交接方式").select_option("courier")
    record.get_by_label("承运商").fill("顺丰速运")
    tracking = "SF-" + uuid4().hex[:12].upper()
    record.get_by_label("退件运单号").fill(tracking)
    writes, _ = interrupt(page, "**/demo-orders/return-handoff", commit=archived)
    record.get_by_role("button", name="保存交接登记").click()
    expect(record.locator(".exchange-handoff").get_by_role("status")).to_contain_text("暂时无法确认操作结果")
    reopen(page, origin, order_id)
    if baseline:
        dialog.get_by_role("tab", name="售后办理").click()
    else:
        expect(dialog.get_by_role("tab", name="售后办理")).to_have_attribute("aria-selected", "true")
    recovery = dialog.locator("#demo-service-recovery")
    if baseline:
        expect(recovery).to_be_hidden()
        expect(dialog.locator("#demo-detail-status")).not_to_contain_text("已找回上次")
    elif archived:
        expect(dialog.locator("#demo-detail-status")).to_contain_text("已找回上次提交的结果。退件交接已登记")
        expect(recovery).to_be_hidden()
        assert len(writes) == 1
    else:
        expect(recovery).to_contain_text(tracking)
        recovery.get_by_role("button", name="按原内容重试退货交接登记").click()
        expect(dialog.locator("#demo-detail-status")).to_contain_text("退件交接已登记")
        assert len(writes) == 2 and writes[0] == writes[1]
    order = store.call(origin, f"/api/store/orders/detail?id={order_id}", headers=customer)["order"]
    saved = next(row for row in order["returns"] if row["id"] == claim["id"])
    if archived or not baseline:
        assert saved["return_handoff"]["tracking"] == tracking
        assert len([event for event in saved["timeline"] if event.get("request_id") == writes[0]["request"]]) == 1 or baseline
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    target = urlsplit(origin)
    if target.scheme != "http" or target.hostname != "127.0.0.1" or target.port in (None, 8761, 8768) or target.path or target.query or target.fragment:
        parser.error("Use a disposable loopback store.")
    with sync_playwright() as pw:
        for engine, width, archived in ((pw.webkit, 320, True), (pw.firefox, 1440, False)):
            with engine.launch() as browser:
                cancel_line(browser, origin, width, args.baseline)
                handoff(browser, origin, width, args.key_file.read_text("ascii").strip(), args.baseline, archived)
            print(f"{engine.name} {width}: cancellation and handoff {'baseline reproduced' if args.baseline else 'recovered'}", flush=True)
