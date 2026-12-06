"""Verify shopping-list comparison stays connected to exact saved specifications."""

import argparse
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


GREEN = "RETAIL-ruffwear-45805703135315"
BROWN = "RETAIL-ruffwear-45805702938707"
PURPLE = "RETAIL-ruffwear-45805703331923"


def verify(page, origin, baseline, screenshot_dir):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    width = page.viewport_size["width"]
    label = f"{page.context.browser.browser_type.name}-{width}"

    def screenshot(name):
        if screenshot_dir:
            page.screenshot(path=screenshot_dir / f"{label}-{name}.png")

    def activate(control):
        if width == 320:
            control.tap()
        else:
            control.press("Enter")

    def row(sku):
        return page.locator(f'#saved-items [data-line="{sku}"]')

    def mark(sku):
        check = row(sku).locator("[data-compare]")
        if width == 320:
            check.tap()
        else:
            check.press("Space")
        return check

    for sku, count in ((GREEN, 2), (BROWN, 1), (PURPLE, 1)):
        page.goto(f"{origin}/#product/{sku}?quantity={count}")
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku", sku)
        page.locator("#save-selection").click()
        expect(page.locator("#view-saved-after-add")).to_be_visible()

    opener = page.locator("#open-selection")
    activate(opener)
    dialog = page.locator("#saved-dialog")
    full = dialog.get_by_role("link", name="打开完整商品对比")
    close = page.locator("#close-saved")
    row(GREEN).locator("[data-checkout]").uncheck()
    green = mark(GREEN)
    expect(green).to_be_checked()
    expect(full).to_be_hidden()
    brown = mark(BROWN)
    expect(brown).to_be_checked()
    dialog.locator(".basket-body").evaluate("element => element.scrollTop = 0")
    expect(full).to_be_visible()
    screenshot("list")

    if baseline:
        activate(close)
        activate(opener)
        expect(green).not_to_be_checked()
        expect(brown).not_to_be_checked()
        mark(GREEN)
        mark(BROWN)
        activate(full)
        back = page.locator("#compare-return")
        expect(back).to_contain_text("返回原商品")
        expect(page.locator(".comparison-product h3 a")).to_have_count(2)
        screenshot("comparison")
        activate(back)
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku", PURPLE)
        expect(dialog).not_to_be_visible()
        return

    status = dialog.locator(".basket-compare-actions [role=status]")
    expect(status).to_have_text("已选 2 / 3 项对比")
    assert full.evaluate("(el) => el.getBoundingClientRect().height >= 44")
    assert full.evaluate("(el) => el.getBoundingClientRect().bottom < document.querySelector('.basket-body').getBoundingClientRect().top + 1")
    assert dialog.evaluate("(el) => el.scrollWidth <= el.clientWidth + 1")
    activate(close)
    activate(opener)
    expect(green).to_be_checked()
    expect(brown).to_be_checked()
    activate(full)
    back = page.get_by_role("link", name="返回选购清单", exact=False)
    expect(back).to_be_visible()
    assert parse_qs(urlsplit(page.url).query)["sku"] == [GREEN, BROWN]
    expect(page.locator(".comparison-product h3 a")).to_have_count(2)
    screenshot("comparison")

    page.locator(".comparison-product h3 a").nth(1).click()
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", BROWN)
    expect(dialog).not_to_be_visible()
    activate(page.locator("#return-to-compare"))
    expect(back).to_be_visible()
    page.reload()
    expect(back).to_be_visible()
    activate(back)
    expect(dialog).to_be_visible()
    expect(full).to_be_focused()
    expect(green).to_be_checked()
    expect(brown).to_be_checked()
    expect(row(PURPLE).locator("[data-compare]")).not_to_be_checked()
    expect(row(GREEN).locator("[data-checkout]")).not_to_be_checked()
    expect(row(GREEN).locator("input[type=number]")).to_have_value("2")
    assert "selection" not in parse_qs(urlsplit(page.url).query)
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", PURPLE)
    screenshot("returned")

    activate(full)
    expect(back).to_be_visible()
    page.go_back()
    expect(dialog).to_be_visible()
    expect(full).to_be_focused()
    expect(green).to_be_checked()
    expect(brown).to_be_checked()
    mark(GREEN)
    expect(full).to_be_hidden()
    expect(status).to_contain_text("已选 1 项对比")
    mark(PURPLE)
    activate(full)
    expect(back).to_be_visible()
    assert parse_qs(urlsplit(page.url).query)["sku"] == [BROWN, PURPLE]
    assert not errors, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        for engine, width in ((playwright.webkit, 320), (playwright.firefox, 1440)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width": width, "height": 850}, has_touch=width == 320,
                                        reduced_motion="reduce")
                verify(page, args.origin.rstrip("/"), args.baseline, args.screenshots)
                print(f"{engine.name} {width}: {'baseline reproduced' if args.baseline else 'comparison return passed'}",
                      flush=True)
