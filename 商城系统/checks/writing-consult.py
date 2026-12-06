"""Exercise writing-supply customer questions and verify evidence against the selected SKU."""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen


BLACKWING = "RETAIL-blackwing-53865504506228"
LEAD = "RETAIL-pentel-45346444083247"
ERASER = "RETAIL-pentel-45346439036975"
GRAPHGEAR = "RETAIL-pentel-45346442969135"
RSVP = "RETAIL-pentel-45851876917295"

CASES = [
    (BLACKWING, 1, "这支笔出厂的笔芯是几毫米的，可以换哪种替芯？", ("0.7 mm", "P8127", "无帽型滚珠笔替芯")),
    (BLACKWING, 1, "我要买和原装一样的替芯，型号是什么？", ("Schmidt P8127",)),
    (BLACKWING, 1, "我就想换回出厂那根，用哪一款？", ("Schmidt P8127",)),
    (LEAD, 1, "红铅芯是多粗的？这一包一共有多少根？", ("0.5 mm", "36 根")),
    (LEAD, 1, "一包里面总共多少根铅芯？", ("36 根",)),
    (LEAD, 1, "一包有几管？", ("3 管",)),
    (LEAD, 1, "每管多少根？", ("12 根",)),
    (LEAD, 1, "标的十二根是每管还是一整包？", ("12 根", "36 根")),
    (LEAD, 1, "两套合计多少根？", ("72 根",)),
    (LEAD, 3, "我选的数量总共多少根？", ("108 根",)),
    (LEAD, 3, "每包多少根？", ("36 根",)),
    (LEAD, 1, "拿两管一共多少根？", ("24 根",)),
    (ERASER, 1, "这个替换橡皮具体适配哪些型号？我的自动铅笔是别的系列也能装吗？", ("Twist-Erase", "待核实")),
    (ERASER, 1, "它适合哪个系列的自动铅笔？", ("Twist-Erase",)),
    (ERASER, 1, "两包一共几块？", ("6 块",)),
    (GRAPHGEAR, 1, "笔芯或笔尖规格", ("0.7 mm",)),
    (GRAPHGEAR, 1, "这支可以装0.5毫米的吗？", ("0.7 mm", "未注明")),
    (RSVP, 1, "蓝色这支笔用什么替芯？", ("BKL10-C",)),
    (RSVP, 1, "买两盒一共几支？", ("24 支",)),
]


def post(origin, api, data):
    request = Request(origin + "/api/store/" + api, json.dumps(data).encode(), {"Content-Type": "application/json"})
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=40) as response:
        catalogue = json.load(response)["products"]
    path = Path(__file__).resolve().parents[1] / "work/v169-recovery/writing-supply-specs.json"
    official = json.loads(path.read_bytes())
    products = [item for item in catalogue if item["source_url"] in official]
    assert {item["source_url"] for item in products} == set(official)
    proof_count = 0
    for item in products:
        for variant in item["variants"]:
            for field, value in official[item["source_url"]].items():
                reply = post(origin, "proof", dict(sku=variant["id"], quantity=min(1, variant["stock"]), field=field))
                claim = reply["claim"]
                assert (claim["status"], claim["value"], claim["citations"]) == ("answered", value, [variant["id"]])
                assert [record["value"] for record in reply["evidence"]] == [value]
                proof_count += 1
    model_cases = 0
    for sku, quantity, question, expected in CASES:
        reply = post(origin, "consult", dict(sku=sku, quantity=quantity, question=question, catalogue_context=None))
        parts = reply.get("questions", [])
        answer = reply.get("qualification", "") + "".join(part["message"] for part in parts)
        assert all(term in answer for term in expected), (question, answer, expected)
        assert reply.get("brand_reference"), (question, reply)
        if question == "每包多少根？":
            assert "108" not in answer
        if any(part["basis"] == "model" for part in parts) or reply.get("recommendation", {}).get("basis") == "model":
            model_cases += 1
    print(f"{len(products)} products, {proof_count} evidence checks, {len(CASES)} shopper questions, {model_cases} with model-selected evidence")


if __name__ == "__main__":
    main()
