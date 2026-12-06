"""Verify that older open work remains actionable beyond the former queue caps."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from order_fixtures import operator_shipment


store = import_module("store-order-service")
ORDERS = store.ORDERS
SHIPMENTS = "/api/operator/store-logistics"
WORKBENCH = "/api/operator/store-workbench"
NOTICES = "/api/store/orders/notifications"


def submit(origin, buyer, order, kind, sku, **fields):
    key = {"return": "returns", "exchange": "exchanges", "issue": "issues"}[kind]
    body = dict(order_id=order["id"], sku=sku, request=str(uuid4()), **fields)
    row = store.call(origin, f"{ORDERS}/{kind}", body, buyer)["order"]
    return row[key][0]


def setup(origin, key, buyer):
    older = store.order(origin, buyer, [(store.KIT, 1)])
    bought = store.order(origin, buyer, [(store.SHIRT, 1), ("SIM-BAG-1", 1), (store.KIT, 1)],
                         received=True, key=key)
    returns = submit(origin, buyer, bought, "return", store.SHIRT, quantity=1, reason="申请退回上衣")
    exchange = submit(origin, buyer, bought, "exchange", "SIM-BAG-1", quantity=1, reason="背包拉链损坏")
    issue = submit(origin, buyer, bought, "issue", store.KIT, issue="shortage", summary="少了一枚齿轮")
    products = store.call(origin, "/api/store/catalogue")["products"]
    skus = [variant["id"] for product in products for variant in product["variants"]
            if variant["stock"] > 0 and variant["id"] not in (store.KIT, store.SHIRT, "SIM-BAG-1")][:124]
    assert len(skus) == 124
    recent = [store.order(origin, buyer, [(sku, 1)])["id"] for sku in skus]
    return older, bought, (returns, exchange, issue), recent


def exercise_browser(origin, key, staff, engine, width, older, bought, issue, recent):
    old_id = older["id"]
    pending = store.call(origin, SHIPMENTS + "?stage=pending", headers=staff)
    assert pending["paging"]["total"] >= 125 and len(pending["orders"]) == 24
    assert pending["orders"][0]["id"] == recent[-1]
    assert old_id not in {item["id"] for item in pending["orders"]}
    total = store.call(origin, WORKBENCH, headers=staff)["paging"]["total"]
    assert total >= 128
    for match in (old_id.lower(), older["lines"][0]["name"]):
        hits = store.call(origin, SHIPMENTS + "?" + urlencode({"q": match, "stage": "pending"}), headers=staff)
        assert old_id in {item["id"] for item in hits["orders"]}
    tracking = "TEST-" + bought["id"]
    hits = store.call(origin, SHIPMENTS + "?" + urlencode({"q": tracking, "stage": "received"}), headers=staff)
    assert [item["id"] for item in hits["orders"]] == [bought["id"]]

    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.goto(origin + "/operator", wait_until="networkidle")
        page.locator("#operator-key").fill(key)
        page.locator("#operator-unlock").click()
        page.get_by_role("tab", name="物流管理", exact=True).click()
        logistics = page.get_by_role("navigation", name="物流订单分页")
        expect(logistics.get_by_role("status")).to_contain_text("第 1 /")
        logistics.get_by_role("button", name="下一页").click()
        expect(logistics.get_by_role("status")).to_contain_text("第 2 /")
        page.get_by_label("物流状态").select_option("pending")
        query = page.get_by_label("搜索订单")
        query.fill(old_id.lower())
        expect(page.locator("#logistics-status")).to_have_text("共 1 笔订单")
        expect(logistics).to_be_hidden()
        page.locator(f'#logistics-list [data-order-id="{old_id}"]').get_by_role("button").click()
        expect(page.locator("#logistics-order-heading")).to_contain_text(old_id)
        expect(page.locator("#logistics-action")).to_have_value("ship")
        page.get_by_role("button", name="关闭物流详情").click()
        page.get_by_label("物流状态").select_option("received")
        query.fill(tracking)
        expect(page.locator(f'#logistics-list [data-order-id="{bought["id"]}"]')).to_be_visible()

        page.get_by_role("tab", name="待办与通知", exact=True).click()
        pager = page.get_by_role("navigation", name="待办事项分页")
        expect(page.locator("#workbench-todo-count")).to_have_text(str(total))
        tasks = store.call(origin, WORKBENCH, headers=staff)
        for number in range(2, tasks["paging"]["pages"] + 1):
            pager.get_by_role("button", name="下一页").click()
            expect(pager.get_by_role("status")).to_contain_text(f"第 {number} /")
            issue_link = page.locator(f'#workbench-todos [data-feed-id^="issue:{issue["id"]}:"]')
            if issue_link.count():
                issue_link.click()
                expect(page.locator("#issue-editor")).to_contain_text(issue["summary"])
                break
        else:
            raise AssertionError("Old issue not reachable in the operator queue")
        assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
    print(f"{engine.name} {width}: paged logistics, old pending ID, received tracking, old issue action", flush=True)


def transition(origin, path, staff, buyer, action, revision, **fields):
    update = dict(action=action, note="已核对相关记录。", expected_revision=revision, request_id=str(uuid4()), **fields)
    store.call(origin, path, update, buyer, 403)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: store.call(origin, path, update, staff), range(2)))
    assert results[0] == results[1]
    store.call(origin, path, {**update, "note": "尝试变更既有请求"}, staff, 409)
    store.call(origin, path, {**update, "request_id": str(uuid4())}, staff, 409)
    return results[0]


def exercise_records(origin, key, staff, buyer, bought, records):
    foreign = store.customer(origin, 2)
    order_path = f"/api/store/orders/detail?id={bought['id']}"
    store.call(origin, order_path, headers=foreign, expected=404)
    returns, exchange, issue = records
    start_total = store.call(origin, WORKBENCH, headers=staff)["paging"]["total"]
    state = {"return": returns, "exchange": exchange, "issue": issue}
    for kind, sequence in (
        ("return", [("approve", {}), ("receive", {"quantity_received": 1}), ("complete", {})]),
        ("exchange", [("approve", {"quality_verified": True}), ("receive", {"quantity_received": 1}),
                      ("dispatch_replacement", {"tracking": "RP-" + uuid4().hex[:10], "carrier": "测试快递"}),
                      ("confirm_replacement_delivery", {"delivery_confirmed": True})]),
        ("issue", [("start_review", {}), ("resolve", {})]),
    ):
        current = state[kind]
        path = f"/api/operator/store-{kind}s/{current['id']}/transition"
        for action, fields in sequence:
            updated = transition(origin, path, staff, buyer, action, current["revision"], **fields)
            current = updated["issue" if kind == "issue" else "claim"]
            buyer_view = store.call(origin, order_path, headers=buyer)["order"][kind + "s"][0]
            assert buyer_view["revision"] == current["revision"]
            assert buyer_view["status"] == current["status"]
        state[kind] = current
    assert len(state["return"]["ledger"]) == 1
    assert state["return"]["ledger"][0]["amount_cents"] == bought["lines"][0]["unit_price_cents"]
    assert state["exchange"]["replacement_shipment"]["delivered_at"]
    assert [event["status"] for event in state["issue"]["events"]] == ["reviewing", "resolved"]
    assert store.call(origin, WORKBENCH, headers=staff)["paging"]["total"] == start_total - 3
    notices = store.call(origin, NOTICES, headers=buyer)["notifications"]
    for record in records:
        matching = [item for item in notices if item.get("record_id") == record["id"]]
        assert len(matching) == 1 and matching[0]["order_id"] == bought["id"]
    print("Refund, exchange and issue each committed once across retries; stale/foreign actions rejected", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("key_file", type=Path)
    args = parser.parse_args()
    target = urlsplit(args.origin)
    if target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port or target.port in (8761, 8768):
        parser.error("Use a disposable local shop.")
    origin = args.origin
    key = args.key_file.read_text(encoding="ascii").strip()
    staff = {"X-ShopFAQ-Operator": key}
    buyer = store.customer(origin, 1)
    store.call(origin, SHIPMENTS, headers=buyer, expected=403)
    store.call(origin, WORKBENCH, headers=buyer, expected=403)
    older, bought, records, recent = setup(origin, key, buyer)
    with sync_playwright() as playwright:
        for engine, width in ((playwright.webkit, 320), (playwright.firefox, 1440)):
            exercise_browser(origin, key, staff, engine, width, older, bought, records[2], recent)
    exercise_records(origin, key, staff, buyer, bought, records)
    shipment = operator_shipment(origin, older["id"], "ship", key)
    assert shipment["stage"] == "shipped"
