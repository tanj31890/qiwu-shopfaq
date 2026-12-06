"""Fit a portable field proposal model using only v5_corpus/train and train-only phrases."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import tempfile

from semantic_evidence import FORMAT, UNKNOWN, SemanticEvidence, features, normalize


ROOT = Path(__file__).resolve().parent


def jsonl(path):
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def train(corpus, phrases):
    import numpy as np
    import sklearn
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression

    docs_path = corpus / "train" / "docs.jsonl"
    cases_path = corpus / "train" / "cases.jsonl"
    docs = {doc["doc_id"]: doc for doc in jsonl(docs_path)}
    examples = defaultdict(set)
    actions = Counter()
    for case in jsonl(cases_path):
        gold = case["gold"]
        action = gold["action"]
        actions[action] += 1
        # Entity/variant ambiguity is handled at the service, before field routing.
        if action in {"clarify_variant", "clarify_product"}:
            continue
        if action == "unknown_field":
            label = UNKNOWN
        elif action in {"fact", "check_limit"}:
            label = gold["field"]
            if len(gold["evidence_ids"]) != 1:
                raise ValueError(f"Expected one gold source: {case['case_id']}")
            doc = docs[gold["evidence_ids"][0]]
            if (doc["field"], doc["product_id"], doc["variant"]) != (
                    label, gold["target_product_id"], gold["target_variant"]):
                raise ValueError(f"Source scope differs from gold: {case['case_id']}")
        else:
            raise ValueError(f"Unknown train action: {action}")
        scope = {docs[ref][key] for ref in case["candidate_ids"] for key in ("product_name", "variant", "product_id")}
        examples[normalize(case["query"], scope)].add(label)
    before = len(examples)
    if phrases is not None:
        authored = json.loads(phrases.read_text(encoding="utf-8"))
        for label, questions in authored.items():
            if label != UNKNOWN and label not in {doc["field"] for doc in docs.values()}:
                raise ValueError(f"Unknown phrase label: {label}")
            for q in questions:
                examples[normalize(q)].add(label)

    # Product-masked prompts can become identical with opposing field targets.
    # Such strings carry no usable field signal on their own.
    texts = sorted(q for q, labels in examples.items() if q and len(labels) == 1)
    labels = [next(iter(examples[q])) for q in texts]
    vectorizer = TfidfVectorizer(analyzer=lambda s: sorted(features(s)), binary=True, lowercase=False)
    matrix = vectorizer.fit_transform(texts)
    classifier = LogisticRegression(C=40, max_iter=600, random_state=37, class_weight="balanced")
    classifier.fit(matrix, labels)
    if classifier.n_iter_.max() >= classifier.max_iter:
        raise RuntimeError("Optimizer did not converge")
    blob = {
        "format": FORMAT, "labels": classifier.classes_.tolist(),
        "intercept": classifier.intercept_.round(12).tolist(),
        "thresholds": {"confidence": 0.58, "margin": 0.22},
        "terms": {term: np.round([vectorizer.idf_[i], *classifier.coef_[:, i]], 12).tolist()
                  for term, i in sorted(vectorizer.vocabulary_.items())},
        "fit": {"algorithm": "binary char 1-3 TF-IDF + multinomial logistic regression",
                "sklearn": sklearn.__version__, "seed": 37, "C": 40,
                "train_sources": {str(p.name): digest(p) for p in (docs_path, cases_path)},
                "phrase_sha256": digest(phrases) if phrases else None, "actions_read": dict(sorted(actions.items())),
                "unique_corpus_prompts": before, "unique_used": len(texts),
                "label_counts": dict(sorted(Counter(labels).items())), "ambiguous_or_empty_removed": len(examples) - len(texts)}
    }
    runtime = SemanticEvidence(blob)
    expected = classifier.predict_proba(matrix)
    largest_delta = 0.0
    for i, q in enumerate(texts):
        actual = {label: p for p, label in runtime.scores(q)}
        largest_delta = max(largest_delta, *(abs(actual[label] - expected[i, j])
                                             for j, label in enumerate(blob["labels"])))
    if largest_delta > 1e-8:
        raise ValueError(f"Portable model differs from fitted model: {largest_delta}")
    return blob


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=ROOT / "v5_corpus")
    parser.add_argument("--output", type=Path, default=ROOT / "v5_models/field-router.json")
    parser.add_argument("--corpus-only", action="store_true", help="Omit manually authored training phrases")
    args = parser.parse_args()
    model = train(args.corpus, None if args.corpus_only else ROOT / "v5_field_phrases.json")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=args.output.parent, encoding="utf-8",
                                     delete=False, suffix=".tmp") as stream:
        temp = Path(stream.name)
        json.dump(model, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    try:
        temp.replace(args.output)
    finally:
        temp.unlink(missing_ok=True)
    print(json.dumps(model["fit"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
