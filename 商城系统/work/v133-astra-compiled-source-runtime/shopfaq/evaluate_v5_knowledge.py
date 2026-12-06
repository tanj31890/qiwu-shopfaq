"""Paired evaluation through the normal HTTP knowledge endpoint on unsealed cases."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from commerce_knowledge import Knowledge, LIVE_DOCS
from verify_backend import BASE, Fixture


ROOT = Path(__file__).resolve().parent
DEV = ROOT / "v5_corpus" / "dev" / "cases.jsonl"
MUTATIONS = DEV.with_name("mutations.jsonl")


def load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def check_response(response, gold):
    facts, actual = response["facts"], response["decision"]
    expected = gold["action"]
    errors = set()
    if actual != expected:
        errors.add("action")
    for key, other in (("knowledge_product_id", "target_product_id"), ("knowledge_variant", "target_variant")):
        if expected == "clarify_product":
            continue
        if gold[other] is not None and facts.get(key) != gold[other]:
            errors.add(other)
    if expected in ("fact", "check_limit"):
        if facts.get("field") != gold["field"]:
            errors.add("field")
        value = facts.get("answer_value")
        wanted = gold["answer_value"]
        if value != wanted or (type(value) is bool) != (type(wanted) is bool) or facts.get("answer_unit") != gold["answer_unit"]:
            errors.add("value")
    refs = {ref["id"].partition("/")[2] for ref in response["citations"]}
    if refs != set(gold["evidence_ids"]):
        errors.add("evidence")
    if actual in {"fact", "check_limit"} and any(ref["body"] not in response["text"] for ref in response["citations"]):
        errors.add("display_evidence")
    if actual == expected == "check_limit" and bool(gold["answer_value"]) != ("没有超过" in response["text"]):
        errors.add("display_polarity")
    if not expected.startswith("clarify") and expected != "unknown_field" and actual == "multi_fact":
        errors.add("unexpected_parts")
    wrong_answer = bool(errors) and response["action"] == "answer"
    return sorted(errors), wrong_answer


def evaluate(fixture, rows, semantic_model=None):
    outcomes = {}
    source_checks = {}
    with fixture.running(semantic_model=semantic_model) as base:
        for row in rows:
            payload = {"question": row["query"], "history": row["history"]}
            status, reply = fixture.request(base, BASE + "/knowledge", payload)
            if status != 200:
                raise RuntimeError((row["case_id"], status, reply))
            errors, wrong_answer = check_response(reply, row["gold"])
            for source in reply["citations"]:
                ref = (source["id"], source["version"])
                if ref not in source_checks:
                    from urllib.parse import urlencode

                    code, citation = fixture.request(base, "/api/evidence?" + urlencode(dict(zip(("id", "version"), ref))))
                    source_checks[ref] = code == 200 and citation["body"] == source["body"]
                if not source_checks[ref]:
                    errors.append("source_unavailable")
                    wrong_answer = True
            outcomes[row["case_id"]] = {"kind": row["kind"], "passed": not errors, "errors": errors,
                                        "wrong_answer": wrong_answer, "decision": reply["decision"],
                                        "strategy": reply["strategy"]}
            if "shadow" in reply:
                item = reply["shadow"]
                ref = item["shadow_ref"]
                expected = row["gold"]["evidence_ids"]
                matched = ref.partition("/")[2] in expected if isinstance(ref, str) else not expected
                outcomes[row["case_id"]]["shadow"] = {
                    **item, "source_match": item.get("shadow_valid") is True and matched,
                }
    totals = {"cases": len(rows), "passed": sum(row["passed"] for row in outcomes.values()),
              "wrong_answers": sum(row["wrong_answer"] for row in outcomes.values()),
              "model_consulted": sum(row["strategy"] == "learned" for row in outcomes.values()),
              "failures": dict(Counter(reason for row in outcomes.values() for reason in row["errors"])),
              "source_readback_count": len(source_checks)}
    shadow = [row["shadow"] for row in outcomes.values() if "shadow" in row]
    if shadow:
        totals["shadow_consulted"] = len(shadow)
        totals["shadow_valid"] = sum(row["shadow_valid"] is True for row in shadow)
        totals["shadow_source_matches"] = sum(row["source_match"] for row in shadow)
    return {"summary": totals, "cases": outcomes}


def mutation_probe(rows, temp):
    lookup = {row["case_id"]: row for row in rows}
    original = Knowledge()
    base_docs = load(LIVE_DOCS[1])
    changed_path = temp / "mutated-dev.jsonl"
    result = {"total": 0, "model_independent_flips": 0, "failed": []}
    for mutation in load(MUTATIONS):
        result["total"] += 1
        row = lookup[mutation["case_id"]]
        payload = {"question": row["query"], "history": row["history"]}
        before = original.answer(payload)
        changed_path.write_text("".join(json.dumps(mutation["after"] if doc["doc_id"] == mutation["doc_id"] else doc,
                                                     ensure_ascii=False) + "\n" for doc in base_docs), encoding="utf-8")
        updated = Knowledge((LIVE_DOCS[0], changed_path))
        after = updated.answer(payload)
        document_ref = lambda reply: {citation["id"].partition("/")[2] for citation in reply["citations"]}
        wanted = {mutation["doc_id"]}
        if (before["decision"] == after["decision"] == "check_limit"
                and before["facts"]["answer_value"] is row["gold"]["answer_value"]
                and after["facts"]["answer_value"] is mutation["expected_value"]
                and before["facts"]["answer_value"] is not after["facts"]["answer_value"]
                and document_ref(before) == document_ref(after) == wanted and original.version != updated.version
                and before["facts"]["answer_value"] == ("没有超过" in before["text"])
                and after["facts"]["answer_value"] == ("没有超过" in after["text"])
                and all(item["body"] in reply["text"] for reply in (before, after) for item in reply["citations"])):
            result["model_independent_flips"] += 1
        else:
            result["failed"].append(row["case_id"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = load(DEV)
    with tempfile.TemporaryDirectory(prefix="shopfaq-v5-eval-", dir=ROOT.parent) as work:
        temp = Path(work)
        fixture = Fixture(temp)
        reports = {"rules": evaluate(fixture, cases)}
        if args.model:
            reports["semantic"] = evaluate(fixture, cases, args.model.resolve())
        mutations = mutation_probe(cases, temp)
    report = {"scope": "Unsealed development cases through normal live HTTP; type-exact fact and origin checks",
              "dev_sha256": hashlib.sha256(DEV.read_bytes()).hexdigest(), "arms": reports, "mutations": mutations}
    if "semantic" in reports:
        rules, trained = (reports[key]["cases"] for key in ("rules", "semantic"))
        report["paired"] = {"wins": [key for key in rules if not rules[key]["passed"] and trained[key]["passed"]],
                            "losses": [key for key in rules if rules[key]["passed"] and not trained[key]["passed"]],
                            "new_wrong": [key for key in rules if not rules[key]["wrong_answer"] and trained[key]["wrong_answer"]]}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"arms": {key: vals["summary"] for key, vals in reports.items()},
                      "mutations": mutations, "paired": report.get("paired")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
