"""Check published food and drink properties against the selected SKU's evidence."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

shopper = import_module("compound-shopper")

CASES = [
    ("rishi-44376696979706", "店家把这款茶的咖啡因归在哪一档？", "咖啡因标示", "高"),
    ("rishi-44463041741050", "这包的提神成分，在品牌资料里算高、低还是中等？", "咖啡因标示", "低"),
    ("rishi-44376704516346", "卖家给这袋粉写的提神成分等级是哪一级？", "咖啡因标示", "中"),
    ("rishi-47935499665658", "罐身这款的咖啡因分档是什么？", "咖啡因标示", "不含咖啡因"),
    ("rishi-45504211255546", "这瓶浓缩茶在厂商那里被列为哪个咖啡因级别？", "咖啡因标示", "高"),
    ("rishi-48776753348858", "这款气泡饮的咖啡因在品牌资料里归哪一档？", None, "咖啡因"),
    ("rishi-46414925922554", "包装对这款冲调粉有没有写咖啡因等级？", None, "咖啡因"),
    ("rishi-44376696979706", "这款泡好一杯能摄入多少咖啡因？", None, "具体含量"),
    ("rishi-48007918420218", "拆了包装，拿出来的是压成一整块的茶还是散叶？", "产品形态", "压制茶饼"),
    ("rishi-47716193239290", "打开袋以后看到的是整片叶子还是磨碎成粉的？", "产品形态", "散茶"),
    ("rishi-49964307677434", "拆盒拿出来是独立小茶袋，还是散装叶子？", "产品形态", "冷泡茶包"),
    ("rishi-48265760669946", "到手后里面是磨成细粉的还是一片片茶叶？", "产品形态", "粉末"),
    ("flybyjing-32155298824250", "拆袋拿出来是完整颗粒还是磨碎的粉？", "形态", "整粒"),
    ("flybyjing-32155298889786", "这款辣椒到手是整根还是打成粉的？", None, "售卖形态"),
    ("rishi-48007918420218", "这块压制茶饼的直径有几厘米？", None, "茶饼的实测尺寸"),
    ("rishi-47716193239290", "这袋茶在叶子还没加工的时候是在哪个茶园摘的？", None, "茶叶的种植产地"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()

    def replay(case):
        variant, question, field, value = case
        sku = "RETAIL-" + variant
        answer = shopper.ask(args.origin, dict(id=variant, sku=sku, question=question), selected_quantity=0)
        recommendation = answer.get("recommendation", {})
        top = next(iter(recommendation.get("fields", [])), None)
        basis = recommendation.get("basis")
        actual = answer.get("message", "")
        if field:
            proof = shopper.api(args.origin, "proof", dict(sku=sku, field=field, quantity=0))
            claim = proof["claim"]
            actual = claim.get("value")
            passed = (top == field and basis == "model" and claim["status"] == "answered"
                      and claim["citations"] == [sku] and actual == value
                      and any(item["id"] == sku and item["value"] == value and item["source"].endswith("商品页")
                              for item in proof["evidence"]))
        else:
            passed = top is None and answer["mode"] == "clarify" and value in actual
        passed = passed and not any(answer.get(key) for key in ("questions", "after_sales", "buying", "offer_switch"))
        return passed, field, basis, top, question, actual

    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(replay, CASES))
    for row in rows:
        print(*row)
    for label, expected in (("model-selected brand evidence", True), ("missing-evidence clarification", False)):
        results = [row[0] for row in rows if bool(row[1]) is expected]
        print(f"{sum(results)}/{len(results)} {label}")
    print(f"{sum(row[0] for row in rows)}/{len(rows)} food and drink field scopes", flush=True)
    receipt = shopper.ask(args.origin, dict(
        id="actual receipt", sku="RETAIL-rishi-48007918420218",
        question="我订单选的是散茶，收到的是压成一整块的茶，怎么登记？",
    ), selected_quantity=0)
    receipt_passed = receipt.get("after_sales") and not receipt.get("recommendation")
    print("Actual receipt still routes to order service", bool(receipt_passed))
    if not args.baseline:
        assert all(row[0] for row in rows) and receipt_passed


if __name__ == "__main__":
    main()
