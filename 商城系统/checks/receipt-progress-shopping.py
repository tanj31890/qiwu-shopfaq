"""Read real per-item receipt reports through the storefront, using a disposable operator-enabled store."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


ITEM = "RETAIL-kikkerland-44878903476281"
OTHER = "RETAIL-eeboo-45853848371398"


def call(origin, path, body=None, headers=None):
    req = Request(origin + "/api/" + path, json.dumps(body).encode() if body is not None else None,
                  {"Content-Type": "application/json", **(headers or {})})
    with urlopen(req, timeout=30) as response:
        return json.load(response)


def fixtures(origin, key):
    token = call(origin, "store/demo-login", {"account":"demo-01"})["token"]
    buyer = {"Authorization":"Bearer " + token}
    def create(*skus):
        order = call(origin, "store/demo-orders", {"request":str(uuid4()), "destination_id":"north-home",
                     "lines":[{"sku":sku, "quantity":1} for sku in skus]}, buyer)["order"]
        receive_order(origin, order["id"], buyer, key)
        return order["id"]

    def report(order_id, sku, issue, summary):
        request = str(uuid4())
        order = call(origin,"store/demo-orders/issue",{"request":request, "order_id":order_id, "sku":sku,
                     "issue":issue, "summary":summary},buyer)["order"]
        return next(row for row in order["issues"] if row["request"] == request)

    def transition(row, action, note):
        return call(origin, "operator/store-issues/" + row["id"] + "/transition",
                    {"action":action,"expected_revision":row["revision"],"request_id":str(uuid4()),"note":note},
                    {"X-ShopFAQ-Operator":key})["issue"]

    first, second, empty, unrelated = create(OTHER, ITEM), create(ITEM), create(OTHER, ITEM), create(OTHER)
    pending = report(first, ITEM, "shortage", "包装里没有绘图齿轮。")
    done = report(first, ITEM, "damage", "绘图盒合页断裂。")
    done = transition(done, "start_review", "已开始核对您提交的合页照片。")
    done = transition(done, "resolve", "已与顾客确认更换外盒的处理方案。")
    review = report(second, ITEM, "wrong_item", "订单里收到另一种绘图套件。")
    review = transition(review, "start_review", "正在核对第二笔订单的商品编码。")
    other_line = report(empty, OTHER, "damage", "彩铅的笔盒有凹痕。")
    return buyer, (first, second, empty, unrelated), (pending, done, review, other_line)


def ask(page, origin, question, expected_id=None):
    page.goto(origin + "/#product/" + ITEM)
    page.locator("#ask-variant").click()
    field = page.locator("#product-question-input")
    field.fill(question)
    with page.expect_response(lambda r:r.url.endswith("/api/store/consult")) as response:
        field.press("Enter")
    result = response.value.json()
    assert result.get("after_sales_service") == "receipt_progress", result
    assert result.get("after_sales_issue_id") == expected_id, result
    link = page.get_by_role("link", name="查看已登记的问题",exact=True)
    expect(link).to_have_attribute("id","question-order-link")
    link.click()


def customer(origin, order_ids, records, engine, width, output):
    first, second, empty, unrelated = order_ids
    pending, done, review, other_line = records
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width":width,"height":844},reduced_motion="reduce")
        page.route("https://**/*",lambda route:route.abort())
        writes, errors = [], []
        page.on("request",lambda r:writes.append(r.url) if "/demo-orders" in r.url and r.method != "GET" else None)
        page.on("pageerror",lambda e:errors.append(str(e)))
        ask(page,origin,"之前登记的缺件问题有进展吗？")
        page.get_by_role("button",name="登录顾客一").click()
        def card(oid):
            return page.locator('[data-order-id="'+oid+'"]')
        def open_progress(oid):
            card(oid).get_by_role("button",name="查看已登记的问题",exact=True).click()
            expect(page.locator("#demo-line-issue-record-"+ITEM)).to_be_focused()
            expect(page.locator("#demo-order-detail .line-issue-entry")).to_have_count(0)
        modal = page.locator("#demo-order-detail")
        def verify_record(row, label):
            entry = modal.locator('[data-issue-id="'+row["id"]+'"]')
            expect(entry.locator(".issue-progress-state")).to_have_text(label)
            expect(entry).to_contain_text(row["summary"])
            for i,event in enumerate(row["events"]):
                item = entry.locator(".issue-progress-events li").nth(i)
                expect(item).to_contain_text(event["note"])
                expect(item.locator("time")).to_have_attribute("datetime",event["at"])
            expect(entry.locator(".issue-progress-events li")).to_have_count(len(row["events"]))
        expect(card(unrelated)).to_have_count(0)
        open_progress(first)
        verify_record(pending,"已登记 · 待核实")
        verify_record(done,"已处理")
        expect(modal.locator(".line-issue-record")).to_have_count(2)
        page.locator("#close-demo-detail").click()
        open_progress(second)
        verify_record(review,"核实中")
        expect(modal.locator(".line-issue-record")).to_have_count(1)
        page.locator("#close-demo-detail").click()
        open_progress(empty)
        expect(modal.locator(".issue-history-empty")).to_be_visible()
        expect(modal.locator(".line-issue-record")).to_have_count(0)
        expect(modal).not_to_contain_text(other_line["summary"])
        page.locator("#close-demo-detail").click()

        ask(page,origin,"工单 "+done["id"]+" 处理到哪一步了？",done["id"])
        login = page.get_by_role("button",name="登录顾客一")
        login.or_(card(first)).first.wait_for(state="visible")
        if login.is_visible():
            login.click()
        expect(page.locator("[data-order-id]")).to_have_count(1)
        for _ in range(2):
            open_progress(first)
            expect(modal.locator(".line-issue-record")).to_have_count(1)
            verify_record(done,"已处理")
            assert modal.locator(".sheet-scroll").evaluate("s=>s.scrollWidth<=s.clientWidth+1")
            if output:
                page.screenshot(path=output/f"receipt-progress-{engine}-{width}.png",animations="disabled")
            page.locator("#close-demo-detail").click()
        # An existing record on a different item is inaccessible through this SKU.
        page.goto(origin+"/after-sales?service=receipt_progress&sku="+ITEM+"&issue="+other_line["id"])
        empty_label = page.get_by_text("当前账号下未找到这件商品对应的工单。")
        login.or_(empty_label).first.wait_for(state="visible")
        if login.is_visible():
            login.click()
        expect(empty_label).to_be_visible()
        expect(page.locator("[data-order-id]")).to_have_count(0)
        assert not writes and not errors,(writes,errors)
        # The correct ticket number on the correct product is still scoped to the signed-in account.
        stranger = browser.new_page(viewport={"width":width,"height":844})
        stranger.goto(origin+"/after-sales?service=receipt_progress&sku="+ITEM+"&issue="+done["id"])
        stranger.get_by_role("button",name="登录顾客二").click()
        expect(stranger.get_by_text("当前账号下未找到这件商品对应的工单。")).to_be_visible()
        expect(stranger.locator("[data-order-id]")).to_have_count(0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-origin",required=True)
    parser.add_argument("--operator-key-file",type=Path,required=True)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    origin=args.isolated_origin.rstrip("/")
    url=urlsplit(origin)
    if (url.scheme!="http" or url.hostname not in {"localhost","127.0.0.1","::1"} or not url.port or
            url.port<1024 or url.port in {8761,8768} or url.username or url.password or url.path or url.fragment or url.query):
        parser.error("An isolated local operator-enabled store is required.")
    if args.output:
        args.output.mkdir(parents=True,exist_ok=True)
    buyer,orders,records=fixtures(origin,args.operator_key_file.read_text().strip())
    def snapshot():
        return [call(origin,"store/demo-orders/detail?id="+oid,headers=buyer)["order"] for oid in orders]
    before=snapshot()
    for engine,width in (("chromium",390),("webkit",320)):
        customer(origin,orders,records,engine,width,args.output)
    assert snapshot()==before
    print("Passed mobile receipt inquiry on Chromium and WebKit: three states, notes and timestamps, multiple orders and items, repeated lookup, empty, exact ID and account isolation; zero customer writes.")


if __name__=="__main__":
    main()
