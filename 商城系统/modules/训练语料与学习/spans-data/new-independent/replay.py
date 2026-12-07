"""Replay the frozen holdout through both public HTTP routes and score first replies."""
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
from contextlib import nullcontext

HERE = Path(__file__).resolve().parent
WORK = HERE.parent.parent


def main(output, url=None):
    suite = (HERE / "cases.json").read_bytes()
    freeze = json.loads((HERE / "freeze.json").read_bytes())
    if sha256(suite).hexdigest() != freeze["cases_sha256"]:
        raise ValueError("Frozen evaluation changed")
    groups = json.loads(suite)
    spec = importlib.util.spec_from_file_location("v140_verify", WORK / "v140-commerce-context/verify.py")
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)
    output.mkdir(parents=True, exist_ok=False)
    observations = []
    results = {}
    with (nullcontext(url) if url else harness.service(output)) as target:
        for route in harness.live.ROUTES:
            counts = Counter({name: 0 for name in ("requests", "http_200", "direct_exact",
                              "correct_clarify", "wrong_citation_requests", "perfect_pairs")})
            cache = {}
            source_fields = harness.before.fields()
            for group in groups:
                correct = []
                for index, member in enumerate(group["pair"]):
                    status, reply = harness.live.call(target, route, harness.body(route, member["turns"]))
                    expected = member["asks"][0]
                    parts = harness.before.summarize(reply, target, cache, source_fields)
                    selected = parts[0] if len(parts) == 1 else {}
                    references = [ref for part in parts for ref in part.get("refs", ())]
                    target_ref = expected["ref"]
                    wrong = bool(set(references) - ({target_ref} if target_ref else set()))
                    exact = (status == 200 and not wrong and selected.get("action") == "answer"
                             and selected.get("refs") == [target_ref]
                             and selected.get("verified_refs") == [target_ref]) if target_ref else False
                    clarify = (status == 200 and selected.get("action") == "clarify" and not references
                               and not target_ref)
                    correct.append(exact or clarify)
                    counts["requests"] += 1
                    counts["http_200"] += status == 200
                    counts["direct_exact"] += exact
                    counts["correct_clarify"] += clarify
                    counts["wrong_citation_requests"] += wrong
                    observations.append(dict(route=route, id=group["id"], arm=index, status=status,
                                             action=selected.get("action"), refs=references,
                                             verified_refs=selected.get("verified_refs", []),
                                             correct=correct[-1]))
                counts["perfect_pairs"] += all(correct)
            results[route] = dict(counts)
    harness.live.write(output / "observations.json", observations)
    harness.live.write(output / "score.json", {"cases_sha256": freeze["cases_sha256"],
                      "answer_denominator_per_route": 20, "clarify_denominator_per_route": 20,
                      "routes": results})
    print(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2] if len(sys.argv) > 2 else None)
