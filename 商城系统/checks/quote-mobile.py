"""Check that an in-conversation price quote can safely become a purchasing selection."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


LEAD = "RETAIL-pentel-45346444083247"
PEN = "RETAIL-blackwing-53865504506228"


def verify(origin, engine, width, shots):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        errors, posts = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda req: posts.append(req.url) if req.method == "POST" else None)
        qty = page.locator("#product-quantity")
        card = page.locator("#consult-buying-facts")
        apply = card.get_by_role("button", name="将选购数量改为", exact=False)
        grand = card.locator(".consult-quote strong")

        def open_item(sku):
            page.goto(origin + "/#product/" + sku)
            page.locator("#ask-variant").click()

        def ask(text):
            entry = page.locator("#product-question-input")
            entry.fill(text)
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as pending:
                entry.press("Enter")
            assert pending.value.ok
            return pending.value.json()

        open_item(LEAD)
        expect(qty).to_have_value("1")
        response = ask("买两件合计多少钱？")["buying"]
        unit, stock = response["unit_price_cents"], response["stock"]
        assert unit > 0 and stock >= 3
        expect(grand).to_have_text(f"¥{2 * unit / 100:,.2f}")
        expect(qty).to_have_value("1")
        assert ask("那三件呢？")["buying"]["quote_quantity"] == 3
        expect(grand).to_have_text(f"¥{3 * unit / 100:,.2f}")
        expect(card.locator(".consult-quote p")).to_contain_text("× 3 件")
        expect(qty).to_have_value("1")
        if shots:
            page.locator("#consult-question-record").evaluate("el => el.scrollIntoView({block:'start'})")
            page.screenshot(path=shots / f"quote-{width}.png")
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        posts_before_selection = len(posts)
        before = page.evaluate("JSON.stringify(localStorage)")
        apply.click()
        expect(qty).to_have_value("3")
        expect(qty).to_be_focused()
        expect(page.locator("#purchase-total")).to_contain_text(f"¥{3 * unit / 100:,.2f}")
        assert "quantity=3" in page.url
        assert len(posts) == posts_before_selection and before == page.evaluate("JSON.stringify(localStorage)")

        ask("买三件多少钱？")
        expect(grand).to_be_visible()
        expect(apply).to_have_count(0)
        ask(f"买{stock + 1}件多少钱？")
        expect(card).to_contain_text(f"仅剩 {stock} 件，数量不足")
        expect(grand).to_have_text(f"¥{(stock + 1) * unit / 100:,.2f}")
        expect(apply).to_have_count(0)
        expect(qty).to_have_value("3")
        ask("还有多少库存？")
        expect(card).to_contain_text(f"可选 {stock} 件")
        expect(grand).to_have_count(0)
        assert ask("那三件呢？")["buying"]["stock_request_quantity"] == 3
        expect(card).to_contain_text(f"可买 3 件，现有 {stock} 件")
        expect(apply).to_have_count(0)
        ask("买两三件多少钱？")
        expect(card).to_contain_text("确定的购买数量")
        expect(grand).to_have_count(0)

        open_item("RETAIL-pentel-45851876917295")
        ask("买两盒多少钱？")
        expect(grand).to_be_visible()
        ask("买整盒，平均每支笔是多少钱？")
        consultation = page.get_by_role("region", name="商品咨询")
        expect(consultation).to_contain_text("10.83")
        expect(consultation).to_contain_text("130")
        expect(apply).to_have_count(0)
        expect(qty).to_have_value("1")
        if width == 390 and shots:
            page.locator("#product-status").scroll_into_view_if_needed()
            consultation.screenshot(path=shots / "average-390.png", animations="disabled")
        single = ask("单买一支多少钱？")
        assert single["mode"] == "clarify" and not single.get("buying"), single
        expect(page.locator("#product-status")).to_contain_text(single["message"])
        expect(card).to_have_count(0)
        expect(consultation).not_to_contain_text("10.83")
        expect(qty).to_have_value("1")
        open_item(PEN)
        expect(qty).to_have_value("1")
        expect(card).to_have_count(0)
        fresh = ask("那三件呢？")
        assert "quote_quantity" not in fresh.get("buying", {})
        expect(apply).to_have_count(0)
        ask("买两件多少钱？")
        expect(apply).to_be_visible()
        if width == 390:
            # All unpriced catalogue items currently restrict free-text questions.
            # Exercise the client contract for an otherwise consultable, unpriced item.
            page.route("**/api/store/consult", lambda route: route.fulfill(json={
                "mode": "buying", "fields": [], "buying": {"sku": PEN, "stock": 8, "unit_price_cents": None}
            }))
            ask("买两件多少钱？")
            expect(card).to_contain_text("当前暂无标价")
            expect(apply).to_have_count(0)
        assert not errors, errors
        print(f"{engine} {width}: quote, follow-up, explicit apply, stock limit and SKU reset passed")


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
