"""Run the opened manufacturer-family comparison against the v136 HTTP service."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / "v136-dialogue-state"))
from verify import live, server


def main(output):
    suite = WORK / "v133-independent-certified"
    frozen = json.loads((suite / "freeze.json").read_bytes())
    raw_cases = (suite / "cases.json").read_bytes()
    if hashlib.sha256(raw_cases).hexdigest() != frozen["cases_sha256"]:
        raise ValueError("manufacturer comparison no longer matches its frozen cases")
    results = {}
    with TemporaryDirectory(dir=HERE) as temp, server(Path(temp), True) as origin:
        for route in live.ROUTES:
            totals = Counter()
            details = []
            for pair in json.loads(raw_cases):
                correct = []
                for case in pair["pair"]:
                    turns = case["turns"]
                    messages = [{"role": "user", "content": turn} for turn in turns]
                    body = {"messages": messages} if route == live.ROUTES[0] else {
                        "history": messages[:-1], "question": turns[-1]
                    }
                    status, reply = live.call(origin, route, body)
                    parts = reply.get("parts") or [reply]
                    totals["requests"] += 1
                    totals["http_200"] += status == 200
                    totals["aligned"] += len(parts) == len(case["asks"])
                    passed = status == 200 and len(parts) == len(case["asks"])
                    for ordinal, expected in enumerate(case["asks"]):
                        part = parts[ordinal] if ordinal < len(parts) else {}
                        cites = part.get("citations", ())
                        ref = expected.get("ref")
                        want = {ref} if ref else set()
                        passed_part = (part.get("action") == expected["action"]
                                       and {c["id"] for c in cites} == want)
                        totals["wrong_references"] += len({c["id"] for c in cites} - want)
                        if ref:
                            totals["evidence_total"] += 1
                        if ref and passed_part:
                            cite = cites[0]
                            fact = frozen["answer_fact_values"][ref]
                            url = "/api/evidence?" + urlencode({"id": ref, "version": cite["version"]})
                            code, evidence = live.call(origin, url)
                            record = evidence.get("source_record", {})
                            passed_part = (code == 200 and record.get("source_sha256") == fact["source_sha256"]
                                           and evidence.get("source_section") == fact["source_section"])
                            totals["evidence_exact_and_readable"] += passed_part
                        passed = passed and passed_part
                    correct.append(passed)
                totals["pairs"] += 1
                totals["complete_pairs"] += all(correct)
                details.append({"id": pair["id"], "complete": all(correct), "cases": correct})
            results[route] = {"counts": dict(totals), "details": details}
    report = {"suite_sha256": frozen["cases_sha256"], "scope": "opened three-family comparison, v136, two rules endpoints",
              "routes": results}
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
    print(json.dumps({route: data["counts"] for route, data in results.items()}))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
