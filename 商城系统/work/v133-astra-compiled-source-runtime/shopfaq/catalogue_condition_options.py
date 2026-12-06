"""Ask about a buyer-named, unresolved source axis; prove a settled sibling independently."""
from collections import defaultdict
import re

from catalogue_adjudication import physical, PRIVATE_SOURCE
from catalogue_candidate_plan import SECRET
from catalogue_document_integrity import permits,requests
from catalogue_native_grounding import indexed_hits,raw_scope
from catalogue_objects import WITHDRAW
from public_scope_shadow import ORDER_REFERENCE,PRIVATE


# Apply selection language only to a pair of incompatible, source-verified options.
# An unqualified statement of uncertainty never creates a factual permission.
PENDING=re.compile(r"还是|二选一|没(?:有)?(?:定|决定|确定|选好|想好)|未(?:定|决定|确定)|尚未选|待定|不确定|不清楚")
NONACTIVE=re.compile(r"如果|假如|假设|举例|比如|引用|对方|同事|别人|[“”「」]")


class ConditionOptions:
    def __init__(self,native):
        self.native=native
        self.by_sku={}
        for sku,rows in native.archive.rows.items():
            self.by_sku[sku]={record["ref"]:record for record,_ in rows}

    def query(self,sku,text):
        records=self.by_sku[sku]
        return [(e,a,b) for e in self.native.lexemes if e["source_ref"] in records
                for a,b in indexed_hits(text,e["term"])]

    def requested(self,sku,text,hits):
        rows=self.by_sku[sku]
        nominated={e["source_ref"] for e,_,_ in hits if e["role"]=="measure"}
        nominated.update(ref for ref,record in self.native.by_product[sku].items()
                         if any(list(indexed_hits(text,name)) for name in [record["label"],*record.get("field_aliases",[])]))
        return {(rows[r]["subject"],rows[r]["measure"]) for r in nominated}

    def read(self,sku,turns,layout,index):
        cell=layout[index]
        if cell.host!=cell.target or cell.predicate!=cell.target:
            return None,None
        if any(SECRET.search(t) or PRIVATE.search(t) or ORDER_REFERENCE.search(t) for t in turns):
            return None,None
        ask=turns[-1][slice(*cell.target)]
        pieces=[*turns[:-1],*(turns[-1][slice(a,b)] for a,b in cell.premises),ask]
        if any(physical(t) or PRIVATE_SOURCE.search(t) or WITHDRAW.search(t) or NONACTIVE.search(t) for t in pieces):
            return None,None
        question_roles=self.requested(sku,ask,self.query(sku,ask))
        if len(question_roles)>1:
            return None,None
        final_selectors=requests(self.native.judge.catalogue,turns,sku,index+1)
        rows={ref:r for ref,r in self.by_sku[sku].items() if not question_roles
              or (r["subject"],r["measure"]) in question_roles}
        rows={ref:r for ref,r in rows.items() if permits(self.native.judge.catalogue.catalogue_records[ref[7:]],final_selectors)}
        # Later evidence of a selection or a different question wins over a
        # previously unresolved choice. A property-free pronoun can inherit
        # only an explicit choice with exactly one requested subject+measure.
        for piece in reversed(pieces):
            candidates=self.query(sku,piece)
            roles=self.requested(sku,piece,candidates)
            if roles and question_roles and not roles & question_roles:
                continue
            grouped=defaultdict(lambda:defaultdict(dict))
            for e,a,b in candidates:
                ref=e["source_ref"]
                if ref not in rows or e["role"]!="axis":continue
                row=rows[ref]
                if row["axes"].get(e["key"])!=e["value"]:continue
                key=(row["subject"],row["measure"],e["key"])
                grouped[key][e["value"]][ref]=(e["term"],a,b)
            pairs=[(key,alternatives) for key,alternatives in grouped.items() if len(alternatives)==2]
            if PENDING.search(piece) and len(pairs)==1 and (question_roles or len(roles)==1):
                (sub,quantity,key),alternatives=pairs[0]
                if roles and (sub,quantity) not in roles:continue
                spans=[sorted(by_ref.values(),key=lambda v:(v[1],-len(v[0])))[0]
                       for by_ref in alternatives.values()]
                spans.sort(key=lambda v:v[1])
                if spans[0][2]>spans[1][1]:return None,None
                names=[piece[a:b] for _,a,b in spans]
                response=self.native.judge.catalogue._reply("clarify",
                    f"这项要按哪一种口径查？请确认「{names[0]}」或「{names[1]}」。",sku,missing=[key])
                return response,None
            if PENDING.search(piece) and (grouped or roles):return None,None
            if grouped and any(len(v)>1 for v in grouped.values()):return None,None
            if grouped and any(len({r["axes"].get(k[2]) for r in rows.values() if
                                    (r["subject"],r["measure"])==k[:2] and k[2] in r["axes"]})>1 for k in grouped):
                break
        # Deterministic proposal for a fully witnessed source question; the caller
        # still applies its original raw scope, document and physical evidence gates.
        if len(question_roles)!=1:return None,None
        validation,_=raw_scope(self.native.judge.catalogue,sku,turns,layout,index,None,
                               self.native.lexemes,self.native.by_product[sku])
        if validation is None:return None,None
        hits,_,_=validation
        docs={e["value"] for e,_,_,_ in hits if e["role"]=="document"}
        if len(docs)>1:return None,None
        atoms=sorted({(e["key"],e["value"],t,a,b) for e,t,a,b in hits if e["role"]=="axis"},key=str)
        subject,measure=next(iter(question_roles))
        return None,dict(subject=subject,measure=measure,document=next(iter(docs),"any"),reading="nominal",
                         axes={},open_conditions=atoms,
                         review_state={"buyer_uncertain":False,"legacy_unsupported":False,"unclassified":False})
