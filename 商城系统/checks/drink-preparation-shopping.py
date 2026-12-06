"""Check the brand-backed brewing shortcut, including drafts, exact selection and citation URL."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


CONCENTRATE = "RETAIL-rishi-45504214728954"
OTHER_PACK = "RETAIL-rishi-44398246035706"
LOOSE = "RETAIL-stashtea-11316160323"
MINT = "RETAIL-stashtea-2947181576216"
SPARKLING = "RETAIL-rishi-48776753348858"


def verify(origin, engine, width, shots):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(origin + "/#product/" + CONCENTRATE)
        page.locator("#quantity-plus").click()
        page.locator("#ask-variant").click()
        quantity = page.locator("#product-quantity")
        entry = page.locator("#product-question-input")
        shortcut = page.locator("#preparation-question")
        status = page.locator("#product-status")
        expect(shortcut).to_have_text("这款怎么冲调？")
        expect(shortcut).to_be_visible()
        entry.fill("稍后还要问库存")

        def ask_shortcut(sku, expected, output=None):
            source = page.locator("#product-source").get_attribute("href")
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as pending:
                shortcut.click()
            sent = pending.value.request.post_data_json
            assert (sent["sku"], sent["quantity"]) == (sku, int(quantity.input_value()))
            assert pending.value.ok and pending.value.json().get("brand_reference"), pending.value.json()
            expect(status).to_contain_text(expected)
            link = status.get_by_role("link")
            expect(link).to_have_attribute("href", source)
            # Exercise the outbound click without depending on availability of the retailer website.
            page.context.route(source + "*", lambda route: route.fulfill(body="Brand page", content_type="text/html"))
            with page.expect_popup() as new_tab:
                link.click()
            new_tab.value.wait_for_url(source)
            new_tab.value.close()
            expect(entry).to_have_value("稍后还要问库存")
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            if shots and output:
                page.locator("#preparation-question").evaluate("el=>el.scrollIntoView({block:'center'})")
                page.screenshot(path=shots / f"{output}-{width}.png", animations="disabled")

        ask_shortcut(CONCENTRATE, "牛奶", "concentrate")
        expect(status).to_contain_text("1:1")
        expect(quantity).to_have_value("2")
        page.locator('button[data-axis="包装规格"][data-value="12-Pack"]').click()
        expect(shortcut).to_have_text("这款怎么冲调？")
        ask_shortcut(OTHER_PACK, "牛奶")
        expect(quantity).to_have_value("2")
        for sku in (LOOSE, MINT):
            page.evaluate("sku=>location.hash='product/'+sku", sku)
            expect(shortcut).to_have_text("这款茶怎么冲泡？")
            ask_shortcut(sku, "分钟", "loose" if sku == LOOSE else None)
        page.evaluate("sku=>location.hash='product/'+sku", SPARKLING)
        expect(shortcut).to_be_hidden()
        expect(entry).to_have_value("稍后还要问库存")
        expect(status).to_be_empty()
        assert not errors, errors
        print(f"{engine} {width}: brewing and mixing, size change, preserved draft, source and fallback passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(verify, args.origin.rstrip("/"), engine, width, args.screenshots)
                for engine, width in (("webkit", 320), ("chromium", 390), ("firefox", 1440))]
        for job in jobs:
            job.result()
