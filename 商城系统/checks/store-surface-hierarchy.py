"""Check storefront section hierarchy, contrast and controls on the local browser."""

import argparse
from pathlib import Path
import re
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright


SHIRT = "RETAIL-primary-43821397606459"
PAIR = ["SHOP-04-01-01", "SHOP-04-02-01"]


def contrast(first, second):
    def light(color):
        if color.startswith("color(srgb"):
            r, g, b = map(float, color.removeprefix("color(srgb").rstrip(")").split()[:3])
        else:
            r, g, b = (float(value) / 255 for value in re.findall(r"[0-9.]+", color)[:3])
        rgb = (value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in (r, g, b))
        return sum(channel * weight for channel, weight in zip(rgb, (.2126, .7152, .0722)))

    dark, bright = sorted([light(first), light(second)])
    return (bright + .05) / (dark + .05)


def style(page, selector, property_name):
    return page.locator(selector).first.evaluate("(element, name) => getComputedStyle(element)[name]", property_name)


def verify_control_edge(page, selector):
    edge = style(page, selector, "borderTopColor")
    surface = style(page, selector, "backgroundColor")
    assert contrast(edge, surface) >= 3, (selector, edge, surface)


def verify(page, origin, folder, width):
    def screenshot(label):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, label)
        if folder:
            page.screenshot(path=folder / f"{label}-{width}.png")

    page.goto(origin + "/?" + urlencode({"dept": "wear", "category": "服饰"}), wait_until="networkidle")
    toggle = page.locator("#market-filter-toggle")
    if toggle.is_visible() and toggle.get_attribute("aria-expanded") == "false":
        toggle.click()
    expect(page.locator("#market-filters")).to_be_visible()
    filter_tint = style(page, "#market-filters", "backgroundColor")
    assert contrast(style(page, "#market-filters label", "color"), filter_tint) >= 4.5
    assert style(page, "#market-filters", "borderLeftWidth") == "0px"
    assert style(page, ".market-results[data-scene]", "borderTopWidth") == "3px"
    assert page.locator(".market-results[data-scene]").evaluate(
        "(element) => getComputedStyle(element, '::after').pointerEvents"
    ) == "none"
    verify_control_edge(page, "#store-category")
    verify_control_edge(page, "#store-brand")
    verify_control_edge(page, ".market-specs summary")
    if width <= 500:
        query = page.locator("#store-query")
        tools = page.locator(".header-actions")
        assert query.bounding_box()["y"] < tools.bounding_box()["y"]
        query.focus()
        page.keyboard.press("Tab")
        expect(page.locator("#store-search > button")).to_be_focused()
        page.keyboard.press("Tab")
        expect(tools.locator("button").first).to_be_focused()
    spec = page.locator(".market-specs summary")
    spec.press("Enter")
    expect(page.locator("#store-axis")).to_be_visible()
    spec.press("Space")
    expect(page.locator("#store-axis")).to_be_hidden()
    screenshot("catalogue")
    directory = page.locator("#open-directory")
    directory.press("Enter")
    expect(page.get_by_role("dialog", name="全部购物类目")).to_be_visible()
    scene = page.locator(".directory-channel").filter(has_text="家居厨具").first
    expect(scene).to_be_visible()
    assert scene.evaluate("(element) => getComputedStyle(element, '::before').pointerEvents") == "none"
    screenshot("directory")
    page.keyboard.press("Escape")
    expect(directory).to_be_focused()

    page.goto(origin + "/#product/" + SHIRT, wait_until="networkidle")
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", SHIRT)
    heading_tint = style(page, ".product-heading", "backgroundColor")
    assert contrast(style(page, ".product-heading h1", "color"), heading_tint) >= 4.5
    assert style(page, ".product-heading h1", "fontFamily") != style(page, "#buy-selected", "fontFamily")
    assert style(page, ".product-heading", "borderTopWidth") == "3px"
    assert style(page, ".product-description", "borderLeftWidth") == "0px"
    assert style(page, ".product-consult", "borderLeftWidth") == "3px"
    verify_control_edge(page, "#product-question-input")
    expect(page.locator("#product-quantity")).to_have_value("1")
    page.locator("#quantity-plus").press("Enter")
    expect(page.locator("#product-quantity")).to_have_value("2")
    page.locator("#quantity-minus").press("Enter")
    expect(page.locator("#product-quantity")).to_have_value("1")
    page.locator("#quantity-minus").blur()
    screenshot("product")
    page.locator("#save-selection").click()
    opener = page.locator("#open-selection")
    opener.click()
    expect(page.locator("#saved-dialog")).to_be_visible()
    expect(page.locator("#saved-dialog .saved-footer")).to_be_visible()
    footer_tint = style(page, "#saved-dialog .saved-footer", "backgroundColor")
    assert style(page, "#saved-dialog .saved-head", "borderBottomWidth") == "2px"
    assert style(page, ".basket-total", "borderLeftWidth") == "1px"
    assert style(page, ".basket-total", "borderLeftStyle") == "dashed"
    assert contrast(style(page, ".basket-total strong", "color"), footer_tint) >= 4.5
    screenshot("basket")
    page.locator("#close-saved").click()
    expect(opener).to_be_focused()
    product_opener = page.locator("#view-saved-after-add")
    product_opener.click()
    page.keyboard.press("Escape")
    expect(product_opener).to_be_focused()

    page.goto(origin + "/compare?shop=%2F", wait_until="networkidle")
    example = page.locator(".pair-choice").first
    expect(example).to_be_visible()
    screenshot("compare-empty")
    example.press("Enter")
    expect(page.locator("#compare-count")).to_contain_text("已选 2")
    page.goto(origin + "/compare?" + urlencode({"sku": PAIR, "diff": 1}, doseq=True), wait_until="networkidle")
    expect(page.locator("#compare-count")).to_contain_text("已选 2")
    table_tint = style(page, ".compare-toolbar", "backgroundColor")
    assert contrast(style(page, ".compare-toolbar h2", "color"), table_tint) >= 4.5
    assert style(page, ".compare-main", "borderTopWidth") == "2px"
    assert style(page, ".compare-suggestions", "borderLeftWidth") == "0px"
    assert style(page, ".compare-toolbar", "borderBottomStyle") == "double"
    assert page.locator(".compare-heading").evaluate(
        "(element) => getComputedStyle(element, '::after').pointerEvents"
    ) == "none"
    label_color = style(page, ".compare-table tbody th", "color")
    label_paper = style(page, ".compare-table tbody th", "backgroundColor")
    assert contrast(label_color, label_paper) >= 4.5
    assert label_paper != style(page, ".compare-suggestions", "backgroundColor")
    if width <= 390:
        toolbar_y = [page.locator(selector).bounding_box()["y"] for selector in
                     ("#difference-label", "#clear-comparison", "#open-picker")]
        assert max(toolbar_y) - min(toolbar_y) <= 3, toolbar_y
    screenshot("compare")
    picker = page.locator("#open-picker")
    picker.press("Enter")
    expect(page.get_by_role("dialog", name="添加到对比")).to_be_visible()
    verify_control_edge(page, ".picker-header button")
    screenshot("compare-picker")
    page.keyboard.press("Escape")
    expect(picker).to_be_focused()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as browsers:
        for engine, width in ((browsers.webkit, 320), (browsers.chromium, 390), (browsers.firefox, 1440)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
                verify(page, args.origin.rstrip("/"), args.screenshots, width)
                print(f"{engine.name} {width}: contrast, section hierarchy, exact SKU, basket and compare focus", flush=True)
