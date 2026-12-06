"""Probe first-person product questions alongside receipt and unsupported-evidence controls."""
import argparse
import json
import time
from urllib.request import Request, urlopen


CASES = [
    ("RETAIL-eaglecreek-41274726187145", "我这件把拉链拉上能装多少升东西？想核对页面那个标称值。", "品牌标示容量"),
    ("RETAIL-eeboo-45853849518278", "我这件页面上选的绘本，里头的动物是谁画的？", "插画作者"),
    ("RETAIL-pablo-53318191120664", "我这件按商品详情看，旁边搁钥匙的托盘是什么颜色？", "托盘饰面"),
    ("SIM-PLUS-037", "我这件按页面标注，不拉绳子，火车头到最后面一节拿尺比有多长？", "车身总长"),
    ("RETAIL-wilderdog-42400829669549", "我这件页面上选的雨衣，跟身子贴着的里布是什么布做的？", "内层"),
    ("RETAIL-pablo-53318191120664", "我这件按商品详情看，给它充一次电够亮几个小时？", None),
    ("RETAIL-eaglecreek-41274726187145", "我这件和页面上看起来不一样，没核实型号，能确认我这件装多少升吗？", None),
    ("RETAIL-primary-43821397540923", "我收到的这件袖口破了，要怎么换货？", "after_sales"),
]


def run(origin, baseline):
    passed = 0
    for sku, question, expected in CASES:
        data = dict(sku=sku, question=question, quantity=0, history=[], catalogue_context=None)
        req = Request(origin.rstrip("/") + "/api/store/consult", json.dumps(data).encode(),
                      {"Content-Type": "application/json"})
        for _ in range(60):
            with urlopen(req, timeout=60) as response:
                answer = json.load(response)
            if not answer.get("model_preparing"):
                break
            time.sleep(1)
        recommendation = answer.get("recommendation", {})
        top = next(iter(recommendation.get("fields", [])), None)
        actual = "after_sales" if answer.get("after_sales") else top
        correct = actual == expected and not answer.get("model_preparing")
        if correct and expected and expected != "after_sales":
            body = json.dumps(dict(sku=sku, quantity=0, field=expected)).encode()
            proof = Request(origin.rstrip("/") + "/api/store/proof", body, {"Content-Type": "application/json"})
            with urlopen(proof, timeout=30) as response:
                claim = json.load(response)["claim"]
            correct = recommendation.get("basis") == "model" and claim["status"] == "answered" and claim["citations"] == [sku]
        print(question, actual, recommendation.get("basis"), correct, flush=True)
        passed += correct
    print(f"{passed}/{len(CASES)} selected catalogue and receipt scenarios", flush=True)
    if not baseline and passed != len(CASES):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    run(args.origin, args.baseline)
