"""Read-only corpus audit. Cold files are only streamed into SHA-256."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while True:
            chunk = source.read(65536)
            if not chunk:
                return digest.hexdigest()
            digest.update(chunk)


def require(condition, label):
    if not condition:
        raise ValueError(label)


def normalized(raw, unit, canonical):
    factors = {("斤", "千克"): "0.5", ("升", "毫升"): "1000", ("毫米", "厘米"): "0.1"}
    if unit == canonical:
        return Decimal(str(raw))
    pair = unit, canonical
    if pair == ("秒", "分钟"):
        return Decimal(str(raw)) / 60
    return Decimal(str(raw)) * Decimal(factors[pair])


def masked_prompt(case, references):
    query = case["query"]
    for entity in sorted({d[k] for d in references for k in ("product_name", "variant")}, key=lambda s: -len(s)):
        query = query.replace(entity, "_")
    return re.sub(r"\d+(?:\.\d+)?", "#", query)


def check_split(base, summary):
    lookup = {d["doc_id"]: d for d in jsonl(base / "docs.jsonl")}
    cases = jsonl(base / "cases.jsonl")
    ranked = {r["id"]: r for r in jsonl(base / "rank.jsonl")}
    supervised = {r["id"]: r for r in jsonl(base / "sft.jsonl")} if base.name == "train" else {}
    identities = set()
    prompts = set()
    positions = Counter()
    cases_with_hard_negatives = 0
    boundary = 0
    conversions = Counter()
    kinds = Counter()
    actions = Counter()
    pair_outcomes = {}
    families = {d["family"] for d in lookup.values()}
    require(families == set(summary["families"]), "family manifest")
    require(len(lookup) == summary["docs"] and len(cases) == summary["cases"], "size")
    require(not supervised or len(supervised) == len(cases), "missing chat payload")
    for case in cases:
        key = case["case_id"]
        gold = case["gold"]
        kind = case["kind"]
        kinds[kind] += 1
        action = gold["action"]
        actions[action] += 1
        require(key not in identities, key)
        identities.add(key)
        candidates = [lookup[ref] for ref in case["candidate_ids"]]
        require(len(candidates) == len(set(case["candidate_ids"])) == 12, key)
        family = candidates[0]["family"]
        require(all(d["family"] == family for d in candidates), "mixed families " + key)
        prompts.add(masked_prompt(case, candidates))
        available = action in {"fact", "check_limit"}
        evidence = gold["evidence_ids"]
        require((len(evidence) == 1 if available else not evidence), key)
        require(available == (key in ranked), "rank subset " + key)
        dialogue = "\n".join(t["content"] for t in case["history"]) + "\n" + case["query"]
        require(all(doc["text"] not in dialogue and doc["doc_id"] not in dialogue for doc in candidates),
                "candidate text/id in question " + key)
        if supervised:
            messages = supervised[key]["messages"]
            roles = [m["role"] for m in messages]
            require(roles == ["system"] + [t["role"] for t in case["history"]] + ["user", "assistant"], key)
            require(messages[1:-2] == case["history"], "chat history " + key)
            user, target = messages[-2]["content"], json.loads(messages[-1]["content"])
            require(user.startswith(case["query"] + "\n") and all(user.count(d["doc_id"]) == 1 for d in candidates), key)
            require(target["answer"] == gold["answer"] and target["evidence_ids"] == evidence, "chat target " + key)
        if not available:
            require(gold["answer_value"] is None and not gold["answer_unit"], key)
            if action == "clarify_variant":
                require(gold["target_product_id"] and gold["target_variant"] is None, key)
            elif action == "clarify_product":
                require(gold["target_product_id"] is None and gold["target_variant"], key)
            else:
                require(action == "unknown_field" and gold["field"] not in {d["field"] for d in candidates}, key)
            continue
        positive = lookup[evidence[0]]
        require(positive in candidates and positive["text"] in gold["answer"], "evidence trace " + key)
        require((positive["product_id"], positive["variant"], positive["field"])
                == (gold["target_product_id"], gold["target_variant"], gold["field"]), key)
        require(str(positive["value"]) + positive["unit"] in positive["text"], "numeric source " + key)
        positions[candidates.index(positive) + 1] += 1
        # Each primary citation has independent same-product/wrong-variant,
        # same-variant/wrong-product and same-SKU/wrong-attribute distractors.
        p, v, f = positive["product_id"], positive["variant"], positive["field"]
        require(any(d["product_id"] == p and d["variant"] != v and d["field"] == f for d in candidates), key)
        require(any(d["product_id"] != p and d["variant"] == v and d["field"] == f for d in candidates), key)
        require(any(d["product_id"] == p and d["variant"] == v and d["field"] != f for d in candidates), key)
        cases_with_hard_negatives += 1
        group = ranked[key]
        require(group["positive_ids"] == evidence and set(group["negative_ids"]) == set(case["candidate_ids"]) - set(evidence), key)
        require(group["positive"] == [positive["text"]] and group["negative"] == [lookup[r]["text"] for r in group["negative_ids"]], key)
        require(all(t["content"] in group["query"] for t in case["history"]) and case["query"] in group["query"], key)
        if action == "fact":
            require(type(gold["answer_value"]) is type(positive["value"]) and gold["answer_value"] == positive["value"]
                    and gold["answer_unit"] == positive["unit"], key)
        else:
            requirement = normalized(gold["request_value"], gold["request_unit"], positive["unit"])
            require(requirement == Decimal(str(gold["request_normalized"])), "unit conversion " + key)
            require(gold["answer_value"] is (requirement <= Decimal(str(positive["value"]))), "decision " + key)
            require(str(gold["request_value"]) + gold["request_unit"] in case["query"], "source of limit " + key)
            conversions[(gold["request_unit"], positive["unit"])] += 1
            if kind == "at_boundary":
                require(requirement == Decimal(str(positive["value"])), "equality " + key)
                boundary += 1
            if kind == "limit_decision":
                pair_outcomes.setdefault((p, requirement), []).append(gold["answer_value"])
    require(all(sorted(values) == [False, True] for values in pair_outcomes.values()), "sibling pair polarity")
    require(len(positions) == 12 and actions == Counter(summary["actions"]), "position/action audit")
    return dict(ranked_cases=len(ranked), sft_chats=len(supervised), full_hard_negative_sets=cases_with_hard_negatives,
                cases=len(cases), individually_authored=sum(v for k, v in kinds.items() if k.startswith("authored_")),
                masked_unique_final_questions=len(prompts), decision_pairs=len(pair_outcomes), inclusive_boundaries=boundary,
                actions=dict(sorted(actions.items())), types=dict(sorted(kinds.items())),
                unit_pairs={a + "→" + b: n for (a, b), n in sorted(conversions.items())},
                positive_position_histogram=[positions[n] for n in range(1, 13)]), prompts, identities


def audit(root):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    groups = manifest["splits"]
    for split, group in groups.items():
        for name, signature in group["sha256"].items():
            require(sha(root / split / name) == signature, f"{split}/{name} has changed")
    seen_families = set()
    for group in groups.values():
        families = set(group["families"])
        require(not families.intersection(seen_families), "overlapping family")
        seen_families.update(families)
    train, train_questions, train_keys = check_split(root / "train", groups["train"])
    dev, dev_questions, dev_keys = check_split(root / "dev", groups["dev"])
    require(not (train_questions & dev_questions) and not (train_keys & dev_keys), "train/development duplicate")
    docs = {d["doc_id"]: d for d in jsonl(root / "dev" / "docs.jsonl")}
    cases = {c["case_id"]: c for c in jsonl(root / "dev" / "cases.jsonl")}
    edits = jsonl(root / "dev" / "mutations.jsonl")
    for edit in edits:
        case = cases[edit["case_id"]]
        before, after = edit["before"], edit["after"]
        gold = case["gold"]
        require(before == docs[edit["doc_id"]] and {k for k in before if before[k] != after[k]} == {"value", "text"}, "mutation isolation")
        require(gold["evidence_ids"] == [before["doc_id"]] and before["field_name"] in after["text"]
                and str(after["value"]) + after["unit"] in after["text"], "mutation source")
        fits = normalized(gold["request_value"], gold["request_unit"], after["unit"]) <= Decimal(str(after["value"]))
        require(edit["expected_value"] is fits and fits is not gold["answer_value"]
                and after["text"] in edit["expected_answer"], "mutation polarity")
    return dict(manifest_sha256=sha(root / "manifest.json"), checks="schema + provenance of labels and grouped training payloads",
                train=train, dev=dev, family_count=len(seen_families), shared_masked_final_questions=0,
                checked_development_truth_flips=len(edits), cold="SHA-256 and manifest family-disjointness only; no inference or scoring")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = json.dumps(audit(args.root), ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.write_bytes(report.encode("utf-8"))
    print(report)
