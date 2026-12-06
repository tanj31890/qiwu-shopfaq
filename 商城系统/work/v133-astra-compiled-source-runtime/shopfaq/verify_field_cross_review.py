"""Cross-review with independently worded prompts, run after the field model was frozen."""

import argparse
import json
from pathlib import Path

from commerce_knowledge import Knowledge
from semantic_evidence import SemanticEvidence
from train_semantic_evidence import ROOT
from verify_semantic_evidence import evidence_doc


CASES = [
    ("穿鞋凳", "这件拿在手里压不压秤？给我没装东西时的克数我自己看。", "net_weight", "one"),
    ("密封桶", "我只要桶身，不问密封圈，桶身是什么做的？", "material", "one"),
    ("储物架", "它有三层，我想知道每层各能顶多重。", None, "one"),
    ("分享壶", "装满东西以后，连壶带水总共多重？", None, "one"),
    ("发言钟", "倒计时停了，最多能保留之前的时间多久？", None, "one"),
    ("分享壶", "我不是想知道壶是什么材质，我想知道送没送滤网。", None, "one"),
    ("画纸夹", "能夹进多宽的画？画框外缘宽度我用不上。", "fit_limit", "one"),
    ("储物架", "这两种都是网层款。我选另一个。", None, "unbound"),
    ("穿鞋凳", "要平板的，不问承重，就告诉我它自身多少斤。", "net_weight", "one"),
    ("分享壶", "木柄和圈柄两款，哪款壶是玻璃的？", None, "two_variants"),
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path)
    p.add_argument("--model", type=Path, default=ROOT/"v5_models/field-router.json")
    a = p.parse_args()
    model = SemanticEvidence.load(a.model)
    service = Knowledge(model=model)
    rows = []
    for match, query, expected, scope in CASES:
        product = next(k for k,v in service.products.items() if match in v)
        variant = "平板款" if "平板的" in query else sorted(service.variants[product])[0]
        payload = {"question":query}
        if scope != "unbound":
            payload["product_id"] = product
        if scope == "one":
            payload["variant"] = variant
        docs = [evidence_doc(d) for d in service.docs.values() if d["product_id"] == product
                and (scope == "two_variants" or d["variant"] == variant)]
        proposal = model.propose(query, None if scope=="unbound" else product, docs)
        response = service.answer(payload)
        actual_field = response["facts"]["field"] if response["action"]=="answer" else None
        rows.append(dict(query=query, expected=expected, proposal=proposal["intent"],
                         proposal_correct=expected==proposal["intent"], decision=response["decision"],
                         actual_field=actual_field, service_correct=expected==actual_field
                         and not (expected is None and response["action"]=="answer")))
    result = json.dumps(rows, ensure_ascii=False, indent=2)
    if a.output:
        a.output.write_text(result+"\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
