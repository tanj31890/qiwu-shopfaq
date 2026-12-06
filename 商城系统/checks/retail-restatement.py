"""Replay one-turn restatements and genuine multiple requests against the storefront."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from urllib.error import HTTPError


shopper = import_module("compound-shopper")
PANEL_SHA256 = "f2594b5e6ecf6e30f8d7fddb200fc23039f56ebcc11553cbc9f2edcdfd4134d7"
TRANSFER_SHA256 = "3eff3750b3f94c9da9135827bab59e25af49b58e6f67032269b909519df38947"


def evaluate(case, answer, offer):
    issues = []
    parts = answer.get("questions", [])
    first = answer.get("recommendation", {}).get("fields", [])
    if "parts" in case:
        found = {field for part in parts for field in part.get("fields", [])}
        if found != set(case["parts"]):
            issues.append("wrong part fields")
        empty = sum(not (part["fields"] or part["measurement_choices"]) for part in parts)
        if empty != case.get("unavailable_parts", 0):
            issues.append("wrong split")
    else:
        if parts:
            issues.append("single issue split")
        if first != ([case["first"]] if "first" in case else []):
            issues.append("wrong top-level field")
    if "notice" in case and case["notice"] not in (answer.get("message", "") + answer.get("qualification", "")):
        issues.append("missing scope notice")
    buying = answer.get("buying", {})
    if quantity := case.get("purchase"):
        actual = (buying.get("sku"), buying.get("quote_quantity"), buying.get("subtotal_cents"))
        if actual != (case["sku"], quantity, offer["price_cents"] * quantity):
            issues.append("changed explicit purchase quote")
    elif buying:
        issues.append("unsolicited purchase quote")
    if answer.get("after_sales") or answer.get("offer_switch") or answer.get("offer_compare"):
        issues.append("unexpected action")
    return issues


def verify_scope():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-recovery"))
    from retail_restatement import restated_reply

    offer = dict(store={"source_url": "https://example.test/product"},
                 fields={"内页页数": {}, "纸张定量": {}, "容器": {}})
    page = dict(mode="model", recommendation={"basis": "model", "fields": ["内页页数"]})
    container = dict(mode="directory", recommendation={"basis": "matched", "fields": ["容器"]},
                     qualification="容器：陶瓷罐。")
    absent = dict(mode="clarify", message="当前规格未列出实测距离。")
    unresolved = dict(mode="directory", message="暂未定位到资料，可从下方目录核对。")

    def run(first, last, replies):
        parts = [SimpleNamespace(text=first), SimpleNamespace(text=last)]
        return restated_reply(f"{first}，{last}？", parts, replies, offer)

    assert run("这本能写多少页", "内页页数是多少", [page, unresolved]) == page
    assert run("装蜡罐是用什么材质", "金属还是陶瓷", [unresolved, container]) == container
    assert run("无线信号能到几米", "品牌有测过吗", [absent, unresolved]) == absent
    assert run("粗头笔会透到另一面吗", "品牌方有试过吗", [absent, unresolved]) == absent
    assert run("织物有多厚", "官方实测过吗", [absent, unresolved]) == absent
    assert run("织物有多厚", "官方实测过缩水率吗", [absent, unresolved]) is None
    assert run("织物有多厚", "另外官方实测过吗", [absent, unresolved]) is None
    assert run("每本能写多少页", "三本加起来多少页", [page, page]) is None
    assert run("正文有多少页", "连封面算在内有多少页", [page, page]) is None
    assert run("正文有多少页", "顺便问包装上列了多少页", [page, unresolved]) is None
    assert run("正文有多少页", "包装标签上标了多少页", [page, unresolved]) is None
    assert run("正文有多少页", "可否核对那个数值吗", [page, dict(unresolved, buying={"sku": "SPEC"})]) is None
    print("Restatement, range, quantity, document scope and buying controls passed", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?")
    parser.add_argument("destination", type=Path, nargs="?")
    parser.add_argument("--unit", action="store_true")
    parser.add_argument("--transfer", action="store_true")
    args = parser.parse_args()
    if args.unit:
        verify_scope()
        return
    if not args.origin or not args.destination:
        parser.error("origin and destination are required for a storefront replay")
    panel_name = "retail-restatement-transfer.json" if args.transfer else "retail-restatement-cases.json"
    panel = Path(__file__).with_name(panel_name)
    raw = panel.read_bytes()
    assert sha256(raw).hexdigest() == (TRANSFER_SHA256 if args.transfer else PANEL_SHA256)
    cases = json.loads(raw)
    catalogue = shopper.api(args.origin, "catalogue")["products"]
    offers = {offer["id"]: offer for product in catalogue for offer in product["variants"]}

    def run(case):
        offer = offers[case["sku"]]
        try:
            answer = shopper.ask(args.origin, case, selected_quantity=min(offer["stock"], 1))
        except HTTPError as error:
            payload = error.read().decode("utf8", errors="replace")
            return dict(case, passed=False, issues=[f"HTTP {error.code}: {payload}"], answer={},
                        request_failed=True)
        issues = evaluate(case, answer, offer)
        return dict(case, passed=not issues, issues=issues, answer=answer)

    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(run, cases))
    args.destination.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"{sum(item['passed'] for item in results)}/{len(results)}", flush=True)
    for item in results:
        print(item["id"], item["passed"], item["issues"], flush=True)
    if any(item.get("request_failed") for item in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
