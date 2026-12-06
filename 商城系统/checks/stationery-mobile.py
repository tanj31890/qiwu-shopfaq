"""Verify a quantity follow-up and a product change through the mobile storefront."""

import argparse
import re

from playwright.sync_api import expect, sync_playwright


def ask(page, sku, question, previous, expected):
    field = page.locator("#product-question-input")
    field.fill(question)
    with page.expect_response(lambda r: r.url.endswith("/api/store/consult"), timeout=60000) as call:
        field.press("Enter")
    request = call.value.request.post_data_json
    assert request["sku"] == sku and request["history"] == previous, request
    expect(page.locator("#product-status")).to_contain_text(expected, timeout=60000)
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")


def verify(engine, width, origin):
    with sync_playwright() as playwright, getattr(playwright, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        cases = (
            ("RETAIL-pentel-45346444083247", "一包有多少根铅芯？", r"36\s*根", "那两包呢？", r"72\s*根"),
            ("RETAIL-eeboo-45853848371398", "一盒有多少种颜色？", r"24\s*色", "那两盒呢？", r"24\s*色"),
        )
        for sku, question, answer, followup, total in cases:
            page.goto(origin + "/#product/" + sku)
            page.locator("#ask-variant").click()
            expect(page.locator("#product-question-input")).to_be_focused()
            ask(page, sku, question, [], re.compile(answer))
            ask(page, sku, followup, [question], re.compile(total))
            if sku.startswith("RETAIL-eeboo"):
                expect(page.locator("#product-status")).not_to_contain_text(re.compile(r"48\s*色|72\s*根"))
        print(f"{engine} {width}px: two conversations, two quantity follow-ups and a clean product switch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    for browser, width in (("webkit", 320), ("chromium", 390)):
        verify(browser, width, args.origin.rstrip("/"))
