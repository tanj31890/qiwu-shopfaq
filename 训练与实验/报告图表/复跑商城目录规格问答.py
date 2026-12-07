"""Retest one sourced specification per eligible category in the released retail catalogue."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unicodedata import normalize

HERE = Path(__file__).resolve().parent
RUNTIME = "work/v169-runtime"
SOURCES = tuple(f"{RUNTIME}/{name}" for name in (
    "retail-products.json", "retail-zh.json", "retail-copy-zh.json", "store_catalogue.py"))
SEED = "catalogue-specs-v1"


def load(path):
    spec = spec_from_file_location(path.stem, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def key(*parts):
    return sha256("|".join((SEED, *parts)).encode("utf8")).hexdigest()


def panel(replay, evaluation):
    sys.path.insert(0, str(replay.APP / RUNTIME))
    sys.path.insert(0, str(replay.APP / "work/v169-recovery"))
    from product_console import public_value
    from store_catalogue import sourced_documents, sourced_products

    old, _ = evaluation.load_cases()
    old_groups = {product["product"] for product in old.values()}
    raw_products = {item["id"]: item for item in sourced_products()}
    projections = defaultdict(list)
    counts = Counter()
    local_categories = Counter()
    for document in sourced_documents(public_value):
        store = document["store"]
        category, sku, product_id = document["category"], document["id"], store["group"]
        local_categories[category] += 1
        if sku in old or product_id in old_groups:
            counts["original_panel_product"] += 1
            continue
        if not store["available"] or store["stock"] < 1:
            counts["not_available"] += 1
            continue
        item = raw_products[product_id]
        variant = next(entry for entry in item["variants"] if entry["id"] == sku)
        facts = {**variant["attributes"], **item.get("facts", {}), **variant.get("facts", {})}
        candidates = [(field, value) for field, value in facts.items()
                      if field not in {"品牌", "品牌货号", "面额"}
                      and isinstance(value, str) and 0 < len(value.strip()) <= 80
                      and document["fields"].get(field) == public_value(value)]
        if not candidates:
            counts["no_supported_field"] += 1
            continue
        field, value = min(candidates, key=lambda row: key(sku, row[0]))
        sources = [("variant.facts", variant.get("facts", {})),
                   ("product.facts", item.get("facts", {})),
                   ("variant.attributes", variant["attributes"])]
        origin = next(name for name, values in sources if values.get(field) == value)
        product = dict(product=product_id, sku=sku, edition=document["condition"], category=category,
                       brand=store["brand"], name=store["name"], source_url=store["source_url"],
                       fields=document["fields"])
        projections[(category, product_id)].append((product, field, value, origin))
    strata = defaultdict(list)
    for (category, product_id), candidates in projections.items():
        strata[category].append(min(candidates, key=lambda row: key(row[0]["sku"])))
    for category, rows in strata.items():
        rows.sort(key=lambda row: key(category, row[0]["product"]))
    available = {category: len(rows) for category, rows in strata.items()}
    size = len(available)
    if size < 100:
        raise RuntimeError("Catalogue has fewer than 100 eligible product categories")
    selected = [strata[category][0] for category in sorted(strata, key=key)]
    cases, products = [], {}
    for product, field, value, origin in selected:
        sku = product["sku"]
        question = f"麻烦帮我看一下这件商品的规格，{field}具体写的是什么？"
        typed = product["fields"][field]
        unit = typed.get("display_unit") or typed["unit"]
        displayed = str(typed["value"]) + {"code": "", "mm": "毫米", "cm": "厘米"}.get(unit, unit)
        cases.append(dict(id=f"C{len(cases)+1:03}", group="paraphrase", order=product["product"],
                          line=sku, product=product["name"], question=question, field=field,
                          need=[displayed], raw_value=value, category=product["category"], brand=product["brand"],
                          source_url=product["source_url"], source_field_path=origin))
        products[sku] = product
    if len(products) != size or len({case["order"] for case in cases}) != size:
        raise RuntimeError("Panel contains duplicate products")
    audit = dict(rule_version=SEED, rule="one SKU and one published field per eligible retail category",
                 excluded_original_skus=sorted(old),
                 excluded_original_product_ids=sorted(old_groups), excluded_sku_counts=dict(counts),
                 catalogue_skus_by_category=dict(local_categories), eligible_products_by_category=available,
                 selected_by_category=dict(Counter(case["category"] for case in cases)))
    return products, cases, audit


def normalized(value):
    return "".join(normalize("NFKC", value).split()).casefold()


def score(row):
    case = row["case"]
    answer = row["response"].get("product_answer") or {}
    method = answer.get("method")
    # Match the complete value as emitted by the component, preventing e.g. 6 matching 16.
    expected = normalized(f"{case['field']}是{case['need'][0]}。")
    rendered = normalized(answer.get("text") or "")
    exact = answer.get("field") == case["field"] and (
        rendered.endswith(expected) or (case["field"] == "标签适用年龄"
        and normalized(f"包装标注适合{case['need'][0]}，") in rendered))
    verdict = ("correct" if exact and method in {"direct", "model"} else
               "clarified" if method == "clarify" else "no_answer" if not answer else "wrong")
    return dict(verdict=verdict, answer=answer, elapsed_ms=row["ms"], release_rubric=row["verdict"])


def scoring_audit(rows, arms):
    release_verdicts = dict(correct="correct", clarified="explicit_abstain",
                            wrong="wrong_answer", no_answer="implicit_abstain")
    return dict(rule="Exact target field and full normalized rendered value in a factual answer",
                matching_field_without_strict_match={
                    arm: [row["case"]["id"] for row in rows
                          if row[arm]["answer"].get("field") == row["case"]["field"]
                          and row[arm]["verdict"] != "correct"] for arm in arms},
                disagreements_with_release_rubric={
                    arm: [row["case"]["id"] for row in rows
                          if release_verdicts[row[arm]["verdict"]] != row[arm]["release_rubric"]]
                    for arm in arms})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "商城目录规格问答配对.json")
    parser.add_argument("--arm", choices=("base", "tuned"), help=argparse.SUPPRESS)
    parser.add_argument("--threads", type=int, default=3)
    args = parser.parse_args()
    replay = load(HERE / "复跑成交问答.py")
    evaluation = load(replay.CHECKS / "purchased-model-generalization.py")
    products, cases, audit = panel(replay, evaluation)
    panel_hash = evaluation.digest(cases)
    if args.arm:
        import torch
        torch.set_num_threads(args.threads)
        torch.set_num_interop_threads(1)
        with TemporaryDirectory(prefix="shopfaq-catalogue-arm-") as state:
            if os.name == "nt":
                os.environ["LOCALAPPDATA"] = str(Path(state) / "profile")
            evaluation.PANEL_SHA256 = panel_hash
            evaluation.evaluate(argparse.Namespace(release=replay.APP, model_base=None, output=args.output,
                                catalogue_only=False, ablate_adapter=args.arm == "base"),
                                Path(state), products, cases)
        return
    comparison = replay.comparison_runner()
    pins = {**replay.source_fingerprints(comparison),
            **{name: replay.digest(replay.APP / name) for name in
               (*SOURCES, "work/v169-recovery/product_console.py")}}
    receipt = replay.read(replay.RECEIPT)
    adapter = receipt["arms"][receipt["selected_weight"]]
    if pins["work/v169-targeted-panel/selected.pt"] != adapter:
        raise RuntimeError("Adapter differs from release receipt")
    env = {name: value for name, value in os.environ.items() if not name.startswith("SHOPFAQ_")}
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1",
               OMP_NUM_THREADS=str(args.threads), MKL_NUM_THREADS=str(args.threads),
               TOKENIZERS_PARALLELISM="false")
    runs = {}
    with TemporaryDirectory(prefix="shopfaq-catalogue-paired-") as state:
        for arm in replay.ARMS:
            path = Path(state) / f"{arm}.json"
            print(f"{arm}: {len(cases)} questions / {len(audit['selected_by_category'])} categories",
                  flush=True)
            subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                            "--arm", arm, "--threads", str(args.threads), "--output", str(path)],
                           check=True, env=env)
            run = replay.read(path)
            status = run["model_status_before"]
            if (not run["complete"] or not comparison.matches(status, arm)
                    or status != run["model_status_after"] or status["model"] != "BAAI/bge-reranker-v2-m3"
                    or run["panel_sha256"] != panel_hash
                    or run["purchased_snapshot_sha256"] != evaluation.digest(products)
                    or run["product_reply_sha256"] != pins["work/v169-recovery/purchased_answers.py"]
                    or [row["case"] for row in run["rows"]] != cases):
                raise RuntimeError(f"Unexpected source, model or question sequence: {arm}")
            runs[arm] = run
    if any(replay.digest(replay.APP / name) != digest for name, digest in pins.items()):
        raise RuntimeError("Inputs changed during measurement")
    rows = [dict(case=case, **{arm: score(runs[arm]["rows"][index]) for arm in replay.ARMS})
            for index, case in enumerate(cases)]
    counts = {arm: dict(Counter(row[arm]["verdict"] for row in rows)) for arm in replay.ARMS}
    result = dict(complete=True, device="cpu", torch_threads=args.threads,
                  transport="selected_product_reply_component", panel_sha256=panel_hash,
                  snapshot_sha256=evaluation.digest(products), source_sha256=pins,
                  base_sha256=replay.read(replay.MODEL_FILES)["files"], adapter_sha256=adapter,
                  audit=audit, total_cases=len(cases), summary=counts,
                  scoring_audit=scoring_audit(rows, replay.ARMS),
                  model_status={arm: run["model_status_before"] for arm, run in runs.items()},
                  products=products, rows=rows)
    replay.save(args.output, result)
    print(counts)


if __name__ == "__main__":
    main()
