"""Check purchase prices, freight, waybills and per-line packing information on a trained isolated store."""
import argparse
from importlib import import_module
from os import environ
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4


suite = import_module("store-order-consultation")
store = suite.store
DRIVE = "RETAIL-ugreen-51032342266075"
BRUSH = "RETAIL-denman-57668572512639"
BOX = "RETAIL-blackwing-56976088465780"
ORDER, DELIVERY = "商城订单成交记录", "订单物流与时间记录"
PACKING, REVERSE = "本商品行包裹装箱记录", "本商品行退换物流记录"


def verify(origin):
    target = urlsplit(origin)
    assert target.scheme == "http" and target.hostname == "127.0.0.1" and target.port not in {None, 8761, 8768}
    suite.wait_for_model(origin)
    buyer, other = (store.customer(origin, n) for n in (1, 2))
    order = store.order(origin, buyer, [(DRIVE, 2), (BRUSH, 1), (BOX, 1)], received=True)
    order = store.call(origin, store.ORDERS + "/detail?id=" + order["id"], headers=buyer)["order"]
    split = store.call(origin, store.ORDERS + "/detail?id=CO-1010", headers=other)["order"]
    line = next(row for row in order["lines"] if row["sku"] == DRIVE)
    line_sum, total = (f"¥{amount / 100:.2f}" for amount in (line["subtotal_cents"], order["total_cents"]))
    carrier, tracking = (order["shipment"][key] for key in ("carrier", "tracking"))
    count = 0

    def ask(question, *, sku=DRIVE, purchase=order, prior=None, present=(), absent=(), sources=(), methods=None, parts=None):
        nonlocal count
        account = other if purchase is split else buyer
        result = suite.ask(origin, account, purchase, sku, question, previous=prior)
        assert all(s in result["text"] for s in present) and all(s not in result["text"] for s in absent), (question, result)
        assert set(sources) <= {p.get("source") for p in result.get("parts", ())}, (question, result)
        if methods:
            assert [p["method"] for p in result.get("parts", [result])] == methods, (question, result)
        if parts:
            assert len(result["parts"]) == parts, (question, result)
        count += 1
        return result

    def boxed(question, *, sku="L1", **checks):
        return ask(question, sku=sku, purchase=split, **checks)

    ask("这两只当时一共花了多少？其中运费单收了多少钱？", present=(line_sum, "未单列运费"),
        absent=(total,), methods=["facts", "missing"], sources=(ORDER,))
    ask("这单邮费是多少，有没有包邮？", sku=BRUSH, present=("未单列运费",), absent=("¥",), methods=["missing"])
    ask("快递费算在我这一行的钱里了吗？", sku=BOX, present=("费用承担方",), absent=("¥",), sources=(ORDER,))
    ask("整张订单实际多少钱？", present=(total,), absent=(line_sum,), sources=(ORDER,))
    first = ask("原先送这俩硬盘盒的是哪家，单号麻烦抄给我。", present=(carrier, tracking), sources=(DELIVERY,))
    ask("这把梳子是走哪家物流来的？我想把查件号码发给家里。", sku=BRUSH, present=(carrier, tracking))
    joined = ask("发我的那箱走的什么快递？另外木盒的盖子是怎么锁住的？", sku=BOX, present=(carrier, "楔块"),
                 sources=(DELIVERY, "品牌商品介绍"), parts=2)
    replay = ask("哪里写的？", sku=BOX, prior=joined["context_question"], present=(carrier, "楔块"))
    assert replay["parts"] == joined["parts"]
    ask("那个号再发我一下。", sku=BRUSH, prior="这把梳子是走哪家物流来的？", present=(tracking,), sources=(DELIVERY,))
    ask("那是哪家送的？", sku=BOX, prior="这件的快递单号是多少？", present=(carrier,), sources=(DELIVERY,))
    ask("那个号再发我一下。", prior="这件实际花了多少钱？", present=("哪个号码",), absent=(tracking,), methods=["missing"])
    ask("我光买产品花了多少，品牌标的传输速度最高多少？", present=(line_sum, "10 Gbps"), absent=(total,),
        sources=(ORDER, "UGREEN 商品页"), parts=2)
    ask("这单分成几箱发的，各箱装了多少？", prior=first["context_question"], present=("未列", "逐包装箱明细"),
        absent=("列入 1 个", line_sum), sources=(PACKING,))
    record = store.call(origin, store.ORDERS + "/return", dict(order_id=order["id"], sku=DRIVE, quantity=1,
                        reason="一件待退，另一件自用", request=str(uuid4())), buyer)["order"]["returns"][0]
    ask(f"{record['id']} 我寄回这一件的快递费由谁付？", present=("退换记录", "未单列运费"),
        absent=(line_sum, total), methods=["missing"], sources=("本商品行退件交接记录",))
    operator = {"X-ShopFAQ-Operator": Path(environ["SHOPFAQ_TEST_OPERATOR_KEY_FILE"]).read_text().strip()}
    path = "/api/operator/store-returns/" + record["id"] + "/transition"
    approved = store.call(origin, path, dict(action="approve", expected_revision=record["revision"], note="批准寄回",
                          request_id=str(uuid4())), operator)["claim"]
    updated = store.call(origin, store.ORDERS + "/return-handoff", dict(order_id=order["id"], claim_id=record["id"],
                         expected_revision=approved["revision"], mode="counter", request=str(uuid4())), buyer)["order"]
    registered = next(row for row in updated["returns"] if row["id"] == record["id"])
    closure = "顾客确认尚未交回，仓库未实收。"
    closed = store.call(origin, path, dict(action="close_unshipped", expected_revision=registered["revision"],
                        note=closure, request_id=str(uuid4()), return_not_handed_off=True), operator)["claim"]
    assert closed["status"] == "cancelled"
    ask(f"{record['id']} 这笔退货申请现在是什么状态？", present=("商家已核实商品未退回并关闭",),
        absent=("状态未列明", "已撤回"), sources=("本商品行退换记录",))
    ask(f"{record['id']} 商家为什么关闭这笔退货？", present=(closure,), absent=("批准寄回",), sources=("商家审核记录",))

    a, b, r, x = (next(row for row in split["parcels"] if row["tracking"] == t)
                   for t in ("DEMO-O1010A", "DEMO-O1010B", "DEMO-R1010A", "DEMO-X1010A"))
    ta, tb, tr, tx = (row["tracking"] for row in (a, b, r, x))
    first_date, second_date = (row["events"][-1]["date"] for row in (a, b))
    allocation = boxed("这个商品分成几箱发的，各箱装了多少？", present=("2 个原发包裹", ta+" 对应本商品 1 件", tb+" 对应本商品 1 件"),
                       absent=(tr, tx), sources=(PACKING,), parts=1)
    boxed("这件配送到家那票快递的号码方便抄一下吗？", sku="L2", present=(ta,), absent=(tb, tr, tx), sources=(DELIVERY,))
    boxed("每个包裹装了多少件？", sku="L2", present=("1 个原发包裹", ta+" 对应本商品 1 件"), absent=(tb, tr, tx))
    boxed(f"快递单号 {tb} 对应我买的几件？", present=(tb+" 对应本商品 1 件",), absent=(ta, tr, tx), sources=(PACKING,))
    boxed(f"运单 {tb} 对应我买的几件？", sku="L2", present=("不符",), absent=(ta, tb), methods=["missing"])
    boxed("快递单号 NO-SUCH-9910123 对应我买的几件？", present=("未对应",), absent=(ta, tb), methods=["missing"])
    boxed("那第二箱是哪天签的？", prior=allocation["context_question"], present=(second_date,), absent=(first_date, tr, tx))
    for question in ("第一箱和第二箱分别哪天签收？", "我想对一下，两票各是哪天送到的？"):
        boxed(question, present=(ta+" 的签收日期为 "+first_date, tb+" 的签收日期为 "+second_date),
              absent=("收货点", tr, tx), sources=(DELIVERY,), parts=1)
    mixed = store.call(origin, store.ORDERS + "/detail?id=CO-1103", headers=buyer)["order"]
    delivered, in_transit = [row for row in mixed["parcels"] if row["direction"] == "outbound"]
    date = next(event["date"] for event in delivered["events"] if event["status"] == "承运商记录妥投")
    assert not any(event["status"] == "承运商记录妥投" for event in in_transit["events"])
    ask("第一箱和第二箱分别哪天签收？", purchase=mixed, sku="L1",
        present=(delivered["tracking"]+" 的签收日期为 "+date, in_transit["tracking"]+" 尚无签收记录"),
        absent=("收货点",), sources=(DELIVERY,), parts=1)
    boxed("第三个包裹哪天签的？", present=("没有足够",), absent=(first_date, second_date), methods=["missing"])
    boxed(f"原发的运单 {tb} 是哪天签收的？", present=(second_date,), absent=(first_date, tr, tx))
    returned = boxed("退回的那箱货是什么运单号？", present=(tr,), absent=(ta, tb, tx), sources=(REVERSE,))
    boxed("那原来寄给我的呢？", prior=returned["context_question"], present=(ta, tb), absent=(tr, tx), sources=(DELIVERY,))
    boxed("这件属于哪票快递？", prior=returned["context_question"], present=(ta, tb), absent=(tr, tx))
    change = boxed("换发的包裹单号是什么？", present=(tx,), absent=(ta, tb, tr))
    boxed("退回那件是走哪家快递？", present=(tr, "退件物流记录未列承运商"), absent=(ta, tb, tx), sources=(REVERSE,))
    boxed("那是哪家送的？", prior=change["context_question"], present=(tx, "换发物流记录未列承运商"),
          absent=(ta, tb, tr), sources=(REVERSE,))
    signed = boxed("那是哪天签的？", prior=change["context_question"], present=(tx, "尚未查到换发签收记录"),
                   absent=(first_date, second_date, tr), sources=(REVERSE,))
    assert boxed("哪里写的？", prior=signed["context_question"])["parts"] == signed["parts"]
    boxed("这个单号对应我买的几件？", prior=change["context_question"], present=("1 个换发包裹", tx), absent=(ta, tb, tr))
    boxed("这个单号对应我买的几件？", prior=returned["context_question"], present=("1 个退件包裹", tr), absent=(ta, tb, tx))
    boxed("那个号再说一下。", prior="退件的运单号呢？还有换发包裹的运单号呢？", present=("不止一项","退件","换发"),
          absent=(ta, tb, tr, tx), methods=["missing"])
    denied = suite.ask(origin, buyer, split, "L1", "原件的运单号是多少？", status=404)
    assert ta not in str(denied) and tb not in str(denied)
    print(f"Passed {count + 1} purchase, freight, parcel allocation and shipment follow-up HTTP checks.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    verify(parser.parse_args().origin.rstrip("/"))
