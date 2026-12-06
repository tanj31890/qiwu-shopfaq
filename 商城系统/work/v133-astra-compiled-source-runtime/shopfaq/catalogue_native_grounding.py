"""Bind a proposed request to source-reviewed words and independently typed literals.

This is a deliberately closed buyer-side proof. Unknown material survives the
subtraction and prevents a release. The neural reader may propose any text but
cannot register a new meaning, unit, qualifier or product.
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from catalogue_adjudication import ASK, CONNECT, GRAM, REPORT, physical
from catalogue_question_positions import positions
from product_guidance import norm
from public_scope_shadow import ORDER_REFERENCE, PRIVATE
from catalogue_candidate_plan import SECRET


LEXEMES_SHA="06c028108a351dd534206e62cc9a9e70bf77e33710dea6338e21c1c3b05d065e"
PUBLIC_GRAMMAR=re.compile(
    rf"{REPORT}|{GRAM}|{CONNECT}|{ASK}|我(?:确认|核对|查|问)(?:的型号)?|型号|厂方|产品|请|查|"
    r"按|数值|数|条件|口径|范围|参数|里面|中|版|份|呢|吗|[\s，,。；;？?！!、：:“”「」]+",re.I)
NUMBERS=(("year",re.compile(r"(?<![0-9A-Za-z])([1-9]\d{3})\s*年")),
         ("month",re.compile(r"(?<!\d)(0?[1-9]|1[012])\s*月")),
         ("ambient_c",re.compile(r"(?<![\d.+−-])(-?\d+(?:\.\d+)?)\s*(?:°\s*C|℃|摄氏度)",re.I)))
NO_SCOPE=re.compile(r"未(?:确认|确定|核实)|还没|说不准|待定|不确定|不清楚|撤回|作废|如果|假如|实测|实际|改装")


def indexed_hits(text,term):
    if not term:return
    pattern=re.escape(term)
    if term[0].isascii() and term[0].isalnum():pattern=r"(?<![A-Za-z0-9])"+pattern
    if term[-1].isascii() and term[-1].isalnum():pattern+=r"(?![A-Za-z0-9])"
    for m in re.finditer(pattern,text,re.I):yield m.span()


def load_terms(path):
    raw=Path(path).read_bytes()
    if sha256(raw).hexdigest()!=LEXEMES_SHA:raise ValueError("Unapproved archive language review")
    return json.loads(raw)["entries"]


def raw_scope(catalogue,sku,turns,layout,index,frame,entries,declared):
    # An ambiguous shared predicate cannot establish a different source holder
    # for its second object. Leave those questions to the existing partitioner.
    cell=layout[index]; raw=turns[-1]
    if len(layout)>1 and (cell.predicate!=cell.target or cell.host!=cell.target):
        return None,"shared_or_unbound_predicate"
    if any(PRIVATE.search(t) or ORDER_REFERENCE.search(t) or SECRET.search(t) for t in turns):
        return None,"private_envelope"
    history=[(i,0,len(t)) for i,t in enumerate(turns[:-1])]
    pieces=history+[(len(turns)-1,a,b) for a,b in cell.premises]+[(len(turns)-1,*cell.host)]
    terms=[e for e in entries if e["source_ref"] in declared]
    hits=[];fields=set();markers=set()
    for t,a,b in pieces:
        chunk=turns[t][a:b]
        if physical(chunk) or NO_SCOPE.search(chunk):return None,"instance_or_unsettled"
        cover=bytearray(len(chunk))
        def mark(c,d):
            cover[c:d]=b"1"*(d-c)
        for item in terms:
            for c,d in indexed_hits(chunk,item["term"]):
                hits.append((item,t,a+c,a+d))
                mark(c,d)
        for label,refs in declared.items():
            # declared is ref -> reviewed catalogue row; the exact official
            # composite title may jointly witness a subject and its quantity.
            for term in {refs["label"],*refs.get("field_aliases",[])}:
                for c,d in indexed_hits(chunk,term):
                    if t==len(turns)-1 and cell.host[0]<=a+c<a+d<=cell.host[1]:fields.add(label)
                    mark(c,d)
        product=catalogue.products[sku]
        names={declared[next(iter(declared))]["product_name"],*declared[next(iter(declared))].get("aliases",[])}
        for name in names:
            for c,d in indexed_hits(chunk,name):mark(c,d)
        for key,rx in NUMBERS:
            for m in rx.finditer(chunk):
                value=m[1].lstrip("0") or "0" if key=="month" else m[1]
                hits.append((dict(role="axis",key=key,value=value),t,a+m.start(),a+m.end()))
                mark(*m.span())
        for m in PUBLIC_GRAMMAR.finditer(chunk):mark(*m.span())
        if any(v==0 for v in cover):return None,"unclassified_source_requirement"
    def typ(v):return type(v).__name__,str(v)
    seen={}
    for item,t,a,b in hits:
        if item["role"]=="axis":
            seen.setdefault(item["key"],set()).add(typ(item["value"]))
    if any(len(vals)>1 for vals in seen.values()):return None,"contradictory_original_axis"
    return (hits,fields,seen),"ok"
