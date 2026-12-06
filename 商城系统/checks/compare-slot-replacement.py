"""Verify an exact SKU chosen on a product page can replace a full compare slot."""
import argparse
from urllib.parse import parse_qs, urlencode, urlparse

from playwright.sync_api import expect, sync_playwright


PAIR = ["SHOP-04-01-01", "SHOP-04-02-01"]
ORIGINAL = "SHOP-04-03-01"
REPLACEMENT = "SHOP-04-03-02"


def params(page):
    return parse_qs(urlparse(page.url).query)


def visit_from_comparison(page, base):
    entries = [*PAIR, ORIGINAL]
    compare = urlencode({"sku": entries, "diff": "1"}, doseq=True)
    page.goto(base + "/compare?" + compare)
    expect(page.locator("#compare-count")).to_have_text(f"已选 {len(entries)} / 3 个规格")
    page.locator(".comparison-product h3 a").last.click()
    scope = page.locator("#selected-scope")
    expect(scope).to_have_attribute("data-sku", ORIGINAL)
    page.locator('#variant-options button[data-value="200毫升"]').click()
    expect(scope).to_have_attribute("data-sku", REPLACEMENT)
    page.locator("#compare-selected").click()
    expect(page.locator("#compare-count")).to_have_text("已选 3 / 3 个规格")


def verify(page, base, baseline):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    visit_from_comparison(page, base)
    assert params(page)["sku"] == [*PAIR, ORIGINAL]
    assert params(page)["add"] == [REPLACEMENT]
    pending = page.locator("#compare-candidate")
    expect(pending).to_contain_text("200毫升")
    kind = f'{page.context.browser.browser_type.name} {page.viewport_size["width"]}'
    if baseline:
        expect(pending).to_contain_text("移除一项后可添加")
        expect(page.locator("#append-compare-candidate")).to_be_disabled()
        expect(page.locator("#differences-only")).not_to_be_checked()
        print(kind, "baseline loses differences filter and requires removal before adding the exact SKU", flush=True)
        return

    expect(page.locator("#differences-only")).to_be_checked()
    slot = pending.get_by_label("选择要替换的规格")
    replace = pending.get_by_role("button", name="替换为此规格")
    expect(replace).to_be_disabled()
    assert slot.locator("option").all_text_contents() == [
        "请选择", "第 1 列 · 无糖乌龙茶 · 180毫升", "第 2 列 · 柚子气泡水 · 330毫升", "第 3 列 · 苹果汁 · 180毫升",
    ]
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    slot.select_option(ORIGINAL)
    assert params(page)["sku"] == [*PAIR, ORIGINAL]
    if page.viewport_size["width"] == 320:
        replace.tap()
    else:
        replace.press("Enter")
    expect(pending).to_be_hidden()
    assert params(page)["sku"] == [*PAIR, REPLACEMENT]
    assert params(page)["column"] == [REPLACEMENT]
    assert "add" not in params(page)
    expect(page.locator("#differences-only")).to_be_checked()
    chosen = page.locator(".comparison-product h3 a").last
    expect(chosen).to_be_focused()
    columns = page.get_by_role("group", name="定位商品列")
    if page.viewport_size["width"] == 320:
        expect(columns.get_by_role("button", name="第 3 列", exact=False)).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.reload()
    expect(page.locator("#compare-count")).to_have_text("已选 3 / 3 个规格")
    expect(page.locator("#differences-only")).to_be_checked()
    chosen.click()
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", REPLACEMENT)
    assert page.locator("#bench-items button").evaluate_all("buttons => buttons.map(button => button.dataset.sku)") == [
        *PAIR, REPLACEMENT
    ]
    page.locator("#return-to-compare").click()
    expect(page.locator("#compare-count")).to_have_text("已选 3 / 3 个规格")
    assert params(page)["sku"] == [*PAIR, REPLACEMENT]
    expect(page.locator("#differences-only")).to_be_checked()

    visit_from_comparison(page, base)
    page.locator(".comparison-product .quiet-remove").first.click()
    expect(page.locator("#replace-compare-candidate")).to_be_hidden()
    pending.get_by_role("button", name="添加此规格").click()
    expect(pending).to_be_hidden()
    assert params(page)["sku"] == [PAIR[1], ORIGINAL, REPLACEMENT]
    expect(page.locator("#differences-only")).to_be_checked()
    assert not errors, errors
    print(kind, "exact replacement, retained slots and differences, focus, reload, detail return and open-slot append", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        for engine, width, height in ((playwright.webkit, 320, 720), (playwright.firefox, 1440, 900)):
            browser = engine.launch()
            try:
                page = browser.new_page(viewport={"width": width, "height": height}, has_touch=width == 320)
                verify(page, args.base.rstrip("/"), args.baseline)
            finally:
                browser.close()
