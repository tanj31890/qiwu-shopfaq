"""Smoke-test real BGE scoring on three development questions with oracle-bound cards."""

import argparse
import json
from pathlib import Path
import tempfile
import time

from bge_field_shadow import BgeFieldShadow, EMPTY_CARD
from semantic_evidence import SemanticEvidence
from train_semantic_evidence import ROOT, digest, jsonl
from verify_semantic_evidence import evidence_doc


def controls():
    doc = dict(id="P/1", topic="weight", variant="A", text="演示重量规格")
    def fail(q, cards):
        raise RuntimeError("injected unavailable inference")
    assert BgeFieldShadow(fail).propose("问题", "P", [doc])["reason"] == "shadow_inference_failed"
    for scores, expected in [([2., 0.], None), ([0., 2.], "P/1"), ([1., 1.], None),
                             ([float("nan"), 3.], None), ([1.], None)]:
        def score(q, cards):
            assert cards == [EMPTY_CARD, doc["text"]]
            return scores
        model = BgeFieldShadow(score)
        result = model.propose("问题", "P", [doc, doc])
        assert result["action"] == "abstain" and result["ref"] is None and result["shadow_ref"] == expected
        assert model.propose("问题", "P", [doc, {**doc, "id":"Q/1"}])["reason"] == "invalid_scope"
        assert model.propose("问题", "P", [doc,{**doc,"id":"P/2"}])["reason"] == "ambiguous_or_missing_source"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, default=ROOT / "v5_corpus")
    parser.add_argument("--http", action="store_true", help="Check six cases through paired real HTTP servers")
    args = parser.parse_args()
    controls()
    spec = json.loads(args.config.read_text(encoding="utf-8"))
    model_path = (args.config.parent / spec["model_dir"]).resolve(strict=True)
    if args.http:
        from evaluate_v5_knowledge import check_response
        from verify_backend import BASE, Fixture
        selected = {}
        strata = {"limit_lookup","material_lookup","no_color","no_variant","at_boundary","correct_variant"}
        for case in jsonl(args.corpus/"dev/cases.jsonl"):
            if case["kind"] in strata:
                selected.setdefault(case["kind"], case)
        assert set(selected) == strata
        def collect(fixture, config):
            replies = {}
            with fixture.running(semantic_model=config) as base:
                for case in selected.values():
                    query = dict(question=case["query"], history=case["history"])
                    code, reply = fixture.request(base, BASE + "/knowledge", query)
                    assert code == 200
                    replies[case["case_id"]] = reply
            return replies

        with tempfile.TemporaryDirectory(prefix="bge-shadow-http-", dir=ROOT.parent) as temp:
            fixture = Fixture(Path(temp))
            baseline = collect(fixture, None)
            active = collect(fixture, args.config.resolve())
        samples = []
        for case in selected.values():
            cid = case["case_id"]
            reply = active[cid].copy()
            shadow = reply.pop("shadow", None)
            assert reply == baseline[cid], "Shadow inference changed a public response"
            errors, wrong = check_response(reply, case["gold"])
            expected = case["gold"]["evidence_ids"]
            source_match = None
            if shadow is not None:
                ref = shadow["shadow_ref"]
                source_match = ref.partition("/")[2] in expected if ref is not None else not expected
            samples.append(dict(case_id=cid, kind=case["kind"], decision=reply["decision"],
                                passed=not errors, wrong_answer=wrong, shadow=shadow, source_match=source_match))
        report = dict(purpose="stratified_http_smoke_only", cases=len(selected), mode="bge-shadow",
                      model_folder=model_path.name, exact_public_response_equality=len(samples),
                      shadow_consulted=sum(s["shadow"] is not None for s in samples),
                      shadow_source_matches=sum(s["source_match"] is True for s in samples), results=samples)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
        print(json.dumps({k:v for k,v in report.items() if k!="results"}))
        return
    started = time.perf_counter()
    model = SemanticEvidence.load(args.config)
    assert isinstance(model, BgeFieldShadow)
    load_seconds = time.perf_counter() - started
    docs = {d["doc_id"]:d for d in jsonl(args.corpus/"dev/docs.jsonl")}
    selected = {}
    for case in jsonl(args.corpus/"dev/cases.jsonl"):
        if case["kind"] in ("limit_lookup","material_lookup","no_color"):
            selected.setdefault(case["kind"], case)
    results = []
    for case in selected.values():
        gold = case["gold"]
        pid = gold["target_product_id"]
        candidates = [evidence_doc(docs[k]) for k in case["candidate_ids"]
                      if docs[k]["product_id"] == pid and docs[k]["variant"] == gold["target_variant"]]
        started = time.perf_counter()
        reply = model.propose(case["query"], pid, candidates)
        assert reply["action"] == "abstain" and reply["ref"] is None
        assert len(reply["shadow_scores"]) == len(candidates) + 1
        expected = pid + "/" + gold["evidence_ids"][0] if gold["evidence_ids"] else None
        results.append(dict(case_id=case["case_id"], kind=case["kind"], shadow_ref=reply["shadow_ref"],
                            expected=expected, correct=reply["shadow_ref"]==expected,
                            scores=reply["shadow_scores"], seconds=round(time.perf_counter()-started, 3)))
    report = dict(purpose="integration_smoke_only_oracle_bound", device=spec["device"],
                  model_folder=model_path.name, config_sha256=digest(model_path/"config.json"),
                  load_seconds=round(load_seconds, 3), deployed_answers=0, controls="passed", cases=results)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
