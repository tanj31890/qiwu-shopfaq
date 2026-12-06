"""Run an independent purchased-item transfer panel as the second example customer."""

import argparse
import csv
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
PANEL = HERE / "purchased-model-transfer-panel.tsv"
PANEL_SHA256 = "8893cd1a5b88450a5a8e8a6961ffa79ecef70efa3fd15bc2e4d59b808a5203bd"
LINES = {
    ("CO-1102", "L2"): "SKU205", ("CO-1102", "L3"): "SKU202",
    ("CO-1104", "L1"): "SKU208", ("CO-1104", "L2"): "SKU209",
    ("CO-1106", "L1"): "SKU213", ("CO-1106", "L2"): "SKU214",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    parsed = urlparse(origin)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.path:
        parser.error("Use the loopback HTTP origin of the course server.")

    spec = spec_from_file_location("purchased_model_impact", HERE / "purchased-model-impact.py")
    shared = module_from_spec(spec)
    spec.loader.exec_module(shared)
    frozen = PANEL.read_bytes()
    if sha256(frozen).hexdigest() != PANEL_SHA256:
        raise RuntimeError("Frozen transfer panel changed")
    cases = [
        dict(id=f"T{index:02d}", group=row[0], order=row[1], line=row[2], question=row[3],
             field=row[4], need=row[5].split("|") if len(row) == 6 else [])
        for index, row in enumerate(csv.reader(StringIO(frozen.decode("utf8")), delimiter="\t"))
        if row and not row[0].startswith("#")
    ]

    login, _ = shared.call(origin, "/api/store/demo-login", {"account": "demo-02"})
    token = login["token"]
    context = "/api/commerce/after-sales/order-context/"
    try:
        shared.call(origin, context + "CO-1101", token=token)
    except HTTPError as error:
        if error.code != 404:
            raise
    else:
        raise RuntimeError("Second example customer can read the first customer's order")
    snapshot = {}
    selected = {}
    for order in sorted({case["order"] for case in cases}):
        data, _ = shared.call(origin, context + order, token=token)
        snapshot[order] = [{key: line.get(key) for key in
                            ("line_id", "product_id", "quantity", "paid_unit_cents", "purchase")}
                           for line in data["lines"]]
        selected.update({(order, line["line_id"]): line for line in snapshot[order]})
    for key, product in LINES.items():
        if selected[key]["product_id"] != product:
            raise RuntimeError(f"Unexpected purchased product at {key}: {selected[key]['product_id']}")
    for case in cases:
        purchase = selected[(case["order"], case["line"])]["purchase"]
        if case["field"] != "-" and case["field"] not in purchase.get("fields", {}):
            raise RuntimeError(f"{case['id']} expected field absent from purchased snapshot")

    snapshot_digest = sha256(json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode("utf8")).hexdigest()
    status_before, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    rows = []
    result = dict(origin=origin, demo_account="demo-02", access_isolation_verified=True,
                  panel_sha256=PANEL_SHA256, purchased_snapshot_sha256=snapshot_digest,
                  model_status_before=status_before, rows=rows, complete=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        payload = dict(order_id=case["order"], line_id=case["line"], question=case["question"],
                       multiple=True, line_navigation=True, plan_queries=True, cross_orders=True,
                       explain=True, product_answers=True)
        response, elapsed = shared.call(origin, shared.PRODUCT_ENDPOINT, payload, token)
        rows.append(dict(case=case, response=response, ms=elapsed, verdict=shared.judge(case, response)))
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    result.update(complete=True, model_status_after=shared.call(origin, shared.STATUS_ENDPOINT)[0],
                  summary=shared.summarize(rows))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(dict(purchased_snapshot_sha256=snapshot_digest, **result["summary"]),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
