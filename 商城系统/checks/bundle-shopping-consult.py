"""Exercise quantity-aware shopping and source lookup in the mobile storefront."""

import argparse
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def verify(origin, screenshot):
    sku = "RETAIL-eaglecreek-48360523399305"
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.goto(f"{origin}/#product/{sku}?quantity=2")
        expect(page.locator("#product-bundle-total")).to_contain_text("4 个压缩整理包")
        expect(page.locator("#purchase-count")).to_have_text("2 份")
        expect(page.locator("#product-subtotal")).to_have_text("¥86.00 × 2 份 = ¥172.00")
        expect(page.locator("#quantity-label")).to_have_text("选择份数")
        if screenshot:
            page.locator(".product-summary").screenshot(path=screenshot)

        page.locator("#ask-variant").click()
        area = page.get_by_role("region", name="商品咨询")
        box = area.get_by_role("textbox", name="按问题找资料")
        box.fill("如果改买三份的话，一共几个？")
        box.press("Enter")
        expect(area.locator("#product-status")).to_contain_text(re.compile(r"6\s*个"), timeout=60000)
        expect(page.locator("#product-quantity")).to_have_value("2")
        area.locator(".consult-suggestions").get_by_role("button", name="内含物品", exact=True).click()
        expect(area.locator(".consult-pack-total")).to_contain_text("已选 2 份，共含4 个压缩整理包")

        # Reproduce cold start reliably while leaving the evidence request on the live service.
        tech_sku = "RETAIL-eaglecreek-42545703551113"
        page.goto(f"{origin}/#product/{tech_sku}")
        page.locator("#ask-variant").click()
        page.route("**/api/store/consult", lambda route: route.fulfill(json={
            "mode": "directory", "fields": ["品牌"], "model_preparing": True,
            "message": "模型正在准备。可先点选想核对的资料。",
        }), times=1)
        box.fill("能给我的线材找个固定的位置吗？")
        box.press("Enter")
        expect(area.get_by_role("button", name="继续查找", exact=True)).to_be_visible()
        choices = area.locator(".consult-suggestions")
        expect(choices).to_contain_text("这款商品的品牌资料")
        with page.expect_response(lambda r: r.url.endswith("/api/store/proof")) as proof:
            choices.get_by_role("button", name="收纳方式", exact=True).click()
        assert proof.value.json()["claim"]["citations"] == [tech_sku]
        expect(area.locator(".field-proof .proof-value")).to_contain_text("松紧带")
        assert page.evaluate("document.documentElement.scrollWidth") == 390


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    verify(args.origin.rstrip("/"), args.screenshot)
    print("Mobile quantity scope and cold-start evidence navigation passed")
