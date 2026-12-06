"""Test scoped drafts and confirmed partial changes on a disposable demo store."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


journey_file=Path(__file__).with_name("store-journey.py")
if not journey_file.is_file():
    journey_file=Path("work/v169-frontend/checks/store-journey.py")
spec=spec_from_file_location("journey",journey_file)
journey=module_from_spec(spec)
spec.loader.exec_module(journey)
api=journey.api
SHIRT,KIT=journey.SHIRT,journey.KIT


def check(origin, engine, width, account, earlier_id=None):
    credential=api(origin,"demo-login",{"account":f"demo-0{account}"})["token"]
    inventory=lambda:api(origin,"availability",{"ids":[SHIRT,KIT]})["stock"]
    before=inventory()
    data={"request":str(uuid4()),"lines":[{"sku":SHIRT,"quantity":4},{"sku":KIT,"quantity":1}]}
    order=api(origin,"demo-orders",data,credential)["order"]
    order_id=order["id"]
    detail=lambda:api(origin,"demo-orders/detail?id="+order_id,token=credential)["order"]
    after_place=inventory()
    assert after_place=={SHIRT:before[SHIRT]-4,KIT:before[KIT]-1}
    writes,errors=[],[]
    with engine.launch() as browser:
        page=browser.new_page(viewport={"width":width,"height":850},reduced_motion="reduce")
        page.route("https://**/*",lambda r:r.abort())
        page.on("pageerror",lambda error:errors.append(str(error)))
        write_paths={"/api/store/demo-orders/"+x for x in ("cancel","cancel-line","return","exchange","issue")}
        page.on("request",lambda req:writes.append((urlsplit(req.url).path,req.post_data_json))
                if req.method=="POST" and urlsplit(req.url).path in write_paths else None)
        dialog=page.locator("#demo-order-detail")
        row=page.locator(f'[data-order-id="{order_id}"]')
        login=page.get_by_role("button",name="登录顾客"+("一" if account==1 else "二"))

        def authenticate():
            expect(login.or_(row).first).to_be_visible(timeout=15000)
            if login.is_visible():
                login.click()
            expect(row).to_be_visible()
            if earlier_id:
                expect(page.locator(f'[data-order-id="{earlier_id}"]')).to_have_count(0)

        def open_service(question, service, expected_count, button_name):
            page.goto(origin+"/#product/"+SHIRT,wait_until="networkidle")
            page.locator("#ask-variant").click()
            field=page.locator("#product-question-input")
            field.fill(question)
            with page.expect_response(lambda r:r.url.endswith("/api/store/consult")) as reply:
                field.press("Enter")
            answer=reply.value.json()
            assert answer.get("after_sales_service")==service and answer.get("after_sales_quantity")==expected_count,answer
            page.locator("#question-order-link").click()
            authenticate()
            row.get_by_role("button",name=button_name,exact=True).click()
            expect(dialog).to_be_visible()

        open_service("我这单还没发货，想取消其中两件衬衫，剩下的保留。","cancel_line",2,"取消这件商品的部分数量")
        target=dialog.locator(f'[data-line-sku="{SHIRT}"] .cancel-line')
        expect(target.locator("input")).to_have_value("2")
        expect(target.locator("input")).to_be_visible()
        expect(target).to_contain_text("此规格保留 2 件")
        expect(dialog.locator(f'[data-line-sku="{KIT}"] .cancel-line')).not_to_have_attribute("open","")
        assert not writes and detail()["lines"]==order["lines"]

        def lose_success(route):
            assert route.fetch().ok
            route.abort()

        if engine.name=="webkit":
            page.route("**/demo-orders/cancel-line",lose_success,times=1)
        target.get_by_role("button",name="确认取消所选数量").click()
        expect(page.locator("#demo-detail-status")).to_contain_text("所选数量已取消",timeout=20000)
        assert len(writes)==1 and writes[0][1]["sku"]==SHIRT and writes[0][1]["quantity"]==2,writes
        order=detail()
        assert len(order["line_cancellations"])==1
        assert {line["sku"]:line["quantity"] for line in order["lines"]}=={SHIRT:2,KIT:1}
        after_cancel=inventory()
        assert after_cancel=={SHIRT:after_place[SHIRT]+2,KIT:after_place[KIT]}

        receive_order(origin, order_id, credential)
        open_service("已经收到货了，这款想退三件，怎么申请？","return",3,"退货服务")
        expect(dialog.locator("#demo-return-quantity")).to_have_value("")
        expect(dialog.locator("#demo-return-consult-count")).to_contain_text("最多可退 2 件")
        dialog.get_by_role("button",name="提交退货申请",exact=True).click()
        assert len(writes)==1 and not detail()["returns"]

        page.goto(origin+"/after-sales?sku="+SHIRT+"&service=return&quantity=8#consult-unbound",wait_until="networkidle")
        authenticate()
        row.get_by_role("button",name="退货服务",exact=True).click()
        expect(dialog.locator("#demo-return-quantity")).to_have_value("1")
        assert len(writes)==1

        open_service("刚收到货，想退其中两件这款衬衫，其他东西我留下。","return",2,"退货服务")
        form=dialog.locator(".demo-return-form")
        expect(form.locator("select")).to_have_value(SHIRT)
        expect(form.locator("#demo-return-quantity")).to_have_value("2")
        expect(form.locator("textarea")).to_have_value("")
        assert len(writes)==1
        form.locator("textarea").fill("试穿后不合适")
        form.get_by_role("button",name="提交退货申请",exact=True).click()
        expect(page.locator("#demo-detail-status")).to_contain_text("退货申请已登记")
        assert len(writes)==2 and writes[1][1]["sku"]==SHIRT and writes[1][1]["quantity"]==2,writes
        final=detail()
        assert [(entry["sku"],entry["quantity"]) for entry in final["returns"]]==[(SHIRT,2)]
        assert final["lines"]==order["lines"] and not final["exchanges"] and not final["issues"]
        assert inventory()==after_cancel
        assert dialog.locator(".sheet-scroll").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        assert not errors,errors
    print(engine.name,width,"scoped draft, cancel recovery, limit and return verified",flush=True)
    return dict(browser=engine.name,width=width,order=order_id,cancelled=2,returned=2,unrelated_line_preserved=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--isolated-origin",required=True)
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    origin=args.isolated_origin.rstrip("/")
    url=urlsplit(origin)
    if url.scheme!="http" or url.hostname!="127.0.0.1" or not url.port or url.port in (8761,8768) or url.path or url.query or url.fragment:
        ap.error("Provide a disposable loopback store.")
    with sync_playwright() as pw:
        phone=check(origin,pw.webkit,320,1)
        desktop=check(origin,pw.firefox,1440,2,phone["order"])
    args.output.write_text(json.dumps([phone,desktop],ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
