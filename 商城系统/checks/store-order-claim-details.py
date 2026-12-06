"""Check which party supplied each detail of a real return or exchange."""
import argparse
from importlib import import_module
from os import environ
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4


suite = import_module("store-order-consultation")
store = suite.store


def verify(origin):
    target = urlsplit(origin)
    assert target.scheme == "http" and target.hostname == "127.0.0.1" and target.port not in {None, 8761, 8768}
    suite.wait_for_model(origin)
    buyer, other = (store.customer(origin, n) for n in (1, 2))
    operator = {"X-ShopFAQ-Operator": Path(environ["SHOPFAQ_TEST_OPERATOR_KEY_FILE"]).read_text().strip()}
    sku = store.SHIRT
    order = store.call(origin, store.ORDERS, dict(
        request=str(uuid4()), destination_id="north-office",
        lines=[{"sku": sku, "quantity": 3}, {"sku": store.KIT, "quantity": 1}]), buyer)["order"]
    store.receive_order(origin, order["id"], buyer)
    buyer_location = order["delivery"]["location"]
    assert buyer_location
    customer_reason = "袖长不合适，想把这件退回"
    exchange_reason = "希望换同规格，右袖接缝开线"
    rejection_note = "小票所列商品与本次申请不同，请核实。"
    approval_note = "已核对破损情况，同意换货。"
    carrier, tracking = "青桐快递", "QT" + uuid4().hex[:14].upper()
    checks = 0

    def submit(kind, reason):
        nonce = str(uuid4())
        order_view = store.call(origin, store.ORDERS + "/" + kind, dict(
            order_id=order["id"], sku=sku, quantity=1, reason=reason, request=nonce), buyer)["order"]
        return next(row for row in order_view[kind + "s"] if row["request"] == nonce)

    def review(kind, record, action, note, **changes):
        return store.call(origin, f"/api/operator/store-{kind}s/{record['id']}/transition", dict(
            action=action, note=note, expected_revision=record["revision"], request_id=str(uuid4()), **changes),
            operator)["claim"]

    def handoff(record, mode, **changes):
        response = store.call(origin, store.ORDERS + "/exchange-handoff", dict(
            order_id=order["id"], claim_id=record["id"], expected_revision=record["revision"],
            mode=mode, request=str(uuid4()), **changes), buyer)["order"]
        return next(row for row in response["exchanges"] if row["id"] == record["id"])

    def check(question, *, present=(), absent=(), sources=(), method=None, prior=None):
        nonlocal checks
        result = suite.ask(origin, buyer, order, sku, question, previous=prior)
        assert all(s in result["text"] for s in present), (question, result)
        assert all(s not in result["text"] for s in absent), (question, result)
        assert set(sources) <= {p.get("source") for p in result["parts"]}, (question, result)
        if method:
            assert {p["method"] for p in result["parts"]} == {method}, (question, result)
        checks += 1
        return result

    first = submit("return", customer_reason)
    second = submit("exchange", exchange_reason)
    returned, exchanged = first["id"], second["id"]
    check(f"{returned} 商家审核备注写了什么？", present=(returned, "未查到"), absent=(customer_reason, exchanged),
          sources=("商家审核记录",), method="missing")
    review("return", first, "reject", rejection_note)
    second = review("exchange", second, "approve", approval_note, quality_verified=True)

    applied, reviewed = "顾客提交的退换申请", "商家审核记录"
    check(f"{returned} 我当时退货申请里写的理由是什么？", present=(returned, customer_reason),
          absent=(exchanged, rejection_note), sources=(applied,))
    check(f"{returned} 店家为什么没给我通过？", present=(returned, rejection_note),
          absent=(customer_reason, exchanged), sources=(reviewed,))
    check(f"{returned} 退款被拒的原因是什么？", present=(rejection_note,), absent=("¥",), sources=(reviewed,))
    check(f"{exchanged} 换货的原因我写了什么？", present=(exchange_reason,), absent=(customer_reason,), sources=(applied,))
    check(f"{exchanged} 商家的审核备注是什么？", present=(approval_note,), absent=(returned, rejection_note),
          sources=(reviewed,))
    check(f"{exchanged} 被拒的理由是什么？", present=(exchanged, "未查到"), absent=(approval_note, rejection_note),
          sources=(reviewed,), method="missing")
    question = f"{returned} 是我当时怎么写的，还是商家审核时给的理由？"
    combined = check(question, present=(customer_reason, rejection_note), absent=(exchanged,), sources=(applied, reviewed))
    replay = check("哪里写的？", prior=combined["context_question"], sources=(applied, reviewed))
    assert replay["parts"] == combined["parts"]
    check("那商家怎么写的？", prior=combined["context_question"], present=(returned, rejection_note),
          absent=(customer_reason, exchanged), sources=(reviewed,))
    check(f"退货申请 {returned} 附了哪些照片凭证？", present=(returned, "未列"), absent=(exchanged,),
          sources=("本商品行退换记录",), method="missing")
    check(f"先别查签收时间，我想知道 {returned} 我填的退货原因。还有这件是什么材质？",
          present=(customer_reason, "100% 棉"), absent=("签收时间", "确认收货时间", exchanged),
          sources=(applied, "Primary 商品页"))

    for question in (f"{returned} 我该把商品寄到哪个详细地址？", f"{exchanged} 退回这个包裹该填哪个收件人和电话？",
                     "这件换货寄回时，我的收货地址就是退货地址吗？", f"{returned} 商家收件地址是什么？",
                     f"{returned} 这笔申请的收件地址是什么？", f"{exchanged} 我想确认店家的电话和地址。"):
        check(question, present=("未列", "商家"), absent=(buyer_location, order["delivery"]["label"]),
              sources=("本商品行退件交接记录",), method="missing")
    check("卖家的收件人和联系电话是多少？", prior=combined["context_question"], present=("未列", "商家"),
          absent=(buyer_location,), sources=("本商品行退件交接记录",), method="missing")
    check(f"{returned} 下单时我的收货地址是哪儿？", present=(buyer_location,), absent=("退件街道",))
    check(f"{returned} 原单商家寄给我的收件地址是哪儿？", present=(buyer_location,), absent=("退件街道",))
    question = f"{exchanged} 我登记的是柜台交回还是快递？"
    source = ("顾客退件交接登记",)
    check(question, present=(exchanged, "暂未登记"), absent=(carrier, returned), sources=source, method="missing")
    second = handoff(second, "counter")
    check(question, present=(exchanged, "当面交回"), absent=(tracking,), sources=source)
    second = handoff(second, "courier", carrier=carrier, tracking=tracking)
    check(question, present=(exchanged, "快递交寄", carrier, tracking), absent=("当面交回", returned), sources=source)
    check(f"{exchanged} 现在有效的退件运单和承运方分别是什么？", present=(carrier, tracking),
          sources=("本商品行退换物流记录",))
    handoff(second, "counter")
    check(question, present=(exchanged, "当面交回"), absent=(carrier, tracking), sources=source)

    sibling = suite.ask(origin, buyer, order, store.KIT, f"{returned} 店家为什么没给我通过？")
    assert sibling["method"] == "scope" and rejection_note not in sibling["text"]
    foreign = suite.ask(origin, other, order, sku, f"{returned} 我写的退货原因是什么？", status=404)
    assert customer_reason not in str(foreign) and buyer_location not in str(foreign)
    print(f"Passed {checks + 2} purchase-scoped claim evidence HTTP checks.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    verify(parser.parse_args().origin.rstrip("/"))
