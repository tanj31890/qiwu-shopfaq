"""Check conversational source attribution against live brand records and model recommendations."""
import argparse
import json
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


BAG = "RETAIL-eaglecreek-41274726187145"
YELLOW_BAG = "RETAIL-eaglecreek-44362800201865"
BOOK = "RETAIL-eeboo-45853849518278"
LAMP = "RETAIL-pablo-53318191120664"
CAPACITY = "我这件把拉链拉上能装多少升东西？想核对页面那个标称值。"
ARTIST = "我这件页面上选的绘本，里头的动物是谁画的？"
TRAY = "我这件按商品详情看，旁边搁钥匙的托盘是什么颜色？"
UNSUPPORTED = "我这件按商品详情看，给它充一次电够亮几个小时？"
SOURCE = "这个信息是哪里写的？"


def run(origin, baseline):
    results = []

    def request(path, sku, **data):
        req = Request(f"{origin.rstrip('/')}/api/store/{path}",
                      json.dumps(dict(sku=sku, quantity=0, **data)).encode(),
                      {"Content-Type": "application/json"})
        for _ in range(60):
            try:
                with urlopen(req, timeout=60) as response:
                    result = json.load(response)
            except HTTPError as response:
                if response.code != 400:
                    raise
                return json.load(response)
            if not result.get("model_preparing"):
                return result
            time.sleep(1)
        raise RuntimeError("Field model did not finish preparing")

    def ask(sku, question, history=(), prior=None, confirmation=None):
        return request("consult", sku, question=question, history=list(history), confirmation=confirmation,
                       catalogue_context=prior.get("catalogue_context") if prior else None)

    def recommendation(result):
        return result.get("recommendation", {})

    def record(label, success, result):
        print(label, "PASS" if success else "FAIL", recommendation(result), result.get("message", ""), flush=True)
        results.append(success)

    def untouched(result):
        return not recommendation(result) and not result.get("after_sales") and "《" not in result.get("message", "")

    def anchor(sku, question, field):
        initial = ask(sku, question)
        rec = recommendation(initial)
        proof = request("proof", sku, field=field)
        ok = rec == {"fields": [field], "basis": "model"} and proof["claim"]["citations"] == [sku]
        record(f"{sku} starts with the trained model and its exact SKU", ok and proof["claim"]["status"] == "answered", initial)
        return initial, proof["evidence"][0]["title"]

    def sourced(label, result, field, title):
        record(label, result.get("mode") == "history" and recommendation(result) == {"fields": [field], "basis": "history"}
               and f"《{title}》" in result.get("message", ""), result)

    bag, bag_title = anchor(BAG, CAPACITY, "品牌标示容量")
    for question in (SOURCE, "出处呢？", "有没有出处？", "从哪儿看到的？", "这项资料出自哪里？", "这条是根据什么说的？"):
        sourced(question, ask(BAG, question, [CAPACITY], bag), "品牌标示容量", bag_title)
    first = ask(BAG, SOURCE, [CAPACITY], bag, dict(field="品牌标示容量", source=None, after=0))
    sourced("clicked proof", first, "品牌标示容量", bag_title)
    sourced("repeat after source response", ask(BAG, "原文在哪？", [CAPACITY, SOURCE], first), "品牌标示容量", bag_title)
    filtered = ask(BAG, f"只用《{bag_title}》", [CAPACITY], bag)
    confirmed = dict(field="品牌标示容量", source=filtered.get("source"), after=0)
    filtered_followup = ask(BAG, SOURCE, [CAPACITY, f"只用《{bag_title}》"], filtered, confirmed)
    sourced("a clicked field in the current source filter", filtered_followup, "品牌标示容量", bag_title)
    record("source filter retained", filtered_followup.get("source") == bag_title, filtered_followup)

    yellow, yellow_title = anchor(YELLOW_BAG, CAPACITY, "品牌标示容量")
    sourced("sibling SKU uses its own proof", ask(YELLOW_BAG, SOURCE, [CAPACITY], yellow), "品牌标示容量", yellow_title)
    switched = ask(YELLOW_BAG, SOURCE, [CAPACITY], bag)
    record("reject previous SKU context", "范围" in switched.get("error", "") and untouched(switched), switched)

    book, book_title = anchor(BOOK, ARTIST, "插画作者")
    sourced("different category and title", ask(BOOK, SOURCE, [ARTIST], book), "插画作者", book_title)
    topic = "现在这个规格多少钱？"
    price = ask(BAG, topic, [CAPACITY], bag)
    after_price = ask(BAG, SOURCE, [CAPACITY, topic], price)
    record("price replaces catalogue topic", bool(price.get("buying", {}).get("unit_price_cents")) and untouched(after_price), after_price)
    lamp, _ = anchor(LAMP, TRAY, "托盘饰面")
    missing = ask(LAMP, UNSUPPORTED, [TRAY], lamp)
    after_missing = ask(LAMP, SOURCE, [TRAY, UNSUPPORTED], missing)
    record("no attribution for unsupported evidence", untouched(missing) and untouched(after_missing), after_missing)
    stale = ask(LAMP, SOURCE, [TRAY, UNSUPPORTED], lamp)
    record("old context cannot skip a newer question", untouched(stale), stale)
    unfocused = ask(BAG, SOURCE)
    record("no previous field", untouched(unfocused), unfocused)

    print(f"{sum(results)}/{len(results)} source attribution and scope controls", flush=True)
    if not baseline and not all(results):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    run(args.origin, args.baseline)
