"""Check multi-option quote selection without creating an order."""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


ORIGINAL = "RETAIL-primary-44190796972091"


def verify(page, base, assets, single_turn):
    if assets:
        for filename, mime in (("store.js", "text/javascript"), ("store-browse.css", "text/css")):
            body = (assets / filename).read_bytes()
            page.route(f"**/{filename}", lambda route, _request=None, *, body=body, mime=mime:
                       route.fulfill(body=body, content_type=mime))
    page.goto(f"{base}/#product/{ORIGINAL}", wait_until="networkidle")
    scope = page.locator("#selected-scope")
    expect(scope).to_have_attribute("data-sku", ORIGINAL)
    page.locator("#ask-variant").click()
    entry = page.locator("#product-question-input")
    card = page.locator("#consult-stock-options")
    if not single_turn:
        entry.fill("同尺码还有其他颜色能买3件吗？")
        entry.press("Enter")
        expect(card).to_contain_text("按所问 3 件筛选")

    question = ("同尺码还有哪些颜色能买12件？每款3件各多少钱？" if single_turn
                else "这些备选按刚才的数量各多少钱？")
    with page.expect_response(lambda reply: reply.url.endswith("/api/store/consult")) as reply:
        entry.fill(question)
        entry.press("Enter")
    offers = reply.value.json()["stock_options"]
    choices = offers["choices"]
    assert offers["quote_quantity"] == 3 and len(choices) >= 2, offers
    expect(card.get_by_role("heading")).to_contain_text("成人 XS")
    if single_turn:
        assert offers["minimum"] == 12, offers
        expect(card).to_contain_text("按所问 12 件筛选")
        entry.fill("这些颜色里哪种买三件不超过1元？")
        entry.press("Enter")
        expect(card).to_contain_text("没有同时符合库存和价格条件的已标价规格")
        expect(card.get_by_role("radio")).to_have_count(0)
        draft = "尺码还有其他选择吗？"
        entry.fill(draft)
        with page.expect_response(lambda response: response.url.endswith("/api/store/consult")) as restored:
            card.get_by_role("button", name="查看全部有货备选").click()
        restored_options = restored.value.json()["stock_options"]
        assert "price_filter" not in restored_options and restored_options["choices"] == choices
        assert restored_options["minimum"] == 12 and restored_options["quote_quantity"] == 3
        expect(entry).to_have_value(draft)
    group = card.get_by_role("group", name="选择要采用的颜色")
    radios = group.get_by_role("radio")
    expect(radios).to_have_count(len(choices))
    for choice in choices:
        row = group.locator("label").filter(has=page.locator(f'input[value="{choice["sku"]}"]'))
        expect(row).to_contain_text(f'库存 {choice["stock"]} 件')
        expect(row).to_contain_text(f'每件 ¥{choice["unit_price_cents"] / 100:,.2f}')
        expect(row).to_contain_text(f'3 件小计 ¥{choice["subtotal_cents"] / 100:,.2f}')
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert group.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    current = group.locator("input:checked")
    starting_sku = current.get_attribute("value")
    current.focus()
    page.keyboard.press("ArrowDown")
    assert current.get_attribute("value") != starting_sku
    chosen = current.get_attribute("value")
    expect(scope).to_have_attribute("data-sku", ORIGINAL)
    confirm = card.get_by_role("button", name="选此规格 · 3 件")
    page.keyboard.press("Tab")
    expect(confirm).to_be_focused()
    if single_turn:
        rejected = chosen
        page.route("**/api/store/availability",
                   lambda route: route.fulfill(json={"stock": {rejected: 11}}), times=1)
        page.keyboard.press("Enter")
        expect(card.locator(f'input[value="{rejected}"]')).to_have_count(0)
        expect(scope).to_have_attribute("data-sku", ORIGINAL)
        remaining = card.locator("input:checked")
        if remaining.count():
            expect(remaining).to_be_focused()
            chosen = remaining.get_attribute("value")
            page.keyboard.press("Tab")
        else:
            expect(confirm).to_be_focused()
            chosen = confirm.get_attribute("data-target-sku")
        expect(confirm).to_be_focused()
    page.keyboard.press("Enter")
    expect(scope).to_have_attribute("data-sku", chosen)
    expect(page.locator("#product-quantity")).to_have_value("3")
    expect(page.locator("#product-quantity")).to_be_focused()
    print(f"{page.context.browser.browser_type.name} {page.viewport_size['width']}: {len(choices)} quotes, keyboard choice, exact SKU and quantity")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--assets", type=Path, help="Serve candidate assets only within the test browser")
    parser.add_argument("--single-turn", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        for engine, width, height in ((playwright.webkit, 320, 720), (playwright.firefox, 1440, 900)):
            browser = engine.launch()
            try:
                page = browser.new_page(viewport={"width": width, "height": height})
                verify(page, args.base.rstrip("/"), args.assets, args.single_turn)
            finally:
                browser.close()
