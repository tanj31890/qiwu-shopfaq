"""Verify private customer sign-in and shopping return approval on a disposable local store."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


SKU = "RETAIL-kikkerland-44878903476281"
SESSIONS = "/api/commerce/operator/customers/CUST001"
REDEEM = "/api/commerce/session/redeem"
RETURNS = "/api/operator/store-returns"
ORDERS = "/api/store/demo-orders"
TICKETS = "/api/commerce/support/order-line-tickets"
TAB_NAMES = ["退换申请", "收货问题", "客服工单", "商品目录", "顾客账号", "物流管理", "待办与通知"]


def customer_auth(token):
    return {"Authorization": "Bearer " + token}


def api(origin, path, headers=None, body=None, expected=200):
    response = requests.request("GET" if body is None else "POST", origin + path,
                                headers=headers, json=body, timeout=20)
    assert response.status_code == expected, (path, response.status_code)
    return response


def check_credential_boundary(origin, operator):
    assert api(origin, "/api/store/demo-accounts").json()["operator_enabled"] is True
    api(origin, SESSIONS + "/invites", body={"ttl_minutes": 10}, expected=403)
    api(origin, RETURNS, expected=403)
    invitation = api(origin, SESSIONS + "/invites", operator, {"ttl_minutes": 10}, 201)
    assert "no-store" in invitation.headers["Cache-Control"]
    code = invitation.json()["invite"]["code"]
    api(origin, REDEEM, {"Origin": "https://unrelated.invalid"}, {"code": code}, 403)
    with ThreadPoolExecutor(max_workers=2) as work:
        requests_in_flight = [work.submit(requests.post, origin + REDEEM, json={"code": code}, timeout=20)
                              for _ in range(2)]
        responses = [request.result() for request in requests_in_flight]
    assert sorted(response.status_code for response in responses) == [200, 400]
    issued = next(response for response in responses if response.ok)
    assert "no-store" in issued.headers["Cache-Control"]
    token = issued.json()["token"]
    customer = customer_auth(token)
    assert api(origin, "/api/commerce/session", customer).json()["customer_id"] == "CUST001"
    api(origin, SESSIONS + "/invites", customer, {"ttl_minutes": 10}, 403)
    api(origin, RETURNS, customer, expected=403)
    sessions = api(origin, SESSIONS + "/sessions", operator).text
    assert code not in sessions and token not in sessions
    for page in ("/after-sales", "/operator", "/operator.js", "/api/store/demo-accounts"):
        public_response = api(origin, page).text
        assert code not in public_response and token not in public_response
        assert operator["X-ShopFAQ-Operator"] not in public_response
    return customer


def seed_return(origin, customer, operator):
    order = api(origin, ORDERS, customer, {"request": str(uuid4()), "lines": [
        {"sku": SKU, "quantity": 2}]}).json()["order"]
    order_id = order["id"]
    receive_order(origin, order_id, customer, operator['X-ShopFAQ-Operator'])
    result = api(origin, ORDERS + "/return", customer, {"order_id": order_id, "request": str(uuid4()),
                 "sku": SKU, "quantity": 2, "reason": "试用课程退货申请"}).json()["order"]
    return order, result["returns"][0]["id"]


def check_tabs(manager):
    tabs = manager.get_by_role("tablist").get_by_role("tab")
    expect(tabs).to_have_count(len(TAB_NAMES))
    for index, name in enumerate(TAB_NAMES):
        expect(tabs.nth(index)).to_have_accessible_name(name)
    labels = ["退换货", "收货", "工单", "商品库", "账号", "物流", "待办"] if manager.viewport_size["width"] <= 360 else TAB_NAMES
    expect(tabs).to_have_text(labels, use_inner_text=True)

    def check_selected(index):
        for i, tab in enumerate(tabs.all()):
            expect(tab).to_have_attribute("aria-selected", "true" if i == index else "false")
        expect(manager.get_by_role("tabpanel")).to_have_count(1)
        expect(manager.get_by_role("tabpanel", name=TAB_NAMES[index])).to_be_visible()
        assert manager.evaluate("document.documentElement.scrollWidth <= innerWidth")

    check_selected(0)
    tabs.first.focus()
    for key, index in (("ArrowRight", 1), ("ArrowRight", 2), ("ArrowRight", 3), ("End", 6),
                       ("ArrowLeft", 5), ("Home", 0), ("End", 6)):
        manager.keyboard.press(key)
        expect(tabs.nth(index)).to_be_focused()
        manager.keyboard.press("Enter")
        check_selected(index)


def check_catalogue(manager, screenshots, width):
    manager.get_by_role("tab", name="商品目录").click()
    panel = manager.get_by_role("tabpanel", name="商品目录")
    expect(panel.get_by_role("status")).to_contain_text("显示第 1–24 件")
    panel.get_by_role("button", name="下一页").click()
    expect(panel.get_by_role("status")).to_contain_text("显示第 25–48 件")
    search = panel.get_by_role("searchbox", name="按货号、商品名或品牌搜索")
    search.fill("zzz-no-matching-sku")
    expect(panel.get_by_role("status")).to_contain_text("没有匹配的商品")
    search.fill(SKU.lower())
    expect(panel.get_by_role("status")).to_contain_text("共 1 件商品")
    panel.locator("summary").press("Enter")
    link = panel.get_by_role("link", name=f"在商城查看 {SKU}（新标签页）")
    expect(link).to_be_visible()
    expect(link).to_have_attribute("href", f"/#product/{SKU}")
    expect(link).to_have_attribute("target", "_blank")
    expect(panel.get_by_text("可售库存", exact=False)).to_be_visible()
    if screenshots:
        manager.screenshot(path=screenshots / f"operator-catalogue-{width}.png")
    with manager.expect_popup() as popup:
        link.click()
    popup.value.wait_for_load_state("domcontentloaded")
    assert urlsplit(popup.value.url).fragment == "product/" + SKU
    popup.value.close()
    manager.get_by_role("tab", name="客服工单").click()
    manager.get_by_role("tab", name="商品目录").click()
    expect(search).to_have_value(SKU.lower())


def check_ticket(manager, origin, customer):
    summary = "确认这个订单商品的成交规格与付款金额。"
    ticket = api(origin, TICKETS, customer, {"order_id": "CO-1103", "line_id": "L1", "issue": "unsure",
                 "summary": summary, "confirmed": True, "request_id": str(uuid4())}, 201).json()["ticket"]
    manager.get_by_role("tab", name="客服工单").click()
    panel = manager.get_by_role("tabpanel", name="客服工单")
    panel.get_by_role("button", name="刷新队列").click()
    row = panel.locator(f'[data-ticket-id="{ticket["id"]}"]')
    expect(row).to_contain_text(summary)
    row.get_by_role("button", name="处理工单").click()
    editor = manager.locator("#operator-editor")
    product = editor.locator("#operator-product-detail")
    expect(product).to_contain_text("CO-1103 · 商品行 L1")
    expect(product).to_contain_text("成交规格")
    expect(product).to_contain_text("原实付")
    response = "已核对该商品行的成交规格和付款金额。"
    manager.locator("#operator-message").fill(response)
    manager.locator("#operator-resolve").click()
    expect(editor).to_be_hidden()
    panel.get_by_role("button", name="已处理", exact=True).click()
    expect(row).to_contain_text(response)
    row.get_by_role("button", name="查看关联商品").click()
    expect(product).to_contain_text("CO-1103 · 商品行 L1")
    expect(editor.locator("#operator-resolve")).to_be_hidden()
    manager.locator("#operator-close").click()


def check_workflow(origin, operator, customer, engine, width, screenshots):
    order, claim = seed_return(origin, customer, operator)
    order_id = order["id"]
    order_path, transition = ORDERS + "/detail?id=" + order_id, f"{RETURNS}/{claim}/transition"
    approve = {"action": "approve", "expected_revision": 1, "note": "同意退货，请按订单登记退件。",
               "request_id": str(uuid4())}
    api(origin, transition, customer, approve, 403)
    other = api(origin, "/api/store/demo-login", body={"account": "demo-02"}).json()["token"]
    api(origin, order_path, customer_auth(other), expected=404)
    with engine.launch() as browser:
        viewport = {"width": width, "height": 880}
        manager = browser.new_page(viewport=viewport)
        errors = []
        manager.on("pageerror", lambda error: errors.append(str(error)))
        manager.goto(origin + "/operator")
        expect(manager.get_by_role("heading", name="商城管理员")).to_be_visible()
        expect(manager.get_by_role("tablist")).to_be_hidden()
        manager.get_by_label("管理员密钥").fill(operator["X-ShopFAQ-Operator"])
        manager.get_by_role("button", name="登录管理员").click()
        expect(manager.get_by_text("当前身份 · 商城管理员")).to_be_visible()
        check_tabs(manager)
        manager.get_by_role("tab", name="顾客账号").click()
        expect(manager.locator("#session-customer")).to_be_visible()
        manager.locator("#session-customer").select_option("CUST001")
        manager.get_by_role("button", name="生成一次性领取码").click()
        invite = manager.get_by_label("一次性领取码")
        expect(invite).to_be_visible()
        code = invite.input_value()
        manager.get_by_role("button", name="清除显示").click()
        expect(invite).to_be_hidden()
        assert not invite.input_value()

        buyer = browser.new_page(viewport=viewport)
        buyer.goto(origin + "/after-sales")
        buyer.get_by_text("使用领取码或顾客令牌登录", exact=True).click()
        buyer.get_by_label("一次性领取码").fill(code)
        buyer.get_by_role("button", name="领取并登录").click()
        expect(buyer.locator("#order-query")).to_be_visible()
        assert not buyer.get_by_label("一次性领取码").input_value()
        assert code not in buyer.url and code not in buyer.content()
        api(origin, REDEEM, body={"code": code}, expected=400)
        buyer.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name="退货服务").click()
        flow = buyer.locator("#demo-order-detail .demo-returns")
        expect(flow).to_contain_text("已提交")

        manager.get_by_role("tab", name="退换申请").click()
        claims = manager.get_by_role("tabpanel", name="退换申请")
        claims.get_by_role("button", name="新下订单", exact=True).click()
        if screenshots:
            expect(claims.locator(f'[data-claim-id="{claim}"]')).to_be_visible()
            manager.screenshot(path=screenshots / f"operator-claims-{width}.png")
        claims.locator(f'[data-claim-id="{claim}"]').get_by_role("button", name="查看退换申请").click()
        product = manager.locator("#claim-detail .operator-product-detail")
        expect(product).to_contain_text(order_id)
        expect(product).to_contain_text(SKU)
        expect(product.get_by_role("link", name="打开对应商城详情（新标签页）")).to_have_attribute(
            "href", f"/shop#product/{SKU}")
        manager.locator("#claim-action").select_option("approve")
        manager.locator("#claim-note").fill(approve["note"])
        requests_seen = []

        def lose_confirmation(route):
            requests_seen.append(route.request.post_data_json)
            assert route.fetch().ok
            route.abort()

        manager.route(f"**/{claim}/transition", lose_confirmation, times=1)
        manager.locator("#claim-submit").click()
        expect(manager.locator("#claim-submit")).to_have_text("按原操作重试")
        manager.locator("#claim-submit").click()
        expect(manager.locator("#claim-outcome")).to_contain_text("已更新申请")
        api(origin, transition, operator, requests_seen[0])
        api(origin, transition, operator, approve, 409)
        record = api(origin, order_path, customer).json()["order"]["returns"][0]
        assert record["status"] == "approved" and len(record["timeline"]) == 1 and "ledger" not in record
        buyer.get_by_role("button", name="刷新退货进度").click()
        expect(flow).to_contain_text("退货已批准")
        expect(flow).to_contain_text(approve["note"])
        flow.get_by_text("登记退件交接", exact=True).click()
        flow.get_by_label("交接方式").select_option("counter")
        flow.get_by_role("button", name="保存交接登记").click()
        expect(flow).to_contain_text("顾客交接登记")

        manager.locator("#claim-close").click()
        claims.get_by_role("button", name="已批准", exact=True).click()
        claims.locator(f'[data-claim-id="{claim}"]').get_by_role("button", name="查看退换申请").click()
        expect(manager.locator("#claim-detail")).to_contain_text("顾客登记交接")
        for action in ("receive", "finalize_receipt", "complete"):
            manager.locator("#claim-action").select_option(action)
            if action == "receive":
                manager.locator("#claim-receipt").fill("1")
            if action == "finalize_receipt":
                manager.locator("#claim-remaining").check()
            manager.locator("#claim-note").fill("已核实退回商品。")
            manager.locator("#claim-submit").click()
            expect(manager.locator("#claim-outcome")).to_contain_text("已更新申请")
        detail = api(origin, f"{RETURNS}/{claim}", operator).json()["claim"]
        assert detail["ledger"][0]["amount_cents"] == order["lines"][0]["unit_price_cents"]
        expect(manager.locator("#claim-detail")).to_contain_text("已记录模拟退款")
        buyer.get_by_role("button", name="刷新退货进度").click()
        expect(flow).to_contain_text("模拟退款已记录")
        assert manager.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert buyer.locator("#demo-order-detail").evaluate("d => d.scrollWidth <= d.clientWidth")
        manager.locator("#claim-close").click()
        check_catalogue(manager, screenshots, width)
        check_ticket(manager, origin, customer)
        manager.get_by_role("button", name="退出管理员").click()
        expect(manager.get_by_role("heading", name="管理员登录")).to_be_visible()
        expect(manager.get_by_role("tablist")).to_be_hidden()
        expect(manager.locator("#operator-claims")).to_be_hidden()
        assert not manager.locator("#session-new-token").input_value()
        assert not errors, errors
    print(f"{engine.name} {width}px: keyboard tabs, sign-in, return, simulated refund, catalogue and ticket product details", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    url = urlsplit(args.origin)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.port in (8761,8768) or url.path or url.query or url.fragment:
        parser.error("Use a disposable loopback store.")
    operator = {"X-ShopFAQ-Operator": args.key_file.read_text(encoding="ascii").strip()}
    customer = check_credential_boundary(args.origin, operator)
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as browsers:
        for engine, width in ((browsers.webkit, 320), (browsers.firefox, 1440)):
            check_workflow(args.origin, operator, customer, engine, width, args.screenshots)
