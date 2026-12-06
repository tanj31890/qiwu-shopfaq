"""Check operator order-line evidence against a disposable local ShopFAQ service."""

import argparse
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


API = "/api/commerce"
STORE = "/api/store"
ORDERS = STORE + "/demo-orders"
PHOTO_SKU = "RETAIL-kikkerland-44878903476281"
RACK_SKU = "SIM-PLUS-003"


def check(origin, key):
    operator = {"X-ShopFAQ-Operator": key}

    def call(path, data=None, headers=None, status=200):
        response = requests.request("GET" if data is None else "POST", origin + path,
                                    json=data, headers=headers, timeout=30)
        assert response.status_code == status, (path, response.status_code, response.text[:200])
        return response

    def login(account):
        token = call(STORE + "/demo-login", {"account": account}).json()["token"]
        return {"Authorization": "Bearer " + token}

    first, second = login("demo-01"), login("demo-02")
    order = call(ORDERS, {"request": str(uuid4()), "lines": [
        {"sku": PHOTO_SKU, "quantity": 2}, {"sku": RACK_SKU, "quantity": 1}]}, first).json()["order"]
    order_id = order["id"]
    receive_order(origin, order_id, first, key)
    assert call(ORDERS + "/detail?id=" + order_id, headers=second, status=404).status_code == 404
    store_return, store_exchange = [
        call(ORDERS + "/" + kind, {"order_id": order_id, "request": str(uuid4()),
                                "sku": sku, "quantity": 1, "reason": "核对已购商品规格"}, first)
        .json()["order"][kind + "s"][0]["id"]
        for kind, sku in (("return", PHOTO_SKU), ("exchange", RACK_SKU))
    ]
    issue_id = call(ORDERS + "/issue", {"order_id": order_id, "request": str(uuid4()),
                    "sku": PHOTO_SKU, "issue": "damage", "summary": "到货时发现工具外壳开裂。"},
                    first).json()["order"]["issues"][0]["id"]
    case_claim = call(API + "/after-sales/claims", dict(order_id="CO-1101", line_id="L2", opened=False,
                      kind="return", quantity=1, reason="核对已购商品规格", request_id=str(uuid4())),
                      first, 201).json()["claim"]["id"]

    def line_ticket(order, line, customer):
        return call(API + "/support/order-line-tickets", dict(order_id=order, line_id=line, issue="damage",
                    summary="商品包装有破损，需人工核对原有成交版本。",
                    confirmed=True, request_id=str(uuid4())), customer, 201).json()["ticket"]["id"]

    food = line_ticket("CO-1101", "L1", first)
    missing = line_ticket("CO-1102", "L2", second)
    legacy = line_ticket("CO-1002", "L2", second)
    ambiguous = call(API + "/support/tickets", dict(order_id="CO-1101", confirmed=True,
                     summary="整单需要人工核对。", request_id=str(uuid4())), first, 201).json()["ticket"]["id"]

    def ticket_path(number):
        return API + "/operator/order-line-tickets/" + number + "/product"

    def detail(path, container=None):
        for headers in (None, first, second):
            call(path, headers=headers, status=403)
        result = call(path, headers=operator)
        assert "no-store" in result.headers["Cache-Control"]
        response = result.json()
        return (response[container] if container else response)["product_detail"]

    return_path = "/api/operator/store-returns/" + store_return
    issue_path = "/api/operator/store-issues/" + issue_id
    returned = detail(return_path, "claim")
    issued = detail(issue_path, "issue")
    swapped = detail("/api/operator/store-exchanges/" + store_exchange, "claim")
    placed = {line["sku"]: line for line in order["lines"]}
    assert returned == issued
    assert returned["order_id"] == swapped["order_id"] == order_id
    for result, sku in ((returned, PHOTO_SKU), (swapped, RACK_SKU)):
        assert result["sku"] == result["line_id"] == sku
        for field in ("name", "attributes", "unit_price_cents", "quantity", "subtotal_cents"):
            assert result[field] == placed[sku][field], (field, result, placed[sku])
        assert result["catalogue"]["href"].endswith("#product/" + sku)
    assert returned["catalogue"]["photos"]
    for path, field in ((return_path, "claim"), (issue_path, "issue")):
        assert detail(path, field)["sku"] == PHOTO_SKU
        call(path + "?sku=" + RACK_SKU, headers=operator, status=404)
    case = detail(API + "/operator/claims/" + case_claim, "claim")
    assert (case["order_id"], case["line_id"], case["sku"], case["unit_price_cents"]) == ("CO-1101", "L2", "SKU203", 11900)
    assert case["catalogue"]["href"].endswith("#product/" + RACK_SKU)
    assert case["fields"]["折叠外厚"]["value"] == "78"
    food_detail = detail(ticket_path(food))
    assert food_detail["sku"] == "SKU201" and food_detail["fields"]["每盒独立袋数"]["value"] == 6
    unavailable = detail(ticket_path(missing))
    assert unavailable["sku"] == "SKU205" and not unavailable["fields"] and not unavailable["catalogue"]
    assert "L码" in unavailable["edition"]
    assert detail(ticket_path(legacy))["source"] == "case"
    assert detail(ticket_path(ambiguous)) is None
    call(ticket_path(food) + "?order_id=CO-1102&line_id=L2", headers=operator, status=400)
    call(ticket_path(str(uuid4())), headers=operator, status=404)
    call(API + "/orders/CO-1102", headers=first, status=404)
    private = call(ORDERS + "/detail?id=" + order_id, headers=first).json()["order"]
    assert all("product_detail" not in record for field in ("returns", "exchanges", "issues") for record in private[field])

    with sync_playwright() as playwright:
        for product, width in ((playwright.webkit, 320), (playwright.firefox, 1440)):
            with product.launch() as browser:
                page = browser.new_page(viewport={"width": width, "height": 850})
                page.goto(origin + "/operator")
                expect(page.get_by_role("tablist")).to_be_hidden()
                page.locator("#operator-key").fill(key)
                page.locator("#operator-unlock").click()
                page.get_by_role("tab", name="退换申请").click()
                page.locator("#claims-list").locator(f'[data-claim-id="{store_return}"] button').click()
                holder = page.locator("#claim-detail .operator-product-detail")
                expect(holder).to_contain_text(returned["name"])
                expect(holder).to_contain_text("原购 2 件")
                expect(holder).to_contain_text(f'¥{returned["subtotal_cents"] / 100:.2f}')
                expect(holder.locator("img")).to_be_visible()
                image = holder.locator("img").evaluate("img => img.decode().then(() => img.naturalWidth)")
                assert image > 0
                page.locator("#claim-action").select_option("approve")
                page.locator("#claim-note").fill("保留此条审批说明")
                with page.expect_popup() as opened:
                    holder.get_by_role("link", name="打开对应商城详情（新标签页）").click()
                shop = opened.value
                expect(shop.locator("#selected-title")).to_have_text(returned["name"])
                expect(shop.locator("#selected-scope")).to_have_attribute("data-sku", PHOTO_SKU)
                assert key not in shop.url and order_id not in shop.url and shop.evaluate("opener === null")
                shop.close()
                expect(page.locator("#claim-note")).to_have_value("保留此条审批说明")
                expect(page.locator("#claim-action")).to_have_value("approve")
                assert page.locator("#claim-editor").evaluate("dialog => dialog.scrollWidth <= dialog.clientWidth")
                page.locator("#claim-close").click()
                page.get_by_role("button", name="历史订单", exact=True).click()
                page.locator(f'[data-claim-id="{case_claim}"] button').click()
                expect(holder).to_contain_text("本行原实付 ¥119.00")
                holder.locator("summary").click()
                expect(holder.get_by_text("折叠外厚 · 78 mm")).to_be_visible()
                with page.expect_popup() as opened_case:
                    holder.get_by_role("link").click()
                shop = opened_case.value
                expect(shop.locator("#selected-title")).to_have_text(case["name"])
                expect(shop.locator("#selected-scope")).to_have_attribute("data-sku", RACK_SKU)
                shop.close()
                page.locator("#claim-close").click()
                page.get_by_role("tab", name="收货问题").click()
                page.locator(f'[data-issue-id="{issue_id}"] button').click()
                expect(page.locator("#issue-detail .operator-product-detail")).to_contain_text(returned["name"])
                page.locator("#issue-action").click()
                expect(page.locator("#issue-outcome")).to_have_text("已开始核实。")
                expect(page.locator("#issue-detail .operator-product-detail")).to_contain_text(PHOTO_SKU)
                page.locator("#issue-close").click()
                page.get_by_role("tab", name="客服工单").click()
                page.locator(f'[data-ticket-id="{missing}"] button').click()
                ticket_holder = page.locator("#operator-product-detail")
                expect(ticket_holder).to_contain_text("该成交规格暂无可核对的补充资料")
                expect(ticket_holder.get_by_role("link")).to_have_count(0)
                page.locator("#operator-message").fill("已核对当前工单所选成交版本。")
                if width == 320:
                    page.locator("#operator-resolve").click()
                    expect(page.locator("#operator-editor")).to_be_hidden()
                    page.get_by_role("group", name="工单状态").get_by_role("button", name="已处理").click()
                    page.locator(f'[data-ticket-id="{missing}"] button').click()
                    expect(ticket_holder).to_contain_text("SKU205")
                    expect(page.locator("#operator-message")).to_be_hidden()
                page.locator("#operator-close").click()
                page.locator("#operator-lock").click()
                expect(ticket_holder).to_be_empty()
                print(f"{product.name} {width} passed purchase evidence, exact storefront SKU, draft return and missing evidence", flush=True)
                # The second browser must exercise the same ticket in the queued state.
                if width == 320:
                    missing = line_ticket("CO-1102", "L2", second)
                    # The issue is now reviewing. Seed an independent issue for the next viewport.
                    issue_id = call(ORDERS + "/issue", {"order_id": order_id, "request": str(uuid4()),
                                    "sku": PHOTO_SKU, "issue": "shortage", "summary": "少件待核对。"},
                                    first).json()["order"]["issues"][0]["id"]
    print("HTTP passed case and store sources, linked and ambiguous tickets, role checks and cross-order isolation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    url = urlsplit(args.origin)
    if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost"} or url.port in (None, 8761, 8768):
        parser.error("Use an isolated local demo instance.")
    check(args.origin.rstrip("/"), args.key_file.read_text(encoding="utf-8-sig").strip())
