"""Exercise stock confirmation from the public product detail to the selection."""

import argparse

from playwright.sync_api import expect, sync_playwright


SKU = "RETAIL-eaglecreek-48360523399305"
OTHER = "RETAIL-kikkerland-44878903476281"
AVAILABILITY = "**/api/store/availability"
LARGE_BLANKET = "RETAIL-brooklinen-43683037347930"
SMALLER_BLANKET = "RETAIL-brooklinen-43683037315162"


def verify(page, base, baseline):
    with page.expect_response(AVAILABILITY):
        page.goto(f"{base}/#product/{SKU}?quantity=2")
    quantity = page.locator("#product-quantity")
    save = page.locator("#save-selection")
    buy = page.locator("#buy-selected")
    status = page.locator("#selection-status")
    basket_count = page.locator("#selection-count")
    view_selection = page.locator("#view-saved-after-add")
    expect(quantity).to_have_value("2")
    expect(basket_count).to_have_text("0")

    requests = []
    def hold(route):
        requests.append(route)
        page.evaluate("document.documentElement.dataset.availabilityHeld = 'true'")

    def take_request():
        expect(page.locator("html")).to_have_attribute("data-availability-held", "true")
        assert len(requests) == 1
        page.evaluate("delete document.documentElement.dataset.availabilityHeld")
        return requests.pop()

    page.route(AVAILABILITY, hold)
    if page.viewport_size["width"] == 320:
        save.tap()
    else:
        save.press("Enter")
    if baseline:
        expect(status).to_contain_text("已保存 2")
        expect(basket_count).to_have_text("1")
        assert not requests, "the baseline should save without checking fresh stock"
        return

    expect(save).to_have_text("核对库存中…")
    expect(buy).to_be_disabled()
    request = take_request()
    page.locator("#quantity-minus").click()
    expect(quantity).to_have_value("1")
    request.fulfill(json={"stock": {SKU: 8}})
    expect(page.locator("#stock-line")).to_contain_text("有货 · 8")
    expect(basket_count).to_have_text("0")
    expect(view_selection).to_be_hidden()
    page.locator("#quantity-plus").click()
    expect(quantity).to_have_value("2")

    save.click()
    expect(save).to_have_text("核对库存中…")
    take_request().fulfill(json={"stock": {SKU: 1}})
    expect(status).to_contain_text("库存刚刚变化")
    expect(quantity).to_have_value("1")
    expect(basket_count).to_have_text("0")
    expect(view_selection).to_be_hidden()
    expect(save).to_be_enabled()

    save.press("Enter")
    expect(save).to_have_text("核对库存中…")
    take_request().abort()
    expect(status).to_have_text("暂时无法核对库存，请重试。")
    expect(basket_count).to_have_text("0")
    expect(save).to_be_enabled()
    expect(save).to_be_focused()

    save.press("Enter")
    expect(save).to_have_text("核对库存中…")
    take_request().fulfill(json={"stock": {SKU: 1}})
    expect(status).to_contain_text("已保存 1")
    expect(view_selection).to_be_visible()
    expect(view_selection).to_be_focused()
    page.unroute(AVAILABILITY)
    page.keyboard.press("Enter")
    row = page.locator(f'#saved-items [data-line="{SKU}"]')
    expect(row.locator("input[type=number]")).to_have_value("1")
    expect(row.locator(".basket-line-total")).to_have_text("小计 ¥86.00")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    checkout = page.locator("#begin-checkout")
    expect(checkout).to_be_enabled()
    page.route(AVAILABILITY,hold,times=1)
    checkout.press("Enter")
    take_request().abort()
    retry = page.get_by_role("button", name="重新核对库存", exact=True)
    expect(retry).to_be_focused()
    expect(checkout).to_be_hidden()
    page.keyboard.press("Enter")
    expect(checkout).to_be_enabled()
    expect(checkout).to_be_focused()

    page.locator("#close-saved").click()
    page.locator("#quantity-plus").click()
    expect(quantity).to_have_value("2")
    page.route(AVAILABILITY, hold, times=1)
    save.click()
    expect(save).to_have_text("核对库存中…")
    request = take_request()
    page.goto(f"{base}/#product/{OTHER}")
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", OTHER)
    request.fulfill(json={"stock": {SKU: 8}})
    page.locator("#open-selection").click()
    expect(row.locator("input[type=number]")).to_have_value("2")
    expect(row.locator(".basket-line-total")).to_have_text("小计 ¥172.00")
    expect(page.locator("#saved-items .saved-row")).to_have_count(1)
    expect(status).to_have_text("")


def verify_long_spec(page, base):
    page.goto(f"{base}/#product/{LARGE_BLANKET}", wait_until="networkidle")
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", LARGE_BLANKET)
    purchase_scope = page.locator("#purchase-spec")
    if purchase_scope.is_visible():
        expect(purchase_scope).to_contain_text("加州特大号")
        assert purchase_scope.evaluate("el => el.scrollWidth <= el.clientWidth")
    page.locator("#save-selection").press("Enter")
    view = page.locator("#view-saved-after-add")
    expect(view).to_be_focused()
    view.press("Enter")
    basket = page.locator("#saved-dialog")
    row = basket.locator(f'[data-line="{LARGE_BLANKET}"]')
    scope = row.locator(".basket-variant-scope")
    expect(scope).to_have_text("暖陶土色 / 美式特大号／加州特大号")
    assert scope.evaluate("el => el.scrollWidth <= el.clientWidth")
    picker = row.get_by_role("button", name="更换 Heritage 色织纯羊毛床毯 的规格")
    dialog = page.get_by_role("dialog", name="更换商品规格", exact=True)
    picker.press("Enter")
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(picker).to_be_focused()
    expect(row.locator("[data-variant]")).to_have_value(LARGE_BLANKET)
    picker.press("Enter")
    dialog.locator(f'[data-value="{SMALLER_BLANKET}"]').press("Enter")
    other = basket.locator(f'[data-line="{SMALLER_BLANKET}"]')
    expect(other.locator(".basket-variant-scope")).not_to_contain_text("加州特大号")
    expect(other.locator("[data-variant-control]")).to_be_focused()
    assert basket.evaluate("el => el.scrollWidth <= el.clientWidth")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        for engine, width in [(playwright.webkit, 320), (playwright.firefox, 1440)]:
            with engine.launch() as browser:
                page = browser.new_page(
                    viewport={"width": width, "height": 850},
                    has_touch=width == 320,
                    reduced_motion="reduce",
                )
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                verify(page, args.base.rstrip("/"), args.baseline)
                if not args.baseline:
                    detail = browser.new_page(
                        viewport={"width":width, "height":420 if width == 320 else 850},
                        reduced_motion="reduce",
                    )
                    detail.on("pageerror", lambda error: errors.append(str(error)))
                    verify_long_spec(detail, args.base.rstrip("/"))
                assert not errors, errors
                print(f"{engine.name} {width}: {'stale quantity reproduced' if args.baseline else 'stock confirmation passed'}", flush=True)
