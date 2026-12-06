"""Verify detail combination lookup, stock filtering and focus in the shared picker."""
import argparse
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


SHOE = "RETAIL-tenlittle-52055122674033"
SHOE_4_5 = "RETAIL-tenlittle-52055122706801"
SOLD_OUT = "RETAIL-super7-42942399217797"


def verify(page, base, snapshots=None):
    picker = page.get_by_role("dialog", name="选择完整规格")
    search = picker.get_by_role("searchbox")
    entries = picker.locator("button[data-value]")
    status = picker.get_by_role("status")
    stock = picker.get_by_role("checkbox", name="仅看有货")
    select = page.locator("#exact-variant")
    summary = page.locator("#variant-combinations summary")
    consult_switch = page.locator("#consult-change-variant")

    page.goto(f"{base}/#product/{SHOE}", wait_until="networkidle")
    expect(select).to_have_value(SHOE)
    assert summary.bounding_box()["y"] < page.locator("#variant-options").bounding_box()["y"]
    summary.click()
    select.press("Enter")
    expect(picker).to_be_visible()
    expect(status).to_have_text("250 种规格")
    expect(entries).to_have_count(30)
    if snapshots:
        page.screenshot(path=snapshots / f"{page.viewport_size['width']}-variant-picker.png")

    search.fill("ｅｏｓ－ｍｂｒ－０４５")
    expect(entries).to_have_count(1)
    expect(entries.first).to_have_attribute("data-value", SHOE_4_5)
    search.fill("４．５ 摩卡")
    expect(entries).to_have_count(1)
    expect(entries.first).to_have_attribute("data-value", SHOE_4_5)
    search.press("ArrowDown")
    expect(entries.first).to_be_focused()
    entries.first.press("Enter")
    expect(picker).to_be_hidden()
    expect(select).to_be_focused()
    expect(select).to_have_value(SHOE_4_5)
    expect(page).to_have_url(re.compile(r"#product/" + SHOE_4_5 + "$"))
    expect(page.locator('#variant-options button[data-value="4.5"]')).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

    page.goto(f"{base}/#product/{SOLD_OUT}", wait_until="networkidle")
    expect(select).to_have_value(SOLD_OUT)
    consult_switch.click()
    expect(picker).to_be_visible()
    expect(status).to_have_text("216 种规格")
    search.fill(SOLD_OUT)
    expect(entries).to_have_count(1)
    expect(entries.first).to_have_attribute("aria-pressed", "true")
    expect(entries.first).to_contain_text("暂缺")
    stock.check()
    expect(entries).to_have_count(0)
    expect(status).to_have_text("没有符合的选项。")
    search.fill("")
    expect(status).not_to_have_text("216 种规格")
    assert entries.count() > 0
    expect(picker.locator('.choice-availability[data-available="false"]')).to_have_count(0)
    page.keyboard.press("Escape")
    expect(consult_switch).to_be_focused()
    expect(select).to_have_value(SOLD_OUT)

    consult_switch.click()
    expect(stock).not_to_be_checked()
    expect(status).to_have_text("216 种规格")
    picker.get_by_role("button", name="显示更多").click()
    expect(entries).to_have_count(60)
    expect(entries.nth(30)).to_be_focused()
    page.keyboard.press("Escape")
    expect(consult_switch).to_be_focused()
    print(page.context.browser.browser_type.name, page.viewport_size["width"],
          "250-variant entry, unordered lookup, exact SKU, stock filter, pagination and focus", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--snapshots", type=Path)
    args = parser.parse_args()
    if args.snapshots:
        args.snapshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        for engine, width, height in ((playwright.webkit, 320, 720), (playwright.firefox, 1440, 900)):
            browser = engine.launch()
            try:
                verify(browser.new_page(viewport={"width": width, "height": height},
                                        has_touch=width < 500, reduced_motion="reduce"),
                       args.base.rstrip("/"), args.snapshots)
            finally:
                browser.close()
