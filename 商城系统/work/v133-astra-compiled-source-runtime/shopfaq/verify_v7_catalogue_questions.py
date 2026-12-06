"""Replay all authored brand questions through HTTP and check versioned references."""

import argparse
import json
from pathlib import Path
import tempfile
from urllib.parse import urlencode

from verify_backend import BASE, Fixture

ROOT = Path(__file__).resolve().parent


def verify():
    questions = [json.loads(line) for line in (ROOT / "v7_catalog" / "questions.jsonl").read_text(encoding="utf-8").splitlines()]
    report = {"by_split": {split: dict(questions=0, correct=0, readbacks=0, wrong_assertions=0)
                           for split in ("train", "dev")}, "misses": []}
    with tempfile.TemporaryDirectory(prefix="shopfaq-v7-brand-") as scratch:
        fixture = Fixture(scratch)
        with fixture.running(operator=False) as endpoint:
            for row in questions:
                status, reply = fixture.request(endpoint, BASE + "/public-specs", {"question": row["query"]})
                if status != 200:
                    raise ValueError(f"Question failed HTTP: {row['query']}")
                refs = {item["id"].removeprefix("PUBLIC/"): item for item in reply["citations"]}
                expected = row["positive_id"]
                wanted = {expected} if expected else set()
                permitted = {"answer"} if expected else {"uncovered", "clarify"}
                correct = set(refs) == wanted and reply["action"] in permitted
                totals = report["by_split"][row["split"]]
                totals["questions"] += 1
                totals["correct"] += int(correct)
                totals["wrong_assertions"] += int(bool(set(refs) - wanted) or not expected and reply["action"] == "answer")
                if not correct:
                    report["misses"].append({"query": row["query"], "expected": expected,
                                             "got": sorted(refs), "action": reply["action"]})
                for ref in refs.values():
                    query = urlencode({"id": ref["id"], "version": ref["version"]})
                    status, source = fixture.request(endpoint, "/api/evidence?" + query)
                    if status != 200 or source["body"] != ref["body"] or not source["source_url"].startswith("https://"):
                        raise ValueError(f"Source did not reproduce: {ref['id']}")
                    totals["readbacks"] += 1
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = verify()
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["by_split"], ensure_ascii=False))
    if any(result["wrong_assertions"] for result in report["by_split"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

