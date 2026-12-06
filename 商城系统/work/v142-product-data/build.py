"""Rebuild a training-only, source-bound supplier corpus with standard Python."""
from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from facts import BOARDS, DOCS, FACTS

HERE = Path(__file__).resolve().parent
HEX = lambda b: hashlib.sha256(b).hexdigest()


def dump(path, obj):
    path.write_bytes((json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode())


def lines(path, rows):
    path.write_bytes("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode())


def dialogue_key(turns):
    norm = ["".join(c for c in unicodedata.normalize("NFKC", t).casefold() if c.isalnum()) for t in turns]
    return HEX(json.dumps(norm, ensure_ascii=False).encode())


def inventory():
    facts = {}
    for symbol, spec in FACTS.items():
        doc = spec["doc"]
        meta = DOCS[doc]
        blob = (HERE / meta["file"]).read_bytes()
        assert HEX(blob) == meta["sha256"], doc
        text = blob.decode().splitlines()
        item, field = spec["selector"]
        if doc in BOARDS:
            section = ""
            hit = []
            for i, line in enumerate(text):
                if not line.startswith(" ") and line.endswith(":"):
                    section = line[:-1]
                    continue
                key, sep, value = line.strip().partition(": ")
                path_section = section if line.startswith(" ") else ""
                if (path_section,key) == (item, field) and sep:
                    hit.append((i,value.strip()))
            (i, value), = hit
            where = " / ".join(s for s in [item,field] if s)
        elif doc == "camera":
            header, = [line for line in text if line.startswith("|  | Camera Module")]
            names = [s.strip() for s in header.split("|")[2:]]
            i = text.index("| " + field) + 1 + names.index(item)
            value = text[i].removeprefix("| ").strip()
            where = f"Hardware specifications / {field} / {item}"
        else:
            if field == "Headers":
                start = text.index("[[pico2-variants]]" if item.startswith("Pico 2") else "[[pico1-variants]]")
                header_index = next(i for i in range(start,len(text)) if "|Wireless" in text[i])
                i = text.index("|Raspberry Pi *" + item + "*", header_index) + 2
            else:
                header_index = text.index("|Model|SoC|Memory|Storage")
                i = text.index("| Raspberry Pi " + item, header_index) + {"Memory":2,"Storage":3}[field]
            value = text[i].lstrip("| ").strip()
            where = "Models / " + item + " / " + field
        assert value and not value.startswith("|"), (symbol,value)
        slug = re.sub("[^a-z0-9]+","-",spec["product"].lower()).strip("-")
        ref = "PUBLIC/v142-" + slug + "-" + symbol
        pub = "manufacturer_technical_specification"
        cond = " | ".join(f"{k}={v}" for k,v in sorted(spec["conditions"].items())) or "无"
        card = "\n".join(" ".join(t) for t in [
            ("商品",spec["product"]), ("字段",spec["label"]), ("对象",spec["subject"]),
            ("关系",spec["relation"]),("条件",cond),("资料",pub)])
        facts[symbol] = dict(**spec,ref=ref,text=card,value=value,locator=where,
                             source_line=i+1,source_line_text=text[i].strip(),**meta)
        assert len(card.splitlines()) == 6
    assert len({f["ref"] for f in facts.values()}) == len(facts)
    assert len({f["text"] for f in facts.values()}) == len(facts)
    return facts


def unmark(s, turn):
    output = ""
    markers = []
    pos = 0
    for m in re.finditer(r"【([^】]+)】|『([^』]+)』|「([^」]+)」", s):
        output += s[pos:m.start()]
        marked = m.group(m.lastindex)
        markers.append(dict(text=marked, span=[turn,len(output),len(output)+len(marked)],
                            role={1:"mentioned",2:"decisive",3:"superseded_or_background"}[m.lastindex]))
        output += marked
        pos = m.end()
    return output + s[pos:], markers


# For two different owners with a shared requested property, point to the
# property in actual buyer speech. Same-owner groups resolve it in the middle turn.
SHARED_FIELDS = {
    "nano-port":"USB 插座", "nano-pwm":"同时工作的路数", "pico-generations":"板载存储",
    "pico-first-headers":"排针已经装好", "pico-second-headers":"排针状态",
    "camera-two-widths":"水平视角", "camera-focus":"对焦范围", "camera-video":"视频模式",
    "camera-mass":"公布的重量", "camera-mount":"镜头卡口", "camera-focal":"标称焦距"}


def locate(turns, phrase):
    hits = [(i,t.index(phrase)) for i,t in enumerate(turns) if phrase in t]
    (i, a), = hits
    return [i,a,a+len(phrase)]


def compile_rows(facts):
    blocks = re.split(r"\n\s*\n","\n".join(x for x in (HERE/"scenarios.txt").read_text(encoding="utf8").splitlines()
                                                 if not x.startswith("#")).strip())
    rows, side = [], []
    for block in blocks:
        header, prep, question, *arms = block.splitlines()
        group, first, second = header.split("|")
        pair = [facts[first],facts[second]]
        arm_names = {a.partition("|")[0] for a in arms}
        assert {"A","B"} <= arm_names and len(arm_names) == len(arms)
        for arm in arms:
            code, intervention = arm.split("|")
            turns, marks = [], []
            for i,t in enumerate((prep,intervention,question)):
                clean, annotations = unmark(t,i)
                turns.append(clean)
                marks.extend(annotations)
            decisive, = [m for m in marks if m["role"] == "decisive"]
            for m in marks:
                i,a,b = m["span"]
                assert turns[i][a:b] == m["text"]
            labels = {"A":["support","conflict"],"B":["conflict","support"],"W":["unknown"]*2,
                      "U":["unknown"]*2,"N":["no_evidence"]*2}[code]
            state = {"A":"confirmed","B":"confirmed_other","U":"unresolved","W":"withdrawn","N":"instance_requires_evidence"}[code]
            group_id = "v142-product/" + group
            key = group_id + "/" + code
            targets, candidates, spans, owner_anchors = [], [], {}, {}
            for f, label in zip(pair, labels):
                candidates.append(dict(id=f["ref"],text=f["text"],source_sha256=f["sha256"],source_record=f["doc"],
                                       label=label,supervised=True))
                if label == "support":
                    targets.append(f["ref"])
                    mentions = [m["span"] for m in marks if m["role"] == "mentioned" and m["text"] == f["product"]]
                    if len(mentions) != 1:
                        raise ValueError((group,f["product"],mentions))
                    selection = decisive["span"] if pair[0]["product"] != pair[1]["product"] else mentions[0]
                    owner_anchors = dict(owner_name=mentions[0],owner_selection=selection)
                    spans["owner"] = selection
                    spans["field"] = (locate(turns,SHARED_FIELDS[group]) if group in SHARED_FIELDS else decisive["span"])
                    # Axis selection is itself explicit for these two groups.
                    if group in ("camera-view-axis","nano-current-direction"):
                        spans["condition"] = decisive["span"]
            candidates.sort(key=lambda c: HEX((key+" "+c["id"]).encode()))
            focus = [2,0,len(question)]
            rows.append(dict(id=key,group=group_id,turns=turns,focus=focus,
                families=sorted({f["family"] for f in pair}),original_documents=sorted({f["sha256"] for f in pair}),
                publishers=sorted({f["publisher"] for f in pair}),provenance="synthetic_reviewed_train_only",candidates=candidates))
            side.append(dict(id=key,group=group_id,state=state,state_span=decisive["span"],focus=focus,
                             spans=spans,**owner_anchors,selected_evidence=targets,
                             dialogue_sha256=dialogue_key(turns),state_mentions=marks))
    assert len({r["id"] for r in rows}) == len(rows)
    assert len({dialogue_key(r["turns"]) for r in rows}) == len(rows)
    return rows,side


def seal_exclusions():
    data = HERE.parent/"v141-data"
    docs, families, issuers, exact, final = set(),set(),set(),set(),set()
    for split in ("dev","test"):
        for r in map(json.loads,(data/(split+".jsonl")).read_bytes().splitlines()):
            docs.update(r["original_documents"])
            families.update(s.casefold() for s in r["families"])
            issuers.update(s.casefold() for s in r["publishers"])
            exact.add(dialogue_key(r["turns"]))
            final.add(dialogue_key([r["turns"][-1]]))
    # Also establish that the source anchors really are new with respect to
    # the training base. Only hashes are included in the portable audit.
    for split in ("train","train-synthetic"):
        for r in map(json.loads,(data/(split+".jsonl")).read_bytes().splitlines()):
            docs.update(r["original_documents"])
    freeze=json.loads((data/"new-independent/freeze.json").read_bytes())
    docs.update(item["sha256"] for item in freeze["originals"].values())
    old=HERE.parent/"v133-a100-data-expansion/root/extracted-release/ShopFAQ-A100/sources/source-scope.jsonl"
    docs.update(r["document_sha256"] for r in map(json.loads,old.read_bytes().splitlines()))
    def walks(x):
        if isinstance(x,dict):
            if isinstance(x.get("turns"),list) and all(isinstance(t,str) for t in x["turns"]):
                yield x["turns"]
            for v in x.values(): yield from walks(v)
        elif isinstance(x,list):
            for v in x: yield from walks(v)
    for file in [data/"new-independent/cases.json", HERE.parent/"v133-independent-certified/cases.json",
                 HERE.parent/"v133-astra-source-conditioned-data/inputs.jsonl"]:
        raw = file.read_bytes()
        obj = list(map(json.loads,raw.splitlines())) if file.suffix == ".jsonl" else json.loads(raw)
        for turns in walks(obj):
            exact.add(dialogue_key(turns))
            final.add(dialogue_key([turns[-1]]))
    issuers.update({"sony","cisco","steelcase","osprey","haworth","delonghi","de’longhi","de'longhi","humanscale","tp-link"})
    return dict(document_sha256=sorted(docs),families=sorted(families),publishers=sorted(issuers),
                dialogue_digests=sorted(exact),final_digests=sorted(final))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--refresh-exclusions",action="store_true")
    args=parser.parse_args()
    exclusion_file = HERE/"exclusions.json"
    if args.refresh_exclusions: dump(exclusion_file,seal_exclusions())
    excluded=json.loads(exclusion_file.read_bytes())
    facts=inventory()
    rows, side=compile_rows(facts)
    for r in rows:
        assert not (set(r["original_documents"]) & set(excluded["document_sha256"]))
        assert not ({s.casefold() for s in r["families"]} & set(excluded["families"]))
        assert not ({s.casefold() for s in r["publishers"]} & set(excluded["publishers"]))
        assert dialogue_key(r["turns"]) not in excluded["dialogue_digests"]
        assert dialogue_key([r["turns"][-1]]) not in excluded["final_digests"]
    lines(HERE/"train-synthetic.jsonl",rows)
    lines(HERE/"train-spans.jsonl",side)
    lines(HERE/"evidence.jsonl",sorted(facts.values(),key=lambda f:f["ref"]))
    dump(HERE/"sources.json",DOCS)
    report=dict(rows=len(rows),groups=len({r["group"] for r in rows}),sku_count=len({f["product"] for f in facts.values()}),
                source_fields=len(facts),relation_count=len({f["relation"] for f in facts.values()}),documents=len(DOCS),
                families=sorted({f["family"] for f in facts.values()}),publishers=sorted({d["publisher"] for d in DOCS.values()}),
                labels=Counter(c["label"] for r in rows for c in r["candidates"]),states=Counter(s["state"] for s in side),
                literal_spans=sum(len(s["state_mentions"]) for s in side),protected_dialogues=len(excluded["dialogue_digests"]),
                protected_or_preexisting_sources=len(excluded["document_sha256"]),split="train_only",
                human_reviewers=0,real_customer_dialogues=0,new_holdout_dialogues=0,
                hashes={p:HEX((HERE/p).read_bytes()) for p in ("train-synthetic.jsonl","train-spans.jsonl","sources.json","evidence.jsonl","scenarios.txt","facts.py","build.py","exclusions.json")})
    dump(HERE/"receipt.json",report)
    print(json.dumps(report,ensure_ascii=False))


if __name__ == "__main__":
    main()
