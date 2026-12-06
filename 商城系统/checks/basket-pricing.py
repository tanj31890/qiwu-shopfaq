"""Regression for basket selection, quantity math, and subtotal announcements."""
import argparse
from playwright.sync_api import expect, sync_playwright

BUNDLE = "RETAIL-eaglecreek-48360523399305"


def verify(origin, width=390):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 850})
        page.goto(f"{origin}/#product/{BUNDLE}?quantity=2")
        page.locator("#save-selection").click()
        page.locator("#open-selection").click()
        basket = page.locator("#saved-dialog")
        line = basket.locator(f'[data-line="{BUNDLE}"]')
        expect(line.locator(".saved-price span")).to_have_text("每份 ¥86.00 × 2")
        expect(line.locator(".basket-line-total")).to_have_text("小计 ¥172.00")
        expect(basket.locator(".basket-total")).to_contain_text("合计 ¥172.00")
        line.locator('[data-quantity="plus"]').click()
        expect(line.locator(".saved-price span")).to_have_text("每份 ¥86.00 × 3")
        expect(basket.locator(".basket-total")).to_contain_text("合计 ¥258.00")
        line.locator('[data-checkout]').uncheck()
        expect(basket.locator("#saved-checkout-error")).to_have_text("请勾选至少一个可下单的规格。")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    verify(parser.parse_args().origin.rstrip("/"))
    print("basket pricing selection regression passed")
