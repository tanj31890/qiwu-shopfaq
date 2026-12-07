"""Verify suggested original positions by type before navigating a published source.

Positions are Python Unicode half-open offsets into buyer turns. A witness can
only select an already-sealed row. Conditions and publication checks still
run against the unchanged evidence and the original utterances.
"""
from dataclasses import dataclass
import re

from catalogue_context import Requirement, requirements
from catalogue_defined_field import DefinedFields
from catalogue_reading import CatalogueConstraints
from catalogue_scope_certificate import (
    CLAUSES, CONDITION, HARD, OWNER_AFTER, OWNER_BEFORE, PURPOSE, SOURCE_LEAD,
    SOURCE_STANCE, UNSAFE, accepted_condition, trimmed,
)
from catalogue_source_table import GLOSS, TableQuestion, TABLE_UNSAFE, norm_key
from catalogue_pdf_specs import PdfSpecQuestion
from product_guidance import norm


# A finite syntax for roles independent of the merchant and catalogue field.
# The residue may contain no free noun, unit, negation or other modifier.
DECLARATION = re.compile(
    r"(?:我(?:们)?|自己|现在|最终|最后|刚刚|刚|重新|已经|仍然|还是|明确|"
    r"确定|确认|选定|选择|改选|重选|核对|选|定为|型号|看|问|是|用|为|的|了|[ ：:\t])*"
)
ENDORSE = re.compile(r"(?:(?:我)?(?:已|已经|现在)?(?:确定|确认)(?:了)?|以(?:它|这个型号)为准)")
NEGATIVE = re.compile(r"没|未|不|假如|假设|如果|要是|是否|可能|同事|朋友|别人|举例|听说|据说|撤|取消|作废|改装|换过|改过|假定|个例|例如|[“”「」『』\"?？]")
DOC = re.compile(r"厂商|厂家|原厂|官方|出厂|标称|规格表|官网|说明书|手册|产品页|技术表|参数表")
NOMINAL_LEAD = re.compile(
    r"(?:(?:这|那|该)(?:一)?(?:款|台|个型号)|这一型号|它|请问|请|我想问|"
    r"按|按照|从|上|里|的|给的|写的|标的|列的|所载|记载|公布|标注|列出|采用|使用|用的|[ ：:，,\t])+"
)
ASK_PREFIX = re.compile(r"(?:是否(?:有|支持|具有)?|有无)")
ASK_SUFFIX = re.compile(r"(?:是多少|为多少|有多少|多少|是什么|是什么样|呢|吗|[ ?？。])+")
ORDINAL = re.compile(r"^(?:关于|其中|对)?第([一二三四五六七八1-8])(?:项|问|个问题)")
NUM = {s:i for i,s in enumerate("一二三四五六七八",1)}
source_words = re.compile(r"官网|网页|页面|产品页|资料页")
manual_words = re.compile(r"说明书|手册")
SAME_DOCUMENT=re.compile(r"(?:(?:仍|再)?按|从)?(?:同一份|同一版|同一张|刚才那份|先前那份)(?:原厂|官方|厂商)?(?:规格表|参数表|手册|说明书|产品页|资料|文档)(?:里的|上|里|中|的)?")
CAPABILITY = re.compile(r"(?:是否|能否|可否|能不能|可以|能|会|是否可以|是否能|是否会)")
UNARY_MODIFIER = {"automatic", "duplex"}


def printed_capability(spec):
    """A unary ability in an archived key, never a directed compatibility relation."""
    key=norm_key(spec["key"]).split()
    if (spec["projection"]!="whole" or spec.get("quote_only") or not 2<=len(key)<=4
            or len(set(key))!=len(key) or key[-1] not in {"printing","scanning","copying"}
            or not set(key[:-1])<=UNARY_MODIFIER):
        return None
    return key


def candidates_for_word(text,word):
    return sorted({m.span() for term in (word,*GLOSS.get(word,()))
                   for m in re.finditer(re.escape(term),text,re.I)})


def verify_capability(text,spec,proposals):
    """Check an untrusted phrase-role alignment independently of its generator."""
    words=printed_capability(spec)
    if not words or set(proposals)!=set(words)|{"operator"}:return False
    occupied=set()
    for word,(a,b) in proposals.items():
        if not 0<=a<b<=len(text) or occupied.intersection(range(a,b)):return False
        if word=="operator":
            if not CAPABILITY.fullmatch(text[a:b]):return False
        elif text[a:b].casefold() not in {s.casefold() for s in (word,*GLOSS.get(word,()))}:return False
        occupied.update(range(a,b))
    if any(not c.isspace() and i not in occupied for i,c in enumerate(text)):return False
    # A named operation is topicalized. The remaining unary qualifiers modify
    # that operation. No swapped agent/object or arbitrary bag of words.
    order=sorted(proposals,key=lambda k:proposals[k][0])
    return order==[words[-1],"operator",*words[:-1]]


def propose_capability(text,spec):
    words=printed_capability(spec)
    if not words:return None
    pieces={word:candidates_for_word(text,word) for word in words}
    pieces["operator"]=[m.span() for m in CAPABILITY.finditer(text)]
    if not all(len(items)==1 for items in pieces.values()):return None
    result={word:items[0] for word,items in pieces.items()}
    return result if verify_capability(text,spec,result) else None


@dataclass(frozen=True)
class Witness:
    turn: int
    start: int
    end: int
    role: str

    def coordinates(self):
        return {"turn":self.turn, "start":self.start, "end":self.end, "role":self.role}


@dataclass
class OriginalQuestion:
    sku: str
    turns: tuple
    anchors: list
    owners: list
    restrictions: list
    core: str
    local_original: str
    boolean_question: bool

    def matches(self, claim):
        # The original predicate body survives intact. Only a yes/no operator
        # may be separated, and only an actual Boolean publication licenses it.
        if (not isinstance(claim,TableQuestion) or claim.row["unit"]!="boolean"
                or claim.spec.get("quote_only") or TABLE_UNSAFE.search(self.local_original)):return False
        if self.boolean_question and claim.matches(self.core):return True
        return bool(propose_capability(self.core,claim.spec))

    def closed_claim(self,claim):
        # These two source contracts consume every remaining field character.
        # The other registered kinds keep their original authority route.
        return isinstance(claim,(TableQuestion,PdfSpecQuestion))

    def permits(self, catalogue, contract):
        fact=contract["fact_id"]
        row=catalogue.docs[fact]
        record=catalogue.catalogue_records[fact]
        if self.sku!=row["product_id"]:return False
        if not all(accepted_condition(s,contract) for s in self.restrictions):return False
        for w in self.anchors:
            raw=self.turns[w.turn][w.start:w.end]
            if w.role in {"other_explicit_ask","completed_published_field"}:continue
            if (not DefinedFields.edition_supported(raw,record)
                    or not CatalogueConstraints.from_request(norm(raw)).permits(row,None,record)
                    or not all(req.permits(catalogue,row) for req in requirements(raw,catalogue))):return False
            if w.role in {"source","prior_publication"} and (not Requirement(norm(raw),"document").permits(catalogue,row)
                    or source_words.search(raw) and record.publication!="product_page"
                    or manual_words.search(raw) and record.publication!="manual"):return False
        return True


class OriginalWitnesses:
    def __init__(self, certificates):
        self.names=certificates.names
        self.products=certificates.pattern

    def read(self, turns, layout, at, bound=None, completed=()):
        # Do not infer a single owner where multiple active objects or an
        # opaque shared premise can affect this subquestion.
        p=layout[at]
        raw=turns[-1]
        n=len(turns)-1
        if p.target!=p.predicate or p.target!=p.host:return None
        a,b=trimmed(raw,*p.target)
        if a==b:return None
        closed={s.turn for s in completed}
        segments=[(i,m.start(),m.end()) for i,t in enumerate(turns[:-1]) if i not in closed for m in CLAUSES.finditer(t)]
        if any(i not in closed and re.search(r"[?？]",t) for i,t in enumerate(turns[:-1])):return None
        hard=next((m for m in HARD.finditer(raw) if m.start()<=a and b<=m.end()),None)
        if not hard:return None
        assigned=set(range(a,b))
        for l,h in p.premises:
            assigned.update(range(l,h))
            segments.extend((n,l+m.start(),l+m.end()) for m in CLAUSES.finditer(raw[l:h]))
        if any(raw[k] not in " ，,。;；：:\t" and k not in assigned for k in range(hard.start(),hard.end())):return None
        for m in HARD.finditer(raw):
            l,h=trimmed(raw,*m.span())
            if not any(q.host[0]<=l and h<=q.host[1] for q in layout) and not any(x<=l and h<=y for x,y in p.premises):
                return None
        anchors=[];owners=[];ids=set();conditions=[]
        def add(i,l,h,role):
            if l<h:anchors.append(Witness(i,l,h,role))
        def owner(i,l,h):
            mention=turns[i][l:h];ids.add(self.names[mention.casefold()]);owners.append(mention)
            add(i,l,h,"catalogue_owner")
        for old in completed:
            for w in old.anchors:
                if w.role=="catalogue_owner":owner(w.turn,w.start,w.end)
                elif w.role=="source":anchors.append(w)
                elif w.role=="source_condition":return None
                elif w.role in {"boolean_operator","question_operator","field_and_arguments"}:
                    add(w.turn,w.start,w.end,"completed_published_field")
                else:anchors.append(w)
        for i,l,h in segments:
            l,h=trimmed(turns[i],l,h);part=turns[i][l:h]
            ordinal=ORDINAL.match(part)
            if ordinal:
                k=NUM.get(ordinal[1],int(ordinal[1]) if ordinal[1].isdigit() else 0)
                tail=part[ordinal.end():]
                # Only an explicit other numbered ask, never a shared scope
                # or a declaration of model, can be projected away.
                if (k<=len(layout) and k!=at+1 and not self.products.search(part)
                        and not ORDINAL.search(tail) and not re.search(r"第|都|也|同样|一样|统一|全部|其余|其他|此外|其[它他]",tail)
                        and re.fullmatch(r"(?:只|我|要|想|是|问|查|看|针对|按)*(?:实物|实测|原厂标称|原厂规格)",tail)):
                    add(i,l,h,"other_explicit_ask");continue
            if NEGATIVE.search(part) or UNSAFE.search(part):return None
            hits=list(self.products.finditer(part))
            if hits:
                if len(hits)!=1:return None
                m=hits[0];left=part[:m.start()].strip();right=part[m.end():].strip()
                if not ((OWNER_BEFORE.fullmatch(left) or DECLARATION.fullmatch(left)) and OWNER_AFTER.fullmatch(right)):return None
                add(i,l,l+m.start(),"owner_assertion");owner(i,l+m.start(),l+m.end());add(i,l+m.end(),h,"owner_assertion")
            elif SOURCE_STANCE.fullmatch(part):add(i,l,h,"source")
            elif PURPOSE.fullmatch(part):add(i,l,h,"background")
            elif ENDORSE.fullmatch(part) and ids:add(i,l,h,"owner_assertion")
            elif (m:=CONDITION.fullmatch(part)):
                conditions.append(m[1].strip());add(i,l,h,"source_condition")
            elif part:return None
        original=raw[a:b]
        if UNSAFE.search(original) or re.search(r"我(?:的|手上|手里|这台|这把)|我这|当前实物|能保证|实际上",original):return None
        while a<b:
            if completed and (m:=SAME_DOCUMENT.match(raw,a,b)):
                add(n,a,m.end(),"prior_publication");a=m.end();continue
            if m:=self.products.match(raw,a,b):
                owner(n,a,m.end());a=m.end();continue
            if m:=SOURCE_LEAD.match(raw,a,b):
                add(n,a,m.end(),"source");a=m.end();continue
            if m:=DOC.match(raw,a,b):
                add(n,a,m.end(),"source");a=m.end();continue
            if m:=NOMINAL_LEAD.match(raw,a,b):
                add(n,a,m.end(),"request_wrapper");a=m.end();continue
            break
        if len(ids)!=1 or (bound and bound not in ids):return None
        if self.products.search(raw,a,b):return None
        boolop=ASK_PREFIX.match(raw,a,b)
        if boolop:
            add(n,a,boolop.end(),"boolean_operator");a=boolop.end()
        tail=ASK_SUFFIX.search(raw,a,b)
        if tail and tail.end()==b:
            add(n,tail.start(),b,"question_operator");b=tail.start()
        if a>=b:return None
        add(n,a,b,"field_and_arguments")
        return OriginalQuestion(next(iter(ids)),tuple(turns),anchors,owners,conditions,raw[a:b],original,bool(boolop))

    def proof(self, judge, turns, layout, at, sku,proposal=None,completed=()):
        w=self.read(turns,layout,at,sku,completed)
        if w is None:return None
        if proposal is not None:
            if (set(proposal)!={"product_id","question","reference","spans"}
                    or proposal["product_id"]!=w.sku or list(layout[at].target)!=proposal["question"]
                    or not isinstance(proposal["reference"],str) or not proposal["reference"].startswith("PUBLIC/")):return None
            actual={tuple(a.coordinates().get(k) for k in ("turn","start","end","role")) for a in w.anchors}
            proposed=proposal["spans"]
            if not isinstance(proposed,list) or len(proposed)!=len(actual):return None
            if any(not isinstance(s,dict) or set(s)!={"turn","start","end","role"}
                   or any(type(s[k]) is not int for k in ("turn","start","end")) or not isinstance(s["role"],str)
                   for s in proposed):return None
            if {tuple(s[k] for k in ("turn","start","end","role")) for s in proposed}!=actual:return None
        # Keep physical/source/scope vetoes after parsing. Only an archival
        # nominal question is eligible for this additional route.
        from catalogue_adjudication import physical, PRIVATE_SOURCE
        if physical(w.local_original) or PRIVATE_SOURCE.search(w.local_original):return None
        registry=judge.registry.by_product.get(w.sku,())
        if not registry:return None
        result=judge.prove(w.sku,w.core,w.owners,False,original=w.local_original,
                           frame_history=w.owners,certified_scope=True,original_witness=w)
        if not result or len(result.get("citations",[]))!=1:return None
        if proposal is not None and result["citations"][0]["id"]!=proposal["reference"]:return None
        result["facts"]["original_witness"]={"schema":1,"sku":w.sku,"version":judge.catalogue.version,
                                            "anchors":[a.coordinates() for a in w.anchors]}
        claim=judge.claims[result["citations"][0]["id"].removeprefix("PUBLIC/")]
        if isinstance(claim,TableQuestion) and (alignment:=propose_capability(w.core,claim.spec)):
            field=next(s for s in w.anchors if s.role=="field_and_arguments")
            result["facts"]["original_witness"]["field_roles"]=[
                {"term":word,"turn":field.turn,"start":field.start+l,"end":field.start+h}
                for word,(l,h) in sorted(alignment.items(),key=lambda item:item[1])]
        return result
