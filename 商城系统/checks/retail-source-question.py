"""Exercise a shopper asking where a product detail is stated, through the public shop."""
import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen


SOCKS = "RETAIL-darntough-44455288045754"
CANDLE = "RETAIL-paddywax-42236313338029"
MAGNETS = "RETAIL-yamazaki-44029722329175"
CASES = [
    (SOCKS, "袜身用的是什么纤维，包装有没有写出来？", "纤维标示", True),
    (CANDLE, "蜡烛用什么罐子装的，商品页有说吗？", "容器", False),
    (MAGNETS, "这组磁贴是用什么材料做的呀，商品页有写吗？", "标示用材", False),
    (CANDLE, "这款标的重量是多少？标签上写明了吗？", "标示重量", True),
]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--observe", action="store_true", help="Record the previous release even when it misses a case.")
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    goods = json.load(urlopen(origin+"/api/store/catalogue",timeout=45))["products"]
    variants = {v["id"]:v for product in goods for v in product["variants"]}

    def ask(sku, question):
        body = dict(sku=sku,quantity=min(1,variants[sku]["stock"]),question=question,history=[],catalogue_context=None)
        req = Request(origin+"/api/store/consult",json.dumps(body).encode(),{"Content-Type":"application/json"})
        return json.load(urlopen(req,timeout=90))

    rows = []
    for sku, question, field, physical in CASES:
        result = ask(sku,question)
        value = variants[sku]["details"][field][0]["value"]
        text = result.get("qualification","")
        correct = (result.get("recommendation",{}).get("fields")==[field] and str(value) in text
                   and result.get("brand_reference") is True and ("实物" in text)==physical and not result.get("questions"))
        rows.append(dict(question=question,sku=sku,expected=field,passed=correct,response=result))
    for question in ("蜡烛用什么罐子装的？标签给的重量是多少？",
                     "蜡烛用什么罐子装的？它能烧几个小时？"):
        result = ask(CANDLE,question)
        parts = result.get("questions",[])
        correct = (len(parts)==2 and parts[0]["fields"]==["容器"] and
                   parts[1]["fields"]==(["标示重量"] if "重量" in question else []))
        rows.append(dict(question=question,sku=CANDLE,expected="独立两问",passed=correct,response=result))
    if args.output:
        args.output.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
    for row in rows:
        print(row["passed"],row["question"],flush=True)
    if not args.observe:
        assert all(r["passed"] for r in rows), [r for r in rows if not r["passed"]]


if __name__=="__main__":
    main()
