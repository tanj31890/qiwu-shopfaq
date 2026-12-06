"""Exercise reserved sums, already available money and dialogue boundaries through the store API."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    bottle = "SHOP-04-01-01"
    turns = 0

    def post(route, payload):
        request = Request(origin + "/api/store/" + route, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        with urlopen(request, timeout=60) as response:
            return json.load(response)

    def ask(question, history=None, context=None, sku=bottle):
        nonlocal turns
        turns += 1
        return post("consult", dict(sku=sku, quantity=1, question=question, history=history or [], catalogue_context=context))

    initial = post("availability", {"ids": [bottle]})["stock"][bottle]

    def expect(question, total, reserve, wanted=None, history=None, context=None):
        response = ask(question, history, context)
        facts = response.get("buying", {})
        net = total - reserve
        purchasable = min(initial, net//2800)
        expected = dict(total_budget_cents=total, reserved_cents=reserve, budget_cents=net,
                        affordable_quantity=net//2800, purchasable_quantity=purchasable,
                        remaining_cents=net - 2800*purchasable)
        if wanted:
            expected.update(requested_quantity=wanted, requested_subtotal_cents=2800*wanted, balance_cents=net-2800*wanted)
        assert facts.get("budget") == expected and facts["stock"] == initial and facts["unit_price_cents"] == 2800, (question, response)
        return response["catalogue_context"]

    for question in ("我只有100元，想留20元买别的，这款还能买几瓶？", "总预算100元，先留20元，这瓶最多买几瓶？",
                     "先预留20元，剩下的80元，这瓶最多买几瓶？", "手里有一百元，先留二十块钱，能买几瓶？",
                     "总预算100元，预留20元，剩下80元，这款还能买几瓶？"):
        expect(question, 10000, 2000)
    expect("留20元买别的，剩下的80元够买两瓶吗？", 10000, 2000, 2)
    expect("预算90.52元，预留6.53元，买三瓶够吗？", 9052, 653, 3)
    expect("预算100元，预留100元，还能买几瓶？", 10000, 10000)
    expect("我有500元，留20元，最多买几瓶？", 50000, 2000)
    history, context = [], None
    for question, total, reserve, wanted in (
        ("我只有100元，想留20元买别的，这款还能买几瓶？", 10000, 2000, None),
        ("那四瓶呢？", 10000, 2000, 4),
        ("那如果只留30元呢？", 10000, 3000, 4),
        ("总预算改为150元呢？", 15000, 3000, 4),
        ("那不留了呢？", 15000, 0, 4),
        ("那最多能买几瓶呢？", 15000, 0, None),
    ):
        context = expect(question, total, reserve, wanted, history, context)
        history.append(question)
    assert "budget" not in ask("那改为120元呢？", history, context).get("buying", {})
    assert "budget" not in ask("那三瓶呢？", ["它有多重？"], context).get("buying", {})
    other = "RETAIL-pentel-45346444083247"
    try:
        switched = ask("那三份呢？", history, context, other)
    except HTTPError as error:
        assert error.code == 400
    else:
        assert "budget" not in switched.get("buying", {})
    for question in ("总预算100元，预留20元，剩下90元，这瓶最多买几瓶？", "预算20元，预留21元，够买两瓶吗？",
                     "预算100元，不是预留20元，最多能买几瓶？", "预算100元，留20元，再留10元，能买几瓶？",
                     "预算100元，留20元，算上运费最多买几瓶？", "含税实付预算100元，留20元，最多买几瓶？",
                     "预算100元，留20元，换成其他款最多能买几瓶？", "预算100美元，预留20元，能买几瓶？"):
        reply = ask(question)
        assert "budget" not in reply.get("buying", {}), (question, reply)
    assert post("availability", {"ids": [bottle]})["stock"][bottle] == initial
    print(f"{turns} store API consultations passed for reserved money, stock, follow-ups and invalid inputs")


if __name__ == "__main__":
    main()
