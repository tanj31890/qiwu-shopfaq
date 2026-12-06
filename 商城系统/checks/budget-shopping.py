"""Exercise budget answers and explicit adoption of a quantity in the storefront."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


DRINK = "SHOP-04-01-01"
OUT_OF_STOCK = "RETAIL-rishi-47285576368378"


def verify(origin, engine, width, screenshots):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        errors, writes = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda r: writes.append(r.url) if r.method == "POST" and "/demo-orders" in r.url else None)
        qty = page.locator("#product-quantity")
        card = page.locator("#consult-buying-facts")
        button = card.get_by_role("button", name="将选购数量改为", exact=False)
        status = page.locator("#product-status")

        def open_item(sku):
            page.goto(origin + "/#product/" + sku)
            page.locator("#ask-variant").click()

        def ask(question):
            field = page.locator("#product-question-input")
            field.fill(question)
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as event:
                field.press("Enter")
            assert event.value.ok, question
            return event.value.json()

        open_item(DRINK)
        expect(qty).to_have_value("1")
        ask("我最多花100元，能买几件这款？")
        expect(card.locator("strong")).to_have_text("3 瓶")
        for value in ("¥28.00 × 3 瓶 = ¥84.00", "¥16.00", "¥100.00"):
            expect(card).to_contain_text(value)
        expect(button).to_have_text("将选购数量改为 3 瓶")
        expect(qty).to_have_value("1")
        if screenshots:
            card.scroll_into_view_if_needed()
            page.screenshot(path=screenshots / f"budget-{width}.png", animations="disabled")
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

        ask("预算100元，买两件够吗？")
        expect(card.locator("strong")).to_have_text("¥56.00")
        expect(card).to_contain_text("¥44.00")
        expect(button).to_have_text("将选购数量改为 2 瓶")
        expect(qty).to_have_value("1")
        storage = page.evaluate("JSON.stringify(localStorage)")
        button.click()
        expect(qty).to_have_value("2")
        expect(qty).to_be_focused()
        expect(page.locator("#purchase-total")).to_contain_text("¥56.00")
        assert storage == page.evaluate("JSON.stringify(localStorage)")

        ask("预算100元，买五件够吗？")
        expect(card.locator("strong")).to_have_text("¥140.00")
        expect(card).to_contain_text("超出预算")
        expect(card).to_contain_text("¥40.00")
        expect(button).to_have_text("将选购数量改为 3 瓶")
        expect(qty).to_have_value("2")
        ask("预算10元，能买几件？")
        expect(card.locator("strong")).to_have_text("0 瓶")
        expect(card).to_contain_text("还差")
        expect(card).to_contain_text("¥18.00")
        expect(button).to_have_count(0)
        facts = ask("预算10000元，能买几件？")["buying"]
        assert 0 < facts["stock"] < facts["budget"]["affordable_quantity"]
        expect(card).to_contain_text(f"仅剩 {facts['stock']} 瓶")
        expect(button).to_have_text(f"将选购数量改为 {facts['stock']} 瓶")
        expect(qty).to_have_value("2")
        ask("预算100元含运费，能买几件？")
        expect(page.locator(".consult-budget")).to_have_count(0)
        expect(button).to_have_count(0)
        expect(status).to_contain_text("运费")
        ask("买两件多少钱？")
        expect(card.get_by_role("heading")).to_have_text("询价小计")
        expect(card.locator("strong")).to_have_text("¥56.00")
        expect(card).not_to_contain_text("预算余额")

        open_item(OUT_OF_STOCK)
        expect(qty).to_have_value("0")
        expect(card).to_have_count(0)
        ask("预算1000元，能买几件？")
        expect(card).to_contain_text("当前缺货")
        expect(card).to_contain_text("¥1,000.00")
        expect(button).to_have_count(0)
        expect(qty).to_have_value("0")
        open_item(DRINK)
        expect(card).to_have_count(0)
        assert not writes and not errors, (writes, errors)
        print(f"{engine} {width}: budget balance, shortage, explicit adoption, stock limit, switch and quote reset")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(verify, args.origin.rstrip("/"), engine, width, args.screenshots)
                for engine, width in (("webkit", 320), ("chromium", 390), ("firefox", 1440))]
        for job in jobs:
            job.result()
