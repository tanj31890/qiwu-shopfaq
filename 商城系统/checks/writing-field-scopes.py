"""Verify source-backed writing diameters, graphite grades and unlisted measurements."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

shopper = import_module("compound-shopper")
GAUGE = "笔芯或笔尖规格"
GRADE = "铅芯硬度"
CASES = [
    ("45823326781487", "这种铅笔芯写起来偏软还是偏硬？", GRADE, "HB"),
    ("45823326814255", "这个选项的铅芯软硬是在哪个级别？", GRADE, "B"),
    ("45346439692335", "这盒铅条的软硬等级是啥？", GRADE, "HB"),
    ("45346438447151", "这款替芯的包装写的是哪一档硬度？", GRADE, "HB"),
    ("45823326781487", "我只想先看这根铅芯的横截面直径。", GAUGE, "1.3 毫米"),
    ("45346443788335", "笔头出铅的孔按多少毫米的芯做的？", GAUGE, "0.2 毫米"),
    ("45851877605423", "这种笔写字的珠尖有多粗？", GAUGE, "1.0 毫米"),
    ("45346444083247", "这管替芯本身的横截面有多宽？", "铅芯直径", "0.5 mm"),
    ("45823326781487", "这种替芯从头到尾多长？", None, "长度"),
    ("45851877605423", "实际写出来的线条有多宽？", None, "线宽"),
    ("45346443788335", "这支笔杆的握位直径是多少毫米？", None, "粗细"),
    ("45346444083247", "这款红色铅芯偏软还是偏硬？", None, "硬度"),
]
TRANSFER = [
    ("45346440380463", "往笔尖里放的铅芯，粗细是多少？", GAUGE, "0.5 毫米"),
    ("45346435530799", "想核实金属笔尖是标的几毫米。", GAUGE, "0.7 毫米"),
    ("68662784131307", "搁在指头之间的笔杆有多粗？", None, "粗细"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    base = args.base.rstrip("/")

    def check(case):
        item, question, field, value = case
        sku = "RETAIL-pentel-" + item
        answer = shopper.ask(base, dict(id=sku, sku=sku, question=question))
        recommendation = answer.get("recommendation", {})
        top = next(iter(recommendation.get("fields", ())), None)
        ok = top == field and not any(answer.get(key) for key in
                                      ("buying", "after_sales", "calculation", "questions", "offer_switch"))
        if field and ok:
            proof = shopper.api(base, "proof", dict(sku=sku, quantity=0, field=field))["claim"]
            ok = (recommendation.get("basis") == "model" and proof["status"] == "answered"
                  and proof["value"] == value and proof["citations"] == [sku])
        if not field and ok:
            ok = answer["mode"] == "clarify" and value in answer.get("message", "")
        return sku, question, answer["mode"], top, recommendation.get("basis"), ok

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(check, CASES + TRANSFER))
    for result in results:
        print(*result, flush=True)
    passed = sum(result[-1] for result in results)
    print(f"{passed}/{len(results)} writing field scopes", flush=True)
    if not args.baseline:
        assert passed == len(results)


if __name__ == "__main__":
    main()
