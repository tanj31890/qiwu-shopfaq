"""Exercise operator retries after the server commits but the browser loses the reply."""

import argparse
from importlib import import_module
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
ORIGIN = "http://127.0.0.1:9844"


def order_detail(buyer, order_id):
    return store.call(ORIGIN, f"/api/store/orders/detail?id={order_id}", headers=buyer)["order"]


def action(name, revision, note, **fields):
    return dict(action=name, expected_revision=revision, request_id=str(uuid4()), note=note, **fields)


def report(buyer, order_id, summary):
    order = store.call(ORIGIN, store.ORDERS + "/issue", dict(
        order_id=order_id, request=str(uuid4()), sku=store.KIT, issue="shortage", summary=summary,
    ), buyer)["order"]
    return next(row for row in order["issues"] if row["summary"] == summary)


def open_issue(page, issue_id):
    page.locator("#tab-issues").click()
    page.locator(f'[data-issue-id="{issue_id}"]').get_by_role("button").click()
    expect(page.locator("#issue-action")).to_have_text("开始核实")


def issue_retry(page, buyer, staff, order_id):
    record = report(buyer, order_id, "核对收货问题重试的原始处理记录")
    issue_id = record["id"]
    path = f"/api/operator/store-issues/{issue_id}/transition"
    open_issue(page, issue_id)
    sent = []

    def lost_reply(route):
        sent.append(route.request.post_data_json)
        if len(sent) == 1:
            assert route.fetch().status == 200
            route.abort()
        else:
            route.continue_()

    page.route(ORIGIN + path, lost_reply)
    page.locator("#issue-action").click()
    expect(page.locator("#issue-action")).to_have_text("重试原操作")
    reviewed = order_detail(buyer, order_id)["issues"][0]
    assert reviewed["id"] == issue_id and reviewed["status"] == "reviewing"
    note = "另一值班窗口核对并完成了处理。"
    store.call(ORIGIN, path, action("resolve", 1, note), staff)
    page.locator("#issue-action").click()
    expect(page.locator("#issue-outcome")).to_have_text("原操作已确认，已显示工单最新进度。")
    expect(page.locator("#issue-detail")).to_contain_text(note)
    expect(page.locator("#issue-form")).to_be_hidden()
    assert len(sent) == 2 and sent[0] == sent[1]
    done = order_detail(buyer, order_id)["issues"][0]
    assert done["revision"] == 2 and done["status"] == "resolved"
    assert [event["status"] for event in done["events"]] == ["reviewing", "resolved"]
    page.locator("#issue-close").click()

    record = report(buyer, order_id, "核对竞争请求的冲突提示")
    issue_id = record["id"]
    path = f"/api/operator/store-issues/{issue_id}/transition"
    page.locator("#issues-refresh").click()
    open_issue(page, issue_id)
    store.call(ORIGIN, path, action("start_review", 0, "已由另一窗口接手。"), staff)
    page.locator("#issue-action").click()
    expect(page.locator("#issue-outcome")).to_contain_text("工单已变化")
    expect(page.locator("#issue-detail")).to_contain_text("已由另一窗口接手。")
    page.locator("#issue-close").click()


def refund_retry(page, buyer, staff, order_id):
    order = store.call(ORIGIN, store.ORDERS + "/return", dict(
        order_id=order_id, request=str(uuid4()), sku=store.SHIRT, quantity=1, reason="验收退款重试",
    ), buyer)["order"]
    claim = order["returns"][0]
    claim_id = claim["id"]
    path = f"/api/operator/store-returns/{claim_id}"
    approved = store.call(ORIGIN, path + "/transition", action(
        "approve", claim["revision"], "申请已核对。",
    ), staff)["claim"]
    received = store.call(ORIGIN, path + "/transition", action(
        "receive", approved["revision"], "仓库已实收。", quantity_received=1,
    ), staff)["claim"]
    page.locator("#tab-claims").click()
    page.get_by_role("group", name="订单来源").get_by_role("button", name="新下订单").click()
    page.get_by_role("group", name="退换申请状态").get_by_role("button", name="仓库已收货").click()
    page.locator(f'[data-claim-id="{claim_id}"]').get_by_role("button").click()
    page.locator("#claim-action").select_option("complete")
    page.locator("#claim-note").fill("已核对实收商品，完成退款。")
    sent = []

    def lost_reply(route):
        sent.append(route.request.post_data_json)
        if len(sent) == 1:
            assert route.fetch().status == 200
            route.abort()
        else:
            route.continue_()

    page.route(ORIGIN + path + "/transition", lost_reply)
    page.locator("#claim-submit").click()
    expect(page.locator("#claim-submit")).to_have_text("按原操作重试")
    expect(page.locator("#claim-note")).to_be_disabled()
    before = order_detail(buyer, order_id)["returns"][0]
    assert before["revision"] == received["revision"] + 1 and before["status"] == "completed"
    assert len(before["ledger"]) == 1
    price = next(line["unit_price_cents"] for line in order["lines"] if line["sku"] == store.SHIRT)
    assert before["ledger"][0]["amount_cents"] == price
    page.route(ORIGIN + path, lambda route: route.fulfill(status=503, json={"error": "暂时无法读取申请。"}))
    page.locator("#claim-submit").click()
    expect(page.locator("#claim-outcome")).to_contain_text("已更新申请")
    expect(page.locator("#claim-detail")).to_contain_text("已记录模拟退款")
    expect(page.locator("#claim-detail .operator-product-detail")).to_contain_text(store.SHIRT)
    assert len(sent) == 2 and sent[0] == sent[1]
    assert order_detail(buyer, order_id)["returns"][0] == before


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key_file", type=Path)
    parser.add_argument("--case", choices=("issue", "refund"))
    args = parser.parse_args()
    key = args.key_file.read_text(encoding="ascii").strip()
    staff = {"X-ShopFAQ-Operator": key}
    buyer = store.customer(ORIGIN, 1)
    with sync_playwright() as pw:
        for engine, width in ((pw.webkit, 320), (pw.firefox, 1440)):
            case_functions = {"issue": issue_retry, "refund": refund_retry}
            for name in ([args.case] if args.case else case_functions):
                order = store.order(ORIGIN, buyer, [(store.KIT, 1), (store.SHIRT, 1)], received=True, key=key)
                with engine.launch() as browser:
                    page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
                    page.goto(ORIGIN + "/operator", wait_until="networkidle")
                    page.locator("#operator-key").fill(key)
                    page.locator("#operator-unlock").click()
                    case_functions[name](page, buyer, staff, order["id"])
                print(f"{engine.name} {width}: {name} passed", flush=True)
