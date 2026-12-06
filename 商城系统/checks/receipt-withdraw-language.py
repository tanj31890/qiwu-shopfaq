"""Use the public shop to distinguish a requested withdrawal from an ordinary progress check."""
import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    kit = "RETAIL-kikkerland-44878903476281"
    identifier = "MI-0123456789ABCD"

    def ask(question, expected, history=(), context=None, sku=kit, expected_id=None):
        body = dict(sku=sku, question=question, quantity=1, history=list(history), catalogue_context=context)
        req = Request(origin + "/api/store/consult", json.dumps(body).encode(), {"Content-Type":"application/json"})
        with urlopen(req, timeout=75) as response:
            payload = json.load(response)
        hint = payload.get("after_sales_hint", "")
        assert ("撤回登记" in hint) == expected, (question, payload)
        if expected:
            assert payload.get("after_sales_service") == "receipt_progress" and payload.get("after_sales_issue_id") == expected_id
            assert payload.get("after_sales_basis") == "context" and "并确认" in hint
        return payload.get("catalogue_context")

    ask("我之前报过少齿轮，刚在盒子底下找到了，怎么把这条登记撤回？", True)
    ask("填错了收货问题，这张问题工单我想撤销。", True)
    ask("请把 " + identifier.lower() + " 撤回。", True, expected_id=identifier)
    first = "上次报的缺件现在处理到哪一步了？"
    context = ask(first, False)
    ask("那我想撤回这条。", True, [first], context)
    try:
        ask("那我想撤回这条。", False, [first], context, sku="SHOP-04-01-01")
    except HTTPError as error:
        assert error.code == 400, error
    for question in ("找到了配件，但先不要撤回缺件登记。", "我还没登记缺件，要怎么撤回？",
                     "怎么撤回退货申请？", "我要取消这笔订单，商品也有破损。",
                     "别撤回，帮我看看之前报过缺件的工单到了哪一步。", "我刚拆开少个齿轮，要登记。",
                     "我想撤回对这个商品的评价。", "怎么撤回朋友的缺件登记？", "已经撤回的工单还能看到吗？"):
        ask(question, False)
    print("15 consultation turns passed for receipt withdrawal, selected SKU, confirmation and unrelated actions.")


if __name__ == "__main__":
    main()
