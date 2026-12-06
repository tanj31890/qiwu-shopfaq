"""Verify source-backed charging specifications and nearby unlisted quantities."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

shopper = import_module("compound-shopper")
POWER = "标示功率"
ENDS = "线缆两端接口"
CASES = [
    ("ugreen-51032341151963", "这条线标称最多能带多少瓦？", POWER, "100 W"),
    ("ugreen-51032340988123", "这条雷电线拷文件的标称带宽有多大？", "标示传输速率", "80 Gbps"),
    ("ugreen-51032341151963", "这根线两头分别是什么插头？", ENDS, "USB-C ↔ USB-C"),
    ("ugreen-51032340562139", "我想确认连接线的两端各用什么接头。", ENDS, "USB-C ↔ USB-C"),
    ("ugreen-51032333254875", "这款充电器铭牌标的是多少瓦？", POWER, "300 W"),
    ("twelvesouth-50787131424825", "拉出来的那条线从头到尾有多长？", "内置线长", "75 厘米"),
    ("twelvesouth-46286515241017", "线展开之后有几英尺长？", "线长", "10 英尺"),
    ("twelvesouth-46286515241017", "插手机的这一头是什么接头？", "设备端", "USB-C"),
    ("ugreen-51032341151963", "这条线有几米长？", None, "线长"),
    ("ugreen-51032333254875", "各个口同时充的时候每口能分到多少瓦？", None, "功率分配"),
    ("ugreen-51032340988123", "这条雷电线支持多高的屏幕刷新率？", None, "刷新率"),
    ("twelvesouth-46286515241017", "我想确认两头分别是什么接口。", None, "两端接口"),
    ("ugreen-51032339316955", "这款接上手机实际能跑多少瓦？", None, "实际充电功率"),
]
TRANSFER = [
    ("ugreen-51032340725979", "每条连接线两头都是哪种口？", ENDS, "USB-C ↔ USB-C"),
    ("ugreen-51032339251419", "这块电池标的是多少毫安时？", "标示容量", "48000 mAh"),
    ("twelvesouth-46279430275129", "配的线完全拉直有多长？", "随附线长", "1.5 米"),
    ("ugreen-51032341086427", "伸缩线有没有标拷贝数据的最高速率？", None, "传输速率"),
    ("ugreen-51032340988123", "先不问线长，数据传输速率标的多少？", "标示传输速率", "80 Gbps"),
    ("ugreen-51032340988123", "这一款两头分别是什么插头？", None, "两端接口"),
    ("ugreen-51032333254875", "两个口还在用，闲着的口最多出多少瓦？", None, "功率分配"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    catalogue = shopper.api(base, "catalogue")["products"]
    by_sku = {variant["id"]: (product, variant) for product in catalogue for variant in product["variants"]}

    def check(case):
        suffix, question, field, value = case
        sku = "RETAIL-" + suffix
        product, variant = by_sku[sku]
        answer = shopper.ask(base, dict(id=sku, sku=sku, question=question))
        recommendation = answer.get("recommendation", {})
        top = next(iter(recommendation.get("fields", ())), None)
        ok = top == field and not any(answer.get(key) for key in
                                      ("buying", "after_sales", "calculation", "questions", "offer_switch"))
        if field and ok:
            proof = shopper.api(base, "proof", dict(sku=sku, quantity=0, field=field))
            claim = proof["claim"]
            ok = (answer["mode"] == "model" and recommendation.get("basis") == "model"
                  and claim["status"] == "answered" and claim["value"] == value and claim["citations"] == [sku]
                  and proof["scope"]["product"] == variant["product"] and proof["scope"]["field"] == field
                  and proof["evidence"][0]["id"] == sku and proof["evidence"][0]["source"].startswith(product["brand"])
                  and product["source_url"].startswith("https://"))
            if field == ENDS:
                ok = ok and "USB C to USB C" in product["original_name"]
        if not field and ok:
            ok = answer["mode"] == "clarify" and value in answer.get("message", "")
        return sku, question, answer["mode"], top, recommendation.get("basis"), ok

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(check, CASES + TRANSFER))
    for result in results:
        print(*result, flush=True)
    passed = sum(result[-1] for result in results)
    print(f"{passed}/{len(results)} charging field scopes", flush=True)
    if not args.baseline:
        assert passed == len(results)


if __name__ == "__main__":
    main()
