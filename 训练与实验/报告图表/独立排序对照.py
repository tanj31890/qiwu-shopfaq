"""CPU comparison of four rankers on the sealed targeted field queries."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
APP = REPO / "商城系统"
WORK = REPO / "训练与实验/深度排序/work"
PANEL = WORK / "v169-targeted-panel"
SMALL_SHA = "354763b9b1357bc9c44f62c6be2276321081ed2567773608c0d0785b61d5a026"


def lexical_tokens(text):
    return re.findall(r"[\u3400-\u9fff]|[a-z0-9]+", text.casefold())


def bm25_scores(query, documents, k1=1.2, b=0.75):
    counts = [Counter(lexical_tokens(text)) for text in documents]
    lengths = [sum(count.values()) for count in counts]
    average_length = sum(lengths) / len(lengths)
    occurrence = Counter(term for count in counts for term in count)
    idf = {
        term: math.log1p((len(counts) - frequency + 0.5) / (frequency + 0.5))
        for term, frequency in occurrence.items()
    }
    query_terms = set(lexical_tokens(query))
    return [
        sum(idf[term] * count[term] * (k1 + 1)
            / (count[term] + k1 * (1 - b + b * length / average_length))
            for term in sorted(query_terms & count.keys()))
        for count, length in zip(counts, lengths, strict=True)
    ]


def candidate_order(scores):
    return sorted(scores, key=lambda field: (-scores[field], field))


def rank_differences(examples, reference):
    differences = []
    for row in examples:
        cpu_scores = row["scores"]["released"]
        cpu_order = candidate_order(cpu_scores)
        gpu_order = reference[row["id"]]["order"]
        if cpu_order != gpu_order:
            inversions = [
                dict(cpu_higher=first, cpu_lower=second, cpu_logit_delta=cpu_scores[first] - cpu_scores[second])
                for i, first in enumerate(cpu_order)
                for second in cpu_order[i + 1:]
                if gpu_order.index(first) > gpu_order.index(second)
            ]
            differences.append(dict(id=row["id"], cpu_order=cpu_order, gpu_order=gpu_order,
                                    inverted_pairs=inversions))
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", default=6, type=int)
    parser.add_argument("--out", default=HERE / "同题排序结果.json", type=Path)
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    sys.path[:0] = [str(WORK / "v169-recovery"), str(APP / "work/v169-model")]
    import torch
    import torch.nn.functional as nnf
    from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer
    import field_suggestions as fs
    from score_models import AXES, engine, masked, render, requested, score_unique_pairs, use_null
    from grade_targeted import PRODUCTS, assessment
    from collect_cpu import expand

    def read(name):
        return json.loads((PANEL / name).read_bytes())

    torch.set_num_threads(args.threads)
    seal = read("seal.json")
    receipt = read("cuda-decisions.json")
    official = assessment(PANEL, PANEL / "cuda-decisions.json")
    published = read("result.json")
    assert official["selected_weight"] == published["selected_weight"] and official["arms"] == published["arms"]
    fields_only = "v160_scope_role"
    public = read("public.json")
    labels = read("labels.json")
    reference = expand(public, receipt)[official["selected_weight"]]
    catalogue = {case["family"]: case["roles"] for case in public}
    assert all(case["roles"] == catalogue[case["family"]] for case in public)
    role_cards, requests, groups = requested(public, catalogue, render, masked, AXES)
    requests = [row for row in requests if row[-1] == fields_only]
    options = SimpleNamespace(device="cpu", length=256)
    engine.use_null = use_null
    left, right, _, sizes = engine.pairs(requests, role_cards, options, None, engine.NULL)
    examples = []
    offset = 0
    seen = {}
    for case, size, (key, fields, _) in zip(public, sizes, groups, strict=True):
        assert case["id"] == key and len(fields) == size
        assert len(set(left[offset:offset + size])) == 1
        query = left[offset]
        candidates = dict(zip(fields, right[offset:offset + size], strict=True))
        offset += size
        gold = labels[key]["target_field"]
        identity = (case["family"], tuple(case["turns"]), tuple(fields))
        if identity in seen:
            previous = seen[identity]
            assert previous["gold"] == gold and previous["candidates"] == candidates
            assert previous["query"] == query and reference[previous["id"]]["order"] == reference[key]["order"]
            previous["variant_ids"].append(key)
            continue
        family = "new_families" if int(case["family"][3:]) > 970 + len(PRODUCTS) else "regression"
        mode = "followup" if key.endswith("-memory") else "direct"
        example = dict(id=key, family=case["family"], group=f"{family}_{mode}",
                       gold=gold, query=query, candidates=candidates, variant_ids=[key], scores={})
        examples.append(example)
        seen[identity] = example
    assert all(row["gold"] in row["candidates"] for row in examples)

    small = APP / "models/bge-small-zh-dialogue"
    assert fs.digest(small / "model.safetensors") == SMALL_SHA
    tokenizer = AutoTokenizer.from_pretrained(small, local_files_only=True)
    encoder = AutoModel.from_pretrained(small, local_files_only=True, use_safetensors=True).eval()
    texts = sorted({text for row in examples for text in [row["query"], *row["candidates"].values()]})
    embeddings = {}
    print("Scoring BM25 and BGE-small", flush=True)
    with torch.inference_mode():
        for start in range(0, len(texts), 16):
            current = texts[start:start + 16]
            inputs = tokenizer(current, padding=True, truncation=True, max_length=512, return_tensors="pt")
            vectors = nnf.normalize(encoder(**inputs).last_hidden_state[:, 0], dim=1)
            embeddings.update(zip(current, vectors, strict=True))
        for row in examples:
            candidates = row["candidates"]
            documents = list(candidates.values())
            query = row["query"]
            row["scores"]["bm25"] = dict(zip(candidates, bm25_scores(query, documents), strict=True))
            row["scores"]["bge_small"] = {
                field: float(embeddings[query] @ embeddings[text]) for field, text in candidates.items()
            }
    del encoder, embeddings

    base = APP / "models/bge-reranker-v2-m3"
    pins = fs.verify_base(base)
    adapter = APP / "work/v169-targeted-panel/selected.pt"
    adapter_sha = fs.digest(adapter)
    assert adapter_sha == published["arms"][published["selected_weight"]]
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    source_rows = dict(zip((case["id"] for case in public), requests, strict=True))
    unique_requests = [source_rows[row["id"]] for row in examples]
    for arm in ("frozen_reranker", "released"):
        print(f"Scoring {arm}", flush=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            base, local_files_only=True, num_labels=1, use_safetensors=True)
        if arm == "released":
            model = fs.attach_adapter(model, pins, adapter)
        outputs = score_unique_pairs(model, unique_requests, role_cards, tokenizer, options)
        for row, (values, _, _) in zip(examples, outputs, strict=True):
            row["scores"][arm] = dict(zip(row["candidates"], values, strict=True))
        del model

    for row in examples:
        row["ranks"] = {
            arm: candidate_order(scores).index(row["gold"]) + 1 for arm, scores in row["scores"].items()
        }
    summary = {}
    official_summary = {}
    for group, section in official["sections"].items():
        rows = [row for row in examples if row["group"] == group]
        summary[group] = {}
        for arm in examples[0]["scores"]:
            ranks = [row["ranks"][arm] for row in rows]
            summary[group][arm] = dict(n=len(rows), top1=ranks.count(1),
                                       top2=sum(rank <= 2 for rank in ranks),
                                       mrr=sum(1 / rank for rank in ranks) / len(ranks))
        selected = official["selected_weight"]
        expected = published["sections"][group][selected]
        assert all(expected[key] == section[selected][key] for key in ("fields", "field_top1", "field_top2"))
        measured = summary[group]["released"]
        assert measured["n"] == expected["fields"]
        official_summary[group] = dict(n=expected["fields"], top1=expected["field_top1"],
                                       top2=expected["field_top2"])
    differences = rank_differences(examples, reference)
    args.out.write_text(json.dumps(
        dict(rows=examples, summary=summary, seal=seal, adapter_sha256=adapter_sha,
             bge_small_sha256=SMALL_SHA, cross_encoder_sha256=pins,
             official_rank_differences=differences, official_summary=official_summary,
             raw_panel_cases=len(public),
             tie_break="descending score, then ascending Unicode field name",
             bm25=dict(k1=1.2, b=0.75, tokenization="Han characters and ASCII alphanumeric runs",
                       corpus="three offered field descriptions for each query"),
             bge_small=dict(pooling="L2-normalized CLS", scoring="cosine", query_prefix="")),
        ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(summary), flush=True)
    print(f"Released CPU order mismatches vs sealed GPU decisions: {differences}", flush=True)


if __name__ == "__main__":
    main()


