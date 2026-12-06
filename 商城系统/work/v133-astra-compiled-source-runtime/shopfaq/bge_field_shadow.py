"""Run a local BGE cross-encoder on live bound candidate cards, in shadow mode."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import tempfile

from semantic_evidence import candidate_scope


NO_SOURCE = "__no_source__"
EMPTY_CARD = "这些已登记的规格卡均未给出顾客询问的资料，应说明暂未覆盖。"
FORMAT = "shopfaq-bge-shadow-v1"
CATALOGUE_FORMAT = "shopfaq-bge-catalogue-v1"
HEAD_BASE = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"


class BgeFieldShadow:
    mode = "bge-shadow"

    @classmethod
    def from_spec(cls, spec, folder):
        from models import LocalScores

        required = {"format", "model_dir", "device"}
        routing = spec.get("format") == CATALOGUE_FORMAT
        if routing:
            required.add("catalogue")
        if (not required <= spec.keys() <= (required | {"head"} if routing else required)
                or spec["format"] not in {FORMAT, CATALOGUE_FORMAT}
                or spec["device"] not in {"cpu", "cuda"} or not isinstance(spec["model_dir"], str)
                or routing and spec["catalogue"] not in {"shadow", "assist"}):
            raise ValueError("Invalid BGE shadow configuration")
        path = (folder / spec["model_dir"]).resolve(strict=True)
        if not (path / "config.json").is_file():
            raise ValueError("Select the concrete local base snapshot or exported best generation")
        head = spec.get("head")
        if "head" in spec and (not isinstance(head, dict) or head.keys() != {"path", "sha256"}
                               or not isinstance(head["path"], str) or path.name != HEAD_BASE):
            raise ValueError("The trained catalogue head requires its frozen BGE snapshot and checkpoint digest")
        if routing and spec["device"] == "cpu":
            import torch
            torch.set_num_threads(min(torch.get_num_threads(), 4))
        scorer = LocalScores(str(path), device=spec["device"], batch_size=8)
        if routing and spec["device"] == "cpu" and getattr(scorer.torch.cpu, "_is_avx512_bf16_supported", lambda: False)():
            scorer.model.to(dtype=scorer.torch.bfloat16)
        if head:
            from catalogue_rank_head import BgeApplicabilityScores
            scorer = BgeApplicabilityScores(scorer, (folder / head["path"]).resolve(strict=True), head["sha256"])
        return cls(scorer, catalogue_policy=spec.get("catalogue"))

    def __init__(self, scorer, *, catalogue_policy=None):
        self.scorer = scorer
        self.catalogue_policy = catalogue_policy

    def _score(self, question, passages):
        try:
            scores = self.scorer(question, passages)
        except (OSError, RuntimeError, TypeError, ValueError):
            return (), "shadow_inference_failed"
        if not isinstance(scores, (list, tuple)) or len(scores) != len(passages) or not all(
                isinstance(score, (int, float)) and math.isfinite(score) for score in scores):
            return (), "invalid_model_score"
        return scores, None

    def rank_fields(self, question, product_id, candidates):
        """Propose up to three field names. Individual rows remain with the caller."""
        if not isinstance(question, str) or not 0 < len(question) <= 1200:
            return []
        refs, _, reason = candidate_scope(product_id, candidates)
        if reason or any(not doc.get("variant") or not isinstance(doc.get("text"), str) or not doc["text"].strip()
                         for doc in refs.values()):
            return []
        cards = [refs[identifier] for identifier in sorted(refs)]
        scores, reason = self._score(question, [card["text"] for card in cards])
        if reason:
            return []
        best = {}
        for card, score in zip(cards, scores, strict=True):
            field = card["topic"]
            best[field] = max(best.get(field, -math.inf), score)
        ordered = sorted(best, key=lambda field: (-best[field], field))
        if len(ordered) <= 3:
            return ordered
        return [field for field in ordered[:3] if best[field] > best[ordered[3]]]

    def propose(self, question, product_id, candidates):
        result = dict(action="abstain", ref=None, intent=None, confidence=0., margin=0.,
                      reason="shadow_only", shadow_ref=None, shadow_intent=None, shadow_margin=None,
                      shadow_valid=False)
        if not isinstance(question, str) or not 0 < len(question) <= 1200:
            return {**result, "reason":"invalid_question"}
        refs, _, reason = candidate_scope(product_id, candidates)
        if reason:
            return {**result, "reason":reason}
        if (any(not doc.get("variant") or not isinstance(doc.get("text"), str) or not doc["text"].strip()
                for doc in refs.values()) or any(n > 1 for n in Counter(d["topic"] for d in refs.values()).values())):
            return {**result, "reason":"ambiguous_or_missing_source"}
        keys = [NO_SOURCE, *sorted(refs)]
        passages = [EMPTY_CARD, *(refs[k]["text"] for k in keys[1:])]
        scores, reason = self._score(question, passages)
        if reason:
            return {**result, "reason": reason}
        ranked = sorted(zip(scores, keys), key=lambda x:-x[0])
        (best, key), (second, _) = ranked[:2]
        if key != NO_SOURCE and best > second:
            result.update(shadow_ref=key, shadow_intent=refs[key]["topic"])
        result.update(shadow_scores=dict(zip(keys, scores)), shadow_margin=best-second, shadow_valid=True)
        return result


def export_groups(corpus, output):
    from product_guidance import norm
    from train_semantic_evidence import jsonl

    summary = {}
    files = {}
    manifest = dict(format=1, profile="v5_bound_field_and_abstain", splits={})
    for split in ("train", "dev"):
        docs = {d["doc_id"]: d for d in jsonl(corpus / split / "docs.jsonl")}
        groups = []
        for case in jsonl(corpus / split / "cases.jsonl"):
            gold = case["gold"]
            if gold["action"] in ("clarify_variant", "clarify_product"):
                continue
            scope = gold["target_product_id"], gold["target_variant"]
            cards = {ref: docs[ref]["text"] for ref in case["candidate_ids"]
                     if (docs[ref]["product_id"], docs[ref]["variant"]) == scope}
            cards[NO_SOURCE] = EMPTY_CARD
            target = gold["evidence_ids"] or [NO_SOURCE]
            if len(target) != 1 or target[0] not in cards or len(cards) < 3:
                raise ValueError(f"Invalid bound candidate group: {case['case_id']}")
            negatives = sorted(set(cards).difference(target))
            groups.append(dict(id=case["case_id"], query=norm(case["query"]),
                               positive_ids=target, positive=[cards[target[0]]],
                               negative_ids=negatives, negative=[cards[k] for k in negatives]))
        name = split + ".jsonl"
        data = "".join(json.dumps(g, ensure_ascii=False) + "\n" for g in groups).encode("utf-8")
        files[name] = data
        manifest["splits"][split] = dict(file=name, rows=len(groups), sha256=hashlib.sha256(data).hexdigest())
        summary[split] = dict(groups=len(groups), null_targets=sum(g["positive_ids"]==[NO_SOURCE] for g in groups))
    files["manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    if output.exists():
        if not all((output/name).is_file() and (output/name).read_bytes() == data for name,data in files.items()):
            raise ValueError("A different groups directory exists; use a new output directory")
        return summary
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        pending = Path(tmp)/"groups"
        pending.mkdir()
        for name, data in files.items():
            (pending/name).write_bytes(data)
        pending.rename(output)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True, dest="command")
    groups = sub.add_parser("groups")
    groups.add_argument("--corpus", type=Path, default=Path(__file__).resolve().parent/"v5_corpus")
    groups.add_argument("--output", type=Path, required=True)
    config = sub.add_parser("config")
    config.add_argument("--model-dir", type=Path, required=True)
    config.add_argument("--device", choices=["cuda","cpu"], required=True)
    config.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.command == "groups":
        print(json.dumps(export_groups(a.corpus, a.output), indent=2))
    else:
        path = a.model_dir.resolve(strict=True)
        if not (path/"config.json").is_file():
            p.error("--model-dir must contain the weights/config/tokenizer for a single generation")
        a.output.write_text(json.dumps(dict(format=FORMAT, model_dir=str(path), device=a.device),
                                       indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
