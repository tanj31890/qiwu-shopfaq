"""Replay the reported sand-sieve dialogue, field choices and verbatim questions."""
import argparse
from importlib import import_module
from urllib.parse import urlsplit


suite = import_module("store-order-consultation")
store = suite.store
FACTS = "成交商品资料"
HISTORY = "本商品咨询记录"
OFFER = ["标签适用年龄", "小零件警示", "每盒筛具数"]


def run(origin):
    target = urlsplit(origin)
    assert target.hostname == "127.0.0.1" and target.port not in {None, 8761, 8768}
    suite.wait_for_model(origin)
    buyer, other = (store.customer(origin, i) for i in (1, 2))
    count = 0

    def ask(q, turns, wanted=(), excluded=(), *, sources=(), order="CO-1103", sku="L1",
            auth=buyer, code=200, remember=True):
        nonlocal count
        prev = next((t["context_question"] for t in reversed(turns) if t["context_question"]), "")
        result = store.call(origin, store.ORDERS + "/consult", dict(order_id=order, sku=sku, question=q,
                            history=turns, previous_question=prev), auth, code)
        text = result.get("text", str(result)).replace(" ", "")
        assert all(term.replace(" ", "") in text for term in wanted), (q, result)
        assert all(term.replace(" ", "") not in text for term in excluded), (q, result)
        if sources:
            assert [p.get("source") for p in result.get("parts", [result])] == list(sources), (q, result)
        if remember and code == 200:
            turns.append({"question": q, "context_question": result.get("context_question", ""),
                          **({"followup": result["followup"]} if result.get("followup") else {})})
        count += 1
        return result

    h = []
    q = "这个大概多大"
    first = ask(q, h, ("未列明", "外形尺寸", *OFFER), ("厘米", "毫米"), sources=(FACTS,))
    assert first["followup"] == {"kind":"purchase_fields", "fields":OFFER}
    listed = list(h)
    all_values = ("标签适用年龄为六岁以上", "小零件警示为内含小零件", "每盒筛具数为5件")
    ask("都显示", h, all_values, sources=(FACTS,)*3)
    exact = ask("算了重复一下第一个问题是什么", h, ("「"+q+"」",), ("5件", "六岁以上", "未列"), sources=(HISTORY,))
    assert exact["text"] == "你当时的原话是「这个大概多大」。"
    ask("第一题再答一次", h, ("未列明", "外形尺寸", *OFFER), ("原话",), sources=(FACTS,))

    ask("查看全部", list(listed), all_values, sources=(FACTS,)*3)
    ask("都讲讲", list(listed), all_values, sources=(FACTS,)*3)
    ask("全看", list(listed), all_values, sources=(FACTS,)*3)
    legacy = [{"question":q,"context_question":q}]
    ask("刚才那几项都讲讲", legacy, all_values, sources=(FACTS,)*3)
    old_chat = [{"question":text,"context_question":text}
                for text in (q, "都显示", "算了重复一下第一个问题是什么")]
    ask("把刚才列的那些全显示", list(old_chat), all_values, sources=(FACTS,)*3)
    ask("第一轮列的选项，都显示", list(old_chat), all_values, sources=(FACTS,)*3)
    changed = old_chat + [{"question":"这件单价多少？","context_question":"这件单价多少？"}]
    ask("把刚才列的那些全显示", changed, ("没有", "字段"), all_values)
    ask("之前问尺寸的那条，复述原话。", list(old_chat), ("「这个大概多大」",), sources=(HISTORY,))
    ambiguous = [*old_chat, {"question":"这件产品的外形尺寸是多少？","context_question":""}]
    ask("之前问尺寸的那条，复述原话。", ambiguous, ("多轮", "第几轮"), ("「", "5件"))
    for field, value in zip(OFFER, all_values):
        ask(field, list(listed), (value,), tuple(v for v in all_values if v != value), sources=(FACTS,))
    single = list(listed)
    ask("先只看年龄", single, (all_values[0],), all_values[1:], sources=(FACTS,))
    ask("那第二项呢", single, (all_values[1],), (all_values[0],all_values[2]), sources=(FACTS,))
    ask("依据是什么？", single, (all_values[1],), (all_values[0],all_values[2]), sources=(FACTS,))
    ask("查看全部", single, all_values, sources=(FACTS,)*3)
    ask("这一行的成交单价是多少？", h, ("¥41.90",), sources=("商城订单成交记录",))
    ask("把第一轮列的选项都看一下", h, all_values, sources=(FACTS,)*3)
    ask("第一轮的第二项再说一次", h, (all_values[1],), (all_values[0],all_values[2]), sources=(FACTS,))
    ask("都显示", [], ("没有", "字段"), all_values)
    unrelated = [{"question":"成交单价是多少？","context_question":"成交单价是多少？"}]
    ask("都显示", unrelated, ("没有", "字段"), all_values)
    blank = [{"question":"我想知道这套筛具放在书架上合适吗？","context_question":""}]
    ask("第一题的原话是什么", blank, ("「我想知道这套筛具放在书架上合适吗？」",), sources=(HISTORY,))
    ask("第一个问题再答一次", list(blank[:1]), ("没有可复核",), ("合适",))
    ask("第一题的原话是什么", [{"question":"","context_question":""}], ("没有可复述",))
    for bad in ({"question":"CO-1104 的私有资料？","context_question":""},
                {"question":q,"context_question":"查 CO-1104 的资料"}):
        ask("第一题的原话是什么", [bad], ("没有可复述",), ("CO-1104",q))
    escaped = [{"question":q, "context_question":q, "followup":{"kind":"purchase_fields","fields":["船体外宽"]}}]
    ask("看全部", escaped, ("没有",), ("18厘米","六岁以上"))
    ask("第一题的原话是什么", list(listed), code=404, auth=other)

    boat = []
    reply = ask("这件实际尺寸大概有多大？", boat, ("外形尺寸", "船体外宽", "18厘米"),
                ("电池规格为",), sku="L2", sources=(FACTS,))
    assert reply["followup"]["fields"] == ["船体外宽"]
    ask("都显示", boat, ("船体外宽为18厘米",), ("两节",), sku="L2", sources=(FACTS,))
    ask("适合多大孩子玩？", [], ("六岁以上",), ("外形尺寸",), sources=(FACTS,))

    # Two independent menus on the same SKU. Resolve an explicit round and
    # clarify an unqualified historical choice without silently mixing menus.
    menus = []
    ask(q, menus, ("未列明",), order="CO-1105", sku="L1")
    subset = ask("每套螺栓数和底板孔中心距要核对哪项？", menus, ("可核对",), order="CO-1105", sku="L1")
    assert len(subset["followup"]["fields"]) == 2, subset
    ask("前面列的选项都显示", list(menus), ("不同", "第几轮"), ("39毫米", "4件"), order="CO-1105", sku="L1")
    ask("第二轮列的所有选项", list(menus), ("39毫米", "4件"), ("60毫米",), sources=(FACTS,FACTS), order="CO-1105", sku="L1")

    bowl = "RETAIL-wilderdog-43910220546221"
    book = "RETAIL-blackwing-56736541573492"
    keyboard = "RETAIL-keychron-44953191448665"
    bought = store.order(origin, buyer, [(bowl,1),(book,1),(keyboard,1)], received=True)["id"]
    ask(q, [], ("5×8×8英寸",), ("未列明",), sources=("Wilderdog 商品页",), order=bought, sku=bowl)
    doc = []
    missing = ask("这件产品整体有多大？", doc, ("外形尺寸", "页"), order=bought, sku=book)
    assert missing["followup"]["kind"] == "document_fields"
    official = ask("全看", doc, ("48页", "100克/平方米"), sources=("Blackwing 商品页",)*len(missing["followup"]["fields"]),
                   order=bought, sku=book)
    assert all(part["url"].startswith("https://") for part in official["parts"])
    key_menu = []
    offer = ask(q, key_menu, ("外形尺寸",), order=bought, sku=keyboard)
    fields = offer["followup"]["fields"]
    assert len(fields) == 6 and offer["followup"]["kind"] == "document_fields", offer
    ask("先选第六项", key_menu, (fields[5]+"为",), (fields[4]+"为",), order=bought, sku=keyboard)
    ask("那第五项呢", key_menu, (fields[4]+"为",), (fields[5]+"为",), order=bought, sku=keyboard)
    print(f"Passed {count} verbatim-question, offered-field, selection and grounded-size HTTP turns.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    run(parser.parse_args().origin.rstrip("/"))
