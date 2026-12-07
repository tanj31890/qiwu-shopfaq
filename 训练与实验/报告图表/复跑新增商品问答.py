"""Replay 26 frozen purchased-product questions with the released answer component."""

import argparse
from collections import Counter
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unicodedata import normalize


HERE = Path(__file__).resolve().parent
PANEL = HERE / "新增商品问答面板.tsv"
PANEL_SHA256 = "7c2680ad35cef92500b59dc7ac990f49e472c600403d439ec6c4ed9451967fd1"


def import_from(path):
    spec = spec_from_file_location(path.stem, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def wording(question):
    return re.sub(r"[\W_]+", "", normalize("NFKC", question).casefold())


def answer_states_missing(impact, answer):
    statements = re.split(r"[。！？；\n]", answer or "")
    return any(impact.ABSTENTION.search(statement)
               and not re.search(r"无法确认.{0,12}(?:哪项|什么规格|哪个字段|哪一项)", statement)
               for statement in statements)


def questioned(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "question" and isinstance(item, str):
                yield item
            if key == "query" and isinstance(item, str):
                yield from re.split(r"[。；]|刚才问的是：|帮我记的是：", item)
            yield from questioned(item)
    elif isinstance(value, list):
        for item in value:
            yield from questioned(item)


def load_cases(replay, generalization, exclude):
    if replay.digest(PANEL) != PANEL_SHA256:
        raise RuntimeError("Frozen supplementary panel changed")
    products, prior = generalization.load_cases()
    used_fields = {(case["line"], case["field"]) for case in prior}
    references = [HERE / "端到端同题结果.json", HERE / "同题排序结果.json", *exclude]
    seen = {wording(question) for path in references for question in questioned(replay.read(path))}
    seen.update(wording(case["question"]) for case in prior)
    released = replay.read(replay.RELEASE_RESULTS)
    additional = [row["case"]["question"] for panel in ("runs", "transfer")
                  for row in released[panel]["tuned"]["rows"]]
    if len(additional) != 64:
        raise RuntimeError("Missing questions in the complementary released panels")
    seen.update(map(wording, additional))
    by_brand = {product["brand"]: product for product in products.values()}
    cases = []
    for line in PANEL.read_text(encoding="utf8").splitlines():
        if not line or line.startswith("#"):
            continue
        case_id, brand, group, question, field, missing = line.split("\t")
        product = by_brand[brand]
        if wording(question) in seen or case_id != f"N{len(cases) + 1:02d}":
            raise RuntimeError(f"Duplicate wording or out-of-order case: {case_id}")
        seen.add(wording(question))
        if group == "paraphrase" and not missing and (product["sku"], field) not in used_fields:
            need = [str(product["fields"][field]["value"])]
        elif group == "unsupported" and field == "-" and missing and missing not in product["fields"]:
            need = []
        else:
            raise RuntimeError(f"Invalid field or evidence group: {case_id}")
        cases.append(dict(id=case_id, group=group, order=product["product"], line=product["sku"],
                          question=question, field=field, need=need, missing_detail=missing or None,
                          product=product["name"], category=product["category"], brand=brand,
                          source_url=product["source_url"]))
    if (set(Counter(case["line"] for case in cases).values()) != {2, 3}
            or len({case["line"] for case in cases}) != 10
            or Counter(case["group"] for case in cases) != {"paraphrase": 16, "unsupported": 10}):
        raise RuntimeError("Unexpected supplementary panel composition")
    return products, cases


def explicit_field_cases(generalization, omit_product_name=False):
    """Exhaustive labelled-field lookup on the ten purchased SKU snapshots."""
    products, _ = generalization.load_cases()
    cases = []
    for sku, product in sorted(products.items()):
        for field, evidence in sorted(product["fields"].items()):
            question = f"帮我看一下{product['name']}的说明，{field}具体写的是什么？"
            if omit_product_name:
                question = f"帮我看一下这件商品的说明，{field}具体写的是什么？"
            cases.append(dict(id=f"F{len(cases)+1:03d}", group="paraphrase",
                              order=product["product"], line=sku, question=question,
                              field=field, need=[str(evidence["value"])], missing_detail=None,
                              product=product["name"], category=product["category"],
                              brand=product["brand"], source_url=product["source_url"]))
    return products, cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "新增商品问答结果.json")
    parser.add_argument("--exclude", type=Path, action="append", default=[])
    parser.add_argument("--arm", choices=("base", "tuned"), help=argparse.SUPPRESS)
    parser.add_argument("--explicit-fields", action="store_true", help="Evaluate every named specification in the frozen SKU snapshots")
    parser.add_argument("--omit-product-name", action="store_true",
                        help="In the selected-item context, replace the SKU name with 这件商品")
    args = parser.parse_args()
    if args.omit_product_name and not args.explicit_fields:
        parser.error("--omit-product-name requires --explicit-fields")
    if args.explicit_fields and args.output == HERE / "新增商品问答结果.json":
        args.output = HERE / ("选中商品全字段复测.json" if args.omit_product_name else "全字段核查结果.json")
    replay = import_from(HERE / "复跑成交问答.py")
    generalization = import_from(replay.CHECKS / "purchased-model-generalization.py")
    products, cases = (explicit_field_cases(generalization, args.omit_product_name) if args.explicit_fields else
                       load_cases(replay, generalization, args.exclude))
    panel_hash = generalization.digest(cases) if args.explicit_fields else PANEL_SHA256
    comparison = replay.comparison_runner()
    if args.arm:
        import torch

        torch.set_num_threads(3)
        torch.set_num_interop_threads(1)
        with TemporaryDirectory(prefix="shopfaq-supplement-arm-") as state:
            if os.name == "nt":
                os.environ["LOCALAPPDATA"] = str(Path(state) / "profile")
            generalization.PANEL_SHA256 = panel_hash
            generalization.evaluate(argparse.Namespace(
                release=replay.APP, model_base=None, output=args.output,
                catalogue_only=False, ablate_adapter=args.arm == "base"), Path(state), products, cases)
        return

    pins = replay.source_fingerprints(comparison)
    commit = replay.checkout_commit()
    receipt = replay.read(replay.RECEIPT)
    adapter_hash = receipt["arms"][receipt["selected_weight"]]
    if pins["work/v169-targeted-panel/selected.pt"] != adapter_hash:
        raise RuntimeError("Adapter file differs from the release receipt")
    runs = {}
    env = {key: value for key, value in os.environ.items() if not key.startswith("SHOPFAQ_")}
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1",
               OMP_NUM_THREADS="3", MKL_NUM_THREADS="3", TOKENIZERS_PARALLELISM="false")
    exclusion_args = [arg for path in args.exclude for arg in ("--exclude", str(path.resolve()))]
    if args.explicit_fields:
        exclusion_args.append("--explicit-fields")
    if args.omit_product_name:
        exclusion_args.append("--omit-product-name")
    with TemporaryDirectory(prefix="shopfaq-supplement-paired-") as temporary:
        for arm in replay.ARMS:
            raw = Path(temporary) / f"{arm}.json"
            print(f"Starting {len(cases)} supplementary questions: {arm}", flush=True)
            subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                            "--arm", arm, "--output", str(raw), *exclusion_args], check=True, env=env)
            run = replay.read(raw)
            status = run["model_status_before"]
            if (not run["complete"] or not comparison.matches(status, arm)
                    or status != run["model_status_after"] or status["model"] != "BAAI/bge-reranker-v2-m3"
                    or run["panel_sha256"] != panel_hash
                    or run["purchased_snapshot_sha256"] != generalization.digest(products)
                    or run["product_reply_sha256"] != pins["work/v169-recovery/purchased_answers.py"]
                    or [row["case"] for row in run["rows"]] != cases):
                raise RuntimeError(f"Unexpected model, snapshot or case sequence: {arm}")
            runs[arm] = run
    if (pins != replay.source_fingerprints(comparison) or commit != replay.checkout_commit()
            or replay.digest(PANEL) != PANEL_SHA256):
        raise RuntimeError("Inputs changed during the comparison")
    impact = generalization.load_helper("purchased-model-impact")
    rows = []
    for index, case in enumerate(cases):
        pair = dict(case=case)
        for arm, run in runs.items():
            row = run["rows"][index]
            answer = row["response"].get("product_answer") or {}
            pair[arm] = dict(**replay.scored(row), answer=answer.get("text"),
                             states_missing=answer_states_missing(impact, answer.get("text")))
        rows.append(pair)
    result = dict(complete=True, device="cpu", torch_threads=3, checkout_commit=commit,
                  transport="purchased_product_reply_component", panel_sha256=panel_hash,
                  purchased_snapshot_sha256=generalization.digest(products), source_sha256=pins,
                  base_sha256=replay.read(replay.MODEL_FILES)["files"], adapter_sha256=adapter_hash,
                  arms={arm: {key: run[key] for key in ("model_status_before", "model_status_after", "summary")}
                        for arm, run in runs.items()}, rows=rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    replay.save(args.output, result)


if __name__ == "__main__":
    main()
