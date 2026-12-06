"""Measure first-answer quality on the frozen purchased-item panel over loopback HTTP."""

import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import re
from statistics import median, quantiles
from time import perf_counter
from urllib.parse import urlparse
from urllib.request import Request, urlopen


PANEL = Path(__file__).with_name("purchased-model-impact-panel.tsv")
PANEL_SHA256 = "61e0fdcaafa9463378f23bfa6be782ee464892f3aa13de39ffc1445af7210ee3"
PRODUCT_ENDPOINT = "/api/commerce/after-sales/service-guide"
STATUS_ENDPOINT = "/api/commerce/field-suggestions"
ABSTENTION = re.compile(r"未列明|没有列明|尚无|暂未|未收录|无法核实|未注明|未提供|未标注|没有注明|查不到|无法确认|没有这一项")


def call(origin, path, payload=None, token=None):
    headers = {"Authorization": "Bearer " + token} if token else {}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload, ensure_ascii=False).encode("utf8")
    request = Request(origin + path, data=body, headers=headers)
    start = perf_counter()
    with urlopen(request, timeout=120) as response:
        data = json.load(response)
    return data, round((perf_counter() - start) * 1000, 2)


def normalized(text):
    return re.sub(r"\s+", "", text).casefold()


def judge(case, response):
    if response.get("scope") != {"order_id": case["order"], "line_id": case["line"]}:
        return "scope_error"
    answer = response.get("product_answer") or {}
    field, text = answer.get("field"), answer.get("text") or ""
    if answer and ABSTENTION.search(text):
        return "explicit_abstain"
    if not answer:
        if any(response.get(key) for key in ("intent", "intents", "tasks", "plan", "line_match", "service_help")):
            return "misrouted"
        return "implicit_abstain"
    if field == case["field"] and all(normalized(part) in normalized(text) for part in case["need"]):
        return "correct"
    return "wrong_answer"


def summarize(rows):
    def totals(group):
        buckets = {}
        methods = {}
        for row in group:
            result = row["verdict"]
            buckets[result] = buckets.get(result, 0) + 1
            method = (row["response"].get("product_answer") or {}).get("method", "no_answer")
            methods.setdefault(method, {})
            methods[method][result] = methods[method].get(result, 0) + 1
        ok = sum(
            row["verdict"] == "correct" or
            (row["case"]["group"] == "unsupported" and row["verdict"] in {"explicit_abstain", "implicit_abstain"})
            for row in group
        )
        latencies = [row["ms"] for row in group]
        return {"total": len(group), "acceptable": ok, "by_verdict": buckets, "by_method": methods,
                "median_ms": round(median(latencies), 2),
                "p95_ms": round(quantiles(latencies, n=20, method="inclusive")[18], 2) if len(latencies) > 1 else latencies[0]}

    groups = {name: [row for row in rows if row["case"]["group"] == name]
              for name in ("paraphrase", "unsupported", "control")}
    return {"all": totals(rows), **{name: totals(group) for name, group in groups.items() if group}}


def compare(paths):
    runs = [json.loads(path.read_text(encoding="utf8")) for path in paths]
    first = runs[0]
    for run in runs:
        if not run["complete"] or run["panel_sha256"] != PANEL_SHA256:
            raise ValueError("Every run must complete the frozen evaluation panel.")
        if run["purchased_snapshot_sha256"] != first["purchased_snapshot_sha256"]:
            raise ValueError("Purchased snapshots differ between modes.")
        if [row["case"] for row in run["rows"]] != [row["case"] for row in first["rows"]]:
            raise ValueError("Cases differ between modes.")
    return {
        "panel_sha256": PANEL_SHA256, "purchased_snapshot_sha256": first["purchased_snapshot_sha256"],
        "runs": [{"path": str(path), "origin": run["origin"], "model_status": run["model_status_after"],
                  "summary": run["summary"]} for path, run in zip(paths, runs)],
        "cases": [{"case": rows[0]["case"],
                   "outcomes": [{"verdict": row["verdict"], "answer": row["response"].get("product_answer"),
                                 "ms": row["ms"]} for row in rows]}
                  for rows in zip(*(run["rows"] for run in runs))],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?")
    parser.add_argument("--compare", nargs="+", type=Path, metavar="RUN")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.compare:
        if args.origin or len(args.compare) < 2:
            parser.error("--compare takes two or more run files and no origin.")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        result = compare(args.compare)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
        print(json.dumps(result["runs"], ensure_ascii=False, indent=2))
        return
    if not args.origin:
        parser.error("Supply an origin or --compare.")
    origin = args.origin.rstrip("/")
    parsed = urlparse(origin)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.path:
        parser.error("Use the loopback HTTP origin of the course server.")
    manifest = PANEL.read_bytes()
    assert sha256(manifest).hexdigest() == PANEL_SHA256, "Frozen evaluation panel changed"
    cases = [dict(id=f"P{index:02d}", group=row[0], order=row[1], line=row[2],
                  question=row[3], field=row[4], need=row[5].split("|") if len(row) == 6 else [])
             for index, row in enumerate(csv.reader(StringIO(manifest.decode("utf8")), delimiter="\t"))
             if row and not row[0].startswith("#")]
    token = os.environ.get("SHOPFAQ_EVAL_TOKEN")
    if not token:
        login, _ = call(origin, "/api/store/demo-login", {"account": "demo-01"})
        token = login["token"]
    status_before, _ = call(origin, STATUS_ENDPOINT)
    orders = {}
    for case in cases:
        order = case["order"]
        if order not in orders:
            data, _ = call(origin, f"/api/commerce/after-sales/order-context/{order}", token=token)
            orders[order] = [{key: line.get(key) for key in
                             ("line_id", "product_id", "quantity", "paid_unit_cents", "purchase")}
                             for line in data["lines"]]
    snapshot_digest = sha256(json.dumps(orders, ensure_ascii=False, sort_keys=True).encode("utf8")).hexdigest()
    rows = []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        payload = dict(order_id=case["order"], line_id=case["line"], question=case["question"],
                       multiple=True, line_navigation=True, plan_queries=True, cross_orders=True,
                       explain=True, product_answers=True)
        response, elapsed = call(origin, PRODUCT_ENDPOINT, payload, token)
        rows.append({"case": case, "response": response, "ms": elapsed, "verdict": judge(case, response)})
        output = {"origin": origin, "panel_sha256": PANEL_SHA256, "purchased_snapshot_sha256": snapshot_digest,
                  "model_status_before": status_before, "complete": False, "rows": rows}
        args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf8")
    output.update(model_status_after=call(origin, STATUS_ENDPOINT)[0], complete=True, summary=summarize(rows))
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps({"origin": origin, "purchased_snapshot_sha256": snapshot_digest, **output["summary"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
