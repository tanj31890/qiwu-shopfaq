"""Live public-API acceptance for quantity-aware selected-product consultation."""
import argparse
import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PAIR = "eaglecreek-48360523399305"
THREE = "kikkerland-44878911897657"
EAR = "kikkerland-44878911963193"
SPRAY = "kikkerland-44878410874937"
START = "eaglecreek-42545708073097"

# Each regex describes a visible fact. Responses must not be graded from the field directory.
MAIN = [
    ("selected", PAIR, 2, "照现在选的数量，包加起来一共有几个？", ("4个",)),
    ("hypothetical", PAIR, 2, "如果我改成买三套，到手合起来是几个整理包？", ("6个",)),
    ("single_basis", PAIR, 2, "只拆其中一套的话，里面分别有什么？", ("2个", "S", "M")),
    ("mixed", EAR, 2, "按我选的这两份，耳塞和收纳盒分别会有多少？", ("8只", "2个.*盒|盒.{0,5}2个")),
    ("funnel", SPRAY, 3, "这几份加起来，喷瓶和漏斗各几个？", ("3个.*喷瓶|喷瓶.{0,5}3个|各3个", "3个.*漏斗|漏斗.{0,5}3个|各3个")),
    ("three_sizes", THREE, 2, "两套大中小整理袋合起来几只？", ("6[只个]",)),
    ("single_item", "eaglecreek-42545709056137", 2, "单买一只这个小号，会不会另外配个中号？", ("1个", "S")),
    ("payment", PAIR, 2, "买两套能用微信付款吗？", ()),
    ("payment", "rishi-45504214728954", 1, "我放进购物车再结账，能用什么方式付款？", ()),
    ("payment", "eeboo-45853848371398", 1, "这盒彩铅要怎么付钱？", ()),
    ("payment", "kikkerland-44878903509049", 1, "把笔放进选购清单后我怎么结账付款？", ()),
    ("payment", "primary-43821397573691", 1, "买这件衣服结账时支持哪些方式？", ()),
    ("payment_stock", "rishi-45504214728954", 1, "有现货吗？还想问可以用哪种渠道支付。", ()),
    ("skip_payment", "rishi-45504214728954", 1, "不用问付款方式，我想看库存。", ()),
    ("payment_record", "rishi-45504214728954", 1, "我这单已经付款了吗？", ()),
    ("payment_record", "eeboo-45853848371398", 1, "我想查之前的订单是用什么方式付款的。", ()),
    ("refund_record", "eeboo-45853848371398", 1, "微信支付的退款什么时候到账？", ()),
    ("after_sales", EAR, 2, "买了两份少发一个盒，该怎么补寄？", ()),
    ("zero", PAIR, 0, "照现在的数量我会收到几个？", ()),
    ("stock_limit", PAIR, 99, "我选这些，一共有几个包？", ()),
]
BLIND = [
    ("siblings", START, 2, "打算给我和同事各买一套，两套加起来收纳包和折衣夹各几件？", ("4个", "2个.*折衣夹|折衣夹.{0,5}2个")),
    ("answer_scoped", EAR, 2, "数量先留两份，假如拍三份，一共多少只耳塞？", ("12只",)),
    ("scope_reset", EAR, 2, "还是按页面上的数量算，一共多少只耳塞？", ("8只",)),
    ("unit", "eaglecreek-42545709514889", 3, "三组一样大的窄包加在一起，最后是几个 M 号？", ("9个",)),
]
CHINESE = str.maketrans({"一":"1","二":"2","两":"2","三":"3","四":"4","六":"6","八":"8","九":"9"})

def ask(origin, sku, count, question, history=(), context=None):
    data = json.dumps(dict(sku="RETAIL-"+sku, quantity=count, question=question, history=list(history),
                           catalogue_context=context, confirmation=None, history_truncated=False)).encode()
    request = Request(origin.rstrip("/")+"/api/store/consult",data,{"Content-Type":"application/json"})
    for _ in range(50):
        try:
            with urlopen(request,timeout=75) as response:
                reply=json.load(response)
        except HTTPError as exc:
            return {"http_error":exc.code,"payload":json.load(exc)}
        if not reply.get("model_preparing"):
            return reply
        time.sleep(1)
    raise TimeoutError(question)

def grade(case, response):
    name, _, _, _, patterns = case
    if name == "stock_limit":
        return response.get("http_error") == 400 and "库存" in response.get("payload",{}).get("error","")
    if "http_error" in response:
        return False
    visible = " ".join([str(response.get("qualification") or response.get("message") or ""),
                        *(str(part.get("message") or "") for part in response.get("questions", []))])
    if name == "payment":
        return (response.get("buying") or {}).get("payment") is True
    if name in ("payment_stock","skip_payment"):
        facts=response.get("buying",{})
        return "stock" in facts and bool(facts.get("payment"))==(name=="payment_stock")
    if name in ("payment_record","refund_record"):
        topic="退款" if name=="refund_record" else "订单是否已提交"
        return response.get("after_sales") and topic in response.get("after_sales_hint","") and not response.get("buying")
    if name == "after_sales":
        return bool(response.get("after_sales") or re.search("售后|订单|补寄|补发",visible))
    if name == "zero":
        return bool(re.search("0份|0个|尚未|还没|先选|未选|没有选|选购数量为.零|当前.{0,6}为零|数量.{0,3}0|每份内含", re.sub(r"\s+","",visible))) and "合计2个" not in visible
    text=re.sub(r"\s+","",visible).replace("十二","12").translate(CHINESE)
    return all(re.search(pattern,text) for pattern in patterns)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("origin"); p.add_argument("--blind",action="store_true")
    p.add_argument("--record",type=Path)
    args=p.parse_args()
    rows=[]
    for case in BLIND if args.blind else MAIN:
        name,sku,count,q,_=case
        previous=rows[-1] if name=="scope_reset" else None
        response=ask(args.origin,sku,count,q,[previous["question"]] if previous else [],
                     previous["response"].get("catalogue_context") if previous else None)
        rows.append({"name":name,"question":q,"sku":sku,"quantity":count,"passed":bool(grade(case,response)),"response":response})
    if args.record: args.record.write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding="utf8")
    print(sum(r["passed"] for r in rows),"/",len(rows),"failed:",[r["name"] for r in rows if not r["passed"]])
    return int(any(not r["passed"] for r in rows))

if __name__ == "__main__":
    raise SystemExit(main())
