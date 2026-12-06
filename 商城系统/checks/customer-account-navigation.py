import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(origin, engine, width, operator_key):
    with engine.launch() as browser:
        context = browser.new_context(viewport={"width": width, "height": 850})
        primary = context.new_page()
        secondary = context.new_page()
        isolated = browser.new_context().new_page()
        errors = []
        for page in (primary, secondary, isolated):
            page.route("https://**/*", lambda route: route.abort())
            page.on("pageerror", lambda error: errors.append(str(error)))

        def header(page):
            return page.locator("[data-store-account]")

        def account(page, name):
            expect(header(page).locator("summary")).to_have_text(name)
            expect(header(page).locator("summary")).to_be_visible()

        def order_ids(page):
            orders = page.locator("#demo-shop-orders")
            expect(orders).to_be_visible()
            cards = orders.locator("#demo-shop-order-list [data-order-id]")
            expect(cards.first).to_be_visible()
            return cards.evaluate_all("cards => cards.map(card => card.dataset.orderId)")

        primary.goto(origin + "/")
        expect(header(primary).get_by_role("link", name="顾客登录")).to_be_visible()
        header(primary).get_by_role("link", name="顾客登录").click()
        primary.get_by_role("button", name="登录顾客一").click()
        expect(primary.locator("#customer")).to_have_text("顾客一（CUST001）")
        account(primary, "顾客一")
        first_orders = order_ids(primary)
        assert first_orders, "Customer one is missing order history"
        credential = primary.evaluate("ShopFAQAccount.current().credential")
        assert credential not in primary.evaluate("JSON.stringify(localStorage)")

        primary.get_by_role("navigation", name="主导航").get_by_role("link", name="商品对比").click()
        primary.wait_for_url(origin + "/compare")
        account(primary, "顾客一")
        primary.go_back()
        assert primary.url.startswith(origin + "/after-sales"), primary.url
        expect(primary.locator("#customer")).to_have_text("顾客一（CUST001）")
        primary.reload()
        expect(primary.locator("#customer")).to_have_text("顾客一（CUST001）")

        secondary.goto(origin + "/compare")
        assert secondary.evaluate("window.opener === null")
        account(secondary, "顾客一")
        header(secondary).locator("summary").click()
        header(secondary).get_by_role("link", name="我的订单与售后").click()
        expect(secondary.locator("#customer")).to_have_text("顾客一（CUST001）")
        isolated.goto(origin + "/compare")
        expect(header(isolated).get_by_role("link", name="顾客登录")).to_be_visible()

        header(secondary).locator("summary").click()
        header(secondary).get_by_role("button", name="切换顾客").click()
        expect(primary.locator("#demo-shop-orders")).to_be_hidden()
        expect(primary.locator("#customer")).to_be_empty()
        assert primary.request.get(origin + "/api/commerce/session", headers={"Authorization": f"Bearer {credential}"}).status == 401

        secondary.get_by_role("button", name="登录顾客二").click()
        expect(secondary.locator("#customer")).to_have_text("顾客二（CUST002）")
        expect(primary.locator("#customer")).to_have_text("顾客二（CUST002）")
        second_orders = order_ids(primary)
        assert second_orders and not set(first_orders) & set(second_orders)
        expect(header(isolated).get_by_role("link", name="顾客登录")).to_be_visible()
        secondary.locator("#disconnect").click()
        expect(primary.locator("#demo-shop-orders")).to_be_hidden()
        primary.reload()
        expect(header(primary).get_by_role("link", name="顾客登录")).to_be_visible()
        expect(primary.locator("#demo-shop-orders")).to_be_hidden()
        if operator_key:
            expect(header(primary).get_by_role("link", name="管理员入口")).to_have_attribute("href", "/operator")
            issued = primary.request.post(origin + "/api/commerce/operator/customers/CUST002/invites",
                                          headers={"X-ShopFAQ-Operator": operator_key}, data={"ttl_minutes": 30})
            assert issued.status == 201
            code = issued.json()["invite"]["code"]
            primary.locator("#advanced-login summary").click()
            primary.get_by_label("一次性领取码").fill(code)
            primary.get_by_role("button", name="领取并登录").click()
            account(primary, "顾客二")
            expect(primary.locator("#customer")).to_contain_text("CUST002")
            assert code not in primary.url and code not in primary.evaluate("JSON.stringify(sessionStorage)")
            replay = primary.request.post(origin + "/api/commerce/session/redeem", data={"code": code})
            assert replay.status == 400 and replay.json()["code"] == "invalid_claim_code"
            issued_credential = primary.evaluate("ShopFAQAccount.current().credential")
            primary.goto(origin + "/")
            account(primary, "顾客二")
            header(primary).locator("summary").click()
            assert primary.evaluate("document.documentElement.scrollWidth <= innerWidth")
            header(primary).get_by_role("button", name="切换顾客").click()
            expect(primary.get_by_role("button", name="登录顾客一")).to_be_visible()
            assert primary.request.get(origin + "/api/commerce/session", headers={"Authorization": f"Bearer {issued_credential}"}).status == 401
        for page in (primary, secondary, isolated):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        print(f"{engine.name} {width}px: navigation, reload, back, no-opener tab, isolated context, switch, revocation, logout"
              + (", admin link and single-use code" if operator_key else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--isolated-origin", required=True)
    parser.add_argument("--operator-key-file", type=Path)
    args = parser.parse_args()
    operator_key = args.operator_key_file.read_text(encoding="utf-8").strip() if args.operator_key_file else None
    with sync_playwright() as playwright:
        check(args.isolated_origin.rstrip("/"), playwright.webkit, 320, operator_key)
        check(args.isolated_origin.rstrip("/"), playwright.firefox, 1440, operator_key)
