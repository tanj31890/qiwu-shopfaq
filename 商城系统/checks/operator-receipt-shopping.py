"""Exercise real operator transitions on a disposable, operator-enabled local shop."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


SKU = "RETAIL-kikkerland-44878903476281"
KINDS = [("webkit",320,"damage"), ("chromium",390,"shortage"), ("firefox",1440,"wrong_item")]


def verify(origin, key, record, engine, width, output):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        def enter():
            page = browser.new_page(viewport={"width":width,"height":844})
            page.goto(origin + "/operator")
            expect(page.locator("#operator-issues")).to_be_hidden()
            page.locator("#operator-key").fill(key)
            page.locator("#operator-unlock").click()
            page.get_by_role("tab", name="收货问题").click()
            search = page.locator("#issues-query")
            search.fill("不存在的收货问题")
            expect(page.locator("#issues-list article")).to_have_count(0)
            search.fill(record["name"])
            row = page.locator(f'[data-issue-id="{record["id"]}"]')
            expect(row).to_contain_text(record["summary"])
            search.fill(record["id"].lower())
            expect(page.locator("#issues-list article")).to_have_count(1)
            row.get_by_role("button",name="查看收货问题").click()
            expect(page.locator("#issue-detail")).to_contain_text(record["summary"])
            expect(page.locator("#issue-detail")).to_contain_text(record["sku"])
            product = page.locator("#issue-detail .operator-product-detail")
            expect(product).to_contain_text(record["order_id"])
            expect(product).to_contain_text(record["sku"])
            expect(product.get_by_role("link", name="打开对应商城详情（新标签页）")).to_have_attribute(
                "href", f'/shop#product/{record["sku"]}')
            return page

        page = enter()
        peer = enter() if width==390 else None
        button = page.locator("#issue-action")
        expect(button).to_have_text("开始核实")
        button.click()
        expect(page.locator("#issue-outcome")).to_have_text("已开始核实。")
        if peer:
            peer.locator("#issue-action").click()
            expect(peer.locator("#issue-outcome")).to_contain_text("工单已变化")
            expect(peer.locator("#issue-action")).to_have_text("记录处理结果")
            peer.close()
        expect(button).to_be_disabled()
        result = "已核对该商品的登记内容并联系顾客确认处理结果。"
        page.locator("#issue-note").fill(result)
        writes = []
        if width==390:
            def dropped(route):
                writes.append(route.request.post_data_json)
                if len(writes)==1:
                    assert route.fetch().ok
                    route.abort()
                else:
                    route.continue_()
            page.route("**/transition",dropped)
        button.click()
        if width==390:
            expect(button).to_have_text("重试原操作")
            expect(page.locator("#issue-note")).to_be_disabled()
            button.click()
        expect(page.locator("#issue-outcome")).to_contain_text("顾客可在订单中查看")
        if writes:
            assert len(writes)==2 and writes[0]==writes[1]
        expect(page.locator("#issue-detail")).to_contain_text(result)
        expect(page.locator("#issue-action")).to_be_hidden()
        assert page.evaluate("document.documentElement.scrollWidth===innerWidth")
        assert page.locator("#issue-editor").evaluate("d=>d.scrollWidth<=d.clientWidth")
        if output:
            page.screenshot(path=output/f"operator-receipt-{width}.png")
        page.locator("#issue-close").click()
        issues_panel = page.get_by_role("tabpanel", name="收货问题")
        issues_panel.get_by_role("button", name="待核实", exact=True).click()
        expect(page.locator("#issues-list article")).to_have_count(0)
        issues_panel.get_by_role("button", name="已处理", exact=True).click()
        expect(page.locator("#issues-list article")).to_have_count(1)
        page.locator("#operator-lock").click()
        expect(page.locator("#operator-issues")).to_be_hidden()
        expect(page.locator("#issues-list")).to_be_empty()
        print(f"{engine} {width}: search, two-stage handling, customer result and lock passed")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file",type=Path,required=True)
    parser.add_argument("--screenshots",type=Path)
    args=parser.parse_args()
    url=urlsplit(args.origin)
    if url.hostname not in ("localhost","127.0.0.1","::1") or url.scheme!="http" or not url.port or url.port in (8768,8761):
        parser.error("Use a disposable local shop with the operator workspace enabled.")
    origin=args.origin.rstrip("/")
    key=args.key_file.read_text(encoding="utf-8-sig").strip()
    archive=origin+"/api/operator/store-issues"
    assert requests.get(archive,timeout=10).status_code in (401,403)
    operator={"X-ShopFAQ-Operator":key}
    assert requests.get(archive,headers=operator,timeout=10).ok
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    def post(path,body,headers=None):
        response=requests.post(origin+"/api/store/"+path,json=body,headers=headers,timeout=15)
        response.raise_for_status()
        return response.json()
    token=post("demo-login",{"account":"demo-01"})["token"]
    customer={"Authorization":"Bearer "+token}
    order=post("demo-orders",{"request":str(uuid4()),"destination_id":"north-home","lines":[{"sku":SKU,"quantity":1}]},customer)["order"]
    receive_order(origin, order["id"], customer, key)
    messages={"damage":"收到后发现绘图工具外壳开裂。","shortage":"收到的绘图工具少了一枚齿轮。","wrong_item":"收到的工具和下单的商品不一致。"}
    for _,_,kind in KINDS:
        post("demo-orders/issue",{"order_id":order["id"],"sku":SKU,"issue":kind,"summary":messages[kind],"request":str(uuid4())},customer)
    issues=requests.get(archive,headers=operator,timeout=10).json()["issues"]
    by_kind={i["issue"]:i for i in issues if i["order_id"]==order["id"]}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(verify,origin,key,by_kind[kind],engine,width,args.screenshots) for engine,width,kind in KINDS]
        for job in jobs:
            job.result()
    detail=requests.get(origin+"/api/store/demo-orders/detail",params={"id":order["id"]},headers=customer,timeout=10).json()["order"]
    for record in detail["issues"]:
        assert record["status"]=="resolved" and record["revision"]==2
        assert record["created"] and [e["status"] for e in record["events"]]==["reviewing","resolved"]
