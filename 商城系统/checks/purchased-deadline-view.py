"""Check selected example-order deadlines and conditions in mobile and desktop browsers."""

import argparse
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def verify(browser, origin, width):
    page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
    page.set_default_timeout(15000)
    errors, writes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def guard(route):
        path = urlsplit(route.request.url).path
        if route.request.method != "GET" and (
            "/after-sales/claims" in path or "/support/order-line-tickets" in path
        ):
            writes.append(path)
            route.abort()
        else:
            route.continue_()

    page.route("**/api/**", guard)
    page.goto(f"{origin}/after-sales?view=service-records", wait_until="networkidle")
    page.get_by_role("button", name="登录顾客一", exact=True).click()
    guide = page.locator("#service-guide")
    answer = guide.locator("#service-guide-answer")

    def select(order, line):
        page.locator("#orders").select_option(order)
        page.locator("#lines").select_option(line)
        expect(guide.locator("#service-guide-scope")).to_contain_text(f"{order} · 商品行 {line}")
        if guide.get_attribute("open") is None:
            guide.locator(":scope > summary").click()

    def ask(question, order, line, expected, excluded=()):
        guide.locator("#service-question").fill(question)
        with page.expect_response("**/after-sales/service-guide") as response:
            guide.get_by_role("button", name="提问", exact=True).click()
        reply = response.value.json()
        assert response.value.ok and reply["scope"] == {"order_id": order, "line_id": line}, reply
        assert reply["intent"] == "eligibility" and not reply.get("scope_confirmation_required"), reply
        expect(guide.locator("#service-guide-source")).to_have_text("售后规则与订单条件")
        for text in expected:
            expect(answer).to_contain_text(text)
        for text in excluded:
            expect(answer).not_to_contain_text(text)
        assert guide.evaluate("el => el.scrollWidth <= el.clientWidth + 1 && el.getBoundingClientRect().right <= innerWidth + 1")
        print(f"{browser.browser_type.name} {width} {order} {line} {question} {answer.inner_text()}", flush=True)

    select("CO-1105", "L2")
    ask("现在还在退货期限里吗？", "CO-1105", "L2",
        ("无理由退货", "2026-11-21", "仍在期限内", "2026-11-27（含当天）", "商品未拆封时最多可申请 1 件"),
        ("2026-12-02", "质量问题换货"))
    ask("退货期限还剩几天？", "CO-1105", "L2", ("2026-11-27", "距离截止日还有 6 天"))
    ask("现在还在换货期限里吗？", "CO-1105", "L2",
        ("质量问题换货", "仍在期限内", "2026-12-02（含当天）", "质量问题经核实后"),
        ("2026-11-27", "无理由退货"))
    ask("已经拆封了，现在还在退货期限里吗？", "CO-1105", "L2",
        ("仍在期限内", "2026-11-27", "已拆封的商品不符合该条款"), ("最多可申请",))

    select("CO-1007", "L1")
    ask("退货期限还剩几天？", "CO-1007", "L1", ("2026-11-21（含当天）", "仍在期限内", "截止日当天仍计入期限"))
    select("CO-1001", "L1")
    ask("现在还在退货期限里吗？", "CO-1001", "L1", ("已超出期限",), ("2026-11-27", "最多可申请"))
    select("CO-1101", "L1")
    ask("现在还在退货期限里吗？", "CO-1101", "L1",
        ("当前无法确定截止日", "需人工核对"), ("仍在期限内", "最多可申请"))
    assert not writes and not errors, (writes, errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        for engine, width in ((playwright.webkit, 320), (playwright.firefox, 1440)):
            with engine.launch() as browser:
                verify(browser, args.origin.rstrip("/"), width)
