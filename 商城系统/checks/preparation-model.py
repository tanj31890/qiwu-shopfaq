"""Exercise semantic evidence selection, source scoping and the following turn."""

import json
import sys
import time
from urllib.request import Request, urlopen


def main(origin):
    concentrate = "RETAIL-rishi-45504214728954"
    sparkling = "RETAIL-rishi-47935499731194"

    def ask(sku, question, previous=None):
        body = dict(sku=sku, quantity=1, question=question,
                    history=[previous[0]] if previous else [],
                    catalogue_context=previous[1]["catalogue_context"] if previous else None)
        request = Request(origin + "/api/store/consult", json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=90) as response:
            return json.load(response)

    first = "买回家以后要怎么弄成一杯能喝的？"
    deadline = time.monotonic() + 60
    while True:
        answer = ask(concentrate, first)
        if not answer.get("model_preparing") or time.monotonic() >= deadline:
            break
        time.sleep(1)
    assert answer.get("preparation_basis") == "model" and "1:1" in answer["qualification"], answer
    assert answer["brand_reference"] and "冲调方法" not in answer["fields"], answer
    next_turn = ask(concentrate, "那冰的呢？", (first, answer))
    assert "冰块" in next_turn.get("qualification", "") and not next_turn.get("preparation_basis"), next_turn
    for sku, question in [(sparkling, first), (concentrate, "开封以后放冰箱还能存几天？"),
                          (concentrate, "你家冷链快递是怎么操作的？"),
                          (concentrate, "我想知道它是哪个品牌的。")]:
        other = ask(sku, question)
        assert not other.get("preparation_basis") and "1:1" not in other.get("qualification", ""), other
    measured = ask(concentrate, "如果浓缩液只量出80毫升，按品牌兑奶要加多少？")
    assert "80 毫升浓缩液" in measured["qualification"] and "80 毫升奶" in measured["qualification"], measured
    brand_question = "先问另一件事，这瓶是哪家出的？"
    brand = ask(concentrate, brand_question)
    changed = ask(concentrate, first, (brand_question, brand))
    assert changed.get("preparation_basis") == "model" and "1:1" in changed["qualification"], changed
    short = ask(concentrate, "具体呢？", (brand_question, brand))
    assert not short.get("preparation_basis") and "1:1" not in short.get("qualification", ""), short
    print("Verified learned recipe selection, explicit topic change, scoped follow-ups and four controls.")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"))
