"""Send all offered questions before opening any answer labels for analysis."""
from collections import Counter
from pathlib import Path
import json
import sys
from verify import HERE, WORK, service, live, body
from urllib.parse import urlencode

SOURCE=WORK/"v133-astra-source-conditioned-data"


def collect(directory):
    directory.mkdir(parents=True,exist_ok=False)
    rows=list(map(json.loads,(SOURCE/"inputs.jsonl").read_bytes().splitlines()))
    with service(directory) as url,(directory/"raw.jsonl").open("x",encoding="utf8") as out:
        for route in live.ROUTES:
            evidence={}
            for case in rows:
                turns=case["turns"]
                status,first=live.call(url,route,body(route,turns))
                part=(first.get("parts") or [first])[0]
                options=part.get("facts",{}).get("source_options",{}).get("questions",[])
                result=[]
                for q in options:
                    code,reply=live.call(url,route,body(route,[*turns,q]))
                    parts=reply.get("parts") or [reply]
                    refs={c["id"]:c for c in live.cites(reply)}
                    if len(parts)==1 and len(refs)==1:
                        ref,cite=next(iter(refs.items()))
                        if ref not in evidence:
                            ok,e=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=cite["version"])))
                            stale,_=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=cite["version"]+"-stale")))
                            evidence[ref]=(ok,stale,e.get("source_section"),e.get("source_record",{}).get("source_sha256"))
                        ev=evidence[ref]
                    else:
                        ev=None
                    result.append(dict(question=q,code=code,action=parts[0].get("action"),refs=list(refs),evidence=ev,
                                       text=parts[0].get("text"),proof=parts[0].get("facts",{}).get("native_archive")))
                out.write(json.dumps(dict(id=case["id"],route=route,http=status,original_action=part.get("action"),
                               original_refs=list({c["id"] for c in live.cites(first)}),options=result),ensure_ascii=False)+"\n")
                out.flush()


def score(directory):
    rows=list(map(json.loads,(directory/"raw.jsonl").read_bytes().splitlines()))
    labels={r["id"]:r for r in map(json.loads,(SOURCE/"labels.jsonl").read_bytes().splitlines())}
    archive={r["ref"]:r for r in map(json.loads,(WORK/"v133-astra-compiled-source-runtime/shopfaq/supplemental/source-scope.jsonl").read_bytes().splitlines())}
    archive_dir=WORK/"v133-astra-compiled-source-runtime/shopfaq/supplemental"
    doc_records=json.loads((archive_dir/"catalogue-records.json").read_bytes())["documents"]
    facts={"PUBLIC/"+r["id"]:r for r in map(json.loads,(archive_dir/"facts.jsonl").read_bytes().splitlines())}
    sys.path[:0]=[str(WORK/"v133-astra-compiled-source-runtime/shopfaq"),str(WORK/"v133-astra-open-archive-check")]
    from grounded import AXIS, DOC, FIELD, SUBJECT, axis_text
    totals={}
    for route in live.ROUTES:
        count=Counter()
        for r in rows:
            if r["route"]!=route:
                continue
            label=labels[r["id"]]
            expected=label.get("public_ref")
            count["first_requests"]+=1
            count["first_http_200"]+=r["http"]==200
            count["first_with_menu"]+=bool(r["options"])
            count[label["judgment"]+"_with_menu"]+=bool(r["options"])
            found=False
            for selection in r["options"]:
                count["followup_submitted_all_choices"]+=1
                count["followup_http_200"]+=selection["code"]==200
                proof=selection["proof"] or {}
                refs=selection["refs"]
                if len(refs)!=1:
                    count["followup_uncited"]+=not refs
                    continue
                source=archive.get(refs[0])
                readback=(source and selection["evidence"]==[200,404,source["locator"],source["document_sha256"]]
                          and source["normalized_value"] in selection["text"] and source["unit"] in selection["text"]
                          and proof.get("scope_method")=="confirmed_complete_question" and proof.get("source_ref")==refs[0]
                          and proof.get("source_sha256")==source["document_sha256"])
                count["archived_readbacks"]+=bool(readback)
                matches=False
                if source:
                    labels_from_row=[facts[refs[0]]["product_name"],SUBJECT[source["subject"]],FIELD[source["measure"]],
                                     DOC[doc_records[source["document"]]["publication"]]]
                    labels_from_row.extend(axis_text(key,value) for key,value in source["axes"].items())
                    canonical="请单独核对这条厂家标称规格："+"｜".join(labels_from_row)+"，原件给出的数值是多少？"
                    matches=selection["question"]==canonical
                count["selected_question_matches_returned_row"]+=bool(matches and readback)
                found|=bool(matches and readback and refs[0]==expected)
            if expected:
                count["supported"]+=1
                count["offered_and_verified_expected_if_user_selected_matching_question"]+=found
        totals[route]=dict(count)
    live.write(directory/"score.json",totals)
    print(json.dumps(totals))


if __name__=="__main__":
    dest=Path(sys.argv[2]).resolve()
    if sys.argv[1]=="collect":
        collect(dest)
    score(dest)
