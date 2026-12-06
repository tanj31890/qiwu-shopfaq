"""Check reports, operator notes and independent purchase evidence on real owned orders."""
import argparse
from importlib import import_module
from os import environ
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4


suite = import_module("store-order-consultation")
store = suite.store
REPORT, EVENT, RECORD = "顾客收货问题登记", "商家收货问题处理记录", "本商品行收货问题记录"


def verify(origin):
    target = urlsplit(origin)
    assert target.scheme == "http" and target.hostname == "127.0.0.1" and target.port not in {None, 8761, 8768}
    suite.wait_for_model(origin)
    buyer, other = (store.customer(origin, n) for n in (1, 2))
    operator = {"X-ShopFAQ-Operator": Path(environ["SHOPFAQ_TEST_OPERATOR_KEY_FILE"]).read_text().strip()}
    kit, lamp = store.KIT, suite.LAMP
    order = store.order(origin, buyer, [(kit, 1), (lamp, 1)], received=True)
    count = 0

    def submit(sku, kind, summary, *, purchase=order):
        nonce = str(uuid4())
        detail = store.call(origin, store.ORDERS + "/issue", dict(
            order_id=purchase["id"], sku=sku, issue=kind, summary=summary, request=nonce), buyer)["order"]
        return next(row for row in detail["issues"] if row["request"] == nonce)

    def update(record, action, note):
        return store.call(origin, "/api/operator/store-issues/" + record["id"] + "/transition", dict(
            action=action, note=note, expected_revision=record["revision"], request_id=str(uuid4())), operator)["issue"]

    def check(question, *, sku=kit, purchase=order, prior=None, present=(), absent=(), sources=(), method=None):
        nonlocal count
        result = suite.ask(origin, buyer, purchase, sku, question, previous=prior)
        assert all(s in result["text"] for s in present) and all(s not in result["text"] for s in absent), (question, result)
        assert set(sources) <= {part.get("source") for part in result.get("parts", ())}, (question, result)
        if method:
            assert {p["method"] for p in result["parts"]} == {method}, (question, result)
        count += 1
        return result

    missing_wheel = "盒里缺了一枚蓝色齿轮，说明页还在。"
    cracked_lid = "透明盒盖左边裂开一道口。"
    wrong_colour = "订的是白色灯，收到箱签写着灰色。"
    review, resolution = "正在核对装盒清单和批次。", "已同顾客约定补寄蓝色齿轮。"
    lamp_note = "已联系仓库核对箱签色号。"
    shortage = update(update(submit(kit, "shortage", missing_wheel), "start_review", review), "resolve", resolution)
    damage = submit(kit, "damage", cracked_lid)
    wrong = update(submit(lamp, "wrong_item", wrong_colour), "start_review", lamp_note)
    sid, did, wid = (row["id"] for row in (shortage, damage, wrong))
    price = next(line["unit_price_cents"] for line in order["lines"] if line["sku"] == lamp) / 100

    check(f"{sid} 我当时反馈少了什么？", present=(sid, missing_wheel), absent=(did, review, resolution), sources=(REPORT,))
    check(f"{sid} 商家最后给的处理意见是什么？", present=(resolution,), absent=(review, missing_wheel), sources=(EVENT,))
    selected = check("少件那条是怎么处理的？", present=(sid, resolution), absent=(did, cracked_lid), sources=(EVENT,))
    check("破损那条登记的是什么情况？", present=(did, cracked_lid), absent=(sid,), sources=(REPORT,))
    compound = check(f"{sid} 能分清我报的内容和商家最后的答复吗？另外品牌资料里这盒有几个绘图轮？",
                     present=(sid, missing_wheel, resolution, "11 个绘图齿轮"), absent=(did,),
                     sources=(REPORT, EVENT, "Kikkerland Design 商品页"))
    replay = check("哪里写的？", prior=compound["context_question"], sources=(REPORT, EVENT, "Kikkerland Design 商品页"))
    assert replay["parts"] == compound["parts"]
    first = check("那商家最初接手时的备注呢？", prior=selected["context_question"], present=(sid, review),
                  absent=(resolution, did), sources=(EVENT,))
    check("我最初说了什么？", prior=first["context_question"], present=(sid, missing_wheel), absent=(review,), sources=(REPORT,))
    check(f"{did} 商家给了哪些处理意见？", present=(did, "待处理", "未查到"), absent=(resolution,), sources=(EVENT,),
          method="missing")
    check(f"{wid} 我填的错发说明是什么？以及这盏灯想调暗要碰哪里？", sku=lamp, present=(wrong_colour, "触控环"),
          absent=(wid + "，状态",), sources=(REPORT, "品牌使用说明书"))
    check(f"这盏买的时候多少钱？另外 {wid} 商家处理时怎么回复的？", sku=lamp,
          present=(f"¥{price:.2f}", lamp_note), sources=("商城订单成交记录", EVENT))
    check(f"{wid} 商家最后一次回复了什么？", sku=lamp, present=(lamp_note,), sources=(EVENT,))
    check(f"{wid} 最终的处理结果是什么？", sku=lamp, present=(wid, "未查到"), absent=(lamp_note,), method="missing")
    check(f"{sid} 商家说要补寄，系统里能查到补寄运单号吗？", present=("未列", "补寄运单"), absent=(resolution,),
          sources=(RECORD,), method="missing")
    check("这件登记的少件问题处理到哪步了？", sku=lamp, present=("未查到符合条件",), absent=(wid, sid), method="missing")
    dates = check(f"{sid} 哪天登记的？哪天有了处理结果？", present=(shortage["created"][:10], resolution),
                  sources=(RECORD, EVENT))
    assert len(dates["parts"]) == 2
    check(f"{did} 少件那条是怎么处理的？", present=(did, "到货破损"), absent=(resolution,), sources=(RECORD,))
    check("那破损那条登记的是什么情况？", prior=selected["context_question"], present=(did, cracked_lid), absent=(sid,))
    check("这件实际付了多少钱？", prior=selected["context_question"], absent=(sid, missing_wheel), sources=("商城订单成交记录",))
    update(damage, "start_review", "")
    check(f"{did} 商家接手时的备注呢？", present=(did, "未列文字备注"), absent=(resolution,), sources=(EVENT,), method="missing")
    newer = submit(kit, "shortage", "尺规还在，装笔的小袋没有随箱到。")
    check("还记得商家怎么回复的吗？", prior=selected["context_question"], present=(sid, resolution), absent=(newer["id"],))
    check("少件那条是怎么处理的？", present=(sid, newer["id"], resolution), absent=(did,))
    check("那商家怎么回复的？", prior=f"{sid} 和 {newer['id']} 的状态？", present=("多条", "工单号"),
          absent=(resolution,), method="missing")

    prepaid = {"id": "CO-1101"}
    historic_text = "开箱发现说明纸折角，请核对这行的随箱记录。"
    historic = submit("L1", "unsure", historic_text, purchase=prepaid)
    check(f"{historic['id']} 我当时登记的内容是什么？", purchase=prepaid, sku="L1", present=(historic_text,), sources=(REPORT,))
    check(f"{historic['id']} 商家的处理意见是什么？", purchase=prepaid, sku="L1", present=("未查到",),
          absent=(historic_text,), sources=(EVENT,), method="missing")
    for sku, purchase, identifier in ((lamp, order, sid), (kit, order, historic["id"]), ("L2", prepaid, historic["id"])):
        result = suite.ask(origin, buyer, purchase, sku, f"{identifier} 我登记的内容是什么？")
        assert result["method"] == "scope" and missing_wheel not in result["text"] and historic_text not in result["text"]
        count += 1
    denied = suite.ask(origin, other, order, kit, f"{sid} 的处理结果是什么？", status=404)
    assert resolution not in str(denied)
    print(f"Passed {count + 1} scoped receipt-issue evidence HTTP checks on storefront and prepaid orders.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    verify(parser.parse_args().origin.rstrip("/"))
