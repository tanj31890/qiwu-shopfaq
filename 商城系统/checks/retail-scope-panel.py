import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen


def ask(origin, item, product):
    label, sku, question, target = item
    if target is not None:
        assert target in product["details"], (label, target, product["details"])
    payload = {"sku": sku, "quantity": 1, "question": question, "history": [], "catalogue_context": None}
    request = Request(origin + "/api/store/consult", json.dumps(payload).encode(), {"Content-Type": "application/json"})
    for _ in range(75):
        with urlopen(request, timeout=90) as response:
            answer = json.load(response)
        if not answer.get("model_preparing"):
            break
        time.sleep(1)
    assert not answer.get("model_preparing"), label
    return grade(dict(label=label, sku=sku, question=question, target=target, answer=answer))


def grade(row):
    answer, target = row["answer"], row["target"]
    top = next(iter(answer.get("recommendation", {}).get("fields", [])), None)
    unsupported = any(answer.get(key) for key in ("after_sales", "buying", "calculation", "offer_switch", "stock_options"))
    # The full catalogue remains browsable even when no field can answer the question.
    return dict(row, top=top, passed=(top == target) if target else (top is None and not unsupported))


def main():
    parser = argparse.ArgumentParser(description="Replay the preregistered retail catalogue panel.")
    parser.add_argument("origin")
    parser.add_argument("output", type=Path)
    parser.add_argument("--transfer", action="store_true")
    parser.add_argument("--require-pass", action="store_true")
    args = parser.parse_args()
    name, digest = ("retail-scope-transfer.json", "ba755891454fc2e15fbbbc6998ca44bf86e6db2e3b807bb0020b5938d6650198") if args.transfer else (
        "retail-scope-panel.json", "e1d356a20d08c9963cb9678495cce34bcb3653b00047a6a3d69656828f724c01")
    raw = Path(__file__).with_name(name).read_bytes()
    assert sha256(raw).hexdigest() == digest
    cases = json.loads(raw)
    with urlopen(args.origin + "/api/store/catalogue", timeout=15) as response:
        variants = {v["id"]: v for product in json.load(response)["products"] for v in product["variants"]}
    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(lambda item: ask(args.origin, item, variants[item[1]]), cases))
    for row in rows:
        print(row["label"], row["passed"], row["top"], row["answer"]["mode"], flush=True)
    for kind in (True, False):
        items = [r for r in rows if bool(r["target"]) == kind]
        print("known" if kind else "unavailable", sum(bool(r["passed"]) for r in items), "/", len(items), flush=True)
    args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    if args.require_pass:
        assert all(row["passed"] for row in rows), [row["label"] for row in rows if not row["passed"]]


if __name__ == "__main__":
    main()
