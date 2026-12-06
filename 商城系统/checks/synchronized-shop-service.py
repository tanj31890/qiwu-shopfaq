"""Verify the shared shipping, notices and after-sales workflow on a disposable store."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
LOGISTICS = "/api/operator/store-logistics"
NOTIFICATIONS = "/api/store/orders/notifications"
SKU = "RETAIL-pablo-52169678946584"


def order_detail(origin, auth, order_id):
    return store.call(origin, f"/api/store/orders/detail?id={order_id}", headers=auth)["order"]


def notice_list(origin, auth, order_id):
    return [item for item in store.call(origin, NOTIFICATIONS, headers=auth)["notifications"]
            if item["order_id"] == order_id]


def archived_handoff(origin, buyer, admin, customer, other, operator):
    order_id = "CO-1105"
    claim = store.call(origin, store.ORDERS + "/return", {
        "order_id": order_id, "sku": "L1", "quantity": 1, "opened": False,
        "reason": "预置已购订单退件待办验收", "request": str(uuid4()),
    }, customer)["order"]["returns"][0]
    path = "/api/commerce/operator/claims/" + claim["id"]
    store.call(origin, path + "/transition", {
        "action": "approve", "note": "已审核，可以登记退件交接。",
        "expected_revision": claim["revision"], "request_id": str(uuid4()),
    }, operator)
    owners = store.call(origin, "/api/store/orders", headers=customer)["orders"]
    order = next(row for row in owners if row["id"] == order_id)
    assert {"id": claim["id"], "sku": "L1"} in order["pending_handoffs"]
    assert order_id not in {row["id"] for row in store.call(origin, "/api/store/orders", headers=other)["orders"]}

    buyer.locator("#refresh-demo-orders").click()
    buyer.locator("#order-actions summary").click()
    task = buyer.locator("#order-actions-list li").filter(has_text=order_id).filter(has_text="登记退件交接")
    expect(task).to_contain_text(next(line["name"] for line in order["lines"] if line["sku"] == "L1"))
    task.get_by_role("button", name="查看订单", exact=True).click()
    dialog = buyer.get_by_role("dialog", name="订单详情")
    record = dialog.locator("#demo-store-service-" + claim["id"])
    expect(record).to_be_focused()
    record.get_by_text("登记退件交接", exact=True).click()
    record.get_by_label("交接方式").select_option("counter")
    record.get_by_role("button", name="保存交接登记", exact=True).click()
    expect(record.locator(".exchange-handoff-record")).to_contain_text("当面交回")
    dialog.get_by_role("button", name="关闭", exact=True).click()
    expect(task).to_have_count(0)

    admin.locator("#workbench-refresh").click()
    manager = admin.locator("#workbench-todos li").filter(has_text=order_id).filter(has_text="核对退回商品的交接")
    manager.get_by_role("button").click()
    expect(admin.locator("#claim-editor")).to_contain_text(order_id)
    assert store.call(origin, path, headers=operator)["claim"]["return_handoff"]["mode"] == "dropoff"
    expect(admin.locator("#claim-detail")).to_contain_text("线下交回")
    assert any("等待商家核实" in event["title"] for event in notice_list(origin, customer, order_id))


def exercise(origin, key):
    customer = store.customer(origin, 1)
    other = store.customer(origin, 2)
    operator = {"X-ShopFAQ-Operator": key}
    order_id = store.order(origin, customer, [(SKU, 1)])["id"]
    track = "QW-" + uuid4().hex[:13].upper()
    carrier = "中通快递"
    store.call(origin, LOGISTICS + "?id=" + order_id, expected=403)
    store.call(origin, "/api/store/orders/detail?id=" + order_id, headers=other, expected=404)
    for action in ("ship", "out_for_delivery", "receive"):
        store.call(origin, store.ORDERS + "/advance",
                   {"order_id": order_id, "action": action}, customer, 409)
    assert order_detail(origin, customer, order_id)["stage"] == "pending"

    with sync_playwright() as pw, pw.firefox.launch() as desktop, pw.webkit.launch() as phone:
        admin = desktop.new_page(viewport={"width":1440, "height":920}, reduced_motion="reduce")
        buyer = phone.new_page(viewport={"width":390, "height":820}, reduced_motion="reduce")
        errors = []
        for page in (admin, buyer):
            page.on("pageerror",lambda error: errors.append(str(error)))
            page.set_default_timeout(18000)
        admin.goto(origin + "/operator",wait_until="networkidle")
        admin.locator("#operator-key").fill(key)
        admin.locator("#operator-unlock").click()
        admin.get_by_role("tab",name="待办与通知",exact=True).click()
        pending = admin.locator("#workbench-todos li").filter(has_text=order_id).filter(has_text="登记发货")
        pending.get_by_role("button").click()
        expect(admin.locator("#logistics-editor")).to_contain_text(order_id)
        admin.locator("#logistics-action").select_option("ship")
        admin.locator("#logistics-carrier").fill(carrier)
        admin.locator("#logistics-tracking").fill(track)

        buyer.goto(origin + "/after-sales",wait_until="networkidle")
        buyer.get_by_role("button",name="登录顾客一",exact=True).click()
        card = buyer.locator(f'[data-order-id="{order_id}"]')
        card.get_by_role("button",name="查看详情",exact=True).click()
        dialog = buyer.get_by_role("dialog",name="订单详情")
        expect(dialog.get_by_role("heading",name="配送进度")).to_be_visible()
        expect(dialog.get_by_role("button",name="发货",exact=True)).to_have_count(0)
        expect(buyer.locator("#order-news-list")).to_contain_text(order_id)
        failed = False

        def fail_order_list_once(route):
            nonlocal failed
            if not failed:
                failed = True
                route.fulfill(status=503,json={"error":"暂时无法读取订单。"})
            else:
                route.continue_()

        buyer.route(origin+"/api/store/orders",fail_order_list_once)
        admin.locator("#logistics-save").click()
        expect(admin.locator("#logistics-editor")).to_contain_text(track)
        admin.locator("#logistics-close").click()
        expect(buyer.locator("#demo-detail-update")).to_be_visible(timeout=26000)
        old_shipping = dialog.locator(".order-shipping-status").inner_text()
        first_detail_failure = False

        def fail_detail_once(route):
            nonlocal first_detail_failure
            if not first_detail_failure:
                first_detail_failure = True
                route.fulfill(status=503,json={"error":"临时无法读取详情。"})
            else:
                route.continue_()

        buyer.route("**/api/store/demo-orders/detail?*",fail_detail_once)
        buyer.locator("#demo-detail-update").click()
        expect(dialog.locator("#demo-detail-status")).to_contain_text("显示上次")
        expect(dialog.locator(".order-shipping-status")).to_have_text(old_shipping)
        expect(dialog.get_by_role("tab",name="订单与物流",exact=True)).to_be_visible()
        expect(buyer.locator("#demo-detail-update")).to_be_enabled()
        assert first_detail_failure
        buyer.locator("#demo-detail-update").click()
        expect(dialog.locator(".order-shipping-status")).to_contain_text(carrier)
        expect(dialog.locator(".order-shipping-status")).to_contain_text(track)
        expect(dialog.get_by_role("button",name="派送",exact=True)).to_have_count(0)
        expect(card.locator(".order-state")).to_have_text("已发货",timeout=26000)
        assert failed, "The first notification-driven order refresh must have failed"
        dispatched = order_detail(origin,customer,order_id)
        assert dispatched["stage"] == "shipped" and dispatched["shipment"]["managed"]
        store.call(origin,store.ORDERS+"/advance",
                   {"order_id":order_id,"action":"out_for_delivery"},customer,409)

        stage = {"order_id":order_id,"action":"out_for_delivery","expected_stage":"shipped",
                 "expected_revision":dispatched["shipment"]["revision"],"request_id":str(uuid4())}
        store.call(origin,LOGISTICS,stage,operator)
        store.call(origin,LOGISTICS,stage,operator)
        assert not notice_list(origin,other,order_id)
        events = notice_list(origin,customer,order_id)
        assert sum(item["target"]=="logistics" for item in events) >= 2
        assert len({item["id"] for item in events}) == len(events)
        expect(buyer.locator("#demo-detail-update")).to_be_visible(timeout=26000)
        consultation_tab = dialog.get_by_role("tab",name="商品咨询",exact=True)
        consultation_tab.click()
        draft = "我还想查这件商品的运单和使用说明。"
        field = dialog.get_by_label("咨询这件商品")
        delayed = []
        detail_route = "**/api/store/demo-orders/detail?*"

        def hold_detail(route):
            delayed.append(route)

        buyer.route(detail_route,hold_detail)
        with buyer.expect_request(detail_route):
            buyer.locator("#demo-detail-update").click()
        field.fill(draft)
        held = delayed.pop()
        held.fulfill(response=held.fetch())
        buyer.unroute(detail_route,hold_detail)
        expect(dialog.locator("#demo-detail-status")).to_contain_text("当前操作已保留")
        expect(field).to_have_value(draft)
        expect(field).to_be_focused()
        expect(buyer.locator("#demo-detail-update")).to_be_enabled()
        buyer.locator("#demo-detail-update").click()
        expect(buyer.locator("#demo-detail-update")).to_be_hidden()
        expect(consultation_tab).to_have_attribute("aria-selected","true")
        expect(field).to_have_value(draft)
        dialog.get_by_role("button",name="关闭",exact=True).click()
        buyer.locator("#order-actions summary").click()
        buyer.locator("#order-actions-list li").filter(has_text=order_id).get_by_role(
            "button",name="查看订单",exact=True).click()
        dialog.get_by_role("button",name="确认收货",exact=True).click()
        expect(dialog.get_by_role("region",name="售后与咨询")).to_be_visible()
        assert order_detail(origin,customer,order_id)["stage"] == "received"
        operator_orders = store.call(origin,LOGISTICS+"?id="+order_id,headers=operator)
        assert order_id in str(operator_orders) and "received" in str(operator_orders)

        consult = dialog.get_by_role("region",name="售后与咨询")
        consult.get_by_label("咨询这件商品").fill("核对运单号，顺便归纳这盏台灯怎么充电")
        consult.get_by_role("button",name="咨询客服",exact=True).click()
        expect(consult.locator(".demo-consult-reply")).to_contain_text(track,timeout=15000)
        expect(consult.locator(".demo-consult-reply")).to_contain_text("USB-C")

        claim = store.call(origin,store.ORDERS+"/return",
                           {"order_id":order_id,"sku":SKU,"quantity":1,
                            "reason":"双端售后验收","request":str(uuid4())},customer)["order"]["returns"][0]
        store.call(origin,f"/api/operator/store-returns/{claim['id']}/transition",{
            "action":"approve","expected_revision":claim["revision"],
            "request_id":str(uuid4()),"note":"已核对，可以寄回。"
        },operator)
        updated = notice_list(origin,customer,order_id)
        assert any(item["record_id"]==claim["id"] and item["target"]=="return"
                   for item in updated if "record_id" in item)
        dialog.get_by_role("button",name="关闭",exact=True).click()
        buyer.locator("#order-news summary").click()
        buyer.locator("#refresh-order-news").click()
        expect(buyer.locator("#order-news-list")).to_contain_text(order_id)
        approval = buyer.locator("#order-news-list li").filter(has_text=order_id).filter(has_text="审核通过")
        approval.get_by_role("button",name="查看详情",exact=True).click()
        expect(dialog.locator("#demo-store-service-"+claim["id"])).to_be_focused()
        dialog.get_by_role("button",name="关闭",exact=True).click()
        buyer.locator("#read-all-order-news").click()
        expect(buyer.locator("#order-news-count")).to_be_hidden()
        admin.get_by_role("tab",name="待办与通知",exact=True).click()
        expect(admin.locator("#workbench-notifications")).to_contain_text(order_id)
        archived_handoff(origin,buyer,admin,customer,other,operator)
        for page in (admin,buyer):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors,errors
    print("Merchant and buyer task links, shipment, receipt, notices, scoped replies and prepaid handoff passed.",flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file",type=Path,required=True)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    parts = urlsplit(origin)
    if parts.scheme != "http" or parts.hostname != "127.0.0.1" or not parts.port or parts.port in (8761,8768):
        parser.error("This test writes orders. Use a disposable loopback store.")
    exercise(origin,args.key_file.read_text("ascii").strip())
