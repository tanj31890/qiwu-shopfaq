"""Independent traversal of the exported records, reference cells and learner adapters."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent


def read(name):
    return [json.loads(line) for line in (HERE/name).read_bytes().splitlines()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--online", action="store_true", help="Fetch all seven original immutable revisions again")
    parser.add_argument("--workspace-adapters", action="store_true", help="Test the real v141/v142 model data adapters")
    parser.add_argument("--output",type=Path,help="Optional verification receipt")
    args = parser.parse_args()
    receipt = json.loads((HERE/"receipt.json").read_bytes())
    for name, expected in receipt["hashes"].items():
        assert sha256((HERE/name).read_bytes()).hexdigest() == expected, name
    rows, side, facts = map(read,["train-synthetic.jsonl","train-spans.jsonl","evidence.jsonl"])
    cites={f["ref"]:f for f in facts}
    by_id={s["id"]:s for s in side}
    groups=defaultdict(list)
    pointers=Counter()
    for row in rows:
        state=by_id[row["id"]]
        groups[row["group"]].append(row)
        assert "selected_evidence" not in row
        assert {c["id"] for c in row["candidates"] if c["label"]=="support"} == set(state["selected_evidence"])
        assert len(row["candidates"]) == len({c["id"] for c in row["candidates"]}) == 2
        for c in row["candidates"]:
            f=cites[c["id"]]
            assert f["sha256"]==c["source_sha256"] and f["sha256"] in row["original_documents"]
            assert c["text"]==f["text"] and "PUBLIC/" not in c["text"]
            blob=(HERE/f["file"]).read_bytes()
            assert sha256(blob).hexdigest()==f["sha256"]
            evidence=blob.decode().splitlines()[f["source_line"]-1].strip()
            assert evidence == f["source_line_text"] and f["value"] in evidence
        for role,(t,a,b) in state["spans"].items():
            assert 0 <= a < b <= len(row["turns"][t])
            pointers[role]+=1
        if state["selected_evidence"]:
            target=cites[state["selected_evidence"][0]]
            t,a,b=state["owner_name"]
            assert row["turns"][t][a:b]==target["product"]
            assert state["owner_selection"]==state["spans"]["owner"]
            if len({cites[c["id"]]["product"] for c in row["candidates"]})>1:
                assert state["owner_selection"][0] == 1 and state["owner_name"][0] == 0
                pointers["resolved_between_two_skus"]+=1
    for arms in groups.values():
        assert len({(r["turns"][0],r["turns"][-1]) for r in arms})==1
        assert len({r["turns"][1] for r in arms})==len(arms)
        winners=[tuple(by_id[r["id"]]["selected_evidence"]) for r in arms if by_id[r["id"]]["selected_evidence"]]
        assert len(winners)==len(set(winners))==2
    assert len({r[0]["turns"][-1] for r in groups.values()}) == len(groups)
    # Independently transcribed spot checks on row/column choice and qualifications.
    expected={"gm":"480 MHz","gs":"240 MHz","es":"40 mA","ei":"28 mA","ef":"128 Mbit (16 MB)",
              "bp":"all digital pins (4 at once)","ph":"Yes (presoldered)","pn":"No","p2m":"520 kB",
              "p2f":"4 MB","gcan":"Yes (requires an external transceiver).","sh":"66 degrees",
              "sv":"41 degrees","wh":"102 degrees","wf":"Approx 5 cm to ∞",
              "gz":"34 g (41 g with adaptor and dust cap)","hl":"C/CS- or M12-mount"}
    by_symbol={f["ref"].rsplit("-",1)[-1]:f["value"] for f in facts}
    assert all(by_symbol[k]==v for k,v in expected.items())
    results=dict(rows=len(rows),scenario_groups=len(groups),independent_cell_spotchecks=len(expected),spans=pointers,
                 source_sha_validated=len({f["sha256"] for f in facts}))
    if args.online:
        sources=json.loads((HERE/"sources.json").read_bytes())
        def reread(d):
            req=Request(d["url"],headers={"User-Agent":"ShopFAQ-source-verifier"})
            with urlopen(req,timeout=20) as res: raw=res.read()
            assert sha256(raw).hexdigest()==d["sha256"]
            return d["sha256"]
        with ThreadPoolExecutor(max_workers=4) as workers:
            results["live_source_byte_matches"]=len(set(workers.map(reread,sources.values())))
    if args.workspace_adapters:
        sys.path[:0]=[str(HERE.parent/"v141-training"),str(HERE.parent/"v142-state-training"),
                      str(HERE.parent/"v141-model-http")]
        from protocol import flatten
        from candidate_text import candidate_text
        from examples import audited_product
        for f in facts:
            assert candidate_text(f["product"],f["label"],f["subject"],f["relation"],f["conditions"],
                                  "manufacturer_technical_specification")==f["text"]
        load=audited_product(HERE/"train-synthetic.jsonl",HERE/"train-spans.jsonl")
        assert len(load)==len(flatten(rows,True,.35))==148
        assert all(len(r["spans"])>=2 for r in load if r["label"]=="support")
        results["v141_pairs"]=results["v142_pairs"]=len(load)
        results["cards_equal_shared_renderer"]=len(facts)
    if args.output:
        results["data_sha256"]=receipt["hashes"]["train-synthetic.jsonl"]
        results["span_sha256"]=receipt["hashes"]["train-spans.jsonl"]
        results["verification_code_sha256"]=sha256(Path(__file__).read_bytes()).hexdigest()
        args.output.write_bytes((json.dumps(results,indent=2,sort_keys=True)+"\n").encode())
    print(json.dumps(results,ensure_ascii=False))


if __name__=="__main__":
    main()
