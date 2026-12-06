"""Exercise catalogue recovery when only a category or specification blocks a match."""
import argparse
from urllib.parse import parse_qs, urlencode, urlparse

from playwright.sync_api import expect, sync_playwright


PRODUCT = "RETAIL-primary-7513912344635"
NAVY_SIZE_FOUR = "RETAIL-primary-43082123935803"


def parameters(page):
    return {key: values[0] for key, values in parse_qs(urlparse(page.url).query).items()}


def visit(page, base, scope):
    page.goto(base + "/?" + urlencode(scope), wait_until="networkidle")
    expect(page.locator("#store-list .store-item").first).to_be_visible()


def recover(page, button_name, query, change, baseline):
    field = page.locator("#store-query")
    count = page.locator("#store-count")
    empty = page.locator("#no-results")
    field.fill(query)
    expect(count).to_have_text("没有符合条件的商品。")
    field.press("Enter")
    before = parameters(page)
    assert before.get("q") == query, before
    action = empty.get_by_role("button", name=button_name, exact=True)
    if baseline:
        expect(action).to_have_count(0)
        expect(empty.get_by_role("button", name="在全部商品中搜索", exact=True)).to_be_visible()
        return

    expect(action).to_be_visible()
    assert page.locator("body").evaluate("el => el.scrollWidth <= document.documentElement.clientWidth + 1")
    if page.viewport_size["width"] == 320:
        assert action.bounding_box()["height"] >= 44
    action.focus()
    action.press("Enter")
    expect(empty).to_be_hidden()
    expect(count).to_be_focused()
    after = {key: value for key, value in {**before, **change}.items() if value}
    assert parameters(page) == after, (parameters(page), after)
    expect(field).to_have_value(query)
    page.go_back()
    expect(action).to_be_visible()
    assert parameters(page) == before, parameters(page)
    page.go_forward()
    expect(empty).to_be_hidden()
    assert parameters(page) == after, parameters(page)


def verify(page, base, baseline):
    visit(page, base, {"dept":"home", "category":"台灯", "stock":"1", "sort":"name", "view":"list"})
    recover(page, "在当前频道中搜索", "海蓝釉主餐盘", {"category":""}, baseline)
    if not baseline:
        expect(page.locator("#store-heading")).to_have_text("家居厨具")
        expect(page.locator("#store-list")).to_have_attribute("data-view", "list")
        expect(page.locator("#stock-only")).to_be_checked()
        expect(page.locator("#store-sort")).to_have_value("name")
        expect(page.locator('#store-list a[data-product="RETAIL-eastfork-15465870098511"]')).to_be_visible()

    for first, second in ((("尺码","2"), ("颜色","navy")), (("颜色","navy"), ("尺码","2"))):
        visit(page, base, {"dept":"wear", "q":PRODUCT, "brand":"Primary", "stock":"1"})
        toggle = page.locator("#market-filter-toggle")
        if toggle.is_visible():
            toggle.click()
        specs = page.locator("#spec-filters")
        specs.locator("summary").click()
        page.locator("#store-axis").select_option(first[0])
        page.locator("#store-option").select_option(first[1])
        page.locator("#store-axis-two").select_option(second[0])
        page.locator("#store-option-two").select_option(second[1])
        recover(page, "取消尺码限制", PRODUCT + " 4",
                {"axis":"颜色", "option":"navy", "axis2":"", "option2":""}, baseline)
        if not baseline:
            card = page.locator(f'#store-list a[href="#product/{NAVY_SIZE_FOUR}"]')
            expect(card).to_be_visible()
            card.click()
            expect(page.locator("#selected-scope")).to_have_attribute("data-sku", NAVY_SIZE_FOUR)
            page.locator(".product-breadcrumb .back-link").click()
            expect(card).to_be_focused()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        for engine, width, height in ((playwright.webkit, 320, 720), (playwright.firefox, 1440, 900)):
            with engine.launch() as browser:
                verify(browser.new_page(viewport={"width":width, "height":height}, reduced_motion="reduce"),
                       args.base.rstrip("/"), args.baseline)
                print(engine.name, width, "3 reproduced" if args.baseline else "3 recovered", flush=True)
