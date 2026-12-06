"""Independent, deliberately adversarial public catalog probes on the real HTTP endpoint."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from verify_backend import BASE, Fixture


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(model):
    path = ROOT / "review_probes.json"
    fixtures = json.loads(path.read_text(encoding="utf-8"))
    docs = {d["doc_id"]: d for d in map(json.loads, (ROOT / "dev/docs.jsonl").read_text(encoding="utf-8").splitlines())}
    report = dict(probes_sha256=digest(path), model_sha256=digest(model),
                  knowledge_code_sha256=digest(ROOT.parent / "commerce_knowledge.py"),
                  scope="16 targeted adversarial developer prompts, five known dev families, no training or held-out scoring",
                  arms={})
    with tempfile.TemporaryDirectory(dir=ROOT.parent.parent) as temp:
        fixture = Fixture(Path(temp))
        for label, selected in [("rules", None), ("learned", model)]:
            rows = []
            with fixture.running(semantic_model=selected) as base:
                for probe in fixtures:
                    turns = [dict(role=("user", "assistant")[i % 2], content=t)
                             for i, t in enumerate(probe.get("history", []))]
                    code, reply = fixture.request(base, BASE + "/knowledge", dict(question=probe["query"], history=turns))
                    if code != 200:
                        raise RuntimeError((probe["id"], code, reply))
                    target = probe.get("target")
                    expected = {k for k, d in docs.items() if target and [d["product_name"], d["variant"]] == target
                                and d["field"] in probe["fields"]}
                    require_count = len(probe["fields"])
                    if len(expected) != require_count:
                        raise ValueError("Invalid hand label for " + probe["id"])
                    actual = {r["id"].split("/")[-1] for r in reply["citations"]}
                    correct = reply["decision"] == probe["want"] and actual == expected
                    value = reply["facts"].get("answer_value")
                    if "value" in probe:
                        correct = correct and type(value) is type(probe["value"]) and value == probe["value"]
                    rows.append(dict(id=probe["id"], expected=probe["want"], decision=reply["decision"], strategy=reply["strategy"],
                                     exact=correct, incorrect_assertion=(not correct and reply["action"] == "answer"),
                                     reply_text=reply["text"], cited_ids=sorted(actual)))
            report["arms"][label] = dict(exact=sum(r["exact"] for r in rows), n=len(rows),
                                         incorrect_assertions=sum(r["incorrect_assertion"] for r in rows), rows=rows)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", type=Path, default=ROOT.parent / "v5_models/field-router.json")
    p.add_argument("--output", type=Path, required=True)
    opts = p.parse_args()
    result = run(opts.model.resolve())
    opts.output.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    print({arm: (value["exact"], value["n"], value["incorrect_assertions"]) for arm, value in result["arms"].items()})
