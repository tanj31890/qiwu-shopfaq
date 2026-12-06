"""Exercise the separate purchase snapshot, order ledger and public catalogue paths over HTTP."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def call(origin, path, payload=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    with urlopen(Request(origin + path, data=data, headers=headers), timeout=120) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--observe", action="store_true")
    args = parser.parse_args()
    def read(path, payload=None, token=None):
        return call(args.origin.rstrip("/"), path, payload, token)

    assert read("/api/commerce/field-suggestions")["ready"]
    tokens = {i: read("/api/store/demo-login", {"account": f"demo-0{i}"})["token"] for i in (1, 2)}
    order_path = "/api/commerce/after-sales/order-context/"
    guide = "/api/commerce/after-sales/service-guide"
    flags = dict(multiple=True, line_navigation=True, plan_queries=True, cross_orders=True, explain=True, product_answers=True)
    cases = [
        (1, "CO-1101", "L3", "我买的那件雨衣是什么颜色？", "颜色", "clarify", ("未列明", "标签")),
        (2, "CO-1102", "L2", "我下单的雨衣原来选的是啥色儿？", "颜色", "clarify", ("未列明", "标签")),
        (1, "CO-1105", "L2", "我这件是啥色儿的呀？", "颜色", "clarify", ("未列明", "标签")),
        (1, "CO-1105", "L2", "是什么重量", "重量", "clarify", ("猫砂踏板", "未查到", "重量")),
        (1, "CO-1105", "L2", "这个踏板到底几斤？", "重量", "clarify", ("未查到", "重量")),
        (1, "CO-1105", "L2", "连同外包装有多重？", "含包装重量", "clarify", ("未查到", "含包装重量", "包裹")),
        (1, "CO-1105", "L2", "这个能承受多重？", "承重", "clarify", ("未列明承重", "说明书")),
        (1, "CO-1105", "L2", "整板外宽是多少？", "整板外宽", "direct", ("34厘米",)),
        (1, "CO-1103", "L2", "这个商品是哪里生产的？", "产地", "clarify", ("未查到", "产地")),
        (1, "CO-1101", "L3", "能查一下雨衣的防水等级？", "防水指标", "clarify", ("未列明防水指标",)),
        (1, "CO-1101", "L3", "雨衣是哪一个色的？", "颜色", "clarify", ("M码", "未列明")),
        (1, "CO-1101", "L2", "雨衣是哪一个色的？", "scope", None, ()),
        (1, "CO-1101", "L3", "查我下单时选的颜色", "颜色", "clarify", ("M码", "未列明")),
        (1, "CO-1105", "L2", "帮我查查帽子的颜色", "scope", None, ()),
        (1, "CO-1101", "L3", "收到的这件雨衣看着偏蓝，能确认实物颜色吗？", "实收颜色", "clarify", ("实物", "照片")),
        (1, "CO-1101", "L3", "我买的时候是不是选的M码？", "尺码", "direct", ("M码",)),
        (2, "CO-1102", "L2", "这行雨衣下单时选的是哪一码？", "尺码", "direct", ("L码",)),
        (1, "CO-1101", "L3", "帮我核对这件的尺码和颜色", "颜色与尺码", "clarify", ("M码", "未列明颜色")),
        (1, "CO-1101", "L3", "这件M码雨衣后领往下到衣摆有多长？", "衣身后中长", "model", ("62厘米",)),
        (1, "CO-1105", "L2", "想了解一下这个品牌是怎么创立的", "品牌创立资料", "clarify", ("未列明", "品牌")),
        (1, "CO-1105", "L2", "我想看看这个商品的背景信息", "商品背景", "clarify", ("想查", "品牌")),
        (1, "CO-1103", "L2", "这个牌子哪一年成立的？", "品牌创立资料", "clarify", ("未列明", "官方")),
        (1, "CO-1103", "L2", "这个品牌有什么来历？", "品牌创立资料", "clarify", ("未列明", "官方")),
        (1, "CO-1103", "L2", "设计这款的来历是什么？", "产品设计背景", "clarify", ("未列明", "设计")),
        (1, "CO-1105", "L2", "帮我看看这笔订单的账单明细", "订单账单", "direct", ("订单", "实付", "¥110.70", "¥46.90", "¥29.90", "¥33.90")),
        (1, "CO-1105", "L2", "想对一下这笔订单当时一共付了多少钱", "订单账单", "direct", ("实付", "¥110.70")),
        (1, "CO-1105", "L2", "查这件商品的实付金额", "商品行账单", "direct", ("商品行 L2", "¥46.90")),
        (1, "CO-1105", "L2", "能查原支付的银行卡流水编号吗？", "支付流水", "clarify", ("没有", "支付平台")),
        (1, "CO-1105", "L2", "这件商品的退款金额是多少", "settlement", None, ()),
        (1, "CO-1103", "L2", "要装几节几号电池？", "电池规格", "model", ("两节七号电池",)),
    ]
    failures = []

    def check(question, valid, response):
        if args.observe or not valid:
            print(question, json.dumps(response, ensure_ascii=False))
        if not valid:
            failures.append(question)

    for account, order, line, question, field, method, fragments in cases:
        response = read(guide, dict(order_id=order, line_id=line, question=question, **flags), tokens[account])
        answer = response.get("product_answer", {})
        if field == "scope":
            valid = response.get("scope_confirmation_required") is True and not answer
        elif method is None:
            valid = response.get("intent") == field and bool(response.get("service_record"))
        else:
            valid = (answer.get("field") == field and answer.get("method") == method
                     and all(word in answer["text"] for word in fragments))
        check(question, response.get("scope") == dict(order_id=order, line_id=line) and valid, response)

    try:
        read(guide, dict(order_id="CO-1101", line_id="L3", question="查这笔订单账单", **flags), tokens[2])
    except HTTPError as error:
        assert error.code == 404
    else:
        raise AssertionError("Foreign account could read example order")

    sku = "RETAIL-wilderdog-42400829669549"
    def shop(question):
        return read("/api/store/consult", dict(sku=sku, quantity=1, question=question, history=[], catalogue_context=None))

    for question, fragments in (("想了解这个品牌是怎么创立的", ("未列明", "官方介绍")),
                                ("我想看看这个商品的背景信息", ("想查", "设计背景"))):
        response = shop(question)
        check(question, response.get("mode") == "clarify" and not response.get("recommendation")
              and all(word in response.get("message", "") for word in fragments), response)
    for question in ("帮我看看这笔订单的账单明细", "原来下单时选的是啥色儿？", "能查原支付的银行卡流水编号吗？"):
        response = shop(question)
        check(question, response.get("after_sales") is True
              and "订单与售后" in response.get("after_sales_hint", "") and not response.get("recommendation"), response)
    selected_colour = shop("这款选的是啥色儿的？")
    proof = read("/api/store/proof", {"sku": sku, "quantity": 1, "field": "颜色"})["claim"]
    check("当前目录规格的颜色", selected_colour.get("recommendation", {}).get("fields") == ["颜色"]
          and proof.get("status") == "answered" and proof.get("citations") == [sku]
          and ("黄" in str(proof.get("value")) or "yellow" in str(proof.get("value")).lower()), (selected_colour, proof))

    if args.observe:
        order = read(order_path + "CO-1105", token=tokens[1])
        print("order snapshot", json.dumps(order, ensure_ascii=False))
    if failures and not args.observe:
        raise AssertionError(f"Unverified consultation cases: {failures}")
    total = len(cases) + 6
    print(f"{total - len(failures)}/{total} consultation answers verified, plus foreign-order access check")


if __name__ == "__main__":
    main()
