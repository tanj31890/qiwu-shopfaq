"""Check source-backed art specifications through mobile shopping and comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright


WILDLIFE = "RETAIL-eeboo-45853849518278"
PENCILS = "RETAIL-eeboo-45853848371398"
SKETCHPAD = "RETAIL-threebythree-45481830777132"


def verify(origin, engine, width):
    with sync_playwright() as playwright, getattr(playwright, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 860}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("https://**/*", lambda route: route.abort())
        catalogue = page.request.get(origin + "/api/store/catalogue").json()["products"]
        specs = page.request.get(origin + "/store-art-supply-specs.json").json()
        by_sku = {variant["id"]: product for product in catalogue for variant in product["variants"]}
        for sku, field in [(WILDLIFE, "图案数量"), (PENCILS, "颜色数量"), (SKETCHPAD, "随附物品")]:
            product = by_sku[sku]
            facts = specs[product["source_url"]]
            page.goto(origin + "/#product/" + sku)
            expect(page.locator("#selected-title")).to_have_text(product["name"])
            for label, expected in facts.items():
                value = page.locator("#product-specs").get_by_text(label, exact=True).locator("xpath=following-sibling::dd[1]")
                expect(value).to_have_text(expected)
            expect(page.locator("#product-key-facts")).to_be_visible()
            control = page.locator("#product-fields").get_by_role("button", name=field, exact=True)
            if not control.is_visible():
                page.locator("#product-fields summary").click()
            with page.expect_response(lambda r: r.url.endswith("/api/store/proof")) as evidence:
                control.click()
            assert evidence.value.json()["claim"]["citations"] == [sku]
            expect(page.locator(".field-proof .proof-value")).to_have_text(facts[field])
            expect(page.locator(".field-proof a").first).to_have_attribute("href", product["source_url"])
            assert page.evaluate("document.documentElement.scrollWidth") == width

        page.go_back()
        expect(page.locator("#selected-title")).to_have_text(by_sku[PENCILS]["name"])
        expect(page.locator("#product-specs")).to_contain_text("24 色")
        page.go_forward()
        expect(page.locator("#selected-title")).to_have_text(by_sku[SKETCHPAD]["name"])
        expect(page.locator("#product-specs")).to_contain_text("550 张")
        if width == 390:
            art = [p for p in catalogue if p["source_url"] in specs]
            assert len(art) == len(specs)
            for product in art:
                page.goto(origin + "/#product/" + product["variants"][0]["id"])
                expect(page.locator("#selected-title")).to_have_text(product["name"])
                rows = page.locator("#product-specs").evaluate(
                    "list => Object.fromEntries([...list.querySelectorAll('dt')].map(dt => [dt.innerText, dt.nextElementSibling.innerText]))")
                for field, expected in specs[product["source_url"]].items():
                    assert rows[field] == expected, (product["name"], field, rows.get(field), expected)
            print(f"{len(art)} product pages checked against every published art specification")
        for query, present, sku in [("12支 24色", True, PENCILS), ("24支", False, PENCILS),
                                    ("16幅", True, WILDLIFE), ("550张", True, SKETCHPAD)]:
            page.goto(origin + "/?" + urlencode({"category":"绘画文具", "q":query}))
            expect(page.locator("#store-query")).to_have_value(query)
            entry = page.locator("#store-list .store-item").filter(has_text=by_sku[sku]["name"])
            expect(entry).to_have_count(int(present))

        page.goto(origin + "/compare?" + urlencode([("sku", PENCILS), ("sku", SKETCHPAD)]))
        table = page.get_by_role("table", name="所选规格对照")
        for field in ("每份笔支数", "颜色数量", "纸张数量"):
            row = table.get_by_role("row").filter(has=page.get_by_role("rowheader", name=field, exact=True))
            for index, sku in enumerate([PENCILS, SKETCHPAD]):
                expected = specs[by_sku[sku]["source_url"]].get(field, "资料未列明")
                expect(row.get_by_role("cell").nth(index)).to_contain_text(expected)
        assert page.evaluate("document.documentElement.scrollWidth") == width
        assert not errors, errors
        print(f"{engine} {width}px: art search, product specifications, SKU source and comparison passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=3) as pool:
        checks = [pool.submit(verify, args.origin.rstrip("/"), engine, width)
                  for engine, width in (("webkit",320), ("chromium",390), ("firefox",1440))]
        for check in checks:
            check.result()
