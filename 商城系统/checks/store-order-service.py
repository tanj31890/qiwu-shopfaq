"""Verify received shopping orders, scoped consultation and actual refunds in an isolated store."""

import argparse
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright

from order_fixtures import dispatch_order, receive_order


ORDERS = "/api/store/demo-orders"
SHIRT = "RETAIL-primary-43821397606459"
KIT = "RETAIL-kikkerland-44878903476281"


def call(origin, path, data=None, headers=None, expected=200):
    response = requests.request("GET" if data is None else "POST", origin + path,
                                json=data, headers=headers, timeout=40)
    assert response.status_code == expected, (path, response.status_code, response.text)
    return response.json()


def customer(origin, n):
    token = call(origin, "/api/store/demo-login", {"account": f"demo-0{n}"})["token"]
    return {"Authorization": f"Bearer {token}"}


def order(origin, auth, items, *, received=False, key=None):
    lines = [{"sku": sku, "quantity": quantity} for sku, quantity in items]
    row = call(origin, ORDERS, {"request": str(uuid4()), "lines": lines}, auth)["order"]
    if received:
        receive_order(origin, row["id"], auth, key)
    return row


def consult(origin, auth, row, sku, question, expected=200):
    return call(origin, ORDERS + "/consult", {"order_id": row["id"], "sku": sku, "question": question},
                auth, expected)


def refund_check(origin, key):
    auth = customer(origin, 1)
    row = order(origin, auth, [(SHIRT, 3), (KIT, 1)], received=True, key=key)
    claim = call(origin, ORDERS + "/return", {
        "order_id": row["id"], "sku": SHIRT, "quantity": 2, "reason": "两件需要退回", "request": str(uuid4()),
    }, auth)["order"]["returns"][0]
    ask = "这件商品退了多少款？"
    assert "没有已记录" in consult(origin, auth, row, SHIRT, ask)["text"]
    quantity = consult(origin, auth, row, SHIRT, "还能退换几件？")
    assert "还可申请 1 件" in quantity["text"], quantity
    operator = {"X-ShopFAQ-Operator": key}
    for action, fields in (
        ("approve", {}),
        ("receive", {"quantity_received": 1}),
        ("finalize_receipt", {"remaining_not_returning": True}),
        ("complete", {}),
    ):
        claim = call(origin, f"/api/operator/store-returns/{claim['id']}/transition",
                     {"action": action, "note": "实收数量已核对。", "request_id": str(uuid4()),
                      "expected_revision": claim["revision"], **fields}, operator)["claim"]
        if action != "complete":
            assert "没有已记录" in consult(origin, auth, row, SHIRT, ask)["text"]
    unit = row["lines"][0]["unit_price_cents"]
    assert f"¥{unit / 100:.2f}" in consult(origin, auth, row, SHIRT, ask)["text"]
    assert claim["ledger"][0]["amount_cents"] == unit
    assert "没有已记录" in consult(origin, auth, row, KIT, ask)["text"]
    assert "还可申请 2 件" in consult(origin, auth, row, SHIRT, "还能退换几件？")["text"]
    assert "100% 棉" in consult(origin, auth, row, SHIRT, "什么材质？")["text"]
    assert "100% 棉" not in consult(origin, auth, row, SHIRT, "袖口是什么材质？")["text"]
    assert "另一件商品" in consult(origin, auth, row, SHIRT, f"{KIT}的品牌货号是什么？")["text"]
    assert "选择" in consult(origin, auth, row, SHIRT, "帮我查 CO-1101 退款")["text"]
    consult(origin, customer(origin, 2), row, SHIRT, ask, 404)
    consult(origin, auth, row, "not-ordered", ask, 404)
    consult(origin, None, row, SHIRT, ask, 401)
    print("HTTP scope, ownership, partial return and actual ledger passed", flush=True)


def browsing(origin, engine, width, number, key):
    auth = customer(origin, number)
    first = order(origin, auth, [(KIT, 1)], received=True, key=key)
    current = order(origin, auth, [(SHIRT, 2), (KIT, 1)])
    call(origin, ORDERS + "/cancel-line", {"order_id": current["id"], "sku": SHIRT,
         "quantity": 1, "expected": 2, "request": str(uuid4())}, auth)
    before = consult(origin, auth, current, KIT, "重量多少？", 409)
    assert "确认收货" in before["error"]
    dispatch_order(origin, current["id"], key)

    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 820}, reduced_motion="reduce")
        page.set_default_timeout(12000)
        failures = []
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.goto(origin + "/after-sales")
        page.get_by_role("button", name="登录顾客" + ("一" if number == 1 else "二"), exact=True).click()
        expect(page.get_by_role("heading", name="商城订单与售后")).to_be_visible()
        older = page.locator(f'[data-order-id="{first["id"]}"]')
        card = page.locator(f'[data-order-id="{current["id"]}"]')
        old_action = older.get_by_role("button", name="售后与咨询", exact=True)
        expect(old_action).to_be_visible()
        expect(card.get_by_role("button", name="售后与咨询", exact=True)).to_have_count(0)

        dialog = page.get_by_role("dialog", name="订单详情")
        scope = dialog.get_by_role("region", name="售后与咨询")
        sale = scope.get_by_label("选择本单商品")
        form = scope.get_by_label("咨询这件商品")
        reply = scope.locator(".demo-consult-reply")
        close = dialog.get_by_role("button", name="关闭", exact=True)
        old_action.click()
        expect(sale).to_have_value(KIT)
        scope.get_by_role("button", name="核对成交规格").click()
        expect(reply).to_contain_text("商城订单成交记录")
        close.click()
        expect(old_action).to_be_focused()

        card.get_by_role("button", name="查看详情").click()
        dialog.get_by_role("button", name="确认收货").click()
        expect(scope.get_by_role("heading", name="售后与咨询")).to_be_focused()
        expect(sale).to_have_value("")
        expect(form).to_have_count(0)
        sale.select_option(KIT)
        form.fill("请问这款有标明重量吗？")
        scope.get_by_role("button", name="咨询客服").click()
        expect(reply).to_contain_text("未查到可确认的重量")
        form.fill("品牌货号")
        scope.get_by_role("button", name="咨询客服").click()
        expect(reply).to_contain_text("ST142")

        sale.select_option(SHIRT)
        expect(reply).to_be_hidden()
        scope.get_by_role("button", name="核对成交规格").click()
        expect(reply).to_contain_text("尺码 4")
        scope.get_by_role("button", name="还能退换几件？").click()
        expect(reply).to_contain_text("还可申请 1 件")
        scope.get_by_role("button", name="申请换货").click()
        expect(dialog.locator(".demo-exchange-form select").first).to_have_value(SHIRT)
        consult_tab = dialog.get_by_role("tab",name="商品咨询")
        consult_tab.click()
        scope.get_by_role("button", name="登记收货问题").click()
        entry = dialog.locator(f'[data-line-sku="{SHIRT}"] .line-issue-entry')
        expect(entry).to_have_attribute("open", "")
        entry.get_by_label("遇到的问题").select_option("damage")
        entry.get_by_label("问题说明").fill("确认收货后发现袖口破损。")
        entry.get_by_role("button", name="确认登记").click()
        expect(dialog.get_by_text("确认收货后发现袖口破损。", exact=True)).to_be_visible()
        consult_tab.click()
        scope.get_by_role("button", name="查看问题记录").click()
        expect(dialog.locator(f'[data-line-sku="{SHIRT}"] h4')).to_be_focused()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
        close.click()
        card.get_by_role("button", name="售后与咨询", exact=True).click()
        expect(scope.get_by_role("heading", name="售后与咨询")).to_be_focused()
        expect(sale).to_have_value("")
        assert not failures, failures
    print(f"{engine.name} {width}: older order, fresh receipt, 2 lines, consultation and issue passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    target = urlsplit(origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("this check creates orders and requires an isolated loopback store")
    key = args.key_file.read_text(encoding="ascii").strip()
    refund_check(origin, key)
    with sync_playwright() as playwright:
        browsing(origin, playwright.webkit, 320, 1, key)
        browsing(origin, playwright.firefox, 1440, 2, key)
