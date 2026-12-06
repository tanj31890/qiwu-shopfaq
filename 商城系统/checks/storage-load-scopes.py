"""Verify that the shop distinguishes the weight of an item, its parts and their load limits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
import json
import time
from urllib.request import urlopen

api = import_module("compound-shopper").api
CART = "RETAIL-yamazaki-32460070486103"
NARROW = "RETAIL-yamazaki-18457976111155"
BASKET = "RETAIL-umbra-39820330041480"
CASES = [
    (CART, "推车边上挂袋子的那只小钩，单独最多能吊多重？", "小钩承重"),
    (CART, "我想在其中一层放几瓶洗衣液，这一层允许搁多重？", "单层承重"),
    (CART, "全车三层同时装满，一共能载多重？", None),
    (NARROW, "车子空着不放东西，搬起来本身有多重？", "自重"),
    (NARROW, "我想上面放瓶子、下边放罐子，每层各能放多重？", "层板承重"),
    (NARROW, "整车所有层加在一起，厂家给的总载荷是多少？", None),
    (BASKET, "沐浴露全放到其中一个篮子里，单个最多能放多重？", "单篮承重"),
    (BASKET, "两个篮子同时装满，整套的总承重是多少？", None),
    ("RETAIL-yamazaki-17669564432435", "不放调料进去，空推车本身重多少？", "自重"),
    ("RETAIL-umbra-39820328337544", "只用其中一只放洗发水，这只篮子可以承担多大重量？", "单篮承重"),
    ("RETAIL-umbra-34629636718728", "一排钩子一起挂，合起来能挂多重？", "总承重"),
    ("RETAIL-umbra-31248991584392", "整排一起挂能承受多少重量？", None),
]
TRANSFER = [
    ("RETAIL-yamazaki-17444339974195", "我往中间那层放东西，单独这一层可以放多重？", "单层承重"),
    ("RETAIL-umbra-40967889780872", "冬天的外套一起挂在那条横杆上，杆子能承受多少重量？", "挂杆承重"),
    ("RETAIL-umbra-40967889780872", "我打算往最下面的平台上放箱子，底下允许摆多重？", "底层承重"),
]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--observe", action="store_true")
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=30) as response:
        offers = {v["id"]: v for p in json.load(response)["products"] for v in p["variants"]}
    def check(case):
        sku, question, expected = case
        payload = dict(sku=sku, quantity=min(1, offers[sku]["stock"]), question=question,
                       history=[], catalogue_context=None)
        deadline = time.monotonic() + 120
        while True:
            answer = api(origin, "consult", payload)
            if not answer.get("model_preparing") or time.monotonic() >= deadline:
                break
            time.sleep(1)
        fields = answer.get("recommendation", {}).get("fields", [])
        top = fields[0] if fields else None
        ok = top == expected and not any(answer.get(k) for k in ("model_preparing","after_sales","buying","questions","calculation"))
        if expected and ok:
            proof = api(origin, "proof", dict(sku=sku, quantity=0, field=expected))["claim"]
            ok = (answer["recommendation"].get("basis") == "model" and proof["status"] == "answered"
                  and proof["citations"] == [sku])
        elif not expected and ok:
            ok = answer["mode"] == "clarify" and "总" in answer["message"]
        return [question, expected, top, answer["mode"], ok]
    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(check, CASES + TRANSFER))
    for row in rows:
        print(*row, flush=True)
    passed = sum(row[-1] for row in rows)
    print(f"{passed}/{len(rows)} documented load scopes", flush=True)
    if not args.observe:
        assert passed == len(rows)

if __name__ == "__main__":
    main()
