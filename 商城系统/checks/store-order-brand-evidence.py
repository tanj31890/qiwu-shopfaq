"""Join exact order lines to independent brand passages, manuals and purchase snapshots."""
import argparse
from importlib import import_module
import json
from pathlib import Path
from urllib.parse import urlsplit


suite = import_module("store-order-consultation")
store = suite.store
BAG = "RETAIL-barebones-39246743765082"
PAD = "RETAIL-threebythree-45512282636588"
HOLDER = "RETAIL-simplehuman-43259374370947"
DRIVER = "RETAIL-wiha-42483200753920"
RING = "RETAIL-gorjana-67988771045507"
BOOK = "RETAIL-eeboo-45853849518278"
BOWL = "RETAIL-wilderdog-43910220546221"
TEA = "RETAIL-fellow-67763702169700"
LAMP = "RETAIL-pablo-52169678618904"
BINS = "RETAIL-threebythree-45515314528556"
SIBLING = "RETAIL-pablo-52169678651672"
ORDER = "商城订单成交记录"
RECEIPT = "订单物流与时间记录"
BRAND = "品牌商品介绍"

# sku, purchase question, grounded order field, product source, expected product evidence
CASES = [
    (BAG, "这件实际花了多少钱？另外摘满果子要从什么位置倒出来？", "subtotal", BRAND, "开口底部倒出"),
    (PAD, "几号签收的？我自己单独用这叠纸行不行？", "received", BRAND, "可独立使用"),
    (HOLDER, "当时这件付了多少？另一只手腾不出来的时候为什么还能扯下纸？", "unit", BRAND, "加重底座"),
    (DRIVER, "买了几件？上手的时候尾帽那块怎么用？", "count", BRAND, "尾帽可旋转"),
    (RING, "当时买的是什么规格？这只戒指的清洗水温最多多少度？", "variant", None, "未查到清洗或洗护要求"),
    (BOOK, "这单几号签收？帮我看看里面一共有几幅图可以涂？", "received", "eeBoo 商品页", "16 幅"),
    (BOWL, "这件成交单价多少？另外给狗吃完要怎么收纳这个碗？", "unit", BRAND, "卷起收纳"),
    (TEA, "这件买了多少份？包装里是几种不同口味？", "count", BRAND, "三种不同风味"),
    (LAMP, "这盏成交单价是多少？如果我想让灯头比现在矮一点具体动哪里？", "unit", "品牌使用说明书", "固定环"),
    (BINS, "按收货记录我几号收到的？要把它固定到抽屉板上，组装用的螺丝需要多粗？",
     "received", None, "未查到安装方法"),
]
UNSUPPORTED = [
    (PAD, "这叠纸摊开的时候适合拿来垫热锅吗？"),
    (BOWL, "碗收起来要放进专门的收纳袋吗？"),
    (BAG, "底部开口的拉链坏了可以自己换吗？"),
    (BAG, "采摘时它能把果子自动分级吗？"),
    (HOLDER, "纸架能用吸盘固定到墙上吗？"),
    (TEA, "这三种口味都不含咖啡因吗？"),
]


def money(cents):
    return f"¥{cents / 100:.2f}"


def dialogue_checks(origin, buyer, other, fresh, lines):
    count = 0

    def ask(auth, order, sku, question, prior=None):
        nonlocal count
        count += 1
        return suite.ask(origin, auth, order, sku, question, previous=prior)

    # A line price and whole-order total differ, as do the manufacturer's facts.
    for auth, order, sku, question, line_price, total_price, product_fact, label in (
        (buyer, {"id": "CO-1103"}, "L2", "这单里这件的成交单价是多少？另外要装什么电池？",
         "¥84.90", "¥168.70", "两节七号电池", "成交商品资料"),
        (buyer, {"id": "CO-1103"}, "L1", "这单里它单独算是多少钱？这套盒里有几件筛具？",
         "¥83.80", "¥168.70", "5件", "成交商品资料"),
        (buyer, fresh, BOWL, "这笔订单里这款的单价呢？给狗吃完要怎么收纳这个碗？",
         money(lines[BOWL]["unit_price_cents"]), money(fresh["total_cents"]), "卷起收纳", BRAND),
    ):
        joined = ask(auth, order, sku, question)
        price, doc = joined["parts"]
        assert price["source"] == ORDER and line_price in price["text"] and total_price not in price["text"], joined
        assert doc["source"] == label and product_fact in doc["text"], joined
        prior = joined["context_question"]
        for follow, evidence in (
            ("能把后者再说一遍吗？", doc), ("哪里写的？", doc),
            ("那刚才第一项呢？", price), ("依据是什么？", price),
            ("我只想核对刚才第二项的依据。", doc),
        ):
            selected = ask(auth, order, sku, follow, prior)
            assert selected["parts"] == [evidence], (follow, selected)
            assert len(selected["context_question"]) <= 140
            prior = selected["context_question"]

    selected = {"id": "CO-1104"}
    joined = ask(other, selected, "L1", "这件商品是哪天签收的？把链子调到最长有多长？")
    received, chain = joined["parts"]
    assert "2026-11-16" in received["text"] and "43厘米" in chain["text"]
    invalid = ask(other, selected, "L1", "那第３项的出处呢？", joined["context_question"])
    assert invalid["method"] == "missing" and "2 个问题" in invalid["text"] and "厘米" not in invalid["text"]
    recovered = ask(other, selected, "L1", "最后一项呢？", invalid["context_question"])
    assert recovered["parts"] == [chain], recovered

    selected = {"id": "CO-1103"}
    invoice = ask(buyer, selected, "L1", "电子发票开了吗？")
    assert invoice["parts"][0]["method"] == "missing" and "未列明电子发票" in invoice["text"]
    source = ask(buyer, selected, "L1", "依据是什么？", invoice["context_question"])
    assert source["parts"] == invoice["parts"]
    joined = ask(buyer, selected, "L1", "发票开好了吗？这套盒里有几件筛具？")
    first = ask(buyer, selected, "L1", "前者呢？", joined["context_question"])
    assert first["parts"] == joined["parts"][:1] and first["parts"][0]["method"] == "missing", first
    again = ask(buyer, selected, "L1", "再确认一下", first["context_question"])
    assert again["parts"] == first["parts"]
    last = ask(buyer, selected, "L1", "后者呢？", again["context_question"])
    assert last["parts"] == joined["parts"][1:] and "5件" in last["text"]
    whole = ask(buyer, selected, "L1", "这笔订单的总价多少？")
    assert "¥168.70" in whole["text"] and "¥83.80" not in whole["text"], whole
    pair = ask(buyer, selected, "L1", "这单里这件实付多少？这张订单一共付多少钱？")
    assert len(pair["parts"]) == 2 and "¥83.80" in pair["parts"][0]["text"] and "¥168.70" in pair["parts"][1]["text"], pair
    three = ask(buyer, selected, "L1", "电子发票开了吗？这张订单一共付多少钱？这套盒里有几件筛具？")
    ambiguous = ask(buyer, selected, "L1", "前者呢？", three["context_question"])
    assert ambiguous["method"] == "missing" and "3 个问题" in ambiguous["text"] and "¥" not in ambiguous["text"], ambiguous
    third = ask(buyer, selected, "L1", "那第三项呢？", ambiguous["context_question"])
    assert third["parts"] == three["parts"][2:] and "5件" in third["text"], third
    no_context = ask(buyer, selected, "L1", "第一项的出处呢？")
    assert no_context["method"] == "missing" and "¥" not in no_context["text"]
    foreign = ask(buyer, selected, "L1", "刚才第二个问题呢？", "查 CO-1104 的账单？里面是怎么用的？")
    assert foreign["method"] == "missing" and "¥" not in foreign["text"]
    # A product component/step is an independent question, even after a compound turn.
    separate = ask(buyer, fresh, BINS, "组装时第二个螺丝需要多粗？", joined["context_question"])
    assert separate["parts"][0]["method"] == "missing" and "筛具" not in separate["text"], separate
    print(f"Passed {count} line-price, missing-document, positional follow-up and scope checks.", flush=True)


def main(origin):
    address = urlsplit(origin)
    assert address.hostname in {"127.0.0.1", "localhost"} and address.port not in {None, 8761, 8768}
    suite.wait_for_model(origin)
    buyer, other = (store.customer(origin, i) for i in (1, 2))
    picks = [(sku, 2 if sku == BAG else 1) for sku, *_ in CASES] + [(SIBLING, 1)]
    purchased = store.order(origin, buyer, picks, received=True)
    order = store.call(origin, "/api/store/orders/detail?id=" + purchased["id"], headers=buyer)["order"]
    assert order["stage"] == "received"
    lines = {line["sku"]: line for line in order["lines"]}
    assert set(lines) == dict(picks).keys()
    receipt = next(event["at"] for event in order["timeline"] if event["label"] == "确认收货")[:16].replace("T", " ")
    runtime = Path(__file__).resolve().parents[1] / "work/v169-runtime"
    products = json.loads((runtime / "retail-products.json").read_bytes())
    groups = {v["id"]: product for product in products for v in product["variants"] if v["id"] in lines}
    manual = json.loads((runtime / "store-product-guides.json").read_bytes())[groups[LAMP]["id"]]["manual"]
    replies = {}
    for sku, question, basis, source, fact in CASES:
        line = lines[sku]
        reference = {
            "subtotal": money(line["subtotal_cents"]), "unit": money(line["unit_price_cents"]),
            "count": f"{line['quantity']} 件", "variant": f"尺寸 {line['attributes'].get('尺寸')}", "received": receipt,
        }[basis]
        response = suite.ask(origin, buyer, order, sku, question)
        assert len(response["parts"]) == 2, (question, response)
        transaction, document = response["parts"]
        assert reference in transaction["text"] and transaction["source"] == (RECEIPT if basis == "received" else ORDER), response
        assert fact in document["text"] and document.get("source") == source, response
        if source:
            assert document["url"] == (manual if sku == LAMP else groups[sku]["url"]), response
        else:
            assert document["method"] == "missing" and not document.get("url"), response
        replies[sku] = response
    assert lines[LAMP]["attributes"] != lines[SIBLING]["attributes"]
    for sku, question in UNSUPPORTED:
        reply = suite.ask(origin, buyer, order, sku, question)
        assert len(reply["parts"]) == 1 and reply["parts"][0]["method"] == "missing", (question, reply)
    combined_missing = suite.ask(origin, buyer, order, BINS, "这件的成交单价多少？是什么时候确认收货的？怎样组装固定，螺丝需要多粗？")
    assert [p.get("source") for p in combined_missing["parts"][:2]] == [ORDER, RECEIPT], combined_missing
    assert money(lines[BINS]["unit_price_cents"]) in combined_missing["parts"][0]["text"]
    assert receipt in combined_missing["parts"][1]["text"] and combined_missing["parts"][-1]["method"] == "missing"

    # Repeated requests for sources must retain the selected line and the original monetary basis.
    original = replies[LAMP]
    prior = original["context_question"]
    for question in ("我得把刚才的答复转给家人，刚说的成交金额和操作步骤分别是从哪里查到的？", "哪里写的？", "再核对一下", "依据是什么？"):
        reply = suite.ask(origin, buyer, order, LAMP, question, previous=prior)
        assert reply["parts"] == original["parts"] and money(order["total_cents"]) not in reply["text"], reply
        prior = reply["context_question"]
    focused = suite.ask(origin, buyer, order, LAMP, "刚才说的价格从哪里查到的？", previous=prior)
    assert focused["parts"] == original["parts"][:1], focused
    same = suite.ask(origin, buyer, order, LAMP, "依据是什么？", previous=focused["context_question"])
    assert same["parts"] == focused["parts"], same
    unrelated = suite.ask(origin, buyer, order, LAMP, "刚才说的签收时间从哪里查到的？", previous=prior)
    assert unrelated["method"] == "missing" and "¥" not in unrelated["text"], unrelated
    cross = suite.ask(origin, buyer, order, LAMP, f"请查 {SIBLING} 这件的价格和说明")
    assert cross["method"] == "scope" and "¥" not in cross["text"]
    suite.ask(origin, other, order, LAMP, "这件买了多少钱？", status=404)
    suite.ask(origin, buyer, order, "RETAIL-pablo-52169678684440", "成交规格是什么？", status=404)

    for account, order_id, sku, question, amount, fact in (
        (buyer, "CO-1103", "L1", "这盒的成交单价多少？开盒后应该能点出几件筛具？", 4190, "5件"),
        (other, "CO-1104", "L1", "这件当初付了多少钱？如果把细链调到最长能有多长？", 8990, "43厘米"),
    ):
        reply = suite.ask(origin, account, {"id": order_id}, sku, question)
        transaction, doc = reply["parts"]
        assert transaction["source"] == ORDER and money(amount) in transaction["text"], reply
        assert fact in doc["text"] and doc["source"] == "成交商品资料", reply
    print("Passed 12 cross-product questions, 6 unsupported details, 1 three-part missing manual question, "
          "7 follow-ups and 3 SKU/owner scope checks.", flush=True)
    dialogue_checks(origin, buyer, other, order, lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    main(parser.parse_args().origin.rstrip("/"))
