"""Exercise cross-page identity and the customer's first visible answer in the running shop."""

import argparse
from decimal import Decimal
import re

from playwright.sync_api import expect, sync_playwright


def verify(browser, origin, width):
    with browser.new_context(viewport={"width": width, "height": 880}) as context:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(20000)
        page.goto(origin + "/after-sales?view=service-records")
        page.get_by_role("button", name="登录顾客一", exact=True).click()
        header = page.locator("[data-store-account]")
        expect(header.locator("summary")).to_have_text("顾客一")
        page.get_by_role("link", name="逛商品", exact=True).first.click()
        expect(header.locator("summary")).to_have_text("顾客一")
        page.goto(origin + "/compare")
        expect(header.locator("summary")).to_have_text("顾客一")
        page.goto(origin + "/after-sales")
        expect(page.locator("#customer")).to_contain_text("CUST001")
        page.locator("#orders").select_option("CO-1101")
        page.locator("#lines").select_option("L3")
        guide = page.locator("#service-guide")
        expect(guide.locator("#service-guide-scope")).to_contain_text("雨衣")
        guide.locator(":scope > summary").click()
        answer = guide.locator("#service-guide-answer")

        def ask(question, fragments):
            guide.locator("#service-question").fill(question)
            with page.expect_response("**/after-sales/service-guide") as pending:
                guide.get_by_role("button", name="提问", exact=True).click()
            result = pending.value
            assert result.ok and result.json()["scope"] == {"order_id": "CO-1101", "line_id": "L3"}
            # During first use the UI polls for model readiness and resumes this question.
            timeout = 60000 if result.json().get("product_model_preparing") else 15000
            for fragment in fragments:
                expect(answer).to_contain_text(re.compile(fragment), timeout=timeout)
            print(f"{browser.browser_type.name} {width} · {question} -> {answer.inner_text()}", flush=True)

        missing = "未|没有|找不到|查不到|查不出|无法"
        ask("雨衣什么颜色？", ["色", missing])
        guide.get_by_role("button", name=re.compile("下单时选的尺码")).click()
        expect(answer).to_contain_text("M码")
        ask("这个品牌有什么来历？", ["品牌", missing])
        # Read the signed order's payment record independently of the consultation path.
        with page.expect_response("**/orders/CO-1101/service") as payment:
            page.locator("#order-service").evaluate("(el) => el.open = true")
            page.locator("#order-service-refresh").click()
        value = payment.value.json()["service"]["payment"]["paid_cents"]
        amount = format(Decimal(value) / 100, ".2f").rstrip("0").rstrip(".")
        ask("帮我看看这笔订单的账单明细", [re.escape(amount), "实付|已付|支付|付款"])
        ask("这件雨衣怎么穿？", ["穿", "衣服|套|扣|帽"])
        assert not errors, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    with sync_playwright() as pw:
        for engine, width in ((pw.webkit, 390), (pw.firefox, 1440)):
            with engine.launch() as browser:
                verify(browser, args.origin.rstrip("/"), width)
