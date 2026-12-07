"""Buyer identity withdrawal events, scoped to a named object or the buyer."""
import re
from urllib.parse import parse_qsl,urlsplit

from catalogue_candidate_plan import SECRET
from catalogue_objects import NEG, SENTENCE, UNCERTAIN, UNKNOWN, WITHDRAW
from catalogue_scoped_objects import OWNER_HEAD, QuestionOwners
from catalogue_property_scope import ScopedRegister
from inquiry_parts import MODEL_GUESS, MODEL_HYPOTHESIS, MODEL_OWNER
from product_guidance import norm
from public_catalog import _has_extension
from public_scope_shadow import PRIVATE, ORDER_REFERENCE, admitted_public_turns


ID = re.compile(r"型号|货号|款号|铭牌|(?:原先|先前|之前|刚才|上次|刚刚)(?:我)?(?:报|填|说|写|选|定)(?:过|的)?(?:那|这)?(?:款|台|个)?|(?:我的|原来的|之前的)?选择|选定|选的那款")
RETRACT = re.compile(WITHDRAW.pattern+r"|不再按|别再按|不再用|先别按|先不按|别按")
SCOPE = re.compile(r"条件|口径|资料|规格|说法|问法|参数|重量|容量|长度|工况|引文|这一问|这句话")
REJECT_EVENT = re.compile(r"(?:不用|不要|没有|并未|尚未|并非|不是|不必|别|未)(?:再|真)?(?:撤回|取消|作废)|假如|假设|如果|举例|转述|据说|[“「『\"]")
CONFIRM = re.compile(r"(?:重新|最终|现在|再次)?(?:已?确认|确定|核对|核实|选定|选择|改选|更正为|改为|改成|我选)")
PUBLIC_TOPICS={"public_specification","specification","specs","general","unknown","product"}
BUYER="@buyer"
DECLARED_CODE=re.compile(r"^(?:(?:我(?:们)?|这次|此刻|目前|现在|最终|刚刚|刚才|刚|再次|重新|已经|已|又|的))*"
    r"(?:(?:改选|换成|改成|改为|选定|选择|确认|确定|核对|核实|更正)(?:了|的是|为|是)?|"
    r"(?:商品|产品|整机)?(?:型号|货号|款号|料号|选项)(?:改为|改成|为|是|写的是)?|(?:页面)?选项(?:为|是)?)"
    r"(?:另(?:一)?[款台件]|这个型号|这款|型号|货号|选项|是|为|了|[:：]|\s)*"
    r"(?P<code>[a-z0-9][a-z0-9._/-]{1,48})$",re.I)

def submitted_code(text,label):
    raw=text.strip(" 。！!；;")
    if label and label!=BUYER:
        if not raw.startswith(label):return
        raw=OWNER_HEAD.sub("",raw[len(label):],count=1).strip()
    match=DECLARED_CODE.fullmatch(raw)
    if match and any(ch.isdigit() for ch in match["code"]):return match["code"].casefold()

def published_option(catalogue,sku,code):
    for row in catalogue.products[sku]["facts"]:
        if (row.get("article_or_style") or "").casefold()==code:return True
        if any(c["field"]==row["field"] and c.get("typed",{}).get("kind")=="product_number" and
               str(row["value"]).casefold()==code for c in catalogue.semantic_contracts.by_product.get(sku,())):return True
        for key,value in parse_qsl(urlsplit(row.get("source_url","")).query):
            if not re.fullmatch(r"(?:option|variant|sku|product)(?:[-_]?id)?",key,re.I):continue
            if value.casefold()==code:return True
            # A buyer may explicitly associate a short option with a fully
            # named catalogue variant. Validate a complete model token in its
            # own URL selector (atomic suffix, by itself, never selects a SKU).
            if re.fullmatch(re.escape(code)+r"[-_][a-z]+",value,re.I):return True
    return False


class Withdrawal:
    def __init__(self,catalogue,*,typed=False):
        self.catalogue=catalogue
        self.events={}
        self.revoked_skus={}
        self.typed=typed
        self.shorthand={}
        self.restored_by={}

    def observe(self,text,ledger):
        named_here={}
        for raw in re.split(r"[，,。；;]",norm(text)):
            if not raw or REJECT_EVENT.search(raw) or MODEL_OWNER.search(raw) or MODEL_HYPOTHESIS.search(raw):continue
            key=ledger.local_label(raw) or BUYER
            hits=self.catalogue._dialogue_mentions(raw)
            skus={k for _,_,keys in hits for k in keys}
            if self.typed:
                if len(skus)==1 and not (NEG.search(raw) or UNCERTAIN.search(raw) or MODEL_GUESS.search(raw)):
                    sku=next(iter(skus))
                    if any(norm(r["product_name"]) in raw for r in self.catalogue.products[sku]["facts"]):
                        named_here[key]=sku
                code=submitted_code(raw,key)
                if code and not (NEG.search(raw) or UNCERTAIN.search(raw) or MODEL_GUESS.search(raw)):
                    if key in named_here and published_option(self.catalogue,named_here[key],code):
                        self.shorthand.setdefault((key,code),set()).add(named_here[key])
                    allowed={s for a,b,ss in hits for s in ss if raw[a:b].casefold()==code}
                    allowed.update(self.shorthand.get((key,code),()))
                    if len(allowed)!=1:
                        self.events[key]=None
                        prior=ledger.buyer if key==BUYER else ledger.objects.get(key,UNKNOWN)
                        self.revoked_skus[key]={prior.sku} if prior.sku else set()
                        self.restored_by.pop(key,None)
                        continue
                    if key in self.events:
                        self.events[key]=next(iter(allowed));self.restored_by[key]=raw
                        continue
            if RETRACT.search(raw) and (ID.search(raw) or skus) and not SCOPE.search(raw):
                self.events[key]=None
                previous=ledger.buyer if key==BUYER else ledger.objects.get(key,UNKNOWN)
                self.revoked_skus[key]=skus or ({previous.sku} if previous.sku else set())
            elif key in self.events and len(skus)==1 and CONFIRM.search(raw) and not (
                    NEG.search(raw) or UNCERTAIN.search(raw) or MODEL_GUESS.search(raw) or
                    any(_has_extension(raw,a,b) for a,b,_ in hits)):
                self.events[key]=next(iter(skus))
                self.restored_by[key]=raw

    def for_question(self,raw,ledger):
        label=ledger.referent(raw) or BUYER
        if label not in self.events:return False,None
        hits=self.catalogue._dialogue_mentions(norm(raw))
        # An explicit different item is its own public question. Mentioning the
        # revoked item by itself is insufficient to reinstate buyer selection.
        if hits and len(hits)==1 and len(hits[0][2])==1 and not _has_extension(norm(raw),*hits[0][:2]):
            explicit=next(iter(hits[0][2]))
            a,b,_=hits[0];question=norm(raw)
            owner_position=(not self.typed or not question[:a].strip() and
                            re.match(r"(?:的|这款的|这台的|这个型号的)",question[b:].lstrip()))
            if owner_position and self.revoked_skus[label] and explicit not in self.revoked_skus[label]:
                return False,None
        return True,self.events[label]


def final_withdrawal(commerce,route,payload,reply,*,coverage=False,typed=False):
    catalogue=commerce.public_catalog
    admitted=admitted_public_turns(catalogue,route,payload)
    if not admitted:return reply
    turns,_=admitted
    if not typed and not any(RETRACT.search(t) for t in turns):return reply
    messages=payload.get("messages",payload.get("history",()))
    if any(SECRET.search(t) for t in turns) or any(m["role"]!="user" and any(r.search(m["content"]) for r in (SECRET,PRIVATE,ORDER_REFERENCE)) for m in messages):return reply
    old=reply.get("parts") or [reply]
    if any(p.get("topic") not in PUBLIC_TOPICS or any(not r["id"].startswith("PUBLIC/") for r in p.get("citations",[])) for p in old):return reply
    owners=QuestionOwners(catalogue,turns,require_assignment=False)
    ledger=ScopedRegister(catalogue)
    for name in owners.names:ledger.remember(name,UNKNOWN)
    changes=Withdrawal(catalogue,typed=typed)
    def observe(s):
        before=dict(ledger.objects)
        changes.observe(s,ledger)
        ledger.read(s)
        owners.observe(s,ledger,before)
    for turn in turns[:-1]:
        for m in SENTENCE.finditer(turn):
            if not m[0].strip().endswith(("?","？")):observe(m[0])
    blocks=[m[0].strip() for m in SENTENCE.finditer(turns[-1]) if m[0].strip()]
    decisions=[]
    from catalogue_question_positions import positions
    layout=positions(turns) if coverage else []
    if layout:
        seen=set()
        for q in layout:
            for span in q.premises:
                if span not in seen:observe(turns[-1][slice(*span)]);seen.add(span)
            raw=turns[-1][slice(*q.target)]
            decisions.append((raw,changes.for_question(raw,ledger)))
    else:
        for i,raw in enumerate(blocks):
            if raw.endswith(("?","？")) or i==len(blocks)-1 and not decisions:
                decisions.append((raw,changes.for_question(raw,ledger)))
            else:observe(raw)
    aligned=len(decisions)==len(old)
    def wrong_sku(part,sku):
        return any(catalogue.docs.get(ref["id"].removeprefix("PUBLIC/"),{}).get("product_id")!=sku for ref in part.get("citations",[]))
    if not any(active and (restored is None or not aligned or wrong_sku(old[i],restored))
               for i,(_,(active,restored)) in enumerate(decisions)):return reply
    parts=[]
    for i,(raw,(active,restored)) in enumerate(decisions):
        if active and restored is None:
            text="请确认这项当前的完整商品型号，先前的型号已不适用。" if typed else "已撤回这项的商品型号，请确认当前型号。"
            part=catalogue._reply("clarify",text,missing=["product_id"])
        elif aligned and (not active or not wrong_sku(old[i],restored)):
            part=old[i]
        else:
            # A merged reply has no reliable index. Keep an old field only if
            # this exact original subquestion independently recovers its evidence.
            found=ledger.referent(raw)
            sku=ledger.objects[found].sku if found else restored
            part=catalogue._reply("clarify","请确认这项所指的商品型号。",missing=["product_id"])
            if sku:
                current=catalogue._single(norm(raw),sku,scope_source=norm(raw))
                refs=current.get("citations")
                matches=[p for p in old if refs and p.get("citations")==refs and p.get("facts")==current.get("facts")]
                if len(matches)==1:part=matches[0]
        parts.append(part)
    result=commerce._public_catalogue_response(dict(facts={},parts=parts))
    if layout and "public_question_plan" in reply:result["public_question_plan"]=reply["public_question_plan"]
    if route=="/api/commerce/knowledge":result.update(strategy="rules",decision="multi_scope" if len(parts)>1 else "clarify_product")
    return result
