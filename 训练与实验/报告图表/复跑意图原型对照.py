"""Compare cosine class prototypes and the shipped intent head on identical CPU embeddings."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

from 复跑对话意图 import MODEL, OUT, normalize, torch, AutoTokenizer, AutoModel

PANEL_SHA256 = "20775da80a93fa8964a6e9e4f6c3ab38be16a0b5ab8e05904f2af5045e72ce58"


def checked_bytes(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Frozen input changed: {path}")
    return data


def load_cases(config, head_sha):
    train = [(label, question) for label in config["labels"]
             for question in config["training_rows"][label]]
    seen = {normalize(question) for _, question in train}
    original = []
    pins = {}
    for filename in ("意图复测分差.json", "意图商品分差.json"):
        raw = (OUT / filename).read_bytes()
        pins[filename] = sha256(raw).hexdigest()
        data = json.loads(raw)
        if data["head_sha256"] != head_sha or data["labels"] != config["labels"]:
            raise ValueError(f"Original evaluation head changed: {filename}")
        for case in data["rows"]:
            question = case["question"]
            key = normalize(question)
            if key in seen:
                raise ValueError(f"Duplicate original test question: {question}")
            seen.add(key)
            original.append(dict(id=f"O{len(original)+1:03}", question=question, label=case["label"],
                                 original_scores=case["scores"], cohort="original", source=filename))
    if len(original) != 97:
        raise ValueError("Original panel size changed")

    panel = OUT / "意图模拟压力面板.tsv"
    pins[panel.name] = PANEL_SHA256
    stress = []
    for line in checked_bytes(panel, PANEL_SHA256).decode("utf-8-sig").splitlines():
        if line.startswith("#") or not line:
            continue
        topic = len(stress) // 5 + 1
        for label, question in zip(("recent", "older", "assistant", "recheck", "business"),
                                   line.split("\t"), strict=True):
            key = normalize(question)
            if key in seen:
                raise ValueError(f"Duplicate stress question: {question}")
            seen.add(key)
            stress.append(dict(id=f"S{len(stress)+1:03}", question=question, label=label,
                               cohort="stress", source=panel.name, topic=topic))
    if Counter(row["label"] for row in stress) != dict.fromkeys(config["labels"], 12):
        raise ValueError("Unexpected stress panel composition")
    # Separate, deduplicated, single-turn named-field audit. Its gold label is
    # business by the task definition: current product information, not history.
    field_path = OUT / "全字段核查结果.json"
    field_data = json.loads(field_path.read_bytes())
    pins[field_path.name] = sha256(field_path.read_bytes()).hexdigest()
    explicit = []
    for case in field_data["rows"]:
        question = case["case"]["question"]
        if not (question.startswith("帮我看一下") and "的说明，" in question
                and question.endswith("具体写的是什么？")):
            raise ValueError(f"Unexpected named-field template: {question}")
        key = normalize(question)
        if key in seen:
            continue
        seen.add(key)
        explicit.append(dict(id=f"F{len(explicit)+1:03}", question=question,
                             label="business", cohort="explicit_fields",
                             source=field_path.name))
    if len(explicit) != 54:
        raise ValueError(f"Expected 54 unique explicit-field cases, found {len(explicit)}")
    # Fixed natural-language paraphrase candidates from the intent calibration
    # workspace. They are task-authored cases, not independent customer traffic.
    candidate_path = OUT.parent / "对话意图/实验/semantic-candidates.json"
    candidate_data = json.loads(candidate_path.read_bytes())
    pins[candidate_path.name] = sha256(candidate_path.read_bytes()).hexdigest()
    paraphrases = []
    calibration_path = OUT.parent / "对话意图/实验/calibration-results.json"
    calibration = json.loads(calibration_path.read_bytes())
    pins[calibration_path.name] = sha256(calibration_path.read_bytes()).hexdigest()
    for row in calibration:
        question, label = row["question"], row["label"]
        normalized = normalize(question)
        if normalized in seen:
            continue
        if label not in config["labels"]:
            raise ValueError(f"Unknown calibration label: {label}")
        seen.add(normalized)
        paraphrases.append(dict(id=f"P{len(paraphrases)+1:03}", question=question,
                                label=label, cohort="curated_phrasing",
                                source=f"calibration-results.json:{label}"))
    for key in config["labels"]:
        for question in candidate_data.get(key, []):
            normalized = normalize(question)
            if normalized in seen:
                continue
            seen.add(normalized)
            paraphrases.append(dict(id=f"P{len(paraphrases)+1:03}", question=question,
                                    label=key, cohort="curated_phrasing",
                                    source=f"semantic-candidates.json:{key}"))
    return train, original + stress + explicit + paraphrases, pins


def encode(encoder, tokenizer, questions):
    batches = []
    for offset in range(0, len(questions), 16):
        tokens = tokenizer(questions[offset:offset + 16], padding=True, truncation=True,
                           max_length=112, return_tensors="pt")
        batches.append(torch.nn.functional.normalize(encoder(**tokens).last_hidden_state[:, 0], dim=-1))
    return torch.cat(batches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT / "意图原型同题对照.json")
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1")
    torch.set_num_threads(6)
    head = (MODEL / "intent.json").read_bytes()
    head_sha = sha256(head).hexdigest()
    config = json.loads(head)
    train, cases, pins = load_cases(config, head_sha)
    for name, expected in config["encoder_sha256"].items():
        checked_bytes(MODEL / name, expected)
    labels = config["labels"]
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False)
    encoder = AutoModel.from_pretrained(MODEL, local_files_only=True, use_safetensors=True,
                                        trust_remote_code=False).eval()
    center, weight, bias = (torch.tensor(config[key]) for key in ("center", "weight", "bias"))
    train_labels = [label for label, _ in train]
    with torch.inference_mode():
        embeddings = encode(encoder, tokenizer, [q for _, q in train])
        centroids = torch.stack([embeddings[[v == label for v in train_labels]].mean(0) for label in labels])
        prototypes = torch.nn.functional.normalize(centroids, dim=-1)
        inputs = encode(encoder, tokenizer, [row["question"] for row in cases])
        logits = ((inputs - center) * config["scale"]) @ weight.T + bias
        cosine = inputs @ prototypes.T
    for row, logits_row, cosine_row in zip(cases, logits.tolist(), cosine.tolist(), strict=True):
        reference = row.pop("original_scores", None)
        if reference is not None and max(abs(a - b) for a, b in zip(reference, logits_row, strict=True)) > 0.0001:
            raise ValueError(f"Original published logits did not reproduce: {row['id']}")
        row.update(scores=logits_row, prototype_scores=cosine_row,
                   prediction_head=labels[logits_row.index(max(logits_row))],
                   prediction_prototype=labels[cosine_row.index(max(cosine_row))])
    summary = {}
    for cohort in ("original", "stress", "explicit_fields", "curated_phrasing"):
        selected = [row for row in cases if row["cohort"] == cohort]
        summary[cohort] = {
            label: dict(n=len(subset), head=sum(row["label"] == row["prediction_head"] for row in subset),
                        prototype=sum(row["label"] == row["prediction_prototype"] for row in subset))
            for label in ("all", *labels)
            for subset in [[row for row in selected if label == "all" or label == row["label"]]]
        }
    result = dict(labels=labels, head_sha256=head_sha, encoder_sha256=config["encoder_sha256"],
                  inputs_sha256=pins, train_counts=dict(Counter(train_labels)),
                  protocol="Both arms receive the same normalized CLS embeddings of standalone final user turns. "
                  "The baseline normalizes the mean unit embedding for each class using only the shipped head's "
                  "training rows. Prototype scores are cosine similarities. Head scores are shipped linear logits. "
                  "Original is retrospective. Stress is a prewritten simulated panel with 12 rows per intent.",
                  summary=summary, rows=cases)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
