"""The same six public, non-answer metadata fields for training and live ranking."""
import hashlib
import json
from pathlib import Path
import re


PROFILE_SHA256="029497f74f0e196a595a1e8ae16c3276aea4f673ec95ae016340d0408c168114"


def candidate_text(product_name,label,subject,relation,conditions,publication):
    def atom(v):
        if type(v) is bool:
            return "true" if v else "false"
        if isinstance(v,(str,int,float)) and str(v).strip() and "\n" not in str(v):
            return str(v)
        raise ValueError("Invalid condition atom")
    content=" | ".join(f"{k}={atom(conditions[k])}" for k in sorted(conditions)) or "无"
    fields=[("商品",product_name),("字段",label),("对象",subject),("关系",relation),("条件",content),("资料",publication)]
    if any(not isinstance(v,str) or not v.strip() or any(x in v for x in "\r\n") for _,v in fields):
        raise ValueError("Invalid candidate metadata")
    return "\n".join(k+" "+v for k,v in fields)


def load_candidates(site):
    """Return PUBLIC/id -> {id,text,product_id,kind} for the installed 198-row profile.

    Source selectors describe the filed record. They never establish that the
    user selected that row, and an absent structured selector is not authority.
    """
    site=Path(site)
    raw=(site/"native-catalogue-profile.json").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PROFILE_SHA256:
        raise ValueError("Unrecognized installed catalogue profile")
    def read(info):
        data=(site/info["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest()!=info["sha256"]:
            raise ValueError("Corrupt catalogue input "+info["path"])
        return data
    rows={}
    identical={}
    for layer in json.loads(raw)["catalogues"]:
        facts=list(map(json.loads,read(layer["facts"]).splitlines()))
        docs=json.loads(read(layer["records"]))["documents"]
        contracts={}
        if "contracts" in layer:
            contracts={c["fact_id"].removeprefix("PUBLIC/"):c for c in json.loads(read(layer["contracts"]))["contracts"]}
        elif layer["facts"]["path"].startswith("supplemental/"):
            raw_scope=(site/"supplemental/source-scope.jsonl").read_bytes()
            if hashlib.sha256(raw_scope).hexdigest()!="cab0b63bbf1da15dd7e257f3bea43ea63852fdf6eca85f94312c9a3dac4e767a":
                raise ValueError("Unrecognized supplemental scope")
            contracts={r["ref"].removeprefix("PUBLIC/"):r for r in map(json.loads,raw_scope.splitlines())}
        for r in facts:
            identifier=r["id"]
            record=docs[r["source_record"]]
            if record["issuer"]!="manufacturer":
                raise ValueError("Unexpected issuer")
            c=contracts.get(identifier)
            if c and "relation" in c:
                subject,relation,conditions=c["subject"],c["relation"],c["conditions"]
                kind="field_contract"
            elif c:
                subject,relation,conditions=c["subject"],c["measure"],c["axes"]
                kind="archive_scope"
            else:
                sr=r["scope_proof"]
                selection=sr.get("selection",{})
                subject,relation,conditions=sr["subject"],sr["kind"],({selection["axis"]:selection["value"]} if selection else {})
                kind="legacy_scope"
            ref="PUBLIC/"+identifier
            if ref in rows:
                raise ValueError("Duplicate candidate")
            # A publication can name a field with the literal answer. Prefer
            # the generic stored field name there; the answer is never copied.
            label=r["label"] if r["label"].casefold()!=r["value"].casefold() else r["field"]
            rows[ref]=dict(id=ref,text=candidate_text(r["product_name"],label,subject,relation,conditions,record["publication"]),
                           product_id=r["product_id"],kind=kind)
            identical.setdefault((r["product_id"],rows[ref]["text"]),[]).append((ref,r["field"]))
    for group in identical.values():
        if len(group)<2:
            continue
        fields=[field for _,field in group]
        if len(set(fields))!=len(group) or any(not re.fullmatch(r"[a-z][a-z0-9_]*",field) for field in fields):
            raise ValueError("Installed field metadata cannot distinguish colliding candidates")
        for ref,field in group:
            lines=rows[ref]["text"].splitlines()
            lines[1]+=" ["+field+"]"
            rows[ref]["text"]="\n".join(lines)
    if len({(r["product_id"],r["text"]) for r in rows.values()})!=len(rows):
        raise ValueError("Candidate identities remain ambiguous")
    return rows
