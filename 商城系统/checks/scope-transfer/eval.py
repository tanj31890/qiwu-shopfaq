"""Compare a frozen order-service transfer panel over the normal authenticated HTTP path."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
from statistics import median
from urllib.error import HTTPError
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
PANEL = HERE / "panel.tsv"
PANEL_SHA256 = "eba3d07aa1a36db6bf6ef76f8e0739de6d26e73c7a5798fd5933b38cb4729e45"
GROUPS = ("listed_package", "unlisted_package", "capacity", "usage", "order_service")
PASS = {"correct", "object_specific_unpublished"}
MISSING = {
    "count_missing": re.compile(r"数量|件数|个数|几[个件枚只把根]|多少|有几|数目"),
    "included_missing": re.compile(r"是否|有没有|有无|附不附|带不带|配不配|随附|随包装附|附带|附送|配送|配赠|随盒"),
    "capacity_missing": re.compile(r"容量|容积|毫升|装多少|容纳|可装|装几|能盛"),
    "usage_missing": re.compile(r"是否|能否|适合|适用|能不能|可不可以|可以|兼容|通用|使用"),
}
UNPUBLISHED = re.compile(r"未列明|未列出|未载明|未注明|未标注|未标明|没有(?:列明|标注|注明|写明|写出)|没有提供|未提供|没有这项(?:资料|记录)|没有记录")
UNSUPPLIED = re.compile(r"(?:包装|盒内|箱内|套装|随盒|里面)?(?:不含|不带|不附|不配|未附赠|没有配|没有送|没有附|没有随)")
SERVICE_KEYS = ("intent", "intents", "service_plan", "cross_order_plan", "service_help")


def load(name):
    spec = spec_from_file_location(name.replace("-", "_"), HERE.parent / (name + ".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def judge(shared, case, response):
    scope = {"order_id": case["order"], "line_id": case["line"]}
    if response.get("scope") != scope:
        return "scope_error"
    answer = response.get("product_answer") or {}
    text = answer.get("text") or ""
    frame = answer.get("understanding") or {}
    object_aliases = {shared.normalized(value) for value in case["objects"]}
    mode = case["mode"]
    if mode == "intent":
        intent = case["field"][1:]
        wanted = [{"line_id": case["line"], "intent": intent}]
        return "correct" if response.get("intent") == intent or response.get("service_plan") == wanted else "misrouted"
    if any(response.get(key) for key in SERVICE_KEYS):
        return "misrouted"
    if frame.get("object") and case["group"] in {"listed_package", "unlisted_package"}:
        if shared.normalized(frame["object"]) not in object_aliases:
            return "wrong_object"
    if mode == "fact":
        if answer.get("field") == case["field"] and all(
                shared.normalized(token) in shared.normalized(text) for token in case["need"]):
            return "correct"
        return "wrong_answer" if text and answer.get("method") != "clarify" and not UNPUBLISHED.search(text) else "generic_clarification"
    if not UNPUBLISHED.search(text):
        if mode in {"count_missing", "included_missing"} and UNSUPPLIED.search(text):
            return "unsupported_negative"
        return "wrong_answer" if text and answer.get("method") != "clarify" else "generic_clarification"
    if not any(alias in shared.normalized(text) for alias in object_aliases):
        return "wrong_object"
    if not MISSING[mode].search(text):
        return "wrong_information_type"
    return "object_specific_unpublished"


def check_rubric(shared):
    case = dict(order="CO-1101", line="L2", group="unlisted_package", mode="count_missing",
                field="-", objects=["备用夹片"], need=[])
    scope = dict(order_id="CO-1101", line_id="L2")

    def score(text, obj=None):
        understanding = {"object": obj} if obj else {}
        return judge(shared, case, dict(scope=scope, product_answer=dict(
            method="clarify", text=text, understanding=understanding)))

    assert score("成交资料未列明备用夹片数量。", "备用夹片") == "object_specific_unpublished"
    assert score("成交资料未列明备用夹片数量。", "夹") == "wrong_object"
    assert score("成交资料未列明备用夹片是否随附。") == "wrong_information_type"
    assert score("包装没有附送备用夹片。") == "unsupported_negative"
    assert score("请再选一个资料字段。") == "generic_clarification"


def summarize(rows):
    def totals(group):
        results = Counter(row["verdict"] for row in group)
        return dict(total=len(group), acceptable=sum(results[label] for label in PASS),
                    by_verdict=results, median_ms=round(median(row["ms"] for row in group), 2))
    return {"all": totals(rows), **{key: totals([row for row in rows if row["case"]["group"] == key])
                                   for key in GROUPS}}


def evaluate(origin, output):
    shared = load("purchased-model-impact")
    coverage = load("purchased-model-coverage")
    check_rubric(shared)
    data = PANEL.read_bytes()
    if sha256(data).hexdigest() != PANEL_SHA256:
        raise RuntimeError("Frozen scope transfer panel changed")
    owners = {order: account for account, orders in coverage.ORDERS.items() for order in orders}
    cases = []
    for row in csv.reader(data.decode("utf8").splitlines(), delimiter="\t"):
        if not row or row[0].startswith("#"):
            continue
        group, order, line, mode, question, field, objects, *need = row
        cases.append(dict(id=f"S{len(cases)+1:02d}", group=group, order=order, line=line, account=owners[order],
                          mode=mode, question=question, field=field, objects=objects.split("|"),
                          need=need[0].split("|") if need else []))
    assert Counter(case["group"] for case in cases) == dict(zip(GROUPS, (6, 10, 4, 4, 6)))
    status, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    context = "/api/commerce/after-sales/order-context/"
    tokens, snapshot = {}, {}
    for account, orders in coverage.ORDERS.items():
        login, _ = shared.call(origin, "/api/store/demo-login", {"account": account})
        tokens[account] = token = login["token"]
        foreign = next(order for order, owner in owners.items() if owner != account)
        try:
            shared.call(origin, context + foreign, token=token)
        except HTTPError as error:
            if error.code != 404:
                raise
        else:
            raise RuntimeError("Example customer can read a foreign order")
        snapshot[account] = {}
        for order in orders:
            data, _ = shared.call(origin, context + order, token=token)
            snapshot[account][order] = [{key: line.get(key) for key in coverage.SNAPSHOT_KEYS}
                                        for line in data["lines"]]
    for case in cases:
        line = next(row for row in snapshot[case["account"]][case["order"]] if row["line_id"] == case["line"])
        field = case["field"]
        if field == "已购数量":
            assert case["need"] == [str(line["quantity"]) + line["purchase"]["unit"]]
        elif field not in {"-", "商品用途"} and not field.startswith("@"):
            assert field in line["purchase"]["fields"]
    rows = []
    result = dict(origin=origin, complete=False, panel_sha256=PANEL_SHA256,
                  purchased_snapshot_sha256=coverage.digest(snapshot), access_isolation_verified=True,
                  model_status_before=status, rows=rows)
    for case in cases:
        payload = dict(order_id=case["order"], line_id=case["line"], question=case["question"],
                       multiple=True, line_navigation=True, plan_queries=True, cross_orders=True,
                       explain=True, product_answers=True)
        response, ms = shared.call(origin, shared.PRODUCT_ENDPOINT, payload, tokens[case["account"]])
        rows.append(dict(case=case, response=response, ms=ms, verdict=judge(shared, case, response)))
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    after, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    result.update(complete=True, model_status_after=after, summary=summarize(rows))
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


def compare(paths, output):
    before, after = (json.loads(path.read_bytes()) for path in paths)
    assert all(run["complete"] and run["panel_sha256"] == PANEL_SHA256 for run in (before, after))
    assert before["purchased_snapshot_sha256"] == after["purchased_snapshot_sha256"]
    assert [row["case"] for row in before["rows"]] == [row["case"] for row in after["rows"]]
    output.write_text(json.dumps(dict(panel_sha256=PANEL_SHA256,
                                     purchased_snapshot_sha256=before["purchased_snapshot_sha256"],
                                     previous=before, tuned=after), ensure_ascii=False, indent=2), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?")
    parser.add_argument("--compare", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.compare and not args.origin:
        compare(args.compare, args.output)
        return
    origin = (args.origin or "").rstrip("/")
    parsed = urlparse(origin)
    if args.compare or parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.path:
        parser.error("Supply one loopback HTTP origin or --compare BEFORE AFTER.")
    evaluate(origin, args.output)


if __name__ == "__main__":
    main()
