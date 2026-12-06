"""Exercise prepaid and checkout orders through the same customer workflows."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
LAMP = "RETAIL-pablo-52169678946584"
LIST = "/api/store/orders"
CLAIMS = "/api/commerce/after-sales/claims"


def detail(origin, auth, order_id):
    return store.call(origin, LIST + "/detail?id=" + order_id, headers=auth)["order"]


def consult(origin, auth, order_id, sku, question, *, status=200, **options):
    return store.call(origin, LIST + "/consult", dict(order_id=order_id, sku=sku, question=question, **options),
                      auth, status)


def api_orders(origin, operator):
    accounts = {index: store.customer(origin,index) for index in (1,2)}
    fresh = store.order(origin,accounts[1],[(LAMP,1)],received=True)
    for customer, count in ((1,5),(2,6)):
        auth = accounts[customer]
        current = store.call(origin,LIST,headers=auth)["orders"]
        saved = [order for order in current if order.get("initial_purchase")]
        raw = store.call(origin,"/api/commerce/orders",headers=auth)["orders"]
        assert len(saved) == count
        assert {order["id"] for order in saved} == {order["id"] for order in raw if order["paid"]}
        assert len({order["id"] for order in current}) == len(current)
        assert (fresh["id"] in {order["id"] for order in current}) == (customer == 1)
        for order in saved:
            view = detail(origin,auth,order["id"])
            snapshot = next(row for row in raw if row["id"]==order["id"])
            assert view["total_cents"] == snapshot["paid_cents"]
            for line in view["lines"]:
                sku = line["sku"]
                query = consult(origin,auth,order["id"],sku,"核对成交规格")
                assert line["name"] in query["text"] and query["source"] == "商城订单成交记录"
                facts = consult(origin,auth,order["id"],sku,"现在还在退货期限里吗")
                prediction = line["service"]["return"]
                assert (prediction["deadline"] or prediction["reasons"][0]) in facts["text"], (view["id"],sku,facts)
        print(customer, f"{count} prepaid orders and all {sum(len(o['lines']) for o in saved)} lines checked",flush=True)

    auth = accounts[1]
    receipt = consult(origin,auth,"CO-1101","L2","这个包裹单号是什么")
    assert "DEMO-O1101-2" in receipt["text"] and "DEMO-O1101-1" not in receipt["text"]
    course_line = consult(origin,auth,"CO-1101","L3","把这单和商品说明归纳一下")
    assert "¥231.80" in course_line["text"] and "前开襟按扣" in course_line["text"], course_line
    reply = consult(origin,auth,"CO-1101","L3","按说明这个怎么穿")
    assert "前开襟按扣" in reply["text"] and any(part["method"]=="model" for part in reply["parts"]), reply
    reply = consult(origin,auth,"CO-1101","L3","在哪里写的？",previous_question=reply["context_question"])
    assert "前开襟按扣" in reply["text"]
    assert "未单列颜色" in consult(origin,auth,"CO-1101","L3","收到的现在是什么颜色")["text"]
    missing = consult(origin,auth,"CO-1101","L2","每套有几个衣架")
    assert "没有列明每套衣架的数量" in missing["text"], missing
    assert "人工核对商品和包装状态" in consult(origin,auth,"CO-1101","L1","拆封后能退吗")["text"]
    consult(origin,accounts[2],"CO-1101","L3","查这单账单",status=404)
    consult(origin,accounts[2],"CO-1008","L1","查这单账单",status=404)
    consult(origin,auth,"CO-1101","L9","查这单账单",status=404)
    assert consult(origin,auth,"CO-1101","L3","查 CO-1102 的退款",status=200)["method"]=="scope"
    transit = consult(origin,accounts[2],"CO-1004","L1","还能退吗")
    assert "尚无有效签收记录" in transit["text"]
    lamp = consult(origin,auth,fresh["id"],LAMP,"按说明要怎么充电")
    assert "USB-C" in lamp["text"] and lamp["parts"][0]["url"].startswith("https://pablodesigns.com/")
    print("Same consultation endpoint, brand manual, model answers, partial receipt and account isolation passed",flush=True)

    order_id, line_id = "CO-1105","L1"
    identifier = str(uuid4())
    body = dict(order_id=order_id,sku=line_id,quantity=1,opened=True,kind="return")
    quote = store.call(origin,LIST+"/after-sales-quote",body,auth)["quote"]
    assert "opened" in quote["reason_codes"]
    body.pop("kind")
    body.update(opened=False,reason="核对退货链路",request=identifier)
    order = store.call(origin,store.ORDERS+"/return",body,auth)["order"]
    record = order["returns"][0]
    assert record["request"]==identifier
    same = store.call(origin,store.ORDERS+"/return",body,auth)["order"]
    assert [row["id"] for row in same["returns"]] == [record["id"]]
    assert "没有已记录" in consult(origin,auth,order_id,line_id,"退款到了吗")["text"]
    custodian = {"X-ShopFAQ-Operator":operator}
    claim = record
    for action, fields in (("approve",{}),("receive",{"quantity_received":1}),("complete",{})):
        claim = store.call(origin,"/api/commerce/operator/claims/"+claim["id"]+"/transition",dict(
            action=action,note="验收核对",expected_revision=claim["revision"],request_id=str(uuid4()),**fields),
            custodian)["claim"]
    revised = detail(origin,auth,order_id)["returns"][0]
    assert revised["id"] == claim["id"] and revised["status"] == "completed"
    amount = f"¥{revised['ledger'][0]['amount_cents']/100:.2f}"
    assert amount in consult(origin,auth,order_id,line_id,"实际退了多少款")["text"]
    issue = dict(order_id="CO-1101",sku="L1",issue="unsure",summary="食品退换条件请核对",request=str(uuid4()))
    issue_id = store.call(origin,store.ORDERS+"/issue",issue,auth)["order"]["issues"][0]["id"]
    preserved = store.call(origin,"/api/commerce/support/order-line-tickets",headers=auth)["tickets"]
    assert issue_id in {ticket["id"] for ticket in preserved}
    print("Policy preview, request deduplication, operator refund ledger and original issue queue passed",flush=True)


def browser_orders(origin, engine, width, customer):
    login = "一" if customer==1 else "二"
    order_id = "CO-1101" if customer==1 else "CO-1104"
    sku = "L2"
    with engine.launch() as browser:
        page = browser.new_page(viewport={"width":width,"height":850}, reduced_motion="reduce")
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(origin+"/after-sales",wait_until="networkidle")
        page.get_by_role("button",name="登录顾客"+login,exact=True).click()
        expect(page.get_by_role("heading",name="商城订单与售后")).to_be_visible()
        expect(page.get_by_text("示例订单与售后",exact=True)).to_have_count(0)
        expect(page.locator("#workspace")).to_be_hidden()
        row = page.locator(f'[data-order-id="{order_id}"]')
        row.get_by_role("button",name="售后与咨询",exact=True).click()
        dialog = page.get_by_role("dialog",name="订单详情")
        lane = dialog.get_by_role("region",name="售后与咨询")
        lane.get_by_label("选择本单商品").select_option(sku)
        lane.get_by_role("button",name="核对成交规格").click()
        expect(lane.locator(".demo-consult-reply")).to_contain_text("商城订单成交记录")
        expect(lane.get_by_text("客服回复",exact=True)).to_be_visible()
        consult_tab = dialog.get_by_role("tab",name="商品咨询")
        order_tab = dialog.get_by_role("tab",name="订单与物流")
        service_tab = dialog.get_by_role("tab",name="售后办理")
        expect(consult_tab).to_have_attribute("aria-selected","true")
        expect(dialog.get_by_role("heading",name="订单商品")).to_be_hidden()
        consult_tab.press("ArrowRight")
        expect(order_tab).to_be_focused()
        expect(order_tab).to_have_attribute("aria-selected","true")
        expect(dialog.get_by_role("heading",name="订单商品")).to_be_visible()
        expect(dialog.get_by_role("heading",name="配送进度")).to_be_visible()
        order_tab.press("Home")
        expect(consult_tab).to_be_focused()
        expect(lane.get_by_label("选择本单商品")).to_have_value(sku)
        expect(lane.locator(".demo-consult-reply")).to_contain_text("商城订单成交记录")
        lane.get_by_role("button",name="申请退货",exact=True).click()
        expect(service_tab).to_have_attribute("aria-selected","true")
        expect(lane).to_be_hidden()
        form = dialog.locator("form.demo-return-form")
        expect(form.get_by_label("选择商品")).to_have_value(sku)
        form.get_by_label("商品包装状态").select_option("true")
        form.get_by_label("退货原因").fill("验证当前成交规格的售后申请")
        form.get_by_role("button",name="提交退货申请").click()
        expect(form).to_contain_text("该条款要求商品保持未拆封")
        form.get_by_label("商品包装状态").select_option("false")
        form.get_by_role("button",name="提交退货申请").click()
        record = dialog.locator("[data-service-kind=return]").filter(has_text="验证当前成交规格的售后申请")
        expect(record).to_be_visible()
        record.get_by_role("button",name="撤回申请").click()
        record.get_by_role("button",name="确认撤回").click()
        expect(record).to_contain_text("已撤回")
        assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
        assert not errors,errors
    print(engine.name,width,"shared list, query, policy form and withdrawal passed",flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file",type=Path,required=True)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    target = urlsplit(origin)
    if target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port or target.port in (8761,8768):
        parser.error("run test mutations in a disposable loopback store")
    api_orders(origin,args.key_file.read_text("ascii").strip())
    with sync_playwright() as pw:
        browser_orders(origin,pw.webkit,320,1)
        browser_orders(origin,pw.firefox,1440,2)

