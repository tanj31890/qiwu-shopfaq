"""Verify the money a shopper sets aside stays outside the available product balance."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


DRINK = "SHOP-04-01-01"


def verify(origin, engine, width, screenshots):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        writes, errors = [], []
        page.on("request", lambda req: writes.append(req.url)
                if req.method == "POST" and "/demo-orders" in req.url else None)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(origin + "/#product/" + DRINK)
        page.locator("#ask-variant").click()
        card = page.locator("#consult-buying-facts")
        quantity = page.locator("#product-quantity")
        apply = card.get_by_role("button", name="将选购数量改为", exact=False)

        def ask(text):
            field = page.locator("#product-question-input")
            field.fill(text)
            with page.expect_response(lambda response: response.url.endswith("/api/store/consult")) as event:
                field.press("Enter")
            assert event.value.ok
            return event.value.json()

        def check_rows(pairs):
            for label, amount in pairs.items():
                term = card.get_by_text(label, exact=True)
                expect(term).to_have_count(1)
                expect(term.locator("xpath=following-sibling::dd[1]")).to_have_text(amount)
            assert page.evaluate("document.documentElement.scrollWidth===innerWidth")

        ask("总预算100元，先留20元，这瓶最多买几瓶？")
        expect(card.get_by_role("heading")).to_have_text("预算内可买")
        expect(card.locator("strong")).to_have_text("2 瓶")
        check_rows({"总预算":"¥100.00", "已预留":"¥20.00", "可用于商品":"¥80.00", "买 2 瓶后商品余款":"¥24.00"})
        expect(apply).to_have_text("将选购数量改为 2 瓶")
        expect(quantity).to_have_value("1")
        if screenshots:
            page.locator("#consult-question-record").evaluate("node=>node.scrollIntoView({block:'start'})")
            page.screenshot(path=screenshots / f"reserve-{width}.png")

        ask("总预算100元，预留20元，买三瓶够吗？")
        expect(card.locator("strong")).to_have_text("¥84.00")
        check_rows({"买 3 瓶还差":"¥4.00", "买 2 瓶后商品余款":"¥24.00"})
        expect(card.get_by_text("预算余额", exact=True)).to_have_count(0)
        local_data = page.evaluate("JSON.stringify(localStorage)")
        apply.click()
        expect(quantity).to_have_value("2")
        expect(quantity).to_be_focused()
        expect(page.locator("#purchase-total")).to_contain_text("¥56.00")
        expect(page.locator("#selection-status")).to_have_text("商品预算剩 ¥24.00，另已预留 ¥20.00。")
        assert page.evaluate("JSON.stringify(localStorage)") == local_data

        ask("总预算100元，预留20元，买一瓶够吗？")
        expect(page.locator("#selection-status")).to_be_empty()
        check_rows({"可用于商品":"¥80.00", "买 1 瓶后商品余款":"¥52.00"})
        expect(apply).to_have_text("将选购数量改为 1 瓶")
        expect(quantity).to_have_value("2")
        ask("总预算100元，预留90元，这瓶最多买几瓶？")
        expect(card.locator("strong")).to_have_text("0 瓶")
        check_rows({"已预留":"¥90.00", "可用于商品":"¥10.00", "买 1 瓶还差":"¥18.00"})
        expect(apply).to_have_count(0)
        assert not writes and not errors, (writes, errors)
        print(f"{engine} {width}px: reserved balance, feasible quantity, shortfall and explicit adoption passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = [pool.submit(verify, args.origin.rstrip("/"), engine, width, args.screenshots)
                for engine, width in (("webkit", 320), ("chromium", 390), ("firefox", 1440))]
        for run in runs:
            run.result()
