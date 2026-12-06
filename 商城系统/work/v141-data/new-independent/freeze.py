"""Freeze fresh speech over reused, signed public manufacturer archives."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import unicodedata

HERE = Path(__file__).resolve().parent
WORK = HERE.parent.parent
SITE = WORK / "v133-astra-compiled-source-runtime/shopfaq"
PRIOR = WORK / "v133-independent-certified"
sys.path.insert(0, str(WORK / "v134-external-acceptance"))
from retrieval import installed_records


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    payload = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if path.exists() and path.read_bytes() != payload:
        raise ValueError(f"Frozen data changed: {path}")
    path.write_bytes(payload)
    return sha256(payload).hexdigest()


def normal(text):
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold() if ch.isalnum())


def main():
    records = installed_records(SITE)
    prior_cases = load(PRIOR / "cases.json")
    v140 = WORK / "v140-commerce-context/first-full/catalogue.json"
    locked = load(v140)
    manifest = load(HERE.parent / "receipt.json")
    excluded_hashes = set(manifest["verified_raw_archives"])
    seen = set()
    seen_final = set()
    for subset in ("train", "dev", "test", "train-synthetic"):
        for raw in (HERE.parent / f"{subset}.jsonl").read_bytes().splitlines():
            row = json.loads(raw)
            turns = row["turns"]
            seen.add(tuple(map(normal, turns)))
            seen_final.add(normal(turns[-1]))
    for case in prior_cases:
        for member in case["pair"]:
            seen.add(tuple(map(normal, member["turns"])))
            seen_final.add(normal(member["turns"][-1]))
    for raw in (WORK / "v133-astra-frozen-size-test/inputs-8.jsonl").read_bytes().splitlines():
        row = json.loads(raw)
        seen.add(tuple(map(normal, row["turns"])))
        seen_final.add(normal(row["turns"][-1]))

    archived = {}
    groups = []
    existing_originals = load(PRIOR / "freeze.json")["official_source_documents"]
    for publisher, key, accepted, pending, final, ref, *extra in load(HERE / "authored.json"):
        seed = sha256((publisher + "/" + key).encode()).hexdigest()[:12]
        identifier = f"v141-hold/{seed}"
        ref = "PUBLIC/" + ref
        source = records[ref]
        digest = source["document_sha256"]
        document = next(o for o in existing_originals.values() if o["sha256"] == digest)
        location = WORK.parent / document["archive"]
        assert digest not in excluded_hashes
        assert sha256(location.read_bytes()).hexdigest() == digest
        for route, products in locked.items():
            assert any(leaf["refs"] == [ref] and leaf["verified"]
                       and leaf["readback"]["sha"] == digest
                       for product in products for leaf in product["leaves"]), (ref, route)
        archived[source["source_record"]] = {
            "sha256": digest, "archive": document["archive"],
            "url": document["url"], "historically_used": True,
        }
        assert normal(final) not in seen_final, identifier
        seen_final.add(normal(final))
        pair = []
        for history, action, target in ((accepted, "answer", ref), (pending, "clarify", None)):
            turns = [history, *extra] if action == "answer" else [history]
            turns.append(final)
            normalized = tuple(map(normal, turns))
            assert normalized not in seen, identifier
            seen.add(normalized)
            pair.append(dict(turns=turns, asks=[dict(anchor=final, action=action, ref=target)]))
        groups.append(dict(id=identifier, publisher=publisher,
                           provenance="new_human_review_pending_authored_dialogues_existing_public_sources",
                           pair=pair))
    assert len(groups) == 20
    assert len({g["id"] for g in groups}) == len(groups)
    suite = save(HERE / "cases.json", groups)
    receipt = {
        "groups": len(groups), "dialogues": 2 * len(groups),
        "gold_answer": len(groups), "gold_clarify": len(groups),
        "groups_by_publisher": dict(Counter(g["publisher"] for g in groups)),
        "originals": archived, "cases_sha256": suite,
        "authored_sha256": sha256((HERE / "authored.json").read_bytes()).hexdigest(),
        "historical_signed_check_sha256": sha256(v140.read_bytes()).hexdigest(),
        "same_final_clause_within_pair": True,
        "exact_normalized_final_duplicates_with_verified_local_panels": 0,
        "complete_dialogue_duplicates_with_verified_local_panels": 0,
        "original_hash_overlap_with_v141_train_dev_test": 0,
        "real_customer_dialogues": 0,
        "independent_human_review_completed": False,
    }
    print(save(HERE / "freeze.json", receipt), suite)


if __name__ == "__main__":
    main()
