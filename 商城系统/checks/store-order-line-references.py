"""Fixed holdout for deictic references across similar purchased variants and products."""
import argparse
from importlib import import_module
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


suite = import_module("store-order-consultation")
store = suite.store
ORDER = "商城订单成交记录"
SNAPSHOT = "成交商品资料"
SKUS = {
    "shark": ("RETAIL-kleankanteen-51721133883764", 2),
    "berry": ("RETAIL-kleankanteen-37912094507203", 1),
    "small": ("RETAIL-primary-43821397573691", 1),
    "large": ("RETAIL-primary-43821397639227", 2),
    "black": ("RETAIL-pablo-52169678618904", 1),
    "blue": ("RETAIL-pablo-52169678651672", 2),
    "camo": ("RETAIL-blackwing-56736541573492", 1),
    "a4": ("RETAIL-blackwing-56708816765300", 1),
}
SEEDS = {"boat": ("CO-1103", "L2", 1), "binder": ("CO-1104", "L2", 2)}
# Each tuple fixes a line, utterance, earlier turn number (or zero) and the
# ordered answer criteria. 'scope' requires disambiguation without a transaction.
CASES = [
    ("shark", "这单里墨镜鲨鱼那只买了几件？", 0, [(r"2\s*件", ORDER)]),
    ("shark", "草莓图案的那只我买了几件？", 1, "scope"),
    ("shark", "不是草莓图案那只，我说的是墨镜鲨鱼，买了几件？", 0, [(r"2\s*件", ORDER)]),
    ("shark", "这只和同单另一种花色各买了几只？", 0, "scope"),
    ("berry", "选好草莓图案这行了，这件买了多少？", 0, [(r"1\s*件", ORDER)]),
    ("shark", "刚才问的数量有记录吗？", 5, "scope"),
    ("small", "我买的小号那件当时选的尺码是什么？这件买了几件？", 0,
     [(r"尺码.{0,4}3", ORDER), (r"1\s*件", ORDER)]),
    ("small", "五号那件的成交数量有几件？", 0, "scope"),
    ("small", "不是五号，我问三号那件，买了几件？", 0, [(r"1\s*件", ORDER)]),
    ("small", "那同款另外一个尺码呢，买了几件？", 7, "scope"),
    ("large", "这件衬衫成交时选了什么尺码？", 0, [(r"尺码.{0,4}5", ORDER)]),
    ("black", "我是说岩蓝色灯罩的那盏，当时买了几件？", 0, "scope"),
    ("black", "黑色灯罩的这一盏，成交单价是多少钱？", 0, [("UNIT", ORDER)]),
    ("black", "不看岩蓝色灯罩那盏，我只问黑色的成交单价。", 0, [("UNIT", ORDER)]),
    ("blue", "这盏的木质灯柱和灯罩饰面，成交时都选的什么？", 0, [(r"橡木.*岩蓝色|岩蓝色.*橡木", ORDER)]),
    ("camo", "A4 横线拍纸本用的是多少克的纸？", 0, "scope"),
    ("camo", "迷彩点阵便签本的纸张克重是多少？", 0, [(r"100\s*克/平方米", "Blackwing 商品页")]),
    ("a4", "A4 横线拍纸本的纸张克重是多少？", 0, [(r"80\s*克/平方米", "Blackwing 商品页")]),
    ("a4", "这一本的纸张克重和整本自重分别多少？", 0,
     [(r"80\s*克/平方米", "Blackwing 商品页"), ("MISSING:自重|整本重量", "Blackwing 商品页")]),
    ("boat", "这件成交单价多少？电池用什么规格？它一组电池能连续用几个小时？", 0,
     [("¥84.90", ORDER), ("两节七号电池", SNAPSHOT), ("MISSING:续航|使用时间|电池.{0,8}(?:时长|小时|使用多久)", None)]),
    ("boat", "只核对第二项的依据", 20, [("两节七号电池", SNAPSHOT)]),
    ("boat", "刚才第三项的出处呢？", 21, [("MISSING:续航|使用时间|电池.{0,8}(?:时长|小时|使用多久)", None)]),
    ("boat", "那第一项的依据呢？", 22, [("¥84.90", ORDER)]),
    ("binder", "夹柱中心距和夹脊总厚分别多少？", 0, [(r"80\s*毫米", SNAPSHOT), (r"28\s*毫米", SNAPSHOT)]),
    ("binder", "刚才后一个量的是哪里，多少？", 24, [(r"夹脊总厚.{0,8}28\s*毫米", SNAPSHOT)]),
    ("berry", "RETAIL-kleankanteen-51721133883764 那个买了几件？", 0, "scope"),
    ("denied", "我买了几件，水壶的颜色是什么？", 0, "denied"),
]


def run(origin, report):
    target = urlsplit(origin)
    assert target.scheme == "http" and target.hostname == "127.0.0.1" and target.port not in {None, 8761, 8768}
    suite.wait_for_model(origin)
    accounts = {i: store.customer(origin, i) for i in (1, 2)}
    order = store.order(origin, accounts[1], list(SKUS.values()), received=True)
    lines = {row["sku"]: row for row in order["lines"]}
    checks = []
    for number, (key, question, parent, criteria) in enumerate(CASES, 1):
        previous = checks[parent - 1]["answer"].get("context_question") if parent else None
        if key in SEEDS:
            order_id, sku, account = SEEDS[key]
            selected = {"id": order_id}
        else:
            account = 2 if key == "denied" else 1
            selected, sku = order, SKUS["berry" if key == "denied" else key][0]
        answer = suite.ask(origin, accounts[account], selected, sku, question, previous=previous,
                           status=404 if key == "denied" else 200)
        if criteria == "denied":
            passed = "parts" not in answer and "墨镜鲨鱼" not in str(answer)
        elif criteria == "scope":
            passed = (not any(p.get("method") == "facts" for p in answer.get("parts", []))
                      and bool(re.search(r"选择|当前商品|哪[一款个种件]|先问|对应的上一", answer["text"])))
        else:
            parts = answer.get("parts", [])
            passed = len(parts) == len(criteria)
            for part, (pattern, source) in zip(parts, criteria):
                if pattern == "UNIT":
                    pattern = re.escape(f"¥{lines[sku]['unit_price_cents']/100:.2f}")
                if pattern.startswith("MISSING:"):
                    pattern = pattern.removeprefix("MISSING:")
                    passed &= part.get("method") == "missing"
                else:
                    passed &= part.get("method") in {"facts", "model"}
                passed &= bool(re.search(pattern, part["text"])) and (source is None or source == part.get("source"))
        checks.append({"number": number, "line": key, "question": question, "passed": passed, "answer": answer})
    if report:
        report.write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    failures = [item["number"] for item in checks if not item["passed"]]
    print(f"{len(checks)-len(failures)}/{len(checks)} fixed holdout HTTP questions passed; failures {failures}.",
          flush=True)
    assert not failures, [(row["number"], row["question"], row["answer"].get("text")) for row in checks if not row["passed"]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    run(args.origin.rstrip("/"), args.report)
