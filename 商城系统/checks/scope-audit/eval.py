"""Run the second frozen scope panel through the example-order HTTP endpoint."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
PANEL = HERE / "panel.tsv"
PANEL_SHA256 = "231de7f852233336fd80be490b1eee5bf61784312ca4c2476b9c6cc63e7283f2"
TOPICS = {
    "capacity": "capacity", "required": "usage", "substitution": "usage",
    "service": "order_service", "catalogue": "order_service",
}
ADDITIONAL_MISSING = {
    "required_missing": re.compile(r"需求|需要|所需|用量|准备|安装数量|装配数量"),
    "size_missing": re.compile(r"尺寸|胸围|长度|宽度|测量"),
    "compatibility_missing": re.compile(r"是否|支持|兼容|适用|能否|替代|替换|通用"),
}


def load(name, path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cases_for(coverage):
    raw = PANEL.read_bytes()
    if sha256(raw).hexdigest() != PANEL_SHA256:
        raise RuntimeError("Frozen audit panel changed")
    owners = {order: account for account, orders in coverage.ORDERS.items() for order in orders}
    cases = []
    for row in csv.reader(raw.decode("utf8").splitlines(), delimiter="\t"):
        if not row or row[0].startswith("#"):
            continue
        topic, order, line, mode, question, field, objects, *need = row
        group = ("listed_package" if mode == "fact" else "unlisted_package") if topic == "packaging" else TOPICS[topic]
        cases.append(dict(id=f"A{len(cases) + 1:02d}", topic=topic, group=group, order=order, line=line,
                          account=owners[order], mode=mode, question=question, field=field,
                          objects=objects.split("|"), need=need[0].split("|") if need else []))
    assert Counter(case["group"] for case in cases) == dict(
        listed_package=3, unlisted_package=3, capacity=3, usage=6, order_service=7)
    return cases


def evaluate(args):
    shared = load("purchased_model_impact", HERE.parent / "purchased-model-impact.py")
    coverage = load("purchased_model_coverage", HERE.parent / "purchased-model-coverage.py")
    previous_rubric = load("scope_transfer_rubric", HERE.parent / "scope-transfer" / "eval.py")
    previous_rubric.MISSING.update(ADDITIONAL_MISSING)
    previous_rubric.check_rubric(shared)
    cases = cases_for(coverage)
    origin = args.origin.rstrip("/")
    status, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    context = "/api/commerce/after-sales/order-context/"
    snapshot, tokens = {}, {}
    for account, orders in coverage.ORDERS.items():
        login, _ = shared.call(origin, "/api/store/demo-login", {"account": account})
        tokens[account] = token = login["token"]
        foreign = next(other_orders[0] for other, other_orders in coverage.ORDERS.items() if other != account)
        try:
            shared.call(origin, context + foreign, token=token)
        except HTTPError as error:
            if error.code != 404:
                raise
        else:
            raise RuntimeError("Foreign example order is visible")
        snapshot[account] = {}
        for order in orders:
            data, _ = shared.call(origin, context + order, token=token)
            snapshot[account][order] = [{key: line.get(key) for key in coverage.SNAPSHOT_KEYS}
                                        for line in data["lines"]]
    for case in cases:
        line = next(line for line in snapshot[case["account"]][case["order"]] if line["line_id"] == case["line"])
        field = case["field"]
        if field == "已购数量":
            assert case["need"] == [str(line["quantity"]) + line["purchase"]["unit"]]
        elif case["mode"] == "fact":
            assert field in line["purchase"]["fields"]
    rows = []
    result = dict(origin=origin, complete=False, panel_sha256=PANEL_SHA256,
                  version_sha256=args.version_sha256, rubric_sha256=sha256(Path(previous_rubric.__file__).read_bytes()).hexdigest(),
                  evaluator_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  purchased_snapshot_sha256=coverage.digest(snapshot), access_isolation_verified=True,
                  model_status_before=status, rows=rows)
    for case in cases:
        payload = dict(order_id=case["order"], line_id=case["line"], question=case["question"],
                       multiple=True, line_navigation=True, plan_queries=True, cross_orders=True,
                       explain=True, product_answers=True)
        response, ms = shared.call(origin, shared.PRODUCT_ENDPOINT, payload, tokens[case["account"]])
        rows.append(dict(case=case, response=response, ms=ms, verdict=previous_rubric.judge(shared, case, response)))
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    after, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    summary = previous_rubric.summarize(rows)
    result.update(complete=True, model_status_after=after, summary=summary)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def compare(paths, output):
    before, after = (json.loads(path.read_bytes()) for path in paths)
    assert all(run["complete"] and run["panel_sha256"] == PANEL_SHA256 for run in (before, after))
    for key in ("purchased_snapshot_sha256", "rubric_sha256", "evaluator_sha256"):
        assert before[key] == after[key], key
    assert [row["case"] for row in before["rows"]] == [row["case"] for row in after["rows"]]
    result = dict(panel_sha256=PANEL_SHA256, purchased_snapshot_sha256=before["purchased_snapshot_sha256"],
                  previous=before, tuned=after)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?")
    parser.add_argument("--version-sha256")
    parser.add_argument("--compare", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.compare and not args.origin:
        compare(args.compare, args.output)
        return
    parsed = urlparse(args.origin or "")
    if args.compare or parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.path not in {"", "/"}:
        parser.error("Supply one loopback HTTP origin or --compare BEFORE AFTER.")
    if args.version_sha256 and not re.fullmatch(r"[0-9a-f]{64}", args.version_sha256):
        parser.error("--version-sha256 must be a lowercase SHA256 digest.")
    evaluate(args)


if __name__ == "__main__":
    main()
