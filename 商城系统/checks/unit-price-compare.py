"""Verify comparable package prices and preserve the active columns across navigation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright


EARL = "RETAIL-stashtea-41626834665541"
SPICE = "RETAIL-stashtea-17687341858885"
GREEN = "RETAIL-stashtea-18548741570629"
PENS = "RETAIL-pentel-45851876917295"
PASTELS = "RETAIL-pentel-45346443624495"
PUMPKIN = "RETAIL-stashtea-17617888903237"
RASPBERRY = "RETAIL-stashtea-18548811890757"
INDIAN_GREEN = "RETAIL-stashtea-17685085159493"


def verify(origin, engine, width, shots):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 860}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        unit_row = page.locator(".unit-price-row")
        single = page.locator(".single-unit-price")
        delta = page.locator("[data-price-delta]")
        def navigate(*skus):
            query = urlencode([("sku", sku) for sku in skus])
            with page.expect_response(lambda response: response.url.endswith("/compare-unit-prices")):
                page.goto(origin + "/compare?" + query)
        def prices(*values):
            expect(unit_row.get_by_role("rowheader")).to_contain_text("每个茶包均价")
            expect(unit_row.locator(".unit-price-value")).to_have_text(list(values))
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

        navigate(EARL)
        expect(single).to_contain_text("每个茶包均价¥0.38")
        expect(page.locator(".single-summary .compare-price")).to_have_text("整份价 ¥6.00")
        expect(single.get_by_text("最低", exact=False)).to_have_count(0)
        navigate(PUMPKIN, RASPBERRY)
        prices("¥2.33", "¥2.30")
        expect(delta.get_by_role("cell")).to_have_text(["整份最低", "+¥4.00"])
        expect(unit_row.get_by_role("cell").nth(0).locator(".price-rank-note")).to_have_count(0)
        expect(unit_row.get_by_role("cell").nth(1).locator(".price-rank-note")).to_have_text("均价最低")
        if shots:
            page.locator("#compare-table-scroll").evaluate("el => el.scrollIntoView({block:'start'})")
            page.screenshot(path=shots / f"price-reversal-{width}.png")
        page.locator("#differences-only").check()
        prices("¥2.33", "¥2.30")
        expect(unit_row.get_by_role("cell").nth(1)).to_contain_text("均价最低")
        navigate(GREEN, INDIAN_GREEN, PUMPKIN)
        prices("¥0.40", "¥0.40", "¥2.33")
        expect(delta.get_by_role("cell")).to_have_text(["整份并列最低", "整份并列最低", "+¥34.00"])
        expect(unit_row.locator(".price-rank-note")).to_have_text(["均价并列最低", "均价并列最低"])
        navigate(GREEN, INDIAN_GREEN)
        prices("¥0.40", "¥0.40")
        expect(unit_row.get_by_role("rowheader")).to_contain_text("按分同价")
        expect(unit_row.get_by_role("cell").get_by_text("最低", exact=False)).to_have_count(0)
        navigate(EARL, SPICE)
        prices("¥0.38", "¥0.67")
        expect(page.get_by_role("rowheader", name="整份价差")).to_be_visible()
        if shots:
            if width < 600:
                page.locator("#compare-table-scroll").evaluate("el => el.scrollIntoView({block:'start'})")
            page.screenshot(path=shots / f"unit-price-{width}.png")
        page.locator("#differences-only").check()
        prices("¥0.38", "¥0.67")
        page.locator("#differences-only").uncheck()
        page.get_by_role("button", name="更换商品：节日印式香料茶", exact=False).click()
        page.locator("#picker-query").fill("精选绿茶")
        item = page.locator(".picker-product").filter(has=page.get_by_role("heading", name="精选绿茶", exact=True))
        item.get_by_role("button", name="应用", exact=True).click()
        prices("¥0.38", "¥0.40")
        page.reload()
        prices("¥0.38", "¥0.40")
        navigate(EARL, GREEN, SPICE)
        prices("¥0.38", "¥0.40", "¥0.67")
        navigate(EARL, SPICE, PENS)
        prices("¥0.38", "¥0.67", "无可比资料")
        expect(unit_row.get_by_role("cell").nth(0)).to_contain_text("可比项最低")
        expect(unit_row.get_by_role("cell").nth(2).locator(".price-rank-note")).to_have_count(0)
        page.go_back()
        prices("¥0.38", "¥0.40", "¥0.67")
        page.go_forward()
        prices("¥0.38", "¥0.67", "无可比资料")
        navigate(EARL, PENS)
        expect(unit_row).to_have_count(0)
        navigate(PENS, PASTELS)
        expect(unit_row).to_have_count(0)
        for skus, label, expected in [
            (("SHOP-04-01-01", "SHOP-04-01-04"), "每100毫升均价", ["¥15.56", "¥11.20"]),
            (("RETAIL-rishi-48705297580282", "RETAIL-rishi-48705297613050"), "每100克均价", ["¥21.16", "¥84.66"])
        ]:
            navigate(*skus)
            expect(unit_row.get_by_role("rowheader")).to_contain_text(label)
            expect(unit_row.locator(".unit-price-value")).to_have_text(expected)

        if width == 390:
            # Two different unrounded prices both display as ¥0.07.
            def close_rates(route):
                route.fulfill(json={"unit":"个茶包", "items":{
                    EARL: {"pack_price_cents":600,"count":81,"scale":1,"average_cents":7},
                    SPICE: {"pack_price_cents":1200,"count":165,"scale":1,"average_cents":7}}})
            page.route("**/compare-unit-prices", close_rates)
            navigate(EARL, SPICE)
            prices("¥0.07", "¥0.07")
            expect(unit_row.get_by_role("rowheader")).to_contain_text("按分同价")
            expect(unit_row.get_by_role("cell").locator(".price-rank-note")).to_have_count(0)
            page.locator("#differences-only").check()
            expect(unit_row).to_have_count(0)
            page.unroute("**/compare-unit-prices", close_rates)
            # Delay a valid two-SKU result until a newer single selection is visible.
            delayed = []
            def postpone(route):
                if route.request.post_data_json["ids"] == [SPICE, EARL]:
                    delayed.append(route)
                else:
                    route.continue_()
            page.route("**/compare-unit-prices", postpone)
            page.goto(origin + "/compare?" + urlencode([("sku", SPICE), ("sku", EARL)]))
            page.get_by_role("button", name="移除：节日印式香料茶", exact=False).click()
            expect(single).to_contain_text("¥0.38")
            assert len(delayed) == 1
            previous = delayed[0].fetch()
            delayed[0].fulfill(response=previous)
            expect(single).to_contain_text("每个茶包均价¥0.38")
            expect(single.get_by_text("最低", exact=False)).to_have_count(0)
            expect(unit_row).to_have_count(0)
            expect(page.get_by_text("均价最低", exact=True)).to_have_count(0)
            page.unroute("**/compare-unit-prices", postpone)
            page.route("**/compare-unit-prices", lambda route: route.fulfill(status=503, body=""))
            navigate(EARL, SPICE)
            expect(page.locator(".compare-table thead .compare-price")).to_have_count(2)
            expect(unit_row).to_have_count(0)
            page.unroute("**/compare-unit-prices")
            # A departing WebKit document can refuse fetch before it returns a Promise.
            page.add_init_script("""{
              const fetchNormally = window.fetch.bind(window);
              window.fetch = (...args) => {
                if (args[0] === '/api/store/compare-unit-prices') {
                  window.fetch = fetchNormally;
                  window.unitPriceRequestRefused = true;
                  throw new TypeError('Document is unloading');
                }
                return fetchNormally(...args);
              };
            }""")
            page.goto(origin + "/compare?" + urlencode([("sku", EARL), ("sku", SPICE)]))
            page.wait_for_function("window.unitPriceRequestRefused === true")
            expect(page.locator(".compare-table thead .compare-price")).to_have_count(2)
            expect(unit_row).to_have_count(0)
            page.locator("#differences-only").check()
            expect(unit_row).to_be_visible()
        assert not errors, errors
        print(f"{engine} {width}: single, pairs, triple, partial coverage, replace, reload and history passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(verify, args.origin.rstrip("/"), engine, width, args.screenshots)
                   for engine, width in (("webkit", 320), ("chromium", 390), ("firefox", 1440))]
        for future in futures:
            future.result()
