"""Verify current brand links and exact archived product records through shopping and comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


ARCHIVED = {
    "RETAIL-kleankanteen-54303866159476": "1011834",
    "RETAIL-kleankanteen-54611525239156": "1012184",
    "RETAIL-kleankanteen-56161702969716": "1012257",
}
LIVE_SKU = "RETAIL-kleankanteen-57050921402740"
LIVE_URL = "https://www.kleankanteen.com/products/insulated-water-bottle-16oz-rise-classic-flip-seal-sport-cap-with-straw"


def verify(origin, engine, width, shots):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        first = next(iter(ARCHIVED))
        archived = page.locator("#archived-source-note")
        source = page.locator("#product-source")
        for sku, manufacturer_id in ARCHIVED.items():
            page.goto(f"{origin}/#product/{sku}")
            expect(archived).to_be_visible()
            expect(source).to_be_hidden()
            assert not source.get_attribute("href")
            expect(page.locator("#product-specs")).to_contain_text(manufacturer_id)
            expect(page.locator("#product-origin")).to_have_text("商城留存资料")
            page.locator("#ask-variant").click()
            with page.expect_response(lambda r: r.url.endswith("/api/store/proof")) as proof:
                page.locator('#product-fields [data-field="品牌货号"]').click()
            assert proof.value.request.post_data_json["sku"] == sku
            expect(page.locator(".proof-value")).to_have_text(manufacturer_id)
            ref = page.locator(".proof-attribution a")
            expect(ref).to_have_text("商城留存资料")
            assert ref.get_attribute("href").endswith(f"#product/{sku}?section=description")
        page.goto(f"{origin}/#product/{first}?quantity=2")
        page.locator("#ask-variant").click()
        entry = page.locator("#product-question-input")
        entry.fill("这只多少钱？这壶容量是多少？")
        with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as answer:
            entry.press("Enter")
        assert answer.value.json().get("buying", {}).get("unit_price_cents")
        part = page.locator(".consult-question-part")
        part.locator('button[data-field="容量"]').click()
        claim = part.locator(".proof-attribution a")
        expect(claim).to_have_text("商城留存资料")
        expect(part.locator(".proof-value")).to_contain_text("20")
        entry.fill("稍后想问库存")
        if shots:
            claim.evaluate("el=>el.scrollIntoView({block:'center'})")
            page.screenshot(path=shots / f"proof-{width}.png")
        assert "quantity=2" in claim.get_attribute("href")
        claim.click()
        expect(page.locator("#description-title")).to_be_focused()
        expect(entry).to_have_value("稍后想问库存")
        expect(page.locator("#product-quantity")).to_have_value("2")
        expect(archived).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth===innerWidth")
        if shots:
            archived.evaluate("el=>el.scrollIntoView({block:'center'})")
            page.screenshot(path=shots / f"detail-{width}.png")

        page.goto(f"{origin}/compare?sku={first}&sku={LIVE_SKU}")
        row = page.locator("tr").filter(has_text="资料来源")
        retained = row.get_by_role("link", name="商城留存资料")
        official = row.get_by_role("link", name="品牌商品资料")
        expect(official).to_have_attribute("href", LIVE_URL)
        if shots:
            row.evaluate("el=>el.scrollIntoView({block:'center'})")
            page.screenshot(path=shots / f"compare-{width}.png")
        retained.click()
        expect(page.locator("#description-title")).to_be_focused()
        expect(archived).to_be_visible()
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku", first)
        expect(page.locator("#product-specs")).to_contain_text(ARCHIVED[first])
        page.go_back()
        expect(row.get_by_role("link",name="商城留存资料")).to_be_visible()
        page.goto(f"{origin}/#product/{LIVE_SKU}")
        expect(source).to_be_visible()
        expect(source).to_have_attribute("href", LIVE_URL)
        expect(archived).to_be_hidden()
        expect(page.locator("#product-origin")).to_have_text("品牌资料")
        assert not errors, errors
        print(engine, width, "verified three archived IDs, mixed questions, retained quantity/draft and live sibling source")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshots", type=Path)
    opts = parser.parse_args()
    if opts.screenshots:
        opts.screenshots.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(verify, opts.origin.rstrip("/"), engine, width, opts.screenshots)
                for engine, width in (("webkit", 320), ("chromium", 390), ("firefox", 1440))]
        for job in jobs:
            job.result()
