"""Check that the product guide shortcut uses the current item, evidence and draft."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


MARKER = "RETAIL-kikkerland-44878903509049"
PENCIL = "RETAIL-eeboo-45853851091142"
GOLD = "RETAIL-kleankanteen-56694667346292"
PLAIN = "RETAIL-kleankanteen-52346350272884"
BAMBOO = "RETAIL-kleankanteen-52347082277236"
OTHER_LID = "RETAIL-kleankanteen-54303866159476"
CHUG = "RETAIL-kleankanteen-54964642677108"
SNOW = "RETAIL-kleankanteen-56565943697780"
PINT = "RETAIL-kleankanteen-56275331481972"
SPORT = "RETAIL-kleankanteen-54835060474228"
MISSING_COLOUR = "RETAIL-kleankanteen-57050921402740"
TEA = "RETAIL-rishi-45504214728954"
ARCH_URL = "https://www.kleankanteen.com/products/classic-arch-loop-cap"
BAMBOO_URL = "https://www.kleankanteen.com/pages/care-use"
CHUG_URL = "https://www.kleankanteen.com/products/tkwide-chug-cap"
SPORT_URL = "https://www.kleankanteen.com/products/classic-flip-seal-sport-cap-with-straw"
FAQ_URL = "https://www.kleankanteen.com/pages/faq"


def verify(origin, engine, width, screenshots):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(origin + "/#product/" + GOLD)
        shortcut = page.locator("#preparation-question")
        entry = page.locator("#product-question-input")
        qty = page.locator("#product-quantity")
        status = page.locator("#product-status")
        page.locator("#quantity-plus").click()
        page.locator("#ask-variant").click()
        entry.fill("稍后要查库存")
        expected = [
            (GOLD, "瓶身和杯盖怎么洗？", ("手洗", "洗碗机"), ARCH_URL),
            (BAMBOO, "瓶身和杯盖怎么洗？", ("手洗", "擦干"), BAMBOO_URL),
            (PLAIN, "瓶身和杯盖怎么洗？", ("洗碗机",), ARCH_URL),
            (CHUG, "瓶身和杯盖怎么洗？", ("上层",), CHUG_URL),
            (SNOW, "杯身怎么清洗？", ("手洗",), None),
            (PINT, "杯身怎么清洗？", ("洗",), None),
            (MARKER, "这款画材怎么用？", ("马克笔", "堆叠"), None),
            (PENCIL, "这款画材怎么用？", ("加水",), None),
            (TEA, "这款怎么冲调？", ("1:1",), None),
            (SPORT, "瓶身和杯盖怎么洗？", ("洗",), SPORT_URL),
        ]
        for sku, label, facts, cap_url in expected:
            if sku != GOLD:
                page.evaluate("sku=>location.hash='product/'+sku", sku)
            expect(page.locator("#selected-scope")).to_have_attribute("data-sku", sku)
            expect(shortcut).to_have_text(label)
            expect(page.get_by_role("button", name=label, exact=True)).to_have_count(1)
            quantity = qty.input_value()
            product_source = page.locator("#product-source").get_attribute("href")
            if sku == PLAIN and width == 390:
                checks = page.evaluate("""async ([url,id]) => {
                  const {productGuideQuestion,bottleCareSources} = await import('/store-taxonomy.js');
                  const product = {source_url:url};
                  return [productGuideQuestion(product,{id:'unknown'}),
                    bottleCareSources(product,{id},{bottle_care_cap:'bamboo'}),
                    bottleCareSources(product,{id:'unknown'},{bottle_care_cap:'arch',bottle_care_faq:true})];
                }""", [product_source, sku])
                assert checks == ["", None, None]
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as pending:
                shortcut.click()
            assert pending.value.request.post_data_json["sku"] == sku
            expect(entry).to_have_value("稍后要查库存")
            expect(qty).to_have_value(quantity)
            for fact in facts:
                expect(status).to_contain_text(fact)
            links = status.get_by_role("link")
            expected_sources = [product_source] + ([cap_url] if cap_url else [])
            if sku in (GOLD, PLAIN, CHUG, SNOW, PINT, SPORT):
                expected_sources.append(FAQ_URL)
            expect(links).to_have_count(len(expected_sources))
            for index, target in enumerate(expected_sources):
                link = links.nth(index)
                expect(link).to_have_attribute("href", target)
                page.context.route(target + "*", lambda route: route.fulfill(body="Source", content_type="text/html"))
                with page.expect_popup() as popup:
                    link.click()
                popup.value.wait_for_url(target)
                popup.value.close()
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            if sku == PINT:
                expect(status).not_to_contain_text("原配")
            if screenshots and sku in (CHUG, SNOW, PINT):
                shortcut.evaluate("el=>el.scrollIntoView({block:'center'})")
                page.screenshot(path=screenshots / f"{sku.split('-')[-1]}-{width}.png")
        page.locator('button[data-value="Pink Lemonade Kaleidoscope"]').click()
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku", MISSING_COLOUR)
        expect(shortcut).to_be_hidden()
        expect(status).to_be_empty()
        expect(page.locator(".consult-care-sources a")).to_have_count(0)
        page.locator('button[data-value="Cayenne Kaleidoscope"]').click()
        expect(shortcut).to_have_text("瓶身和杯盖怎么洗？")
        if width == 390:
            distribution = page.evaluate("""async () => {
                const {productGuideQuestion} = await import('/store-taxonomy.js');
                const {products} = await (await fetch('/api/store/catalogue')).json();
                const counts = {};
                for (const product of products) for (const variant of product.variants) {
                  if (!variant.id.startsWith('RETAIL-kleankanteen-')) continue;
                  const label = productGuideQuestion(product,variant) || 'none';
                  counts[label] = (counts[label] || 0) + 1;
                }
                return counts;
            }""")
            assert distribution == {"瓶身和杯盖怎么洗？":157,"杯身和杯盖怎么洗？":18,"杯身怎么清洗？":54,"none":4}, distribution
        page.evaluate("sku=>location.hash='product/'+sku", OTHER_LID)
        expect(shortcut).to_be_hidden()
        expect(status).to_be_empty()
        expect(entry).to_have_value("稍后要查库存")
        page.evaluate("sku=>location.hash='product/'+sku", GOLD)
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku", GOLD)
        entry.fill("这只多少钱？杯身和原配盖子都能放洗碗机吗？")
        with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as mixed:
            entry.press("Enter")
        assert mixed.value.json().get("buying", {}).get("unit_price_cents")
        sources = page.locator(".consult-question-part .consult-care-sources")
        expect(sources).to_have_count(1)
        expect(sources.get_by_role("link",name="杯盖护理说明")).to_have_attribute("href", ARCH_URL)
        expect(sources.get_by_role("link",name="品牌护理问答")).to_have_attribute("href", FAQ_URL)
        expect(status.locator(".consult-care-sources")).to_have_count(0)
        assert not errors, errors
        print(engine, width, "verified selected item, product and cap sources, tea, draft and quantity")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(verify, args.origin.rstrip("/"), engine, width, args.screenshots)
                for engine, width in (("webkit", 320), ("chromium", 390), ("firefox", 1440))]
        for job in jobs:
            job.result()
