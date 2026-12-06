import argparse
import json
from math import ceil
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def check(origin, key, products, engine, width):
    product, offer, code = next(
        (product, offer, fact["value"])
        for product in products
        if product["brand"] and product["category"] != "药品标签"
        for offer in product["variants"][1:]
        for fact in offer["details"].get("品牌货号", [])
        if fact["value"] and product.get("detail_images", {}).get(offer["image"])
    )
    product_link = "/#product/" + quote(offer["id"], safe="")
    with engine.launch() as browser:
        context = browser.new_context(viewport={"width": width, "height": 850})
        context.route("https://**/*", lambda route: route.abort())
        page = context.new_page()
        errors = []
        requests = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: requests.append(request.url))
        page.goto(origin + "/operator")
        page.wait_for_load_state("networkidle")
        page.locator("#operator-key").fill(key)
        page.get_by_role("button", name="登录管理员").click()
        catalog = page.get_by_role("tab", name="商品目录")
        expect(catalog).to_be_visible()
        assert origin + "/api/store/catalogue" not in requests
        panel = page.locator("#operator-catalog")

        # Simulate an unavailable catalogue on first access, then retry normally.
        page.route("**/api/store/catalogue", lambda route: route.fulfill(status=503), times=1)
        catalog.click()
        expect(panel.get_by_role("alert")).to_contain_text("商品目录加载失败")
        panel.get_by_role("button", name="刷新目录").click()
        expect(panel.get_by_role("status")).to_contain_text(f"共 {len(products)} 件商品")
        expect(panel.locator("details")).to_have_count(24)
        expect(panel.locator(".operator-catalog-offer")).to_have_count(0)
        panel.get_by_role("button", name="下一页").click()
        expect(panel.get_by_role("status")).to_contain_text("第 25–48 件")
        last = ceil(len(products) / 24)
        page_number = panel.get_by_role("textbox", name="页码")
        expect(page_number).to_have_value("2")
        jump = panel.locator(".operator-catalog-jump")
        assert jump.evaluate("(e) => getComputedStyle(e).display") == "flex"
        assert panel.locator(".operator-catalog-product").first.evaluate(
            "(e) => getComputedStyle(e).backgroundColor === 'rgb(250, 247, 252)'"
        )
        for invalid in ("0", str(last + 1), "3.5"):
            page_number.fill(invalid)
            panel.get_by_role("button", name="跳转").click()
            expect(panel.get_by_role("alert")).to_contain_text(f"请输入 1 至 {last}")
            expect(panel.get_by_role("status")).to_contain_text("第 25–48 件")
        page_number.fill(str(last))
        page_number.press("Enter")
        expect(panel.get_by_role("button", name="下一页")).to_be_disabled()
        expect(panel.locator("details")).to_have_count(len(products) - (last - 1) * 24)
        page_number.fill("１")
        panel.get_by_role("button", name="跳转").click()
        expect(panel.get_by_role("button", name="上一页")).to_be_disabled()
        expect(panel.get_by_role("status")).to_contain_text("第 1–24 件")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        query = panel.get_by_role("searchbox")

        query.fill("xNoShopFAQProductMatchesx")
        expect(panel.get_by_role("status")).to_contain_text("没有匹配")
        expect(page_number).to_be_hidden()
        query.fill(product["brand"].lower())
        expect(panel.locator("details").first).to_be_visible()
        expect(panel.locator("details").first).to_contain_text(product["brand"])
        query.fill(product["name"])
        expect(panel.get_by_text(product["name"], exact=True).first).to_be_visible()
        query.fill(code.lower())
        name_match = panel.locator("summary").filter(has_text=product["name"]).first
        name_match.click()
        expect(panel.get_by_text("品牌货号 " + code, exact=True).first).to_be_visible()

        query.fill(offer["id"].lower())
        row = name_match.locator("..")
        image_url = origin + product["detail_images"][offer["image"]]
        expect(name_match.locator("img")).to_have_attribute("src", image_url)
        expect(name_match).to_contain_text("展开")
        name_match.click()
        expect(row.locator("summary")).to_contain_text("收起规格")
        exact = panel.get_by_role("link", name=f'在商城查看 {offer["id"]}（新标签页）', exact=True)
        expect(exact.locator("..").locator("img")).to_have_attribute("src", image_url)
        expect(exact).to_have_attribute("href", product_link)
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        with page.expect_popup() as popup:
            exact.click()
        detail = popup.value
        expect(detail.locator("#selected-title")).to_have_text(product["name"])
        expect(detail.locator("#exact-variant")).to_have_value(offer["id"])
        expect(detail.locator("#product-photo img")).to_have_js_property("currentSrc", image_url)
        assert detail.evaluate("window.opener === null")
        detail.close()

        page.get_by_role("tab", name="客服工单").click()
        expect(panel).to_be_hidden()
        catalog.click()
        expect(query).to_have_value(offer["id"].lower())
        expect(exact).to_be_visible()
        assert requests.count(origin + "/api/store/catalogue") == 2
        page.get_by_role("button", name="退出管理员").click()
        expect(panel).to_be_hidden()
        expect(panel.locator("#operator-catalog-content")).to_be_empty()
        assert not errors, errors
        print(f"{engine.name} {width}: {len(products)} products, exact SKU {offer['id']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument("key_file", type=Path)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=30) as response:
        products = json.load(response)["products"]
    with sync_playwright() as playwright:
        for engine, width in [(playwright.webkit, 320), (playwright.firefox, 1440)]:
            check(origin, args.key_file.read_text(encoding="utf-8").strip(), products, engine, width)
