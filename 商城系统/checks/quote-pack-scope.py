"""Exercise whole-pack, component and variant-specific price statements over HTTP."""

import argparse
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen


RISHI = "RETAIL-rishi-48776753348858"
PEN = "RETAIL-pentel-45851876917295"
TEA = "RETAIL-stashtea-17687341858885"

# A number expects a real subtotal for that many whole SKU units. Text expects a
# packaging clarification and the complete absence of price and subtotal fields.
CASES = [
    (RISHI, "买两件多少钱", 2),
    (RISHI, "买两箱多少钱", "12罐"),
    (RISHI, "买两罐多少钱", "12罐"),
    (RISHI, "单买一罐多少钱", "12罐"),
    (PEN, "买两件多少钱", 2),
    (PEN, "买两盒多少钱", 2),
    (PEN, "买两箱多少钱", "12"),
    (PEN, "单买一支多少钱", "12"),
    (PEN, "两盒有货吗，一支多少钱", "12"),
    (PEN, "一支多少钱，有货吗", "12"),
    (PEN, "两支有货吗，买两盒多少钱", 2),
    (TEA, "买两份多少钱", 2),
    (TEA, "买两袋多少钱", "18个茶包"),
    (TEA, "单买一个茶包多少钱", "18个茶包"),
    ("RETAIL-partake-43267709108322", "买两盒多少钱", "6盒"),
    ("RETAIL-partake-43267709141090", "买两盒多少钱", "12盒"),
    ("RETAIL-partake-43250817597538", "买两袋多少钱", "12袋"),
    ("RETAIL-partake-43250817630306", "买两袋多少钱", "24袋"),
    ("RETAIL-flybyjing-41309175775290", "买两罐多少钱", 2),
    ("RETAIL-eeboo-45853848371398", "买两套多少钱", 2),
    ("RETAIL-eeboo-45853848371398", "买两盒多少钱", 2),
    ("RETAIL-eeboo-45853848371398", "里面有多少支笔？买两盒多少钱？", 2),
    ("RETAIL-eeboo-44672683344070", "买两筒多少钱", 2),
    ("RETAIL-eeboo-44672683344070", "买两盒多少钱", "每筒25支"),
    ("RETAIL-eeboo-45853848371398", "买两支多少钱", "12支"),
    ("SIM-PLUS-075", "这款买两件一共多少钱？", 2),
    ("RETAIL-pentel-45346444083247", "不是问里面几根，我是想问两包一共多少钱。", 2),
    ("RETAIL-pentel-45346444083247", "这包铅芯的直径是多少？买两包多少钱？", 2),
    ("RETAIL-pentel-45346444083247", "如果单买一管多少钱？", "每包3管"),
    (PEN, "买整盒，平均每支笔是多少钱？", ("12支", "整盒标价130.00元", "每支约10.83元", "按整盒结算")),
    (PEN, "买两盒，摊下来一支多少钱？", ("12支", "每支约10.83元")),
    (RISHI, "买整份，折合每罐多少钱？", ("12罐", "每罐约2.83元")),
    (TEA, "每个茶包均价多少？", ("18个茶包", "每个茶包约0.67元")),
    ("RETAIL-stashtea-41626834665541", "折合每个茶包多少钱？", ("16个茶包", "每个茶包约0.38元")),
    ("RETAIL-pentel-45346444083247", "整包买，均摊到每根铅芯是多少钱？", ("36根", "每根约4.03元")),
    ("RETAIL-pentel-45346444083247", "每管摊下来多少？", ("3管", "每管约48.33元")),
    ("RETAIL-partake-43267709108322", "一份平均每盒多少钱？", ("6盒", "每盒约3.33元")),
    (PEN, "打折后平均每支多少钱？", "需要先确认"),
    (PEN, "加上运费平均每支多少钱？", "需要先确认"),
    (PEN, "跟其他款放一起平均每支多少钱？", "规格"),
    (PEN, "平均每支替芯多少钱？", "计量依据"),
    (RISHI, "一罐折合每100毫升多少钱？", "计量依据"),
    ("RETAIL-threebythree-45481830777132", "整套摊下来每支彩铅多少钱？", "计量依据"),
    ("RETAIL-blackwing-53865504506228", "平均每根替芯多少钱？", "计量依据"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    results = []
    for sku, question, expected in CASES:
        payload = dict(sku=sku, question=question, quantity=1, catalogue_context=None)
        request = Request(args.origin.rstrip("/") + "/api/store/consult", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=60) as response:
            reply = json.load(response)
        buying = reply.get("buying", {})
        if isinstance(expected, int):
            passed = (buying.get("quote_quantity") == expected and isinstance(buying.get("unit_price_cents"), int)
                      and buying.get("subtotal_cents") == buying["unit_price_cents"] * expected)
        elif isinstance(expected, tuple):
            text = "".join((reply.get("qualification") or "").split())
            passed = (reply["mode"] != "clarify" and all(part in text for part in expected)
                      and "结算" in text and not buying)
        else:
            text = "".join((reply.get("message") or "").split())
            for part in reply.get("questions", []):
                text += "".join(part.get("message", "").split())
            passed = expected in text and not buying.keys() & {"unit_price_cents", "subtotal_cents", "quote_quantity"}
            if "平均" in question or "折合" in question or "摊下来" in question:
                passed = passed and reply["mode"] == "clarify" and not re.search(r"\d+\.\d{2}|约\d", text)
            if "跟其他款" in question:
                passed = passed and bool(re.search("选中|选择|确认|先选", text)) and not buying
        results.append(dict(sku=sku, question=question, expected=expected, passed=passed, reply=reply))
    if args.record:
        args.record.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for case in results:
        if not case["passed"]:
            print(case)
    print(f'{sum(row["passed"] for row in results)}/{len(results)}')
    raise SystemExit(int(not all(row["passed"] for row in results)))


if __name__ == "__main__":
    main()
