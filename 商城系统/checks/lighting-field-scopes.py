"""Check which part of the selected lamp a shopper is asking about."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

shopper = import_module("compound-shopper")
CASES = [
    ("52349900095768","从下面看到的那块圆盘，盘面是什么颜色的？","圆盘饰面","Clay"),
    ("52349900095768","挂在天花上的杆子和顶上那个盖子配的什么颜色？","吊杆与顶盖","Black"),
    ("52297808216344","关灯的时候，外面罩子的颜色叫什么？","灯罩颜色","Slate blue"),
    ("52297808216344","里面的发光模块本身用的是哪两种配色？","LED 灯模块","Grey/Brass"),
    ("52163377955096","放手机的托盘表面是什么颜色？","托盘饰面","Black"),
    ("52163377955096","散光的那个罩子表面是什么颜色？","扩散罩饰面","Bronze"),
    ("52787599409432","贴着天花板的那个盖子选的是什么颜色？","顶盖饰面","Chrome"),
    ("52168075510040","这款灯身表面是什么颜色和质感？","表面处理","Brushed Silver"),
    ("52349900095768","圆盘表面的涂层有多少毫米厚？",None,"厚度"),
    ("52163377955096","这款扩散罩的透光率是多少？",None,"透光率"),
]
TRANSFER = [
    ("52117045575960","玻璃球旁边圆盘的表面是什么配色？","圆盘饰面","Black"),
    ("52297947447576","天花板上贴着的那个盖子做成什么颜色？","顶盖饰面","White"),
    ("52384499728664","我页面上选的落地灯，外观饰面叫什么？","表面处理","Marquina Marble"),
    ("52384546324760","看起来像木纹，灯罩一定是实木做的吗？",None,"材质"),
]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline",action="store_true")
    args = parser.parse_args()
    def replay(case):
        variant, question, expected, value = case
        sku = "RETAIL-pablo-" + variant
        answer = shopper.ask(args.origin, dict(sku=sku,question=question), selected_quantity=0)
        rec = answer.get("recommendation",{})
        top = next(iter(rec.get("fields",[])),None)
        passed = top == expected and not any(answer.get(k) for k in ("questions","after_sales","buying","offer_switch","model_preparing"))
        if expected and passed:
            proof = shopper.api(args.origin,"proof",dict(sku=sku,field=expected,quantity=0))["claim"]
            passed = rec.get("basis")=="model" and proof["status"]=="answered" and proof["citations"]==[sku] and proof["value"]==value
        elif not expected and passed:
            passed = answer["mode"]=="clarify" and value in answer.get("message","")
        return sku,question,top,rec.get("basis"),passed
    with ThreadPoolExecutor(2) as pool:
        rows=list(pool.map(replay,CASES+TRANSFER))
    for row in rows:
        print(*row)
    print(f"{sum(r[-1] for r in rows)}/{len(rows)} lighting field scopes",flush=True)
    if not args.baseline:
        assert all(r[-1] for r in rows)
if __name__=="__main__":
    main()
