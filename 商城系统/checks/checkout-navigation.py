"""Exercise the checkout return link, missing drafts, and partial checkout."""

import argparse
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


PRODUCT = "RETAIL-eaglecreek-48360523399305"
OTHER = "RETAIL-kikkerland-44878903476281"


def verify(browser, origin, width):
    page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
    page.goto(f"{origin}/#product/{PRODUCT}")
    page.locator("#quantity-plus").click()
    expect(page.locator("#product-quantity")).to_have_value("2")
    page.locator("#buy-selected").click()
    page.wait_for_url("**/after-sales?checkout=1")
    expect(page.get_by_role("heading", level=1)).to_have_text("核对订单")
    page.get_by_role("link", name="返回商品").click()
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", PRODUCT)
    expect(page.locator("#product-quantity")).to_have_value("2")
    page.locator("#save-selection").click()

    page.goto(f"{origin}/#product/{OTHER}")
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", OTHER)
    page.locator("#save-selection").click()
    page.locator("#open-selection").click()
    basket = page.locator("#saved-dialog")
    page.locator(f'[data-line="{PRODUCT}"] [data-checkout]').uncheck()
    basket.locator("#begin-checkout").click()
    page.wait_for_url("**/after-sales?checkout=1")
    page.get_by_role("button", name="登录顾客一").click()
    place = page.get_by_role("button", name="提交订单")
    with page.expect_response(lambda res: res.url.endswith("/api/store/demo-orders") and res.request.method == "POST") as placed:
        place.click()
    result = placed.value.json()
    assert placed.value.ok, result
    assert [(line["sku"], line["quantity"]) for line in result["order"]["lines"]] == [(OTHER, 1)]
    expect(page.get_by_role("button", name="查看本单")).to_be_visible()
    expect(page.get_by_role("heading", level=1)).to_have_text("我的订单与售后")
    expect(page.get_by_role("link", name="返回选购清单")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("link", name="返回选购清单").click()
    expect(basket).to_be_visible()
    expect(basket.locator(".saved-row")).to_have_count(1)
    remaining = basket.locator(f'[data-line="{PRODUCT}"]')
    expect(remaining.locator("input[type=number]")).to_have_value("2")
    expect(remaining.locator("[data-checkout]")).not_to_be_checked()

    checkout_url = origin + "/after-sales?checkout=1"
    page.goto(checkout_url)
    expect(page.locator("#checkout-status")).to_have_text("当前没有待核对的结算清单。")
    expect(page.locator("#submit-demo-order")).to_be_hidden()
    expect(page.locator("#retry-checkout-quote")).to_be_hidden()
    page.get_by_role("link", name="返回选购清单").click()
    expect(basket).to_be_visible()
    expect(basket.locator(".saved-row")).to_have_count(1)

    page.evaluate("sessionStorage.setItem('shopfaq:checkout:v1', JSON.stringify({lines: [], request: 'empty'}))")
    page.goto(checkout_url)
    expect(page.locator("#checkout-status")).to_have_text("当前没有待核对的结算清单。")
    expect(page.locator("#customer")).to_have_text("顾客一（CUST001）")
    expect(page.get_by_role("heading", name="商城订单")).to_be_visible()
    expect(page.get_by_role("link", name="返回选购清单")).to_be_visible()
    page.close()


def verify_lost_checkout_reply(browser, origin, width):
    page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
    page.goto(f"{origin}/#product/{PRODUCT}")
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", PRODUCT)
    page.locator("#buy-selected").click()
    page.route(origin + "/api/store/demo-orders/quote",
               lambda route: route.fulfill(status=503, json={"error": "暂时无法核对价格和库存。"}), times=1)
    page.get_by_role("button", name="登录顾客一", exact=True).click()
    page.get_by_role("button", name="重新核对价格和库存", exact=True).click()
    delivery = page.locator('input[name="checkout-destination"][value="north-office"]')
    delivery.check()
    writes = []
    fetched_orders = []
    committed = []

    def fail_initial_recovery(route):
        fetched_orders.append(route.request.url)
        route.fulfill(status=503, json={"error": "暂时无法读取订单。"})

    def drop_confirmation(route):
        if route.request.method != "POST":
            route.continue_()
            return
        writes.append(route.request.post_data_json)
        result = route.fetch()
        assert result.ok
        committed.append(result.json()["order"])
        page.route(origin + "/api/store/orders", fail_initial_recovery, times=1)
        route.abort()

    page.route(origin + "/api/store/demo-orders", drop_confirmation)
    page.get_by_role("button", name="提交订单", exact=True).click()
    retry = page.locator("#retry-checkout-quote")
    expect(retry).to_have_text("重新核对订单")
    assert len(writes) == len(fetched_orders) == len(committed) == 1
    assert writes[0]["destination_id"] == "north-office"
    assert committed[0]["lines"][0]["sku"] == PRODUCT
    retry.click()
    submitted = page.get_by_role("button", name="查看本单", exact=True)
    expect(submitted).to_be_visible()
    assert len(writes) == 1
    submitted.click()
    detail = page.get_by_role("dialog", name="订单详情")
    expect(detail.locator(".order-detail-overview")).to_contain_text(committed[0]["id"])
    detail.get_by_role("tab", name="订单与物流", exact=True).click()
    expect(detail.get_by_text("北区·办公楼服务台", exact=False).first).to_be_visible()
    page.close()


def verify_checkout_original_account(browser, origin, width):
    page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
    page.goto(f"{origin}/#product/{PRODUCT}")
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", PRODUCT)
    page.locator("#buy-selected").click()
    page.get_by_role("button", name="登录顾客一", exact=True).click()
    writes = []

    def hold_confirmation(route):
        if route.request.method != "POST":
            route.continue_()
            return
        result = route.fetch()
        assert result.ok
        writes.append((route, route.request.post_data_json, result))

    page.route(origin + "/api/store/demo-orders", hold_confirmation)
    place = page.get_by_role("button", name="提交订单", exact=True)
    with page.expect_request(lambda request: request.url.endswith("/api/store/demo-orders")
                             and request.method == "POST"):
        place.click()
    menu = page.locator("header .account-menu")

    def switch_to(name):
        menu.locator("summary").click()
        menu.get_by_role("button", name="切换顾客", exact=True).click()
        page.get_by_role("button", name=f"登录{name}", exact=True).click()

    switch_to("顾客二")
    expect(page.locator("#customer")).to_have_text("顾客二（CUST002）")
    assert len(writes) == 1
    route, payload, placed = writes[0]
    order = placed.json()["order"]
    credential = page.evaluate("ShopFAQAccount.current().credential")
    headers = {"Authorization": f"Bearer {credential}"}
    expect(page.locator("#checkout-status")).to_contain_text("原顾客账号", timeout=6000)
    expect(place).to_be_hidden()
    expect(page.locator("#checkout-destinations")).to_be_hidden()
    duplicate = page.request.post(origin + "/api/store/demo-orders", headers=headers,
                                  data={"request": payload["request"], "lines": payload["lines"]})
    assert duplicate.status == 409 and order["id"] not in duplicate.text()

    route.fulfill(response=placed)
    expect(page.locator("#checkout-status")).to_contain_text("原顾客账号")
    expect(page.get_by_role("button", name="查看本单", exact=True)).to_be_hidden()
    page.reload()
    expect(page.locator("#checkout-status")).to_contain_text("原顾客账号")
    expect(place).to_be_hidden()
    switch_to("顾客一")
    submitted = page.get_by_role("button", name="查看本单", exact=True)
    expect(submitted).to_be_visible()
    submitted.click()
    detail = page.get_by_role("dialog", name="订单详情")
    expect(detail.locator(".order-detail-overview")).to_contain_text(order["id"])
    assert len(writes) == 1
    page.close()


def verify_price_confirmation(browser, origin, width, *, baseline=False):
    page = browser.new_page(viewport={"width": width, "height": 720}, reduced_motion="reduce")
    page.goto(f"{origin}/#product/{PRODUCT}")
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", PRODUCT)
    page.locator("#buy-selected").click()
    prices = {}

    def show_older_quote(route):
        response = route.fetch()
        assert response.ok
        quote = response.json()
        line = quote["lines"][0]
        current = line["unit_price_cents"]
        older = current - 100
        prices.update(current=current, older=older)
        line["unit_price_cents"] = older
        line["subtotal_cents"] = quote["total_cents"] = older * line["quantity"]
        route.fulfill(json=quote)

    checkout = origin + "/api/store/demo-orders"
    page.route(checkout + "/quote", show_older_quote, times=1)
    page.get_by_role("button", name="登录顾客一", exact=True).click()
    place = page.get_by_role("button", name="提交订单", exact=True)
    expect(place).to_be_enabled()
    expect(page.locator("#checkout-lines > strong")).to_contain_text(f"¥{prices['older'] / 100:.2f}")
    with page.expect_response(lambda res: res.url == checkout and res.request.method == "POST") as first:
        place.click()
    if baseline:
        assert first.value.ok and first.value.json()["order"]["total_cents"] == prices["current"]
        print(f"Legacy checkout showed ¥{prices['older'] / 100:.2f} and placed ¥{prices['current'] / 100:.2f} without confirmation.")
        page.close()
        return

    assert first.value.status == 409
    outdated = first.value.request.post_data_json
    assert outdated["quoted_prices"] == {PRODUCT: prices["older"]}
    credential = page.evaluate("ShopFAQAccount.current().credential")
    headers = {"Authorization": f"Bearer {credential}"}
    assert not any(order.get("request") == outdated["request"] for order in
                   page.request.get(origin + "/api/store/orders", headers=headers).json()["orders"])
    expect(page.locator("#checkout-status")).to_contain_text("价格已更新")
    expect(page.locator("#checkout-lines > strong")).to_contain_text(f"¥{prices['current'] / 100:.2f}")
    expect(page.locator("#checkout-heading")).to_be_focused()
    assert page.request.post(checkout, headers=headers, data={**outdated, "quoted_prices": {}}).status == 400
    with page.expect_response(lambda res: res.url == checkout and res.request.method == "POST") as second:
        place.click()
    assert second.value.ok
    agreed = second.value.request.post_data_json
    order = second.value.json()["order"]
    assert agreed == {**outdated, "quoted_prices": {PRODUCT: prices["current"]}}
    assert order["total_cents"] == prices["current"]
    expect(page.get_by_role("button", name="查看本单", exact=True)).to_be_visible()
    replay = page.request.post(checkout, headers=headers, data=agreed)
    assert replay.ok and replay.json()["order"]["id"] == order["id"]
    assert page.request.post(checkout, headers=headers, data=outdated).status == 409
    assert sum(row.get("request") == agreed["request"] for row in
               page.request.get(origin + "/api/store/orders", headers=headers).json()["orders"]) == 1
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin", help="Local isolated order database")
    parser.add_argument("--price-baseline", action="store_true")
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    target = urlsplit(origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("this check creates orders and requires an isolated loopback store")
    with sync_playwright() as playwright:
        for engine, width in [(playwright.webkit, 320), (playwright.firefox, 1440)]:
            with engine.launch() as browser:
                if args.price_baseline:
                    verify_price_confirmation(browser, origin, width, baseline=True)
                    continue
                verify(browser, origin, width)
                verify_lost_checkout_reply(browser, origin, width)
                verify_checkout_original_account(browser, origin, width)
                verify_price_confirmation(browser, origin, width)
            print(f"{engine.name} {width}: checkout, lost confirmation, account switch, and re-pricing passed", flush=True)
