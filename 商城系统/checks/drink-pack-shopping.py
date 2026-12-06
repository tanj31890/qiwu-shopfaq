"""Verify Rishi sparkling can packs through selection, consultation, proof and checkout handoff."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


SKU = "RETAIL-rishi-48776753348858"
SOURCE = "https://www.rishi-tea.com/products/elderberry-maqui-sparkling-botanicals"


def verify(origin, engine, width, screenshots):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(f"{origin}/#product/{SKU}")
        page.locator("#quantity-plus").click()
        expect(page.locator("#purchase-spec")).to_have_text("12 罐装")
        expect(page.locator("#purchase-count")).to_have_text("2 份 · 共 24 罐")
        expect(page.locator("#stock-line")).to_contain_text("份")
        page.locator("#ask-variant").click()

        for question in ("买两份多少钱？", "那三份呢？"):
            entry = page.locator("#product-question-input")
            entry.fill(question)
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as result:
                entry.press("Enter")
            assert result.value.ok
        buying = result.value.json()["buying"]
        assert buying["sku"] == SKU and buying["quote_quantity"] == 3
        expect(page.locator("#selected-scope")).to_contain_text("12 罐装 · 2 份 · 共 24 罐")
        expect(page.locator("#product-quantity")).to_have_value("2")
        expect(page.locator("#consult-buying-facts")).to_contain_text("3 份")
        page.locator("#selected-scope").evaluate("el=>el.scrollIntoView({block:'start'})")
        if screenshots:
            page.screenshot(path=screenshots / f"after-{width}.png")
        field = page.locator('#product-fields button[data-field="包装规格"]')
        with page.expect_response(lambda r: r.url.endswith("/api/store/proof")) as proof:
            field.click()
        assert proof.value.request.post_data_json["sku"] == SKU
        expect(page.locator(".proof-value")).to_have_text("12 罐装")
        expect(page.locator(".consult-pack-equation")).to_contain_text("合计 24 罐")
        source = page.locator(".proof-attribution a")
        expect(source).to_have_attribute("href", SOURCE)
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        if screenshots:
            page.locator(".consult-pack-total").evaluate("el=>el.scrollIntoView({block:'center'})")
            page.screenshot(path=screenshots / f"proof-{width}.png")
        page.locator("#buy-selected").click()
        page.wait_for_url("**/after-sales?checkout=1")
        checkout = page.evaluate("JSON.parse(sessionStorage.getItem('shopfaq:checkout:v1'))")
        assert checkout["lines"] == [{"sku": SKU, "quantity": 2}]
        assert checkout["returnTo"].endswith(f"#product/{SKU}?quantity=2")
        page.go_back()
        expect(page.locator("#purchase-count")).to_have_text("2 份 · 共 24 罐")
        entry = page.locator("#product-question-input")
        cases = (
            (SKU, "一份有几罐？", "包装规格", "12 罐装"),
            ("RETAIL-stashtea-17617888903237", "这款茶包的包装规格是多少？", "包装规格", "18 个茶包"),
            ("RETAIL-taylorstitch-42836033503309", "这款用的是什么面料？", "面料", None),
        )
        for sku, example, field_name, value in cases:
            page.evaluate("sku => location.hash = 'product/' + sku", sku)
            expect(entry).to_have_attribute("placeholder", example)
            if sku != SKU:
                expect(entry).to_have_value("尚未发送的问题")
            entry.fill(example)
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as result:
                entry.press("Enter")
            assert result.value.request.post_data_json["sku"] == sku
            response = result.value.json()
            assert response.get("recommendation", {}).get("fields") == [field_name], (sku, response)
            with page.expect_response(lambda r: r.url.endswith("/api/store/proof")) as result:
                page.locator(f'#product-fields button[data-field="{field_name}"]').click()
            assert result.value.json()["claim"]["status"] == "answered"
            if value:
                expect(page.locator(".proof-value")).to_have_text(value)
            expect(entry).to_have_value("")
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            if screenshots and sku == SKU:
                entry.evaluate("el=>el.scrollIntoView({block:'center'})")
                page.screenshot(path=screenshots / f"example-{width}.png")
            entry.fill("尚未发送的问题")
        page.evaluate("location.hash = 'product/RETAIL-kikkerland-50622179344441'")
        expect(entry).to_have_attribute("placeholder", "想了解这款商品的哪些信息？")
        expect(entry).to_have_value("尚未发送的问题")
        if width == 390:
            cases = page.evaluate("""async () => {
              const {sparklingCanPack} = await import('/store-locale.js');
              const rows = (await (await fetch('/api/store/catalogue')).json()).products
                .flatMap(product => product.variants);
              const matched = rows.filter(v => sparklingCanPack(v));
              const plausible = structuredClone(matched[0]);
              plausible.details['品牌'] = [{value:'其它品牌'}];
              const conflict = structuredClone(matched[0]);
              conflict.details['包装规格'].push({value:'6-Pack'});
              return [matched.map(v=>[v.attributes['包装规格'],sparklingCanPack(v).label]),
                sparklingCanPack(plausible), sparklingCanPack(conflict)];
            }""")
            assert set(tuple(item) for item in cases[0]) >= {("12 Pack", "12 罐装"), ("12-Pack", "12 罐装")}
            assert cases[1:] == [None, None]
        assert not errors, errors
        print(f"{width} {engine}: pack, quantities, quote, brand evidence and checkout handoff passed")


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
