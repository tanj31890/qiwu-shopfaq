"""Re-evaluate fixed course field panels on the deployed BGE and LoRA checkpoints."""
import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
import math
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unicodedata

HERE = Path(__file__).resolve().parent
SOURCES = (
    "v169-advantage-panel", "v169-unseen-panel", "v169-targeted-panel", "v169-posttrain",
    "v169-alias-panel", "v169-memory-panel", "v160-independent", "v163-data", "v164-data", "v165-data",
    "v166-training/calibration", "v165-training/companion",
)
ARMS = ("bm25", "bge_small", "frozen_reranker", "released")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    with path.open(encoding="utf8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def norm(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def grams(text):
    return set(zip(text, text[1:]))


def training_index(rank):
    paths = sorted(rank.WORK.rglob("train.jsonl"))
    for directory in sorted(rank.WORK.parent.glob("107*")):
        paths.extend(sorted(directory.rglob("train*.jsonl")))
    indexed = {}
    pins = {}
    for path in paths:
        name = path.relative_to(rank.WORK.parent).as_posix()
        rows = lines(path)
        pins[name] = dict(rows=len(rows), sha256=digest(path))
        for row in rows:
            turns = row.get("turns") or []
            last = next((turn for turn in reversed(turns) if isinstance(turn, str)), "")
            for value in (last, re.sub(r"^选择顾客所指的规格字段[。！：:]?", "", row.get("focus", ""))):
                value = norm(value)
                if value:
                    indexed.setdefault(value, name)
    by_gram = defaultdict(set)
    for text in indexed:
        if len(text) >= 10:
            for gram in grams(text):
                by_gram[gram].add(text)
    return indexed, by_gram, pins


def training_match(text, indexed, by_gram):
    if text in indexed:
        return dict(reason="training_exact_final_turn", training_source=indexed[text], training_normalized_text=text)
    if len(text) < 10:
        return None
    query_grams = grams(text)
    counts = Counter(value for gram in query_grams for value in by_gram.get(gram, ()))
    for other, overlap in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        if overlap < 0.72 * len(query_grams) or min(len(text), len(other)) / max(len(text), len(other)) < 0.88:
            continue
        ratio = SequenceMatcher(None, text, other, autojunk=False).ratio()
        if ratio >= 0.92:
            return dict(reason="training_near_final_turn", training_source=indexed[other],
                        training_normalized_text=other, similarity=ratio)
    return None


def source_rows(folder):
    catalogue = {}
    if (folder / "public.json").exists():
        files = ["public.json", "labels.json"]
        items = read(folder / files[0])
        labels = read(folder / files[1])
    else:
        files = ["cases.jsonl"]
        items = lines(folder / files[0])
        labels = {item["id"]: item for item in items}
        if (folder / "labels.jsonl").is_file():
            files.append("labels.jsonl")
            labels = {item["id"]: item for item in lines(folder / files[-1])}
        if (folder / "catalogue.json").is_file():
            files.append("catalogue.json")
            catalogue = read(folder / files[-1])
    if {item["id"] for item in items} != labels.keys():
        raise ValueError(f"Unmatched labels in {folder}")
    pins = {name: digest(folder / name) for name in files}
    seal = folder / "seal.json"
    if seal.is_file():
        raw_seal = read(seal)
        claims = raw_seal.get("files_sha256", raw_seal.get("files", raw_seal))
        verified = []
        for name, value in pins.items():
            if isinstance(claims, dict) and name in claims:
                if claims[name] != value:
                    raise ValueError(f"Seal mismatch: {folder / name}")
                verified.append(name)
    else:
        verified = []
    return items, labels, catalogue, pins, verified


def prepare(rank):
    indexed, by_gram, train_pins = training_index(rank)
    panels, records, items = {}, [], []
    seen = {}
    for source in SOURCES:
        folder = rank.WORK / source
        source_items, labels, catalogue, pins, verified = source_rows(folder)
        panel = panels[source] = dict(input_count=len(source_items), input_sha256=pins,
                                      verified_seal_files=verified, excluded=[], included_ids=[])
        for item in source_items:
            case_id = item["id"]
            label = labels[case_id]
            gold = label["target_field"]
            evidence = (label["supporting_card_ids"] if "supporting_card_ids" in label
                        else label["evidence_by_field"].get(gold, []))
            roles = item.get("roles") or catalogue.get(item["family"], {})
            excluded = dict(id=case_id, family=item["family"], gold=gold)
            if gold not in item["fields"]:
                excluded["reason"] = "no_gold_field"
            elif not evidence:
                excluded["reason"] = "missing_gold_evidence"
            elif not set(evidence) <= item["menu"].keys():
                raise ValueError(f"Gold evidence outside menu: {source}/{case_id}")
            elif item.get("split") in {"train", "fit"}:
                excluded["reason"] = "source_training_split"
            elif len(item["fields"]) < 2 or set(roles) != set(item["fields"]):
                excluded["reason"] = "candidate_roles_unavailable"
            else:
                final_turn = item["turns"][-1]
                question = norm(final_turn)
                names = sorted(item["fields"], key=lambda field: (-len(field), field))
                pattern = "|".join(re.escape(name) for name in names)
                masked_question = norm(re.sub(pattern, "【规格】", final_turn))
                identity = (question, tuple(sorted(map(norm, item["fields"]))))
                if identity in seen:
                    excluded.update(reason="duplicate_question_and_candidate_labels", duplicate_of=seen[identity])
                elif match := (training_match(question, indexed, by_gram)
                               or (training_match(masked_question, indexed, by_gram)
                                   if masked_question != question else None)):
                    excluded.update(match)
                else:
                    opaque = f"{source}/{case_id}"
                    seen[identity] = opaque
                    panel["included_ids"].append(opaque)
                    records.append(dict(id=opaque, source=source, gold=gold, family=item["family"],
                                        turns=item["turns"], evidence=evidence, scores={}))
                    items.append(dict(item, id=opaque, roles=roles, family=opaque))
                    continue
            panel["excluded"].append(excluded)
        panel["exclusion_counts"] = dict(Counter(item["reason"] for item in panel["excluded"]))
        print(source, len(panel["included_ids"]), "/", panel["input_count"], panel["exclusion_counts"], flush=True)
    return panels, records, items, dict(inputs=train_pins, unique_normalized_phrases=len(indexed))


def rank_stats(rows, rank):
    stats = {}
    for arm in ARMS:
        ranks = [row["ranks"][arm] for row in rows]
        stats[arm] = dict(n=len(ranks), top1=ranks.count(1), top2=sum(r <= 2 for r in ranks),
                          mrr=sum(1/r for r in ranks)/len(ranks) if ranks else None,
                          ranks=dict(sorted(Counter(ranks).items())))
    shifts = Counter()
    for row in rows:
        a, b = (row["ranks"][arm] for arm in ARMS[-2:])
        shifts["better" if b < a else "worse" if b > a else "equal"] += 1
    return dict(arms=stats, released_vs_frozen=dict(shifts), families=len({row["family"] for row in rows}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "公共字段全量排序.json")
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1",
                      TOKENIZERS_PARALLELISM="false")
    spec = spec_from_file_location("previous_rank", HERE / "独立排序对照.py")
    rank = module_from_spec(spec)
    spec.loader.exec_module(rank)
    panels, records, items, training = prepare(rank)
    sys.path[:0] = [str(rank.WORK / "v169-recovery"), str(rank.APP / "work/v169-model")]
    import field_suggestions as fs
    from score_models import AXES, engine, masked, render, requested, score_unique_pairs, use_null
    import torch
    from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

    cards, requests, groups = requested(items, {i["family"]: i["roles"] for i in items}, render, masked, AXES)
    requests = [row for row in requests if row[-1] == "v160_scope_role"]
    options = SimpleNamespace(device="cpu", length=256)
    engine.use_null = use_null
    left, right, _, sizes = engine.pairs(requests, cards, options, None, engine.NULL)
    offset = 0
    for row, size, (case_id, fields, _) in zip(records, sizes, groups, strict=True):
        if case_id != row["id"] or size != len(fields):
            raise ValueError(f"Candidate order mismatch: {case_id}")
        row["query"] = left[offset]
        row["candidates"] = dict(zip(fields, right[offset:offset+size], strict=True))
        offset += size
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    small = rank.APP / "models/bge-small-zh-dialogue"
    small_pins = {p.name: digest(p) for p in small.iterdir() if p.is_file()}
    if small_pins["model.safetensors"] != rank.SMALL_SHA:
        raise ValueError("Unexpected frozen small encoder")
    tok = AutoTokenizer.from_pretrained(small, local_files_only=True)
    enc = AutoModel.from_pretrained(small, local_files_only=True, use_safetensors=True).eval()
    texts = sorted(set(left) | set(right))
    emb = {}
    print("Encoding", len(texts), "texts and", offset, "pairs", flush=True)
    with torch.inference_mode():
        for offset in range(0, len(texts), 24):
            batch = texts[offset:offset+24]
            tokens = tok(batch, padding=True, truncation=True, max_length=512, return_tensors="pt")
            vectors = torch.nn.functional.normalize(enc(**tokens).last_hidden_state[:, 0], dim=-1)
            emb.update(zip(batch, vectors, strict=True))
    for row in records:
        q, c = row["query"], row["candidates"]
        row["scores"].update(bm25=dict(zip(c, rank.bm25_scores(q, list(c.values())), strict=True)),
                             bge_small={key: float(emb[q] @ emb[value]) for key, value in c.items()})
    del enc, emb
    base = rank.APP / "models/bge-reranker-v2-m3"
    pins = fs.verify_base(base)
    adapter = rank.APP / "work/v169-targeted-panel/selected.pt"
    adapter_pin = digest(adapter)
    release = read(rank.PANEL / "result.json")
    if adapter_pin != release["arms"][release["selected_weight"]]:
        raise ValueError("Unexpected deployed adapter")
    tok = AutoTokenizer.from_pretrained(base, local_files_only=True)
    for arm in ARMS[-2:]:
        print("Scoring", arm, flush=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            base, local_files_only=True, num_labels=1, use_safetensors=True)
        if arm == "released":
            model = fs.attach_adapter(model, pins, adapter)
        for row, (values, _, _) in zip(records, score_unique_pairs(model, requests, cards, tok, options), strict=True):
            row["scores"][arm] = dict(zip(row["candidates"], values, strict=True))
        del model
    for row in records:
        if not all(math.isfinite(v) for scores in row["scores"].values() for v in scores.values()):
            raise ValueError(f"Non-finite score: {row['id']}")
        row["orders"] = {arm: rank.candidate_order(scores) for arm,scores in row["scores"].items()}
        row["ranks"] = {arm: order.index(row["gold"])+1 for arm,order in row["orders"].items()}
    for source,panel in panels.items():
        panel["summary"] = rank_stats([row for row in records if row["source"] == source], rank)
    stats = rank_stats(records, rank)
    result = dict(device="cpu", threads=args.threads, base_sha256=pins, adapter_sha256=adapter_pin,
                  dual_encoder_sha256=small_pins, training_overlap=training, panels=panels,
                  protocol="Only source-labeled, evidence-bearing scope-role rows with at least two candidates. "
                  "Remove labeled source training rows, identical normalized final turn and field-label sets, "
                  "and exact or near normalized training final turns/focus text (length ratio >= .88, "
                  "character-bigram overlap cutoff .72, SequenceMatcher >= .92; near screening only at >=10 chars). "
                  "Retain first surviving public-panel occurrence in manifest order. The data are authored "
                  "course benchmark panels, including prior calibration/regressions, not a prospective holdout. "
                  "Four arms receive the same explicit field-only query and candidate texts.",
                  excluded_non_rank_schemas=["v166-test compound answers", "v167-eval execution scenarios",
                                             "v169-data scope edits", "v169-recovery-dev evidence-only menu"],
                  summary=stats, rows=records)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(stats, flush=True)


if __name__ == "__main__":
    main()
