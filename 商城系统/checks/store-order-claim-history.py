"""Exercise multiple return and exchange applications for the same purchased SKU."""
import argparse
from importlib import import_module
from os import environ
from pathlib import Path
import sys
from urllib.parse import urlsplit
from uuid import uuid4


suite = import_module("store-order-consultation")
store = suite.store
SKU = "RETAIL-primary-43821397573691"


def identical_timestamps(order, first, later, exchange):
    # The live store creates separate requests at microsecond precision. Exercise
    # the lower-precision historical case using copies of the same API records.
    work = Path(__file__).resolve().parents[1] / "work"
    sys.path[:0] = [str(work / name) for name in (
        "v169-runtime", "v169-recovery", "v169-model", "v133-astra-compiled-source-runtime/shopfaq")]
    from store_order_consult import select_claims

    stamp = first["created"]
    rows = dict(order, returns=[dict(later, created=stamp), first], exchanges=[dict(exchange, created=stamp)])
    line = {"sku": SKU}
    for question, expected in (
        ("第一笔退货申请状态", [first["id"]]),
        ("最近一笔退货申请状态", [later["id"]]),
        ("最近一笔售后申请状态", [first["id"], later["id"], exchange["id"]]),
    ):
        records, scoped = select_claims(rows, line, question)
        assert scoped and {entry["id"] for _, entry in records} == set(expected), (question, records)
    legacy = dict(rows, id="CO-1103")
    records, _ = select_claims(legacy, line, "最近一笔退货申请状态")
    assert {entry["id"] for _, entry in records} == {first["id"], later["id"]}


def verify(origin):
    target = urlsplit(origin)
    assert target.scheme == "http" and target.hostname == "127.0.0.1" and target.port not in {None, 8761, 8768}
    suite.wait_for_model(origin)
    buyer, other = (store.customer(origin, n) for n in (1, 2))
    operator = {"X-ShopFAQ-Operator": Path(environ["SHOPFAQ_TEST_OPERATOR_KEY_FILE"]).read_text().strip()}
    order = store.order(origin, buyer, [(SKU, 6), (store.KIT, 1)], received=True)
    requests = 0

    def create(kind, quantity):
        nonce = str(uuid4())
        current = store.call(origin, store.ORDERS + "/" + kind, dict(order_id=order["id"], sku=SKU, quantity=quantity,
                             reason="分开办理两批商品", request=nonce), buyer)["order"]
        return next(row for row in current[kind + "s"] if row["request"] == nonce)

    def update(kind, row, action, **changes):
        payload = dict(action=action, expected_revision=row["revision"], note="已核对本次实收数量",
                       request_id=str(uuid4()), **changes)
        return store.call(origin, f"/api/operator/store-{kind}s/{row['id']}/transition", payload, operator)["claim"]

    def ask(question, *, prior=None, sku=SKU, customer=buyer, code=200):
        nonlocal requests
        requests += 1
        return suite.ask(origin, customer, order, sku, question, previous=prior, status=code)

    first = create("return", 2)
    later = create("return", 1)
    exchange = create("exchange", 2)
    exchange = update("exchange", exchange, "approve", quality_verified=True)
    exchange = update("exchange", exchange, "receive", quantity_received=1)
    first = update("return", first, "approve")
    first = update("return", first, "receive", quantity_received=2)
    first = update("return", first, "complete")
    old, new, replacement = (row["id"] for row in (first, later, exchange))
    amount = f"¥{sum(entry['amount_cents'] for entry in first['ledger'] if entry['kind'] == 'refund')/100:.2f}"
    for question, expected, excluded in (
        (f"帮我看看 {old.lower()} 办到哪一步了？", [old, "商城退款已记账"], [new, replacement]),
        (f"{old} 和 {new} 的退货申请分别是什么状态？", [old, new, "商城退款已记账", "待审核"], [replacement]),
        ("我有两笔退货申请，分别怎么样了？", [old, new, "商城退款已记账", "待审核"], [replacement, "尺码"]),
        ("我第一次退货走到哪一步了？", [old, "商城退款已记账"], [new, replacement]),
        ("第二笔退货申请进度？", [new, "待审核"], [old, replacement]),
        ("第三笔退货申请是什么状态？", ["未查到"], [old, new, replacement]),
        ("这件的售后申请最新一笔到哪一步了？", [replacement, "部分实收 1 / 2"], [old, new]),
        ("最近更新的售后申请是什么状态？", [old, "已记账"], [new, replacement]),
        (first["created"][:10] + " 提交的退货是哪笔？", [old, new], [replacement]),
        ("2020年1月2日提交的退货申请是什么状态？", ["未查到"], [old, new, replacement]),
        (f"{replacement} 的退货退款进度？", ["未查到"], [amount, old, new]),
        ("最近提交的退货申请实际退了多少？", [new, "没有已记录"], [amount, old]),
        (f"{old} 与 {new} 的实际退款分别是多少？", [old, new, amount, "没有已记录"], [replacement]),
        ("这件累计实际退了多少款？", ["账簿记录合计", amount], [replacement]),
        ("那笔退货现在实际退了多少？", [old, new, "请指定"], [amount, replacement]),
        (f"{old} 和 {replacement} 实际退款分别是多少？", [old, replacement, amount, "为换货申请"], [new]),
        (f"{replacement} 换货进度？顺便核对这件什么材质？",
         [replacement, "部分实收 1 / 2", "100% 棉"], [old, new, "已批准，待寄回"]),
    ):
        reply = ask(question)
        assert all(value in reply["text"] for value in expected), (question, expected, reply)
        assert not any(value in reply["text"] for value in excluded), (question, excluded, reply)
    same_day = ask(first["created"][:10] + " 提交的退货申请分别是什么状态？")
    assert same_day["text"].index(new) < same_day["text"].index(old), same_day
    earlier = ask("这件最早一笔退货进度如何？")
    latest = ask("最近一笔退货进度如何？")
    third = create("return", 1)
    carried = ask("那笔退货现在实际退了多少？", prior=earlier["context_question"])
    assert old in carried["text"] and amount in carried["text"] and new not in carried["text"], carried
    for prior, wanted, missing in ((earlier, old, False), (latest, new, True)):
        money = ask("那实际呢？", prior=prior["context_question"])
        assert wanted in money["text"] and third["id"] not in money["text"], money
        assert ("没有已记录" in money["text"]) == missing and (amount in money["text"]) != missing, money
        replay = ask("哪里写的？", prior=money["context_question"])
        assert replay["parts"] == money["parts"], replay
    newer = ask("最近提交的退货申请实际退了多少？")
    assert third["id"] in newer["text"] and new not in newer["text"], newer
    sibling = ask(f"{old} 退货申请状态？", sku=store.KIT)
    assert sibling["method"] == "scope" and amount not in sibling["text"]
    foreign = ask("我另一个订单 CO-1103 的退货申请状态怎样？")
    assert foreign["method"] == "scope" and old not in foreign["text"]
    ask(f"{old} 的申请进度？", customer=other, code=404)
    identical_timestamps(order, first, later, exchange)
    print(f"Passed {requests} same-SKU HTTP checks and four equal-timestamp ordering checks.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    verify(parser.parse_args().origin.rstrip("/"))
