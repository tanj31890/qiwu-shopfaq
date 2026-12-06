"""Run a real two-line shopping journey on a disposable local storefront."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,urlopen

from playwright.sync_api import expect,sync_playwright

SHIRT="RETAIL-primary-43821397606459"
KIT="RETAIL-kikkerland-44878903476281"
QUERY="儿童格纹法兰绒长袖衬衫"
QUESTION="这个码给孩子留两件，两件一起多少钱？衣服标签上写的是棉吗？"
ISSUE="实收绘图套件，清单上写有十一枚绘图齿轮，我点了一遍只有十枚，少的这枚能登记吗？"


def api(origin,path,data=None,token=None):
    h={"Content-Type":"application/json"}
    if token: h["Authorization"]="Bearer "+token
    req=Request(origin+"/api/store/"+path,json.dumps(data).encode() if data is not None else None,h)
    with urlopen(req,timeout=55) as r:
        return json.load(r)


def quote_text(cents):
    return f"¥{cents/100:.2f}"


def journey(origin,engine,width,account,latest=None):
    catalog=api(origin,"catalogue")["products"]
    offers={v["id"]:(p,v) for p in catalog for v in p["variants"]}
    shirt,shirt_offer=offers[SHIRT]
    kit,kit_offer=offers[KIT]
    total=shirt_offer["price_cents"]*2+kit_offer["price_cents"]
    initial=api(origin,"availability",{"ids":[SHIRT,KIT]})["stock"]
    token=api(origin,"demo-login",{"account":"demo-0"+str(account)})["token"]
    errors,writes=[],[]
    with sync_playwright() as pw,getattr(pw,engine).launch() as browser:
        page=browser.new_page(viewport={"width":width,"height":850},reduced_motion="reduce")
        page.route("https://**/*",lambda route:route.abort())
        page.on("pageerror",lambda error: errors.append(str(error)))
        page.on("request",lambda req:writes.append((urlsplit(req.url).path,req.post_data_json)) if
                req.method=="POST" and urlsplit(req.url).path in {
                    "/api/store/demo-orders","/api/store/demo-orders/issue","/api/store/demo-orders/return"
                } else None)

        def width_safe():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        def open_product(name,pick_brand=False):
            page.goto(origin+"/",wait_until="networkidle")
            page.locator("#store-query").fill(name)
            page.locator("#store-search button[type=submit]").click()
            result=page.locator("#store-list .store-item").filter(has_text=name).first
            expect(result).to_be_visible()
            if pick_brand:
                toggle=page.locator("#market-filter-toggle")
                if toggle.is_visible() and toggle.get_attribute("aria-expanded")!="true":
                    toggle.click()
                page.locator("#store-category").select_option(shirt["category"])
                page.locator("#store-brand").select_option(shirt["brand"])
                expect(page.locator("#store-brand")).to_have_value(shirt["brand"])
                expect(result).to_be_visible()
                done=page.locator("#view-filter-results")
                if done.is_visible():
                    done.click()
            result.click()
            expect(page.locator("#selected-title")).to_have_text(name)
            width_safe()

        def ask(question):
            page.locator("#ask-variant").click()
            field=page.locator("#product-question-input")
            field.fill(question)
            for _ in range(5):
                with page.expect_response(lambda r:r.url.endswith("/api/store/consult"),timeout=90000) as event:
                    field.press("Enter")
                answer=event.value.json()
                if not answer.get("model_preparing"):
                    break
                page.locator("#product-status[data-searching]").wait_for(state="detached")
            assert not answer.get("model_preparing"),answer
            page.locator("#product-status[data-searching]").wait_for(state="detached")
            return event.value.request.post_data_json,answer

        open_product(shirt["name"],pick_brand=True)
        page.locator('#variant-options button[data-axis="尺码"][data-value="4"]').click()
        expect(page).to_have_url(re.compile(r"#product/"+SHIRT+r"$"))
        page.locator("#quantity-plus").click()
        expect(page.locator("#product-quantity")).to_have_value("2")
        payload,advice=ask(QUESTION)
        assert payload["sku"]==SHIRT and payload["quantity"]==2,payload
        assert advice.get("buying",{}).get("subtotal_cents")==shirt_offer["price_cents"]*2,advice
        consult=page.locator("#product-consult")
        expect(consult).to_contain_text(quote_text(shirt_offer["price_cents"]*2),use_inner_text=True)
        field=consult.locator('button[data-field="品牌页标示成分"]').first
        if "100% 棉" not in consult.inner_text():
            field.click()
        expect(consult).to_contain_text("100% 棉",use_inner_text=True)
        assert not writes
        print(engine,"filtered clothing quote verified",flush=True)
        page.locator("#save-selection").click()
        # The next search starts with a full document reload. Verify the
        # shopper's save has been acknowledged before discarding that document.
        expect(page.locator("#view-saved-after-add")).to_be_visible()

        open_product(kit["name"])
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku",KIT)
        page.locator("#save-selection").click()
        page.locator("#open-selection").click()
        sheet=page.locator("#saved-dialog")
        expect(sheet).to_contain_text(shirt["name"])
        expect(sheet).to_contain_text(kit["name"])
        expect(sheet).to_contain_text(quote_text(total))
        page.locator("#begin-checkout").click()
        page.get_by_role("button",name="登录顾客"+("一" if account==1 else "二")).click()
        expect(page.locator("#checkout-lines")).to_contain_text(quote_text(total))
        if latest:
            assert not page.locator(f'[data-order-id="{latest}"]').count()
            assert latest not in {r["id"] for r in api(origin,"demo-orders",token=token)["orders"]}
        expect(page.locator("#checkout-lines")).to_contain_text(shirt["name"])
        expect(page.locator("#checkout-lines")).to_contain_text(kit["name"])
        print(engine,"two lines in checkout",flush=True)
        place=page.locator("#submit-demo-order")
        expect(place).to_be_enabled()
        assert not writes
        confirmed=[]

        def committed_but_interrupted(route):
            result=route.fetch()
            assert result.ok,result.status
            confirmed.append(result.json()["order"]["id"])
            route.abort()

        # Suppress one successful response to verify request recovery inside the UI.
        page.route("**/api/store/demo-orders",lambda r: committed_but_interrupted(r) if r.request.method=="POST" else r.continue_(),times=1)
        with page.expect_request(lambda r:r.method=="POST" and r.url.endswith("/api/store/demo-orders")):
            place.click()
        expect(page.locator("#open-submitted-order")).to_be_visible(timeout=25000)
        [order_id]=confirmed
        assert len(writes)==1,writes
        persisted=api(origin,"demo-orders/detail?id="+order_id,token=token)["order"]
        assert persisted["total_cents"]==total,persisted
        assert {(r["sku"],r["quantity"]) for r in persisted["lines"]}=={(SHIRT,2),(KIT,1)}
        stock=api(origin,"availability",{"ids":[SHIRT,KIT]})["stock"]
        assert stock[SHIRT]==initial[SHIRT]-2 and stock[KIT]==initial[KIT]-1
        page.locator("#open-submitted-order").click()
        modal=page.locator("#demo-order-detail")
        expect(modal).to_be_visible()
        for step in ("发货","派送","确认收货"):
            with page.expect_response(lambda r:r.url.endswith("/demo-orders/advance")) as result:
                modal.get_by_role("button",name=step,exact=True).click()
            assert result.value.ok
        expect(modal.locator(".order-timeline li")).to_have_count(4)
        page.goto(origin+"/#product/"+KIT)
        request,answer=ask(ISSUE)
        assert request["sku"]==KIT and answer.get("after_sales_service")=="shortage",answer
        page.locator("#question-order-link").click()
        row=page.locator(f'[data-order-id="{order_id}"]')
        login=page.get_by_role("button",name="登录顾客"+("一" if account==1 else "二"))
        expect(login.or_(row).first).to_be_visible(timeout=15000)
        if login.is_visible():
            login.click()
        expect(row).to_have_attribute("data-stage","received",timeout=15000)
        row.get_by_role("button",name="登记少件或缺配件",exact=True).click()
        target=modal.locator(f'[data-line-sku="{KIT}"] .line-issue-entry')
        other=modal.locator(f'[data-line-sku="{SHIRT}"] .line-issue-entry')
        expect(target.locator("select")).to_have_value("shortage")
        expect(target.locator("textarea")).to_have_value(ISSUE)
        expect(other.locator("textarea")).to_have_value("")
        assert len(writes)==1,writes
        with page.expect_response(lambda r:r.url.endswith("/demo-orders/issue")) as issued:
            target.get_by_role("button",name="确认登记",exact=True).click()
        assert issued.value.ok
        expect(modal.locator(f'[data-line-sku="{KIT}"] .line-issue-record')).to_contain_text("待核实")
        expect(modal.locator(f'[data-line-sku="{SHIRT}"] .line-issue-record')).to_have_count(0)
        width_safe()
        assert modal.locator(".sheet-scroll").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        assert not errors,errors
    end=api(origin,"demo-orders/detail?id="+order_id,token=token)["order"]
    assert len(end["issues"])==1 and end["issues"][0]["sku"]==KIT
    print(engine,width,"search, SKU, source, price, cart, recovery, delivery and order-bound support passed",flush=True)
    return dict(engine=engine,width=width,order=order_id,total_cents=total,
                lines={SHIRT:2,KIT:1},sales_issue_sku=KIT,checkout_posts=1,
                department=shirt["category"],brand=shirt["brand"],network_response_lost=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--isolated-origin",required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--single",choices=["webkit","firefox"])
    args=ap.parse_args()
    origin=args.isolated_origin.rstrip("/")
    url=urlsplit(origin)
    if url.scheme!="http" or url.hostname!="127.0.0.1" or not url.port or url.port in (8761,8768) or url.path or url.query or url.fragment:
        ap.error("Provide a disposable loopback store.")
    configs=(("webkit",320,1),("firefox",1440,2))
    rows=[]
    for engine,width,account in configs:
        if args.single and args.single!=engine: continue
        rows.append(journey(origin,engine,width,account,rows[-1]["order"] if rows else None))
    args.output.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
