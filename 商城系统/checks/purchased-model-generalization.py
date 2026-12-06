"""Score held-out storefront products through the purchased-item answer component."""

import argparse
import csv
from hashlib import file_digest, sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter, sleep


HERE = Path(__file__).resolve().parent
PANEL = HERE / "purchased-model-generalization-panel.tsv"
PANEL_SHA256 = "1373754479ae717e768cd01f81f2ef9cd064e12434b309d3099200184b9365e8"


class CatalogueProjection:
    """Expose the same product lookup interface as the commerce catalogue."""

    def __init__(self, products):
        self.products = products

    def get_product(self, product_id):
        return self.products[product_id]


def load_helper(name):
    spec = spec_from_file_location(name.replace("-", "_"), HERE / (name + ".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf8")).hexdigest()


def load_cases():
    frozen = PANEL.read_bytes()
    if sha256(frozen).hexdigest() != PANEL_SHA256:
        raise RuntimeError("Frozen generalization panel changed")
    products = {}
    cases = []
    for line in frozen.decode("utf8").splitlines():
        if line.startswith("# product\t"):
            product = json.loads(line.split("\t", 1)[1])
            products[product["sku"]] = product
        elif line and not line.startswith("#"):
            group, product, sku, question, field, need = next(csv.reader([line], delimiter="\t"))
            item = products[sku]
            assert item["product"] == product and item["source_url"] and sku.startswith("RETAIL-")
            assert field == "-" or field in item["fields"]
            cases.append(dict(id=f"G{len(cases)+1:02d}", group=group, order=product, line=sku,
                              question=question, field=field, need=need.split("|") if need else [],
                              product=item["name"], category=item["category"], brand=item["brand"]))
    assert len(products) == len({item["category"] for item in products.values()}) == 10
    assert sum(case["group"] == "paraphrase" for case in cases) == 20
    assert sum(case["group"] == "unsupported" for case in cases) == 10
    return products, cases


def evaluate(args, state, products, cases):
    work = args.release.resolve() / "work"
    sys.path[:0] = [str(work / directory) for directory in
                    ("v169-recovery", "v169-model", "v169-runtime", "v168-runtime", "v167-runtime")]
    for name in tuple(os.environ):
        if name.startswith("SHOPFAQ_"):
            os.environ.pop(name)
    os.environ.update(HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1")
    import bind_checkpoint
    from field_ranking_cache import shared_model
    from purchased_answers import product_reply

    if not args.catalogue_only:
        base = args.model_base or args.release / "models" / "bge-reranker-v2-m3"
        os.environ.update(bind_checkpoint.binding(work, state, base, work / "v169-targeted-panel/selected.pt"))
    if args.ablate_adapter:
        os.environ["SHOPFAQ_ABLATE_FIELD_ADAPTER"] = "1"
    shared_model.prepare()
    until = monotonic() + 180
    status = shared_model.status()
    while not args.catalogue_only and status["enabled"] and not status["ready"] and monotonic() < until:
        sleep(0.25)
        status = shared_model.status()
    expected_model = not args.catalogue_only
    if status["enabled"] is not expected_model or status["ready"] is not expected_model:
        raise RuntimeError(f"Expected model mode unavailable: {status}")
    if bool(status.get("adapter_ablated")) is not args.ablate_adapter:
        raise RuntimeError(f"Adapter mode differs from requested mode: {status}")

    impact = load_helper("purchased-model-impact")
    coverage = load_helper("purchased-model-coverage")
    def judge(case, response):
        return coverage.coverage_verdict(impact.judge, case, response)

    coverage.check_rubric(judge)
    catalogue = CatalogueProjection(products)
    rows = []
    with (work / "v169-recovery/purchased_answers.py").open("rb") as file:
        source_hash = file_digest(file, "sha256").hexdigest()
    result = dict(panel_sha256=PANEL_SHA256, purchased_snapshot_sha256=digest(products),
                  product_reply_sha256=source_hash, transport="purchased_product_reply_component",
                  source="frozen released storefront catalogue variant records",
                  model_status_before=status, complete=False, rows=rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        product = catalogue.get_product(case["line"])
        line = dict(product_id=case["line"], quantity=1,
                    purchase=dict(edition=product["edition"], category=product["category"], unit="件",
                                  catalogue_reference=dict(source=product["source_url"]),
                                  fields=product["fields"]))
        start = perf_counter()
        response = product_reply(catalogue, line, case["question"])
        elapsed = round((perf_counter() - start) * 1000, 2)
        if response.get("product_model_preparing"):
            raise RuntimeError("Model became unavailable after warm-up")
        # The component takes the selected line as input; the HTTP service adds scope.
        response = dict(response, scope=dict(order_id=case["order"], line_id=case["line"]))
        rows.append(dict(case=case, response=response, ms=elapsed, verdict=judge(case, response)))
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    after = shared_model.status()
    if after != status:
        raise RuntimeError(f"Model state changed during the panel: {status} -> {after}")
    result.update(complete=True, model_status_after=after, summary=impact.summarize(rows))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=HERE.parent)
    parser.add_argument("--model-base", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--catalogue-only", action="store_true")
    modes.add_argument("--ablate-adapter", action="store_true")
    args = parser.parse_args()
    products, cases = load_cases()
    with TemporaryDirectory(prefix="shopfaq-heldout-model-") as state:
        evaluate(args, Path(state), products, cases)


if __name__ == "__main__":
    main()
