"""Exercise the two original in-transit catalogue orders in a fresh demo shop."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import quote, urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
MANAGER = "/api/operator/store-logistics"
ORDERS = "/api/store/orders"
ADVANCE = store.ORDERS + "/advance"
BUSINESS_DAY = "2026-11-21"
CARRIER = "中通快递"


def order(origin, account, order_id):
    return store.call(origin, ORDERS + "/detail?id=" + order_id, headers=account)["order"]


def unit(order, parcel_id):
    return next(row for row in order["shipment_units"] if row["id"] == parcel_id)


def notices(origin, account, order_id):
    return [row for row in store.call(origin, ORDERS + "/notifications", headers=account)["notifications"]
            if row["order_id"] == order_id]


def step(order_id, package, action, **extra):
    return dict(order_id=order_id, parcel_id=package["id"], action=action,
                expected_revision=package["revision"], request_id=str(uuid4()), **extra)


def buyer_login(page, origin, account):
    page.goto(origin + "/after-sales", wait_until="networkidle")
    page.get_by_role("button", name="登录顾客" + ("一" if account == 1 else "二"), exact=True).click()


def flow(origin, merchant, buyer, operator, owner, other, order_id, parcel_id):
    before = order(origin, owner, order_id)
    package = unit(before, parcel_id)
    assert package["revision"] == 0 and package["stage"] == "shipped", "Use a fresh isolated store"
    assert not package["can_confirm"] and not notices(origin, owner, order_id)
    store.call(origin, ORDERS + "/detail?id=" + order_id, headers=other, expected=404)
    store.call(origin, ADVANCE, step(order_id, package, "receive"), other, 404)
    store.call(origin, ADVANCE, step(order_id, package, "receive"), owner, 409)
    store.call(origin, ADVANCE, step(order_id, package, "out_for_delivery"), owner, 400)
    store.call(origin, MANAGER, step(order_id, package, "out_for_delivery", expected_stage="shipped"), owner, 403)

    found = store.call(origin, MANAGER + "?q=" + quote(package["tracking"]), headers=operator)["orders"]
    assert [row["id"] for row in found] == [order_id]
    delivered = next((row for row in before["parcels"] if row["id"] != parcel_id), None)
    if delivered:
        tracked = unit(before, delivered["id"])
        assert tracked["stage"] == "received" and not tracked["logistics_actions"]
        store.call(origin, MANAGER, step(order_id, tracked, "tracking", expected_stage="received",
                                       carrier=CARRIER, tracking="IL-NOCHANGE"), operator, 409)
        store.call(origin, MANAGER, step(order_id, package, "tracking", expected_stage="shipped",
                                       carrier=CARRIER, tracking=tracked["tracking"]), operator, 409)

    buyer.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name="查看详情", exact=True).click()
    dialog = buyer.get_by_role("dialog", name="订单详情")
    buyer_package = dialog.locator("#demo-shipment-" + parcel_id)
    expect(buyer_package).to_contain_text("运输中")
    expect(buyer_package.get_by_role("button", name="确认收货" if not delivered else "确认收到此包裹")).to_have_count(0)

    merchant.get_by_role("tab", name="待办与通知", exact=True).click()
    merchant.locator("#workbench-refresh").click()
    task = merchant.locator("#workbench-todos li").filter(has_text=order_id).filter(has_text=package["tracking"])
    task.get_by_role("button", name="查看物流", exact=True).click()
    editor = merchant.locator("#logistics-editor")
    expect(editor).to_contain_text(package["tracking"])
    if delivered:
        switch = editor.get_by_label("配送包裹")
        expect(switch).to_have_value(parcel_id)
        switch.select_option(delivered["id"])
        expect(editor.locator("#logistics-form")).to_be_hidden()
        expect(editor).to_contain_text("承运商记录妥投")
        switch.select_option(parcel_id)
        expect(editor.locator(".shipment-products")).to_contain_text(before["lines"][0]["name"] + " × 1")
    else:
        expect(editor).to_contain_text("整单配送")
        expect(editor.locator("#logistics-unit")).to_have_count(0)
        assert not before["parcels"] and "unsigned" in before["lines"][0]["service"]["return"]["reason_codes"]

    tracking = "IL-" + uuid4().hex[:12].upper()
    editor.locator("#logistics-action").select_option("tracking")
    editor.locator("#logistics-carrier").fill(CARRIER)
    editor.locator("#logistics-tracking").fill(tracking)
    editor.get_by_role("button", name="保存物流", exact=True).click()
    expect(editor.locator("#logistics-editor-status")).to_contain_text("已保存")
    expect(editor.locator(".shipment-summary")).to_contain_text(tracking)
    corrected = unit(order(origin, owner, order_id), parcel_id)
    assert corrected["tracking"] == tracking and corrected["revision"] == 1
    store.call(origin, MANAGER, step(order_id, package, "out_for_delivery", expected_stage="shipped"), operator, 409)
    editor.locator("#logistics-action").select_option("out_for_delivery")
    editor.get_by_role("button", name="保存物流", exact=True).click()
    expect(editor.locator(".shipment-summary")).to_contain_text("派送中")
    expect(editor.locator("#logistics-editor-status")).to_contain_text("已保存")
    editor.locator("#logistics-close").click()

    ready = order(origin, owner, order_id)
    assert ready["stage"] == "out_for_delivery" and unit(ready, parcel_id)["revision"] == 2
    assert [(line["sku"], line["received_quantity"]) for line in ready["lines"]] == [
        (line["sku"], line["received_quantity"]) for line in before["lines"]]
    dispatch_notice = next(row for row in notices(origin, owner, order_id) if row["title"] == "包裹开始派送")
    assert dispatch_notice["parcel_id"] == parcel_id and dispatch_notice["target"] == "logistics"
    assert dispatch_notice["shipment_revision"] == 2
    assert not notices(origin, other, order_id)
    assert tracking in store.consult(origin, owner, ready, "L1", "这件商品的原发运单号是什么？")["text"]
    assert CARRIER in store.consult(origin, owner, ready, "L1", f"{tracking} 这票原发包裹是哪家承运商？")["text"]
    assert "派送时间为" in store.consult(origin, owner, ready, "L1", f"{tracking} 何时开始派送？")["text"]

    expect(dialog.locator("#demo-detail-update")).to_be_visible(timeout=30000)
    dialog.get_by_role("button", name="关闭", exact=True).click()
    buyer.locator("#order-news summary").click()
    notice = buyer.locator(f'[data-notification-id="{dispatch_notice["id"]}"]')
    expect(notice).to_be_visible()
    notice.get_by_role("button").click()
    expect(buyer_package).to_be_focused()
    expect(buyer_package).to_contain_text(tracking)
    expect(buyer_package).to_contain_text("派送中")
    button = buyer_package.get_by_role("button", name="确认收到此包裹" if delivered else "确认收货", exact=True)
    with buyer.expect_request("**" + ADVANCE) as posted:
        button.click()
    expect(buyer_package).to_contain_text("已收货")
    expect(buyer_package).to_be_focused()
    expect(button).to_have_count(0)
    body = posted.value.post_data_json
    assert body["parcel_id"] == parcel_id and body["expected_revision"] == 2
    receipt = store.call(origin, ADVANCE, body, owner)["order"]
    assert receipt == order(origin, owner, order_id)
    package = unit(receipt, parcel_id)
    assert package["revision"] == 3 and package["stage"] == "received"
    assert not package["can_confirm"] and not package["logistics_actions"]
    assert [event["actor"] for event in package["events"]] == ["operator", "operator", "customer"]
    assert [event["action"] for event in package["events"]] == ["tracking", "out_for_delivery", "receive"]
    assert package["events"][-1]["at"] == BUSINESS_DAY and "T" in package["events"][-1]["recorded_at"]
    assert all(line["received_quantity"] == line["quantity"] for line in receipt["lines"])
    quote_after = receipt["lines"][0]["service"]["return"]
    assert quote_after["as_of"] == BUSINESS_DAY and quote_after["eligible"]
    assert quote_after["signed_on"] == BUSINESS_DAY
    assert quote_after["available_quantity"] == receipt["lines"][0]["quantity"]
    if delivered:
        assert before["lines"][0]["service"]["return"]["available_quantity"] == 1
        assert receipt["parcels"][0] == delivered
        assert receipt["parcels"][1]["events"][-1]["status"] == "顾客确认收货"
        assert not any(event["status"] == "承运商记录妥投" for event in receipt["parcels"][1]["events"])
        for topic, actor in (("何时派送", "operator"), ("买家何时确认收货", "customer"), ("承运商何时妥投", "carrier")):
            question = f"{order_id} 原发包裹 {tracking} {topic}？"
            answer = store.call(origin, "/api/commerce/chat", {"question": question}, owner)
            assert tracking in answer["text"] and delivered["tracking"] not in answer["text"], answer
            evidence = answer["facts"]["requested_event"]
            assert evidence["actor"] == actor and evidence["recorded"] == (actor != "carrier"), answer
            if evidence["recorded"]:
                event, = evidence["records"]
                assert event["parcel_id"] == parcel_id and event["recorded_at"][:10] in answer["text"], answer
    else:
        assert not receipt["parcels"] and receipt["shipment"]["tracking"] == tracking
    summaries = store.call(origin, "/api/commerce/orders", headers=owner)["orders"]
    summary = next(row for row in summaries if row["id"] == order_id)
    archived = store.call(origin, "/api/commerce/orders/" + order_id, headers=owner)["order"]
    assert summary["signed_on"] == archived["signed_on"] == BUSINESS_DAY
    assert summary["status"] == archived["status"] == "已签收"
    assert len(notices(origin, owner, order_id)) == 3 and not notices(origin, other, order_id)
    result = store.consult(origin, owner, receipt, "L1", f"{tracking} 这一票原发包裹何时签收？")["text"]
    assert "收货时间为" in result and "尚无" not in result, result
    print(f"{order_id} {parcel_id}: merchant updates, owner notice, owner receipt, eligibility and consultation verified")


def exercise(origin, key):
    operator = {"X-ShopFAQ-Operator": key}
    accounts = [store.customer(origin, number) for number in (1, 2)]
    archived = store.call(origin, MANAGER + "?id=CO-1010", headers=operator)["order"]
    assert not archived["logistics_actions"] and not archived.get("shipment_units")
    assert any(parcel["direction"] == "replacement" and parcel["status"] == "运输中" for parcel in archived["parcels"])
    with sync_playwright() as pw, pw.firefox.launch() as desktop, pw.webkit.launch() as phone:
        merchant = desktop.new_page(viewport={"width": 1440, "height": 920})
        errors = []
        merchant.on("pageerror", lambda error: errors.append(str(error)))
        merchant.goto(origin + "/operator", wait_until="networkidle")
        merchant.locator("#operator-key").fill(key)
        merchant.locator("#operator-unlock").click()
        for account, order_id, parcel_id in ((1, "CO-1103", "PK-1103O2"), (2, "CO-1004", "order")):
            buyer = phone.new_page(viewport={"width": 320, "height": 820}, reduced_motion="reduce")
            buyer.on("pageerror", lambda error: errors.append(str(error)))
            buyer_login(buyer, origin, account)
            flow(origin, merchant, buyer, operator, accounts[account-1], accounts[2-account], order_id, parcel_id)
            buyer.close()
        assert not errors, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--operator-key-path", required=True, type=Path)
    args = parser.parse_args()
    endpoint = urlsplit(args.origin)
    if endpoint.hostname != "127.0.0.1" or endpoint.scheme != "http" or not endpoint.port or endpoint.port in (8761, 8768):
        parser.error("Use a new isolated demo store.")
    exercise(args.origin, args.operator_key_path.read_text(encoding="utf-8").strip())
