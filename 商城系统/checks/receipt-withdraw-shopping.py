"""Verify customer withdrawal and operator visibility on an isolated receipt queue."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


SKU = "RETAIL-kikkerland-44878903476281"
CASES = [("webkit", 320, "shortage"), ("chromium", 390, "damage"), ("firefox", 1440, "wrong_item")]


def post(url, data, headers=None):
    result = requests.post(url, json=data, headers=headers, timeout=15)
    result.raise_for_status()
    return result.json()


def verify(origin, record, engine, width, key, output):
    operator = {"X-ShopFAQ-Operator":key}
    def transition(action, revision):
        return post(origin+"/api/operator/store-issues/"+record["id"]+"/transition", {
            "action":action, "expected_revision":revision, "request_id":str(uuid4()),
            "note":"已向顾客说明核实结果。" if action=="resolve" else ""
        }, operator)
    if width != 320:
        transition("start_review", 0)
    with sync_playwright() as pw, getattr(pw,engine).launch() as browser:
        page = browser.new_page(viewport={"width":width,"height":844}, reduced_motion="reduce")
        payloads = []
        errors = []
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        page.goto(origin+"/after-sales?"+urlencode({"sku":SKU,"service":"receipt_progress","issue":record["id"]}))
        page.get_by_role("button",name="登录顾客一").click()
        page.get_by_role("button",name="查看已登记的问题").click()
        entry = page.locator('[data-issue-id="'+record["id"]+'"]')
        expect(entry).to_contain_text(record["summary"])
        withdraw = entry.get_by_role("button",name="撤回登记",exact=True)
        def intercept(route):
            payloads.append(route.request.post_data_json)
            if width==390 or (width==320 and len(payloads)==1):
                if width==390:
                    assert route.fetch().ok
                route.abort()
            else:
                route.continue_()
        page.route("**/withdraw-issue",intercept)
        withdraw.click()
        keep = entry.get_by_role("button",name="保留登记")
        expect(keep).to_be_focused()
        keep.click()
        expect(withdraw).to_be_focused()
        assert not payloads
        withdraw.click()
        if width==1440:
            transition("resolve",1)
        confirm = entry.get_by_role("button",name="确认撤回")
        confirm.click()
        if width==320:
            expect(entry).to_contain_text("可在这里重试")
            confirm.click()
        state = "已处理" if width==1440 else "顾客已撤回"
        expect(entry.locator(".issue-progress-state")).to_have_text(state)
        expect(entry.locator(".issue-progress-events")).to_contain_text(state)
        expect(withdraw).to_have_count(0)
        expect(entry).to_be_focused()
        if width==1440:
            expect(page.locator("#demo-detail-status")).to_contain_text("变化")
        assert len(payloads)==(2 if width==320 else 1)
        assert all(p==payloads[0] for p in payloads)
        assert set(payloads[0])=={"order_id","issue_id","request_id","expected_revision"}
        assert payloads[0]["issue_id"]==record["id"] and payloads[0]["order_id"]==record["order_id"]
        assert payloads[0]["expected_revision"]==(0 if width==320 else 1)
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        if output:
            page.screenshot(path=output/f"customer-withdraw-{width}.png")
        staff=browser.new_page(viewport={"width":width,"height":844})
        staff.goto(origin+"/operator")
        staff.locator("#operator-key").fill(key)
        staff.locator("#operator-unlock").click()
        staff.get_by_role("tab", name="收货问题").click()
        staff.locator("#issues-query").fill(record["id"])
        staff.get_by_role("tabpanel", name="收货问题").get_by_role("button", name=state, exact=True).click()
        row=staff.locator("#issues-list article")
        expect(row).to_have_count(1)
        expect(row).to_contain_text(state)
        row.get_by_role("button",name="查看收货问题").click()
        expect(staff.locator("#issue-detail")).to_contain_text(record["summary"])
        expect(staff.locator("#issue-detail ol")).to_contain_text(state)
        expect(staff.locator("#issue-action")).to_be_hidden()
        if output and width==390:
            staff.screenshot(path=output/"operator-withdraw-390.png")
        assert not errors, errors
        print(f"{engine} {width}: cancelled confirmation, customer status, history and operator filter passed")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file",type=Path,required=True)
    parser.add_argument("--screenshots",type=Path)
    args=parser.parse_args()
    url=urlsplit(args.origin)
    if url.hostname not in ("localhost","127.0.0.1","::1") or url.scheme!="http" or not url.port or url.port in (8768,8761):
        parser.error("Use an isolated local shop with operator access.")
    origin=args.origin.rstrip("/")
    key=args.key_file.read_text(encoding="utf-8-sig").strip()
    queue=origin+"/api/operator/store-issues"
    operator={"X-ShopFAQ-Operator":key}
    assert requests.get(queue,headers=operator,timeout=12).ok
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    base=origin+"/api/store/"
    token=post(base+"demo-login",{"account":"demo-01"})["token"]
    customer={"Authorization":"Bearer "+token}
    order=post(base+"demo-orders",{"request":str(uuid4()),"destination_id":"north-home","lines":[{"sku":SKU,"quantity":1}]},customer)["order"]
    receive_order(origin, order["id"], customer, key)
    for _,_,kind in CASES:
        post(base+"demo-orders/issue",{"order_id":order["id"],"sku":SKU,"issue":kind,
            "summary":{"shortage":"绘图套件里少了一枚齿轮。","damage":"收到时工具外壳有裂纹。","wrong_item":"收到的不是所选的绘图套件。"}[kind],"request":str(uuid4())},customer)
    issues=requests.get(queue,headers=operator,timeout=12).json()["issues"]
    records={i["issue"]:i for i in issues if i["order_id"]==order["id"]}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(verify,origin,records[kind],engine,width,key,args.screenshots) for engine,width,kind in CASES]
        for job in jobs:
            job.result()
    order_after=requests.get(base+"demo-orders/detail",params={"id":order["id"]},headers=customer,timeout=12).json()["order"]
    assert order_after["lines"]==order["lines"] and not order_after["returns"] and not order_after["exchanges"]
    for row in order_after["issues"]:
        statuses=[e["status"] for e in row["events"]]
        assert statuses=={"shortage":["withdrawn"],"damage":["reviewing","withdrawn"],"wrong_item":["reviewing","resolved"]}[row["issue"]]
