"""Check real mobile journeys from a comparison to a selected SKU and back."""

import argparse
from decimal import Decimal
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright


# The first tea has the lower package price but the higher price per tea bag.
CASES = (
    ("tea bags", ["RETAIL-stashtea-17617888903237", "RETAIL-stashtea-18548811890757"],
     (233, 230), "我按整份买，平均一个茶包多少钱？"),
    ("loose tea", ["RETAIL-rishi-47285576368378", "RETAIL-rishi-47285576335610"],
     (2480, 6200), "如果按整袋买，折合每100克是多少钱？"),
    ("bottled drink", ["SHOP-04-01-01", "SHOP-04-01-02"],
     (1556, 1400), "按这瓶的规格，每100毫升平均多少钱？"),
)


def matching_row(table, cents):
    amounts = [f"{Decimal(value) / 100:.2f}" for value in cents]
    for row in table.locator("tbody tr").all():
        label = row.get_by_role("rowheader").inner_text()
        if not re.search(r"折合|均价|参考价|每.{0,7}(?:茶包|毫升|克)", label):
            continue
        cells = row.get_by_role("cell").all_inner_texts()
        if len(cells) == len(amounts) and all(
            re.search(rf"(?<![\d.]){re.escape(value)}(?![\d.])", cell) for value, cell in zip(amounts, cells)
        ):
            return cells
    return []


def verify_pack_switch(page, origin):
    current, target = "SHOP-03-01-01", "SHOP-03-01-03"
    page.goto(origin + "/#product/" + current)
    page.locator("#ask-variant").click()
    question = page.locator("#product-question-input")
    switch = page.locator("#consult-offer-switch")

    def ask(text):
        question.fill(text)
        with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as pending:
            question.press("Enter")
        assert pending.value.request.post_data_json["sku"] == current
        return pending.value.json()

    rate = ask("选的这包，每100克多少钱？")
    expect(page.locator("#product-status")).to_contain_text("66.00")
    expect(switch).to_have_count(0)
    replacement = ask("我想换成100克装，多少钱？")
    assert replacement["offer_switch"]["sku"] == target
    expect(page).to_have_url(re.compile(current))
    with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as pending:
        switch.click()
    assert pending.value.request.post_data_json["sku"] == target
    expect(page).to_have_url(re.compile(target))
    return {"per_100": rate.get("qualification"), "confirmed_sku": target}


def verify(origin, baseline):
    results = []
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        for name, skus, amounts, question in CASES:
            path = "/compare?" + urlencode([("sku", sku) for sku in skus])
            page.goto(origin + path)
            table = page.get_by_role("table", name="所选规格对照")
            expect(table).to_be_visible()
            if not baseline:
                expect(table.locator("tbody")).to_contain_text(f"{Decimal(amounts[0]) / 100:.2f}")
            cells = matching_row(table, amounts)
            table.locator("thead h3 a").nth(0).click()
            expect(page).to_have_url(re.compile(re.escape(skus[0])))
            page.locator("#ask-variant").click()
            entry = page.locator("#product-question-input")
            entry.fill(question)
            with page.expect_response(lambda res: res.url.endswith("/api/store/consult"), timeout=90000) as response:
                entry.press("Enter")
            answer = response.value.json()
            assert response.value.request.post_data_json["sku"] == skus[0]
            visible = answer.get("qualification") or answer.get("message") or ""
            expected = f"{Decimal(amounts[0]) / 100:.2f}"
            if expected in visible:
                expect(page.locator("#product-status")).to_contain_text(expected)
            page.go_back()
            expect(table).to_be_visible()
            if cells:
                expect(table.locator("tbody")).to_contain_text(expected)
                assert matching_row(table, amounts) == cells
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            results.append(dict(category=name, skus=skus, row=cells, question=question,
                                answer=visible, passed=bool(cells) and expected in visible))
        if not baseline:
            print("User-confirmed pack change:", verify_pack_switch(page, origin))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    rows = verify(args.origin.rstrip("/"), args.baseline)
    if args.record:
        args.record.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} mobile comparison-to-consultation journeys")
    raise SystemExit(int(not all(row["passed"] for row in rows)))
