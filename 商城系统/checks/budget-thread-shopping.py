"""Verify adjacent budget follow-ups and topic/SKU boundaries in the real shopping UI."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


DRINK = "SHOP-04-01-01"
PEN = "RETAIL-pentel-45851876917295"


def verify(origin, engine, width, output):
    observations = []
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        page.route("https://**/*", lambda r: r.abort())
        errors, writes = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda r: writes.append(r.url) if r.method == "POST" and "/demo-orders" in r.url else None)
        card = page.locator("#consult-buying-facts")
        budget_card = page.locator(".consult-budget")
        qty = page.locator("#product-quantity")
        apply = card.get_by_role("button", name="将选购数量改为", exact=False)

        def open_item(sku):
            page.goto(origin + "/#product/" + sku)
            page.locator("#ask-variant").click()
            expect(qty).to_have_value("1")
            expect(budget_card).to_have_count(0)

        def ask(question):
            field = page.locator("#product-question-input")
            field.fill(question)
            with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as event:
                field.press("Enter")
            assert event.value.ok, (question, event.value.status)
            reply = event.value.json()
            page.locator("#product-status[data-searching]").wait_for(state="detached")
            expect(page.locator("#consult-question-text")).to_have_text(question)
            view = card.inner_text() if card.count() else page.locator("#product-status").inner_text()
            observations.append({"question": question, "sku": event.value.request.post_data_json["sku"],
                                 "mode": reply["mode"], "visible": view, "selected": qty.input_value()})
            expect(qty).to_have_value("1")
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            return reply.get("buying", {})

        open_item(DRINK)
        max_three = ask("我最多花100元，能买几件这款？")
        assert max_three["budget"]["budget_cents"] == 10000
        expect(budget_card.locator("strong")).to_have_text("3 瓶")
        max_five = ask("那150元呢？")
        assert max_five["sku"] == DRINK and max_five["budget"]["budget_cents"] == 15000
        expect(budget_card.locator("strong")).to_have_text("5 瓶")
        expect(budget_card).to_contain_text("¥140.00")
        expect(budget_card).to_contain_text("¥10.00")
        expect(apply).to_have_text("将选购数量改为 5 瓶")
        four = ask("那四瓶呢？")["budget"]
        assert four["budget_cents"] == 15000 and four["requested_quantity"] == 4
        expect(budget_card.locator("strong")).to_have_text("¥112.00")
        expect(budget_card).to_contain_text("¥38.00")
        expect(apply).to_have_text("将选购数量改为 4 瓶")
        less = ask("那80元呢？")["budget"]
        assert less["budget_cents"] == 8000 and less["requested_quantity"] == 4
        expect(budget_card).to_contain_text("超出预算")
        expect(budget_card).to_contain_text("¥32.00")
        expect(apply).to_have_text("将选购数量改为 2 瓶")
        if output:
            budget_card.scroll_into_view_if_needed()
            page.screenshot(path=output / f"budget-follow-up-{width}.png", animations="disabled")
        quote = ask("买两件多少钱？")
        assert "budget" not in quote and quote["quote_quantity"] == 2
        expect(card).to_contain_text("¥56.00")
        plain = ask("那三件呢？")
        expect(page.locator(".consult-quote p")).to_contain_text("× 3 瓶")
        assert "budget" not in plain and plain["quote_quantity"] == 3
        expect(card).to_contain_text("¥84.00")
        expect(budget_card).to_have_count(0)

        ask("预算100元，买两件够吗？")
        assert "stock" in ask("还有多少库存？")
        assert "budget" not in ask("那80元呢？")
        expect(budget_card).to_have_count(0)
        ask("预算100元，买两件够吗？")
        open_item(PEN)
        assert "budget" not in ask("那80元呢？")
        expect(budget_card).to_have_count(0)
        expect(apply).to_have_count(0)
        fresh = ask("预算300元，买两件够吗？")
        assert fresh["sku"] == PEN and fresh["budget"]["requested_subtotal_cents"] == 26000
        expect(budget_card).to_contain_text("¥40.00")
        assert not errors and not writes, (errors, writes)
    if output:
        (output / f"budget-follow-up-{width}.json").write_text(json.dumps(observations, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{engine} {width}: {len(observations)} customer turns, quantity unchanged, no order writes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(verify, args.origin.rstrip("/"), engine, width, args.output)
                for engine, width in (("webkit", 320), ("chromium", 390), ("firefox", 1440))]
        for job in jobs:
            job.result()
