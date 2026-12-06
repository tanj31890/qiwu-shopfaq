"""Diagnose field routing on dev with oracle product and variant, independently of HTTP."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from semantic_evidence import SemanticEvidence
from train_semantic_evidence import ROOT, digest, jsonl


def evidence_doc(doc):
    return dict(id=doc["product_id"] + "/" + doc["doc_id"], topic=doc["field"], variant=doc["variant"],
                product_name=doc["product_name"], product_id=doc["product_id"], text=doc["text"])


def evaluate(model, corpus):
    docs = {d["doc_id"]: d for d in jsonl(corpus / "dev/docs.jsonl")}
    field_counts, by_kind = Counter(), defaultdict(Counter)
    errors = []
    total = excluded = 0
    for case in jsonl(corpus / "dev/cases.jsonl"):
        total += 1
        gold = case["gold"]
        if gold["action"] in ("clarify_product", "clarify_variant"):
            excluded += 1
            continue
        pid, variant = gold["target_product_id"], gold["target_variant"]
        candidates = [evidence_doc(docs[x]) for x in case["candidate_ids"]
                      if docs[x]["product_id"] == pid and docs[x]["variant"] == variant]
        reply = model.propose(case["query"], pid, candidates)
        expected = {pid + "/" + ref for ref in gold["evidence_ids"]}
        if reply["ref"] in expected:
            status = "correct_source"
        elif reply["ref"] is None:
            status = "miss" if expected else "correct_abstain"
        else:
            status = "wrong_source" if expected else "false_answer"
        field_counts[status] += 1
        by_kind[case["kind"]][status] += 1
        if status not in ("correct_source", "correct_abstain") and len(errors) < 15:
            errors.append(dict(id=case["case_id"], query=case["query"], expected=gold["field"],
                               prediction=reply["intent"], reason=reply["reason"]))
    return dict(total=total, excluded_unbound=excluded, scored=total-excluded,
                counts=dict(field_counts), by_kind=by_kind, first_failures=errors)


def edge_checks(model):
    pid = "unit-test"
    def card(topic, suffix, variant="A"):
        return dict(id=f"{pid}/{suffix}", topic=topic, variant=variant, text="登记资料")
    material, weight = card("material", "mat"), card("net_weight", "mass")
    q = "主体材质是什么"
    original = model.propose(q, pid, [material, weight])
    assert original["ref"] == material["id"]
    assert model.propose(q, pid, [weight, material, material]) == original
    for scope, candidates in [
        (None, [material]), (pid, []), (pid, [weight]), (pid, [card("material", "m2"), material]),
        (pid, [material, {**material, "text":"冲突"}]), (pid, [material, {**weight, "variant":"B"}]),
        (pid, [{**material, "variant":None}, weight]), (pid, [material, {**weight, "id":"other/weight"}]),
        (pid, [material, {**weight, "product_id":"other"}]),
    ]:
        assert model.propose(q, scope, candidates)["ref"] is None
    substitute = {**material, "id": f"{pid}/revision-2", "text": "目录已更新"}
    assert model.propose(q, pid, [substitute, weight])["ref"] == substitute["id"]
    assert model.propose("🛸🛰", pid, [material, weight])["ref"] is None


def challenge(model):
    # Manually authored developer probes. Cases are separate from the training phrase bank.
    # None of these have enough scope to use a true/false answer for an operation.
    fields = ["load_limit", "material", "net_weight"]
    candidates = [dict(id="dev-item/" + f, topic=f, variant="款一") for f in fields]
    cases = [
        ("把木板扣掉外面箱子的分量单算呢", "net_weight"),
        ("除了盒子之外它拿着沉不沉，多少克", "net_weight"),
        ("这一款的台面是用哪种料加工的", "material"),
        ("这支托台能受得住多大的压力", "load_limit"),
        ("往上面搁个十公斤的物件扛得住么", "load_limit"),
        ("想给主件那种材料做过敏检查", None),
        ("它的上限有第三方检测背书吗", None),
        ("木板压变形会给我免费更换吗", None),
        ("麻烦说下手提袋算上产品的总重量", None),
        ("金属占整件净重的比例是多少", None),
        ("掂起来是挺沉，快递收费按多少重量算", None),
        ("请把承重和本体用什么做的都告诉我", None),
        ("考虑转卖，照现在的材料成本估价多少", None),
        ("只是想买个相同色系的", None),
    ]
    results = []
    for q, expected in cases:
        reply = model.propose(q, "dev-item", candidates)
        results.append(dict(query=q, expected=expected, actual=reply["intent"],
                            correct=expected==reply["intent"], reason=reply["reason"]))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=ROOT / "v5_models/field-router.json")
    parser.add_argument("--corpus", type=Path, default=ROOT / "v5_corpus")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    model = SemanticEvidence.load(args.model)
    edge_checks(model)
    result = dict(model_sha256=digest(args.model), binding_checks="passed",
                  conditional_dev=evaluate(model, args.corpus), authored_probes=challenge(model))
    serialized = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        args.output.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)


if __name__ == "__main__":
    main()
