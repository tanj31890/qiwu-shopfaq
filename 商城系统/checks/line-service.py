"""Exercise partial return and cancellation intent against real catalogue item scopes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path


spec=spec_from_file_location("shopper",Path(__file__).with_name("compound-shopper.py"))
m=module_from_spec(spec)
spec.loader.exec_module(m)
SHIRT="RETAIL-primary-43821397606459"
KIT="RETAIL-kikkerland-44878903476281"
CASES=(
    ("return-two",SHIRT,"三件衬衫我都收到了，想退其中两件，入口在哪？","return",2),
    ("return-one",KIT,"刚收到货，其他的我留着，这个规格只退一件怎么操作？","return",1),
    ("return-unspecified",SHIRT,"我买的这件已经收到了，怎么申请退货？","return",None),
    ("return-uncertain",SHIRT,"我收到货了，想退两三件但还没决定，去哪里操作？","return",None),
    ("cancel-two",SHIRT,"我这单还没发货，想取消其中两件衬衫，剩下的保留。","cancel_line",2),
    ("cancel-one",KIT,"订单没发货，只撤掉其中一份绘图套件，另一份还要。","cancel_line",1),
    ("cancel-part-unspecified",KIT,"这单还没发货，想取消部分商品，剩下的不要动。","cancel_line",None),
    ("cancel-whole",SHIRT,"这笔订单还没发货，能取消整单吗？",None,None),
    ("cancel-negated",SHIRT,"已经下单了，不想取消其中两件，只是看看这款的面料成分。",None,None),
    ("component-return","RETAIL-rishi-47738462535930","我收到了一盒，这盒里面的茶包想单退两袋，能退吗？",None,None),
    ("future-return",SHIRT,"我还没下单，如果收到以后想退其中两件，可以吗？",None,None),
    ("already-returned",SHIRT,"我已经退过其中两件了，退款什么时候到账？",None,None),
    ("genuine-mismatch",SHIRT,"下单选了蓝色4码，拆包发现错寄成红色4码那款，怎么登记？","wrong_item",None),
)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("origin")
    ap.add_argument("output",type=Path)
    ap.add_argument("--require-pass",action="store_true")
    args=ap.parse_args()

    def check(case):
        name,sku,question,service,count=case
        r=m.ask(args.origin,dict(id=name,sku=sku,question=question))
        return dict(id=name,sku=sku,question=question,expected=[service,count],answer=r,
                    passed=(r.get("after_sales_service"),r.get("after_sales_quantity"))==(service,count))

    with ThreadPoolExecutor(2) as workers:
        rows=list(workers.map(check,CASES))
    args.output.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
    print(sum(row["passed"] for row in rows),"/",len(rows),flush=True)
    for row in rows:
        if not row["passed"]:
            print(row["id"],row["expected"],row["answer"].get("after_sales_service"),row["answer"].get("after_sales_quantity"),flush=True)
    if args.require_pass:
        assert all(row["passed"] for row in rows)


if __name__=="__main__":
    main()
