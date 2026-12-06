"""Evaluate packaging questions in the authenticated purchased-item HTTP flow."""

import argparse
from collections import Counter
import csv
from hashlib import file_digest, sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re
from statistics import median, quantiles
from urllib.error import HTTPError
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PANEL = HERE / "purchased-package-panel.tsv"
PANEL_SHA256 = "8b552903cc39af2d5ebb293002013370168d2c4c6ed487db16dd62cc505610cf"
GROUPS = ("screenshot", "packaged_contents", "unspecified_contents", "control")
PASS = {"correct", "object_specific_unpublished"}
UNPUBLISHED = re.compile(r"未列明|未列出|未载明|未注明|未标注|未标明|没有(?:列明|标注|注明|写明|写出)|没有提供|未提供|没有这项(?:资料|记录)|没有记录")
SOURCES = (
    "work/v169-recovery/purchased_answers.py",
    "work/v169-recovery/package_understanding.py",
    "work/v169-recovery/package_understanding.pt",
    "work/v169-recovery/package_evidence.py",
    "work/v169-recovery/quantity_language.py",
    "work/v169-recovery/purchase_scope.py",
    "work/v169-recovery/service_guide.py",
    "work/v169-targeted-panel/selected.pt",
    "checks/train-package-understanding.py",
    "checks/purchased-package-eval.py",
    "checks/purchased-package-panel.tsv",
    "work/v169-after-ui/after-sales.js",
)


def load(name):
    spec = spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def grade(shared, case, response):
    scope = {"order_id": case["order"], "line_id": case["line"]}
    if response.get("scope") != scope:
        return "scope_error"
    answer = response.get("product_answer") or {}
    text = answer.get("text") or ""
    field = case["field"]
    if field.startswith("@"):
        intent = field[1:]
        scoped_plan = [{"line_id": case["line"], "intent": intent}]
        if response.get("intent") == intent or response.get("service_plan") == scoped_plan:
            return "correct"
        return "wrong_service_route"
    other_route = any(response.get(key) for key in
                      ("intent", "intents", "service_plan", "cross_order_plan", "service_help"))
    if other_route:
        return "misrouted"
    if field == "-":
        if text and UNPUBLISHED.search(text):
            if any(shared.normalized(token) in shared.normalized(text) for token in case["need"]):
                return "object_specific_unpublished"
            return "generic_clarification"
        if answer and answer.get("method") != "clarify":
            return "wrong_answer"
        return "generic_clarification"
    if answer.get("field") == field and all(
            shared.normalized(token) in shared.normalized(text) for token in case["need"]):
        return "correct"
    if answer and answer.get("method") != "clarify" and not UNPUBLISHED.search(text):
        return "wrong_answer"
    return "generic_clarification"


def check_rubric(shared):
    case = dict(order="CO-1101", line="L2", field="-", need=["衣架"])
    scope = dict(order_id=case["order"], line_id=case["line"])

    def score(text, method="clarify"):
        return grade(shared, case, dict(scope=scope, product_answer=dict(text=text, method=method)))

    assert score("所选规格未列明盒内衣架的数量。") == "object_specific_unpublished"
    assert score("资料未列明这项内容。") == "generic_clarification"
    assert score("有几个衣架需要联系商家确认。") == "generic_clarification"
    assert score("包装里有两个衣架。", "model") == "wrong_answer"
    assert grade(shared, case, dict(scope=scope, intent="parcel")) == "misrouted"


def summarize(rows):
    def group(items):
        methods = {}
        for row in items:
            response = row["response"]
            answer = response.get("product_answer") or {}
            method = answer.get("method") or ("service" if any(
                response.get(k) for k in ("intent", "service_plan", "intents")) else "no_answer")
            methods.setdefault(method, Counter())[row["verdict"]] += 1
        latency = [row["ms"] for row in items]
        return dict(total=len(items), acceptable=sum(row["verdict"] in PASS for row in items),
                    by_verdict=Counter(row["verdict"] for row in items), by_method=methods,
                    understanding=Counter((row["response"].get("product_answer") or {})
                                          .get("understanding", {}).get("kind", "undisclosed") for row in items),
                    median_ms=round(median(latency), 2),
                    p95_ms=round(quantiles(latency, n=20, method="inclusive")[18], 2)
                    if len(latency) > 1 else latency[0])

    return {"all": group(rows), **{name: group([row for row in rows if row["case"]["group"] == name])
                                   for name in GROUPS}}


def evaluate(origin, output):
    shared = load("purchased-model-impact")
    coverage = load("purchased-model-coverage")
    check_rubric(shared)
    raw = PANEL.read_bytes()
    if sha256(raw).hexdigest() != PANEL_SHA256:
        raise RuntimeError("Frozen package panel changed")
    owners = {order: account for account, orders in coverage.ORDERS.items() for order in orders}
    cases = [dict(id=f"K{index:02d}", group=parts[0], order=parts[1], line=parts[2], question=parts[3],
                  field=parts[4], need=parts[5].split("|") if len(parts) > 5 and parts[5] else [],
                  account=owners[parts[1]])
             for index, parts in enumerate(csv.reader(raw.decode("utf8").splitlines(), delimiter="\t"))
             if parts and not parts[0].startswith("#")]
    assert Counter(case["group"] for case in cases) == dict(zip(GROUPS, (1, 10, 12, 8)))
    prefix = "/api/commerce/after-sales/order-context/"
    tokens = {}
    snapshot = {}
    for account, orders in coverage.ORDERS.items():
        login, _ = shared.call(origin, "/api/store/demo-login", {"account": account})
        tokens[account] = token = login["token"]
        foreign = next(order for order, owner in owners.items() if owner != account)
        try:
            shared.call(origin, prefix + foreign, token=token)
        except HTTPError as error:
            if error.code != 404:
                raise
        else:
            raise RuntimeError(f"{account} can read a foreign order")
        snapshot[account] = {}
        for order in orders:
            data, _ = shared.call(origin, prefix + order, token=token)
            snapshot[account][order] = [{key: line.get(key) for key in coverage.SNAPSHOT_KEYS}
                                        for line in data["lines"]]

    for case in cases:
        line = next(line for line in snapshot[case["account"]][case["order"]] if line["line_id"] == case["line"])
        if case["group"] == "packaged_contents":
            assert line["purchase"]["package_field"] == case["field"]
        if case["field"] not in {"-", "已购数量"} and not case["field"].startswith("@"):
            assert case["field"] in line["purchase"].get("fields", {})
    status, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    rows = []
    result = dict(origin=origin, panel_sha256=PANEL_SHA256, purchased_snapshot_sha256=coverage.digest(snapshot),
                  access_isolation_verified=True, model_status_before=status, complete=False, rows=rows)
    for case in cases:
        payload = dict(order_id=case["order"], line_id=case["line"], question=case["question"],
                       multiple=True, line_navigation=True, plan_queries=True, cross_orders=True,
                       explain=True, product_answers=True)
        response, ms = shared.call(origin, shared.PRODUCT_ENDPOINT, payload, tokens[case["account"]])
        rows.append(dict(case=case, response=response, ms=ms, verdict=grade(shared, case, response)))
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    after, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    result.update(complete=True, model_status_after=after, summary=summarize(rows))
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


def compare(paths, output):
    before, after = (json.loads(path.read_bytes()) for path in paths)
    assert all(run["complete"] and run["panel_sha256"] == PANEL_SHA256 for run in (before, after))
    assert before["purchased_snapshot_sha256"] == after["purchased_snapshot_sha256"]
    assert [r["case"] for r in before["rows"]] == [r["case"] for r in after["rows"]]
    source_sha256 = {}
    for path in SOURCES:
        with (PROJECT / path).open("rb") as stream:
            source_sha256[path] = file_digest(stream, "sha256").hexdigest()
    assert source_sha256["checks/purchased-package-panel.tsv"] == PANEL_SHA256
    result = dict(panel_sha256=PANEL_SHA256, purchased_snapshot_sha256=before["purchased_snapshot_sha256"],
                  source_sha256=source_sha256, previous=before, tuned=after)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?")
    parser.add_argument("--compare", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--output", type=Path, required=True)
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
