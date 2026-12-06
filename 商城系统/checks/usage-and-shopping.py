"""Verify that one selected product can answer both how-to and buying questions."""

import json
import sys
from urllib.request import Request, urlopen


def verify(origin):
    ginger = "RETAIL-rishi-45504214728954"
    grey = "RETAIL-stashtea-11316160323"
    bottle = "RETAIL-kleankanteen-56694667346292"
    catalogue = json.load(urlopen(origin + "/api/store/catalogue", timeout=20))
    variants = {v["id"]: v for p in catalogue["products"] for v in p["variants"]}

    def ask(sku, question, prior=None):
        payload = dict(sku=sku, quantity=1, question=question,
                       history=[prior[0]] if prior else [],
                       catalogue_context=prior[1]["catalogue_context"] if prior else None)
        request = Request(origin + "/api/store/consult", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=90) as response:
            return json.load(response)

    def messages(answer):
        return [part["message"] for part in answer.get("questions", [])]

    a = ask(ginger, "这款怎么冲调？还有现货吗？")
    assert a["buying"]["stock"] == variants[ginger]["stock"] and "1:1" in messages(a)[0], a
    assert a["brand_reference"] and "preparation_turn" not in a["catalogue_context"], a
    question = "现在多少钱？这款怎么冲调？"
    a = ask(ginger, question)
    assert a["buying"]["unit_price_cents"] == variants[ginger]["price_cents"] and "1:1" in messages(a)[0], a
    assert "冰块" in ask(ginger, "那冰的呢？", (question, a)).get("qualification", "")
    a = ask(ginger, "配料有哪些？买两份合计多少钱？")
    assert "有机姜根" in messages(a)[0] and a["buying"]["subtotal_cents"] == variants[ginger]["price_cents"] * 2, a
    a = ask(grey, "还有多少库存？每次冲泡需要几分钟？")
    assert a["buying"]["stock"] == variants[grey]["stock"] and "3–5 分钟" in messages(a)[0], a
    a = ask(ginger, "这款茶底加了什么？怎么做成热饮？")
    notes = messages(a)
    assert len(notes) == 2 and "有机姜根" in notes[0] and "93°C" in notes[1], a
    a = ask(bottle, "这只多少钱？杯身和原配盖子都能放洗碗机吗？")
    assert a["buying"]["unit_price_cents"] == variants[bottle]["price_cents"], a
    assert a["brand_reference"] and a["bottle_care_cap"] == "arch" and "手洗" in messages(a)[0], a
    a = ask(ginger, "这杯怎么泡是另外的事，我只想知道一份里一共有几件。")
    assert "一份是 3 件" in a.get("qualification","") and "1:1" not in str(a), a
    print("Verified stock, two-unit price, source links, both question orders and a contextual follow-up.")


if __name__ == "__main__":
    verify(sys.argv[1].rstrip("/"))
