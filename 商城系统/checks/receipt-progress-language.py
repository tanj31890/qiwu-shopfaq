"""Check that public product consultation directs record reads to authenticated orders."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


KIT = "RETAIL-kikkerland-44878903476281"
OTHER_SKU = "SHOP-04-01-01"
FIRST = "MI-0123456789ABCD"
SECOND = "MI-FEDCBA98765432"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    turns = 0

    def ask(question, expected, identifier=None, history=None, context=None, sku=KIT):
        nonlocal turns
        turns += 1
        body = dict(sku=sku, question=question, history=history or [], catalogue_context=context, quantity=1)
        request = Request(origin + "/api/store/consult", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urlopen(request, timeout=60) as response:
            result = json.load(response)
        assert (result.get("after_sales_service") == "receipt_progress") is expected, (question, result)
        assert result.get("after_sales_issue_id") == identifier, (question, result)
        if expected:
            assert set(result) <= {"mode","fields","catalogue_context","after_sales","after_sales_basis",
                                   "after_sales_service","after_sales_hint","after_sales_issue_id"}, result
            assert result["after_sales"] and result["after_sales_basis"] == "context"
            assert "订单" in result["after_sales_hint"] and "待核实" not in str(result)
        return result.get("catalogue_context")

    for question in (
        "我这单之前登记的缺件，现在处理到哪一步了？", "上周反映了盒子破损，后来有人跟进吗？",
        "少寄配件我已经反馈过了，到哪一步了？","我刚上报的错发，现在有什么消息？",
        "这条收货问题记录在哪里查看？", "我之前登记的漏件一直没回音，想看一下。",
        "我反映的缺件有下文了吗？","昨天报过漏件，有人管了吗？","我的缺件问题单为什么还没处理？",
        "之前开过一个缺件单，后面怎么一直没有答复？","上次登记的破损，后来怎么样了？",
        "前天报过收到的不对版，商家有回复了吗？","填过东西破损的单子了，我上哪儿看处理结果？",
        "已经填好了缺件登记表，店家那边回信了吗？"
    ):
        ask(question, True)
    opening = "帮我查一下 " + FIRST.lower() + " 的处理进度。"
    context = ask(opening, True, FIRST)
    history = [opening]
    for question in ("那现在呢？", "有新进展吗？"):
        context = ask(question, True, FIRST, history, context)
        history.append(question)
    ask("那有消息吗？", False, history=["这件商品还有库存吗？"], context=context)
    ask("有新进展吗？", False, history=history)
    try:
        ask("有新进展吗？", False, history=history, context=context, sku=OTHER_SKU)
    except HTTPError as err:
        assert err.code == 400
    ask(FIRST, True, FIRST)
    ask("查一下" + FIRST + "和" + SECOND + "这两条记录", True)
    ask(FIRST + "，再看一下" + FIRST + "的进展", True, FIRST)
    for question in (
        "我还没登记缺件，怎么查进度？", "这次少了齿轮，帮我直接登记一下。",
        "我之前登记的是缺件，现在想查退款进度。", "我报过破损，退货审批到哪一步了？",
        "已登记缺件，想查补发包裹送到哪了。","我上报过错发，换货处理得怎么样？",
        "我反馈过缺件，别查进度，直接登记这个新的。","如果我登记了缺件，之后怎么查记录？",
        "朋友登记的缺件工单，有进展吗？", "不是查缺件，帮我看看这款价格。",
        "MI-000XYZ这串怎么读？", "我没登记，打算用" + FIRST + "查一下。", FIRST + "的物流到哪了？",
        "上次报过缺件，这款现在是什么材质？", "刚开箱发现漏了配件，怎么补发？",
        "我之前报过缺件，想看看这个齿轮多大。","之前登记过缺件，看看外壳是什么颜色。",
        "之前报过价，今天收到的东西破损了，商家有回复了吗？","我填过破损商品的退货单，在哪里看审核结果？",
        "我还没填过东西破损的单子，去哪看处理结果？","我填过调查表，今天收到的不对版，店家回话了吗？"
    ):
        ask(question, False)
    print(f"{turns} public consultation turns passed for record handoff, record references and topic isolation")


if __name__ == "__main__":
    main()
