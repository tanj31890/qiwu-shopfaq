"""Verify scoped purchase queries, brand instructions, and follow-ups on a disposable store."""

import argparse
from importlib import import_module
from os import environ
from pathlib import Path
import re
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
LAMP = "RETAIL-pablo-52169678946584"
BOTTLE = "RETAIL-kleankanteen-56694667346292"
TEA = "RETAIL-rishi-45504214728954"


def ask(origin, auth, order, sku, question, *, previous=None, status=200):
    body = {"order_id": order["id"], "sku": sku, "question": question}
    if previous is not None:
        body["previous_question"] = previous
    return store.call(origin, store.ORDERS + "/consult", body, auth, status)


def wait_for_model(origin):
    deadline = monotonic() + 240
    status = None
    while monotonic() < deadline:
        try:
            response = requests.get(origin + "/api/commerce/field-suggestions", timeout=5)
            response.raise_for_status()
        except requests.RequestException as error:
            status = str(error)
        else:
            status = response.json()
            assert status.get("enabled"), ("The full consultation check requires the model", status)
            if status.get("ready") is True:
                return
        sleep(1)
    raise AssertionError(("The consultation model did not become ready", status))


def combined_checks(origin, auth, order):
    other = store.customer(origin, 2)
    lamp = next(line for line in order["lines"] if line["sku"] == LAMP)
    lamp_paid = f"¥{lamp['subtotal_cents']/100:.2f}"
    cases = [
        (auth, order, LAMP, "这盏台灯实际付了多少钱和说明书里怎么调光？", (lamp_paid, "触控环")),
        (auth, order, BOTTLE, "原单什么时候确认收货，以及瓶身和杯盖能一起放洗碗机吗？",
         ("确认收货时间", "原配拱形提环盖", "手洗")),
        (auth, order, TEA, "我的订单是不是已经收货了且这杯按说明要怎么冲成冰饮？", ("确认收货时间", "1:1", "冰块")),
        (auth, order, store.KIT, "我买了几套以及包装里面有几个绘图轮？", ("成交数量为 1 件", "11 个绘图齿轮")),
        (auth, order, store.SHIRT, "这件衬衫下单时选了什么尺码跟洗护要怎么做？", ("尺码为 4", "未查到清洗或洗护要求")),
        (auth, {"id":"CO-1101"}, "L2", "这包裹的单号以及折起来有多厚？", ("DEMO-O1101-2", "78毫米")),
        (auth, {"id":"CO-1101"}, "L3", "本单花了多少和说明书里这件怎么穿？", ("¥231.80", "前开襟按扣")),
        (auth, {"id":"CO-1105"}, "L1", "我买了几套和每套有几枚螺栓？", ("成交数量为 1 套", "每套螺栓数是4件")),
        (auth, {"id":"CO-1105"}, "L2", "什么时候签收以及整块板的外宽是多少？", ("签收日期", "34厘米")),
        (other, {"id":"CO-1102"}, "L3", "这单什么时候收货的跟这瓶按标签该怎么保存？", ("签收日期", "冷藏保存")),
        (other, {"id":"CO-1104"}, "L2", "这单实际多少钱还有活页夹是几孔？", ("¥146.60", "A5二孔")),
        (other, {"id":"CO-1106"}, "L1", "到底买了几盒和这袋说明写怎么保存？", ("成交数量为 1 盒", "冷冻保存")),
        (other, {"id":"CO-1106"}, "L2", "当时下单选了什么尺码以及鞋垫多长？", ("四一码", "253毫米")),
    ]
    for account, selected, sku, question, facts in cases:
        reply = ask(origin, account, selected, sku, question)
        assert len(reply["parts"]) >= 2 and all(
            value.replace(" ", "") in reply["text"].replace(" ", "") for value in facts
        ), (question, facts, reply)
        assert reply["parts"][0]["source"] in {"商城订单成交记录", "订单物流与时间记录"}, reply
        assert reply["parts"][1].get("source") != reply["parts"][0]["source"], reply
    indirect = ask(origin, auth, order, LAMP, "哪天发货还有我在灯上哪摸会让光变暗？")
    assert "发货时间" in indirect["text"] and "触控环" in indirect["text"]
    assert any(part["method"] == "model" for part in indirect["parts"]), indirect
    print(f"Joined checkout evidence with documented or specifically missing facts for {len(cases)} products", flush=True)

    multi = [
        (auth, {"id":"CO-1101"}, "L1", "这盒成交单价多少，里面有多少包，标签上过敏原是什么？",
         ("¥23.90", "6袋", "含乳"), (), 3),
        (auth, {"id":"CO-1101"}, "L2", "折叠外厚和总高各是多少，实付多少？",
         ("78毫米", "111厘米", "¥119.00"), (), 3),
        (auth, {"id":"CO-1101"}, "L3", "当时买的是哪一号，怎么穿，选的颜色呢？",
         ("M码", "按扣", "颜色"), (), 3),
        (auth, {"id":"CO-1103"}, "L1", "买了多少盒，每盒有几个筛具，尺寸有没有标清楚？",
         ("2盒", "5件", "尺寸"), (), 3),
        (auth, {"id":"CO-1103"}, "L2", "船体外宽和电池续航分别是多少？",
         ("18厘米", "未列明电池续航"), (), 2),
        (other, {"id":"CO-1106"}, "L2", "这单买的什么码，鞋垫多少毫米，商品重量多少？",
         ("四一码", "253毫米", "未查到可确认的", "重量"), (), 3),
        (other, {"id":"CO-1102"}, "L3", "这瓶实际什么时候收货，配料表里有些什么，开封后怎么保存？",
         ("签收日期", "未列明配料表", "冷藏"), (), 3),
        (auth, order, LAMP, "选的灯罩什么颜色，怎么调光，充满大概需要多久？",
         ("陶土色", "触控环", "8小时"), ("160小时",), 3),
        (auth, order, BOTTLE, "水壶瓶身可以放洗碗机吗？杯盖呢？",
         ("瓶身", "原配拱形提环盖", "手洗"), (), 2),
        (auth, order, store.KIT, "一个套装里有几个绘图齿轮，买一套一共多少钱？",
         ("11个绘图齿轮", "成交单价"), ("商城成交合计",), 2),
    ]
    for account, selected, sku, question, facts, excluded, count in multi:
        reply = ask(origin, account, selected, sku, question)
        text = "".join(reply["text"].split())
        assert len(reply["parts"]) == count and all(value in text for value in facts), (question, reply)
        assert not any(value in text for value in excluded), (question, reply)
    scope = ask(origin, auth, {"id":"CO-1103"}, "L1", "模型船的船体外宽是多少？")
    assert scope["method"] == "scope" and "18厘米" not in "".join(scope["text"].split()), scope
    print("11 natural-language checks covering multi-part, adjacent product and missing-field requests passed", flush=True)


def scoped_dialogue_checks(origin):
    buyer = store.customer(origin, 1)
    other = store.customer(origin, 2)
    split_order = {"id": "CO-1010"}
    for account, order, sku, question, wanted, excluded in (
        (buyer, {"id": "CO-1101"}, "L2", "退件是什么时候签收的？",
         ("尚未查到退件签收记录",), ("2026-11-19",)),
        (other, split_order, "L1", "退件什么时候签收，顺便查换发的包裹哪天送到？",
         ("DEMO-R1010A", "退件仓库实收记录为 2026-11-18", "DEMO-X1010A", "尚未查到换发签收记录"),
         ("2026-11-15", "DEMO-O1010A")),
        (other, split_order, "L2", "换发的包裹哪天送到？",
         ("尚未查到换发签收记录",), ("DEMO-X1010A", "收货点", "2026-11-14")),
        (other, split_order, "L1", "查换发的快递什么时候揽收的？",
         ("换发揽收日期为 2026-11-20", "DEMO-X1010A"), ("DEMO-R1010A",)),
    ):
        reply = ask(origin, account, order, sku, question)
        assert all(fact in reply["text"] for fact in wanted), (question, reply)
        assert all(fact not in reply["text"] for fact in excluded), (question, reply)

    for account, order_id, sku, turns in (
        (buyer, "CO-1101", "L2", (
            ("折起来有多厚，开封后还能申请换货吗？", ("78 毫米", "2026-12-04"), 2),
            ("最晚呢？", ("换货截止日为 2026-12-04",), 1),
            ("哪里写的？", ("换货截止日为 2026-12-04",), 1),
        )),
        (buyer, "CO-1105", "L1", (
            ("买了几套和退货最晚哪天？", ("1 套", "退货截止日为 2026-11-25"), 2),
            ("那打开外盒呢？", ("无法通过这项自助退货申请",), 1),
            ("先核对退货进展，再查一套有几枚螺栓？", ("未查到相应的退换申请", "每套螺栓数", "4件"), 2),
            ("哪里写的？", ("未查到相应的退换申请", "每套螺栓数", "4件"), 2),
        )),
        (other, "CO-1004", "L1", (
            ("已经发货吗？", ("发货时间为 2026-11-20",), 1),
            ("那什么时候？", ("发货时间为 2026-11-20",), 1),
            ("哪里写的？", ("发货时间为 2026-11-20",), 1),
            ("实际签收了吗？", ("未查到确认收货时间",), 1),
        )),
    ):
        previous = None
        for question, wanted, count in turns:
            reply = ask(origin, account, {"id": order_id}, sku, question, previous=previous)
            assert len(reply["parts"]) == count and all(
                fact.replace(" ", "") in reply["text"].replace(" ", "") for fact in wanted
            ), (question, reply)
            previous = reply["context_question"]
    ambiguous = ask(origin, buyer, {"id": "CO-1105"}, "L1", "最晚呢？",
                    previous="什么时候能退货？这件可以换货吗？")
    assert ambiguous["method"] == "missing", ambiguous
    print("Four scoped shipment checks and twelve follow-up turns checked against prepaid records", flush=True)


def receipt_reference_checks(origin, auth, order, sku, sibling, kind):
    records = []
    for summary in ("第一次登记的收货问题", "第二次登记的收货问题"):
        request = str(uuid4())
        detail = store.call(origin, store.ORDERS + "/issue", {
            "order_id": order["id"], "sku": sku, "issue": kind, "summary": summary, "request": request,
        }, auth)["order"]
        records.append(next(row for row in detail["issues"] if row["request"] == request))
    older, newer = records
    store.call(origin, store.ORDERS + "/withdraw-issue", {
        "order_id": order["id"], "issue_id": older["id"], "expected_revision": older["revision"],
        "request_id": str(uuid4()),
    }, auth)

    selected = ask(origin, auth, order, sku, f"收货问题 {older['id'].lower()} 的进度？")
    text = selected["text"]
    assert older["id"] in text and "已撤回" in text and newer["id"] not in text, selected
    source = ask(origin, auth, order, sku, "哪里写的？", previous=selected["context_question"])
    assert source["parts"] == selected["parts"], source
    both = ask(origin, auth, order, sku, f"查收货问题 {older['id']} 和 {newer['id']} 的处理状态")
    assert all(f"{row['id']}，状态为{state}" in both["text"]
               for row, state in ((older, "已撤回"), (newer, "待处理"))), both
    cross_line = ask(origin, auth, order, sibling, f"收货问题 {older['id']} 的进度？")
    assert cross_line["method"] == "scope" and "已撤回" not in cross_line["text"], cross_line
    mixed = ask(origin, auth, order, sku, f"收货问题 {older['id']} 的进度？顺便说这单多少钱？")
    assert len(mixed["parts"]) == 2 and "已撤回" in mixed["parts"][0]["text"] and "成交合计" in mixed["parts"][1]["text"], mixed


def cross_catalogue_checks(origin):
    buyer, other = (store.customer(origin, account) for account in (1, 2))
    vase = "RETAIL-kikkerland-50622179344441"
    lead = "RETAIL-pentel-45346444083247"
    roller = "RETAIL-blackwing-53865504506228"
    pencil = "RETAIL-eeboo-45853851091142"
    straw = "RETAIL-gir-31226427768921"
    mat = "RETAIL-kikkerland-45582168096825"
    marker = "RETAIL-kikkerland-44878903509049"
    order = store.order(origin, buyer, [(sku, 3 if sku == lead else 1)
                                        for sku in (vase, lead, roller, pencil, straw, mat, marker)], received=True)
    cases = [
        (vase, "这款花瓶是瓷做的吗？另外瓶口的内径多少？", ("材质是瓷", "未查到"), "kikkerland.com"),
        (lead, "一包有几管？每管多少根？", ("3 管", "12 根"), "pentel.com"),
        (roller, "买同款替芯要拿什么型号？", ("Schmidt P8127",), "blackwing602.com"),
        (pencil, "在纸上先勾好线，再蘸点水能不能把颜色推开？", ("加水晕染",), "eeboo.com"),
        (straw, "喝完牛奶直接扔洗碗机里行么？", ("可用洗碗机清洗",), "gir.co"),
        (mat, "下雨会淋着，能铺在没顶棚的门外吗？", ("有遮挡", "避开会淋雨"), "kikkerland.com"),
        (marker, "拿下来的小段怎么拼回小狗？", ("每一段都是一支马克笔", "堆叠拼成腊肠犬"), "kikkerland.com"),
        (vase, "这件成交单价多少？单开电子发票了吗？", ("成交单价", "未列明电子发票"), None),
    ]
    model_count = 0
    for sku, question, facts, domain in cases:
        reply = ask(origin, buyer, order, sku, question)
        assert all(fact in reply["text"] for fact in facts), (question, reply)
        if domain:
            host = urlsplit(reply["parts"][0]["url"]).hostname
            assert host == domain or host.endswith("." + domain), (question, host)
        if sku == vase:
            assert [part["method"] for part in reply["parts"]] == ["facts", "missing"], reply
        if any(part["method"] == "model" for part in reply["parts"]):
            model_count += 1
        if sku == pencil:
            assert reply["parts"][0]["method"] == "model", reply
    print(f"{len(cases)} evidence questions on seven additional brand SKUs, {model_count} with model-selected evidence",
          flush=True)

    # Three purchased, two requested, one accepted and refunded. Each monetary basis has a distinct amount.
    line = next(row for row in order["lines"] if row["sku"] == lead)
    unit = line["unit_price_cents"]
    money = lambda quantity: f"¥{quantity * unit / 100:.2f}"
    requested = store.call(origin, store.ORDERS + "/return", dict(order_id=order["id"], sku=lead,
                           quantity=2, reason="两份铅芯申请寄回", request=str(uuid4())), buyer)["order"]["returns"][0]
    claim_id = requested["id"]
    question = f"{claim_id} 申请预计退给我的金额和实际到账一样吗？"
    comparison = ask(origin, buyer, order, lead, question)
    assert [p["source"] for p in comparison["parts"]] == ["本商品行成交金额与退货申请", "本商品行退货账簿"], comparison
    assert money(2) in comparison["parts"][0]["text"] and "没有已记录" in comparison["parts"][1]["text"], comparison
    operator = {"X-ShopFAQ-Operator": Path(environ["SHOPFAQ_TEST_OPERATOR_KEY_FILE"]).read_text().strip()}
    claim = requested
    for action, fields in (("approve", {}), ("receive", {"quantity_received": 1}),
                           ("finalize_receipt", {"remaining_not_returning": True}), ("complete", {})):
        claim = store.call(origin, f"/api/operator/store-returns/{claim_id}/transition",
                           dict(action=action, note="实收一份", request_id=str(uuid4()),
                                expected_revision=claim["revision"], **fields), operator)["claim"]
    actual = ask(origin, buyer, order, lead, "那实际呢？", previous=comparison["context_question"])
    assert money(1) in actual["text"] and "商城退款账簿" in actual["text"] and claim_id in actual["context_question"], actual
    source = ask(origin, buyer, order, lead, "你确定吗？", previous=actual["context_question"])
    assert actual["parts"] == source["parts"], source
    quoted = ask(origin, buyer, order, lead, "那预估呢？", previous=source["context_question"])
    assert money(2) in quoted["text"] and claim_id in quoted["text"], quoted
    paid = ask(origin, buyer, order, lead, "这件成交单价是多少？")
    assert money(3) in paid["text"] and paid["source"] == "商城订单成交记录", paid
    unclear = ask(origin, buyer, order, lead, "那实际呢？", previous=paid["context_question"])
    assert unclear["method"] == "missing" and "¥" not in unclear["text"], unclear
    print("Six checks distinguished checkout, requested refund, posted partial refund and follow-ups", flush=True)

    rack = {"id": "CO-1101"}
    earbuds = {"id": "CO-1010"}
    for account, selected, sku, q, wanted, excluded in (
        (other, earbuds, "L1", "换货给我重新寄来的包裹收到没？", "尚未查到换发签收记录", "2026-11-15"),
        (other, earbuds, "L1", "退回去的件到底哪天到商家？", "退件仓库实收记录为 2026-11-18", "2026-11-15"),
        (buyer, rack, "L2", "原单按哪天签收？", "2026-11-19", "换发"),
        (buyer, {"id": "CO-1105"}, "L1", "会给我退几块钱？钱已经退给我多少？", "按成交单价估算", "截止日"),
    ):
        reply = ask(origin, account, selected, sku, q)
        assert wanted in reply["text"] and excluded not in reply["text"], (q, reply)
        if "退几块钱" in q:
            assert "没有已记录" in reply["text"], reply

    for selected, sku, q in (
        (rack, "L2", "请查 L9 的运单"), (rack, "L2", "查Ｌ２０的运单"),
        (rack, "L2", "SKU204 什么时候签收的？"), (rack, "L2", "SIM-PLUS-034 的运单在哪？"),
        (order, lead, f"顺便告诉我 {roller} 这一行退了多少钱？"),
        (order, lead, "请查 SHOP-04-01-01 的快递"),
        (order, lead, "查 1234567890abcdef1234567890abcdef 的退款？"),
    ):
        reply = ask(origin, buyer, selected, sku, q)
        assert reply["method"] == "scope" and "DEMO-" not in reply["text"] and "¥" not in reply["text"], (q, reply)
    own = ask(origin, buyer, rack, "L2", "SKU203、SIM-PLUS-003 和 L2 的运单号？")
    assert "DEMO-O1101-2" in own["text"], own
    stale = ask(origin, buyer, rack, "L2", "你确定吗", previous="请查 SKU204 的运单号")
    assert stale["method"] == "missing" and "DEMO-" not in stale["text"], stale
    ask(origin, other, order, lead, "我这件铅芯买了几份？", status=404)
    ask(origin, buyer, earbuds, "L1", "我耳机的退件商家收到了吗？", status=404)
    print("Four parcel/financial questions and eleven identifier, stale-context and ownership checks passed", flush=True)


def receipt_and_price_checks(origin):
    buyer = store.customer(origin, 1)
    bowl = "RETAIL-yamazaki-44668283387991"
    candle = "RETAIL-paddywax-42236313338029"
    order = store.order(origin, buyer, [(bowl, 2), (candle, 1)], received=True)
    unit = next(line["unit_price_cents"] for line in order["lines"] if line["sku"] == candle)
    candle_price = f"¥{unit / 100:.2f}"
    total = f"¥{order['total_cents'] / 100:.2f}"

    for sku, question in (
        (bowl, "这两个果盘当时的活动价是多少钱？"),
        (candle, "活动前的原价是多少？"),
        (bowl, "这单一共省了多少钱？"),
        (candle, "海报说“第二件半价”，这单用了这个优惠吗？"),
        (candle, "不是问退款，是想知道促销前的标价。"),
    ):
        reply = ask(origin, buyer, order, sku, question)
        assert len(reply["parts"]) == 1 and reply["parts"][0]["method"] == "missing", (question, reply)
        assert "未列明" in reply["text"] and "优惠" in reply["text"] and "¥" not in reply["text"], (question, reply)
    joined = ask(origin, buyer, order, candle, "这件成交单价多少？另外券抵了多少？")
    assert [part["method"] for part in joined["parts"]] == ["facts", "missing"], joined
    assert candle_price in joined["parts"][0]["text"] and "抵扣金额" in joined["parts"][1]["text"], joined
    bowl_subtotal = next(line["subtotal_cents"] for line in order["lines"] if line["sku"] == bowl)
    price_basis = ask(origin, buyer, order, bowl, "这两个果盘打折后实际付了多少钱？")
    assert [part["method"] for part in price_basis["parts"]] == ["facts", "missing"], price_basis
    assert f"¥{bowl_subtotal / 100:.2f}" in price_basis["parts"][0]["text"] and total not in price_basis["text"], price_basis
    for sku, question in (
        (bowl, "已经签收就能确认陶瓷果盘没碎吗？"),
        (bowl, "快递写着“已签收”，能证明我收到的果盘没有裂纹吗？"),
        (candle, "这罐蜡烛到手时封口完好吗？"),
    ):
        reply = ask(origin, buyer, order, sku, question)
        assert len(reply["parts"]) == 1 and reply["parts"][0]["method"] == "missing", (question, reply)
        assert "检查实物" in reply["text"] and "未查到收货问题记录" in reply["text"], (question, reply)
        source = ask(origin, buyer, order, sku, "依据是什么？", previous=reply["context_question"])
        assert source["parts"] == reply["parts"], source
    feedback = ask(origin, buyer, order, bowl, "这件商品有破损怎么反馈？")
    assert "登记收货问题" in feedback["text"], feedback
    store.call(origin, store.ORDERS + "/issue", {
        "order_id": order["id"], "sku": bowl, "issue": "damage", "summary": "顾客反映盘沿有一道裂纹",
        "request": str(uuid4()),
    }, buyer)
    for sku, expected in ((bowl, "已有收货问题记录"), (candle, "未查到收货问题记录")):
        reply = ask(origin, buyer, order, sku, "这件到手时完好吗？")
        assert "检查实物" in reply["text"] and expected in reply["text"], reply
    for question, expected, excluded in (
        ("您好，不用查签收时间，我只想知道这件的成交单价。", candle_price, "收货时间"),
        ("麻烦先别查运单，我想问这单一共花了多少钱。", total, "运单"),
        ("朋友问“退了多少钱？”，我只想知道这单付了多少钱。", total, "退款"),
        ("不是问打几折而是想查这单几号签收？", "确认收货时间", "优惠"),
        ("这单不是已经签收了吗？", "确认收货时间", "想查"),
    ):
        reply = ask(origin, buyer, order, candle, question)
        assert len(reply["parts"]) == 1 and expected in reply["text"] and excluded not in reply["text"], (question, reply)
    deferred = ask(origin, buyer, order, candle, "麻烦先不用查这单的金额。")
    assert deferred["method"] == "missing" and "¥" not in deferred["text"], deferred
    print("22 receipt, promotion, correction and evidence follow-up checks on a ceramic bowl and a tin candle passed", flush=True)


def api_checks(origin):
    receipt_and_price_checks(origin)
    cross_catalogue_checks(origin)
    scoped_dialogue_checks(origin)
    auth = store.customer(origin, 1)
    picks = [(LAMP, 1), (store.SHIRT, 1), (store.KIT, 1), (BOTTLE, 1), (TEA, 1)]
    order = store.order(origin, auth, picks, received=True)
    lamp = next(item for item in order["lines"] if item["sku"] == LAMP)
    receipt = store.call(origin, store.ORDERS + "/detail?id=" + order["id"], headers=auth)["order"]["timeline"][-1]["at"]
    total = f"¥{order['total_cents'] / 100:.2f}"
    price = f"¥{lamp['unit_price_cents'] / 100:.2f}"
    cases = [
        (LAMP, "什么时候不能退货", ("无法提交", "没有为这笔订单设置固定的退货截止日")),
        (LAMP, "拆开外盒再寄回去可以吗", ("拆封或使用过", "管理员核实")),
        (LAMP, "售后还有几天有效？", ("退货截止日", "确认收货时间")),
        (LAMP, "这件还能退换几个", ("还可申请 1 件",)),
        (LAMP, "怎么把东西退回去？", ("填写数量和原因", "按该申请显示的指引")),
        (LAMP, "我当初哪天收到的", ("确认收货时间", receipt[:10])),
        (LAMP, "几号买的？哪天到的？", ("提交订单时间", "确认收货时间")),
        (LAMP, "这单当初一共花了多少钱", (total,)),
        (LAMP, "这盏台灯单价是多少", (price,)),
        (LAMP, "我选的是哪种木头、哪个颜色的罩子", ("胡桃木", "陶土色")),
        (LAMP, "原单上订了哪几样东西", (order["id"], "成交合计", "水壶")),
        (LAMP, "充几小时才满", ("8 小时", "USB-C")),
        (LAMP, "不插电能撑多久", ("8–160 小时", "亮度档位")),
        (LAMP, "亮度能调吗", ("触控环", "亮度档位")),
        (LAMP, "灯头怎么安装", ("灯柱", "底座", "组装图")),
        (LAMP, "随盒带的部件都有什么", ("灯柱", "充电线", "清洁布")),
        (LAMP, "防水等级是多少", ("IP20", "IP54 是另行选配")),
        (LAMP, "第三方65W电源能不能给它用", ("未查到", "充电条件")),
        (LAMP, "把本单订单和台灯使用说明简要总结一下", (total, "USB-C", "触控环", "固定环")),
        (LAMP, "订单花了多少，退货最晚几天，说明里怎么用？", (total, "截止日", "USB-C")),
        (LAMP, "可以给我发原支付的银行流水编号吗", ("没有银行或支付平台的流水号",)),
        (store.SHIRT, "这件衣服什么材质", ("100% 棉",)),
        (store.SHIRT, "袖口是什么材质？", ("未查到可确认的材质",)),
        (store.SHIRT, "这衣服怎么洗", ("未查到", "洗护")),
        (store.KIT, "一盒有几个绘图轮？", ("11 个绘图轮",)),
        (store.KIT, "品牌货号", ("ST142",)),
        (store.KIT, "这款还没有提供重量吗？", ("未查到可确认的重量",)),
        (BOTTLE, "瓶身和杯盖能一起放洗碗机吗", ("手洗", "原配拱形提环盖", "洗碗机")),
        (TEA, "看说明怎么调成冰饮", ("1:1", "冰块")),
        (TEA, "配料都放了什么", ("姜黄根", "黑胡椒")),
    ]
    failures = []
    for sku, question, phrases in cases:
        reply = ask(origin, auth, order, sku, question)
        if not all(phrase in reply["text"] for phrase in phrases):
            failures.append((question, phrases, reply["text"]))
    assert not failures, failures
    print(f"{len(cases)} factual and missing-evidence checks across five categories", flush=True)
    combined_checks(origin, auth, order)
    prepaid = {"id": "CO-1105"}
    width = ask(origin, auth, prepaid, "L2", "猫走的那片镂空面只算能踩到的部分，横向实际有几公分？")
    assert "28厘米" in width["text"], width
    if width["method"] == "model":
        assert "34厘米" not in width["text"], width
    else:
        assert any(part.get("followup", {}).get("fields") == ["上网有效宽", "整板外宽"]
                   for part in width["parts"]), width
    sleeve = ask(origin, auth, {"id": "CO-1101"}, "L3", "这件雨披袖子从肩头直到袖口的长度是多少？")
    assert "长度" in sleeve["text"] and "62厘米" not in sleeve["text"], sleeve
    external = ask(origin, auth, prepaid, "L3", "量车内横着的空隙，托盘外壳左到右的总宽有多少？")
    assert "宽" in external["text"] and "280毫米" not in external["text"], external

    questions = [
        ("这个东西我当时把哪些配置拍下来了", "胡桃木"),
        ("查下我那天出的那笔钱", total),
        ("我想看看里面带来的东西都有什么", "清洁布"),
        ("在灯上哪摸会让光变暗", "触控环"),
    ]
    model_answers = []
    failures = []
    for question, phrase in questions:
        reply = ask(origin, auth, order, LAMP, question)
        if phrase not in reply["text"]:
            failures.append((question, phrase, reply["text"]))
        elif any(part["method"] == "model" for part in reply["parts"]):
            model_answers.append(question)
    assert not failures, failures
    assert len(model_answers) >= 2, model_answers
    print(f"Model participated in {len(model_answers)}/{len(questions)} verified indirect questions", flush=True)

    conditions = ask(origin, auth, order, LAMP, "这个我还能退吗")
    deadline = ask(origin, auth, order, LAMP, "那最晚呢？", previous=conditions["context_question"])
    assert "截止日" in deadline["text"] and "确认收货时间" in deadline["text"], deadline
    usage = ask(origin, auth, order, LAMP, "要怎么充电")
    source = ask(origin, auth, order, LAMP, "哪里写的？", previous=usage["context_question"])
    assert source["text"] == usage["text"]
    assert source["parts"][0]["url"].startswith("https://pablodesigns.com/cdn/shop/files/")
    foreign = ask(origin, auth, order, LAMP, "哪里写的", previous=f"帮我查 {store.SHIRT} 的规格")
    assert foreign["method"] == "missing" and "USB-C" not in foreign["text"], foreign
    assert "选择" in ask(origin, auth, order, LAMP, "查 CO-1101 的退款")["text"]
    ask(origin, store.customer(origin, 2), order, LAMP, "这笔付了多少钱", status=404)
    ask(origin, auth, order, LAMP, "举个例子", previous={"text": "假的订单信息"}, status=400)
    ask(origin, auth, order, LAMP, "什么时侯收货", previous="a" * 141, status=400)

    updated = store.call(origin, store.ORDERS + "/return", {
        "order_id": order["id"], "sku": LAMP, "quantity": 1,
        "reason": "想退回此规格", "request": str(uuid4()),
    }, auth)["order"]
    claim = updated["returns"][0]["id"]
    assert "待审核" in ask(origin, auth, order, LAMP, f"{claim} 退货到哪一步了")["text"]
    no_capacity = ask(origin, auth, order, LAMP, "什么条件下不能退货")
    assert "数量已用完" in no_capacity["text"]
    assert "没有已记录" in ask(origin, auth, order, LAMP, "退款到账了吗")["text"]
    assert price in ask(origin, auth, order, LAMP, "预计退款是多少")["text"]
    assert ask(origin, auth, order, store.SHIRT, f"查 {claim} 的售后进度")["method"] == "scope"
    print("Follow-up context, ownership, SKU isolation, quantity reservation and refund ledger passed", flush=True)
    receipt_reference_checks(origin, auth, order, LAMP, store.KIT, "damage")
    receipt_reference_checks(origin, auth, {"id": "CO-1101"}, "L1", "L2", "unsure")
    print("Explicit receipt references, evidence follow-ups and line isolation on new and prepaid orders passed", flush=True)


def browser_checks(origin, engine, width):
    auth = store.customer(origin, 2)
    order = store.order(origin, auth, [(LAMP, 1), (store.KIT, 1)], received=True)
    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(origin + "/after-sales", wait_until="networkidle")
        page.get_by_role("button", name="登录顾客二", exact=True).click()
        card = page.locator(f'[data-order-id="{order["id"]}"]')
        card.get_by_role("button", name="售后与咨询", exact=True).click()
        region = page.get_by_role("dialog", name="订单详情").get_by_role("region", name="售后与咨询")
        switch = region.get_by_label("选择本单商品")
        switch.select_option(LAMP)
        box = region.get_by_label("咨询这件商品")
        reply = region.locator(".demo-consult-reply")
        region.get_by_text("常见问法", exact=True).click()
        region.get_by_role("button", name="什么时候不能退货？", exact=True).click()
        expect(reply).to_contain_text("固定的退货截止日")
        for question, phrase in (
            ("那最晚呢", "确认收货时间"), ("要怎么给这个台灯充电", "USB-C"), ("依据是什么", "USB-C"),
            ("订单和使用说明帮我概括一下", "订单概况"),
        ):
            box.fill(question)
            region.get_by_role("button", name="咨询客服", exact=True).click()
            expect(reply).to_contain_text(phrase, timeout=35000)
        expect(reply.get_by_role("link", name="品牌使用说明书").first).to_have_attribute("href",
            "https://pablodesigns.com/cdn/shop/files/Nivel_Table_Floor-User_Guide.pdf?v=5090710681878750766")
        region.get_by_text("此前咨询", exact=True).click()
        expect(region.locator(".demo-consult-history")).to_contain_text("那最晚呢")
        switch.select_option(store.KIT)
        expect(reply).to_be_empty()
        box.fill("哪里写的")
        region.get_by_role("button", name="咨询客服", exact=True).click()
        expect(reply).to_contain_text("可以先问")
        switch.select_option(LAMP)
        expect(reply).to_contain_text("USB-C")
        dialog = page.get_by_role("dialog", name="订单详情")
        assert dialog.evaluate("node => node.scrollWidth <= node.clientWidth")
        assert not errors, errors
    print(f"{engine.name} {width}: order dialogue, sources and product switching passed", flush=True)


def background_browser_checks(origin, engine, width):
    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        held = []
        page.route("**/api/store/orders/consult", lambda route: held.append(route))
        page.goto(origin + "/after-sales", wait_until="networkidle")
        page.get_by_role("button", name="登录顾客一", exact=True).click()
        dialog = page.get_by_role("dialog", name="订单详情")
        reply = dialog.locator(".demo-consult-reply")
        field = dialog.get_by_label("咨询这件商品")
        submitted = dialog.get_by_role("button", name="咨询客服", exact=True)

        def open_line(order_id, sku):
            page.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name="售后与咨询", exact=True).click()
            dialog.get_by_label("选择本单商品").select_option(sku)

        def send(question):
            field.fill(question)
            with page.expect_request("**/api/store/orders/consult"):
                submitted.click()
            expect(dialog.locator(".demo-consult-progress")).to_be_visible()
            assert held
            return held.pop(0)

        def release(route, wanted):
            response = route.fetch()
            route.fulfill(response=response)
            assert response.ok and re.search(wanted, response.json()["text"]), response.text()

        open_line("CO-1101", "L2")
        request = send("这件当时选的是什么规格？")
        dialog.press("Escape")
        open_line("CO-1105", "L2")
        release(request, "双翼折叠")
        expect(reply).to_be_empty()
        dialog.press("Escape")
        open_line("CO-1101", "L2")
        expect(reply).to_contain_text("双翼折叠")

        request = send("本件买了多少？")
        dialog.get_by_label("选择本单商品").select_option("L3")
        dialog.get_by_label("选择本单商品").select_option("L2")
        followup_draft = "你刚说的数量是从哪儿查到的？"
        field.fill(followup_draft)
        field.focus()
        quantity = re.compile(r"1\s*架")
        release(request, quantity)
        expect(reply).to_contain_text(quantity)
        expect(field).to_have_value(followup_draft)
        expect(field).to_be_focused()
        page.reload(wait_until="networkidle")
        dialog.get_by_role("tab", name="商品咨询", exact=True).click()
        expect(dialog.get_by_label("选择本单商品")).to_have_value("L2")
        expect(field).to_have_value(followup_draft)
        expect(reply).to_contain_text(quantity)

        request = send("核对成交规格")
        response = request.fetch()
        assert response.ok and "双翼折叠" in response.json()["text"], response.text()
        dialog.press("Escape")
        page.locator("#disconnect").click()
        page.get_by_role("button", name="登录顾客二", exact=True).click()
        open_line("CO-1102", "L3")
        with page.expect_response("**/api/store/orders/consult"):
            request.fulfill(response=response)
        expect(reply).to_be_empty()
        expect(field).to_have_value("")
    print(f"{engine.name} {width}: background replies, draft and focus preservation, account isolation passed", flush=True)


def multiple_record_fixture(origin):
    buyer = store.customer(origin, 1)
    order = store.order(origin, buyer, [(store.SHIRT, 2), (store.KIT, 1)], received=True)
    claims = []
    for note in ("第一件的退货说明", "另外一件的退货说明"):
        updated = store.call(origin, store.ORDERS + "/return", {
            "order_id": order["id"], "sku": store.SHIRT, "quantity": 1,
            "reason": note, "request": str(uuid4()),
        }, buyer)["order"]
        claims.append(next(record for record in updated["returns"] if record["reason"] == note))
    return order["id"], claims


def multiple_record_browser(origin, engine, width, fixture):
    order_id, claims = fixture
    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.goto(origin + "/after-sales", wait_until="networkidle")
        page.get_by_role("button", name="登录顾客一", exact=True).click()
        order = page.locator(f'[data-order-id="{order_id}"]')
        dialog = page.get_by_role("dialog", name="订单详情")
        sku = dialog.get_by_label("选择本单商品")
        selectors = dialog.locator(".demo-consult-records")

        for claim in reversed(claims):
            order.get_by_role("button", name="售后与咨询", exact=True).click()
            sku.select_option(store.SHIRT)
            expect(selectors).to_have_count(1)
            sku.select_option(store.KIT)
            expect(selectors).to_have_count(0)
            sku.select_option(store.SHIRT)
            summary = selectors.locator("summary")
            expect(summary).to_have_text("退货记录（2）")
            summary.press("Enter")
            expect(selectors.locator("li").first).to_contain_text(claims[-1]["id"])
            row = selectors.locator("li").filter(has_text=claim["id"])
            expect(row).to_contain_text(claim["reason"])
            assert selectors.evaluate("el => el.scrollWidth <= el.clientWidth")
            row.get_by_role("button", name="查看此申请", exact=True).press("Enter")
            record = dialog.locator("#demo-store-service-" + claim["id"])
            expect(record).to_be_focused()
            expect(record).to_contain_text(claim["reason"])
            dialog.press("Escape")

        page.locator("#order-news summary").click()
        for claim in claims:
            notification = page.locator("#order-news-list li").filter(has_text=order_id).filter(
                has_text="申请尾号 " + claim["id"][-8:]
            ).first
            expect(notification).to_contain_text("儿童格纹法兰绒长袖衬衫")
            expect(notification).to_contain_text("糖果红格纹")
            notification.get_by_role("button", name="查看详情", exact=True).click()
            expect(dialog.locator("#demo-store-service-" + claim["id"])).to_be_focused()
            dialog.press("Escape")
            expect(notification.get_by_role("button", name="查看详情", exact=True)).to_be_focused()
    print(f"{engine.name} {width}: distinct same-product records and notifications link to the right claim", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--api-only", action="store_true")
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    target = urlsplit(origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("this check creates orders and requires a disposable loopback store")
    wait_for_model(origin)
    api_checks(origin)
    if not args.api_only:
        fixture = multiple_record_fixture(origin)
        with sync_playwright() as playwright:
            browser_checks(origin, playwright.webkit, 320)
            browser_checks(origin, playwright.firefox, 1440)
            background_browser_checks(origin, playwright.webkit, 320)
            background_browser_checks(origin, playwright.firefox, 1440)
            multiple_record_browser(origin, playwright.webkit, 320, fixture)
            multiple_record_browser(origin, playwright.firefox, 1440, fixture)

