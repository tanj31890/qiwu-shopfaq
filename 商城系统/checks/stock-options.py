"""Exercise selected-product inventory, reserved units and distinct attributes."""

import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "work" / "v169-recovery"))
from stock_options import available, request


def read(origin, route, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    with urlopen(Request(origin+route,body,{"Content-Type":"application/json"}),timeout=60) as response:
        return json.load(response)


def reservations():
    def offer(sku, colour, size, stock, **extras):
        return dict(id=sku,attributes={"颜色":colour,"尺码":size,**extras},stock=stock)

    current = offer("a","白","S",5)
    siblings = [current,offer("b","红","S",4),offer("c","紫","S",5),offer("d","蓝","M",50),
                offer("e","绿","S",50,包装="礼盒")]
    query = request("同尺码还有别的颜色有货吗？")
    held = {"b":3,"c":3}
    assert available(query,current,siblings,held,2)["choices"] == [{"sku":"c","stock":2}]
    assert not available(query,current,siblings,held,3)["choices"]
    dual = request("我就想要现在这个尺码和颜色，能直接买到吗？要换颜色的话有哪款还有货？")
    result = available(dual, current, siblings, {**held, "a":5}, 2)
    assert result["selected_stock"] == 0 and result["choices"] == [{"sku":"c","stock":2}]
    for question in ("这款多少钱？换颜色的话哪款有货？","什么颜色更便宜？","哪个颜色有货而且明天能到？","红色有库存吗？",
                     "现货尺码里有没有身高110能穿的？","哪些颜色没有库存？","现货颜色够买两三件吗？",
                     "哪些尺码不能买五件？","红色能买2件吗？","哪些颜色能买两件，多少钱？",
                     "买两件，买三件，哪些颜色有货？"):
        assert request(question) is None, question
    counted = request("买两件，保留这个尺码，其他哪些颜色有现货？")
    assert counted["requested_quantity"] == 2
    result = available(counted,current,siblings,held,4)
    assert result["minimum"] == 2 and result["requested_quantity"] == 2
    assert result["choices"] == [{"sku":"c","stock":2}]


def storefront(origin):
    products = read(origin,"/api/store/catalogue")["products"]
    families = {sku["id"]:p for p in products for sku in p["variants"]}
    cases = [
        ("RETAIL-primary-43821397540923","同尺码还有其他颜色有货吗？","颜色",0,True,None),
        ("RETAIL-primary-43821397704763","同码还有哪些颜色有现货？","颜色",0,False,None),
        ("RETAIL-keychron-47782141591641","还有哪些有现货的颜色？","颜色",0,False,None),
        ("RETAIL-ruffwear-45805660667987","保持这个颜色，哪些尺寸有货？","尺寸",0,False,None),
        ("RETAIL-westpaw-44544104595654","哪些颜色可以买？","颜色",2,False,None),
        ("RETAIL-primary-43821397540923","同尺码，哪些颜色够买十二件？","颜色",0,False,12),
        ("RETAIL-primary-43821397540923","同尺码还有其他颜色能买20件吗？","颜色",0,True,20),
        ("RETAIL-primary-43821397540923","这个颜色的现货尺码，哪些能买2件？","尺码",0,False,2),
        ("RETAIL-keychron-47782141591641","其他哪些颜色至少现货2台？","颜色",0,True,2),
        ("RETAIL-ruffwear-45805660667987","保持这个颜色，哪些尺寸至少三件现货？","尺寸",0,False,3),
        ("RETAIL-westpaw-44544104595654","我需要买一件，其他哪些颜色还有货？","颜色",2,True,1),
    ]
    for sku,question,axis,quantity,others,requested in cases:
        family = families[sku]["variants"]
        current = next(v for v in family if v["id"]==sku)
        attrs = current["attributes"]
        compatible = [v for v in family if v["attributes"] == {**attrs,axis:v["attributes"].get(axis)}
                      and (not others or v["attributes"][axis]!=attrs[axis])]
        stocks = read(origin,"/api/store/availability",{"ids":[v["id"] for v in compatible]})["stock"] if compatible else {}
        minimum = requested if requested is not None else max(1,quantity)
        expected = {key:value for key,value in stocks.items() if value>=minimum}
        result = read(origin,"/api/store/consult",dict(sku=sku,quantity=quantity,question=question,
                      history=[],catalogue_context=None))["stock_options"]
        assert result["axis"]==axis and result["supported"] and result["minimum"]==minimum, result
        assert result.get("requested_quantity") == requested, result
        assert {v["sku"]:v["stock"] for v in result["choices"]} == expected, result
    print(f"{len(cases)} live queries matched the availability API. Reservation and adjacent-intent checks passed.")


def storefront_browser(origin):
    from playwright.sync_api import expect, sync_playwright

    original = "RETAIL-primary-43821397540923"
    alternate = "RETAIL-primary-43821397835835"
    with sync_playwright() as engines:
        for engine,width in ((engines.webkit,320),(engines.firefox,1440)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width":width,"height":840},reduced_motion="reduce")
                writes = []
                page.on("request",lambda seen: writes.append(seen.url) if seen.method=="POST"
                        and "/demo-orders" in seen.url else None)
                page.goto(origin+"/#product/"+original,wait_until="networkidle")
                expect(page.locator("#product-quantity")).to_have_value("0")
                page.locator("#ask-variant").click()
                ask = page.locator("#product-question-input")
                card = page.locator("#consult-stock-options")
                choose = card.get_by_role("button",name="选此规格 · 12 件",exact=False)

                def find():
                    ask.fill("同尺码，哪些颜色够买十二件？")
                    ask.press("Enter")
                    expect(card).to_contain_text("按所问 12 件筛选")
                    expect(choose).to_be_visible()
                    expect(choose).to_have_attribute("data-target-sku",alternate)
                    expect(page.locator("#selected-scope")).to_have_attribute("data-sku",original)
                    expect(page.locator("#product-quantity")).to_have_value("0")

                find()
                page.route("**/api/store/availability",
                           lambda route: route.fulfill(json={"stock":{alternate:11}}),times=1)
                choose.click()
                expect(page.locator("#product-status")).to_contain_text("这个规格的库存已不足")
                expect(choose).to_have_count(0)
                expect(page.locator("#selected-scope")).to_have_attribute("data-sku",original)
                find()
                choose.click()
                expect(page.locator("#selected-scope")).to_have_attribute("data-sku",alternate)
                expect(page.locator("#product-quantity")).to_have_value("12")
                assert page.url.endswith("#product/"+alternate+"?quantity=12")
                page.locator("#save-selection").click()
                page.locator("#view-saved-after-add").click()
                saved = page.locator(f'#saved-dialog [data-line="{alternate}"] input[type=number]')
                expect(saved).to_have_value("12")
                assert not writes and page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                print(engine.name,width,"stock recheck, explicit quantity and saved selection passed",flush=True)


if __name__=="__main__":
    reservations()
    origin = sys.argv[1].rstrip("/")
    storefront(origin)
    if "--browser" in sys.argv[2:]:
        storefront_browser(origin)
