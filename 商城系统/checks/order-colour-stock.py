"""Keep an ordered item, an explicitly named colour and the current selection distinct."""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright


SHIRT = "RETAIL-primary-43821397540923"
SLATE = "RETAIL-gir-42624399016132"
RED = "RETAIL-gir-42624399081668"


def check(origin, screenshots):
    products = json.load(urlopen(origin + "/api/store/catalogue"))["products"]
    offers = {v["id"]: v for p in products for v in p["variants"]}

    def ask(sku, text):
        body = {"sku": sku, "quantity": min(offers[sku]["stock"], 1), "question": text,
                "history": [], "catalogue_context": None}
        request = Request(origin + "/api/store/consult", json.dumps(body).encode(), {"Content-Type": "application/json"})
        return json.load(urlopen(request, timeout=75))

    for text in ("我要查我订单里缺货的那件。", "之前订单里面缺货的商品请帮我查一下。",
                 "我订单里的那件，现在有货了吗？"):
        result = ask(SHIRT, text)
        assert result.get("after_sales_service") == "order_line" and not result.get("buying"), (text, result)
    for sku, text in ((SHIRT, "有没有红色现货？"), (SHIRT, "红色的2码有库存吗？"),
                      (SHIRT, "我想要红色，有现货吗？"), (SLATE, "酒红色有现货吗？"),
                      (SLATE, "粉红色有现货吗？"), (RED, "想问柿子色还有库存吗？"),
                      (SLATE, "有没有薄荷绿现货？"), (SLATE, "藏青有现货吗？"), (SLATE, "紫罗兰有货么？")):
        result = ask(sku, text)
        assert result["mode"] == "clarify" and not result.get("offer_switch") and not result.get("buying"), (text, result)
    for text in ("有没有红色现货？", "我想要红色，有现货吗？", "red有库存吗？"):
        result = ask(SLATE, text)
        assert result.get("offer_switch", {}).get("sku") == RED and not result.get("buying"), (text, result)
    result = ask(SLATE, "红色和石板灰分别还有库存吗？")
    assert set(result["offer_compare"]) == {SLATE, RED} and not result.get("buying")
    for sku, question in ((RED,"红色有现货吗？"), (SHIRT,"当前颜色还有现货吗？"), (SLATE,"现在有库存吗？")):
        result = ask(sku,question)
        assert result["buying"]["sku"] == sku and result["buying"]["stock"] == offers[sku]["stock"], (question, result)
    assert ask(SHIRT, "同尺码还有哪些颜色有货？").get("stock_options")

    with sync_playwright() as pw, pw.webkit.launch() as browser:
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.goto(origin + "/#product/" + SHIRT)
        page.locator("#ask-variant").click()
        entry = page.locator("#product-question-input")
        for text in ("有没有红色现货？", "我要查我订单里缺货的那件。"):
            entry.fill(text)
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")):
                entry.press("Enter")
            expect(page.locator("#consult-buying-facts")).to_have_count(0)
        link = page.locator("#question-order-link")
        expect(link).to_have_attribute("href", "/after-sales")
        if screenshots:
            link.evaluate("el=>el.scrollIntoView({block:'center'})")
            page.screenshot(path=screenshots / "order-entry-390.png")
        link.click()
        page.wait_for_url(origin + "/after-sales")
        assert "sku=" not in page.url
    print("Order selection, named-colour lookup and exclusion, exact comparison, current stock and mobile handoff passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    check(args.origin.rstrip("/"), args.screenshots)
