"""Verify a complaint links to the selected product's published packing list."""

import argparse
from pathlib import Path
from playwright.sync_api import expect, sync_playwright


def check(origin, output):
    cases = [("RETAIL-kikkerland-44878903476281", "随附物品", "11 个绘图齿轮"),
             ("RETAIL-eaglecreek-48360523399305", "内含物品", "S 号、M 号各 1 个"),
             ("SHOP-04-01-01", None, None)]
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        page = browser.new_page(viewport={"width":390, "height":844}, reduced_motion="reduce")
        for sku, field, value in cases:
            page.goto(origin + "/#product/" + sku)
            page.locator("#ask-variant").click()
            entry = page.locator("#product-question-input")
            entry.fill("我刚收到这套，少了一件，怎么登记？")
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as received:
                entry.press("Enter")
            result = received.value.json()
            assert result.get("after_sales_service") == "shortage"
            link = page.locator("#question-order-link")
            expect(link).to_be_visible()
            assert "sku=" + sku in link.get_attribute("href")
            if not field:
                assert "商品清单列明" not in result["after_sales_hint"] and not result.get("recommendation")
                continue
            expect(page.locator("#product-status")).to_contain_text(value)
            assert result["recommendation"]["fields"] == [field]
            button = page.get_by_role("region", name="商品咨询").get_by_role("button", name=field, exact=True)
            with page.expect_response(lambda r: r.url.endswith("/api/store/proof")) as opened:
                button.click()
            assert opened.value.json()["claim"]["citations"] == [sku]
            expect(page.locator(".field-proof").first).to_contain_text(value)
            if output and sku == cases[0][0]:
                page.locator("#consult-question-record").evaluate("el => el.scrollIntoView({block:'start'})")
                page.screenshot(path=output, animations="disabled")
        print("Two itemised packing lists and their exact-SKU proofs verified; unlisted contents remained unspecified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    check(args.origin.rstrip("/"),args.screenshot)
