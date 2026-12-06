"""Verify purchased-line reference boundaries through the consultation endpoint."""

import argparse
from pathlib import Path
from runpy import run_path
from urllib.error import HTTPError


SCOPED_READ = dict(multiple=True, line_navigation=True, plan_queries=True, cross_orders=True,
                   explain=True, product_answers=True)
PACKAGE_QUESTION = "筛沙用的这一盒有几把小铲子？我只问小铲。"


def verify(origin):
    shared = run_path(str(Path(__file__).with_name("purchased-model-impact.py")))
    call = shared["call"]
    endpoint = shared["PRODUCT_ENDPOINT"]
    tokens = {}
    for account in ("demo-01", "demo-02"):
        reply, _ = call(origin, "/api/store/demo-login", {"account": account})
        tokens[account] = reply["token"]

    def ask(order, line, question, account="demo-01"):
        result, _ = call(origin, endpoint, dict(SCOPED_READ, order_id=order, line_id=line, question=question),
                         tokens[account])
        assert result["scope"] == {"order_id": order, "line_id": line}, result
        return result

    for question in ("查这件的发货运单现在显示什么状态", "帮我查这件的寄出运单状态。"):
        result = ask("CO-1103", "L1", question)
        assert result.get("intent") == "parcel", result
        assert result["service_record"]["scope"] == result["scope"], result

    for question in ("我想看看这件商品还能不能申请退货", "查一下这件商品仍然可以办理退货吗？"):
        result = ask("CO-1106", "L2", question, "demo-02")
        assert result.get("intent") == "eligibility", result

    result = ask("CO-1103", "L1", PACKAGE_QUESTION)
    assert not result.get("scope_confirmation_required") and result.get("intent") is None, result
    for line, question, target in (
        ("L2", PACKAGE_QUESTION, "L1"),
        ("L1", "查木岬声光模型船的发货运单。", "L2"),
        ("L1", "L2筛沙用的这一盒有几把小铲子？我只问小铲。", None),
        ("L1", "我想问朋友名下的这件商品还能不能申请退货", None),
    ):
        result = ask("CO-1103", line, question)
        assert result.get("scope_confirmation_required") and result.get("suggested_line_id") == target, result
        assert not any(result.get(key) for key in ("intent", "product_answer", "service_record")), result

    try:
        ask("CO-1103", "L1", PACKAGE_QUESTION, "demo-02")
    except HTTPError as error:
        assert error.code == 404, error
    else:
        raise AssertionError("The second account could read the first account's order")
    print("10 purchased routing and authorization checks passed")

    original = dict(SCOPED_READ, order_id="CO-1103", line_id="L1", question="我量的实物有多宽？")
    for item in ({"kind": "count"}, {"kind": "included", "object": "CO-1106"},
                 {"kind": "capacity", "object": "筛具", "line_id": "L2"}, {"kind": "purchase", "object": "筛具"}):
        try:
            call(origin, endpoint, dict(original, confirmed_product_query=item), tokens["demo-01"])
        except HTTPError as error:
            assert error.code == 400, error
        else:
            raise AssertionError("Invalid confirmed product query was accepted")
    result, _ = call(origin, endpoint, dict(original, confirmed_product_query={"kind": "purchase"}), tokens["demo-01"])
    answer = result["product_answer"]
    assert answer["confirmed_scope"] and answer["field"] == "已购数量" and "2盒" in answer["text"], result
    conflict = dict(original, question="木岬声光模型船的商品用途？", confirmed_product_query={"kind": "purchase"})
    result, _ = call(origin, endpoint, conflict, tokens["demo-01"])
    assert result.get("suggested_line_id") == "L2" and not result.get("product_answer"), result
    print("6 confirmed-query validation and scope checks passed")

    named = (
        ("CO-1103", "L2", "L1", "demo-01", "帮我查模型船已经记账的退款金额。", "settlement"),
        ("CO-1105", "L2", "L3", "demo-01", "请看猫砂踏板的包裹运单号。", "parcel"),
        ("CO-1103", "L1", "L2", "demo-01", "筛沙那一盒里装了多少把小耙子？", None),
        ("CO-1103", "L2", "L1", "demo-01", "先告诉我模型船这一盒带不带那把十字螺丝刀？", None),
        ("CO-1102", "L3", "L1", "demo-02", "里边那份豆饮的净含量是多少？", None),
    )
    for order, active, other, owner, question, expected in named:
        result = ask(order, active, question, owner)
        assert not result.get("scope_confirmation_required") and result.get("intent") == expected, result
        if expected:
            assert result["service_record"]["scope"] == result["scope"], result
        wrong_line = ask(order, other, question, owner)
        assert wrong_line.get("scope_confirmation_required") and wrong_line.get("suggested_line_id") == active, wrong_line
        assert not any(wrong_line.get(key) for key in ("intent", "service_record", "product_answer")), wrong_line
    print("10 named-item and current/other-line checks passed")

    deadline_questions = (
        "现在还在退货期限里吗？",
        "我想查这件目前有没有超过退换时限？",
        "还有几天可以申请退货？",
        "我现在还能申请售后吗？",
        "我最晚哪天可以退？",
        "过了今天还能换吗？",
        "现在退还来得及不？",
        "到哪天之前能退货？",
    )
    for question in deadline_questions:
        result = ask("CO-1105", "L2", question)
        assert result.get("intent") == "eligibility" and not result.get("scope_confirmation_required"), result

    for question in ("猫砂踏板现在还在退货期限里吗？", "猫砂踏板最迟什么时候能申请退货？",
                     "L2 还有几天可以申请退货？"):
        current = ask("CO-1105", "L2", question)
        assert current.get("intent") == "eligibility" and not current.get("scope_confirmation_required"), current
        other = ask("CO-1105", "L3", question)
        assert other.get("scope_confirmation_required") and other.get("suggested_line_id") == "L2", other
        assert not any(other.get(key) for key in ("intent", "service_record", "product_answer")), other

    for question in ("朋友名下的猫砂踏板现在还在退货期限里吗？", "我朋友买的这个过了今天还能换吗？",
                     "CO-1106 L2 还在退货期限吗？"):
        result = ask("CO-1105", "L2", question)
        assert result.get("scope_confirmation_required") and not result.get("suggested_line_id"), result
        assert not any(result.get(key) for key in ("intent", "service_record", "product_answer")), result

    result = ask("CO-1105", "L2", "现在还在保修期内吗？")
    assert result.get("intent") is None and "保修期限" in result["service_help"]["text"], result
    result = ask("CO-1105", "L2", "我最晚哪天可以退票？")
    assert result.get("intent") is None, result
    print("19 return-deadline, scope and unrelated-topic checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", help="Local model or catalogue service started with --demo-login")
    verify(parser.parse_args().origin.rstrip("/"))
