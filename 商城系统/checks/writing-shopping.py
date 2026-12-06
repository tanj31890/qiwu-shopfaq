"""Exercise source-backed writing supplies through search, detail, proof and comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright


BLACKWING = "RETAIL-blackwing-53865504506228"
RED_LEAD = "RETAIL-pentel-45346444083247"
ERASERS = "RETAIL-pentel-45346439036975"
RSVP = "RETAIL-pentel-45851876917295"
PENCILS = "RETAIL-pentel-45346442969135"
PROOFS = {
    BLACKWING: ("原装替芯型号", "Schmidt P8127"),
    RED_LEAD: ("每份铅芯数", "36 根"),
    ERASERS: ("适配范围", "Pentel Twist-Erase 系列自动铅笔"),
    RSVP: ("适配替芯型号", "Pentel BKL10-C（蓝色，1.0 mm）"),
    PENCILS: ("铅芯直径", "0.7 mm"),
}


def verify(origin, engine, width, screenshots):
    with sync_playwright() as playwright, getattr(playwright, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 860}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("https://**/*", lambda route: route.abort())
        sheet = page.request.get(origin + "/store-writing-supply-specs.json").json()
        catalogue = page.request.get(origin + "/api/store/catalogue").json()["products"]
        products = {v["id"]: p for p in catalogue for v in p["variants"] if v["id"] in PROOFS}
        assert len(products) == len(sheet) == len(PROOFS)
        for sku, (field, expected) in PROOFS.items():
            product = products[sku]
            page.goto(origin + "/#product/" + sku)
            expect(page.locator("#selected-title")).to_have_text(product["name"])
            facts = sheet[product["source_url"]]
            assert facts[field] == expected
            for key, value in facts.items():
                term = page.locator("#product-specs").get_by_text(key, exact=True)
                expect(term.locator("xpath=following-sibling::dd[1]")).to_have_text(value)
            control = page.locator("#product-fields").get_by_role("button", name=field, exact=True)
            if not control.is_visible():
                page.locator("#product-fields summary").click()
            with page.expect_response(lambda response: response.url.endswith("/api/store/proof")) as proof:
                control.click()
            assert proof.value.json()["claim"]["citations"] == [sku]
            expect(page.locator(".field-proof .proof-value")).to_have_text(expected)
            expect(page.locator(".field-proof a").first).to_have_attribute("href", product["source_url"])
            assert page.evaluate("document.documentElement.scrollWidth") == width
        page.go_back()
        expect(page.locator("#selected-title")).to_have_text(products[RSVP]["name"])
        expect(page.locator("#product-key-facts")).to_contain_text("BKL10-C")

        for text, sku, matches in [("P8127", BLACKWING, True), ("BKL10-C", RSVP, True),
                                   ("Twist-Erase", ERASERS, True), ("0.5毫米", RED_LEAD, True),
                                   ("5毫米", RED_LEAD, False)]:
            page.goto(origin + "/?" + urlencode({"category": "书写文具", "q": text}))
            expect(page.locator("#store-query")).to_have_value(text)
            found = page.locator("#store-list .store-item").filter(has_text=products[sku]["name"])
            expect(found).to_have_count(int(matches))

        page.goto(origin + "/compare?" + urlencode({"sku": RED_LEAD}))
        single = page.locator(".compare-single")
        for field in ["每管铅芯数", "每份管数", "每份铅芯数"]:
            value = single.locator("dt").filter(has_text=field).locator("xpath=following-sibling::dd[1]")
            expect(value).to_have_text(sheet[products[RED_LEAD]["source_url"]][field])
        if screenshots:
            single.scroll_into_view_if_needed()
            page.screenshot(path=screenshots / f"writing-single-{width}.png")

        pair = [BLACKWING, RSVP]
        page.goto(origin + "/compare?" + urlencode([("sku", sku) for sku in pair]))
        table = page.get_by_role("table", name="所选规格对照")
        for field in ("笔尖规格", "原装替芯型号", "适配替芯型号", "墨水颜色"):
            row = table.get_by_role("row").filter(has=page.get_by_role("rowheader", name=field, exact=True))
            for index, sku in enumerate(pair):
                expected = sheet[products[sku]["source_url"]].get(field, "资料未列明")
                expect(row.get_by_role("cell").nth(index)).to_contain_text(expected)
        assert page.evaluate("document.documentElement.scrollWidth") == width
        assert not errors, errors
        print(f"{engine} {width}: all five product sheets, proofs, search and comparisons passed")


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
