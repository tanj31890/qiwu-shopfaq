"""Exercise removing and restoring saved selections without submitting an order."""

import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


FIRST = "RETAIL-eaglecreek-48360523399305"
SECOND = "RETAIL-kikkerland-44878903476281"


def add(page, origin, sku, count=1):
    page.goto(f"{origin}/#product/{sku}")
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", sku)
    for _ in range(count - 1):
        page.locator("#quantity-plus").click()
    page.locator("#save-selection").click()


def verify(page, origin, baseline):
    selector = lambda sku: page.locator(f'#saved-items [data-line="{sku}"]')
    first, second = selector(FIRST), selector(SECOND)
    checkout = page.locator("#begin-checkout")
    undo = page.get_by_role("button", name="撤销移除")
    add(page, origin, FIRST, 2)
    add(page, origin, SECOND)
    page.locator("#open-selection").click()
    expect(checkout).to_be_enabled()
    first.locator("[data-checkout]").uncheck()
    first.locator("[data-compare]").check()
    second.locator("[data-compare]").check()
    total = page.locator(".basket-total")
    before = total.text_content()
    remove = first.locator(".basket-remove")
    if page.viewport_size["width"] == 320:
        remove.tap()
    else:
        remove.press("Enter")
    expect(first).to_have_count(0)
    expect(second).to_be_visible()
    if baseline:
        expect(undo).to_be_hidden()
        assert page.evaluate("(id) => !JSON.parse(localStorage.getItem('shopfaq:shopping:v1')).saved.some(line => line.id === id)", FIRST)
        return

    expect(undo).to_be_focused()
    expect(page.locator("#selection-removal-status")).to_contain_text("已从清单移除")
    undo.press("Enter")
    expect(remove).to_be_focused()
    expect(first.locator("input[type=number]")).to_have_value("2")
    expect(first.locator("[data-checkout]")).not_to_be_checked()
    expect(first.locator("[data-compare]")).to_be_checked()
    expect(second.locator("[data-compare]")).to_be_checked()
    expect(total).to_have_text(before)
    link = page.get_by_role("link", name="打开完整商品对比")
    assert parse_qs(urlsplit(link.get_attribute("href")).query)["sku"] == [FIRST, SECOND]
    expect(page.locator("#saved-items .saved-row").first).to_have_attribute("data-line", FIRST)

    second.locator(".basket-remove").click()
    remove.click()
    expect(page.get_by_role("heading", name="清单里还没有商品")).to_be_visible()
    expect(undo).to_be_visible()
    assert undo.evaluate("(button) => button.getBoundingClientRect().height >= 44")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    undo.click()
    expect(first.locator("input[type=number]")).to_have_value("2")
    expect(first.locator("[data-checkout]")).not_to_be_checked()
    expect(second).to_have_count(0)
    expect(undo).to_be_hidden()

    page.reload()
    page.locator("#open-selection").click()
    expect(first.locator("input[type=number]")).to_have_value("2")
    expect(first.locator("[data-checkout]")).not_to_be_checked()
    expect(checkout).to_be_disabled()
    first.locator("[data-checkout]").check()
    expect(checkout).to_be_enabled()
    remove.click()
    page.route("**/api/store/availability", lambda route: route.fulfill(json={"stock": {FIRST: 1}}))
    undo.click()
    repair = first.locator(".basket-stock-recovery button")
    expect(repair).to_be_visible()
    expect(first.locator("input[type=number]")).to_have_value("2")
    expect(checkout).to_be_disabled()
    repair.click()
    expect(first.locator("input[type=number]")).to_have_value("1")
    expect(checkout).to_be_enabled()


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
                assert not errors, errors
            result = "baseline permanently removes the local selection" if args.baseline else "selection removal and undo passed"
            print(f"{engine.name} {width}: {result}", flush=True)
