"""Read-only conflict check for all returned manufacturer rows in a reviewed archive."""
import re
from catalogue_adjudication import PUBLIC_TOPICS
from catalogue_question_positions import positions
from catalogue_reviewed_request import ReviewedRequest
from catalogue_reviewed_terms import INACTIVE, NEG, POS
from inquiry_parts import active_customer_text
from product_guidance import norm


CLAUSE=re.compile(r"[^。；;？，,？！?!\n]+")
MEMBER_OPERATOR=re.compile(r"^(?:"+NEG+"|"+POS+")")
OPERATION=re.compile(r"(?:刚|后来|已经|又|另外|另行)?(?:加|装|换|拆|卸|改|接|移|锯|截|裁)(?:了|过|上了|下了|掉了)")
PERSONAL=re.compile(r"我(?:自己|手里|手上|这边|这[台把件只个辆套本]|买的|收到的|那[台把件只个辆套本])|自己的(?:那|这)")
DOCUMENT=re.compile(r"厂家|制造商|原厂|出厂|原配|厂方|厂商|官网|官方|规格书|原表|标称")
FORMER=re.compile(r"(?:已(?:经)?|刚才|之前|先前)(?:看过|看了|抄过|问过|查过|登记过)|(?:上一|先前那)(?:栏|项|问)")
NEGATED=re.compile(r"(?:不(?:算|含|计|问|考虑|要|用)|别(?:算|用)|去掉|除去|排除)\s*$")


def present(term,text):
    return any(not NEGATED.search(text[:m.start()]) for m in re.finditer(re.escape(term),text,re.I))


def fulfilled_member(group,pieces):
    # Derive the member only from a set of complete archive-approved predicates.
    # A buyer who later mentions that member with an unrecognised or opposite
    # operation invalidates the earlier affirmative witness.
    parsed=[MEMBER_OPERATOR.match(term) for term in group]
    if not group or not all(parsed):return True
    names={term[m.end():] for term,m in zip(group,parsed)}
    if len(names)!=1:return True
    member=names.pop()
    if not member:return True
    last=next((text for text in reversed(pieces) if member in text),None)
    if last is None:return False
    return (not INACTIVE.search(last) and not FORMER.search(last)
            and any(present(term,last) for term in group))


class FinalPublicScope:
    def __init__(self,judge,path):
        archive=ReviewedRequest(judge,path)
        if archive.frames:raise ValueError("A final source guard must not contain buyer interpretations")
        self.by_product=archive.by_product
        self.by_ref={r["ref"]:r for rows in self.by_product.values() for r in rows}
        for row in self.by_ref.values():
            if not isinstance(row.get("archive_terms",{}).get("required_groups"),list):
                raise ValueError("Missing reviewed source roles")

    def conflicts(self,judge,target,turns,layout,index):
        sku=target["product_id"]
        raw=turns[-1]
        cell=layout[index]
        current=raw[slice(*cell.host)]
        if sum(q.host==cell.host for q in layout)>1:
            current=raw[slice(*cell.target)]
        parts=[*turns[:-1],*(raw[a:b] for a,b in cell.premises)]
        history=[]
        for turn in parts:
            for m in CLAUSE.finditer(active_customer_text(turn)):
                text=m[0]
                owners={key for _,_,keys in judge.catalogue._dialogue_mentions(norm(text)) for key in keys}
                if not owners or sku in owners:history.append(text)
        chunks=[m[0] for m in CLAUSE.finditer(active_customer_text(current))]
        pieces=[*history,*chunks]
        if not pieces:return False
        terms=target["archive_terms"]
        # A separately named published subject of the same quantity must not be
        # replaced by this row's more generic owner (e.g. equipment / shipment).
        if not terms["subject"] and any(other["measure"]==target["measure"] and other["subject"]!=target["subject"]
                and any(present(term,current) for term in other["archive_terms"]["subject"])
                and not any(present(term,current) for term in terms["subject"])
                for other in self.by_product[sku]):
            return True
        if any(not fulfilled_member(group,pieces) for group in terms["required_groups"]):
            return True
        altered=any(PERSONAL.search(t) and OPERATION.search(t) for t in pieces)
        # Attribute questions about a specific modified item require a measured
        # instance. A sibling explicitly asking for a manufacturer's publication
        # can keep its independent result.
        if altered and PERSONAL.search(current) and not DOCUMENT.search(current):
            return True
        return False

    def apply(self,judge,commerce,route,payload,reply):
        old=reply.get("parts") or [reply]
        if not all(p.get("topic") in PUBLIC_TOPICS for p in old):return reply
        if not any(c.get("id","").removeprefix("PUBLIC/") in self.by_ref for p in old for c in p.get("citations",[])):
            return reply
        msgs=payload.get("messages") if route=="/api/chat" else [*payload.get("history",[]),{"role":"user","content":payload.get("question","")}]
        if not isinstance(msgs,list):return reply
        turns=[m["content"] for m in msgs if isinstance(m,dict) and m.get("role")=="user" and isinstance(m.get("content"),str)]
        if not turns:return reply
        layout=positions(turns,combine_axes=judge.quantity_source,project_pairs=judge.frames is not None)
        if not layout or len(layout)!=len(old):return reply
        kept=[]
        for i,part in enumerate(old):
            reviewed=[self.by_ref[c["id"][7:]] for c in part.get("citations",[])
                      if c.get("id","").startswith("PUBLIC/") and c["id"][7:] in self.by_ref]
            if any(self.conflicts(judge,row,turns,layout,i) for row in reviewed):
                denied=judge.catalogue._reply("uncovered","现有原厂资料不能核实这项设定下的数值。",missing=["applicable_source"])
                if "span" in part:denied["span"]=part["span"]
                kept.append(denied)
            else:kept.append(part)
        if kept==old:return reply
        result=commerce._public_catalogue_response(dict(facts={},parts=kept))
        if "public_question_plan" in reply:result["public_question_plan"]=reply["public_question_plan"]
        if route=="/api/commerce/knowledge":result.update(decision="multi_scope" if len(kept)>1 else "uncovered",strategy="rules")
        return result
